"""Check the conversion of the youth pages' editorial font controls."""

import unittest

from archive_youth_typography import YouthTypography


class YouthTypographyTests(unittest.TestCase):
    def test_news_menu_and_membership(self):
        label = '<font size="-1"><b>Schedule</b></font>'
        styled = '<span class="archive-font-small"><b>Schedule</b></span>'
        patterns = [
            '<p>{}<img src="/images/pointer.gif"></p>',
            '<ul class="menu"><li>{}</li></ul>',
            '<p><a href="https://www.usatf.org/membership/">Join USATF</a>{}</p>',
        ]
        for pattern in patterns:
            self.assertEqual(YouthTypography(pattern.format(label)).render(), pattern.format(styled))
        outside = '<p>' + label + '</p>'
        self.assertEqual(YouthTypography(outside).render(), outside)

    def test_unrelated_membership_links_leave_text_unchanged(self):
        for url in ("ftp://www.usatf.org/membership/", "https://www.usatf.org:8443/membership/",
                    "//www.usatf.org/membership/", "https://example.org/membership/"):
            raw = f'<p><a href="{url}">Join</a><font size="2">Today</font></p>'
            self.assertEqual(YouthTypography(raw).render(), raw)

    def test_unbalanced_news_copy_preserves_source(self):
        raw = '<p><img src="lilpointer.png"><font size="2">Meet <b>notes</font></p>'
        self.assertEqual(YouthTypography(raw).render(), raw)
