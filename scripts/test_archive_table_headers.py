import unittest

from archive_table_headers import CROSS_COUNTRY_HEAT_SHEETS, render_table_headers


class PrintedFormHeadersTests(unittest.TestCase):
    def test_publish_role_column_preserving_printed_form_cells(self):
        row = '<tr><td>•</td><td width="120"><b>Finish line</b></td><td>10</td></tr>'
        empty = '<tr><td></td><td>---</td><td></td></tr>'
        source = "<table>" + row + empty + "</table>"
        expected = row.replace('<td width=', '<th data-archive-cell scope="row" width=').replace('</b></td>', '</b></th>')
        self.assertEqual(render_table_headers(source, "data/2006/YTFVolunteers2006.html"),
                         "<table>" + expected + empty + "</table>")
        self.assertEqual(render_table_headers(source), source)

    def test_publish_named_columns_and_preserve_the_empty_corner(self):
        empty = '<td></td>'
        name = '<td>Athlete</td>'
        for style, opening in [('native', '<th scope="col">'), ('keep-cell-style', '<th data-archive-cell scope="col">')]:
            row = f'<tr data-archive-header-row="{style}">{empty}{name}</tr>'
            self.assertEqual(render_table_headers('<table>' + row + '</table>'),
                             '<table><tr>' + empty + opening + 'Athlete</th></tr></table>')

    def test_heat_sheets_require_all_ten_complete_headings(self):
        heading = "<tr><td>Place</td><td>Name</td><td>Team</td><td>Time</td></tr>"
        athlete = "<tr><td>1</td><td>Jane</td><td>Team</td><td>15:33</td></tr>"
        page = sorted(CROSS_COUNTRY_HEAT_SHEETS)[0]
        heat = "<table>" + heading + athlete + "</table>"
        result = render_table_headers(heat * 10, page)
        self.assertEqual(result.count('<th scope="col">'), 40)
        self.assertEqual(result.count(athlete), 10)
        bad_rows = {
            "missing table": heat * 9,
            "eleventh table": heat * 11,
            "two labels in one heat and none in another": heat * 8
            + "<table>" + heading * 2 + "</table><table>" + athlete + "</table>",
            "misplaced labels": heat * 9 + "<table>" + athlete + heading + "</table>",
            "repeated labels": heat * 9 + "<table>" + heading + athlete + heading + "</table>",
            "fifth label": heat * 9 + heat.replace("Time</td>", "Time</td><td>Extra</td>"),
            "extra header cell": heat * 9 + heat.replace("Time</td>", "Time</td><th>Extra</th>"),
            "spanning label": heat * 9 + heat.replace("<td>Name", '<td colspan="2">Name'),
            "wrong order": heat * 9 + heat.replace("Name</td><td>Team", "Team</td><td>Name"),
            "unclosed heat": heat * 9 + heat.removesuffix("</table>"),
        }
        for problem, source in bad_rows.items():
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                render_table_headers(source, page)
