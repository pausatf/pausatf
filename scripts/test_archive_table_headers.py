import unittest

from archive_table_headers import render_table_headers, repeat_race_header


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

    def test_race_page_breaks_reuse_the_first_row_only_inside_the_table(self):
        marker = "<!-- archive:repeat-race-header -->"
        header = '<TR><th scope="col">Runner</th><th scope="col">Time</th></TR>'
        row = "<tr><td>Sample</td><td>19:30</td></tr>"
        page = f"<TABLE>\n{header}{row}{marker}{row}{marker}</TABLE>"
        self.assertEqual(repeat_race_header(page), page.replace(marker, header))
        body = page.replace("<TABLE>", "<TABLE><tbody>").replace("</TABLE>", "</tbody></TABLE>")
        self.assertEqual(repeat_race_header(body), body.replace(marker, header))
        for invalid in (page + marker, page + page, page.replace(header, row), page.replace(header, marker)):
            with self.subTest(page=invalid), self.assertRaises(ValueError):
                repeat_race_header(invalid)
