"""Exercise the real Bash watcher against a synthetic event stream in offline Docker."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WATCHER = Path(__file__).resolve().parents[2] / "content/sync-legacy-content-watcher.sh"


class LegacyWatcherTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="legacy watcher ")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / "legacy").mkdir()
        self.repo = self.root / "repo"
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True)
        self.env = {
            "PATH": f"{self.root}:/usr/bin:/bin", "WORK": str(self.root), "HOME": str(self.root),
            "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "test@example.invalid",
        }
        self.command("git", """
            case "$1" in
                pull) exit 0 ;;
                push) echo pushed >> "$WORK/pushes" ;;
                *) exec /usr/bin/git "$@" ;;
            esac
        """)
        self.command("rsync", """
            echo fixture > "$WORK/repo/new result.html"
            date +%s%N >> "$WORK/syncs"
        """)

    def script(self, source):
        script = source.read_text().replace("/var/www/legacy/public_html", str(self.root / "legacy"))
        script = script.replace("/opt/pausatf-legacy-content", str(self.repo))
        script = script.replace("/var/log/legacy-content-sync.log", str(self.root / "log"))
        script = script.replace("/var/run/legacy-content-sync.lock", str(self.root / "lock"))
        target = self.root / source.name
        target.write_text(script.replace("DEBOUNCE_SECONDS=30", "DEBOUNCE_SECONDS=1"))
        return target

    def assert_synced_once(self):
        self.assertEqual((self.root / "pushes").read_text().splitlines(), ["pushed"])
        content = subprocess.check_output(["git", "-C", self.repo, "show", "HEAD:new result.html"], text=True)
        self.assertEqual(content, "fixture\n")

    def test_cron_syncs_new_file_once(self):
        cron = self.script(WATCHER.with_name("sync-legacy-content-cron.sh"))
        for expected in ("Added: 1", "No changes to commit"):
            result = subprocess.run(
                ["bash", cron], cwd=self.root, env=self.env, timeout=10, check=True, text=True, capture_output=True,
            )
            self.assertIn(expected, result.stdout)
        self.assert_synced_once()

    def command(self, name, body):
        target = self.root / name
        target.write_text("#!/bin/bash\nset -eu\n" + body + "\n")
        target.chmod(0o700)

    def watch(self, events):
        self.command("inotifywait", events)
        result = subprocess.run(
            ["bash", self.script(WATCHER)], cwd=self.root, timeout=12, text=True, capture_output=True,
            env=self.env,
        )
        # A closed stream must terminate the watcher for systemd to restart it.
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("File monitor stopped", result.stdout)

    def test_burst_restarts_timer_and_next_batch_still_runs(self):
        self.watch("""
            echo CREATE
            sleep 0.5
            date +%s%N > "$WORK/last"
            echo MODIFY
            until [[ -s "$WORK/syncs" ]]; do sleep 0.05; done
            echo MOVED_TO
            until [[ $(wc -l < "$WORK/syncs") -ge 2 ]]; do sleep 0.05; done
        """)
        self.assert_synced_once()
        first, second = map(int, (self.root / "syncs").read_text().splitlines())
        last = int((self.root / "last").read_text())
        self.assertGreaterEqual(first - last, 1_000_000_000)
        self.assertGreaterEqual(second - first, 1_000_000_000)

    def test_lost_monitor_does_not_trigger_a_sync(self):
        self.watch("echo MODIFY; exit 1")
        self.assertFalse((self.root / "syncs").exists())


if __name__ == "__main__":
    unittest.main()
