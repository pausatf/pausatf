import unittest
from datetime import datetime, timedelta, timezone

from snapshot_health import audit


class SnapshotHealthTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, 13, tzinfo=timezone.utc)
        self.hosts = [{"name": "pausatf-prod-v2", "id": 1}, {"name": "pausatf-stage-v2", "id": 2}]
        self.snaps = [{"resource_id": str(i), "resource_type": "droplet",
                       "name": prefix + "-20261213-110000", "created_at": "2026-12-13T11:00:00Z"}
                      for i, prefix in enumerate(["prod-nightly", "stage-weekly"], 1)]

    def test_grace_and_deadline(self):
        self.assertEqual(audit(self.hosts, self.snaps, self.now), [])
        for snap in self.snaps:
            snap["created_at"] = "2026-12-06T11:00:00Z"
        self.assertEqual(audit(self.hosts, self.snaps, self.now - timedelta(seconds=1)), [])
        self.assertEqual(len(audit(self.hosts, self.snaps, self.now)), 2)

    def test_cross_target_and_future_do_not_count(self):
        for key, value in [("resource_id", "2"), ("resource_type", "volume"),
                           ("name", "manual"), ("created_at", "2026-12-14T11:00:00Z")]:
            wrong = [dict(self.snaps[0], **{key: value}), self.snaps[1]]
            self.assertEqual(len(audit(self.hosts, wrong, self.now)), 1)

    def test_missing_and_duplicate_hosts(self):
        self.assertEqual(len(audit([self.hosts[0]] * 2, self.snaps, self.now)), 2)
