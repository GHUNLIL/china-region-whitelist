#!/usr/bin/env python3
"""Refresh preset IPv4 ASNs with full CIDR and coverage validation before writing."""
import ipaddress
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def main():
    target = ROOT / 'data/asn'
    pending = {}
    for line in (target / 'presets.tsv').read_text().splitlines():
        asn = line.split('\t')[0]
        if not asn.startswith('AS') or not asn[2:].isdigit():
            continue
        url = f'https://raw.githubusercontent.com/ipverse/as-ip-blocks/master/as/{asn[2:]}/ipv4-aggregated.txt'
        text = urllib.request.urlopen(url, timeout=45).read().decode('ascii')
        nets = []
        for item in text.splitlines():
            if not item.strip() or item.startswith('#'):
                continue
            n = ipaddress.ip_network(item)
            if n.version != 4 or n.prefixlen == 0:
                raise ValueError(f'{asn}: invalid prefix {item}')
            nets.append(n)
        nets = list(ipaddress.collapse_addresses(nets))
        if not nets:
            raise ValueError(f'{asn}: empty prefix list')
        old_file = target / f'{asn}.txt'
        if old_file.exists():
            old = [ipaddress.ip_network(x) for x in old_file.read_text().splitlines() if x and not x.startswith('#')]
            if sum(n.num_addresses for n in nets) < .95 * sum(n.num_addresses for n in ipaddress.collapse_addresses(old)):
                raise ValueError(f'{asn}: coverage fell below 95%; review upstream')
        pending[old_file] = ''.join(f'{n}\n' for n in nets)
    for path, text in pending.items():
        path.write_text(text)
    print(f'Refreshed {len(pending)} preset ASNs')


if __name__ == '__main__':
    main()
