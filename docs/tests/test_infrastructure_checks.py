from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import dns.resolver
import pytest

from integration import test_infrastructure as checks


@pytest.mark.parametrize("hosts", [[], ["aspmx.example.invalid."]])
def test_missing_workspace_mx_fails(hosts):
    answers = [SimpleNamespace(exchange=host) for host in hosts]
    with patch.object(dns.resolver, "resolve", return_value=answers):
        with pytest.raises(AssertionError):
            checks.TestDNS().test_mx_records_exist()


@pytest.mark.parametrize("host", ["ASPMX.L.GOOGLE.COM.", "alt4.aspmx.l.google.com"])
def test_matching_workspace_mx_passes(host):
    answer = SimpleNamespace(exchange=host)
    with patch.object(dns.resolver, "resolve", return_value=[answer]):
        checks.TestDNS().test_mx_records_exist()


@pytest.mark.parametrize("failure", ["connect", "command", "assertion"])
def test_client_closed_on_failure(failure):
    client = MagicMock()
    client.__enter__.return_value = client
    if failure == "connect":
        client.connect.side_effect = OSError("offline")
    elif failure == "command":
        client.exec_command.side_effect = OSError("offline")
    else:
        stdout = MagicMock()
        stdout.read.return_value = b"inactive"
        client.exec_command.return_value = (None, stdout, None)

    with patch.object(checks.paramiko, "SSHClient", return_value=client):
        expected = AssertionError if failure == "assertion" else pytest.fail.Exception
        with pytest.raises(expected):
            checks.TestInfrastructure().test_fail2ban_running({"test": "example.invalid"})
    client.__exit__.assert_called_once()


def test_all_host_checks_accept_healthy_services():
    client = MagicMock()
    client.__enter__.return_value = client
    responses = []
    for value in (b"Linux", b"active", b"skipped", b"Status: active", b"active"):
        stdout = MagicMock()
        stdout.read.return_value = value
        responses.append((None, stdout, None))
    client.exec_command.side_effect = responses
    host = {"test": "example.invalid"}
    suite = checks.TestInfrastructure()
    with patch.object(checks.paramiko, "SSHClient", return_value=client):
        suite.test_droplet_reachable(host)
        suite.test_web_server_running(host)
        suite.test_php_runtime_running(host)
        suite.test_firewall_active(host)
        suite.test_fail2ban_running(host)
    assert client.__exit__.call_count == 5
