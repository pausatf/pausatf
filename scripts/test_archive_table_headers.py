import unittest

from archive_table_headers import CROSS_COUNTRY_HEAT_SHEETS, render_table_headers


class PrintedFormHeadersTests(unittest.TestCase):
    def test_publish_role_column_preserving_printed_form_cells(self):
        row = '<tr><td>•</td><td width="120"><b>Finish line</b></td><td>10</td></tr>'
        empty = '<tr><td></td><td>---</td><td></td></tr>'
        source = '<table data-archive-row-header="2">' + row + empty + '</table>'
        expected = row.replace('<td width=', '<th data-archive-cell scope="row" width=').replace('</b></td>', '</b></th>')
        self.assertEqual(render_table_headers(source + '<table>' + row + '</table>'),
                         '<table>' + expected + empty + '</table><table>' + row + '</table>')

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
        with self.assertRaisesRegex(ValueError, "ten heat headings"):
            render_table_headers(heat * 9, page)
