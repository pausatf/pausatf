"""Publish accessible headers from the row and column annotations in historical forms."""

from dataclasses import dataclass
from html.parser import HTMLParser
import re


ROW_LABEL = re.compile(r' data-archive-row-header="([1-9][0-9]*)"')
HEADER_ROW = re.compile(r' data-archive-header-row="(native|keep-cell-style)"')


@dataclass
class Table:
    label_column: int = 0
    column: int = 0
    heading_style: str = ""


class TableHeaders(HTMLParser):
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

    def annotation(self, pattern):
        match = pattern.search(self.get_starttag_text())
        if match:
            pos = self.position()
            self.edits.append((pos + match.start(), pos + match.end(), ""))
            return match[1]
        return ""

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.cell is not None:
                raise ValueError("A nested table cannot be a generated header")
            self.tables.append(Table(label_column=int(self.annotation(ROW_LABEL) or 0)))
        elif self.tables:
            self.table_tag(tag, self.tables[-1])

    def table_tag(self, tag, table):
        if tag == "tr":
            table.column = 0
            table.heading_style = self.annotation(HEADER_ROW)
        elif tag in {"td", "th"}:
            table.column += 1
            if tag == "td" and (table.heading_style or table.column == table.label_column):
                scope = "col" if table.heading_style else "row"
                style = '' if table.heading_style == "native" else ' data-archive-cell'
                self.cell = (self.position(), f'<th{style} scope="{scope}"')
                self.has_label = False

    def handle_data(self, data):
        if self.cell is not None and data.strip():
            self.has_label |= any(character.isalnum() for character in data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            if self.has_label:
                start, opening = self.cell
                self.edits.append((start, start + 3, opening))
                end = self.position()
                self.edits.append((end, end + 4, "</th"))
            self.cell = None
        elif tag == "table" and self.tables:
            self.tables.pop()


def render_table_headers(source):
    parser = TableHeaders(source)
    parser.feed(source)
    parser.close()
    parts = []
    cursor = 0
    for start, end, replacement in sorted(parser.edits):
        parts.extend((source[cursor:start], replacement))
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)
