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

    def test_unknown_layout_is_reported(self):
        with self.assertRaisesRegex(ValueError, "Unknown youth newsletter form layout"):
            render_newsletter(b"<!-- archive:youth-newsletter unknown -->", SOURCES)


if __name__ == "__main__":
    unittest.main()
