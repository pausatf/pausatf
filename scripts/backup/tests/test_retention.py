"""Exercise standalone retention with a simulated Spaces client."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "pausatf-db-backup.sh"
DEST = "s3://fixture/prod"
STAMP = "20261203T120000Z"


def gnu_coreutils():
    # Linux, including CI, always runs these tests.
    probes = (["stat", "-c%s", os.devnull], ["head", "-n", "-1", os.devnull])
    return sys.platform.startswith("linux") or all(
        subprocess.run(probe, capture_output=True).returncode == 0 for probe in probes)


needs_gnu_coreutils = unittest.skipUnless(
    gnu_coreutils(), "needs GNU coreutils (stat -c and head with a negative count)")


def objects(day):
    stamp = f"202612{day:02}T120000Z"
    return [f"{DEST}/prod-db-{stamp}.sql.gz.age", f"{DEST}/prod-legacy-{stamp}.tar.gz.age"]


def prune(uris, keep="2", enabled="true", status=0, size=4096):
    # Run the same retention block and errexit settings without any backup credentials.
    block = SCRIPT.read_text().split("# Standalone remote retention", 1)[1]
    script = """
set -euo pipefail
S3CMD_CONFIG=fixture
s3cmd() {
    case "$2" in
        ls) printf '%s\\n' "$LISTING"; return "$STATUS" ;;
        del) echo "$3" >&2 ;;
        *) exit 2 ;;
    esac
}
""" + block
    listing = "\n".join(f"2026-12-03 12:00 4096 {uri}" for uri in uris)
    env = dict(os.environ, DEST=DEST, KEEP=keep, STAMP=STAMP, BACKUP_PRUNE_REMOTE=enabled,
               LISTING=listing, STATUS=str(status), DB_SIZE=str(size), LEGACY_SIZE="4096")
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)


class RetentionTests(unittest.TestCase):
    @needs_gnu_coreutils
    def test_only_exact_distinct_direct_children_count(self):
        db, legacy = objects(3)
        unrelated = [db + ".copy", legacy + " notes", db.replace("/prod/", "/prod/sub/"),
                     legacy.replace("fixture", "elsewhere"), DEST + "/prod-db-notes", objects(4)[0] + " "]
        result = prune(objects(2) + objects(3) + objects(1) + objects(2) + unrelated)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(result.stderr.splitlines(), objects(1))

    def test_failed_or_incomplete_listing_never_prunes(self):
        listing = objects(1) + objects(2) + objects(3)
        for uris, status in [(listing, 1), (listing[:-1], 0), ([], 0)]:
            with self.subTest(status=status, count=len(uris)):
                result = prune(uris, keep="1", status=status)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(DEST, result.stderr)

    def test_size_mismatch_protects_both_artifact_types(self):
        result = prune(objects(1) + objects(3), keep="1", size=4097)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(DEST, result.stderr)

    @needs_gnu_coreutils
    def test_current_pair_survives_later_timestamps(self):
        result = prune(objects(3) + objects(4), keep="1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")

    def test_invalid_counts_fail_closed(self):
        for keep in ("0", "-1", "1x", "1K"):
            with self.subTest(keep=keep):
                result = prune(objects(1) + objects(3), keep=keep)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(DEST, result.stderr)

    def test_recovery_wrapper_bypasses_remote_retention(self):
        result = prune(objects(1) + objects(3), keep="1", enabled="false", status=1)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
