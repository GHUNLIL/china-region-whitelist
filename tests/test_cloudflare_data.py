import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from test_firewall_lib import ROOT, FIXTURES, run_firewall_lib


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'tools' / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class CloudflareTests(unittest.TestCase):
    def test_all_port_both_families_before_country_and_port_deny(self):
        for backend in ('nft', 'iptables'):
            r = run_firewall_lib(f"CN_FIREWALL_BACKEND={backend} CN_ALLOWED_COUNTRIES=CN CN_ALLOW_CLOUDFLARE=1 cn_render_apply_commands '' all '' '' '22=JP' CN")
            self.assertEqual(r.returncode, 0, r.stderr)
            if backend == 'nft':
                for family, version in [('ip', 4), ('ip6', 6)]:
                    rule = f'{family} saddr @cloudflare_v{version} counter accept'
                    self.assertIn(rule, r.stdout)
                    self.assertIn('ct status dnat ' + rule, r.stdout)
                    self.assertLess(r.stdout.index(rule), r.stdout.index('meta nfproto ipv6 reject'))
                    self.assertLess(r.stdout.index(rule), r.stdout.index('tcp dport @port_policy_1_ports'))
            else:
                for v in (4, 6):
                    self.assertIn(f'--match-set cn_region_whitelist_cf{v} src -j ACCEPT', r.stdout)
                self.assertLess(r.stdout.index('--match-set cn_region_whitelist_cf4'), r.stdout.index('! --match-set cn_region_whitelist_country'))
            self.assertEqual(subprocess.run(['bash', '-n'], input=r.stdout, text=True, capture_output=True).returncode, 0)

    def test_disabled_has_no_exception_and_selected_scope_is_respected(self):
        for backend in ('nft', 'iptables'):
            r = run_firewall_lib(f"CN_FIREWALL_BACKEND={backend} CN_ALLOW_CLOUDFLARE=0 cn_render_apply_commands '' all '' '' '' CN")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn('cloudflare_v', r.stdout)
            self.assertNotIn('_cf4', r.stdout)
            r = run_firewall_lib(f"CN_FIREWALL_BACKEND={backend} CN_ALLOWED_COUNTRIES=CN CN_ALLOW_CLOUDFLARE=1 cn_render_apply_commands '' selected tun0 '' '' CN")
            self.assertEqual(r.returncode, 0, r.stderr)
            if backend == 'nft':
                self.assertIn('iifname "tun0" ct status dnat ip6 saddr @cloudflare_v6', r.stdout)
                self.assertNotIn('\n    ct status dnat ip saddr @cloudflare_v4', r.stdout)
            else:
                self.assertIn('-i tun0 -m conntrack --ctstate DNAT -j CN_COUNTRY_V6', r.stdout)
                self.assertNotIn('ip6tables -I FORWARD 1 -m conntrack', r.stdout)

    def test_missing_or_bad_family_stops_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'data'
            shutil.copytree(FIXTURES, d)
            for family, body in [(4, '0.0.0.0/0\n'), (4, 'oops\n'), (6, '::/0\n'), (6, '')]:
                shutil.copytree(FIXTURES / 'cloudflare', d / 'cloudflare', dirs_exist_ok=True)
                (d / f'cloudflare/ipv{family}.txt').write_text(body)
                for backend in ('nft', 'iptables'):
                    r = run_firewall_lib(f"DATA_DIR={shlex.quote(str(d))}; CN_ALLOW_CLOUDFLARE=1 CN_FIREWALL_BACKEND={backend} cn_render_apply_commands '' all '' '' '' CN")
                    self.assertNotEqual(r.returncode, 0, body)
                    self.assertEqual(r.stdout, '')

    def test_config_persistence_and_old_config_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp) / 'config'
            r = run_firewall_lib(f"CN_CONFIG_FILE={c}; cn_require_root() {{ :; }}; CN_ALLOW_CLOUDFLARE=1; cn_save_config all '' '' '' CN; CN_ALLOW_CLOUDFLARE=0; cn_source_config; echo $CN_ALLOW_CLOUDFLARE")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), '1')
            c.write_text('CN_CODES=CN\n')
            r = run_firewall_lib(f"CN_CONFIG_FILE={c}; CN_ALLOW_CLOUDFLARE=1; cn_source_config; echo $CN_ALLOW_CLOUDFLARE")
            self.assertEqual(r.stdout.strip(), '0')

    def test_cloudflare_range_validation(self):
        m = module('prepare_cloudflare_data')
        for family, bad in [(4, '0.0.0.0/0'), (4, '1.2.3.4/24'), (6, '::/0'), (6, '2400::/12'), (6, '1.1.1.0/24')]:
            with self.assertRaises(ValueError):
                m.parse_ranges(bad, family)
        self.assertEqual(m.parse_ranges('# test\n1.1.1.0/24\n', 4), [ipaddress.ip_network('1.1.1.0/24')])

    def test_manifest_rejects_corrupt_download_and_update_keeps_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            project = tmp / 'project'
            d = project / 'data'
            shutil.copytree(FIXTURES, d)
            module('data_manifest').write_manifest(d)
            (d / 'country/CN.txt').write_text('0.0.0.0/0\n')
            archive = tmp / 'bad.tar.gz'
            with tarfile.open(archive, 'w:gz') as tar:
                tar.add(project, arcname='project')
            runtime = tmp / 'runtime'
            shutil.copytree(FIXTURES, runtime / 'data')
            old = (runtime / 'data/country/CN.txt').read_bytes()
            # The caller uses ! just like optional startup; validation must still abort.
            r = run_firewall_lib(f'''CN_RUNTIME_DIR={runtime}; cn_require_root() {{ :; }};
cn_download_repo_archive() {{ cp {archive} "$1"; }}
if ! cn_update_runtime_data; then echo REJECTED; else exit 90; fi
''')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('REJECTED', r.stdout)
            self.assertEqual((runtime / 'data/country/CN.txt').read_bytes(), old)
            self.assertFalse((runtime / 'data.new').exists())

    def test_freshness_rejects_stale_future_and_downgrade(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            candidate = tmp / 'candidate'; candidate.mkdir()
            existing = tmp / 'existing'; existing.mkdir()
            now = int(time.time())
            (existing / 'updated-at').write_text(str(now))
            for timestamp in (now - 300000, now + 7200, now - 1):
                (candidate / 'updated-at').write_text(str(timestamp))
                r = run_firewall_lib(f'DATA_DIR={existing}; CN_RUNTIME_DIR={tmp}/runtime; cn_validate_download_freshness {candidate}')
                self.assertNotEqual(r.returncode, 0)
            (candidate / 'updated-at').write_text(str(now))
            r = run_firewall_lib(f'DATA_DIR={existing}; CN_RUNTIME_DIR={tmp}/runtime; cn_validate_download_freshness {candidate}')
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_command_line_enable_and_disable(self):
        env = {**os.environ, 'CN_FIREWALL_BACKEND': 'nft', 'CN_BOOTSTRAP_DATA_READY': '1', 'SSH_CONNECTION': '', 'SSH_CLIENT': ''}
        for flag, enabled in [('--allow-cloudflare', True), ('--no-cloudflare', False)]:
            r = subprocess.run(['bash', str(ROOT / 'install.sh'), 'dry-run', '--offline', '--block-foreign', flag], env=env, input='', text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual('ip6 saddr @cloudflare_v6' in r.stdout, enabled)
