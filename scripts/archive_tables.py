"""Render the shared race-result and coach-directory rows of the PAUSATF archive."""

import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

FAMILY_PAGES = {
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
DEFINITION = re.compile(r'{% template ([a-z0-9_-]+) %}(.*?){% endtemplate %}', re.S)
INCLUDE = re.compile(r'{% include ([a-z0-9_-]+) %}')
FIELD = re.compile(r'{{([a-z0-9_]+)(:attr)?}}')


def _load_family(source):
    records = json.loads((source / "records.json").read_bytes())
    markup = (source / "templates.html").read_bytes().decode("utf-8")
    markup = markup.replace("{% space %}", " ").replace("{% tab %}", "\t")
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

            rows.append(FIELD.sub(value, templates[row["layout"]]))
        rendered = json.loads(separator).join(rows)
        return rendered.replace("\n", "\n\n") if spacing == "double" else rendered

    result = MARKER.sub(group, text)
    if "<!-- archive-rows:" in result:
        raise ValueError(f"Malformed archive row marker in {page}")
    return result
