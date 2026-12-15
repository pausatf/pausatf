"""Check complete archive editions and their optional editorial blocks."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_editions import render_edition


class ArchiveEditionTests(unittest.TestCase):
    def test_calendar_editions_keep_their_original_listings(self):
        folder = Path(__file__).resolve().parents[1] / "content/data/2007"
        track, officials = [
            render_edition((folder / name).read_bytes(), folder)
            for name in ("TFcalendar2007.html", "officialscalendar2007.html")
        ]
        self.assertIn(b"Novato HS All Comers", track)
        self.assertNotIn(b"novatoallcomers2007.html", officials)
        self.assertIn(b"2007 Officials Calendar", officials)
        self.assertGreater(officials.count(b"Dennis Olafson"), track.count(b"Dennis Olafson"))
        for page in (track, officials):
            self.assertIn(b"Joe Mangan", page)
            self.assertNotIn(b"<!-- archive:", page)

    def test_public_sources_keep_their_own_features(self):
        page = (b"Lead<!-- archive:region featured-player -->\n"
                b"original video<!-- /archive:region -->\nFooter")
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(page)
            self.assertEqual(render_edition(page, directory), b"Leadoriginal videoFooter")
            edition = b"<!-- archive:edition meet.html featured-player -->\n"
            self.assertEqual(render_edition(edition + b"audio", directory), b"LeadaudioFooter")
            self.assertEqual(render_edition(edition, directory), b"LeadFooter")
            shared = b"<!-- archive:edition meet.html -->\n"
            self.assertEqual(render_edition(shared, directory), b"Leadoriginal videoFooter")

    def test_missing_or_mismatched_region_rejects_incomplete_publications(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(b"<!-- archive:region social-badge -->\nphoto")
            with self.assertRaisesRegex(ValueError, "one complete named region"):
                render_edition(b"<!-- archive:edition meet.html social-badge -->", directory)
            (directory / "meet.html").write_bytes(b"<!-- archive:region social-badge -->\nphoto"
                                                  b"<!-- /archive:region -->\n")
            with self.assertRaisesRegex(ValueError, "different regions"):
                render_edition(b"<!-- archive:edition meet.html featured-player -->", directory)

    def test_independent_menu_options_preserve_the_shared_page(self):
        start = b"<!-- archive:region "
        end = b"<!-- /archive:region -->\n"
        script = start + b"menu-initialization -->\n"
        links = start + b"season-navigation -->\n"
        canonical = b"Lead" + script + b"track first" + end + b"News" + links + b"2011 links" + end + b"Footer"
        heading = b"<!-- archive:edition track.html -->\n"
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "track.html").write_bytes(canonical)
            self.assertEqual(render_edition(canonical, root), b"Leadtrack firstNews2011 linksFooter")
            overrides = links + b"XC links" + end + script + b"info first" + end
            self.assertEqual(render_edition(heading + overrides, root), b"Leadinfo firstNewsXC linksFooter")
            for invalid in (overrides + overrides, script + links + end + end, overrides + b"unexpected"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    render_edition(heading + invalid, root)

    def test_editions_must_resolve_to_a_canonical_sibling(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "edition.html").write_bytes(b"<!-- archive:edition original.html -->")
            with self.assertRaisesRegex(ValueError, "cannot select another edition"):
                render_edition(b"<!-- archive:edition edition.html -->", directory)
            with self.assertRaisesRegex(ValueError, "Invalid archive edition declaration"):
                render_edition(b"<!-- archive:edition ../original.html -->", directory)


if __name__ == "__main__":
    unittest.main()
