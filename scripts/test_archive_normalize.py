"""Regression coverage for the legacy HTML publisher."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_normalize import HEAD, normalize_page


class ArchiveNormalizationTests(unittest.TestCase):
    def test_road_guide_case_repair_is_local_to_archive_links(self):
        old = '<a href="/data/ldrguide.html">Guide</a>'
        literal = f"<!-- {old} -->"
        external = '<a href="https://example.org/data/ldrguide.html">Other guide</a>'
        page = normalize_page("index.html", (old + literal + external).encode())
        self.assertIn('<a href="/data/LDRGuide.html">Guide</a>', page)
        self.assertIn(literal, page)
        self.assertIn(external, page)

    def test_cross_country_banner_keeps_dimensions_and_explicit_alt(self):
        old = '<IMG SRC="http://www.pausatf.org/images/Headerxc.gif" WIDTH="400" HEIGHT="70">'
        decorative = '<IMG alt="" SRC="/images/HeaderXC.gif">'
        relative = old.replace("http://www.pausatf.org", "")
        literal = f"""<!-- {relative} --><script>const banner = '{relative}';</script>"""
        external = '<img src="https://example.org/images/HeaderXC.gif">'
        page = normalize_page("index.html", (literal + old + decorative + external).encode())
        self.assertIn(literal, page)
        self.assertIn(external, page)
        self.assertIn('<img alt="PAUSATF Cross Country" src="/data/2003/HeaderXC.gif" WIDTH="400" HEIGHT="70">', page)
        self.assertIn('<img alt="" src="/data/2003/HeaderXC.gif">', page)

    def test_sport_banners_keep_existing_labels_and_other_images(self):
        youth = '<IMG SRC=" http://www.pausatf.org/images/HeaderY.gif">'
        road = '<img src="/images/HeaderRR.gif" width="400" height="70" alt="">'
        track = '<IMG ALIGN="Middle"  SRC="http://www.pausatf.org/images/HeaderTF.gif">'
        other = ('<img src="/images/HeaderOther.gif"><img src="https://example.org/images/HeaderY.gif">'
                 '<img data-src="/images/HeaderRR.gif"><a href="/images/HeaderTF.gif">Link</a>')
        page = normalize_page("index.html", (youth + road + track + other).encode())
        self.assertIn('<img alt="Youth" src="/data/banners/HeaderY.gif">', page)
        self.assertIn('<img src="/data/2007/HeaderRR.gif" width="400" height="70" alt="">', page)
        self.assertIn('alt="Track &amp; Field" src="/data/banners/HeaderTF.gif"', page)
        self.assertIn(other, page)

    def test_result_dividers_and_appeals_leave_literal_sections_intact(self):
        base = "http://home.earthlink.net/~thomtrimble"
        image = f'<IMG WIDTH=400 HEIGHT=5 SRC="{base}/greenline.gif">'
        link = f'<A href="{base}/Appeal.html">(DETAILS)</A>'
        literal = f'<!-- {link} --><script>const line = \'{image}\';</script>'
        other = '<img src="http://www.bdt.com/home/trimble/CALF1.GIF">'
        source = (literal + image + link + other).encode()
        page = normalize_page("data/1997/example.html", source)
        self.assertIn(literal, page)
        self.assertIn(other, page)
        self.assertIn('class="result-divider" style="background-color: green" aria-hidden="true"', page)
        self.assertEqual(page.count("Appeal.html"), 1)
        self.assertIn("(details unavailable in this archive)", page)

    def test_retired_https_result_references_also_use_local_content(self):
        link = '<a href="https://home.earthlink.net/thomtrimble/webdocs/10KP97w.html">WOMEN</a>'
        appeal = '<a href="https://www.bdt.com/home/trimble/Appeal.html">(DETAILS)</a>'
        page = normalize_page("data/1997/10KP97m.html", (link + appeal).encode())
        self.assertIn('<a href="/data/1997/10KP97w.html">WOMEN</a>', page)
        self.assertIn("(details unavailable in this archive)", page)

    def test_schedule_notices_and_literal_markup_survive_normalization(self):
        literal = "<!-- <font color='red'> -->" + '<script>const tag = "</font>";</script>'
        notice = '<strong class="meet-alert">CANCELLED</strong> March 17'
        page = normalize_page("data/2007/ytfschedule2007.html", (literal + notice).encode())
        self.assertIn(literal + notice, page)

    def test_historical_results_keep_spacing_and_decode_before_publishing(self):
        raw = (
            '<!DOCTYPE HTML PUBLIC "old">\r\n<HTML>\r\n<BODY>\r\n'
            '<pre>1    Jos\xe9     32:10\r\n2    Smith    32:10</pre>\r\n'
            '<a href="http://www.pausatf.org/data/results.html">Results</a>\r\n'
            '</BODY></HTML>'
        ).encode('cp1252')
        result = normalize_page('year/road.htm', raw)
        self.assertIn('<HTML>\n<head>\n' + HEAD + '\n</head>\n<BODY>', result)
        self.assertIn('<pre>1    José     32:10\n2    Smith    32:10</pre>', result)
        self.assertIn('href="/data/results.html"', result)
        self.assertNotIn('\r', result)
        self.assertEqual(normalize_page('year/road.htm', result.encode()), result)

    def test_word_export_removes_office_metadata_and_retains_race_records(self):
        raw = (
            '<html xmlns:o="urn:schemas-microsoft-com:office:office"><head>\n'
            '<meta name=Generator content="Microsoft Word 10">\n'
            '<meta http-equiv=Content-Type content="text/html; charset=windows-1252">\n'
            '<link rel=File-List href="results_files/filelist.xml">\n'
            '<!--[if gte mso 9]><xml>editor metadata</xml><![endif]-->\n'
            '<style>.start { color: blue; }</style></head><body>\n'
            '<span\nstyle=\'font-size:12pt;mso-bidi-font-size:10pt;color:red\'>'
            'A\xa0B’s 2:05.43<o:p></o:p></span><o:p><b>DQ</b></o:p>'
            '</body></html>'
        ).encode('cp1252')
        result = normalize_page('year/meet.htm', raw)
        self.assertIn("<span style='font-size:12pt;color:red'>A\xa0B’s 2:05.43</span><b>DQ</b>", result)
        self.assertIn('<style>.start { color: blue; }</style>', result)
        self.assertNotIn('editor metadata', result)
        self.assertNotIn('filelist.xml', result)
        self.assertNotIn('xmlns:o', result)
        self.assertEqual(result.count('<meta charset='), 1)

    def test_markup_examples_inside_scripts_comments_and_attributes_are_preserved(self):
        script = '<script>const sample = "<head><meta charset=utf-16><o:p>demo</o:p>";</script>'
        comment = '<!-- example <head><meta charset=utf-16> -->'
        title = '''title="example style='mso-weight:500'"'''
        raw = ('<html>' + script + comment + '<head><meta name=Generator content="Microsoft Word 9">'
               '</head><body><p ' + title + '>Athletes</p></body></html>').encode()
        result = normalize_page('meet.html', raw)
        self.assertIn(script + comment + '<head>\n' + HEAD, result)
        self.assertIn(title, result)

    def test_comments_styles_and_malformed_word_tags_do_not_hide_later_results(self):
        css = '<style>.notice::before { content: "<meta charset=utf-16>"; }</style>'
        script = '<script>const markup = "<!--[if mso]>keep<![endif]-->";</script>'
        comment = '<!-- Example: <span style="mso-weight:500"> -->'
        raw = (
            '<html><head><meta name=Generator content="Microsoft Word 10">'
            + css + script + comment
            + '</head><body><spanBroken Name"\'>'
            + """<p style="mso-weight:500;color:red" title="A > B">10:23</p>"""
            + '</body></html>'
        ).encode()
        output = normalize_page('meet.htm', raw)
        self.assertIn(css + script + comment, output)
        self.assertIn('<p style="color:red" title="A > B">10:23</p>', output)

    def test_current_secure_and_external_links_keep_their_destinations(self):
        links = (
            '<a href="https://www.pausatf.org/data/race.htm">Secure</a>'
            '<a href="https://results.example/race.htm">Off-site</a>'
        )
        self.assertIn(links, normalize_page('race.htm', links.encode()))

    def test_excel_and_frontpage_exports_keep_individual_meet_values(self):
        for producer in ("Excel.Sheet", "FrontPage.Editor.Document"):
            with self.subTest(producer=producer):
                source = (
                    f'<html><head><meta name=ProgId content={producer}></head>'
                    '<body><table><tr><td style="mso-width-source:userset;width:40pt">'
                    '<a href="/data/2009/meet.htm">October 3, 2009</a></td></tr>'
                    '</table></body></html>'
                ).encode()
                published = normalize_page("data/schedule.htm", source)
                self.assertNotIn('name=ProgId', published)
                self.assertIn('<td style="width:40pt"><a href="/data/2009/meet.htm">'
                              'October 3, 2009</a></td>', published)

    def test_mshtml_generator_applies_editor_style_cleanup(self):
        source = (
            '<html><head><meta content="MSHTML 6.00" name=GENERATOR></head>'
            '<body><td id="time"\n style="color:blue;mso-width-source:auto">29:15</td></body></html>'
        ).encode()
        self.assertIn('<td id="time" style="color:blue">29:15</td>', normalize_page('race.htm', source))

    def test_unknown_source_encoding_reports_public_path(self):
        with self.assertRaisesRegex(ValueError, 'meet.html'):
            normalize_page('2005/meet.html', b'<pre>\x81</pre>')


if __name__ == '__main__':
    unittest.main()
