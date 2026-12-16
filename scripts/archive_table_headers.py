"""Publish accessible headers from the row and column annotations in historical forms."""

from dataclasses import dataclass
from html.parser import HTMLParser
import re


HEADER_ROW = re.compile(r' data-archive-header-row="(native|keep-cell-style)"')


@dataclass
class Table:
    column: int = 0
    heading_style: str = ""


CROSS_COUNTRY_HEAT_SHEETS = {
    "data/2003/YXCResultsNov16.htm",
    "data/2006/YXCNov04Results.html",
}


# In the walking results the second cell names the athlete or team. In the
# volunteer roster it names the position. Both forms leave unused rows blank.
PRINTED_ROW_LABELS = {
    "data/2005/RWteamresults2005.html": 2,
    "data/2006/YTFVolunteers2006.html": 2,
}
HEADER_SHEETS = CROSS_COUNTRY_HEAT_SHEETS | PRINTED_ROW_LABELS.keys()


class SourceEdits(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.lines = [0, *(match.end() for match in re.finditer("\n", source))]
        self.edits = []

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def promote_cell(self, start, opening):
        end = self.position()
        self.edits.extend(((start, start + 3, opening), (end, end + 4, "</th")))


class HeatSheetHeaders(SourceEdits):
    """Each heat has one table beginning with the four printed column names."""

    columns = ["Place", "Name", "Team", "Time"]

    def __init__(self, source):
        super().__init__(source)
        self.heats = 0
        self.row_count = None
        self.labels = None
        self.cell_text = None
        self.cell_start = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.row_count is not None:
                raise ValueError("Unexpected nested heat table")
            self.row_count = 0
        elif tag == "tr":
            if self.row_count is None or self.labels is not None:
                raise ValueError("Unexpected heat row")
            self.labels = []
        elif tag in {"td", "th"}:
            if tag != "td" or self.labels is None or self.cell_text is not None:
                raise ValueError("Expected a printed data cell in the heat sheet")
            if self.row_count == 0 and any(key in {"colspan", "rowspan"} and value != "1" for key, value in attrs):
                raise ValueError("Expected one column per heat heading")
            self.cell_text = []
            self.cell_start = self.position()

    def handle_data(self, data):
        if self.cell_text is not None:
            self.cell_text.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"}:
            if tag != "td" or self.cell_text is None:
                raise ValueError("Unexpected end of heat cell")
            self.labels.append("".join(self.cell_text).strip())
            self.cell_text = None
            if self.row_count == 0:
                self.promote_cell(self.cell_start, '<th scope="col"')
        elif tag == "tr":
            if self.labels is None or self.cell_text is not None:
                raise ValueError("Incomplete heat row")
            if (self.labels == self.columns) != (self.row_count == 0):
                raise ValueError("Expected Place, Name, Team, Time only in the first row of each heat")
            self.row_count += 1
            self.labels = None
        elif tag == "table":
            if not self.row_count or self.labels is not None:
                raise ValueError("Incomplete heat table")
            self.heats += 1
            self.row_count = None

    def close(self):
        super().close()
        if self.heats != 10 or self.row_count is not None:
            raise ValueError("Expected ten heat headings in ten complete tables")


class TableHeaders(SourceEdits):
    def __init__(self, source, row_label_column):
        super().__init__(source)
        self.row_label_column = row_label_column
        self.tables = []
        self.cell = None
        self.has_label = False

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
            self.tables.append(Table())
        elif self.tables:
            self.table_tag(tag, self.tables[-1])

    def table_tag(self, tag, table):
        if tag == "tr":
            table.column = 0
            table.heading_style = self.annotation(HEADER_ROW)
        elif tag in {"td", "th"}:
            table.column += 1
            if tag == "td" and (table.heading_style or table.column == self.row_label_column):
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
                self.promote_cell(*self.cell)
            self.cell = None
        elif tag == "table" and self.tables:
            self.tables.pop()


REPEAT_RACE_HEADER = "<!-- archive:repeat-race-header -->"


def repeat_race_header(source):
    """Repeat the printed labels at page breaks in a single long results table."""
    tables = re.split(r"(<table\b[^>]*>|</table\s*>)", source, flags=re.I)
    if len(tables) != 5 or REPEAT_RACE_HEADER not in tables[2]:
        raise ValueError("Expected one race table containing the repeated headers")
    first = re.match(r"\s*(?:<tbody\b[^>]*>\s*)?(<tr\b[^>]*>.*?</tr\s*>)", tables[2], re.I | re.S)
    if not first or '<th scope="col"' not in first[1] or REPEAT_RACE_HEADER in first[1]:
        raise ValueError("Expected a printed race header in the first row")
    tables[2] = tables[2].replace(REPEAT_RACE_HEADER, first[1])
    result = "".join(tables)
    if REPEAT_RACE_HEADER in result:
        raise ValueError("Repeated header outside the race table")
    return result


def render_table_headers(source, page=""):
    parser = HeatSheetHeaders(source) if page in CROSS_COUNTRY_HEAT_SHEETS else TableHeaders(source, PRINTED_ROW_LABELS.get(page))
    parser.feed(source)
    parser.close()
    parts = []
    cursor = 0
    for start, end, replacement in sorted(parser.edits):
        parts.extend((source[cursor:start], replacement))
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)
