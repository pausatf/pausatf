import unittest

from archive_table_headers import render_table_headers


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
