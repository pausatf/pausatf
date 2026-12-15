import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from check_recovery_set import ARTIFACTS, verify


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def prepare(self, version):
        media = dict(objects=1, inventory={"test.png": dict(destination_version=version)})
        artifacts = {}
        for name in ARTIFACTS:
            content = json.dumps(media).encode() if name == "media-inventory.json" else b"example"
            (self.path / name).write_bytes(content)
            artifacts[name] = dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
        (self.path / "manifest.json").write_text(json.dumps(dict(artifacts=artifacts, images=["image"])))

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
