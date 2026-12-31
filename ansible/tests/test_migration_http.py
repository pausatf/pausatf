"""Run the migration probes against disposable loopback servers."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.util import find_spec
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest


PLAYBOOK = Path(__file__).resolve().parents[1] / "playbooks/verify-migration.yml"


class ProbeHandler(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # A client rejecting the certificate can close before sending HTTP.
            if not isinstance(self.connection, ssl.SSLSocket) or getattr(self, "requestline", ""):
                raise

    def do_GET(self):
        self.server.requests.append((self.headers["Host"], self.path))
        self.send_response(self.server.status)
        if self.server.status == 301:
            self.send_header("Location", "/unexpected")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        # Keep routine HTTP access logs out of test output.
        return


def ansible_importable():
    # The probes run "python -m ansible.cli.playbook" with this interpreter.
    try:
        return find_spec("ansible.cli.playbook") is not None
    except ModuleNotFoundError:
        return False


# CI never skips: a missing ansible-core there is a broken job, not a local setup.
@unittest.skipUnless(os.environ.get("CI") or ansible_importable(),
                     f"ansible-core is not installed for {sys.executable}")
class MigrationHTTPTests(unittest.TestCase):
    def server(self, status):
        server = HTTPServer(("127.0.0.1", 0), ProbeHandler)
        server.status = status
        server.requests = []
        self.addCleanup(server.server_close)
        return server

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "ansible.cfg").write_text("[defaults]\n")
        self.http = self.server(301)
        self.https = self.server(200)
        self.cert = self.root / "server.pem"
        key = self.root / "key.pem"
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=origin.invalid", "-addext", "subjectAltName=DNS:origin.invalid",
            "-keyout", key, "-out", self.cert,
        ], check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.cert, key)
        self.names = []
        tls.set_servername_callback(self.record_server_name)
        self.https.socket = tls.wrap_socket(self.https.socket, server_side=True)
        self.start(self.http)
        self.start(self.https)
        (self.root / "hosts").write_text("[production_new]\nlocalhost ansible_connection=local\n")

    def record_server_name(self, connection, name, context):
        self.names.append(name)

    def probe(self, name="origin.invalid", trust=True):
        variables = {
            "ansible_become": False,
            "ansible_python_interpreter": sys.executable,
            "apache_server_name": name,
            "apache_listen_port": self.http.server_port,
            "apache_listen_port_ssl": self.https.server_port,
        }
        env = dict(os.environ, ANSIBLE_CONFIG=str(self.root / "ansible.cfg"), NO_PROXY="", no_proxy="")
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env[key] = "http://127.0.0.1:1"
        if trust:
            env["CURL_CA_BUNDLE"] = str(self.cert)
        else:
            env.pop("CURL_CA_BUNDLE", None)
        return subprocess.run([
            sys.executable, "-m", "ansible.cli.playbook", "-i", "hosts", PLAYBOOK,
            "--tags", "migration_http", "--skip-tags", "always", "-e", json.dumps(variables),
        ], cwd=self.root, env=env, text=True, capture_output=True, timeout=45)

    def test_checks_local_virtual_hosts_once(self):
        result = self.probe()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.names, ["origin.invalid"])
        for server in (self.http, self.https):
            self.assertEqual(server.requests, [(f"origin.invalid:{server.server_port}", "/")])

    def test_rejects_untrusted_and_wrong_name_certificates(self):
        for settings in ({"trust": False}, {"name": "wrong.invalid"}):
            with self.subTest(settings=settings):
                result = self.probe(**settings)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("certificate", result.stdout.lower())
                self.assertEqual(self.https.requests, [])

    def test_rejects_server_errors(self):
        for server in (self.http, self.https):
            with self.subTest(port=server.server_port):
                server.status = 500
                result = self.probe()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("500", result.stdout)
                server.status = 200


if __name__ == "__main__":
    unittest.main()
