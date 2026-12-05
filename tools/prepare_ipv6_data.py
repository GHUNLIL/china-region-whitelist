#!/usr/bin/env python3
"""Bundle worldwide IPv6 allocation countries, with APNIC CN allocations included."""
import argparse
import ipaddress
from pathlib import Path
import urllib.request
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_country_data import parse_archive

URL = 'https://ftp.apnic.net/stats/apnic/delegated-apnic-latest'
ARCHIVE_URL = 'https://www.ipdeny.com/ipv6/ipaddresses/blocks/ipv6-all-zones.tar.gz'
ROOT = Path(__file__).resolve().parents[1]


def parse_delegations(text):
    networks = []
    for line in text.splitlines():
        fields = line.split('|')
        if len(fields) < 7 or fields[1:3] != ['CN', 'ipv6'] or fields[6] not in ('allocated', 'assigned'):
            continue
        net = ipaddress.ip_network(fields[3] + '/' + fields[4])
        if net.version != 6 or net.prefixlen < 16 or not net.subnet_of(ipaddress.ip_network('2000::/3')):
            raise ValueError('Invalid CN IPv6 allocation')
        networks.append(net)
    return list(ipaddress.collapse_addresses(networks))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data')
    parser.add_argument('--delegations', type=Path)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--allow-shrink', action='store_true')
    args = parser.parse_args()
    text = args.delegations.read_text() if args.delegations else urllib.request.urlopen(URL, timeout=90).read().decode('ascii')
    cn = parse_delegations(text)
    if len(cn) < 100:
        raise RuntimeError('Incomplete APNIC CN IPv6 data; keeping previous bundle')
    payload = args.archive.read_bytes() if args.archive else urllib.request.urlopen(ARCHIVE_URL, timeout=120).read()
    countries = parse_archive(payload, version=6)
    if len(countries) < 200 or 'CN' not in countries:
        raise RuntimeError('Incomplete IPv6 archive')
    countries['CN'] = list(ipaddress.collapse_addresses(cn + countries['CN']))
    target = args.data_dir / 'country6'
    target.mkdir(parents=True, exist_ok=True)
    old_codes = {p.stem for p in target.glob('*.txt')}
    if old_codes - countries.keys():
        raise RuntimeError(f'IPv6 countries disappeared: {old_codes - countries.keys()}')
    for code, networks in countries.items():
        old_file = target / f'{code}.txt'
        if old_file.exists() and not args.allow_shrink:
            old = [ipaddress.ip_network(s) for s in old_file.read_text().splitlines() if s and not s.startswith('#')]
            if sum(n.num_addresses for n in networks) < .95 * sum(n.num_addresses for n in old):
                raise RuntimeError(f'{code}: IPv6 coverage fell below 95%; review before --allow-shrink')
    # All countries validated before writing any files. The publishing job commits only a complete bundle.
    for code, networks in countries.items():
        (target / f'{code}.txt').write_text(''.join(f'{n}\n' for n in networks))
    (args.data_dir / 'countries6.tsv').write_text('# IPv6 allocation countries\n' + ''.join(f'{c}\t{c}\n' for c in sorted(countries)))
    print(f'Bundled {len(countries)} IPv6 countries/territories')


if __name__ == '__main__':
    main()
