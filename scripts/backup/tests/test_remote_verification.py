"""Exercise the recovery wrapper's publication path with a simulated Spaces client."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "pausatf-recovery-backup.sh"
FIXTURE = r"""
set -euo pipefail
DEST=s3://fixture/recovery
KEYSET=fixture
RECIPIENTS=fixture
stamp=20261215T000000Z
docker() {
  case "$1" in
    inspect) echo "sha256:${4#pausatf-}" ;;
    image) printf 'image' ;;
    *) exit 2 ;;
  esac
}
age() { cat; }
s3cmd() {
  local name=${!#}
  name=${name##*/}
  case "$1" in
    put)
      [[ $2 == --acl-private ]]
      cp "$3" "$remote/$name"
      echo "$name" >> "$work/uploads"
      ;;
    ls)
      [[ -f "$remote/$name" ]] || return 0
      local size
      size=$(stat -c%s "$remote/$name")
      printf '2026-12-15 00:00 %s %s.copy\n' "$size" "$2"
      if [[ $name == "$fault" ]]; then
        case "$mode" in
          missing) return 0 ;;
          wrong) size=$((size + 1)) ;;
          empty) size=0 ;;
          duplicate) echo "2026-12-15 00:00 $size $2" ;;
          partial) echo "2026-12-15 00:00 $size $2"; return 1 ;;
        esac
      fi
      echo "2026-12-15 00:00 $size $2"
      ;;
    *) exit 2 ;;
  esac
}
"""


class PublicationTests(unittest.TestCase):
    def exercise(self, fault="", mode=""):
        source = WRAPPER.read_text()
        helpers = source[source.index("remote_bytes()"):source.index("# Recovery sets")]
        publish = source[source.index("for container in pausatf-wordpress"):]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            remote = root / "remote"
            remote.mkdir()
            marker = root / "backup-success.json"
            marker.write_text("previous")
            receipt = {}
            for name in ("database", "legacy"):
                (remote / name).write_bytes(b"test")
                receipt[name] = {"uri": f"s3://fixture/site backups/{name}", "bytes": 4}
            (root / "database-receipt.json").write_text(json.dumps(receipt))
            for name in ("deployment.tar.gz.age", "host-config.tar.gz.age", "media-inventory.json"):
                (root / name).write_bytes(b"sample")
            (remote / "image-mail.tar.gz.age").write_bytes(b"cached")
            result = subprocess.run(
                ["bash", "-c", FIXTURE + helpers + publish], capture_output=True, text=True,
                env=dict(os.environ, work=directory, STATE=directory, remote=str(remote), fault=fault, mode=mode),
            )
            uploads = (root / "uploads").read_text().splitlines()
            self.assertNotIn("image-mail.tar.gz.age", uploads)
            if fault:
                self.assertNotEqual(result.returncode, 0, fault)
                self.assertEqual(marker.read_text(), "previous")
                if fault != "manifest.json":
                    self.assertNotIn("manifest.json", uploads)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("image-wordpress.tar.gz.age", uploads)
                self.assertEqual(marker.read_bytes(), (remote / "manifest.json").read_bytes())

    def test_verified_uploads_publish_manifest_and_reuse_cached_image(self):
        self.exercise()

    def test_size_mismatch_never_advances_freshness(self):
        for name in ("database", "legacy", "image-wordpress.tar.gz.age", "deployment.tar.gz.age",
                     "host-config.tar.gz.age", "media-inventory.json", "manifest.json"):
            with self.subTest(name=name):
                self.exercise(name, "wrong")

    def test_prefix_only_or_failed_listing_cannot_confirm_upload(self):
        for mode in ("missing", "partial", "duplicate"):
            with self.subTest(mode=mode):
                self.exercise("manifest.json", mode)

    def test_invalid_cache_listing_never_replaces_an_image(self):
        for mode in ("empty", "partial"):
            with self.subTest(mode=mode):
                self.exercise("image-mail.tar.gz.age", mode)
