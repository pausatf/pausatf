import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import drill_cleanup as cleanup
from do_report import estimate
from snapshot_config import TARGETS, load_targets

NAME = "pausatf-drill-42-1"
HOST = dict(name=NAME, id=25, tags=[cleanup.TAG])
RUN = dict(id=42, run_attempt=1, path=cleanup.WORKFLOW, head_branch="main", event="workflow_dispatch",
           status="completed", updated_at="2026-01-01T00:00:00Z")


class OperationsTests(unittest.TestCase):
    def test_completed_owner_and_grace_period(self):
        match = cleanup.NAME.fullmatch(NAME)
        now = datetime(2026, 1, 1, 1, tzinfo=timezone.utc)
        self.assertTrue(cleanup.completed(match, RUN, now))
        for change in (dict(run_attempt=2), dict(id=7), dict(status="queued"), dict(path="other"),
                       dict(head_branch="other"), dict(updated_at="2026-01-01T00:00:01Z")):
            self.assertFalse(cleanup.completed(match, {**RUN, **change}, now))

    def test_resource_ownership(self):
        self.assertFalse(cleanup.owned("droplet", dict(HOST, tags=[])))
        self.assertFalse(cleanup.owned("ssh-key", dict(HOST, public_key="ssh-ed25519 abc unrelated")))
        self.assertTrue(cleanup.owned("ssh-key", dict(HOST, public_key="ssh-ed25519 abc " + NAME)))

    @patch("drill_cleanup.subprocess.run")
    @patch("drill_cleanup.read", return_value=RUN)
    def test_recheck_and_delete(self, read, run):
        with patch("drill_cleanup.inventory", side_effect=[[HOST], [HOST], []]):
            cleanup.recover("droplet", True)
        run.assert_called_once_with(["doctl", "compute", "droplet", "delete", "25", "--force"], check=True, timeout=90)

    @patch("drill_cleanup.subprocess.run")
    @patch("drill_cleanup.read", return_value=RUN)
    def test_no_deletion_on_rename_or_dry_run(self, read, run):
        with patch("drill_cleanup.inventory", side_effect=[[HOST], [HOST], [dict(HOST, name="other")]]):
            cleanup.recover("droplet", False)
            with self.assertRaises(ValueError):
                cleanup.recover("droplet", True)
        run.assert_not_called()

    def test_policy_and_estimate(self):
        hosts = [dict(name=t["name"], size=dict(price_monthly=12)) for t in TARGETS.values()]
        self.assertEqual(sum(estimate(hosts).values()), 24)
        with self.assertRaises(ValueError):
            estimate(hosts[:1])
        with patch("pathlib.Path.read_text", return_value="{}"):
            from pathlib import Path
            with self.assertRaises(ValueError):
                load_targets(Path("bad.json"))
