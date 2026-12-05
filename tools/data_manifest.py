#!/usr/bin/env python3
"""Validate all CIDR files and seal the complete data bundle with SHA256 and build time."""
import argparse
import datetime
import hashlib
import ipaddress
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_manifest(data):
    for subdir in ('country', 'country6', 'cloudflare', 'regions', 'asn', 'carriers'):
        for p in (data / subdir).glob('*.txt'):
            family = 6 if subdir == 'country6' or p.name == 'ipv6.txt' else 4
            nets = []
            for line in p.read_text().splitlines():
                line = line.split('#', 1)[0].strip()
                if not line:
                    continue
                n = ipaddress.ip_network(line)
                if n.version != family or n.prefixlen == 0:
                    raise ValueError(f'{p}: invalid prefix {line}')
                nets.append(n)
            if not nets:
                raise ValueError(f'{p}: empty CIDR data')
    now = datetime.datetime.now(datetime.timezone.utc)
    (data / 'updated-at').write_text(str(int(now.timestamp())) + '\n')
    (data / 'metadata.json').write_text(json.dumps({
        'generated_at': now.isoformat(), 'schema': 2,
        'ipv4_countries': len(list((data / 'country').glob('*.txt'))),
        'ipv6_countries': len(list((data / 'country6').glob('*.txt'))),
        'sources': {
            'country_ipv4': 'https://www.ipdeny.com/ipblocks/data/countries/all-zones.tar.gz',
            'country_ipv6': 'https://www.ipdeny.com/ipv6/ipaddresses/blocks/ipv6-all-zones.tar.gz',
            'cn_allocations': 'https://ftp.apnic.net/stats/apnic/delegated-apnic-latest',
            'cn_ipv4_routes': ['misakaio/chnroutes2', 'gaoyifan/china-operator-ip', 'metowolf/iplist'],
            'cloudflare': ['https://raw.githubusercontent.com/ipverse/as-ip-blocks/master/as/13335/ipv4-aggregated.txt', 'https://raw.githubusercontent.com/ipverse/as-ip-blocks/master/as/13335/ipv6-aggregated.txt'],
            'asn': 'https://github.com/ipverse/as-ip-blocks',
        },
        'note': 'Generation time is the successful sync time, not a guarantee of upstream real-time geolocation.'
    }, ensure_ascii=False, indent=2) + '\n')
    files = sorted(p for p in data.rglob('*') if p.is_file() and p.name != 'SHA256SUMS')
    (data / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(data)}\n' for p in files))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data')
    write_manifest(parser.parse_args().data_dir)
