"""Check complete youth archive editions and their optional editorial blocks."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_youth_editions import render_youth_edition


class YouthEditionTests(unittest.TestCase):
    def test_public_sources_keep_their_own_features(self):
        page = (b"Lead<!-- archive:youth-region featured-player -->\n"
                b"original video<!-- /archive:youth-region -->\nFooter")
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(page)
            self.assertEqual(render_youth_edition(page, directory), b"Leadoriginal videoFooter")
            edition = b"<!-- archive:youth-edition meet.html featured-player -->\n"
            self.assertEqual(render_youth_edition(edition + b"audio", directory), b"LeadaudioFooter")
            self.assertEqual(render_youth_edition(edition, directory), b"LeadFooter")
            shared = b"<!-- archive:youth-edition meet.html -->\n"
            self.assertEqual(render_youth_edition(shared, directory), b"Leadoriginal videoFooter")

    def test_missing_or_mismatched_region_rejects_incomplete_publications(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(b"<!-- archive:youth-region social-badge -->\nphoto")
            with self.assertRaisesRegex(ValueError, "one complete named region"):
                render_youth_edition(b"<!-- archive:youth-edition meet.html social-badge -->", directory)
            (directory / "meet.html").write_bytes(b"<!-- archive:youth-region social-badge -->\nphoto"
                                                  b"<!-- /archive:youth-region -->\n")
            with self.assertRaisesRegex(ValueError, "different regions"):
                render_youth_edition(b"<!-- archive:youth-edition meet.html featured-player -->", directory)

    def test_independent_menu_options_preserve_the_shared_page(self):
        start = b"<!-- archive:youth-region "
        end = b"<!-- /archive:youth-region -->\n"
        script = start + b"menu-initialization -->\n"
        links = start + b"season-navigation -->\n"
        canonical = b"Lead" + script + b"track first" + end + b"News" + links + b"2011 links" + end + b"Footer"
        heading = b"<!-- archive:youth-edition track.html -->\n"
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "track.html").write_bytes(canonical)
            self.assertEqual(render_youth_edition(canonical, root), b"Leadtrack firstNews2011 linksFooter")
            overrides = links + b"XC links" + end + script + b"info first" + end
            self.assertEqual(render_youth_edition(heading + overrides, root), b"Leadinfo firstNewsXC linksFooter")
            for invalid in (overrides + overrides, script + links + end + end, overrides + b"unexpected"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    render_youth_edition(heading + invalid, root)

    def test_editions_must_resolve_to_a_canonical_sibling(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "edition.html").write_bytes(b"<!-- archive:youth-edition original.html -->")
            with self.assertRaisesRegex(ValueError, "cannot select another edition"):
                render_youth_edition(b"<!-- archive:youth-edition edition.html -->", directory)
            with self.assertRaisesRegex(ValueError, "Invalid youth edition declaration"):
                render_youth_edition(b"<!-- archive:youth-edition ../original.html -->", directory)


if __name__ == "__main__":
    unittest.main()
