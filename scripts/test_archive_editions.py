"""Check complete archive editions and their optional editorial blocks."""

from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_editions import render_edition


class ArchiveEditionTests(unittest.TestCase):
    def test_bay_12k_division_links_reach_their_printed_results(self):
        folder = Path(__file__).resolve().parents[1] / "content/data/2005"
        for name in ("RR12K2005ag.html", "RR12K2005ag.html.html"):
            with self.subTest(name=name):
                page = render_edition((folder / name).read_bytes(), folder)
                links = re.findall(rb'href="#([^"]+)"', page)
                targets = re.findall(rb'<a name="([^"]+)"', page)
                self.assertEqual(len(set(links)), 8)
                self.assertCountEqual(links, targets)
                self.assertNotIn(b'(Empty Reference!)', page)
                self.assertIn(b'Veterans Men', page)
                self.assertIn(b'Veterans Women', page)
                self.assertIn(b'href="RR12K2005pa.html"', page)

    def test_results_keep_their_edition_specific_scores(self):
        data = Path(__file__).resolve().parents[1] / "content/data"
        source = data / "2005/RR10Kh2005pa.html"
        mirror = data / "2004/2005/RR10Kh2005pa.html"
        base = render_edition(source.read_bytes(), source.parent)
        page = render_edition(mirror.read_bytes(), mirror.parent, results_source=source)
        self.assertIn(b'George "Jory" Hallanan', base)
        self.assertIn(b'George Hallanan', page)
        self.assertNotIn(b'George "Jory" Hallanan', page)
        for wrong in (None, source.with_name("other.html")):
            with self.assertRaisesRegex(ValueError, "matching 2005"):
                render_edition(mirror.read_bytes(), mirror.parent, results_source=wrong)

    def test_womens_standings_stop_before_the_mens_table(self):
        folder = Path(__file__).resolve().parents[1] / "content/data/1999"
        pages = [render_edition((folder / name).read_bytes(), folder)
                 for name in ("XCIndivStand99.html", "XCWomensStand1999.html")]
        self.assertEqual([page.count(b"<TABLE BORDER >") for page in pages], [2, 1])
        self.assertEqual(pages[0].split(b"<TABLE BORDER >", 1)[1].split(b"</TABLE>")[0],
                         pages[1].split(b"<TABLE BORDER >", 1)[1].split(b"</TABLE>")[0])

    def test_masters_editions_keep_the_shared_standings(self):
        folder = Path(__file__).resolve().parents[1] / "content/data/2007"
        for event, kind in (("XCGGP", "pa"), ("XCEMP", "pa"), ("XCEMP", "ag")):
            with self.subTest(event=event, kind=kind):
                full, masters = [
                    render_edition((folder / f"{event}{suffix}2007{kind}.html").read_bytes(), folder)
                    for suffix in ("", "M")
                ]
                self.assertIn(b'name="menOPEN"', full)
                self.assertNotIn(b'name="menOPEN"', masters)
                self.assertIn(b'name="menMASTERS"', masters)
                self.assertIn(masters[masters.index(b'name="menMASTERS"'):], full)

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
        page = (b"Lead<!-- archive:youth-region featured-player -->\n"
                b"original video<!-- /archive:youth-region -->\nFooter")
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(page)
            self.assertEqual(render_edition(page, directory), b"Leadoriginal videoFooter")
            edition = b"<!-- archive:youth-edition meet.html featured-player -->\n"
            self.assertEqual(render_edition(edition + b"audio", directory), b"LeadaudioFooter")
            self.assertEqual(render_edition(edition, directory), b"LeadFooter")
            shared = b"<!-- archive:youth-edition meet.html -->\n"
            self.assertEqual(render_edition(shared, directory), b"Leadoriginal videoFooter")

    def test_missing_or_mismatched_region_rejects_incomplete_publications(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "meet.html").write_bytes(b"<!-- archive:youth-region social-badge -->\nphoto")
            with self.assertRaisesRegex(ValueError, "one complete named region"):
                render_edition(b"<!-- archive:youth-edition meet.html social-badge -->", directory)
            (directory / "meet.html").write_bytes(b"<!-- archive:youth-region social-badge -->\nphoto"
                                                  b"<!-- /archive:youth-region -->\n")
            with self.assertRaisesRegex(ValueError, "different regions"):
                render_edition(b"<!-- archive:youth-edition meet.html featured-player -->", directory)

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
            self.assertEqual(render_edition(canonical, root), b"Leadtrack firstNews2011 linksFooter")
            overrides = links + b"XC links" + end + script + b"info first" + end
            self.assertEqual(render_edition(heading + overrides, root), b"Leadinfo firstNewsXC linksFooter")
            for invalid in (overrides + overrides, script + links + end + end, overrides + b"unexpected"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    render_edition(heading + invalid, root)

    def test_editions_must_resolve_to_a_canonical_sibling(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "edition.html").write_bytes(b"<!-- archive:youth-edition original.html -->")
            with self.assertRaisesRegex(ValueError, "cannot select another edition"):
                render_edition(b"<!-- archive:youth-edition edition.html -->", directory)
            with self.assertRaisesRegex(ValueError, "Invalid archive edition declaration"):
                render_edition(b"<!-- archive:youth-edition ../original.html -->", directory)


if __name__ == "__main__":
    unittest.main()
