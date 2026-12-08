"""Publish row headers in legacy form tables without rewriting their cell contents."""

from html.parser import HTMLParser
import re


MARKER = ' data-archive-row-header="'
COLUMN = re.compile(r' data-archive-row-header="([1-9][0-9]*)"')


class RowHeaders(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.lines = [0, *(match.end() for match in re.finditer("\n", source))]
        self.tables = []
        self.cell = None
        self.has_label = False
        self.edits = []

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.cell is not None:
                raise ValueError("A table used as a row label must have an explicit header")
            opening = self.get_starttag_text()
            column = COLUMN.search(opening)
            self.tables.append([int(column[1]) if column else 0, 0])
            if column:
                pos = self.position()
                self.edits.append((pos + column.start(), pos + column.end(), ""))
        elif self.tables and self.tables[-1][0]:
            self.start_cell(tag)

    def start_cell(self, tag):
        table = self.tables[-1]
        if tag == "tr":
            table[1] = 0
        elif tag in {"td", "th"}:
            table[1] += 1
            if tag == "td" and table[1] == table[0]:
                self.cell = self.position()
                self.has_label = False

    def handle_data(self, data):
        if self.cell is not None and any(character.isalnum() for character in data):
            self.has_label = True

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            if self.has_label:
                self.edits.append((self.cell, self.cell + 3, '<th data-archive-cell scope="row"'))
                end = self.position()
                self.edits.append((end, end + 4, "</th"))
            self.cell = None
        elif tag == "table" and self.tables:
            self.tables.pop()


def render_row_headers(source):
    parser = RowHeaders(source)
    parser.feed(source)
    parser.close()
    parts = []
    cursor = 0
    for start, end, replacement in sorted(parser.edits):
        parts.extend((source[cursor:start], replacement))
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)
