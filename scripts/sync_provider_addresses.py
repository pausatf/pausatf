#!/usr/bin/env python3
"""Add new Cloudflare and DigitalOcean addresses to the reviewed policies.

Edits files only. It never changes a live firewall or a server.
"""
import argparse
import ipaddress
import json
import re
import socket
import ssl
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EGRESS = ROOT / 'terraform/environments/production/firewall-egress.json'
ANSIBLE = ROOT / 'ansible/group_vars/all.yml'

# Policy entry -> hostnames the production host connects to.
HOSTS = {
    'cloudflare_api': ['api.cloudflare.com'],
    'apt_cloudflare_repository': ['pkg.cloudflare.com'],
    'cloudflare_tunnel': ['region1.v2.argotunnel.com', 'region2.v2.argotunnel.com'],
    'cloudflare_tunnel_quic': ['region1.v2.argotunnel.com', 'region2.v2.argotunnel.com'],
    'certificate_and_agent': ['repos-droplet.digitalocean.com'],
    'apt_digitalocean_insights': ['repos.insights.digitalocean.com'],
    'spaces': ['sfo3.digitaloceanspaces.com'],
}
# Ansible list -> URL, IP version, fewest networks, shortest prefix accepted.
RANGES = {
    'cloudflare_ipv4_ranges': ('https://www.cloudflare.com/ips-v4', 4, 10, 10),
    'cloudflare_ipv6_ranges': ('https://www.cloudflare.com/ips-v6', 6, 4, 24),
}


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'pausatf-address-sync'})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(65536).decode('ascii')


def parse_ranges(text, version, minimum, shortest_prefix):
    """Return the published networks, or raise when the list looks wrong."""
    networks = {ipaddress.ip_network(line.strip()) for line in text.splitlines() if line.strip()}
    if len(networks) < minimum:
        raise ValueError(f'only {len(networks)} networks, expected at least {minimum}')
    for network in networks:
        if network.version != version or network.prefixlen < shortest_prefix or not network.is_global:
            raise ValueError(f'unexpected network {network}')
    return sorted(networks)


def resolve(host):
    return {row[4][0] for row in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)}


def tls_matches(host, address):
    """True when the address presents a trusted certificate for the hostname."""
    try:
        with socket.create_connection((address, 443), timeout=10) as sock:
            with ssl.create_default_context().wrap_socket(sock, server_hostname=host):
                return True
    except OSError:
        return False


def update_egress(policy, cloudflare, resolver=resolve, verifier=tls_matches):
    """Add verified addresses to the policy. Return (added, no longer returned)."""
    added, unused = {}, {}
    for key, hosts in HOSTS.items():
        rule = policy[key]
        known, seen = set(rule['addresses']), set()
        for host in hosts:
            answers = resolver(host)
            if not answers:
                raise ValueError(f'{host} has no IPv4 address')
            for address in sorted(answers):
                cidr = f'{address}/32'
                seen.add(cidr)
                if cidr in known:
                    continue
                ip = ipaddress.ip_address(address)
                # The tunnel does not serve HTTPS on 443, so check its network instead.
                genuine = (any(ip in network for network in cloudflare)
                           if rule['ports'] == '7844' else verifier(host, address))
                if not ip.is_global or not genuine:
                    raise ValueError(f'{host} returned {address}, which could not be verified')
                added.setdefault(key, []).append(cidr)
        if key in added:
            rule['addresses'] = sorted(known | set(added[key]))
        # certificate_and_agent also holds addresses of services not listed above.
        if known - seen and key != 'certificate_and_agent':
            unused[key] = sorted(known - seen)
    return added, unused


def update_ranges(text, name, networks):
    """Replace one list in the Ansible variables. Return (text, added, removed)."""
    match = re.search(rf'^{name}:\n((?:  - "[^"\n]+"\n)+)', text, re.MULTILINE)
    if not match:
        raise ValueError(f'could not find {name}')
    current = {ipaddress.ip_network(value) for value in re.findall(r'"([^"]+)"', match[1])}
    new = set(networks)
    if len(current - new) > len(current) // 3:
        raise ValueError(f'{name}: more than a third of the networks would be removed')
    if current == new:
        return text, [], []
    block = ''.join(f'  - "{network}"\n' for network in sorted(new))
    return (text[:match.start(1)] + block + text[match.end(1):],
            sorted(map(str, new - current)), sorted(map(str, current - new)))


def report(added, unused, ranges):
    lines = [f'- `{key}`: added {", ".join(values)}' for key, values in added.items()]
    for name, (new, old) in ranges.items():
        if new:
            lines.append(f'- `{name}`: added {", ".join(new)}')
        if old:
            lines.append(f'- `{name}`: removed {", ".join(old)}')
    lines += [f'- `{key}`: kept, but not returned by DNS today: {", ".join(values)}'
              for key, values in unused.items()]
    return '\n'.join(lines) or '- No changes'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='write a Markdown summary here')
    parser.add_argument('--check', action='store_true', help='report changes without writing files')
    args = parser.parse_args()

    published = {name: parse_ranges(fetch(url), version, minimum, shortest)
                 for name, (url, version, minimum, shortest) in RANGES.items()}
    policy = json.loads(EGRESS.read_text())
    added, unused = update_egress(policy, published['cloudflare_ipv4_ranges'])
    text, ranges = ANSIBLE.read_text(), {}
    for name, networks in published.items():
        text, new, old = update_ranges(text, name, networks)
        ranges[name] = (new, old)
    # Write only after every source has been verified.
    if not args.check:
        if added:
            EGRESS.write_text(json.dumps(policy, indent=2) + '\n')
        if any(new or old for new, old in ranges.values()):
            ANSIBLE.write_text(text)
    summary = report(added, unused, ranges)
    print(summary)
    if args.report:
        args.report.write_text(summary + '\n')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'Address sync stopped: {error}')
