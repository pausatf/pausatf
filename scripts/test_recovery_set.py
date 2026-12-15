import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from check_recovery_set import ARTIFACTS, verify


def artifact_uri(name):
    if name == "database":
        return "s3://fixture/prod/prod-db-20261215T010000Z.sql.gz.age"
    if name == "legacy":
        return "s3://fixture/prod/prod-legacy-20261215T010000Z.tar.gz.age"
    return f"s3://pausatf/backups/recovery/sets/20261215T012345Z/{name}"


def image(container, digest, keyset="0123456789abcdef"):
    return (f"{container} sha256:{digest} "
            f"s3://pausatf/backups/recovery/images/{keyset}/image-{digest}.tar.gz.age")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def prepare(self, version, images=None, media=None):
        if images is None:
            images = [image("pausatf-wordpress", "a" * 64), image("pausatf-mail", "b" * 64)]
        if media is None:
            media = dict(objects=1, inventory={"test.png": dict(destination_version=version)})
        artifacts = {}
        for name in ARTIFACTS:
            content = json.dumps(media).encode() if name == "media-inventory.json" else b"example"
            (self.path / name).write_bytes(content)
            artifacts[name] = dict(uri=artifact_uri(name), bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
        (self.path / "manifest.json").write_text(json.dumps(dict(artifacts=artifacts, images=images)))

    def check_receipt(self, media):
        # Exercise the standalone wrapper's validator without running the backup.
        wrapper = Path(__file__).parent / "backup" / "pausatf-recovery-backup.sh"
        marker = """python3 - "$work/media-inventory.json" <<'PY'\n"""
        code = wrapper.read_text().split(marker, 1)[1].split("\nPY\n", 1)[0]
        receipt = self.path / "media-inventory.json"
        receipt.write_text(json.dumps(media))
        return subprocess.run([sys.executable, "-O", "-", str(receipt)],
                              input=code, text=True, capture_output=True)

    def test_media_receipt_contract(self):
        now = time.time()
        entry = {"destination_version": "v1"}
        valid = {"objects": 1, "inventory": {"test.png": entry}, "completed_at": now}
        result = self.check_receipt(valid)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.prepare("v1", media=valid)
        self.assertEqual(verify(self.path), 1)

        for change in (
            {"objects": 2}, {"objects": True}, {"objects": 1.0},
            {"inventory": {}}, {"inventory": [entry]}, {"inventory": {"": entry}},
            {"inventory": {"a": None}}, {"inventory": {"a": {}}},
            *({"inventory": {"a": {"destination_version": version}}}
              for version in (None, 1, " ", "null", " null ")),
        ):
            with self.subTest(change=change):
                invalid = valid | change
                self.assertNotEqual(self.check_receipt(invalid).returncode, 0)
                self.prepare("v1", media=invalid)
                with self.assertRaises(ValueError):
                    verify(self.path)

    def test_freshness_applies_only_when_creating_a_backup(self):
        media = {"objects": 1, "inventory": {"a": {"destination_version": "v1"}}}
        for stamp in (time.time() - 108100, time.time() + 600, None, "yesterday"):
            with self.subTest(stamp=stamp):
                result = self.check_receipt(dict(media, completed_at=stamp))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("completion time", result.stderr)
        self.prepare("v1", media=dict(media, completed_at=time.time() - 108100))
        self.assertEqual(verify(self.path), 1)

    def test_mixed_receipts_fail_even_with_matching_local_hashes(self):
        self.prepare("v1")
        self.assertEqual(verify(self.path), 1)
        path = self.path / "manifest.json"
        original = path.read_bytes()
        for name, uri in (
            ("legacy", artifact_uri("legacy").replace("010000", "010001")),
            ("database", artifact_uri("database").replace("fixture", "other")),
            ("database", artifact_uri("legacy")),
            ("deployment.tar.gz.age", artifact_uri("host-config.tar.gz.age")),
            ("media-inventory.json", artifact_uri("media-inventory.json").replace("012345", "012346")),
            ("host-config.tar.gz.age", None),
        ):
            with self.subTest(name=name, uri=uri):
                manifest = json.loads(original)
                manifest["artifacts"][name]["uri"] = uri
                path.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    verify(self.path)

    def test_invalid_artifact_metadata(self):
        self.prepare("v1")
        path = self.path / "manifest.json"
        original = path.read_bytes()
        database = json.loads(original)["artifacts"]["database"]
        for entry in (None, {}, [], database | {"bytes": 7.0}, database | {"sha256": None}):
            with self.subTest(entry=entry):
                manifest = json.loads(original)
                manifest["artifacts"]["database"] = entry
                path.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    verify(self.path)

    def test_mismatched_dump(self):
        self.prepare("v1")
        self.assertEqual(verify(self.path), 1)
        (self.path / "database").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Integrity"):
            verify(self.path)

    def test_unversioned_media(self):
        self.prepare("null")
        with self.assertRaisesRegex(ValueError, "uploads version"):
            verify(self.path)

    def test_invalid_image_references(self):
        wordpress = image("pausatf-wordpress", "a" * 64)
        mail = image("pausatf-mail", "b" * 64)
        for images in (
            [wordpress], [wordpress, wordpress], [wordpress, mail, mail],
            [wordpress, mail.replace("pausatf-mail", "unknown")],
            [wordpress, mail.replace("image-b", "image-c")],
            [wordpress, mail.replace("s3://pausatf/", "s3://elsewhere/")],
            [wordpress, image("pausatf-mail", "b" * 64, "f" * 16)],
            [wordpress, image("pausatf-mail", "123")],
            [wordpress, None], "image",
        ):
            with self.subTest(images=images):
                self.prepare("v1", images)
                with self.assertRaisesRegex(ValueError, "image"):
                    verify(self.path)
