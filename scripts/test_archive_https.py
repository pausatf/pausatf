"""Check the complete published archive, including historical aliases and PHP pages."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from build_archive import build_archive

ROOT = Path(__file__).resolve().parents[1]
TRACKING = re.compile(
    rb"pausatf-legacy-analytics|archive:profile-analytics|quantserve\.com|quantcast|_qacct|_qoptions"
    rb"|google-analytics\.com|googletagmanager\.com|GoogleAnalyticsObject|gaJsHost|_gaq\b|_gat\."
    rb"|UA-\d{4,}-\d+|\bgtag\s*\(|urchinTracker|stats\.wp\.com|static\.cloudflareinsights\.com"
    rb"|smartmediatm\.com/(?:ml/|unsubscribe\.php)|rs6\.net/tn\.jsp"
    rb"|connect\.facebook\.net/[^\s<>]*/fbevents\.js"
    rb"|hotjar\.com|clarity\.ms/tag/|plausible\.io/js/|matomo\.js",
    re.IGNORECASE,
)


class ArchivePrivacyTests(unittest.TestCase):
    def test_shipped_archive_excludes_tracking(self):
        indexed = subprocess.check_output(["git", "ls-files", "-z", "--", "content"], cwd=ROOT)
        for name in indexed.split(b"\0"):
            if name:
                source = ROOT / os.fsdecode(name)
                self.assertTrue(source.exists() or source.is_symlink(), source)

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "content"
            build_archive(output)
            self.assertFalse((output / "data/pausatf-legacy-analytics.js").exists())
            self.assertTrue((output / "data/index.html").is_file())
            for path in output.rglob("*"):
                if path.is_symlink():
                    if path.suffix.lower() not in {".html", ".htm"}:
                        continue
                    self.assertFalse(path.readlink().is_absolute(), path)
                    self.assertTrue(path.resolve(strict=True).is_relative_to(output), path)
                    self.assertTrue(path.is_file(), path)
                if path.is_file():
                    match = TRACKING.search(path.read_bytes())
                    if match:
                        self.fail(f"{path.relative_to(output)} contains {match[0]!r}")
