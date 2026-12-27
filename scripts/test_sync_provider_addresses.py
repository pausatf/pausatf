import copy
import ipaddress
import json
import unittest

import sync_provider_addresses as sync

CLOUDFLARE = [ipaddress.ip_network('198.41.128.0/17')]


class ProviderAddressTest(unittest.TestCase):
    def setUp(self):
        self.original = json.loads(sync.EGRESS.read_text())
        self.policy = copy.deepcopy(self.original)
        self.dns = {host: {cidr[:-3] for cidr in self.original[key]['addresses']}
                    for key, hosts in sync.HOSTS.items() for host in hosts}

    def update(self, verifier=lambda host, address: True):
        return sync.update_egress(self.policy, CLOUDFLARE, self.dns.__getitem__, verifier)

    def test_unchanged_answers_change_nothing(self):
        self.assertEqual(self.update(), ({}, {}))
        self.assertEqual(self.policy, self.original)

    def test_new_address_is_added_and_old_ones_stay(self):
        old = set(self.original['spaces']['addresses'])
        self.dns['sfo3.digitaloceanspaces.com'] = {'8.8.4.4'}
        added, unused = self.update()
        self.assertEqual(added, {'spaces': ['8.8.4.4/32']})
        self.assertEqual(set(self.policy['spaces']['addresses']), old | {'8.8.4.4/32'})
        self.assertEqual(unused, {'spaces': sorted(old)})

    def test_wrong_certificate_private_address_and_empty_answer_stop(self):
        for answers, verified in (({'1.1.1.1'}, False), ({'10.0.0.1'}, True), (set(), True)):
            with self.subTest(answers=answers):
                self.dns['api.cloudflare.com'] = answers
                with self.assertRaises(ValueError):
                    self.update(lambda host, address: verified)

    def test_tunnel_addresses_must_be_in_cloudflares_networks(self):
        host = 'region1.v2.argotunnel.com'
        self.dns[host] = {'198.41.255.254'}
        added, _ = self.update(lambda host, address: self.fail('the tunnel has no HTTPS check'))
        self.assertEqual(set(added), {'cloudflare_tunnel', 'cloudflare_tunnel_quic'})
        self.dns[host] = {'8.8.8.8'}
        with self.assertRaises(ValueError):
            self.update()

    def test_policy_file_keeps_its_format(self):
        self.assertEqual(json.dumps(self.original, indent=2) + '\n', sync.EGRESS.read_text())

    def test_published_list_must_look_right(self):
        good = '\n'.join(f'104.{n}.0.0/16' for n in range(16, 28))
        self.assertEqual(len(sync.parse_ranges(good, 4, 10, 12)), 12)
        for bad in ('', '<html>', good + '\n0.0.0.0/0', good + '\n10.0.0.0/12', good + '\n2606:4700::/32',
                    good + '\n224.0.0.0/12', good + '\n8.0.0.0/11'):
            with self.subTest(bad=bad[-20:]), self.assertRaises(ValueError):
                sync.parse_ranges(bad, 4, 10, 12)

    def test_ranges_are_replaced_only_in_their_own_list(self):
        text = sync.ANSIBLE.read_text()
        name = 'cloudflare_ipv4_ranges'
        block = text.split(f'{name}:\n')[1].split('cloudflare_ipv6_ranges')[0]
        current = [ipaddress.ip_network(line.strip()[3:-1]) for line in block.splitlines()]
        self.assertEqual(sync.update_ranges(text, name, current), (text, [], []))
        extra = ipaddress.ip_network('8.8.8.0/24')
        changed, added, removed = sync.update_ranges(text, name, current[1:] + [extra])
        self.assertEqual((added, removed), ([str(extra)], [str(current[0])]))
        self.assertEqual(changed.split('cloudflare_ipv6_ranges')[1], text.split('cloudflare_ipv6_ranges')[1])
        with self.assertRaises(ValueError):
            sync.update_ranges(text, name, current[:5])


if __name__ == '__main__':
    unittest.main()
