import unittest

from archive_row_headers import render_row_headers


class PrintedFormHeadersTests(unittest.TestCase):
    def test_publish_role_column_preserving_printed_form_cells(self):
        row = '<tr><td>•</td><td width="120"><b>Finish line</b></td><td>10</td></tr>'
        empty = '<tr><td></td><td>---</td><td></td></tr>'
        source = '<table data-archive-row-header="2">' + row + empty + '</table>'
        expected = row.replace('<td width=', '<th data-archive-cell scope="row" width=').replace('</b></td>', '</b></th>')
        self.assertEqual(render_row_headers(source + '<table>' + row + '</table>'),
                         '<table>' + expected + empty + '</table><table>' + row + '</table>')
