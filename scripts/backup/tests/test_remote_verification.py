"""Exercise the recovery wrapper's publication path with a simulated Spaces client."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "pausatf-recovery-backup.sh"
WORDPRESS = "a" * 64
MAIL = "b" * 64
NEW_IMAGE = f"image-{WORDPRESS}.tar.gz.age"
CACHED_IMAGE = f"image-{MAIL}.tar.gz.age"
DATABASE = "prod-db-20261214T235959Z.sql.gz.age"
LEGACY = "prod-legacy-20261214T235959Z.tar.gz.age"


def gnu_coreutils():
    # Linux, including CI, always runs these tests.
    probes = (["stat", "-c%s", os.devnull], ["head", "-n", "-1", os.devnull])
    return sys.platform.startswith("linux") or all(
        subprocess.run(probe, capture_output=True).returncode == 0 for probe in probes)


needs_gnu_coreutils = unittest.skipUnless(
    gnu_coreutils(), "needs GNU coreutils (stat -c and head with a negative count)")


FIXTURE = r"""
set -euo pipefail
DEST=s3://pausatf/backups/recovery
KEYSET=0123456789abcdef # gitleaks:allow
RECIPIENTS=fixture
stamp=20261215T000000Z
docker() {
  case "$1" in
    inspect)
      if [[ $4 == pausatf-wordpress ]]; then
        echo "sha256:$wordpress"
      else
        echo "sha256:$mail"
      fi
      ;;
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
    def exercise(self, fault="", mode="", *, invalid=""):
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
            for kind, filename in (("database", DATABASE), ("legacy", LEGACY)):
                payload = kind.encode()
                (remote / filename).write_bytes(payload)
                receipt[kind] = {
                    "uri": f"s3://fixture/site backups/{filename}",
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            if invalid == "missing hash":
                del receipt["database"]["sha256"]
            elif invalid == "bad hash":
                receipt["legacy"]["sha256"] = "z" * 64
            elif invalid == "mixed runs":
                other = LEGACY.replace("235959", "235958")
                (remote / LEGACY).rename(remote / other)
                receipt["legacy"]["uri"] = receipt["legacy"]["uri"].replace(LEGACY, other)
            elif invalid == "different prefix":
                receipt["database"]["uri"] = f"s3://fixture/other/{DATABASE}"
            (root / "database-receipt.json").write_text(json.dumps(receipt))
            for name in ("deployment.tar.gz.age", "host-config.tar.gz.age"):
                (root / name).write_bytes(b"sample")
            (root / "media-inventory.json").write_text(json.dumps({
                "objects": 1, "inventory": {"test.png": {"destination_version": "v1"}},
            }))
            (root / "uploads").touch()
            (remote / CACHED_IMAGE).write_bytes(b"cached")
            result = subprocess.run(
                ["bash", "-c", FIXTURE + helpers + publish], capture_output=True, text=True,
                env=dict(os.environ, work=directory, STATE=directory, remote=str(remote), fault=fault, mode=mode,
                         wordpress="invalid" if invalid == "bad image" else WORDPRESS, mail=MAIL),
            )
            uploads = (root / "uploads").read_text().splitlines()
            self.assertNotIn(CACHED_IMAGE, uploads)
            if fault or invalid:
                self.assertNotEqual(result.returncode, 0, fault or invalid)
                self.assertEqual(marker.read_text(), "previous")
                if fault != "manifest.json":
                    self.assertNotIn("manifest.json", uploads)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(NEW_IMAGE, uploads)
                self.assertEqual(marker.read_bytes(), (remote / "manifest.json").read_bytes())

                # Download under the artifact names expected by the offline recovery tool.
                (remote / DATABASE).rename(remote / "database")
                (remote / LEGACY).rename(remote / "legacy")
                verifier = WRAPPER.parents[1] / "check_recovery_set.py"
                subprocess.run([sys.executable, "-O", str(verifier), str(remote)], check=True, capture_output=True)

    def test_missing_media_backup_files_are_named(self):
        source = WRAPPER.read_text()
        preflight = source[source.index("missing=()"):source.index("stamp=$(date")]
        result = subprocess.run(["bash", "-c", "set -euo pipefail\n" + preflight], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/usr/local/sbin/pausatf-media-backup", result.stderr)
        self.assertIn("/var/lib/pausatf-ops/media-backup-success.json", result.stderr)

    def test_unrestorable_metadata_never_advances_freshness(self):
        for invalid in ("missing hash", "bad hash", "mixed runs", "different prefix", "bad image"):
            with self.subTest(invalid=invalid):
                self.exercise(invalid=invalid)

    @needs_gnu_coreutils
    def test_verified_uploads_publish_manifest_and_reuse_cached_image(self):
        self.exercise()

    def test_size_mismatch_never_advances_freshness(self):
        for name in (DATABASE, LEGACY, NEW_IMAGE, "deployment.tar.gz.age",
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
                self.exercise(CACHED_IMAGE, mode)
