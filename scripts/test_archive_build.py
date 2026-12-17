"""Exercise the published archive as a standalone static site."""

import csv
import json
import re
from functools import partial
from html import unescape
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from threading import Thread
import unittest
from urllib.parse import unquote
from urllib.request import urlopen
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "scripts/build_archive.py"
CANONICAL = "data/2005/HK05.html"
MIRROR = "data/2004/2005/HK05.html"
STYLESHEET = "legacy-archive.css"
INDEX = "data/index.html"
SITEMAP = "data/sitemap-data.xml"
IMAGE = "data/1995/CIM95f1.gif"
ARCHIVE_BAR = '<script src="/data/archive-bar.js" defer></script>'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.anchors = set()
        self.styles = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "a" and values.get("href"):
            self.anchors.add(values["href"])
        if tag == "link" and "stylesheet" in (values.get("rel") or "").lower().split():
            self.styles.add(values.get("href"))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class ArchiveBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.work = Path(work.name)
        cls.site = cls.work / "published"
        subprocess.run([sys.executable, BUILD, cls.site], cwd=cls.work, check=True)

    def test_home_and_contacts_navigation_preserves_article_tables(self):
        for path in ("youthmin1.24.09.html", "data/coachlinks.html", "data/2005/coachlinks.html",
                     "data/2004/2005/coachlinks.html", "data/2005/RRschedule2005.html",
                     "data/2007/XCtrotter.html", "data/2007/ytfjochamps.html", "data/2008/ytfnicoweiler.html",
                     "data/2008/XC5Kmastersnationals.html", "data/rrbidform.html", "data/youthresultsarchives.html"):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                nav = re.findall(r'<nav class="archive-links" aria-label="Pacific Association">(.*?)</nav>',
                                 page, re.S)
                self.assertEqual(len(nav), 1)
                self.assertEqual(re.findall(r'<a href="([^"]+)">([^<]+)</a>', nav[0]),
                                 [("/", "Home"), ("/data/pacontacts.html", "Contacts")])
                self.assertNotIn("<table", page.partition(nav[0])[0].lower())
                self.assertIn("/legacy-archive.css", page)
                if path == "data/2005/RRschedule2005.html":
                    self.assertEqual(page.lower().count("<table"), 2)
                    self.assertIn("2006 Road Race Schedule", page)
                    self.assertIn("2005 Road Race Schedule", page)
                if path == "data/2008/ytfnicoweiler.html":
                    self.assertNotIn("<table", page.lower())
                    self.assertEqual(re.findall(r'/images/2008/DSC_(\d+).jpg', page),
                                     ["4544", "4542", "4535", "4534", "4543"])
                if path == "data/coachlinks.html":
                    self.assertIn("<table", page.partition(nav[0])[2].lower())
                    self.assertIn("PAUSATF Contacts", page)
        self.assertTrue((self.site / "index.html").is_file())

    def test_road_schedule_editions_keep_their_tentative_dates_and_cancellation(self):
        folder = self.site / "data/2005"
        current = (folder / "RRschedule2005.html").read_text()
        earlier = (folder / "rrschedule2005old.html").read_text()
        for page in (current, earlier):
            self.assertEqual(page.count('class="race-scroll"'), 2)
            self.assertEqual(page.count('<th scope="col">'), 12)
        self.assertIn("Hewlett-Packard 10K", earlier)
        self.assertIn("05/14", earlier)
        self.assertIn("04/23", current)
        self.assertIn("Cancelled or possibly postponed", current)
        self.assertIn('href="/data/2006/RR5Kw2006.html"', current)
        self.assertTrue((self.site / "data/2006/RR5Kw2006.html").is_file())
        self.assertIn("Seagate Elite 5K", current)
        self.assertNotIn("Seagate Elite 5K", earlier.split('id="road-2005"')[0])
        self.assertNotIn("Susan B. Anthony", earlier.split('id="road-2005"')[0])
        self.assertEqual(current.split('id="road-2005"')[1], earlier.split('id="road-2005"')[1])

    def test_search_bar_is_on_every_styled_data_page_once(self):
        for page in self.site.rglob("*"):
            if page.suffix.lower() not in {".html", ".htm"} or not page.is_file():
                continue
            path = page.relative_to(self.site)
            data = page.read_bytes()
            expected = path.parts[0] == "data" and b'href="/legacy-archive.css"' in data
            self.assertEqual(data.count(ARCHIVE_BAR.encode()), int(expected), path)
        self.assertTrue((self.site / "data/archive-bar.js").is_file())

    def test_ultra_rules_tables_have_confirmed_column_headers(self):
        page = (self.site / "data/umrules.html").read_text(encoding="utf-8")
        source = (ROOT / "content/data/umrules.html").read_text(encoding="utf-8")
        self.assertNotIn("data-archive-header-row=", source)
        for label in ("Division", "Age range", "Duration", "Minimum distance"):
            self.assertIn(f'<th scope="col">{label}</th>', source)
        tables = re.findall(r"<table\b.*?</table>", page, re.S)
        expected = {
            "Division": (["Division", "Age range"], 6),
            "Minimum distance": (["Duration", "Minimum distance"], 4),
        }
        for label, (headers, data_rows) in expected.items():
            with self.subTest(table=label):
                matching = [table for table in tables if f">{label}</th>" in table]
                if label == "Minimum distance":
                    self.assertEqual(len(matching), 2)
                else:
                    self.assertEqual(len(matching), 1)
                for table in matching:
                    self.assertEqual(re.findall(r'<th scope="col">([^<]+)</th>', table), headers)
                    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
                    self.assertEqual(len(rows), data_rows + 1)
                    for row in rows[1:]:
                        self.assertEqual(row.count("<td>"), len(headers))
        team_list = re.findall(r'<ul id="team-divisions"[^>]*>(.*?)</ul>', page, re.S)
        self.assertEqual(len(team_list), 1)
        self.assertEqual(re.findall(r"<li>([^<]+)</li>", team_list[0]), ["MEN", "WOMEN", "MIXED"])

    def test_biography_indexes_publish_column_headers(self):
        archive_header = (
            '<th data-archive-cell scope="col">Name</th>'
            '<th data-archive-cell scope="col">Date Bio<br>Entered</th>'
        )
        style_preserving_header = (
            '<th data-archive-cell scope="col" '
            'style="font-weight: normal; text-align: left">Name</th>'
            '<th data-archive-cell scope="col" '
            'style="font-weight: normal; text-align: left">Date Bio<br>Entered</th>'
        )
        for path, expected_header, count in (
            ("BioMW.html", archive_header, 1),
            ("BioOM.html", archive_header, 1),
            ("BioSMW.html", style_preserving_header, 2),
        ):
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                self.assertEqual(page.count(expected_header), count)

    def test_legacy_archive_tables_publish_accessible_headers(self):
        money = (self.site / "data/2002/LDRMoneyBrkdwnTeam.html").read_text(encoding="utf-8")
        column_header = '<TH scope="col" style="font-weight: normal; text-align: left">'
        row_header = '<TH scope="row" style="font-weight: normal">'
        self.assertEqual(money.count(column_header), 6)
        self.assertEqual(money.count(row_header), 6)

        results = (self.site / "data/2006/YXCOct29Results.html").read_text(encoding="utf-8")
        result_header = (
            '<TR><TH scope="col">Place</TH><TH scope="col">Athlete</TH>'
            '<TH scope="col">Club</TH><TH scope="col">Time</TH></TR>'
        )
        self.assertEqual(results.count(result_header), 3)

        masters = (self.site / "data/2007/MastersGames.html").read_text(encoding="utf-8")
        masters_row_header = (
            '<th scope="row" style="margin: 0pt 0pt 0.4em; '
            'font-size: 12px; text-align: left">'
        )
        presentation_table = (
            '<table role="presentation" border="0" cellpadding="0" '
            'cellspacing="0" height="100%" width="219">'
        )
        self.assertEqual(masters.count(masters_row_header), 2)
        self.assertEqual(masters.count(presentation_table), 2)

        forms = (self.site / "data/formssanctions.html").read_text(encoding="utf-8")
        empty_table = (
            '<table width="64" border="1" cellspacing="2" cellpadding="0"></table>'
        )
        layout_table = (
            '<table role="presentation" width="733" border="0" '
            'cellspacing="5" cellpadding="0">'
        )
        self.assertNotIn(empty_table, forms)
        self.assertIn(layout_table, forms)

    def test_coaching_pages_publish_schedule_column_headers(self):
        pages = (
            ("yca.html", ["Presentation", "Presenter", "Format"]),
            ("ytf2014sched.results1.html", [
                "DATE", "DAY(S)", "EVENT/MEET", "LOCATION", "CONTACT", "CONTACT INFO", "MEET INFO", "RESULTS",
            ]),
        )
        for path, expected in pages:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                headers = [
                    re.sub(r"<[^>]+>", "", header).strip()
                    for header in re.findall(r'<th[^>]*scope="col"[^>]*>(.*?)</th>', page, re.S)
                ]
                for label in expected:
                    self.assertIn(label, headers)
                self.assertEqual(page.count('<th data-archive-cell scope="col"'), len(expected))

        coach_index = (self.site / "indexcoach.html").read_text(encoding="utf-8")
        self.assertIn(
            '<table width="564" border="1">\n<tr>\n<td colspan="3">\n'
            '<table role="presentation" width="540"',
            coach_index,
        )
        self.assertEqual(coach_index.count('<th scope="col" align="left">'), 12)

    def test_coach_directory_has_presentation_layout_and_column_headers(self):
        page = (self.site / "data/coachlist06.html").read_text(encoding="utf-8")
        source = (ROOT / "content/data/coachlist06.html").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"<table\b", source, re.I)), 4)
        self.assertEqual(len(re.findall(r'<table\b[^>]*role="presentation"', source, re.I)), 3)
        self.assertEqual(len(re.findall(r'<table\b[^>]*role="presentation"', page, re.I)), 3)
        headers = ["name", "school or club", "e-mail address"] * 4
        self.assertEqual(re.findall(r'<th scope="col">([^<]+)</th>', source), headers)
        self.assertEqual(re.findall(r'<th scope="col">([^<]+)</th>', page), headers)

    def test_modesto_schedule_keeps_field_locations_and_running_information(self):
        page = (self.site / "data/2007/tf07modestorelays.html").read_text()
        for key, last_column, count in [("field", "Location", 13), ("running", "Information", 24)]:
            with self.subTest(section=key):
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                table = page.split(f'<table aria-labelledby="{key}">')[1].split("</table>")[0]
                self.assertEqual(re.findall(r'<th scope="col">(.*?)</th>', table),
                                 ["Event Time", "Event", "Minimum Mark", "Classification", last_column])
                rows = re.findall(r"<tr>(.*?)</tr>", table.split("<tbody>")[1])
                self.assertEqual(len(rows), count)
                for row in rows:
                    self.assertEqual(row.count("<td>"), 4)
                    self.assertEqual(row.count('<th scope="row">'), 1)

    def test_combined_youth_pages_keep_both_navigation_sections(self):
        folder = self.site / "data/2007"
        for name in ("ytfpafield07", "ytfpr61007", "ytfreg14jophotos07", "ytfrelease52407", "ytfrelease52507"):
            with self.subTest(page=name):
                page = (folder / f"{name}.html").read_text(encoding="utf-8")
                sections = re.findall(r'<nav class="archive-links"[^>]*>(.*?)</nav>', page, re.S)
                self.assertEqual(len(sections), 2)
                first = "/indexyouth.html" if name == "ytfreg14jophotos07" else "/"
                for section, home in zip(sections, (first, "/")):
                    self.assertEqual(re.findall(r'href="([^"]+)"', section), [home, "/data/pacontacts.html"])
                    self.assertTrue((self.site / home.lstrip("/")).exists())

    def test_contact_redirect_and_fallback_use_the_same_https_destination(self):
        page = (self.site / "data/pacontacts.html").read_text(encoding="utf-8")
        destination = "https://www.pausatf.org/pausatf-contacts/"
        self.assertIn(f'content="0;url={destination}"', page)
        self.assertIn(f'href="{destination}"', page)
        self.assertNotIn("<script", page.replace(ARCHIVE_BAR, ""))

    def test_news_notices_are_readable_without_filtering(self):
        page = (self.site / "data/news.html").read_text(encoding="utf-8")
        links = Links()
        links.feed(page)
        self.assertEqual([key for key in links.ids if re.fullmatch(r"news-\d+", key)],
                         [f"news-{n}" for n in range(1, 1468)])
        self.assertEqual(page.count("original page unavailable"), 4)
        self.assertIn('<div id="news-filters" hidden>', page)
        self.assertEqual(set(re.findall(r'data-topic="([^"]+)"', page)),
                         set(re.findall(r'<option value="([^"]+)"', page)))
        self.assertIn("/data/2011/paboaagenda3.15.11.pdf", links.anchors)
        self.assertIn("/data/2009/RRResults2009.html", links.anchors)
        self.assertIn("/road-racing/", links.anchors)
        self.assertNotRegex(page, r'(?i)(?:href="file:|/data/data/|href="/index[a-z]*\.html|<font\b|<table\b)')
        for href in links.anchors:
            self.assertRegex(href, r"^(?:https://[^/]+|/(?!/)|#)")
        for asset in ("news-filter.js", "rrldrbanquetweb.jpg", "tfolympics.png"):
            self.assertIn(f'"/data/{asset}"', page)
            self.assertTrue((self.site / "data" / asset).is_file())

    def test_homepage_news_destinations_survive_publication(self):
        def page_links(path):
            links = Links()
            source = (self.site / path).read_text(encoding="utf-8")
            links.feed(source)
            self.assertNotRegex(source, r'<a\b[^>]*href="[^"]+"[^>]*>\s*</a>')
            for href in links.anchors:
                self.assertNotRegex(href, r"(?i)^(?:\.\./Users/|/www\.|/usatf\.org/|file:)")
            return links

        profiles = page_links("index1.10.10.html")
        youth = Links()
        youth.feed((self.site / "indexyouth2009Archive.html").read_text(encoding="utf-8"))
        for section in ("joxc-profiles", "joxc-media"):
            self.assertIn("/indexyouth2009Archive.html#" + section, profiles.anchors)
            self.assertEqual(youth.ids.count(section), 1)
        self.assertIn("/data/2009/yxcjochampsarticle2.html", profiles.anchors)
        self.assertIn("/data/2012/youth/ytjperfalldays.pdf", page_links("indexb.html").anchors)

        news = (self.site / "data/news.html").read_text(encoding="utf-8")
        for path in ("index1.30.12.html", "index1.30b.html"):
            links = page_links(path)
            self.assertIn("https://goldenwestinvitational.org/", links.anchors)
            self.assertIn("https://www.facebook.com/pausatf", links.anchors)
            for number, host in ((557, "www.usatf.org"), (567, "marathonguide.com"),
                                 (579, "www.runblogrun.com"), (580, "www.rrca.org")):
                entry = news.split(f'id="news-{number}"')[1].split("</li>")[0]
                destination = entry.split('href="')[1].split('"')[0]
                self.assertTrue(destination.startswith("https://" + host + "/"))
                self.assertIn(destination, links.anchors)

    def test_racewalk_schedule_keeps_dates_and_links_to_reno_results(self):
        schedule = self.site / "data/2004/RWSchedule2004.html"
        page = schedule.read_text(encoding="utf-8")
        links = Links()
        links.feed(page)
        sections = "feb mar apr may jun jul aug sep oct nov dec int".split()
        self.assertEqual(links.ids, sections)
        self.assertEqual({href for href in links.anchors if href.startswith("#")},
                         {"#" + section for section in sections})
        self.assertEqual(len(re.findall(r"<strong>\d+/", page)), 38)
        self.assertIn("7/11 Capitol Mile", page)
        self.assertIn("(tentative)", page)
        self.assertIn("This event may be cancelled", page)
        self.assertNotIn("RWapp2004-07-24.pdf", links.anchors)
        for name in ("RWRes2004-07-24pa.html", "RWRes2004-07-24ag.html", "RWapp2004-08-15.html"):
            self.assertIn(name, links.anchors)
            self.assertTrue((schedule.parent / name).is_file())

    def test_youth_age_guides_keep_season_rules_and_events(self):
        events = []
        for name, year, births in (
            ("ytfagegroups2011", 2011, ["2003+*", "2001-2002", "1999-2000", "1997-1998", "1995-1996", "1993-1994**"]),
            ("ytfagegroups", 2012, ["2004+*", "2002-2003", "2000-2001", "1998-1999", "1996-1997", "1994-1995**"]),
        ):
            page = (self.site / "data" / (name + ".html")).read_text()
            self.assertIn(f"For the calendar year {year}", page)
            self.assertEqual("Per USATF Rule 300.1" in page, year == 2012)
            self.assertEqual("beginning at the Pacific Association/Junior Olympic" in page, year == 2011)
            self.assertIn("This extended eligibility does not apply to cross country events", page)
            self.assertEqual(page.count('<th scope="col">'), 4)
            self.assertEqual(page.count('<th scope="row">'), 12)
            self.assertNotIn("<td scope=", page)
            self.assertIn('<th scope="row">*Sub Bantams</th><td>2000 meters</td>', page)
            self.assertIn('<th scope="row">Bantams</th><td>3000 meters</td>', page)
            distances = [f"{km}000 meters" for km in (2, 3, 3, 4, 5, 5)]
            self.assertEqual(re.findall(r"<td>([^<]+)</td>", page), births + distances)
            self.assertEqual(page.count("<h3>"), 6)
            events.append(page.split("<h3>", 1)[1].split('<h2 id="cross-country">')[0])
        self.assertEqual(events[0], events[1])

    def test_junior_olympics_editions_share_all_results_and_link_to_each_division(self):
        pages = ["ytfperflista.html", "ytfperflistb.html", "data/2008/ytfperflist.html"]
        results = []
        for path in pages:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertEqual(page.count('<p class="jo-entry">'), 834)
                self.assertEqual(page.count("<h3>"), 87)
                self.assertEqual(page.count('<th scope="row">'), 4)
                self.assertEqual(page.count("<table"), 1)
                self.assertNotIn("<font", page)
                targets = re.findall(r'<h2><a name="([^"]+)">', page)
                self.assertEqual(targets, ["Young Men", "Intermediate Boys", "Young Women", "Intermediate Girls"])
                self.assertEqual(re.findall(r'href="#([^"]+)"', page), targets)
                self.assertEqual("Jump to:" in page, path.startswith("data/"))
                self.assertNotIn("pausatf-legacy-analytics.js", page)
                results.append(page.split("</nav>")[-1].split("</main>")[0])
        self.assertEqual(len(set(results)), 1)

    def test_result_links_name_the_event_and_match_the_page_title(self):
        index = (self.site / INDEX).read_text(encoding="utf-8")
        self.assertNotIn(">Results</a>", index)
        for path, title in [
            ("1997/15K97.html", "1997 Reno Air 15K Results"),
            ("1997/30K97.html", "1997 Clarksburg 30K Results"),
            ("1997/XCNat97.html", "1997 USATF Cross Country Championships Results"),
            ("1998/15K98.html", "1998 Reno Air Showdown 15K Race Preview and Prize Purse"),
            ("1998/15K98ag.html", "1998 Reno Air 15K Team Results"),
        ]:
            with self.subTest(path=path):
                self.assertIn(f'href="{path}">{title}</a>', index)
                page = (self.site / "data" / path).read_bytes()
                self.assertIn(f"<title>{title}</title>".encode(), page)
        cross_country = (self.site / "data/1997/XCNat97.html").read_bytes()
        self.assertNotIn(b"\x00", cross_country)
        self.assertIn(b"December 7 1997", cross_country)

    def test_fixed_width_results_are_readable_and_keyboard_scrollable(self):
        for path, lines, appeals in (
            ("1996/MarMen.html", 1663, True),
            ("1997/10KA97.html", 857, True),
            ("1997/13M97.html", 1040, True),
            ("1997/26M97.html", 1617, False),
            ("1997/XCNat97.html", 802, False),
            ("1998/12K98ag.html", 349, True),
        ):
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                self.assertNotRegex(page, r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ufffd]")
                self.assertEqual(page.count('<h1 id="race">'), 1)
                regions = re.findall(
                    r'<div class="race-scroll" role="region" aria-labelledby="(\w+)" tabindex="0">\s*'
                    r'<pre class="race-text">(.*?)</pre>\s*</div>', page, re.S,
                )
                labels = ["men", "women"] if path.startswith("1998/") else ["race"]
                self.assertEqual([label for label, _ in regions], labels)
                for label in labels:
                    self.assertIn(f'id="{label}"', page)
                self.assertEqual(sum(bool(line.strip()) for _, text in regions for line in text.splitlines()), lines)
                self.assertEqual('<aside id="appeals">' in page, appeals)
                self.assertNotIn("<!-- archive:", page)
                if path in ("1996/MarMen.html", "1998/12K98ag.html"):
                    self.assertIn('href="#appeals"', page)

    def test_archive_editions_keep_advancement_rules_and_results_links(self):
        data = self.site / "data"
        for flyer, cutoff, entry in (
            ("YXC1106Flyer.htm", "twenty (20)", "yxc1106entry.pdf"),
            ("yxc1120flyer.html", "twenty-five (25)", "yxc1120entry.pdf"),
        ):
            page = (data / "2005" / flyer).read_text()
            self.assertIn(f"first {cutoff} finishers", page)
            self.assertIn(f'href="/data/2005/{entry}"', page)
        for filename in ("RRResults2007.html", "rrresults2007kat.html"):
            page = (data / "2007" / filename).read_text()
            self.assertIn("Christmas Relays", page)
            self.assertIn("1996 Road Race Results", page)
            self.assertEqual("1994 Road Race Results" in page, filename == "RRResults2007.html")

    def test_static_archive_uses_current_presentation_markup(self):
        obsolete = re.compile(rb"<(?:font|center|big)(?=[\s>])", re.I)
        failures = []
        for page in self.site.rglob("*"):
            if page.suffix.lower() not in {".html", ".htm"} or not page.is_file():
                continue
            if obsolete.search(page.read_bytes()):
                failures.append(str(page.relative_to(self.site)))
        self.assertEqual(failures, [])

    def test_normalized_documents_declare_html_before_the_root(self):
        paths = json.loads((ROOT / "archive-src/normalize-paths.json").read_bytes())
        for path in paths:
            source = (ROOT / "content" / path).read_bytes().lstrip()
            if source.lower().startswith(b"<html"):
                self.fail(f"Missing source doctype in {path}")
            published = (self.site / path).read_bytes()
            self.assertTrue(published.startswith(b"<!DOCTYPE html>"), path)

    def test_archive_has_no_blank_or_break_only_headings(self):
        empty = re.compile(rb"<h([1-6])\b[^>]*>(?:\s|&nbsp;|<br\s*/?>)*</h\1>", re.I)
        blank = [
            str(page.relative_to(self.site))
            for page in self.site.rglob("*")
            if page.suffix.lower() in {".html", ".htm", ".php"} and page.is_file()
            and empty.search(page.read_bytes())
        ]
        self.assertEqual(blank, [])

    def test_biography_headings_name_the_division(self):
        for name, division in (
            ("BioMM.html", "MASTERS MEN 40 - 49"),
            ("BioMW.html", "MASTERS WOMEN 40 - 49"),
            ("BioOW.html", "OPEN WOMEN"),
            ("BioSMW.html", "SENIORS 50 -59"),
            ("BioVMW.htm", "VETERANS 70+"),
            ("BioVMW.html", "VETERANS 70+"),
        ):
            with self.subTest(name=name):
                page = (self.site / "data" / name).read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.I | re.S), [division])
                self.assertEqual(page.count("/images/usatf_bios.gif"), 1)
                self.assertIn('alt="Pacific Association athlete biographies"', page)

    def test_archive_image_headings_have_text_alternatives(self):
        flyer = (self.site / "data/2007/YTFJun09Flyer.html").read_bytes()
        self.assertIn(b'alt="USA Track &amp; Field"', flyer)
        prix = (self.site / "data/2007/tfgrandprix2007.html").read_bytes()
        self.assertEqual(prix.lower().count(b"<h2"), 1)
        self.assertIn(b'alt="2007 Track and Field Grand Prix standings as of May 23"', prix)

    def test_yui_examples_and_articles_use_local_assets(self):
        for path in (
            "data/2007/TFpaIAAFWorlds.html", "data/2007/YXCPAChamps07.html",
            "data/2007/nikecharity.html", "data/test-pausatf.html", "data/test5.html", "test.html",
        ):
            with self.subTest(path=path):
                page = (self.site / path).read_text()
                self.assertNotIn("yui.yahooapis.com", page)
                self.assertIn('href="/legacy-archive.css"', page)
                for asset in re.findall(r'<(?:link|script|img)\b[^>]* (?:src|href)="([^"]+)"', page):
                    self.assertTrue(asset.startswith("/"), asset)
                    self.assertTrue((self.site / asset.lstrip("/")).is_file(), asset)
        demo = (self.site / "data/test5.html").read_text()
        self.assertEqual(demo.count("<img "), 5)
        for panel in ("tabone", "tabtwo", "tabthree"):
            self.assertIn(f'href="#{panel}"', demo)
            self.assertIn(f'id="{panel}"', demo)
        self.assertIn("By Mark Winitz", (self.site / "test.html").read_text())

    def test_repaired_document_heads_supply_one_title_and_match_index(self):
        index = (self.site / INDEX).read_text(encoding="utf-8")
        for path, title in (
            ("2003/TrkMeetApr26.html", "Cal Invitational Results | April 25–26, 2003"),
            ("2003/BOAAgenda20030503.htm", "Pacific Association Board of Athletics Meeting | May 20, 2003"),
            ("2005/MTFresults071605.html", "Pacific Association Masters Track and Field Championships | July 16, 2005"),
            ("2005/YTF0521results.html", "Tom Moore Youth Track Classic Results | May 21, 2005"),
            ("2007/paselect.html", "Pacific Association Selected for National Championships | December 2007"),
            ("2009/2009XCscheduledetailed.htm", "2009 Pacific Association Cross Country Grand Prix Schedule"),
            ("test5.html", "YUI Grid Builder and ImageLoader with TabView Example"),
        ):
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                self.assertEqual(page.lower().count("<!doctype"), 1)
                self.assertEqual(page.lower().count("<head>"), 1)
                self.assertEqual(page.lower().count("<title>"), 1)
                head = page.split("</head>")[0]
                self.assertNotIn("<body", head.lower())
                self.assertIn(f"<title>{title}</title>", unescape(head))
                self.assertIn(f'href="{path}">{title}</a>', unescape(index))

    def test_club_directories_keep_their_own_entries_and_sort_destinations(self):
        for filename, count, route in (("indexclubs.php", 138, "data/clubs.php"),
                                       ("indexclubs2.php", 138, "data/clubs.php"),
                                       ("indexclubsa.php", 144, "indexclubsa.php")):
            with self.subTest(directory=filename):
                page = (self.site / filename).read_text()
                self.assertEqual(page.count("<table"), 1)
                self.assertIn('role="region" aria-labelledby="directory" tabindex="0"', page)
                self.assertEqual(page.count('<th scope="col">'), 6)
                self.assertIn(f'href="{route}?sort=club_no"', page)
                self.assertIn(f'href="{route}?sort=roster"', page)
                rows = re.findall(r"<tr>(.*?)</tr>", page.split("<tbody>")[1], re.I | re.S)
                self.assertEqual(len(rows), count)
                for row in rows:
                    self.assertEqual(row.count('scope="row"'), 1)
                    self.assertIn(f'href="{route}?club_no=', row)
                    self.assertEqual(row.lower().count("<td>"), 5)

    def test_club_links_resolve_in_the_published_archive(self):
        for filename in ("indexclubs.html", "indexclubs.php", "indexclubsa.php", "data/Clubs/startclub.html"):
            with self.subTest(page=filename):
                page = (self.site / filename).read_text()
                self.assertNotIn("<!-- archive:", page)
                links = Links()
                links.feed(page)
                self.assertIn("/legacy-archive.css", links.styles)
                for url in links.anchors | links.styles | set(re.findall(r'<img src="([^"]+)"', page)):
                    if "://" in url:
                        continue
                    path, _, fragment = url.partition("#")
                    target = self.site / (path.lstrip("/").partition("?")[0] or "index.html")
                    self.assertTrue(target.is_file(), url)
                    if fragment:
                        self.assertIn(f'id="{fragment}"', target.read_text())

    def test_all_declared_mirrors_match_their_canonical_file(self):
        with (ROOT / "archive-src/aliases.csv").open(encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source):
                with self.subTest(path=row["public_path"]):
                    mirror = self.site / row["public_path"]
                    canonical = self.site / row["canonical_path"]
                    self.assertEqual(mirror.read_bytes(), canonical.read_bytes())

    def test_shared_headers_preserve_document_languages_and_titles(self):
        for path, title, count in [
            ("indexpa11.16.10.html", "Pacific Association USATF", 1),
            ("indexyouthX.html", "PA Youth Cross Country &amp; Track and Field", 1),
            ("data/2007/YTFMar24Results.html", "C. A. Track Club Youth Meet Results, March 24, 2007", 2),
        ]:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:head ", page)
                self.assertEqual(page.lower().count("<!doctype"), 1)
                self.assertIn(f"<title>{title}</title>", page)
                self.assertEqual(page.lower().count('<html lang="en"'), count)

    def test_meet_calendars_have_one_scrollable_table_and_no_duplicate_document(self):
        for path, columns, rows in (
            ("2007/ytfschedule2007.html", 3, 29),
            ("2008/xcschedule2008.html", 3, 8),
            ("2008/XCResults2008.html", 5, 8),
        ):
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                for tag in ("html", "head", "title", "body", "table"):
                    self.assertEqual(len(re.findall(fr"<{tag}\b", page, re.I)), 1, tag)
                self.assertNotRegex(page, r"(?i)<(?:font|center)\b|<!-- archive:")
                self.assertIn('role="region" aria-labelledby="season" tabindex="0"', page)
                self.assertIn('id="season"', page)
                self.assertEqual(page.count('<th scope="col">'), columns)
                self.assertEqual(page.count('<th scope="row">'), rows)

    def test_youth_schedule_retains_notices_flyers_and_results(self):
        page = (self.site / "data/2007/ytfschedule2007.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("CANCELLED Pinole Valley Relay All Comer Meet"), 1)
        self.assertIn("You must go to Clovis HS to compete.", page)
        self.assertIn("Must qualify at local meet first", page)
        self.assertIn("Track Meet Results Previous Years", page)
        links = Links()
        links.feed(page)
        for path in ("2007/YTFMay12Flyer.html", "2007/ytfsummerclinic.pdf", "2007/ytfreg14sched07.pdf",
                     "2007/ytftommoore.txt", "2005/YTFResults2005.html"):
            self.assertIn("/data/" + path, links.anchors)
            self.assertTrue((self.site / "data" / path).is_file(), path)

    def test_youth_pages_publish_one_copyright_and_keep_story_navigation(self):
        for name in ("indexyouth.old.html", "indexyouth.03.10.10.html", "yca.html", "tents.html"):
            with self.subTest(name=name):
                page = (self.site / name).read_text(encoding="utf-8")
                self.assertEqual(page.count('<footer id="ft">'), 1)
                self.assertEqual(unescape(page).count("Copyright PA/USATF©2010 All Rights Reserved."), 1)
        for article in ("ytfarizonainvite", "ytfbsharprelaysa", "ytfbsharprelaysb",
                        "ytftrinitywilson", "ytfumojainvite"):
            with self.subTest(article=article):
                page = (self.site / "data/2008" / (article + ".html")).read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:youth-story-navigation", page)
                if article.startswith("ytfbsharp"):
                    self.assertEqual(page.count("Things Sharpen-up at the B-Sharp Relays</b>"), 1)
                    self.assertIn("/images/2008/kyliepalacio.jpg", page)
                links = Links()
                links.feed(page)
                self.assertTrue({"/", "/data/pacontacts.html"} <= links.anchors)

    def test_legacy_typography_preserves_preformatted_event_text(self):
        flyer = (self.site / "data/2006/YTFApr22Flyer.html").read_text(encoding="utf-8")
        self.assertIn("Ribbons will be awarded to all finishers.  \n", unescape(flyer))
        relay = (self.site / "data/1997/Relay.html").read_text(encoding="utf-8")
        self.assertNotRegex(relay, r"(?i)</?(?:font|center)\b")
        self.assertIn("SEMICON RELAY AT\nTHE SAN FRANCISCO MARATHON", relay)

    def test_youth_pages_keep_navigation_without_retired_layout_assets(self):
        for path in ("indexyouthX.html", "indexyouth2.18.10.html", "indexyouth3.2.10.html", "indexyouth.old.html"):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertNotIn("yahooapis.com", page)
                self.assertNotIn("YAHOO.", page)
                self.assertIn('href="/menuExpandable2.css"', page)
                if path == "indexyouthX.html":
                    self.assertIn('href="/pastylesheetyouth.css"', page)
                else:
                    self.assertIn('class="youth-track"', page)
                    self.assertIn('href="/legacy-archive.css"', page)
                self.assertIn('id="doc4"', page)

    def test_2010_youth_news_editions_preserve_dated_announcements(self):
        for path, count, feature in [
            ("indexyouth2.18.10.html", 11, "2009 JO Cross Country Championships Slideshow"),
            ("indexyouth3.2.10.html", 18, "March 2, 2010"),
            ("indexyouth.old.html", 15, "Trinity Wilson"),
        ]:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                news = page.split("<h2>2010 News</h2>", 1)[1].split("</section>", 1)[0]
                self.assertEqual(news.count("<li><strong>"), count)
                self.assertIn(feature, page)
                self.assertEqual("Jan. 8:" in news, path != "indexyouth.old.html")
                self.assertEqual("March 1:" in news, path != "indexyouth2.18.10.html")
                for target in ("rw6youths", "mtfschedule2010", "youth/youthkatienelms", "youth/yxcchairneeded"):
                    self.assertIn(f'href="/data/2010/{target}.html"', news)
                for obsolete in ("file:", "<font", "Read more...", "Quick Link", "<!-- archive:"):
                    self.assertNotIn(obsolete, page)

    def test_legacy_page_fragments_are_unique(self):
        pages = (
            "data/scoresheet.html", "data/scoresheet2009.html", "data/tfannouncements.html",
            "data/marathon09.html", "data/2004/2004MastersTwilight.html",
            "data/2007/RW072107results.html", "indexjs.html",
            "data/2008/officials/test.html", "data/2008/XCGGP2008pics.html",
        )
        for path in pages:
            with self.subTest(path=path):
                links = Links()
                links.feed((self.site / path).read_text(encoding="utf-8"))
                self.assertTrue(links.ids)
                self.assertEqual(len(links.ids), len(set(links.ids)))

    def test_2008_archive_navigation_and_gallery(self):
        page = (self.site / "indexjs.html").read_text()
        self.assertNotIn("Documents%20and%20Settings", page)
        self.assertEqual(page.count("<summary "), 9)
        self.assertIn('href="/indextf.html"', page)
        elite = (self.site / "indexelite4.18.11.html").read_text()
        self.assertNotIn('href="file:', elite)
        self.assertTrue((self.site / "indextf.html").is_file())
        gallery = (self.site / "data/2008/XCGGP2008pics.html").read_text()
        self.assertEqual(gallery.count("<figcaption>"), 17)
        self.assertIn('src="xc-gallery.js"', gallery)
        self.assertTrue((self.site / "data/2008/xc-gallery.js").is_file())

    def test_2008_youth_archive_preserves_sections_and_schedule_navigation(self):
        page = (self.site / "data/2008/youth08archives.html").read_text(encoding="utf-8")
        links = Links()
        links.feed(page)
        for key, entries in [("stories", 55), ("news", 70)]:
            self.assertIn(f"#{key}", links.anchors)
            self.assertEqual(links.ids.count(key), 1)
            section = page.partition(f'<section aria-labelledby="{key}">')[2].partition("</section>")[0]
            self.assertIn(f'<h2 id="{key}">', section)
            self.assertEqual(section.count("<li>"), entries)
        photos = re.findall(r'<img src="([^"]+)"', page)
        self.assertEqual(len(set(photos)), 22)
        for photo in photos:
            self.assertTrue((self.site / photo.lstrip("/")).is_file(), photo)
        for schedule in ["ytfschedule2008.html", "yxc2008schedule.html"]:
            href = f"/data/2008/{schedule}"
            self.assertIn(href, links.anchors)
            self.assertTrue((self.site / href.lstrip("/")).is_file(), href)
        self.assertNotIn("<font", page.lower())
        self.assertNotIn("<table", page.lower())

    def test_officials_recertification_editions(self):
        data = self.site / "data"
        letter = (data / "2005/officialrecertification.html").read_text(encoding="utf-8")
        self.assertEqual(letter, (data / "2004/2005/officialrecertification.html").read_text(encoding="utf-8"))
        self.assertIn("<h1>Officials Recertification, 2004–2005</h1>", letter)
        self.assertNotIn("Click Here", letter)
        self.assertIn("unavailable", letter)
        for key, columns in [("clinics", 6), ("reviews", 4)]:
            with self.subTest(section=key):
                self.assertIn(f'href="#{key}"', letter)
                self.assertIn(f'<h2 id="{key}">', letter)
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', letter)
                table = letter.partition(f'<table aria-labelledby="{key}">')[2].partition("</table>")[0]
                self.assertEqual(table.count('<th scope="col">'), columns)
                self.assertEqual(table.count('<th scope="row">'), 12)
                self.assertEqual(table.count("<td>"), 12 * (columns - 1))
        self.assertIn("Feb. 12?", letter)
        self.assertIn("Master Combined Events Referee", letter)
        update = (data / "officialrecertification.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Officials Recertification, 2007</h1>", update)
        self.assertIn('href="/data/pacontacts.html"', update)
        self.assertIn('href="/data/2007/offrecert07.pdf"', update)
        self.assertTrue((data / "2007/offrecert07.pdf").read_bytes().startswith(b"%PDF-"))

    def test_2008_officials_calendar(self):
        folder = self.site / "data/2008/officials"
        calendar = (folder / "test.html").read_text()
        self.assertIn('id="Print_Area"', calendar)
        self.assertIn('href="tfcal08.mht"', calendar)
        self.assertTrue((folder / "tfcal08.mht").is_file())
        self.assertEqual(calendar.count('<th scope="row">'), 146)
        self.assertEqual(calendar.count('href="mailto:'), 71)
        self.assertEqual(calendar.count('role="region"'), 5)
        self.assertIn("11/11/2008", calendar)

    def test_association_menu_keyboard_controls_and_search_labels(self):
        archive_paths = {}
        for file in (self.site / "data").rglob("*.html"):
            url = "/" + file.relative_to(self.site).as_posix()
            archive_paths.setdefault(url.casefold(), set()).add(url)
        for path, groups, links in (
            ("data/1999/index2005c4.html", 7, 63),
            ("data/1999/index2005f2.html", 7, 63),
            ("data/2007/index.html", 12, 87),
            ("data/2007/jeffT-save/index.html", 12, 87),
        ):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                menu = page.split('class="association-nav"')[1].split("</nav>")[0]
                self.assertEqual(menu.count("<details"), groups)
                self.assertEqual(menu.count("<summary "), groups)
                self.assertEqual(menu.count("<a href="), links)
                for destination in re.findall(r'href="(/data/[^"?]+\.html)"', menu):
                    if destination.casefold() in archive_paths:
                        self.assertIn(destination, archive_paths[destination.casefold()])
                self.assertNotIn("accesskey=", page.lower())
                self.assertNotIn("menuExpandable2.js", page)
                self.assertNotIn("initializeMenu", page)
                if path.startswith("data/2007/"):
                    self.assertNotRegex(page, r'<table\b(?! role="presentation")')
        self.assertNotIn("accesskey=", (self.site / "data/faq.html").read_text(encoding="utf-8").lower())

        for path in ("data/2007/index.html", "index1.10.10.html", "index1.30.12.html",
                     "index1.30b.html", "index8-23-09.html", "indexpa11.16.10.html", "indexpa11.24.10a.html"):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertEqual(page.count('id="archive-search"'), 1)
                self.assertRegex(page, r'<label[^>]* for="archive-search">[^<]*PAUSATF Site</label>')
                self.assertRegex(page, r'<input id="archive-search"[^>]*name="query"')

    def test_youth_menus_use_native_controls_and_unique_fragments(self):
        menu = re.compile(
            r'<details class="youth-menu">\s*<summary id="([a-z]+)Actuator">[^<>]+</summary>'
            r'\s*<ul id="\1Menu">(.*?)</ul></details>',
            re.S,
        )
        catalog = json.loads((ROOT / "archive-src/youth-menus.json").read_bytes())
        editions = {}
        for layout in catalog["navigation"]:
            expected = [key.partition("-")[0] for key in layout["items"] if key in catalog["menus"]]
            for path in layout["pages"]:
                editions[path] = expected
        self.assertEqual(len(editions), 46)
        self.assertEqual(editions["indexyouthCSS.html"], ["tf", "xc", "info", "meetings", "links"])
        self.assertEqual(editions["yfxcountry2010.html"], ["tf", "archive", "info", "links"])
        for path, expected in editions.items():
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                groups = menu.findall(page)
                self.assertEqual([name for name, _ in groups], expected)
                for name, links in groups:
                    self.assertIn('<a href="', links)
                    self.assertEqual(page.count(f'id="{name}Menu"'), 1)
                    self.assertEqual(page.count(f'id="{name}Actuator"'), 1)
                self.assertEqual(page.count('<nav class="youth-nav"'), 1)
                self.assertNotIn("initializeMenu", page)
                self.assertNotIn("menuExpandable2.js", page)
                self.assertNotIn("accesskey=", page)

    def test_spring_youth_editions_keep_news_and_resolvable_navigation(self):
        for suffix in ("2.html", "2007.html", "4.php", "5.php", "6.php"):
            with self.subTest(edition=suffix):
                page = (self.site / "data" / ("youthindex" + suffix)).read_text()
                self.assertNotRegex(page, r"(?i)<(?:table|font)\b|<!-- archive:")
                self.assertEqual(page.count('<nav class="youth-nav"'), 1)
                self.assertEqual(page.count("<li>"), 8)
                self.assertIn("PA Communication Intern Opps", page)
                self.assertIn("Cleared Background Check List", page)
                if suffix.endswith(".php"):
                    self.assertIn("YouthFlash2.swf", page)
                    self.assertEqual("tori-anim.gif" in page, suffix != "5.php")

    def test_youth_index_photos_and_news_survive_the_archive_build(self):
        for suffix in (".html", "2007x.html", "2.html", "2007.html", "4.php", "5.php", "6.php"):
            with self.subTest(edition=suffix):
                page = (self.site / ("data/youthindex" + suffix)).read_text()
                self.assertNotRegex(page, r"(?i)<table\b|<!-- archive:")
                self.assertEqual(page.count("<h1>"), 1)
                links = Links()
                links.feed(page)
                self.assertIn("/legacy-archive.css", links.styles)
                for url in links.anchors | links.styles:
                    if not url.startswith("/"):
                        continue
                    path, _, fragment = url.partition("#")
                    target = self.site / (path.lstrip("/").partition("?")[0] or "index.html")
                    self.assertTrue(target.is_file(), url)
                    if fragment:
                        self.assertIn(f'id="{fragment}"', target.read_text())
                images = re.findall(r'<img [^>]*src="([^"]+)"', page)
                self.assertTrue(images)
                for image in images:
                    self.assertTrue((self.site / image.lstrip("/")).is_file(), image)
                if suffix in (".html", "2007x.html"):
                    self.assertIn("YouthFlash3.swf", page)
                    self.assertIn("PA JO MEET PREVIEW", page)
                    self.assertEqual("Maurice Valentine Jr." in page, suffix == ".html")
                    self.assertIn('href="/data/2007/ytfusatfgrants.html"', page)
                    self.assertNotIn('href="/link.html"', page)
                    self.assertIn('<summary>Pole vault animation</summary>', page)

    def test_youth_banners_and_image_titles_are_local_and_labeled(self):
        for page, count in (
            ("indexyouth.04.12.2010.html", 14),
            ("indexyouth.4.28.2010.html", 17),
            ("indexyouth.html", 23),
            ("yfxcountry2012.html", 23),
        ):
            with self.subTest(page=page):
                markup = (self.site / page).read_text(encoding="utf-8")
                self.assertIn(f'data-banner-count="{count}">PAUSATF Youth Site</a>', markup)
                self.assertEqual(markup.count('src="/data/youth/banner.js"'), 1)
                self.assertIn("Original youth animation (archived Flash file)", markup)
                self.assertNotIn("replayFlash()", markup)
                self.assertNotIn("adBanner1", markup)
                self.assertNotIn("yahooapis.com", markup)
                self.assertNotIn("YAHOO.widget.Layout", markup)
                self.assertEqual(markup.count("<title>PA Youth Cross Country &amp; Track and Field</title>"), 1)

        script = (self.site / "data/youth/banner.js").read_text(encoding="utf-8")
        self.assertNotIn("document.write", script)
        for suffix in ("", 12, 2, 3, 4, 6, 7, 8, 9, 11, 14, 15, 13, *range(16, 26)):
            self.assertTrue((self.site / f"data/youth/youthbannerC{suffix}.jpg").is_file())
        for page, image in (("yca.html", "coachesbannerC2"), ("yfxcountry.html", "xcbannerC1"),
                            ("indexyouth.03.10.10.html", "youthbannerC2")):
            with self.subTest(page=page):
                markup = (self.site / page).read_text(encoding="utf-8")
                self.assertIn(f'src="/data/youth/{image}.jpg"', markup)
                self.assertNotIn("banner.js", markup)
                self.assertTrue((self.site / f"data/youth/{image}.jpg").is_file())

        article = (self.site / "indexyouth.03.10.10.html").read_text(encoding="utf-8")
        headings = re.findall(r'<img src="(/data/youth/patitle\d+.jpg)"[^>]*alt="([^"]+)"', article)
        self.assertEqual([unescape(label) for _, label in headings], [
            "Stories & Profiles", "Schedule at a Glance", "Quick Links", "Latest News", "Latest Updates",
        ])
        for filename, _ in headings:
            self.assertTrue((self.site / filename.lstrip("/")).is_file())

    def test_all_editions_use_the_shared_form_without_spacer_images(self):
        expected = {
            'indexyouth.01.04.2013.html',
            'indexyouth.03.29.2010.html',
            'indexyouth.04.12.2010.html',
            'indexyouth.07.18.2010.html',
            'indexyouth.10.18.2012.html',
            'indexyouth.10.25.2010.html',
            'indexyouth.2.28.2014.html',
            'indexyouth.4.21.2014.html',
            'indexyouth.4.28.2010.html',
            'indexyouth.4.6.2012.html',
            'indexyouth.5.18.2011.html',
            'indexyouth.cynci.html',
            'indexyouth.html',
            'indexyouth111.html',
            'indexyouth4.7.14.html',
            'indexyouth_2011.html',
            'indexyouth_7.28.2010.html',
            'indexyouth_DestroyEverything.html',
            'indexyouth_old.html',
            'indexyouth_twitter.html',
            'yftrackandfield.html',
            'yftrackandfield2011.html',
            'yfxcountry2012.html',
            'youthtrackandfield2012.html',
        }
        pages = set()
        for path in self.site.glob("*.html"):
            page = path.read_bytes()
            if b"youth-newsletter-badge" not in page:
                continue
            pages.add(path.name)
            with self.subTest(path=path.name):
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
        self.assertEqual(pages, expected)

    def test_youth_updates_do_not_nest_each_article_inside_the_previous_one(self):
        for name in ("indexyouth", "indexyouth.2.28.2014", "indexyouth4.7.14", "indexyouth.4.21.2014"):
            with self.subTest(name=name):
                page = (self.site / (name + ".html")).read_text(encoding="utf-8")
                updates = page.split('alt="Latest Updates">', 1)[1].split('alt="Latest News">', 1)[0]
                self.assertNotIn("<divpadding", updates)
                depth = 0
                for tag in re.findall(r"</?div\b[^>]*>", updates):
                    depth += -1 if tag == "</div>" else 1
                    self.assertIn(depth, (-1, 0))
                self.assertEqual(depth, 0)
                # The headline also names its link in the accessibility tree.
                text = []
                parser = HTMLParser()
                parser.handle_data = text.append
                parser.feed(page)
                parser.close()
                headline = "How Wind Assistance Works in T&F"
                self.assertEqual("".join(text).count(headline), 1)
                self.assertEqual(unescape(page).count(f'aria-label="Read More » — {headline}"'), 1)

    def test_youth_schedule_downloads_distinguish_meets_and_formats(self):
        for filename, count in (("ytfschedule2008.html", 25), ("ytfresults2008.html", 2)):
            page = (self.site / "data/2008" / filename).read_text(encoding="utf-8")
            downloads = re.findall(r'<a href="(/data/2008/[^"]+)" aria-label="([^"]+)">([^<]+)</a>', page)
            self.assertEqual(len(downloads), count)
            self.assertEqual(len({label for _, label, _ in downloads}), count)
            for href, label, text in downloads:
                with self.subTest(href=href):
                    target = self.site / href.lstrip("/")
                    self.assertTrue(target.is_file())
                    self.assertTrue(label.startswith(text.strip() + " for "))
                    kind = {".txt": "text", ".pdf": "PDF", ".html": "HTML"}[target.suffix]
                    self.assertTrue(label.endswith(f"({kind})"))

    def test_2011_news_articles_and_cross_country_photo(self):
        news = Links()
        news.feed((self.site / "news.html").read_text(encoding="utf-8"))
        photo = "/data/2006/joxcchamps06.jpg"
        self.assertIn(photo, news.anchors)
        self.assertEqual((self.site / photo.lstrip("/")).read_bytes()[:3], b"\xff\xd8\xff")
        for filename, counts in (("xcschedule2011", [11]), ("offldr", [11, 5]), ("pardoftheyear", [])):
            path = f"/data/2011/{filename}.html"
            with self.subTest(path=path):
                self.assertIn(path, news.anchors)
                page = (self.site / path.lstrip("/")).read_text(encoding="utf-8")
                self.assertIn('href="/legacy-archive.css"', page)
                self.assertNotIn("<script", page.replace(ARCHIVE_BAR, "").lower())
                bodies = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
                self.assertEqual([body.count('<th scope="row">') for body in bodies], counts)
                self.assertEqual(page.count('<th scope="col">'), 3 * len(counts))
                if counts:
                    self.assertIn("Golden Gate Park Open", bodies[0])
                    self.assertIn("9/11", bodies[0])
                else:
                    self.assertIn("September 30, 2011", page)
                    self.assertIn("no longer available", page)

    def test_news_and_results_links_reach_archived_targets(self):
        for filename, targets in (
            ("news.html", ("2006/brandon_hill.htm", "2007/ytfpac07results.txt")),
            ("data/2008/ytfresults2008.html", ("2008/ytfmodesto08.txt",)),
        ):
            links = Links()
            links.feed((self.site / filename).read_text(encoding="utf-8"))
            for target in targets:
                self.assertIn(f"/data/{target}", links.anchors)
                self.assertTrue((self.site / "data" / target).is_file())

        shore = Links()
        shore.feed((self.site / "data/2006/XCSHORE2006.html").read_text(encoding="latin-1"))
        for section in ("AGW", "AGM"):
            self.assertIn(f"#{section}", shore.anchors)
            self.assertEqual(shore.ids.count(section), 1)

    def test_youth_refund_link_ends_before_the_next_meet(self):
        page = (self.site / "indexyouth.html").read_text(encoding="utf-8")
        self.assertNotIn("<font ", page)
        self.assertIn('>Refunds and more info</a></p>', page)
        self.assertIn('PA Youth Track & Field Championships <a href="/data/2014/youth/ytfPAChampsResults.htm"', page)

    def test_youth_bulletins_keep_their_own_stories_and_links(self):
        for name in ("indexyouth.03.10.10", "indexyouth.video", "indexyouth.04.12.2010"):
            with self.subTest(name=name):
                page = (self.site / (name + ".html")).read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:", page)
                self.assertIn("Youth 2009 Cross Country Standings", page)
                self.assertIn("Coaches, Officials &amp; Volunteers Cleared", page)
                self.assertEqual(page.count('href="/data/2010/youth/ytflisakinimaka.html"'),
                                 0 if name.endswith("04.12.2010") else 1)
        coaches = (self.site / "yca.html").read_bytes()
        self.assertNotIn(b"MM_reloadPage", coaches)
        self.assertNotIn(b"initializeMenu(", coaches)

    def test_youth_bulletin_badges_and_descriptive_links(self):
        for page in self.site.glob("indexyouth*.html"):
            self.assertNotRegex(page.read_bytes(), rb'/images/new(?:2ani)?\.gif', page.name)
        for edition, is_new in (("indexyouth.5.18.2011", False), ("indexyouth_twitter", True)):
            page = (self.site / f"{edition}.html").read_text(encoding="utf-8")
            self.assertNotIn("<font ", page)
            self.assertEqual(page.count("<strong>New</strong>"), 5)
            self.assertEqual("<strong>New</strong> Mission Valley Sectional" in page, is_new)
            self.assertIn('href="/data/2011/youth/MVTC_Results.htm"', page)
            self.assertIn('href="/data/2011/youth/qualifiedathletes.html"', page)
            self.assertIn('aria-label="Read More » — Memo to all PAUSATF Coaches"', unescape(page))
        page = (self.site / "indexyouth.4.21.2014.html").read_text(encoding="utf-8")
        self.assertIn('Read now; — A "Thank You!" from Big Valley Meet Director Coach E.', unescape(page))

    def test_december_cross_country_links_keep_each_editions_news(self):
        for edition, badges in (("12.14.2011", 6), ("12012011", 7)):
            page = (self.site / f"indexyouth.{edition}.html").read_text(encoding="utf-8")
            links = page.split('<nav aria-labelledby="xc-quick-links">')[1].split("</nav>")[0]
            self.assertEqual(links.count("<a "), 7)
            self.assertEqual(links.count("<strong>New</strong>"), 4)
            self.assertEqual(page.count("<strong>New</strong>"), badges)
            self.assertNotIn("paxc_quicklinks.jpg", page)
            self.assertNotIn("<font ", page)
            self.assertIn("<h2>Latest News</h2>", page)
            self.assertIn("<h2>Athlete Highlights</h2>", page)
            self.assertIn("Read More » — Palo Alto XC Results", unescape(page))
            self.assertEqual("Region 14 XC Championship Recap" in page, edition == "12.14.2011")

    def test_simplot_photos_keep_their_results(self):
        page = (self.site / "indexyouth.alex.html").read_text(encoding="utf-8")
        self.assertNotIn("/images/simplot_", page)
        self.assertNotIn("<table", page)
        self.assertIn("2010 Simplot Games", page)
        self.assertIn("1:29.41 to 1:29.58", page)
        photos = re.findall(
            r'<figure>\s*<img src="/data/youth/simplot_(\w+)\.jpg" [^>]*alt="[^"]+">\s*'
            r'<figcaption>([^<]+)</figcaption>', page)
        self.assertEqual(photos, [
            ("purvis", "Ashton Purvis 60M US#1 7.36"),
            ("hardiman", "ISC Iesha Hardiman 400M Gold (55.8)"),
            ("catc", "CATC Mens 4x200 US#3"),
        ])

    def test_youth_highlights_retain_media_without_flash_players(self):
        for page in self.site.glob("indexyouth*.html"):
            with self.subTest(page=page.name):
                source = page.read_bytes().lower()
                self.assertNotIn(b"<embed ", source)
                self.assertNotIn(b"application/x-shockwave-flash", source)
                self.assertNotIn(b"new swfobject(", source)
                self.assertNotIn(b"<!-- archive:youth-media", source)

        for page, destination in [
            ("indexyouth.04.12.2010.html", "flotrack.org/video/5193966-"),
            ("indexyouth.old.html", "flotrack.org/video/5193863-"),
            ("indexyouth.5.18.2011.html", "youtube.com/watch?v=YcO5Zjlnt3g"),
            ("indexyouth2009Archive.html", "flickr.com/search/?q=2009+USATF"),
            ("indexyouth033009.html", "flickr.com/search/?q=CIF+2008"),
            ("indexyouth_7.28.2010.html", "/data/2010/youth/espnrise.html"),
        ]:
            with self.subTest(page=page):
                source = (self.site / page).read_text(encoding="utf-8")
                media = re.findall(r'<a class="youth-media" href="([^"]+)"', source)
                self.assertTrue(any(destination in href for href in media))

        for page, movie in [
            ("indexyouth111.html", "2011 bvals 095.mpg"),
            ("indexyouth_2011.html", "greene.mp4"),
            ("yftrackandfield.html", "greene.mp4"),
            ("indexyouth_DestroyEverything.html", "destroyyesterday.mp4"),
            ("indexyouth_twitter.html", "destroyyesterday.mp4"),
        ]:
            with self.subTest(page=page):
                links = Links()
                links.feed((self.site / page).read_text(encoding="utf-8"))
                self.assertIn("/" + movie.replace(" ", "%20"), links.anchors)
                self.assertGreater((self.site / movie).stat().st_size, 0)

    def test_july_youth_archive_keeps_updates_and_news_links(self):
        page = (self.site / "indexyouth_7.28.2010.html").read_text(encoding="utf-8")
        self.assertIn("<h2>Athlete Highlights</h2>", page)
        for heading, count in [("Quick Links", 3), ("Latest Updates", 6), ("Latest News", 10)]:
            section = page.split(f"<h2>{heading}</h2>", 1)[1].split("</ul>", 1)[0]
            self.assertEqual(section.count("<li>"), count, heading)
        links = Links()
        links.feed(page)
        self.assertIn("/data/2010/youth/youthkatienelms.html", links.anchors)
        self.assertIn("http://www.usatffoundation.org/news/2010-2-9.asp", links.anchors)

    def test_march_youth_archive_keeps_stories_and_meet_updates(self):
        page = (self.site / "indexyouth033009.html").read_text(encoding="utf-8")
        self.assertNotIn("<table", page)
        self.assertIn("Stories &amp; Profiles", page)
        self.assertIn("2009 News", page)
        self.assertIn("April 4 - Stockton Saints", page)
        self.assertIn("April 25 - Nor Cal Pacesetters", page)
        self.assertIn("NOT BEEN CANCELLED", page)
        self.assertIn("archived Flash file", page)
        self.assertEqual(page.count("<img "), 8)

    def test_track_editions_publish_their_own_schedule_and_news(self):
        for name, schedule, updates, news in [
            ("yftrackandfield2011", "/data/2011/youth/ytf2011schedresults.html", 39, 23),
            ("youthtrackandfield2012", "/data/2012/youth/ytfschedresults2012.html", 34, 35),
        ]:
            with self.subTest(name=name):
                page = (self.site / (name + ".html")).read_text(encoding="utf-8")
                self.assertIn(f'href="{schedule}">Schedule at a Glance', page)
                self.assertIn('href="/indexyouth.html"', page)
                self.assertIn("archived Flash file", page)
                self.assertIn('href="/youth/youth-event-photography/">YOUTH PHOTOS</a>', page)
                self.assertIn("Stories &amp; Profiles", page)
                self.assertEqual(page.count('<form name="ccoptin"'), 1)
                for heading, count in [("Latest Updates", updates), ("Latest News", news)]:
                    items = page.split(f"<h2>{heading}</h2>", 1)[1].split("</ul>", 1)[0]
                    self.assertEqual(items.count("<a href="), count)
                    self.assertNotIn(">Read more", items)
                for obsolete in ("yahooapis.com", "document.write", "<font", "<!-- archive:"):
                    self.assertNotIn(obsolete, page)

    def test_youth_news_2007_editions_and_photos(self):
        folder = self.site / "data"
        for name, dates, count in (("2007/indexyouth.html", "July 24–31", 5),
                                   ("2007indexyouth.html", "July 24–29", 9)):
            with self.subTest(name=name):
                page = (folder / name).read_text(encoding="utf-8")
                self.assertIn(dates, page)
                self.assertNotRegex(page, r"(?i)<table\b|<!-- archive:|FoundUnload")
                self.assertEqual(page.count("<h1>"), 1)
                self.assertEqual(page.count("DUID=USATF_2007_07_"), 7)
                links = Links()
                links.feed(page)
                for story in ("ytfworlds07.html", "tfusatfjroutdoors07.html", "ytfsorensen07.pdf"):
                    self.assertIn("/data/2007/" + story, links.anchors)
                for url in links.anchors:
                    if url.startswith(("http://", "https://")):
                        continue
                    self.assertTrue(url.startswith("/"), url)
                    self.assertTrue((self.site / (url.lstrip("/") or "index.html")).is_file(), url)
                images = re.findall(r'<img src="(/data/youth/[^"]+)"[^>]+alt="[^"]+"', page)
                self.assertEqual(len(set(images)), count)
                for url in images:
                    self.assertTrue((self.site / url.lstrip("/")).is_file(), url)
        july = (folder / "2007/indexyouth.html").read_text(encoding="utf-8")
        self.assertIn("YouthFlash3.swf", july)
        self.assertIn("Greg Ashman", july)
        annual = (folder / "2007indexyouth.html").read_text(encoding="utf-8")
        self.assertIn("Don Gosney", annual)
        self.assertIn("Doug Speck", annual)
        self.assertIn("BillyMills2007.html", annual)

    def test_youth_procedures_keep_edition_specific_rules_and_shared_schedules(self):
        schedules = []
        for name, count in (("yrules09", 18), ("youthop4.1.09", 19)):
            page = (self.site / f"data/{name}.html").read_text(encoding="utf-8")
            self.assertIn(f"2009 Youth Committee Operating Procedures ({count} items)", page)
            self.assertEqual(page.count("<h1>"), 1)
            items = re.findall(r'<h2 id="item-(\d+)">Item (\d+)', page)
            self.assertEqual(items, [(str(i), str(i)) for i in range(1, count + 1)])
            self.assertEqual("Item 8. Club Insurance" in page, count == 19)
            self.assertIn(f"Item {count}. Parliamentary Authority", page)
            for key in ("one-day", "multi-day", "sub-bantam"):
                self.assertIn(f'href="#{key}"', page)
                self.assertIn(f'<h3 id="{key}">', page)
            schedule = page.split('class="archive-seasons youth-schedules">')[1].split("</div>")[0]
            schedules.append(schedule)
            tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', schedule, re.S)
            self.assertEqual([table.count('<th scope="row">') for _, table in tables], [18, 8, 12, 6, 11, 5])
            for key, table in tables:
                self.assertIn(f'<h4 id="{key}">', schedule)
                self.assertEqual(table.count('<th scope="col">'), 2)
            self.assertIn("3000 meter run finals</th><td>MG, MB, YG, YB, IG, YW</td>", schedule)
            self.assertIn("200 meter dash – 4-8 year old only – 20 minute break", schedule)
            self.assertIn("4 lb. shot put will be used", schedule)
        self.assertEqual(*schedules)

    def test_2008_pac_meet_keeps_its_own_schedule_and_field_order(self):
        page = (self.site / "data/2008/ytfPAC2008info.html").read_text(encoding="utf-8")
        tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        self.assertEqual([key for key, _ in tables],
                         ["saturday-track", "saturday-field", "sunday-track", "sunday-field"])
        for (key, table), width in zip(tables, (2, 6, 2, 7)):
            self.assertIn(f'href="#{key}"', page)
            start = "9:00 am" if width == 2 else "8:30 am"
            self.assertRegex(page, f'<h4 id="{key}">[^<]+{start}</h4>')
            self.assertEqual(table.count('<th scope="col">'), width)
            self.assertEqual(table.count('<th scope="row">'), 11 if width == 2 else 0)
            self.assertEqual(table.count("<td>"), 11 if width == 2 else 6 * width)
        self.assertIn("3000 meter run finals</th><td>MG, MB, YG, YB, IG, IB, YW</td>", tables[0][1])
        self.assertIn("<tr><td>YB</td><td></td><td></td><td>YM</td><td></td><td></td></tr>", tables[1][1])
        self.assertIn("Mini Jav**", tables[3][1])
        self.assertIn("Triple jump to start after completion of the long jump", page)

    def test_youth_menu_destinations_stay_local(self):
        for path, destination in [
            ("indexyouth.4.6.2012.html", "indexyouth033009.html"),
            ("youthtrackandfield2012.html", "indexyouth033009.html"),
            ("indexyouth033009.html", "data/2008/ytflists2008.html"),
            ("data/2007/indexyouth.html", "data/2007/youthannouncements.html"),
        ]:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertIn(f'href="/{destination}"', page)
                self.assertTrue((self.site / destination).is_file())

    def test_youth_archive_titles_describe_the_linked_pages(self):
        index = (self.site / "data/index.html").read_text(encoding="utf-8")
        for name, topic in [
            ("ytfrelease52507", "Championship Preview"),
            ("ytfrelease52407", "Jordan Hasay"),
            ("ytfpr61007", "Records Set"),
            ("ytfreg14jophotos07", "Junior Olympics Photo Gallery"),
            ("ytfpafield07", "Field Events Championship"),
            ("ytfparecordsall", "Youth Records"),
            ("YTFMay12Flyer", "Greyhounds"),
        ]:
            with self.subTest(name=name):
                path = f"2007/{name}.html"
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                self.assertIn(topic.lower(), page.lower().partition("<title>")[2].partition("</title>")[0])
                self.assertIn(topic, index.partition(f'href="{path}">')[2].partition("</a>")[0])

    def test_public_pages_and_stylesheet(self):
        handler = partial(QuietHandler, directory=str(self.site))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                pages = []
                for path in (CANONICAL, MIRROR):
                    url = f"{origin}/{path}"
                    with urlopen(url, timeout=5) as response:
                        self.assertEqual(response.geturl(), url)
                        self.assertEqual(response.headers.get_content_type(), "text/html")
                        pages.append(response.read())
                self.assertEqual(pages[0], pages[1])
                markup = pages[0].decode("utf-8")
                self.assertIn("Helen Klein Results 2005", markup)
                links = Links()
                links.feed(markup)
                self.assertIn(f"/{STYLESHEET}", links.styles)
                for path in ("indexyouth.html", "yftrackandfield2011.html"):
                    with self.subTest(path=path), urlopen(f"{origin}/{path}", timeout=5) as response:
                        youth = response.read()
                        self.assertEqual(response.headers.get_content_type(), "text/html")
                        self.assertNotIn(b"<!-- archive:youth-newsletter", youth)
                        self.assertEqual(youth.count(b'<form name="ccoptin"'), 1)
                        self.assertIn(b'<label for="newsletter-email"', youth)
                        self.assertIn(b'<input id="newsletter-email" type="text" name="ea"', youth)
                        self.assertIn(b'name="m" value="1102742452830"', youth)
                        self.assertIn(b'name="p" value="oi"', youth)
                for path, feature in (
                    ("indexyouth.5.18.2011.html", b"YcO5Zjlnt3g"),
                    ("indexyouth111.html", b"2011 bvals 095.mpg"),
                    ("indexyouth_twitter.html", b"/images/FacebookButton.jpg"),
                ):
                    with self.subTest(path=path), urlopen(f"{origin}/{path}", timeout=5) as response:
                        youth = response.read()
                        self.assertIn(feature, youth)
                        self.assertNotIn(b"<!-- archive:youth-", youth)
                with urlopen(f"{origin}/indexyouth_DestroyEverything.html", timeout=5) as response:
                    self.assertNotIn(b"/images/FacebookButton.jpg", response.read())
                with urlopen(f"{origin}/{STYLESHEET}", timeout=5) as response:
                    self.assertEqual(response.headers.get_content_type(), "text/css")
                    self.assertEqual(response.read(), (ROOT / "content" / STYLESHEET).read_bytes())
            finally:
                server.shutdown()
                thread.join()

    def test_repeated_race_table_sections(self):
        sections = ROOT / "archive-src/tables"
        for page, family, name, count in (
            ("2008/RR12KATB2008.html", "bay-12k", "headings-1", 30),
            ("2008/yxcroseville2008.html", "roseville", "spacer-1", 24),
            ("1999/XCGGP99w.html", "golden-gate", "spacer-1", 13),
            ("1998/XCEMP98.html", "cross-country-1998", "spacer-1", 10),
            ("1998/XCCRY98.html", "cross-country-1998", "spacer-1", 9),
            ("1998/XCSHORE98.html", "cross-country-1998", "spacer-7", 15),
        ):
            with self.subTest(page=page):
                row = (sections / family / "sections" / f"{name}.html").read_bytes()
                self.assertEqual((self.site / "data" / page).read_bytes().count(row), count)

    def test_standings_and_livescan_column_headers(self):
        for name in ("2008/tfgppoints5.20.08.html", "2008/tfgppoints6.28.08.html",
                     "ytflivescan5.20.08.html", "2008/ytflivescan5.20.08.html"):
            with self.subTest(page=name):
                page = (self.site / "data" / name).read_text(encoding="utf-8")
                self.assertEqual(page.count('<th scope="col">'), 5)

    def test_relay_results_have_no_layout_column(self):
        page = (self.site / "data/2001/Relay2001.html").read_text(encoding="utf-8")
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S)
        self.assertEqual(len(rows), 172)
        self.assertEqual(rows[0].count('<th scope="col">'), 7)
        self.assertTrue(all(row.count("<td>") == 7 for row in rows[1:]))
        self.assertNotIn("<spacer", page)

    def test_historical_clearance_lists(self):
        for path, width, count in (
            ("data/2007/ybckchks.html", 5, 318),
            ("data/2007/ybckchks62007.html", 5, 313),
            ("data/2008/ybckchks.html", 6, 348),
            ("data/2008/ybckchksbyclub.html", 5, 311),
            ("data/ybckchks.html", 6, 360),
            ("data/ybckchksa.html", 5, 361),
            ("data/ybckchksteam.html", 6, 258),
            ("data/ybckchksteama.html", 5, 361),
            ("ybckchks.html", 5, 350),
        ):
            with self.subTest(path=path):
                report = self.site / path
                page = report.read_text()
                self.assertTrue("Historical archive" in page)
                self.assertTrue('<table aria-labelledby="clearance">' in page)
                self.assertEqual(page.count("<table"), 1)
                self.assertEqual(page.count('<th scope="col">'), width)
                rows = re.findall(r"<tr>(.*?)</tr>", page.split("<tbody>")[1], re.S)
                self.assertEqual(len(rows), count)
                self.assertTrue(all(row.count("<td>") == width for row in rows))
                # Compare the ordered values without printing personal records on failure.
                source = (ROOT / "content" / path).read_text().split("<tbody data-clearance-list>")[1]
                original = re.findall(r"<td\b[^>]*>([^<]*)", source)
                published = re.findall(r"<td>([^<]*)</td>", page)
                self.assertTrue([unescape(v).strip() for v in original if unescape(v).strip()] ==
                                [unescape(v).strip() for v in published if unescape(v).strip()])
                for href in re.findall(r'href="([^"]+)"', page):
                    if not href.startswith(("mailto:", "http:", "https:")):
                        base = self.site if href.startswith("/") else report.parent
                        self.assertTrue((base / href.lstrip("/")).exists(), href)

    def test_track_exports_keep_all_rows(self):
        for page, count in (
            ("2002/YTFResults042702.html", 1081),
            ("2003/YTF042603R.html", 1032),
            ("2008/tfgppoints6.28.08.html", 248),  # 247 original rows plus the new header.
        ):
            with self.subTest(page=page):
                markup = (self.site / "data" / page).read_text(encoding="utf-8")
                self.assertEqual(len(re.findall(r"<tr\b", markup, re.IGNORECASE)), count)
                self.assertNotIn("<!-- archive-rows:", markup)
                self.assertNotIn("data-archive-header-row=", markup)

    def test_volunteer_roster_keeps_assignments_in_their_printed_groups(self):
        page = (self.site / "data/2006/YTFVolunteers2006.html").read_text(encoding="utf-8")
        tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        counts = [10, 22, 9, 20, 7, 10, 23, 9, 21, 7, 12, 7, 11, 23, 10, 21]
        self.assertEqual(len(tables), len(counts))
        self.assertEqual(page.count('href="mailto:'), 8)
        self.assertEqual(len(set(key for key, _ in tables)), len(tables))
        self.assertEqual(page.count('<th scope="row">'), 221)
        self.assertEqual(page.count("<tr><td></td><td></td><td></td></tr>"), 1)
        for (key, table), count in zip(tables, counts):
            with self.subTest(section=key):
                self.assertIn(f'<h3 id="{key}">', page)
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                self.assertEqual(re.findall(r'<th scope="col">([^<]+)</th>', table),
                                 ["Position", "Slots needed", "Volunteers or team"])
                self.assertEqual(table.split("<tbody>")[1].count("<tr>"), count)

    def check_race_table(self, page, key, table, count, columns):
        self.assertIn(f'<h2 id="{key}">', page)
        self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
        headings = re.findall(r'<th scope="col">([^<]+)</th>', table)
        self.assertEqual(len(headings), columns)
        rows = re.findall(r'<th scope="row">(\d+)</th>(.*?)</tr>', table, re.S)
        self.assertEqual([int(place) for place, _ in rows], list(range(1, count + 1)))
        self.assertTrue(all(row.count("<td>") == columns - 1 for _, row in rows))
        return headings, rows

    def test_road_guide_section_links_and_scoring_tables(self):
        guide = self.site / "data/LDRGuide.html"
        page = guide.read_text(encoding="utf-8")
        links = Links()
        links.feed(page)
        self.assertEqual(len(links.ids), len(set(links.ids)))
        sections = ["INTRO", *(f"I{i}.0" for i in range(1, 24))]
        self.assertEqual(re.findall(r'href="#([^"]+)"', page), sections)
        for section in sections:
            self.assertIn(f'<h2 id="{section}">', page)
        self.assertIn("I9.2.c", links.ids)
        self.assertIn("I9.2.c.1", links.ids)
        tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        self.assertEqual(len(tables), 7)
        for (key, table), rows in zip(tables, (50, 8, 11, 3, 10, 1, 3)):
            self.assertIn(f'<h3 id="{key}">', page)
            self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
            self.assertEqual(table.split("<tbody>")[1].count("<tr>"), rows)
            self.assertIn('<th scope="col">', table)
        self.assertEqual(page.count('scope="colgroup"'), 2)
        self.assertEqual(page.count('scope="row"'), 85)
        sitemap = (self.site / "sitemap.xml").read_bytes()
        self.assertIn(b"<loc>https://www.pausatf.org/data/LDRGuide.html</loc>", sitemap)
        self.assertNotIn(b"/data/ldrguide.html", sitemap)
        incoming = 0
        for source in self.site.rglob("*.htm*"):
            data = source.read_bytes()
            self.assertNotIn(b"/data/ldrguide.html", data, str(source))
            incoming += data.count(b'/data/LDRGuide.html"')
        self.assertGreaterEqual(incoming, 30)

    def test_beijing_profiles_publish_one_copy_of_each_photo_and_tracker(self):
        folder = self.site / "data/2008"
        photos = set()
        counts = {
            "athleteprofiles": 3, "tfalysiajohnsonprofile": 4, "tfbrowntraftonprofile": 0,
            "tfnicoleteterprofile": 9, "tfrowburyprofile": 1, "tfrussellprofile": 4,
            "tfscottbauhsprofile": 3, "tfsuzypoweelroosprofile": 4, "tfupshawprofile": 10,
            "rrlsomersprofile08": 5, "rrmaglewyboulet": 4,
        }
        for name, count in counts.items():
            page = (folder / f"{name}.html").read_text(encoding="utf-8")
            self.assertEqual(page.count("<h1>"), 1, name)
            self.assertNotRegex(page, r"(?i)<(?:table|spacer)\b")
            images = re.findall(r'<img [^>]*src="/data/2008/[^"]+"[^>]*>', page)
            self.assertEqual(len(images), count, name)
            for image in images:
                self.assertRegex(image, r'alt="[^"]+"')
                photo = folder / unquote(image.split('src="/data/2008/')[1].split('"')[0])
                self.assertTrue(photo.read_bytes().startswith(b"\xff\xd8"), photo)
                photos.add(photo)
        self.assertEqual(len(photos), sum(counts.values()))

    def test_road_rankings_keep_dated_editions_and_empty_divisions(self):
        pages = sorted(self.site.rglob("RRPerformances*.html"))
        self.assertEqual(len(pages), 10)  # Includes the 2005 standings alias.
        for page in pages:
            with self.subTest(page=page):
                text = page.read_text(encoding="utf-8")
                month, day, year = re.search(r"AS OF (\d\d)/(\d\d)/(\d{4})", text).groups()
                path = ROOT / "archive-src/tables/road-performances" / f"{year}-{month}-{day}.json"
                records = json.loads(path.read_bytes())
                self.assertEqual(set(records), {"PERFORMERS", "PERFORMANCES", "WOMEN", "MEN"})
                self.assertEqual(sum(map(len, records.values())), 151 if page.stem.endswith("2003") else 100)
                for key, entries in records.items():
                    self.assertIn(f'href="#{key}"', text)
                    section = text.split(f'<h2 id="{key}">')[1].split("<h2")[0]
                    if not entries:
                        self.assertIn("No rankings were listed in this edition.", section)
                        self.assertNotIn("<table", section)
                        continue
                    self.assertIn(f'aria-labelledby="{key}" tabindex="0"', section)
                    self.assertEqual(section.count('<th scope="col">'), 5)
                    self.assertEqual(section.count('<th scope="row">'), len(entries))
                    rows = re.findall(r"<tr>(.*?)</tr>", section.split("<tbody>")[1])
                    self.assertEqual([[unescape(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)]
                                      for row in rows], entries)

    def test_1996_road_index_and_cal_10_scans_are_local(self):
        folder = self.site / "data/1996"
        index = (folder / "RRResults1996.html").read_text(encoding="utf-8")
        results = (folder / "Cal10W.html").read_text(encoding="utf-8")
        self.assertIn('href="Cal10W.html"', index)
        self.assertEqual(index.count('scope="row"'), 10)
        for page in (index, results):
            for target in re.findall(r'(?:href|src)="([^"]+)"', page):
                if target.startswith("#"):
                    self.assertIn(f'id="{target[1:]}"', page)
                else:
                    path = self.site / target[1:] if target.startswith("/") else folder / target
                    self.assertTrue(path.is_file(), target)
        for number in range(1, 4):
            scan = f"RR10m96f{number}.gif"
            self.assertIn(f'href="{scan}"', index)
            self.assertIn(f'href="{scan}"', results)
            self.assertRegex(results, rf'<img src="{re.escape(scan)}"[^>]*alt="[^"]+"')
            self.assertTrue((folder / scan).read_bytes().startswith(b"GIF8"))

    def test_1996_cross_country_divisions_keep_results_and_team_targets(self):
        folder = self.site / "data/1996"
        index = (folder / "XCNat.html").read_text(encoding="utf-8")
        for code, finishes, teams in (
            ("SM", 231, 26), ("SW", 182, 20), ("SMB", 71, 2),
            ("JM", 99, 8), ("JW", 62, 8), ("MM", 130, 11), ("MW", 34, 7),
        ):
            with self.subTest(division=code):
                name = f"XCNat{code}"
                self.assertIn(f'href="{name}.html"', index)
                page = (folder / f"{name}.html").read_text(encoding="utf-8")
                self.assertIn('href="XCNat.html"', page)
                self.assertNotIn("bdt.com", page)
                self.assertNotIn("<!-- archive:", page)
                source = json.loads((ROOT / "archive-src/tables/xc-1996" / f"{name}.json").read_bytes())
                for key, count in (("individual", finishes), ("team", teams)):
                    self.assertIn(f'href="#{key}"', page)
                    self.assertIn(f'<h2 id="{key}">', page)
                    self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                    table = page.split(f'<table aria-labelledby="{key}">')[1].split("</table>")[0]
                    self.assertEqual(table.count('<th scope="row">'), count)
                    self.assertEqual(table.count('<th scope="col">'), len(source[key][0]))
                    rows = re.findall(r"<tr>(.*?)</tr>", table.split("<tbody>")[1])
                    values = [[unescape(cell) for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)]
                              for row in rows]
                    self.assertEqual(values, source[key])
                if code == "SM":
                    places = [row[0] for row in source["team"]]
                    self.assertEqual((places.count("9"), places.count("18")), (2, 2))
                if code == "SMB":
                    self.assertEqual([row[0] for row in source["team"]], ["", ""])
                label = "Times" if code in {"MM", "MW"} else "Places"
                self.assertIn(f'<th scope="col">{label}</th>', page)

    def test_shoreline_search_and_results_share_accessible_finishes(self):
        folder = self.site / "data/2000"
        self.assertTrue((folder / "shoreline-search.js").is_file())
        self.assertTrue((folder / "XCSHORE00ag.html").is_file())
        source = json.loads((ROOT / "archive-src/tables/shoreline-2000.json").read_bytes())
        # The two original exports both skip place 41 in the women's race.
        self.assertEqual([int(row[0]) for row in source["women"]], [n for n in range(1, 83) if n != 41])
        self.assertEqual([int(row[0]) for row in source["men"]], list(range(1, 129)))
        for filename in ("SearchShore.html", "XCSHORE00.html"):
            page = (folder / filename).read_text(encoding="utf-8")
            self.assertIn('src="/data/2000/shoreline-search.js" defer', page)
            self.assertIn('<label for="athlete">', page)
            self.assertNotIn("document.write", page)
            for key, rows in source.items():
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                table = page.split(f'<table aria-labelledby="{key}">')[1].split("</table>")[0]
                self.assertEqual(table.count('<th scope="col">'), 7)
                self.assertEqual(table.count('<th scope="row">'), len(rows))
                cells = re.findall(r'<t[dh][^>]*>([^<]*)</t[dh]>', table.split("<tbody>")[1])
                self.assertEqual(list(map(unescape, cells)), [value for row in rows for value in row])

    def test_cal_poly_event_links_and_results(self):
        page = (self.site / "data/2004/TrkMeetMar20.html").read_text(encoding="utf-8")
        events = re.findall(r'<li><a href="#([0-9]+)">(.*?)</a></li>', page)
        self.assertEqual([key for key, _ in events], [str(i) for i in range(1, 39)])
        tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        self.assertEqual([key for key, _ in tables], [key for key, _ in events])
        for (key, label), (_, table) in zip(events, tables):
            self.assertIn(f'<h2 id="{key}">{label}</h2>', page)
            self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
            self.assertIn("Relay team" if "Relay" in label else "Athlete", table)
            self.assertIn("Feet and inches" if int(key) <= 16 else "Time", table)
        self.assertEqual(page.count('<th scope="row">'), 589)
        self.assertEqual(page.count("<tr><td></td>"), 48)
        self.assertEqual(page.count('href="#events"'), 38)
        self.assertEqual(page.count('href="#top"'), 38)

    def test_race_walking_rules_keep_distinct_schedules_and_scoring(self):
        for path, opening in (("2004/RW2004Rules", "5/30"), ("2005/RW2005Rules", "5/07"),
                              ("2004/2005/RW2005Rules", "5/07"), ("rwrules", None)):
            with self.subTest(path=path):
                page = (self.site / f"data/{path}.html").read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:walk-", page)
                self.assertEqual(re.findall(r"<caption>(.*?)</caption>", page),
                                 ["Team scoring", "Individual scoring"])
                scores = re.findall(r'<th scope="row">([^<]+)</th><td>([0-9]+) points?</td>', page)
                self.assertEqual([int(n) for _, n in scores], [10, *range(8, 0, -1), *range(10, 0, -1)])
                self.assertEqual(scores[8][0], "9th place and lower")
                self.assertEqual(scores[-1][0], "10th place and lower")
                dates = re.findall(r'<th scope="row">([0-9]+/[0-9]+)</th>', page)
                if opening:
                    self.assertEqual(len(dates), 6)
                    self.assertEqual(dates[0], opening)
                else:
                    self.assertFalse(dates)
                    self.assertIn('href="/data/rwpaopprocedures.pdf"', page)

    def test_race_walking_standings_preserve_ties_and_section_links(self):
        page = (self.site / "data/2004/RWStandings2004.html").read_text(encoding="utf-8")
        for key, count in (("TEAM", 5), ("Age-Graded", 40), ("Women", 23), ("Men", 17)):
            self.assertIn(f'href="#{key}"', page)
            self.assertIn(f'<h2 id="{key}">', page)
            table = page.split(f'<table aria-labelledby="{key}">')[1].split("</table>")[0]
            self.assertEqual(table.count('<th scope="row">'), count)
            self.assertIn('<th scope="col">Rank</th>', table)
        self.assertIn('<td>4</td><th scope="row">SILVER STATE</th>', page)
        self.assertIn('<td>4</td><th scope="row">GOLDEN GATE RW</th>', page)
        self.assertIn('<td>1</td><th scope="row">NICOLLE GOLDMAN</th>', page)

    def test_2006_walk_results_keep_finishers_and_age_grades(self):
        for date, counts in [
            ("0507", (10, 7, 16)), ("0528", (7, 5, 12)), ("0709", (10, 10, 19)),
            ("0715", (11, 11, 22)), ("0910", (7, 7, 11)), ("1115", (11, 10, 18)),
        ]:
            with self.subTest(race=date):
                path = self.site / f"data/2006/RW{date}06results.html"
                page = path.read_text(encoding="utf-8")
                tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
                keys = [key for key, _ in tables]
                self.assertEqual(keys, ["women", "men", "graded"])
                self.assertEqual(re.findall(r'href="#([^"]+)"', page), keys)
                for (key, table), count in zip(tables, counts):
                    self.assertIn(f'<h2 id="{key}">', page)
                    self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                    metrics = ["Age %"] if key == "graded" else ["Team", "Time"]
                    columns = re.findall(r'<th scope="col">(.*?)</th>', table)
                    self.assertEqual(columns, ["Place", "Name/Age", *metrics, "Points"])
                    self.assertEqual(table.count('<th scope="row">'), count)
                if date == "1115":
                    self.assertEqual(page.count("<tr><td></td>"), 3)
                    self.assertIn("Not a PA Member", page)

    def test_modesto_events_and_team_scores(self):
        page = (self.site / "data/2002/TrkMeetMay10.html").read_text(encoding="utf-8")
        first, second = page.split('<h2 id="day2">')
        self.assertEqual((first.count("<h3>"), second.count("<h3>")), (12, 58))
        self.assertIn("José Palma", second)
        self.assertEqual(re.findall(r'href="#([^"]+)"', page), ["day2", "team"])
        teams = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        self.assertEqual([key for key, _ in teams], ["team", "men"])
        for (key, table), count in zip(teams, (25, 28)):
            self.assertIn(f'<h2 id="{key}">', page)
            self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
            self.assertEqual(re.findall(r'<th scope="col">(.*?)</th>', table), ["Place", "School", "Code", "Points"])
            self.assertEqual(table.count('<th scope="row">'), count)

    def test_1997_schedule_and_related_result_links(self):
        folder = self.site / "data/1997"
        schedule = (folder / "RRSchedule1997.html").read_text(encoding="utf-8")
        self.assertIn('id="Schedule"', schedule)
        self.assertEqual(schedule.count('<th scope="row">'), 17)
        self.assertIn("Pacific Sun Rescheduled to Sept 1", schedule)
        links = re.findall(r'<a href="([^"]+)"', schedule)
        self.assertEqual(len(set(links)), 17)
        self.assertIn("/data/1996/RRResults1996.html", links)
        for source, target in (("10KP97m.html", "10KP97w.html"), ("XCChamps.html", "XC97.html")):
            page = (folder / source).read_text(encoding="utf-8")
            self.assertIn(f'href="/data/1997/{target}"', page)
            self.assertNotIn("Appeal.html", page)
            links.append(f"/data/1997/{target}")
        for link in links:
            self.assertTrue((self.site / link.lstrip("/")).is_file(), link)

    def test_cross_country_archive_navigation_and_images(self):
        folder = self.site / "data"
        seasons = (folder / "2001/XCResults.html").read_text(encoding="utf-8")
        self.assertEqual([part.count('<th scope="row">') for part in seasons.split("<tbody>")[1:]], [10, 9, 9, 10, 9])
        self.assertIn("Tamalpa Challenge (results unavailable in this archive)", seasons)
        menu = (folder / "XC.html").read_text(encoding="utf-8")
        for page, count in ((menu, 13), (seasons, 65)):
            links = re.findall(r'<a href="([^"]+)"', page)
            self.assertEqual(len(set(links)), count)
            for link in links:
                self.assertTrue((self.site / link.lstrip("/")).is_file(), link)
        for image in ("HeaderXC.gif", "teamusa.jpg"):
            path = "data/2003/" + image
            self.assertIn(f'src="/{path}"', menu)
            self.assertEqual((self.site / path).read_bytes(), (ROOT / "content" / path).read_bytes())

    def test_sport_banners_are_local_and_labeled(self):
        counts = {"2003/HeaderXC": 191, "2007/HeaderRR": 324, "banners/HeaderLDR": 14,
                  "banners/HeaderLDRTravel": 1, "banners/HeaderMTF": 6, "banners/HeaderRW": 19,
                  "banners/HeaderTF": 16, "banners/HeaderTrack": 2, "banners/HeaderUM": 24,
                  "banners/HeaderY": 7}
        seen = {}
        for path in self.site.rglob("*.htm*"):
            data = path.read_bytes()
            if b"/header" not in data.lower():
                continue
            for tag in re.findall(rb"<img\b[^<>]*>", data, re.I):
                self.assertNotIn(b"/images/header", tag.lower(), str(path))
                source = re.search(rb'\ssrc="/data/([^"]+/Header[A-Za-z]+)\.gif"', tag, re.I)
                if source:
                    self.assertRegex(tag, rb'(?i)\salt="[^"]*"', str(path))
                    name = source[1].decode("ascii")
                    seen[name] = seen.get(name, 0) + 1
        for name, minimum in counts.items():
            self.assertGreaterEqual(seen.get(name, 0), minimum, name)
            asset = self.site / "data" / (name + ".gif")
            self.assertTrue(asset.read_bytes().startswith(b"GIF8"), name)

    def test_cross_country_awards_preserve_both_payouts(self):
        page = (self.site / "data/2003/XCYear-endMoney2003.html").read_text(encoding="utf-8")
        individuals, teams = page.split("<tbody>")[1:]
        self.assertIn('River City Rebels</th><td>Men’s Masters</td><td>$125</td>', teams)
        for table, count in ((individuals, 24), (teams, 14)):
            awards = re.findall(r'<td>\$(\d+)</td>', table)
            self.assertEqual(len(awards), count)
            self.assertEqual(sum(map(int, awards)), 4000)

    def test_early_cross_country_index_links_to_archived_results(self):
        page = (self.site / "data/1998/XCRes98.htm").read_text(encoding="utf-8")
        self.assertEqual(page.count('<th scope="row">'), 19)
        self.assertIn("Tamalpa Challenge (results unavailable in this archive)", page)
        links = re.findall(r'<a href="([^"]+)"', page)
        self.assertEqual(len(set(links)), 18)
        self.assertIn("/data/1998/XCSLO98.html", links)
        for link in links:
            self.assertRegex(link, r"^/data/199[78]/XC\w+\.html$")
            self.assertTrue((self.site / link.lstrip("/")).is_file(), link)

    def test_empire_open_editions_preserve_race_order_and_prize_links(self):
        folder = self.site / "data"
        original = (folder / "2006/XCEMP2006.html").read_text(encoding="utf-8")
        flyer = (folder / "2006/YTFJunTenFlyer_files/XCEMP2006.html").read_text(encoding="utf-8")
        self.assertIn("Spring Lake Park", flyer)
        self.assertNotIn("Spring Lake Park", original)
        self.assertEqual(re.findall(r"<table.*?</table>", original, re.S), re.findall(r"<table.*?</table>", flyer, re.S))
        self.assertEqual(re.findall(r'<a href="([^"]+)"', original),
                         ["#Men", "#Women", "#MMen", "XCEMP2006ag.html", "XCEMP2006pa.html"])
        for target, total in [("XCEMP2006ag.html", 600), ("XCEMP2006pa.html", 900)]:
            scoring = (folder / "2006" / target).read_text(encoding="utf-8")
            self.assertEqual(sum(map(int, re.findall(r"\$(\d+)", scoring))), total)

        earlier = (folder / "2004/XCEMP2004.html").read_text(encoding="utf-8")
        for page, divisions, counts, club in [
            (earlier, ["Women", "Masters", "Open"], [75, 88, 42], 9),
            (original, ["Women", "Men", "MMen"], [79, 62, 111], 7),
        ]:
            races = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
            self.assertEqual([key for key, _ in races], divisions)
            for (key, table), count in zip(races, counts):
                headings, _ = self.check_race_table(page, key, table, count, 10)
                self.assertEqual(headings[club], "Club")

    def test_road_results_keep_all_four_printed_sections(self):
        page = (self.site / "data/2006/RR5Kw2006.html").read_text()
        self.assertIn('id="susan-anthony"', page)
        self.assertIn('role="region" aria-labelledby="susan-anthony" tabindex="0"', page)
        self.assertIn('<table aria-labelledby="susan-anthony"', page)
        self.assertNotIn("<font", page)
        labels = ["Place", "Name", "City", "Age", "Age Group", "Time", "Pace"]
        sections = page.split('<tr bgcolor="#C0C0C0">')[1:]
        self.assertEqual(len(sections), 4)
        for section, count in zip(sections, (100, 100, 100, 84)):
            heading, _, body = section.partition("</tr>")
            cells = re.findall(r'<th [^>]*scope="col"[^>]*>(.*?)</th>', heading)
            self.assertEqual([re.sub(r"<[^>]+>", "", cell) for cell in cells], labels)
            rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
            results = [row for row in rows if 'colspan="7"' not in row]
            self.assertEqual(len(results), count)
            self.assertTrue(all(row.count("<td ") == len(labels) for row in results))

    def test_walk_results_separate_team_points_from_individual_times(self):
        first_three = {"aptos": "12", "sacramento": "123", "reno": "123"}
        full = {**first_three, "fair-oaks": "12", "oakland": "1", "seaside": "12345"}
        # Davis and Seaside repeat a place in the original 2006 report.
        next_year = {"aptos": "123", "sacramento": "12", "davis": "122",
                     "reno": "123", "oakland": "12", "seaside": "1233"}
        for path, events in (
            ("2005/RWteamresults2005.html", full),
            ("2005/RWteamresults2005b.html", first_three),
            ("2006/RWteamresults2006.html", next_year),
        ):
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                if path.startswith("2005/"):
                    self.assertEqual((self.site / "data/2004" / path).read_text(encoding="utf-8"), page)
                tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
                self.assertEqual([key for key, _ in tables], list(events))
                for key, table in tables:
                    self.assertIn(f'<h2 id="{key}">', page)
                    self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                    self.check_walk_scores(table, events[key])

    def check_walk_scores(self, table, places):
        headers = re.findall(r'<th scope="col">([^<]+)</th>', table)
        self.assertEqual(headers, ["Place", "Team / Athlete", "Time", "Score", "Points"])
        rows = re.findall(r'<tr><td>(.*?)</td><th scope="row">([^<]+)</th>(.*?)</tr>', table)
        self.assertEqual(len(rows), len(places) * 4)
        for index, (place, name, cells) in enumerate(rows):
            self.assertEqual(place, places[index // 4] if index % 4 == 0 else "")
            self.assertTrue(name.strip())
            time, score, points = re.findall(r"<td>(.*?)</td>", cells)
            self.assertRegex(score, r"^\d+\.\d+$")
            self.assertEqual(bool(time), not place)
            self.assertEqual(points.endswith(" Points"), bool(place))

    def test_coach_directories_label_every_region(self):
        for name in ("coachlist", "coachlist2006", "coachlistB6", "coachlistB7"):
            with self.subTest(name=name):
                page = (self.site / f"data/{name}.html").read_text(encoding="utf-8")
                self.assertIn('<table role="presentation" width="700"', page)
                headers = re.findall(r'<th [^>]*scope="col"[^>]*>\s*<p>(.*?)</p>', page)
                self.assertEqual(headers, ["name", "school or club", "e-mail address"] * 4)

    def test_cross_country_comp_lists_preserve_divisions_and_empty_places(self):
        for path in ("data/2008/xccomplist2008.html", "xccomplist2010.html"):
            page = (self.site / path).read_text(encoding="utf-8")
            divisions = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
            self.assertEqual([key for key, _ in divisions], ["men", "women"])
            for key, table in divisions:
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                self.assertEqual(table.count('scope="col"'), 6)
                self.assertEqual(table.count('scope="row"'), 5)
                self.assertEqual(table.count("<td></td>"), 16)

    def test_rebels_results_keep_race_order_and_unknown_finishers(self):
        page = (self.site / "data/XCREBEL2011.html").read_text(encoding="utf-8")
        races = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
        self.assertEqual([key for key, _ in races], ["women", "masters", "open"])
        for (key, table), count, unknown in zip(races, [76, 109, 51], [[], [77], [9, 14, 21, 44]]):
            with self.subTest(race=key):
                _, rows = self.check_race_table(page, key, table, count, 8)
                marked = [int(place) for place, row in rows if "<mark>Part. Unknown</mark>" in row]
                self.assertEqual(marked, unknown)

    def test_subbantam_rankings_keep_ties_and_fractional_scores(self):
        page = (self.site / "data/2004/YTFMay0804R.htm").read_text()
        self.assertIn("Team Rankings - Through Event 18", page)
        tables = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
        self.assertEqual(len(tables), 2)
        for table, count in zip(tables, (14, 17)):
            self.assertEqual(table.count('<th scope="row">'), count)
        self.assertIn("<td>OPAL</td><td>102.50</td>", tables[0])
        self.assertIn("<td>LTC</td><td>11.50</td>", tables[1])
        self.assertEqual(tables[0].count("<tr><td>8</td>"), 2)
        self.assertEqual(tables[1].count("<tr><td>16</td>"), 2)

    def test_road_team_results_preserve_every_division_and_score(self):
        folder = ROOT / "archive-src/tables/road-teams"
        names = {path.stem for path in folder.glob("*.json")}
        self.assertEqual(len(names), 70)
        tables = rows = 0
        for path in self.site.rglob("RR*ag.html"):
            if path.stem not in names or "2004/2005" in path.as_posix():
                continue
            with self.subTest(page=path.name):
                page = path.read_text()
                records = json.loads((folder / (path.stem + ".json")).read_bytes())
                self.assertEqual(re.findall(r'<a name="([^"]+)">', page), list(records))
                self.assertCountEqual(re.findall(r'href="#([^"]+)"', page), records.keys())
                individual = re.search(r'href="/([^"]+)">Individual Results', page)
                self.assertTrue((self.site / individual[1]).is_file())
                sections = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
                self.assertEqual(len(sections), len(records))
                for section, expected in zip(sections, records.values()):
                    actual = re.findall(r"<tr[^>]*>(.*?)</tr>", section, re.S)
                    self.assertEqual(len(actual), len(expected))
                    for row, cells in zip(actual, expected):
                        values = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)
                        self.assertEqual([unescape(value) for value in values], cells)
                        if cells[1]:
                            self.assertIn('scope="row"', row)
                    tables += 1
                    rows += len(actual)
        self.assertEqual((tables, rows), (582, 14801))

    def test_bay_12k_editions_keep_their_masters_scores_and_awards(self):
        for suffix, points in [("", ["10.5 Points", "8.25 Points", "12 Points ($75)"]),
                               (".html", ["9.75 Points", "9 Points", "12 Points"])]:
            with self.subTest(edition=suffix):
                page = (self.site / ("data/2005/RR12K2005ag.html" + suffix)).read_text()
                self.assertEqual(page.count('<th scope="col">'), 8 * 4)
                bodies = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
                self.assertEqual(len(bodies), 8)
                self.assertEqual(sum(body.count("</tr>") for body in bodies), 210)
                self.assertEqual(page.count('<th scope="row">'), 210)
                scores = []
                for division, club in [("Masters Men", "Tamalpa Runners"),
                                       ("Masters Men", "West Valley Joggers &amp; Striders"),
                                       ("Masters Women", "West Valley Track Club")]:
                    table = page.split(f'aria-label="{division}">')[1].split("</table>")[0]
                    row = table.split(f'<th scope="row">{club}</th>')[1].split("</tr>")[0]
                    scores.append(re.findall(r"<td>(.*?)</td>", row)[-1])
                self.assertEqual(scores, points)

    def test_team_results_keep_divisions_and_sport_specific_columns(self):
        for path, metrics in [
            ("2001/10K2001ag.html", ["Time"]),
            ("2006/RR5Kw2006ag.html", ["Time"]),
            ("2004/2005/standings/RR5Kz2005ag.html", ["Time"]),
            ("RR5KSF2018ag.html", ["Time"]),
            ("2001/XCChamps01ag.html", ["Score / Place"]),
            ("2004/2005/XCSHORE2005ag.html", ["Score / Place"]),
            ("2007/XCEMPM2007ag.html", ["Score / Place"]),
            ("2004/RWRes2004-06-20ag.html", ["Distance", "Age Grade"]),
            ("2004/RWRes2004-05-30ag.html", ["Time", "Age Grade"]),
        ]:
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                links = re.findall(r'href="#([^"]+)"', page)
                self.assertCountEqual(links, re.findall(r'<a name="([^"]+)">', page))
                tables = re.findall(r'<table class="team-results" aria-label="[^"]+".*?>(.*?)</table>', page, re.I | re.S)
                self.assertEqual(len(tables), len(links) or 1)
                for table in tables:
                    columns = re.findall(r'<th scope="col">([^<]+)</th>', table)
                    self.assertEqual(columns, ["Place", "Team / Athlete", *metrics, "Points"])
                    rows = re.findall(r'<tr(?: class="team-total")?>(.*?)</tr>', table, re.I | re.S)
                    self.assertGreater(len(rows), 1)
                    for row in rows[1:]:
                        cells = re.findall(r"<(t[dh][^>]*)>(.*?)</t[dh]>", row, re.I | re.S)
                        tag, name = cells[1]
                        if unescape(name).strip() and "colspan" not in tag:
                            self.assertIn('scope="row"', tag)
                if "XCEMPM" in path:
                    self.assertIn("Santa Rosa", page.split("</title>")[0])
                    self.assertNotIn("menOPEN", links)
                if "06-20" in path:
                    self.assertIn("<TD></TD>\n<TD><b><span style=\"color: red\">0.7589", page)
                    self.assertIn("<TD>10203m</TD>\n<TD>0.7834</TD>", page)

    def test_road_points_keep_age_grade_labels_and_only_link_scored_divisions(self):
        for path, grade, divisions in [
            ("RR5KSanJ2014pa.html", "Age-Graded%", 2),
            ("data/RR5KSF2018pa.html", "Age-Grade", 12),
            ("data/2004/RWRes2004-05-30pa.html", "Age-Graded%", 0),
            ("data/2004/2005/RR10Kh2005pa.html", "Age-Graded%", 10),
        ]:
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                links = re.findall(r'href="#([^"]+)"', page)
                self.assertEqual(len(links), divisions)
                self.assertCountEqual(links, re.findall(r'<a name="([^"]+)">', page))
                tables = re.findall(r'<table class="road-points".*?>(.*?)</table>', page, re.S)
                self.assertEqual(len(tables), divisions or 1)
                for table in tables:
                    columns = re.findall(r'scope="col"><b>([^<>]+)</b>', table)
                    self.assertEqual(columns, ["Place", "Name/Age", "Time", grade, "Points"])
                    self.assertEqual(table.count('scope="row"'), table.lower().count("<tr>") - 1)

    def test_individual_points_label_each_score_and_division(self):
        for path, title in [
            ("2002/XCUCD2002div.html", "2002 Aggie Open, Davis"),
            ("2005/XCEMP2005pa.html", "2005 Phil Widener Empire Open, Windsor"),
            ("2007/XCChamps2007pa.html", "2007 PA Championships, San Francisco"),
            ("2007/XCEMP2007pa.html", "2007 Phil Widener Empire Open, Windsor"),
            ("2007/XCEMPM2007pa.html", "2007 Phil Widener Empire Open, Santa Rosa"),
            ("2004/2005/XCSHORE2005pa.html", "2005 Shoreline Open, Mountain View"),
        ]:
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                self.assertIn(f"<title>{title} - ", page)
                tables = re.findall(r'<TABLE class="xc-points" aria-label="([^"]+)" width=400>(.*?)</TABLE>', page, re.S)
                self.assertTrue(tables)
                self.assertEqual(len(tables), page.count("<TABLE"))
                targets = re.findall(r'<a name="([^"]+)">', page)
                self.assertCountEqual(re.findall(r'href="#([^"]+)"', page), targets)
                self.assertEqual(len(targets), len(tables))
                for label, table in tables:
                    columns = re.findall(r'scope="col"[^>]*><b>([^<>]+)</b>', table, re.I)
                    self.assertEqual(columns, ["Place", "Name/Age", "Points"], label)
                    self.assertEqual(table.count('scope="row"'), table.lower().count("<tr>") - 1, label)
                if path == "2005/XCEMP2005pa.html":
                    self.assertIn('<a name="menVETERANS">', page)
                    self.assertEqual([name for name, _ in tables[-2:]], ["Veterans Women", "Veterans Men"])

    def assert_standings_table(self, page, name, table, *, team=False):
        self.assertIn(f'role="region" aria-labelledby="{name}" tabindex="0"', page)
        # The mobile theme reads an empty rank cell and the preceding named anchor.
        self.assertIn('<th scope="col" aria-label="Rank"></th>', table)
        columns = re.findall(r'<th scope="col">(.*?)</th>', table)
        if team:
            self.assertEqual(columns[0], "Club")
        else:
            self.assertEqual(columns[:2], ["RUNNER", "CLUB"])
        self.assertEqual(columns[-1], "TOTAL")
        rows = re.findall(r"<TR>(.*?)</TR>", table, re.S)
        self.assertTrue(rows)
        for row in rows:
            self.assertRegex(row, r'<th scope="row">[^<]+</th>')
            self.assertEqual(row.count("<TD>"), len(columns))
        return len(rows)

    def check_division_standings(self, pattern, series):
        pages = tables = rows = divisions = 0
        for page in self.site.rglob(pattern):
            markup = page.read_bytes()
            if f'class="archive-{series}"'.encode() not in markup:
                continue
            with self.subTest(page=page.relative_to(self.site)):
                pages += 1
                text = markup.decode("utf-8")
                headings = re.findall(r'<h3><a id="([^"]+)" name="\1">', text)
                self.assertEqual(re.findall(r'href="#([^"]+)"', text), headings)
                self.assertEqual(len(headings), len(set(headings)))
                divisions += len(headings)
                for name, table in re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', text, re.S):
                    self.assertIn(name, headings)
                    # Tab from a division link must enter its own scrolling region.
                    self.assertIn(f'</h3>\n<div class="{series}-scroll" role="region" aria-labelledby="{name}"', text)
                    tables += 1
                    rows += self.assert_standings_table(text, name, table, team="Team" in page.name)
                if series == "xc":
                    year = re.search(r"<h1>([0-9]{4}) ", text)[1]
                    if year >= "2003":
                        payout = f"XCTeamPayouts{year}.html"
                        self.assertIn(f'href="{payout}"', text)
                        self.assertTrue(page.with_name(payout).is_file())
        return pages, divisions, tables, rows

    def test_cross_country_team_standings_and_payout_links(self):
        counts = self.check_division_standings("XCTeamStand*.html", "xc")
        self.assertEqual(counts, (13, 130, 111, 776))

    def test_road_standings_link_every_division_and_label_each_result(self):
        counts = self.check_division_standings("RR*Stand*.html", "road")
        # Includes the three 2005 mirrors under data/2004/2005/standings.
        self.assertEqual(counts, (34, 332, 297, 15410))

    def test_cross_country_standings_label_races_and_runners(self):
        for path, divisions in [
            ("2002/XCMensStand2002.html", 5),
            ("2006/XCWomensStand2005.html", 4),
            ("XCWomensStand2010.html", 5),
        ]:
            with self.subTest(path=path):
                page = (self.site / "data" / path).read_text(encoding="utf-8")
                headings = re.findall(r'<h3><a id="([^"]+)" name="\1">', page)
                self.assertEqual(len(headings), 5)
                self.assertEqual(re.findall(r'href="#([^"]+)"', page), headings)
                tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
                self.assertEqual([name for name, _ in tables], headings[:divisions])
                for name, table in tables:
                    self.assert_standings_table(page, name, table)

    def test_youth_cross_country_keeps_finishes_and_team_scores_separate(self):
        cases = (
            ("2003/YXCResultsNov16.htm", [32, 36, 51, 42, 36, 38, 8, 14, 3, 4], [3, 3, 3, 2, 4, 4, 1]),
            ("2004/YXC1128Results.html", [35, 29, 37, 40, 32, 47, 16, 13, 9, 9], [3, 2, 3, 3, 3, 4, 2, 1, 1, 1]),
            ("2006/YXCNov04Results.html", [7, 7, 20, 13, 34, 31, 17, 28, 4, 8], []),
        )
        for name, finishes, teams in cases:
            with self.subTest(page=name):
                page = (self.site / "data" / name).read_text(encoding="utf-8")
                tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
                self.assertEqual(len(tables), len(finishes) + len(teams))
                self.assertEqual(len({key for key, _ in tables}), len(tables))
                results, scores = [], []
                for key, table in tables:
                    self.assertIn(f'<a href="#{key}">', page)
                    self.assertIn(f'<h2 id="{key}">', page)
                    self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                    headers = re.findall(r'<th scope="col">([^<]+)</th>', table)
                    self.assertEqual(table.count("<thead>"), 1)
                    count = table.count('<th scope="row">')
                    if key.endswith("-teams"):
                        self.assertEqual(headers, ["Place", "Team", "Score"])
                        scores.append(count)
                    else:
                        expected = ["Place", "Name", "Team", "Time"]
                        if "Record!" in table:
                            expected.append("Notes")
                        self.assertEqual(headers, expected)
                        results.append(count)
                self.assertEqual(results, finishes)
                self.assertEqual(scores, teams)
                if name.startswith("2006"):
                    heat = dict(tables)["midget-girls"]
                    self.assertEqual(heat.count("<tr><td>11</td>"), 2)

    def test_road_athlete_layout_preserves_nested_classification_tables(self):
        page = (self.site / "data/2005/rrcomplist2005.html").read_bytes()
        layout, *groups = re.findall(rb"<table\b[^>]*>", page, re.I)
        self.assertIn(b'role="presentation"', layout)
        self.assertEqual(len(groups), 3)
        for group in groups:
            self.assertNotIn(b'role="presentation"', group)
        self.assertEqual(page.count(b'<th scope="col">'), 12)

    def test_announcement_headers_belong_to_their_dated_entries(self):
        for path, years, layouts in (
            ("indexofficials.html", {"2014": 10, "2013": 14}, 3),
            ("indexofficialsa.html", {"2013": 4}, 1),
            ("data/indexpafoundation.html", {"2013-2014": 5}, 0),
        ):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertEqual(page.count("<table"), layouts + len(years))
                self.assertEqual(page.count('<table role="presentation"'), layouts)
                for year, entries in years.items():
                    label = f"announcements-{year}"
                    self.assertEqual(page.count(f'id="{label}"'), 1)
                    table = page.split(f'<table aria-labelledby="{label}"')[1].split("</table>")[0]
                    header, *rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
                    self.assertEqual(header.count('<th scope="col"'), 2)
                    self.assertIn("date", header.lower())
                    self.assertEqual(len(rows), entries)
                    for row in rows:
                        self.assertEqual(row.count("<td>"), 2)
                        self.assertRegex(row.split("</td>")[0], r"[0-9]")

    def test_foundation_pages_keep_records_and_links(self):
        data = self.site / "data"
        pages = [data / "indexpafoundation.html", *data.glob("pafound*.html")]
        self.assertEqual(len(pages), 8)
        for path in pages:
            with self.subTest(path=path.name):
                page = path.read_text(encoding="utf-8")
                self.assertEqual(page.count("<h1"), 1)
                self.assertNotIn("<!-- archive:", page)
                self.assertNotIn('role="presentation"', page)
                self.assertIn('src="/data/foundation/pafoundationlogo.png"', page)
                links = Links()
                links.feed(page)
                for href in links.anchors:
                    if href.startswith("/"):
                        self.assertTrue((self.site / href[1:]).is_file(), href)
                    elif ":" not in href:
                        self.assertTrue((data / href).is_file(), href)
                for label in re.findall(r'<table aria-labelledby="([^"]+)"', page):
                    self.assertIn(label, links.ids)
        for section, rows in (("contacts", 5), ("directorsinfo", 5), ("meetings", 6), ("archives", 1)):
            page = (data / f"pafound.{section}.html").read_text()
            self.assertEqual(page.count('<th scope="row">'), rows)
            self.assertEqual(page.count('<th scope="col">'), 3 if rows == 5 else 2)
        self.assertIn("/data/2014/pafound4-2-14minutes.docx", (data / "pafound.meetings.html").read_text())
        home = pages[0].read_text()
        self.assertIn("/data/2014/pafound6-16-2014minutesDRAFT.docx", home)
        poster = (data / "pafoundtestimonials.html").read_text()
        self.assertEqual(poster.count("<blockquote>"), 4)
        self.assertIn("Gary Towne", poster)
        self.assertIn("Stephanie Brown-Trafton", poster)
        for page in (home, poster):
            self.assertIn('href="/data/pafoundationdonation.pdf"', page)
            self.assertIn('href="https://www.paypal.com/cgi-bin/webscr?', page)

    def test_official_guides_use_layout_tables_for_photos(self):
        for path in ("data/officialbecome.html", "data/2005/officialbecome.html"):
            with self.subTest(path=path):
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertIn("How to Become an Official | PA/USATF", page)
                self.assertEqual(page.count('<table role="presentation"'), 2)
                self.assertEqual(page.count("TFCliPicture"), 3)

    def test_tom_moore_notices_keep_their_schedule_and_navigation(self):
        for path, date, deadline, rows, first_year in (
            ("2006/TomMoore/tom_moore_home.html", "May 20, 2006", "extended to May 15", 26, 1998),
            ("2007/tommoore2007.html", "May 19, 2007", "register is May 12", 28, 1999),
            ("2007/ytftommoore.html", "May 19, 2007", "register is May 12", 28, 1999),
        ):
            with self.subTest(path=path):
                source = self.site / "data" / path
                page = source.read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:", page)
                self.assertIn(f"Saturday, {date}", page)
                self.assertIn(deadline, page)
                self.assertIn(f"Sub-Bantam—born {first_year} or later", page)
                self.assertEqual(page.count("<table"), 1)
                self.assertEqual(page.count('<th scope="col">'), 2)
                self.assertEqual(page.count('<th scope="rowgroup"'), 2)
                self.assertEqual(page.count('<th scope="row">'), rows)
                self.assertEqual(page.count("*50-meter run"), 1 if path.startswith("2006") else 2)
                self.assertEqual("Parents/coaches 4x100 relay" in page, path.startswith("2007"))
                self.assertEqual("problems with meet or club manager" in page, path.endswith("ytftommoore.html"))
                links = Links()
                links.feed(page)
                for label in ("Top", "Events", "Directions"):
                    self.assertIn("#" + label, links.anchors)
                    self.assertEqual(links.ids.count(label), 1)
                if path.startswith("2006"):
                    self.assertIn("tom_moore_entry_06.pdf", links.anchors)
                    self.assertTrue((source.parent / "tom_moore_entry_06.pdf").is_file())

    def test_navigation_and_article_layouts_keep_links_without_table_semantics(self):
        for filename, count, links in (
            ("sitemap.html", 24, 502),
            ("data/2006/andrew_osgoodx.html", 2, 1),
            ("indexxc.html", 1, 182),
            ("data/2004/2005/coachreports.html", 1, 5),
        ):
            with self.subTest(filename=filename):
                page = (self.site / filename).read_bytes()
                tables = re.findall(rb"<table\b[^>]*>", page, re.I)
                self.assertEqual(len(tables), count)
                for table in tables:
                    self.assertIn(b'role="presentation"', table)
                self.assertEqual(len(re.findall(rb"<a\b[^>]*\bhref=", page, re.I)), links)

    def test_road_8k_finish_lists(self):
        for name, width, counts in (
            ("2004/RR8Ks2004", 10, [545]), ("2005/RR8Ks2005", 7, [495]),
            ("2006/rr8kp2006", 7, [151, 128]), ("2006/RR8Ks2006", 7, [429]),
            ("2007/RR8Ks2007", 8, [241, 285]), ("2008/RR8KS2008", 8, [650]),
        ):
            with self.subTest(name=name):
                page = (self.site / "data" / (name + ".html")).read_text(encoding="utf-8")
                tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
                self.assertEqual(len(tables), len(counts))
                for (key, table), count in zip(tables, counts):
                    self.assertIn(f'href="#{key}"', page)
                    self.assertIn(f'<h2 id="{key}">', page)
                    self.assertEqual(table.count('<th scope="col">'), width)
                    places = re.findall(r'<tr><td>(\d+)</td><th scope="row">[^<]+</th>', table)
                    self.assertEqual(list(map(int, places)), list(range(1, count + 1)))
        early = (self.site / "data/2004/RR8Ks2004.html").read_text(encoding="utf-8")
        self.assertIn("Margaret Hitchcock</th><td>252</td><td>30</td><td>F</td><td>50</td>"
                      "<td>Davis</td><td>1:12:21</td><td>14:33</td><td>170</td>", early)
        split = (self.site / "data/2007/RR8Ks2007.html").read_text(encoding="utf-8")
        self.assertIn('id="Women">Female Finishers', split)
        self.assertIn('id="Men">Male Finishers', split)

    def test_payout_tables_preserve_every_published_cell(self):
        source = ROOT / "archive-src/tables/payouts"
        reports = sorted(source.rglob("*.csv"))
        self.assertEqual(len(reports), 22)
        entries = 0
        for report in reports:
            path = report.relative_to(source).with_suffix(".html")
            with self.subTest(path=path):
                with report.open(encoding="utf-8", newline="") as stream:
                    columns, *rows = csv.reader(stream)
                page = (self.site / path).read_text(encoding="utf-8")
                self.assertNotIn("<!-- archive:payout-", page)
                self.assertIn('role="region" aria-labelledby="payouts" tabindex="0"', page)
                self.assertIn('<table aria-labelledby="payouts">', page)
                labels = re.findall(r'<th scope="col">([^<]*)</th>', page)
                self.assertEqual(list(map(unescape, labels)), columns)
                self.assertEqual(columns[:2], ["RUNNER" if "Individual" in path.name else "CLUB", "DIVISION"])
                self.assertEqual(columns[-1], "TOTAL")
                self.assertEqual(rows[-1][0], "TOTAL")
                body = page.split("<tbody>")[1].split("</tbody>")[0]
                rendered = re.findall(r'<tr><th scope="row">([^<]*)</th>(.*?)</tr>', body)
                self.assertEqual(len(rendered), len(rows))
                for (label, amounts), row in zip(rendered, rows):
                    cells = [label, *re.findall(r"<td>([^<]*)</td>", amounts)]
                    self.assertEqual(list(map(unescape, cells)), row)
                entries += len(rows) - 1
        self.assertEqual(entries, 1156)

    def test_payout_editions_keep_separate_totals_and_empty_notices(self):
        for path, date, total in (
            ("2004/2005/XCTeamPayouts2005.html", "01/13/2006", "$5595"),
            ("2005/XCTeamPayouts2005.html", "10/28/2005", "$4005"),
            ("2007/RRIndividualPayouts2007.html", "01/11/2008", "$19280"),
            ("2008/RRIndividualPayouts2007.html", "03/08/2008", "$0"),
        ):
            page = (self.site / "data" / path).read_text(encoding="utf-8")
            self.assertIn("AS OF " + date, page)
            self.assertIn(f"<td>{total}</td></tr>\n</tbody>", page)
        empty = (self.site / "data/2008/RRTeamPayouts2007.html").read_text(encoding="utf-8")
        self.assertIn("No Money Yet", empty)
        self.assertNotIn("<table", empty)

    def test_road_8k_scoring_and_payout_links(self):
        folder = self.site / "data"
        self.assertEqual((folder / "2006/RR8Kps2006.html").read_bytes(),
                         (folder / "2006/rr8kp2006.html").read_bytes())
        for name in ("2004/RR8Ks2004", "2005/RR8Ks2005", "2006/RR8Kps2006",
                     "2006/RR8Ks2006", "2007/RR8Ks2007", "2008/RR8KS2008"):
            year, race = name.split("/")
            page = (folder / (name + ".html")).read_text(encoding="utf-8")
            self.assertNotIn("Check back for results", page)
            self.assertNotIn(".asp?", page)
            targets = {race + "pa", race + "ag", "RRIndividualPayouts" + year, "RRTeamPayouts" + year}
            links = re.findall(r'href="(/data/[^"]+)"', page)
            self.assertEqual({link.partition("#")[0] for link in links},
                             {f"/data/{year}/{target}.html" for target in targets})
            for link in links:
                path, _, fragment = link.partition("#")
                target = self.site / path.lstrip("/")
                self.assertTrue(target.is_file(), link)
                if fragment:
                    self.assertIn(f'name="{fragment}"'.encode(), target.read_bytes())

    def test_cross_country_results_keep_event_order_and_cells(self):
        for path, counts in (
            ("2000/XCChamps00", [126]), ("2000/XCChampsMasters00", [108]),
            ("2000/XCChampsMen00", [97]),
            ("2000/XCCHAMPS00ag", [74, 20, 13, 64, 42, 33, 4]),
            ("2000/XCCRY00ag", [50, 41, 22, 3, 35, 17, 3]),
            ("2000/XCChampsTeam", [74, 20, 13, 64, 42, 33, 4]),
            ("2000/XCSHORE00ag", [43, 24, 4, 4, 26, 17, 4]),
            ("2000/XCTAM00ag", [35, 40, 32, 6, 4, 50, 16, 9]),
            ("2000/XCGGP00", [164]),
            ("2000/XCGGPW00", [111]),
            ("2000/XCGGP00ag", [8, 7, 5, 1, 8, 4, 1]),
            ("2000/XCEMP00ag", [5, 2, 3, 1, 6, 3, 1]),
            ("2000/XCHOY00ag", [6, 6, 5, 7, 3, 2]),
            ("2001/XCEMP01", [58, 72, 60]), ("2002/XCSC2002", [105, 83, 101]),
            ("2003/XCEMP2003", [66, 95, 36]), ("2003/XCTAM2003", [112, 164, 91]),
            ("2005/XCFLS2005", [51, 68, 90]), ("2004/2005/XCFLS2005", [51, 68, 90]),
            ("2006/XCPRE2006", [76, 65, 80]), ("2006/XCSCRUZ2006", [63, 127]),
            ("2008/XCTAM2008", [93, 62, 127]), ("2008/XCTAM2008a", [93, 62, 127]),
        ):
            with self.subTest(path=path):
                report = self.site / "data" / (path + ".html")
                page = report.read_text()
                stem = report.stem
                source = {"XCTAM2008a": "XCTAM2008", "XCChampsTeam": "XCCHAMPS00ag"}.get(stem, stem)
                events = json.loads((ROOT / f"archive-src/tables/xc-results/{source}.json").read_bytes())
                self.assertEqual([len(event["rows"]) for event in events], counts)
                blocks = re.findall(r'<table aria-labelledby="(\w+)">(.*?)</table>', page, re.S)
                for (key, table), event in zip(blocks, events, strict=True):
                    self.assertEqual(key, event["id"])
                    self.assertIn(f'href="#{key}"', page)
                    self.assertIn(f'<h2 id="{key}">', page)
                    expected = [row[stem] if isinstance(row, dict) else row for row in event["rows"]]
                    self.assertEqual(table.count('<th scope="col">'), len(expected[0]))
                    self.assertEqual(table.count('<th scope="row">'), len(expected))
                    body = table.split("<tbody>")[1]
                    actual = [[unescape(value) for value in re.findall(r'<t[dh][^>]*>([^<]*)</t[dh]>', row)]
                              for row in re.findall(r'<tr>(.*?)</tr>', body)]
                    self.assertEqual(actual, expected)
                links = Links()
                links.feed(page)
                for href in links.anchors | links.styles:
                    if href.startswith("#"):
                        self.assertIn(href[1:], links.ids)
                    else:
                        base = self.site if href.startswith("/") else report.parent
                        self.assertTrue((base / href.lstrip("/")).is_file(), href)

    def test_team_rosters_preserve_edition_marks_and_missing_values(self):
        directory = self.site / "data/2000"
        for stem, club in (("XCChampsTeam", "CHIPS"), ("XCCHAMPS00ag", "CHIPS*")):
            page = (directory / f"{stem}.html").read_text()
            self.assertIn(f'<th scope="row">{club}</th><td>Rinde</td><td>6</td>', page)
            self.assertIn('<th scope="row">Team not listed</th><td>Naranjo</td><td>11</td>', page)
            self.assertIn('<th scope="row">Team not listed</th><td></td><td></td><td>103</td>', page)
            self.assertIn("Chips win 5th runner tie-breaker 23 to 31", page)
        crystal = (directory / "XCCRY00ag.html").read_text()
        self.assertIn('<th scope="row">Impala</th><td></td><td>3</td><td></td>', crystal)
        tamalpa = (directory / "XCTAM00ag.html").read_text()
        self.assertIn("GVH wins 3rd runner tie-breaker 20 to 25", tamalpa)
        self.assertIn('<h2 id="VeteranMen">Veteran Men</h2>', tamalpa)

    def test_cross_country_team_places_and_tiebreak(self):
        directory = self.site / "data/2000"
        park = (directory / "XCGGP00ag.html").read_text()
        self.assertIn('<th scope="row">1. WVTC*</th><td>3, 5, 7</td><td>15</td>', park)
        self.assertIn("WVTC wins 3rd runner tie breaker 7 to 9", park)
        self.assertIn('<th scope="row">Impalas</th><td>1, 2, 3</td><td></td>', park)
        empire = (directory / "XCEMP00ag.html").read_text()
        # The published total differs from the sum of these five places.
        self.assertIn('<th scope="row">GVH</th><td>16, 26, 28, 30, 31</td><td>125</td>', empire)
        self.assertIn('<th scope="row">Impalas</th><td>1, 2, 4</td><td>7</td><td>6, 7</td>', empire)
        self.assertIn('<th scope="row">Impalas</th><td>1, 2, 3</td><td>6</td>', empire)
        women = (directory / "XCGGPW00.html").read_text()
        self.assertIn('href="XCGGP00.html"', women)

    def test_championship_results_without_printed_places(self):
        directory = self.site / "data/2000"
        women = (directory / "XCChampsWomen00.html").read_text()
        self.assertEqual(women, (directory / "XCChamps00.html").read_text())
        self.assertIn('<th scope="row">Sarna Becker</th><td>Farm Team</td><td>Open</td><td>23:31</td>', women)
        for stem in ("XCChampsMen00", "XCChampsMasters00"):
            self.assertIn(f'href="{stem}.html"', women)
        masters = (directory / "XCChampsMasters00.html").read_text()
        self.assertIn('<th scope="row">Terence Boynton</th><td>Reebok Aggies</td><td>40-44</td>', masters)
        self.assertEqual(masters.count("<td>33:45</td>"), 5)

    def test_cross_country_notices_and_edition_differences(self):
        data = self.site / "data"
        presidio = (data / "2006/XCPRE2006.html").read_text()
        self.assertIn("Disqualified by the Referee", presidio)
        self.assertEqual(presidio.count('<td></td><th scope="row">*'), 4)
        self.assertIn('href="XCPRE2006pa.html"', presidio)
        notice = (data / "2003/XCTAM2003.html").read_text()
        self.assertLess(notice.index("invalidate the results"), notice.index("<table"))
        for suffix, age, club in (("", "38", "Pamakids"), ("a", "18", "UCSC")):
            page = (data / f"2008/XCTAM2008{suffix}.html").read_text()
            self.assertIn(f'<td>Malinda</td><td>F</td><td>{age}</td><td>O</td><td>{club}</td>', page)

    def test_fleet_mile_divisions_and_heats(self):
        for year, counts in (
            (2006, [18, 10, 37, 41, 55, 22, 21, 42]),
            (2007, [13, 7, 6, 16, 14, 17, 22, 39, 2, 9, 12, 13, 4, 40,
                    8, 3, 3, 4, 1, 10, 4, 5, 7, 12, 6, 30, 4, 13]),
        ):
            page = (self.site / f"data/{year}/RRMile{year}.html").read_text(encoding="utf-8")
            events = re.findall(r'<li><a href="#([^"]+)">(.*?)</a></li>', page)
            tables = re.findall(r'<table aria-labelledby="([^"]+)">(.*?)</table>', page, re.S)
            self.assertEqual([key for key, _ in tables], [key for key, _ in events])
            self.assertEqual(len(set(key for key, _ in events)), len(counts))
            self.assertEqual(len(set(label for _, label in events)), len(counts))
            self.assertEqual([table.count('<th scope="row">') for _, table in tables], counts)
            for (key, label), (_, table) in zip(events, tables):
                self.assertIn(f'<h2 id="{key}">{label}</h2>', page)
                self.assertIn(f'role="region" aria-labelledby="{key}" tabindex="0"', page)
                width = table.count('<th scope="col">')
                self.assertIn(width, (7, 8))
                for row in re.findall(r'<tr>(.*?)</tr>', table)[1:]:
                    self.assertEqual(row.count("<td>") + 1, width, row)
            if year == 2006:
                self.assertIn("July 9, 2006", page)
                self.assertIn("rounded up to next full second", page)
                self.assertIn('id="Combined">OPEN MEN', page)
                self.assertIn('Elinor Yee</th><td>Folsom CA</td><td>33</td><td>02:41.8</td>'
                              '<td>05:33.0</td><td>5:33/M</td><td></td>', page)
            else:
                self.assertIn("June 3, 2007", page)
                self.assertIn("Cristian Morinico", tables[8][1])
                self.assertIn("Samir Benouar", tables[-1][1])
                self.assertEqual([i for i, (_, table) in enumerate(tables) if ">Heat</th>" in table], [7, 13, 25])
                self.assertIn('Betsy Keever</th><td>San Francisco CA</td><td>92</td><td>32</td>'
                              '<td>1 F 30-34</td><td>4:54.3</td><td>A</td>', tables[25][1])

    def test_results_and_printed_forms_publish_scoped_headers(self):
        cases = [
            ("data/2001/XCMensStand2001.html", '<th scope="col" data-archive-cell', 65),
            ("data/2002/QD02.html", '<th scope="col" data-archive-cell', 9),
            ("data/2008/officialscalendar2008.html", '<th data-archive-cell scope="col"', 9),
            ("data/2005/YXC1120Results.html", '<th scope="col" data-archive-cell', 60),
            ("data/2006/XCTAM2006.html", '<th scope="col" data-archive-cell', 27),
            ("data/2007/YTFApr28Entry.html", '<th data-archive-cell scope="col"', 21),
        ]
        for filename, header, count in cases:
            with self.subTest(filename=filename):
                markup = (self.site / filename).read_text(encoding="utf-8")
                self.assertEqual(markup.count(header), count)
                self.assertNotIn("data-archive-header-row=", markup)
                self.assertNotIn("data-archive-row-header=", markup)

    def test_shared_2005_indexes_keep_season_and_race_destinations(self):
        for filename in ("XCstandings.html", "2005/xcstandings2005.html", "2004/2005/xcstandings2005.html"):
            page = (self.site / "data" / filename).read_text(encoding="utf-8")
            labels = re.findall(r'aria-label="([A-Z]+ standings [0-9]{4})"', page)
            self.assertEqual(len(set(labels)), 20)
            self.assertIn("TEAM standings 1998", labels)
            self.assertIn("WOMEN standings 2005", labels)
            self.assertEqual(page.count('<th scope="col"'), 8)
        for filename in ("UMresults.html", "2005/umresults2005.html", "2004/2005/umresults2005.html"):
            page = (self.site / "data" / filename).read_text(encoding="utf-8")
            table = page.split('<th scope="col">Date</th>')[1].split('</table>')[0]
            self.assertIn('<th scope="col">Race</th>', table)
            self.assertEqual(table.count('<a href='), 24)
            self.assertIn('href="/data/1998/UMResults98.html"', table)
            self.assertIn('href="/data/2005/QD05.html"', table)

    def test_historical_race_indexes_keep_headers_and_links(self):
        for filename, rows, headers, links in (
            ("1998/UMResults98.html", 13, 4, 11),
            ("1999/UMResults99.html", 15, 4, 13),
            ("2001/YXCResults2001.html", 10, 2, 4),
            ("2002/YXCResults2002.html", 11, 2, 10),
            ("2003/YXCResults2003.html", 13, 2, 12),
            ("2004/RWIndResults2004.html", 7, 3, 12),
            ("2004/YXCResults2004.html", 12, 1, 11),
            ("2005/rwresults2005.html", 7, 3, 12),
            ("2005/yxcresults2005.html", 12, 1, 11),
            ("2006/rwresults2006.html", 7, 3, 12),
            ("2006/yxcresults2006.html", 11, 1, 10),
            ("2007/rwresults2007.html", 8, 2, 7),
            ("2007/yxcresults2007.html", 12, 2, 9),
            ("2008/rwresults2008.html", 6, 2, 5),
            ("2008/yxcresults2008.html", 16, 2, 0),
            ("yxcresults2007.html", 12, 2, 3),
        ):
            with self.subTest(filename=filename):
                page = (self.site / "data" / filename).read_bytes()
                start = page.index(b'<th scope="col">Date')
                table = re.split(rb"</table>", page[start:], maxsplit=1, flags=re.I)[0]
                self.assertEqual(len(re.findall(rb"</tr>", table, re.I)), rows)
                self.assertEqual(table.count(b'<th scope="col">'), headers)
                self.assertEqual(len(re.findall(rb"<a\s", table, re.I)), links)
                self.assertEqual(len(re.findall(rb"</a>", table, re.I)), links)

    def test_archive_table_scope_and_spacers(self):
        for filename, columns, spacers in (
            ("2004/WS04.html", 10, 0),
            ("2006/WS06.html", 14, 0),
            ("2005/rrstandings2005.html", 13, 3),
            ("umstandings.html", 13, 5),
            ("2005/officalcalendar.html", 8, 0),
        ):
            with self.subTest(filename=filename):
                markup = (self.site / "data" / filename).read_text(encoding="utf-8")
                self.assertEqual(markup.count('<th scope="col"'), columns)
                self.assertEqual(markup.count('<td data-archive-spacer'), spacers)
                self.assertNotIn("<!-- archive:repeat-race-header", markup)

        calendar = (self.site / "data/2005/officalcalendar.html").read_text(encoding="utf-8")
        sections = re.findall(r"<tbody>(.*?)</tbody>", calendar, re.S)
        self.assertEqual(len(sections), 3)
        for section, label in zip(sections, ("OPEN AND COLLEGIATE", "HIGH SCHOOL", "YOUTH")):
            self.assertEqual(re.findall(r'<th scope="rowgroup" colspan="8">([^<]+)</th>', section), [label])

    def test_index_and_sitemap_include_both_public_paths(self):
        index = Links()
        index.feed((self.site / INDEX).read_text(encoding="utf-8"))
        sitemap = ElementTree.parse(self.site / SITEMAP)
        self.assertIsNone(sitemap.find(".//{*}lastmod"), "Git checkout dates are not publication dates")
        locations = {node.text for node in sitemap.iterfind(".//{*}loc")}
        for path in (CANONICAL, MIRROR):
            self.assertIn(path.removeprefix("data/"), index.anchors)
            self.assertIn(f"https://www.pausatf.org/{path}", locations)

    def test_portable_package_restores_independently(self):
        # Exercise the historical .tar layout with files, mirrors and generated outputs.
        package = self.work / "portable.tar"
        members = (CANONICAL, MIRROR, STYLESHEET, INDEX, SITEMAP, IMAGE, "indexcoach.html")
        with tarfile.open(package, "w") as archive:
            for name in members:
                archive.add(self.site / name, arcname=name)
        restored = self.work / "restored"
        restored.mkdir()
        with tarfile.open(package, "r") as archive:
            archive.extractall(restored, filter="data")
        for name in members:
            with self.subTest(name=name):
                self.assertEqual((restored / name).read_bytes(), (self.site / name).read_bytes())
        mirror = restored / MIRROR
        self.assertTrue(mirror.resolve(strict=True).is_relative_to(restored.resolve()))
        self.assertEqual(mirror.read_bytes(), (restored / CANONICAL).read_bytes())
        self.assertEqual((restored / IMAGE).read_bytes(), (ROOT / "content" / IMAGE).read_bytes())

        upload = restored / "data/current-results.txt"
        upload.write_bytes(b"Newer uploaded results")
        subprocess.run([sys.executable, ROOT / "scripts/generate_data_index.py", restored / "data"],
                       check=True, capture_output=True)
        self.assertEqual(upload.read_bytes(), b"Newer uploaded results")
        links = Links()
        links.feed((restored / INDEX).read_text(encoding="utf-8"))
        self.assertIn(upload.name, links.anchors)

    def test_populated_destination_preserves_operator_files(self):
        existing = self.work / "existing"
        existing.mkdir()
        note = existing / "current-results.txt"
        note.write_bytes(b"Uploaded after the archive release\n")
        result = subprocess.run([sys.executable, BUILD, existing], cwd=self.work, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(existing.iterdir()), [note])
        self.assertEqual(note.read_bytes(), b"Uploaded after the archive release\n")
