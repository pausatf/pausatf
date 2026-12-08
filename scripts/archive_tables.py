"""Render the PAUSATF archive’s shared results, eligibility lists and coach directories."""

import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

FAMILY_PAGES = {
    "road-comp": {"data/2007/rrcomplist2007.html", "data/2008/rrcomplist2008.html"},
    "coach-directory": {
        "data/coachlist.html",
        "data/coachlist2006.html",
        "data/coachlistB6.html",
        "data/coachlistB7.html",
    },
    "mile-2005": {
        "data/2004/2005/RRMile2005.html",
        "data/2005/RRMile2005b.html",
    },
}
MARKER = re.compile(
    r'<!-- archive-rows: ([a-z0-9-]+)/([a-z0-9-]+) '
    r'("(?:\\[nt]|[ \t])*") (single|double) -->'
)
SECTION = re.compile(r"<!-- archive-rows: section ([a-z0-9-]+)/([a-z0-9-]+) -->")
SCHOOL_COLUMN = '<td width=262 valign=top style="width:196.85pt">'
DEFINITION = re.compile(r'{% template ([a-z0-9_-]+) %}(.*?){% endtemplate %}', re.S)
INCLUDE = re.compile(r'{% include ([a-z0-9_-]+) %}')
FIELD = re.compile(r'{{([a-z0-9_]+)(:attr)?}}')


def _export_whitespace(markup):
    return markup.replace("{% space %}", " ").replace("{% tab %}", "\t")


def _load_family(source):
    records = json.loads((source / "records.json").read_bytes())
    markup = (source / "templates.html").read_bytes().decode("utf-8")
    markup = _export_whitespace(markup)
    templates = dict(DEFINITION.findall(markup))
    if not templates or DEFINITION.sub("", markup).strip():
        raise ValueError(f"Invalid archive template definitions in {source}")
    # Row templates share the original spreadsheet and directory cell layouts.
    expanded = {
        name: INCLUDE.sub(lambda match: templates[match[1]], template)
        for name, template in templates.items()
    }
    return records, expanded


def render_tables(relative_path, text, sources):
    """Expand result or directory groups in one page, preserving its export spacing."""
    if "<!-- archive-rows:" not in text:
        return text

    page = Path(relative_path).as_posix().removeprefix("content/")
    source = Path(sources)
    tables = source if source.name == "tables" else source / "tables"
    families = {}

    def group(marker):
        family, name, separator, spacing = marker.groups()
        if page not in FAMILY_PAGES.get(family, ()):
            raise ValueError(f"Unexpected archive table family {family} in {page}")
        if family not in families:
            families[family] = _load_family(tables / family)
        records, templates = families[family]
        rows = []
        for row in records[name]["rows"]:
            def value(slot):
                key = slot[1]
                text_value = row[key]
                if key == "website" and urlsplit(text_value).scheme not in {"http", "https"}:
                    raise ValueError(f"Invalid school website in {page}, group {name}")
                return html.escape(text_value, quote=bool(slot[2]))

            row_html = FIELD.sub(value, templates[row["layout"]])
            repetitions = row.get("blank_rows", 1)
            if "blank_rows" in row and (
                family != "road-comp" or not row["layout"].startswith("blank-")
                or set(row) != {"layout", "blank_rows"}
                or type(repetitions) is not int or not 1 <= repetitions <= 1000
            ):
                raise ValueError(f"Invalid blank spreadsheet row count in {page}")
            rows.extend([row_html] * repetitions)
        rendered = json.loads(separator).join(rows)
        return rendered.replace("\n", "\n\n") if spacing == "double" else rendered

    def render_section(marker):
        family, name = marker.groups()
        if page not in FAMILY_PAGES.get(family, ()):
            raise ValueError(f"Unexpected archive table family {family} in {page}")
        section_path = tables / family / "sections" / (name + ".html")
        section_text = section_path.read_bytes().decode("utf-8")
        section_text = MARKER.sub(group, _export_whitespace(section_text))
        if family == "coach-directory":
            # The B7 export lost the school cell's style. Preserve its published layout.
            cell = '<td width=262 valign=top ">' if page == "data/coachlistB7.html" else SCHOOL_COLUMN
            section_text = section_text.replace("{% school-column-cell %}", cell)
            if page == "data/coachlist2006.html":
                section_text = section_text.replace("\n", "\n\n")
        return section_text

    result = SECTION.sub(render_section, _export_whitespace(text))
    result = MARKER.sub(group, result).replace("{% school-column-cell %}", SCHOOL_COLUMN)
    if "<!-- archive-rows:" in result:
        raise ValueError(f"Malformed archive row marker in {page}")
    return result
