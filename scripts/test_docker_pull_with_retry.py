import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).parent / "ci" / "pull-pinned-docker-image.sh"


class DockerPullRetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.bin = self.path / "bin"
        self.bin.mkdir()
        self.count = self.path / "count"
        self.delays = self.path / "delays"
        docker = self.bin / "docker"
        docker.write_text(
            "#!/usr/bin/env bash\n"
            "count=0\n"
            "[[ -f $DOCKER_TEST_COUNT ]] && read -r count < $DOCKER_TEST_COUNT\n"
            "count=$((count + 1))\n"
            "printf '%s\\n' $count > $DOCKER_TEST_COUNT\n"
            "if (( count <= DOCKER_TEST_RATE_LIMITS )); then\n"
            "  printf 'toomanyrequests: Rate exceeded\\n' >&2\n"
            "  exit 1\n"
            "fi\n"
            "printf 'pulled\\n'\n",
            encoding="utf-8",
        )
        docker.chmod(0o755)
        sleep = self.bin / "sleep"
        sleep.write_text(
            "#!/usr/bin/env bash\n"
            "printf '%s\\n' \"$1\" >> \"$DOCKER_TEST_DELAYS\"\n",
            encoding="utf-8",
        )
        sleep.chmod(0o755)

    def run_pull(self, rate_limits):
        env = os.environ | {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "DOCKER_TEST_COUNT": str(self.count),
            "DOCKER_TEST_DELAYS": str(self.delays),
            "DOCKER_TEST_RATE_LIMITS": str(rate_limits),
        }
        return subprocess.run(
            ["bash", SCRIPT, "example/image@sha256:abc"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_retries_rate_limits_with_bounded_backoff(self):
        result = self.run_pull(2)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.count.read_text().splitlines(), ["3"])
        self.assertEqual(self.delays.read_text().splitlines(), ["20", "40"])

    def test_fails_fast_for_other_registry_errors(self):
        docker = self.bin / "docker"
        docker.write_text(
            "#!/usr/bin/env bash\n"
            "printf 'manifest unknown\\n' >&2\n"
            "exit 1\n",
            encoding="utf-8",
        )
        result = self.run_pull(0)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("manifest unknown", result.stderr)
        self.assertFalse(self.delays.exists())

    def test_fails_after_four_rate_limited_attempts(self):
        result = self.run_pull(4)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.count.read_text().splitlines(), ["4"])
        self.assertEqual(self.delays.read_text().splitlines(), ["20", "40", "60"])


if __name__ == "__main__":
    unittest.main()
