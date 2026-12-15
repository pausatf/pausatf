"""Verify the whitespace-sensitive controls in the archived newsletter widget."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_newsletter import render_newsletter


SOURCES = Path(__file__).resolve().parents[1] / "archive-src"


class NewsletterTests(unittest.TestCase):
    def test_form_layout_retains_historical_control_spacing(self):
        for layout, before_address, before_button in (
            (b"spaced", b" \n\t\t", b"\n\t\t&nbsp;\n\t\t"),
            (b"compact", b" ", b"&nbsp;"),
        ):
            with self.subTest(layout=layout):
                page = b"\t<!-- archive:youth-newsletter " + layout + b" -->"
                html = render_newsletter(page, SOURCES)
                self.assertTrue(html.startswith(b'\t<form name="ccoptin"'))
                self.assertIn(b'action="https://visitor.constantcontact.com/d.jsp" target="_blank" method="post"', html)
                self.assertIn(b'</label>' + before_address + b'<input id="newsletter-email"', html)
                self.assertIn(before_button + b'<input type="submit"', html)
                self.assertIn(b'\n\t</form>\n\t<div class="youth-newsletter-badge">', html)
                self.assertEqual(html.count(b'alt="Constant Contact SafeSubscribe"'), 1)

    def test_all_editions_use_the_shared_form_without_spacer_images(self):
        pages = []
        for path in (SOURCES.parent / "content").glob("*.html"):
            source = path.read_bytes()
            if b"<!-- archive:youth-newsletter" not in source:
                continue
            pages.append(path.name)
            with self.subTest(path=path.name):
                page = render_newsletter(source, SOURCES)
                self.assertEqual(page.count(b'<form name="ccoptin"'), 1)
                self.assertNotIn(b"img.constantcontact.com/ui/images/visitor/", page)
                self.assertNotIn(b"img.constantcontact.com/ui/images/spacer.gif", page)
                self.assertIn(b'aria-labelledby="newsletter-title"', page)
                self.assertEqual(page.count(b'id="newsletter-title"'), 1)
                if path.name in {"indexyouth.03.29.2010.html", "indexyouth_old.html"}:
                    self.assertIn(b">Join Our PA/USATF Youth Email List</strong>", page)
                else:
                    self.assertIn(b">Join our PA/USATF Youth Newsletter</strong>", page)
                self.assertIn(b'alt="Constant Contact SafeSubscribe"', page)
                self.assertIn(b'name="ea"', page)
                self.assertIn(b'name="go" value="Join"', page)
                self.assertIn(b'name="m" value="1102742452830"', page)
                self.assertIn(b'name="p" value="oi"', page)
        self.assertEqual(len(pages), 20)

    def test_unknown_layout_is_reported(self):
        with self.assertRaisesRegex(ValueError, "Unknown youth newsletter form layout"):
            render_newsletter(b"<!-- archive:youth-newsletter unknown -->", SOURCES)


if __name__ == "__main__":
    unittest.main()
