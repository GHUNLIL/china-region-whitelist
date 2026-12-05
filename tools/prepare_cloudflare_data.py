#!/usr/bin/env python3
"""Bundle AS13335 announced IPv4/IPv6 prefixes for the explicit all-port exception."""
import argparse
import ipaddress
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
URLS = {v: f'https://raw.githubusercontent.com/ipverse/as-ip-blocks/master/as/13335/ipv{v}-aggregated.txt' for v in (4, 6)}


def parse_ranges(text, version):
    nets = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        n = ipaddress.ip_network(line)
        if n.version != version or n.prefixlen < (8 if version == 4 else 16) or not n.is_global:
            raise ValueError(f'Invalid Cloudflare IPv{version} range: {line}')
        nets.append(n)
    if not nets:
        raise ValueError('Empty Cloudflare IP list')
    return list(ipaddress.collapse_addresses(nets))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir', type=Path, default=ROOT / 'data')
    p.add_argument('--allow-shrink', action='store_true')
    args = p.parse_args()
    target = args.data_dir / 'cloudflare'
    results = {}
    for version, url in URLS.items():
        text = urllib.request.urlopen(url, timeout=45).read().decode('ascii')
        nets = parse_ranges(text, version)
        if len(nets) < (10 if version == 4 else 5):
            raise ValueError('Cloudflare AS13335 list unexpectedly short')
        old = target / f'ipv{version}.txt'
        if old.exists() and not args.allow_shrink:
            previous = parse_ranges(old.read_text(), version)
            if sum(n.num_addresses for n in nets) < .95 * sum(n.num_addresses for n in previous):
                raise ValueError('Cloudflare coverage shrank >5%; review before --allow-shrink')
        results[version] = nets
    target.mkdir(parents=True, exist_ok=True)
    for version, nets in results.items():
        (target / f'ipv{version}.txt').write_text(''.join(f'{n}\n' for n in nets))
    print('Bundled Cloudflare AS13335 IPv4 + IPv6 ranges')


if __name__ == '__main__':
    main()
