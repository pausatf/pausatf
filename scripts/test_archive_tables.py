"""Check the archived Mile results through their shared publication template."""

from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

from archive_tables import render_race_columns, render_tables


SOURCE = Path(__file__).resolve().parents[1] / "archive-src"
SECTION = "<!-- archive-rows: section mile-2005/age-group-results -->"


class ColumnHeadings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag == "th":
            self.cell = []
            self.scope = dict(attrs).get("scope")

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag == "th":
            self.row.append((self.scope, "".join(self.cell).strip()))
            self.cell = None
        elif tag == "tr" and self.row:
            self.rows.append(self.row)


class SharedRaceColumnsTests(unittest.TestCase):
    def test_road_forms_keep_their_labels_and_blank_spacers(self):
        for style in ("plain", "centered-road"):
            headings = ColumnHeadings()
            headings.feed(render_race_columns(f"<tr><!-- archive:race-columns road-bib {style} --></tr>", SOURCE))
            labels = ("Place", "Name", "City", "Bib No", "Age", "Age Group", "Time", "Pace")
            self.assertEqual(headings.rows, [[("col", label) for label in labels]])
        team = render_race_columns("<!-- archive:race-columns golden-gate golden-gate -->", SOURCE)
        self.assertEqual(team.count("<td "), 3)
        self.assertEqual(team.count('<th scope="col"'), 6)

    def test_incompatible_column_layouts_fail_the_build(self):
        for marker in ("road-bib walk", "golden-gate bold", "road-bib"):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                render_race_columns(f"<!-- archive:race-columns {marker} -->", SOURCE)


class MileResultsTests(unittest.TestCase):
    def test_every_division_has_its_original_column_labels(self):
        markup = render_tables("data/2005/RRMile2005b.html", SECTION, SOURCE)
        tables = re.findall(r"<table\b.*?</table>", markup, re.DOTALL)
        self.assertEqual(len(tables), 8)
        self.assertEqual(tables[1], tables[3])
        seven = [("col", name) for name in ("Place", "Name", "City", "Age", "Split", "Finish", "Pace")]
        for table, divisions, heat in zip(tables, (3, 5, 2, 5, 2, 2, 1, 1),
                                          (False, False, False, False, True, False, True, True)):
            headings = ColumnHeadings()
            headings.feed(table)
            headings.close()
            labels = seven + ([("col", "Heat")] if heat else [])
            self.assertEqual(headings.rows, [labels] * divisions)
