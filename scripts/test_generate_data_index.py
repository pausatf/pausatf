import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


GENERATOR = Path(__file__).with_name("generate_data_index.py")


class ArchivePublicationTests(unittest.TestCase):
    def test_publishes_readable_outputs_and_keeps_local_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp, "archive")
            archive.mkdir()
            result = archive / "race results.html"
            result.write_text("<title>Race &amp; Field</title>", encoding="utf-8")
            (archive / "meet.html").symlink_to(result.name)
            old_index = Path(tmp, "old-index")
            old_index.write_text("previous edition", encoding="utf-8")
            (archive / "outside.html").symlink_to(old_index)
            (archive / "unavailable.html").symlink_to("missing.html")
            index = archive / "index.html"
            index.symlink_to(old_index)
            sitemap = archive / "sitemap-data.xml"
            for args, mask, mode in [((index, sitemap), 0o022, 0o644), ((), 0o077, 0o600)]:
                subprocess.run([sys.executable, GENERATOR, archive, *args], check=True, capture_output=True, umask=mask)
                self.assertFalse(index.is_symlink())
                self.assertEqual(old_index.read_text(), "previous edition")
                self.assertIn("Race &amp; Field", index.read_text())
                urls = {e.text for e in ElementTree.parse(sitemap).findall(".//{*}loc")}
                self.assertEqual(urls, {"https://www.pausatf.org/data/race%20results.html",
                                        "https://www.pausatf.org/data/meet.html"})
                for output in (index, sitemap):
                    self.assertEqual(os.stat(output).st_mode & 0o777, mode)

    def test_invalid_invocation_leaves_existing_files_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp, "archive")
            archive.mkdir()
            original = archive / "index.html"
            original.write_text("previous edition", encoding="utf-8")
            for args in [(archive, Path(tmp, "other.html")), (archive / "missing",)]:
                result = subprocess.run([sys.executable, GENERATOR, *args], capture_output=True)
                self.assertNotEqual(result.returncode, 0)
            self.assertEqual(original.read_text(), "previous edition")
            self.assertFalse((archive / "sitemap-data.xml").exists())
