import importlib.util
from functools import partial
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("retention", Path(__file__).with_name("snapshot-retention.py"))
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)
candidates = partial(retention.candidates, region="sfo3")


class RetentionTests(unittest.TestCase):
    def snapshot(self, day, owner="123", name=None, resource_type="droplet", prefix="prod-nightly"):
        return {"id": str(day), "resource_id": owner, "resource_type": resource_type,
                "name": name or f"{prefix}-202609{day:02d}-100000",
                "regions": ["sfo3"], "size_gigabytes": 1.5,
                "created_at": f"2026-09-{day:02d}T10:00:00Z"}

    def test_preserves_other_droplets_manual_snapshots_and_volumes(self):
        rows = [self.snapshot(d) for d in range(1, 10)]
        rows += [self.snapshot(10, owner="456"), self.snapshot(11, name="manual-backup"),
                 self.snapshot(12, resource_type="volume")]
        self.assertEqual(candidates(rows, "123", rows[8]["name"]), ["2", "1"])

    def test_missing_replacement_fails_closed(self):
        with self.assertRaises(ValueError):
            candidates([self.snapshot(1)], "123", "missing")

    def test_small_inventory_is_preserved(self):
        row = self.snapshot(1)
        self.assertEqual(candidates([row], "123", row["name"]), [])

    def test_zero_retention_is_rejected(self):
        with self.assertRaises(ValueError):
            candidates([], "123", "missing", 0)

    def test_stage_retention_only_prunes_stage_snapshots(self):
        rows = [self.snapshot(d, prefix="stage-weekly") for d in range(1, 5)]
        rows += [self.snapshot(5), self.snapshot(6, owner="456", prefix="stage-weekly")]
        self.assertEqual(
            candidates(rows, "123", rows[3]["name"], 2, "stage-weekly"),
            ["2", "1"],
        )

    def test_unusable_replacement_stops_pruning(self):
        rows = [self.snapshot(d) for d in range(1, 4)]
        for change in ({"regions": ["nyc1"]}, {"regions": "sfo3"}, {"regions": []},
                       {"size_gigabytes": 0}, {"size_gigabytes": True}, {"size_gigabytes": None},
                       {"size_gigabytes": "1.5"}, {"size_gigabytes": float("nan")},
                       {"id": "1"}, {"id": ""}, {"created_at": "2026-09-03T10:00:00"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                candidates(rows[:2] + [dict(rows[2], **change)], "123", rows[2]["name"], 2)

    def test_ambiguous_or_stale_replacement_stops_pruning(self):
        rows = [self.snapshot(d) for d in range(1, 4)]
        with self.assertRaises(ValueError):
            candidates(rows + [dict(rows[2], id="4")], "123", rows[2]["name"], 2)
        with self.assertRaises(ValueError):
            candidates(rows, "123", rows[1]["name"], 2)

    def test_ambiguous_ownership_stops_pruning(self):
        rows = [self.snapshot(d) for d in range(1, 4)]
        with self.assertRaises(ValueError):
            candidates(rows + [self.snapshot(1, owner="456")], "123", rows[2]["name"], 2)

    def test_only_local_usable_snapshots_count_towards_retention(self):
        rows = [self.snapshot(d) for d in range(1, 6)]
        rows[2]["regions"] = ["nyc1"]
        rows[3]["size_gigabytes"] = 0
        self.assertEqual(candidates(rows, "123", rows[-1]["name"], 2), ["1"])

    def test_invalid_name_prefix_is_rejected(self):
        row = self.snapshot(1)
        with self.assertRaises(ValueError):
            candidates([row], "123", row["name"], name_prefix="../prod")


if __name__ == "__main__":
    unittest.main()
