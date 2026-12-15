import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from check_recovery_set import ARTIFACTS, verify


def image(container, digest, keyset="0123456789abcdef"):
    return (f"{container} sha256:{digest} "
            f"s3://pausatf/backups/recovery/images/{keyset}/image-{digest}.tar.gz.age")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def prepare(self, version, images=None):
        if images is None:
            images = [image("pausatf-wordpress", "a" * 64), image("pausatf-mail", "b" * 64)]
        media = dict(objects=1, inventory={"test.png": dict(destination_version=version)})
        artifacts = {}
        for name in ARTIFACTS:
            content = json.dumps(media).encode() if name == "media-inventory.json" else b"example"
            (self.path / name).write_bytes(content)
            artifacts[name] = dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
        (self.path / "manifest.json").write_text(json.dumps(dict(artifacts=artifacts, images=images)))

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
