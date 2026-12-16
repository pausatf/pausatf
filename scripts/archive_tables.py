"""Render the PAUSATF archive’s shared results, eligibility lists and coach directories."""

import csv
import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

FAMILY_PAGES = {
    "bay-12k": {"data/2008/RR12KATB2008.html"},
    "golden-gate": {"data/1999/XCGGP99w.html"},
    "roseville": {"data/2008/yxcroseville2008.html"},
    "cross-country-1998": {"data/1998/XCEMP98.html", "data/1998/XCCRY98.html", "data/1998/XCSHORE98.html"},
    "youth-results-2003": {"data/2003/YTF042603R.html"},
    "youth-results-2002": {"data/2002/YTFResults042702.html"},
    "volunteers-2006": {"data/2006/YTFVolunteers2006.html"},
    "track-points-2008": {"data/2008/tfgppoints6.28.08.html"},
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


MILE_ROW_INDENTS = {
    "row": "\n ",
    "paragraph": "\n\n ",
    "spreadsheet": "\n" + "\t" * 11,
    "spreadsheet-nested": "\n" + "\t" * 12,
    "document": "\n" + "\t" * 3,
}


def _render_record(row, templates):
    def value(slot):
        key = slot[1]
        text = row[key]
        if key == "website" and urlsplit(text).scheme not in {"http", "https"}:
            raise ValueError("Invalid school website in archive directory")
        return html.escape(text, quote=bool(slot[2]))

    return FIELD.sub(value, templates[row["layout"]])


RACE_COLUMNS = re.compile(r"<!-- archive:race-columns ([a-z0-9-]+) ([a-z0-9-]+) -->")


def render_race_columns(text, sources):
    """Share printed column names across meets while retaining each form's styling."""
    records, templates = _load_family(sources / "tables/race-headers")

    def cells(match):
        labels = records["columns"][match[1]]
        styles = records["styles"].get(match[2], [match[2]] * len(labels))
        if len(labels) != len(styles):
            raise ValueError("Expected one style per race column")
        output = []
        for label, style in zip(labels, styles):
            if bool(label) != ("{{label}}" in templates[style]):
                raise ValueError("Race labels and spacer cells must match")
            output.append(_render_record({"label": label, "layout": style}, templates))
        return "".join(output)

    text = RACE_COLUMNS.sub(cells, text)
    if "<!-- archive:race-columns" in text:
        raise ValueError("Invalid race columns marker")
    return text


def _mile_table_opening(table):
    width, points = int(table["width"]), int(table["points"])
    if table["layout"] == "document":
        return (f"<table class=MsoNormalTable border=0 cellspacing=0 cellpadding=0 width={width} "
                f"style='width:{points}.0pt;border-collapse:collapse'>")
    if table["layout"] != "spreadsheet":
        raise ValueError(f"Unknown Mile table layout: {table['layout']}")
    parts = [f"<table x:str border=0 cellpadding=0 cellspacing=0 width={width} style='border-collapse:\n"
             f" collapse;table-layout:fixed;width:{points}pt'>"]
    for col in table["columns"]:
        style = col.get("style")
        if style is not None and not re.fullmatch(r"xl[0-9]+", style):
            raise ValueError(f"Invalid spreadsheet column style: {style}")
        attributes = f" class={style}" if style else ""
        separator = "\n\n " if col.get("paragraph") else "\n "
        parts.append(f"{separator}<col{attributes} width={int(col['pixels'])} style='width:{int(col['points'])}pt'>")
    return "".join(parts)


def _mile_row(row, division, records, templates):
    if "results" in row:
        entrants = records[row["results"]]["rows"]
        return row.get("separator", "\n ").join(_render_record(entrant, templates) for entrant in entrants)
    if "conditional" in row:
        return {"columns": "<![if supportMisalignedColumns]>", "end": "<![endif]>"}[row["conditional"]]
    text = _render_record({**division, **row}, templates)
    # Word and Excel put additional blank lines at different positions in the same layout.
    lines = text.split("\n")
    for index in row.get("blank_lines", []):
        lines.insert(index, "")
    return "\n".join(lines)


def _render_mile_section(section_path, records, templates):
    section = json.loads(section_path.read_bytes())
    tables = {}
    for key, table in section["tables"].items():
        parts = [_mile_table_opening(table)]
        for division in table["divisions"]:
            for row in division["rows"]:
                parts.append(MILE_ROW_INDENTS[row.get("indent", "row")])
                parts.append(_mile_row(row, division, records, templates))
        tables[key] = "".join(parts) + "\n</table>"
    # The original publication prints its women's masters results a second time.
    first, *remaining = (tables[key] for key in section["order"])
    return first + "\n" + "\n\n".join(remaining)


DIVISIONS = {
    group.lower() + division.upper(): f"{division} {group}"
    for division in ("Open", "Masters", "Seniors", "Super-Seniors", "Veterans", "40+", "50+", "60+", "70+", "80+")
    for group in ("Men", "Women")
}


def division_navigation(text, table_class):
    """Only link divisions present after the Masters edition overrides."""
    targets = set(re.findall(r'<a name="([a-zA-Z0-9+-]+)">', text))
    links = [f'<a href="#{key}">{label}</a>' for key, label in DIVISIONS.items() if key in targets]
    if len(links) != text.count(f'class="{table_class}"'):
        raise ValueError("Expected one division link per scoring table")
    return '<nav aria-label="Divisions">' + " | ".join(links) + "</nav>"


def road_team_tables(divisions):
    """Keep the printed order, including ties, incomplete times and spacer rows."""
    output = []
    for key, rows in divisions.items():
        label = DIVISIONS[key]
        output.extend((
            f'<h2><a name="{key}">{label}</a></h2>',
            f'<table class="team-results" aria-label="{label}">',
            '<thead><!-- archive:team-header road --></thead>',
            '<tbody>',
        ))
        for row in rows:
            place, name, time, points = (html.escape(value) for value in row)
            if not any(row):
                output.append('<tr aria-hidden="true"><td></td><td></td><td></td><td></td></tr>')
                continue
            opening = '<tr class="team-total">' if place else '<tr>'
            output.append(f'{opening}<td>{place}</td><th scope="row">{name}</th>'
                          f'<td>{time}</td><td>{points}</td></tr>')
        output.append('</tbody></table>')
    return "\n".join(output)


def render_team_results(text, relative, sources):
    if "<!-- archive:team-walk " in text:
        records = sources / "tables/racewalk-teams.json"
        events = json.loads(records.read_bytes())[relative.parent.name]
        columns = ("Place", "Team / Athlete", "Time", "Score", "Points")

        def walk_table(match):
            key = match[1]
            event = events[key]
            return result_table(key, event["label"], columns, event["rows"])

        text = re.sub(r"<!-- archive:team-walk ([a-z-]+) -->", walk_table, text)
    if "<!-- archive:team-road -->" in text:
        records = sources / "tables" / "road-teams" / (relative.stem + ".json")
        text = text.replace("<!-- archive:team-road -->", road_team_tables(json.loads(records.read_bytes())))
    if "<!-- archive:team-nav -->" in text:
        text = text.replace("<!-- archive:team-nav -->", division_navigation(text, "team-results"))
    metrics = {
        "road": ("Time",),
        "cross-country": ("Score / Place",),
        "walk": ("Time", "Age Grade"),
        "hour-walk": ("Distance", "Age Grade"),
    }
    for kind, labels in metrics.items():
        columns = ("Place", "Team / Athlete", *labels, "Points")
        header = "".join(f'<th scope="col">{label}</th>' for label in columns)
        text = text.replace(f"<!-- archive:team-header {kind} -->", f"<tr>{header}</tr>")
    if "<!-- archive:team-" in text:
        raise ValueError("Unknown team results marker")
    return text


def result_table(key, label, columns, rows, *, walk_points=False, row_header=1):
    """Use the athlete or club as the row header, with or without a place column."""
    headers = "".join(f'<th scope="col">{name}</th>' for name in columns)
    output = [
        f'<h2 id="{key}">{html.escape(label, quote=False)}</h2>',
        f'<div class="race-scroll" role="region" aria-labelledby="{key}">',
        f'<table aria-labelledby="{key}">',
        f'<thead><tr>{headers}</tr></thead>',
        '<tbody>',
    ]
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(f"Unexpected result width for {label}")
        values = list(map(html.escape, row))
        if walk_points and values[-1].isdigit():
            values[-1] = f'<span class="walk-points">{values[-1]}</span>'
        cells = [f"<td>{value}</td>" for value in values]
        cells[row_header] = f'<th scope="row">{values[row_header]}</th>'
        output.append("<tr>" + "".join(cells) + "</tr>")
    output.append("</tbody></table></div>")
    return "\n".join(output)


def payout_table(relative, sources):
    """Different reports share a filename, so retain the full publication path."""
    records = sources / "tables/payouts" / relative.with_suffix(".csv")
    with records.open(encoding="utf-8", newline="") as stream:
        columns, *rows = csv.reader(stream)
    if not rows or rows[-1][:1] != ["TOTAL"] or columns[-1:] != ["TOTAL"]:
        raise ValueError(f"Missing payout totals in {relative}")
    return result_table("payouts", "Payouts by division", [html.escape(c) for c in columns], rows, row_header=0)


def xc_nationals_1996(relative, sources):
    """Keep the published team ties, unranked B race and masters time scoring."""
    rows = json.loads((sources / "tables/xc-1996" / (relative.stem + ".json")).read_bytes())
    # Junior men had two identical age fields. Masters men omitted the sex column.
    columns = ["Place", "Athlete", "Age"]
    if relative.stem != "XCNatMM":
        columns.append("Sex")
    columns.extend(("City", "State", "Club", "Time", "Pace"))
    scoring = "Times" if relative.stem in {"XCNatMM", "XCNatMW"} else "Places"
    team_columns = ["Place", "Team", scoring, "Total"]
    if relative.stem != "XCNatSMB":
        team_columns.append("Athletes")
    return "\n".join((
        result_table("individual", "Individual results", columns, rows["individual"]),
        result_table("team", "Team results", team_columns, rows["team"]),
    ))


def shoreline_results(sources):
    """Publish the same printed finishes at both historical Shoreline URLs."""
    rows = json.loads((sources / "tables/shoreline-2000.json").read_bytes())
    columns = ("Place", "Athlete", "Time", "Age group", "Group place", "Race number", "Pace")
    return "\n".join([
        (sources / "shoreline-2000.html").read_text(encoding="utf-8"),
        result_table("women", "Women", columns, rows["women"]),
        result_table("men", "Men", columns, rows["men"]),
    ])


def meet_results(records, *, edition=None):
    """Preserve printed places and event order, including ties and team scores."""
    events = json.loads(records.read_bytes())
    columns = {
        "walk-clubs": ("Rank", "Club", "PA 5K", "1 Hour", "3000m", "Mile", "20K", "10K", "Total"),
        "walk-individuals": ("Rank", "Walker", "Club", "PA 5K", "1 Hour", "3000m", "Mile", "20K", "10K", "Total"),
        "field": ("Place", "Athlete", "Affiliation", "Mark (m)", "Feet and inches"),
        "track": ("Place", "Athlete", "Affiliation", "Time"),
        "relay": ("Place", "Relay team", "Affiliation", "Time"),
        "empire-team": ("Race Place", "First Name", "Last Name", "Age", "Club", "Division", "Div Place", "Time"),
        "sierra": ("Place", "First Name", "Last Name", "Age", "Club", "Time"),
        "empire-2003": ("Place", "Last Name", "First Name", "Age", "Sex", "Time", "Club"),
        "tamalpa-2003": ("First Name", "Last Name", "Sex", "Age", "Division", "Club", "Time",
                         "Place in Division", "Overall Place in Race"),
        "asics": ("Place", "Last Name", "First Name", "Club", "Age", "Time"),
        "presidio": ("Place", "Name", "First", "Last", "No.", "Age", "S", "City St", "Club", "Time", "Pace"),
        "santa-cruz": ("Place*", "Name", "City", "Bib No", "Age", "Age Group", "Time", "Pace"),
        "tamalpa-2008": ("Place", "Last Name", "First Name", "Sex", "Age", "Division", "Club Name", "Time", "Bib #"),
        "ggp": ("Place", "Name", "Team", "Time", "Division", "Division place"),
        "xc-roster": ("Team", "Athlete", "Individual place", "Team score"),
        "xc-places": ("Team", "Scoring places", "Total", "Additional places"),
        "xc-age": ("Name", "Team", "Age or division", "Time"),
        "xc-open": ("Name", "Team", "Time"),
        "xc": ("Place", "Name", "Team", "Time"),
        "xc-notes": ("Place", "Name", "Team", "Time", "Notes"),
        "xc-teams": ("Place", "Team", "Score"),
        "road-2004": ("Place", "Name", "Sex place", "Division place", "Sex", "Age",
                      "Location", "Time", "Pace", "Bib"),
        "road-age": ("Place", "Name", "City", "Age", "Age Group", "Time", "Pace"),
        "road-bib": ("Place", "Name", "City", "Bib No", "Age", "Age Group", "Time", "Pace"),
        "mile-overall": ("Place", "Name", "City", "Age", "Overall", "Split Time", "Finish Time", "Pace"),
        "mile-split": ("Place", "Name", "City", "Age", "Split", "Finish", "Pace"),
        "mile-split-heat": ("Place", "Name", "City", "Age", "Split", "Finish", "Pace", "Heat"),
        "mile-pace": ("Place", "Name", "City", "Age", "Overall", "Time", "Pace"),
        "mile-heat": ("Place", "Name", "City", "Bib No", "Age", "Age Group", "Time", "Heat"),
    }
    links = []
    tables = []
    for event in events:
        key = html.escape(event["id"])
        label = event["label"]
        links.append(f'<li><a href="#{key}">{html.escape(label)}</a></li>')
        heading = columns[event["kind"]]
        row_header = next((heading.index(name) for name in ("Last Name", "Name", "Team") if name in heading), 1)
        rows = (row[edition] if isinstance(row, dict) else row for row in event["rows"])
        tables.append(result_table(key, label, heading, rows, row_header=row_header))
        tables.append('<p><a href="#top">Top of Page</a> | <a href="#events">Event List</a></p>')
    opening = '<nav aria-labelledby="events"><ul class="meet-events">'
    return "\n".join([opening, *links, "</ul></nav>", *tables])


def road_8k_results(relative, sources):
    """Keep race links valid from both the year directory and historical mirrors."""
    year = relative.parent.name
    # The Spangler scoring pages use a different spelling from the finish list.
    scoring = "RR8Kps2006" if relative.stem == "rr8kp2006" else relative.stem
    race = f"/data/{year}/{scoring}"
    links = [
        f'<a href="{race}pa.html">PA/USATF individual scoring</a>',
        f'<a href="{race}ag.html">PA/USATF team results</a>',
        f'<a href="/data/{year}/RRIndividualPayouts{year}.html">{year} individual payouts</a>',
        f'<a href="/data/{year}/RRTeamPayouts{year}.html">{year} team payouts</a>',
    ]
    # These editions linked to divisions absent from their combined finish lists.
    if scoring in ("RR8Ks2005", "RR8Kps2006"):
        links.extend([
            f'<a id="Men" href="{race}pa.html#menOPEN">Open men’s scoring</a>',
            f'<a id="Women" href="{race}pa.html#womenOPEN">Open women’s scoring</a>',
        ])
    records = sources / "tables/road-8k" / (relative.stem + ".json")
    nav = '<nav aria-label="Scoring and payouts">' + " | ".join(links) + "</nav>"
    return "\n".join([nav, '<h2 id="events">Event List</h2>', meet_results(records)])


def racewalk_results(relative, sources):
    """Keep printed places, including unranked finishers and membership notes."""
    records = sources / "tables/racewalk-2006" / (relative.stem + ".json")
    results = json.loads(records.read_bytes())
    divisions = {"women": "Women's Overall", "men": "Men's Overall", "graded": "Age Graded Results"}
    links = [f'<a href="#{key}">{label}</a>' for key, label in divisions.items()]
    output = ['<nav aria-label="Race results">' + " | ".join(links) + "</nav>"]
    for key, label in divisions.items():
        metrics = ("Age %",) if key == "graded" else ("Team", "Time")
        columns = ("Place", "Name/Age", *metrics, "Points")
        output.append(result_table(key, label, columns, results[key], walk_points=True))
    return "\n".join(output)


def road_performances(text, sources):
    """Use publication dates to distinguish later updates with the same filename."""
    marker = re.search(r"<!-- archive:road-performances ([0-9]{4}-[0-9]{2}-[0-9]{2}) -->", text)
    if not marker:
        raise ValueError("Missing road performance publication date")
    path = sources / "tables/road-performances" / f"{marker[1]}.json"
    rankings = json.loads(path.read_bytes())
    sections = {
        "PERFORMERS": "Top 50 Age Graded Performers",
        "PERFORMANCES": "Top 50 Age Graded Performances",
        "WOMEN": "Top 25 Women's Performances",
        "MEN": "Top 25 Men's Performances",
    }
    links = [f'<a href="#{key}">{label}</a>' for key, label in sections.items()]
    output = ['<nav aria-label="Road rankings">' + " | ".join(links) + "</nav>"]
    for key, label in sections.items():
        purdy = key in {"WOMEN", "MEN"}
        if purdy:
            label += " using Purdy-Gardner tables"
        rows = rankings[key]
        if rows:
            columns = ("Rank", "Runner", "Time", "Purdy Points" if purdy else "Age-Grade", "Race")
            output.append(result_table(key, label, columns, rows))
        else:
            output.append(f'<h2 id="{key}">{label}</h2><p>No rankings were listed in this edition.</p>')
    return text.replace(marker[0], "\n".join(output))


def render_road_points(text, sources):
    if "<!-- archive:road-points-nav -->" in text:
        text = text.replace("<!-- archive:road-points-nav -->", division_navigation(text, "road-points"))
    header = (sources / "tables/road-points-header.html").read_text(encoding="utf-8").rstrip()
    for label in ("Age-Grade", "Age-Graded%"):
        text = text.replace(f"<!-- archive:road-points-header {label} -->", header.replace("{{grade}}", label))
    if "<!-- archive:road-points" in text:
        raise ValueError("Unknown road points heading")
    return text


def render_xc_points(text, sources):
    nav = division_navigation(text, "xc-points")
    header = (sources / "tables/xc-points-header.html").read_text(encoding="utf-8").rstrip()
    return text.replace("<!-- archive:xc-points-nav -->", nav).replace("<!-- archive:xc-points-header -->", header)


def clearance_list(text):
    """Repair empty nested rows and two-row spans without changing the source lists."""
    before, body = text.split("<tbody data-clearance-list>")
    records, after = body.split("</tbody>")
    width = before.count('<th scope="col">')
    output = []
    for row in re.split(r"<tr\b[^>]*>", records):
        cells = re.split(r"<td\b[^>]*>", row)[1:]
        values = [html.unescape(cell.split("<", 1)[0].strip()) for cell in cells]
        if not any(value.strip() for value in values):
            continue
        if len(values) != width:
            raise ValueError("Unexpected clearance list column count")
        output.append("<tr>" + "".join(f"<td>{html.escape(value)}</td>" for value in values) + "</tr>")
    return before + "<tbody>\n" + "\n".join(output) + "\n</tbody>" + after


def focus_scroll_regions(text, table_class, expected):
    """Let keyboard users scroll each named results region independently."""
    region = rf'<div class="{re.escape(table_class)}" role="region" aria-labelledby="[a-zA-Z0-9+-]+">'
    text, count = re.subn(region, lambda m: m[0][:-1] + ' tabindex="0">', text)
    if count != expected or not count:
        raise ValueError("Expected one keyboard scrolling region per results table")
    return text


def xc_team_standings(text, sources):
    """Select by publication date because the 2005 and 2006 snapshots share filenames."""
    marker = re.search(r"<!-- archive-xc-teams ([0-9]{4}-[0-9]{2}-[0-9]{2}) -->", text)
    if not marker:
        raise ValueError("Missing cross country team standings date")
    records = sources / "tables/xc-teams" / f"{marker[1]}.json"
    divisions = json.loads(records.read_bytes())
    links = []
    output = []
    for key, division in divisions.items():
        label = DIVISIONS[key]
        links.append(f'<a href="#{key}">{label}</a>')
        output.append(f'<h3><a id="{key}" name="{key}">{label.upper()}:</a></h3>')
        if division is None:
            output.append("<p><strong>No Teams Yet</strong></p>")
            continue
        output.extend((
            f'<div class="xc-scroll" role="region" aria-labelledby="{key}">',
            f'<table aria-labelledby="{key}">',
            f'<!-- archive-xc-columns team-{division["races"]} -->',
            "<tbody>",
        ))
        for rank, club, *points in division["rows"]:
            scores = "".join(f"<TD>{html.escape(value) or '&nbsp;'}</TD>" for value in points)
            output.append(f'<TR><TD>{html.escape(rank)}</TD><th scope="row">{html.escape(club)}</th>{scores}</TR>')
        output.append("</tbody></table></div>")
    return text.replace("<!-- archive-xc-team-nav -->", "\n".join(links)).replace(marker[0], "\n".join(output))


def render_standings(text, sources, series):
    """Use each edition's race order for the division headers."""
    if series == "xc" and "<!-- archive-xc-team" in text:
        text = xc_team_standings(text, sources)
    seasons = json.loads((sources / f"tables/{series}-races.json").read_text(encoding="utf-8"))

    def header(marker):
        key = marker[1]
        if series == "xc":
            races = seasons[key.removeprefix("team-")]
            columns = ("Club", *races) if key.startswith("team-") else ("RUNNER", "CLUB", *races)
        else:
            columns = seasons[key]
        # Keep the first cell text empty for the phone theme's standings parser.
        labels = ['<th scope="col" aria-label="Rank"></th>']
        labels.extend(f'<th scope="col">{html.escape(label)}</th>' for label in (*columns, "TOTAL"))
        return "<thead><tr>\n" + "\n".join(labels) + "\n</tr></thead>"

    text, count = re.subn(rf"<!-- archive-{series}-columns ([a-z0-9-]+) -->", header, text)
    if f"<!-- archive-{series}-columns" in text:
        raise ValueError("Unknown standings header")
    return focus_scroll_regions(text, f"{series}-scroll", count)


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
            row_html = _render_record(row, templates)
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
        if family == "mile-2005":
            if family not in families:
                families[family] = _load_family(tables / family)
            return _render_mile_section(tables / family / "sections" / (name + ".json"), *families[family])
        section_path = tables / family / "sections" / (name + ".html")
        section_text = section_path.read_bytes().decode("utf-8")
        section_text = MARKER.sub(group, _export_whitespace(section_text))
        if family == "coach-directory":
            # The B7 export lost the school cell's style. Preserve its published layout.
            cell = '<td width=262 valign=top ">' if page == "data/coachlistB7.html" else SCHOOL_COLUMN
            section_text = section_text.replace("{% school-column-cell %}", cell)
            if page == "data/coachlist2006.html":
                section_text = section_text.replace("\n", "\n\n")
        if family == "road-comp" and page == "data/2008/rrcomplist2008.html":
            section_text = section_text.replace("\n", "\n" * 4)
        return section_text

    result = SECTION.sub(render_section, _export_whitespace(text))
    result = MARKER.sub(group, result).replace("{% school-column-cell %}", SCHOOL_COLUMN)
    if "<!-- archive-rows:" in result:
        raise ValueError(f"Malformed archive row marker in {page}")
    return result
