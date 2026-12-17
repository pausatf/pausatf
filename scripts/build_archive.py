#!/usr/bin/env python3
"""Build the legacy site's static document root in a new directory."""

import argparse
import csv
import html
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from archive_newsletter import render_newsletter
from archive_youth_typography import YouthTypography
from archive_editions import render_edition
from archive_normalize import normalize_page
from archive_table_headers import PRINTED_ROW_LABELS, REPEAT_RACE_HEADER, render_table_headers, repeat_race_header
from archive_tables import (
    clearance_list, focus_scroll_regions, meet_results,
    payout_table, racewalk_results, render_race_columns, render_road_points, render_standings,
    render_tables, render_team_results, render_xc_points, road_8k_results, road_performances,
    shoreline_results, xc_nationals_1996,
)


ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
SOURCES = ROOT / "archive-src"
HEAD_MARKER = b"<!-- archive:document-head -->"
STYLESHEET_LINK = re.compile(rb'<link\b[^>]*href="/legacy-archive\.css"[^>]*>', re.I)
ARCHIVE_BAR = b'<script src="/data/archive-bar.js" defer></script>'


def archive_path(root, relative):
    path = Path(relative)
    if not path.parts or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Expected an archive-relative path, got {relative!r}")
    full = root / path
    if not full.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path leaves the archive: {relative}")
    return full


def materialize_aliases(output):
    with (SOURCES / "aliases.csv").open(newline="", encoding="utf-8") as file:
        aliases = csv.DictReader(file)
        if aliases.fieldnames != ["public_path", "canonical_path"]:
            raise ValueError("Expected public_path and canonical_path in aliases.csv")
        for row in aliases:
            target = archive_path(output, row["canonical_path"])
            alias = archive_path(output, row["public_path"])
            if target.is_symlink() or not target.is_file() or alias.exists() or alias.is_symlink():
                raise ValueError(f"Invalid archive alias {alias} for {target}")
            alias.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, alias)


def copy_tracked_content(stage):
    records = subprocess.check_output(["git", "ls-files", "--stage", "-z", "--", "content"], cwd=ROOT)
    for record in records.split(b"\0"):
        if not record:
            continue
        metadata, name = record.split(b"\t", 1)
        mode, _, index_stage = metadata.split()
        relative = Path(os.fsdecode(name)).relative_to("content")
        if relative.as_posix() in {"README.md", ".gitignore", ".pre-commit-config.yaml"}:
            continue
        source = archive_path(CONTENT, relative)
        target = archive_path(stage, relative)
        if index_stage != b"0" or source.is_symlink() != (mode == b"120000"):
            raise ValueError(f"Unresolved or unexpected source type: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            link = source.readlink()
            if link.is_absolute():
                raise ValueError(f"Expected a relative archive link: {relative}")
            target.symlink_to(link)
        else:
            shutil.copy2(source, target)

    # The production /data mount does not include its parent directory.
    for name in ("PAstylesheet.css", "PAstylesheet_green.css"):
        alias = stage / "data" / name
        if alias.is_symlink():
            shared = alias.resolve(strict=True)
            alias.unlink()
            shutil.copy2(shared, alias)


def label_results(stage):
    titles = json.loads((SOURCES / "result-titles.json").read_text(encoding="utf-8"))
    for relative, title in titles.items():
        page = archive_path(stage, relative)
        data = page.read_bytes()
        label = html.escape(title, quote=False).encode("ascii", errors="xmlcharrefreplace")
        updated, count = re.subn(b"<title>Results</title>", lambda _: b"<title>" + label + b"</title>",
                                 data, flags=re.IGNORECASE)
        if count != 1:
            raise ValueError(f"Expected one generic results title in {relative}")
        page.write_bytes(updated)
        shutil.copystat(CONTENT / relative, page)


def youth_media():
    """Share edition-specific images and accessible alternatives in the youth archive."""
    media = {path.stem: path.read_text(encoding="utf-8").rstrip("\n")
             for path in (SOURCES / "youth-media").glob("*.html")}
    for name, number, label in (
        ("stories", "01", "Stories &amp; Profiles"),
        ("quick-links", "02", "Quick Links"),
        ("news", "03", "Latest News"),
        ("schedule", "04", "Schedule at a Glance"),
        ("updates", "06", "Latest Updates"),
    ):
        media[name] = f'<img src="/data/youth/patitle{number}.jpg" width="240" height="43" alt="{label}">'

    for number in ("", "2", "3", "8", "11", "15", "17"):
        media[f"still-{number or 'original'}"] = (
            f'<img src="/data/youth/youthbannerC{number}.jpg" width="800" height="219" '
            'alt="Pacific Association youth athletics">'
        )

    home = 'href="/indexyouth.html" target="_top"'
    for name, image in (("cross-country", "xcbannerC1"), ("coaches", "coachesbannerC2")):
        media[name] = (
            f'<a class="youth-banner" {home}><img src="/data/youth/{image}.jpg" '
            'width="800" height="219" alt="PAUSATF Youth Site"></a>'
        )
    for count in (14, 17, 23):
        media[f"banner-{count}"] = (
            f'<a class="youth-banner" {home} data-banner-count="{count}">PAUSATF Youth Site</a>'
            '<script type="module" src="/data/youth/banner.js"></script>'
        )
    return {f"<!-- archive:youth-media {key} -->".encode(): value.encode("utf-8") for key, value in media.items()}


def youth_link(label, url, *, bulletin=False, headline=None):
    if not re.match(r"^(?:https?://|/(?!/))", url):
        raise ValueError(f"Invalid youth menu destination {url}")
    style = ' style="color:#8A0808;"' if bulletin else ''
    name = f' aria-label="{html.escape(label.strip())} — {html.escape(headline)}"' if headline else ''
    return f'<a href="{html.escape(url)}"{style}{name}>{html.escape(label)}</a>'


def youth_story(item, *, new=False):
    """Render an archived quick link or illustrated headline in its original column."""
    link = youth_link(item["label"], item["url"], bulletin=True, headline=item.get("headline"))
    if "headline" not in item:
        indent = item["indent"]
        if indent not in (0, 20):
            raise ValueError("Unexpected youth link indentation")
        end = "<br>" if item.get("break") else ""
        return f'<div style="padding-left:{indent}px; padding-top:7px">{link}{end}</div>'

    icons = []
    for src in item["icons"]:
        if src not in ("pointer.gif", "lilpointer.png", "/pointer.gif", "/lilpointer.png"):
            raise ValueError("Unexpected youth bulletin icon")
        icons.append(f'<img src="{src}" alt="">')
    if new:
        icons.append("<strong>New</strong> ")
    return (
        '<div style="padding-right:10px; padding-top:1px"><p class="archive-font-small">'
        f'{"".join(icons)}{html.escape(item["headline"])} {link}</p></div>'
    )


def youth_navigation(catalog):
    """Share menu lists and preserve the order of each edition's standalone links."""
    controls = {key: youth_link(*link) for key, link in catalog["links"].items()}
    for key, entry in catalog["menus"].items():
        group = key.partition("-")[0]
        items = "".join(f"<li>{youth_link(*link)}</li>" for link in entry["links"])
        controls[key] = (
            '<details class="youth-menu">'
            f'<summary id="{group}Actuator">{html.escape(entry["label"])}</summary>'
            f'<ul id="{group}Menu">{items}</ul></details>'
        )

    pages = {}
    for layout in catalog["navigation"]:
        body = "\n".join(controls[key] for key in layout["items"])
        nav = f'<nav class="youth-nav" aria-label="Youth">{body}</nav>\n'
        for path in layout["pages"]:
            if path in pages:
                raise ValueError(f"Duplicate youth navigation for {path}")
            pages[path] = nav.encode("ascii", "xmlcharrefreplace")
    return pages


def insert_youth_navigation(data, nav, path):
    marker = b"<!-- archive:youth-navigation -->"
    if marker in data:
        return data.replace(marker, nav.rstrip())
    # Early editions mark the body table with a comment. YUI editions use #bd.
    anchors = list(re.finditer(rb'<div id="bd">|<!--[-= ]*body table', data, re.I))
    if len(anchors) != 1:
        raise ValueError(f"Expected one youth body in {path}")
    offset = anchors[0].start()
    return data[:offset] + nav + data[offset:]


def add_archive_bar(data):
    """Add the search bar to a page that loads the shared stylesheet."""
    return STYLESHEET_LINK.sub(lambda link: link[0] + b"\n" + ARCHIVE_BAR, data, count=1)


def build_archive(destination):
    destination = Path(destination).absolute()
    resolved = destination.resolve()
    if resolved == ROOT or resolved.is_relative_to(CONTENT) or resolved.is_relative_to(SOURCES):
        raise ValueError("The output directory must be separate from the archive sources")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output already exists: {destination}")
    head = (SOURCES / "document-head.html").read_bytes().removesuffix(b"\n")
    # Embedded documents share the outer page doctype.
    heads = {
        f"<!-- archive:head {path.stem} -->".encode(): path.read_bytes().removeprefix(b"<!DOCTYPE html>\n").removesuffix(b"\n")
        for path in (SOURCES / "heads").glob("*.html")
    }
    navigation = youth_navigation(json.loads((SOURCES / "youth-menus.json").read_bytes()))
    media = youth_media()
    stories = {
        name.encode("ascii"): item
        for name, item in json.loads((SOURCES / "youth-stories.json").read_bytes()).items()
    }
    shared_sections = {
        b"<!-- archive:foundation-nav -->": "foundation-nav.html",
        b"<!-- archive:foundation-giving -->": "foundation-giving.html",
        b"<!-- archive:walk-team -->": "walk-team.html",
        b"<!-- archive:walk-individual -->": "walk-individual.html",
        **{f"<!-- archive:payout-{name} -->".encode(): f"payout-{name}.html"
           for name in ("road", "xc", "individual", "club")},
        b"<!-- archive:road-appeals-1996 -->": "road-appeals-1996.html",
        b"<!-- archive:biography-banner -->": "biography-banner.html",
        b"<!-- archive:umoja-letterhead -->": "umoja-letterhead.html",
        b"<!-- archive:coach-clinic-opening -->": "coach-clinic-opening.html",
        b"<!-- archive:xc-dirt-opening -->": "xc-dirt-opening.html",
        b"<!-- archive:xc-news-2014-opening -->": "xc-news-2014-opening.html",
        b"<!-- archive:youth-relay-2008 -->": "youth-relay-2008.html",
        b"<!-- archive:clearance-list-opening -->": "clearance-list-opening.html",
        b"<!-- archive:youth-records-2007 -->": "youth-records-2007.html",
        b"<!-- archive:xc-standings-2005 -->": "xc-standings-2005.html",
        b"<!-- archive:ultra-races-2005 -->": "ultra-races-2005.html",
        b"<!-- archive:association-menu-2005 -->": "association-menu-2005.html",
        b"<!-- archive:association-menu-2007 -->": "association-menu-2007.html",
        b"<!-- archive:xc-1996-meet -->": "xc-1996-meet.html",
        # Expand the combined results pages before their navigation and closing tags.
        b"<!-- archive:youth-results-2007 -->": "youth-results-document-2007.html",
        b"<!-- archive:youth-results-list-2007 -->": "youth-results-2007.html",
        b"<!-- archive:club-key -->": "club-key.html",
        b"<!-- archive:club-members -->": "club-members.html",
        b"<!-- archive:club-resources -->": "club-resources.html",
        b"<!-- archive:home-links-2010 -->": "home-links-2010.html",
        b"<!-- archive:home-links-2012 -->": "home-links-2012.html",
        b"<!-- archive:home-links-2014 -->": "home-links-2014.html",
        b"<!-- archive:home-events-2010 -->": "home-events-2010.html",
        b"<!-- archive:home-links-common -->": "home-links-common.html",
        b"<!-- archive:home-menu -->": "home-menu.html",
        b"<!-- archive:home-menu-2014 -->": "home-menu-2014.html",
        b"<!-- archive:home-news-march-2012 -->": "home-news-march-2012.html",
        b"<!-- archive:home-contacts -->": "home-contacts.html",
        b"<!-- archive:document-end -->": "document-end.html",
        # Expand January before its nested winner profiles.
        **{f"<!-- archive:youth-2010-{name} -->".encode(): f"youth-2010-{name}.html"
           for name in ("january", "profiles", "february", "march", "results", "footer")},
        b"<!-- archive:youth-livescan-2008 -->": "youth-livescan-2008.html",
        **{f"<!-- archive:youth-{name} -->".encode(): f"youth-{name}.html"
           for name in (
               "walker-2007", "profiles-2007", "worlds-2007", "region-2007", "schedules-2009",
               "story-navigation", "b-sharp-relays", "bulletin", "page-styles", "page-opening", "masthead-end", "jo-2011", "march-meets",
               "article-header", "article-links", "article-panel", "xc-opening", "xc-2007-opening", "xc-2011", "xc-schedule", "xc-quick-links",
               "sacramento-intro", "program-intro", "spring-intro", "sacramento-logo", "sacramento-link",
               "simplot-profile", "coach-thanks", "summer-social", "track-july", "cross-fall",
               "june-opening", "june-end", "spring-vault",
               "spring-opening", "spring-news", "spring-links", "updates-heading", "july-heading", "news-2012", "news-2013", "signings",
           )},
        b"<!-- archive:youth-track-intro -->": "youth-track-intro.html",
        b"<!-- archive:youth-track-social -->": "youth-track-social.html",
        b"<!-- archive:junior-olympics-2008 -->": "junior-olympics-2008.html",
        b"<!-- archive:empire-open-2006 -->": "empire-open-2006.html",
    }
    normalized = set(json.loads((SOURCES / "normalize-paths.json").read_text(encoding="utf-8")))
    typography_pages = set(json.loads((SOURCES / "youth-typography.json").read_text(encoding="utf-8")))
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".archive-build-") as temporary:
        stage = Path(temporary) / "site"
        stage.mkdir()
        copy_tracked_content(stage)
        for page in stage.rglob("*"):
            relative = page.relative_to(stage)
            # Only static youth and club editions use archive fragments at PHP URLs.
            static_php = page.suffix == ".php" and (
                relative.as_posix() in navigation or relative.as_posix() in PRINTED_ROW_LABELS
            )
            if page.is_symlink() or (page.suffix.lower() not in {".html", ".htm"} and not static_php):
                continue
            data = page.read_bytes()
            if b"<!-- archive:" in data:
                # Only the two historical mirrors may select their same-name 2005 original.
                original = None
                if relative.parent.as_posix() in {"data/2004/2005", "data/2004/2005/standings"}:
                    original = archive_path(CONTENT, Path("data/2005") / relative.name)
                directory = (CONTENT / relative).parent
                # The same meet template serves both the 2006 and 2007 directories.
                if data.startswith(b"<!-- archive:edition tom-moore-classic.html -->\n"):
                    directory = SOURCES
                data = render_edition(data, directory, results_source=original)
            for marker, filename in shared_sections.items():
                if marker in data:
                    data = data.replace(marker, (SOURCES / filename).read_bytes())
            if b"<!-- archive:youth-story " in data:
                data = re.sub(
                    rb"<!-- archive:youth-story ([a-z0-9-]+)( new)? -->",
                    lambda m: youth_story(stories[m[1]], new=bool(m[2])).encode("ascii", "xmlcharrefreplace"),
                    data,
                )
            # The shared masthead contains the body anchor for the navigation.
            if relative.as_posix() in navigation:
                data = insert_youth_navigation(data, navigation[relative.as_posix()], relative)
            if b"<!-- archive:youth-media" in data:
                for marker, link in media.items():
                    data = data.replace(marker, link)
                if b"<!-- archive:youth-media" in data:
                    raise ValueError(f"Unknown youth media in {relative}")
            # Expand shared historical headers before normalizing Office markup and encodings.
            if b"<!-- archive:head " in data:
                for marker, header in heads.items():
                    data = data.replace(marker, header)
                if b"<!-- archive:head " in data:
                    raise ValueError(f"Unknown archive header in {relative}")
            if relative.as_posix() in normalized:
                data = normalize_page(relative.as_posix(), data).encode("utf-8")
                normalized.remove(relative.as_posix())
            elif HEAD_MARKER in data:
                data = data.replace(HEAD_MARKER, head)
            # Header rules need the complete sequence of spreadsheet rows.
            if b"<!-- archive-rows:" in data:
                data = render_tables(relative, data.decode("utf-8"), SOURCES).encode("utf-8")
            if b"<!-- archive:team-" in data:
                data = render_team_results(data.decode("utf-8"), relative, SOURCES).encode("utf-8")
            if b"<!-- archive:road-performances" in data:
                data = road_performances(data.decode("utf-8"), SOURCES).encode("utf-8")
            if b"<!-- archive:road-points" in data:
                data = render_road_points(data.decode("utf-8"), SOURCES).encode("utf-8")
            if b"<!-- archive:xc-points-nav -->" in data:
                data = render_xc_points(data.decode("utf-8"), SOURCES).encode("utf-8")
            if b"<!-- archive:xc-1996-results -->" in data:
                results = xc_nationals_1996(relative, SOURCES)
                data = data.replace(b"<!-- archive:xc-1996-results -->", results.encode("utf-8"))
            if b"<!-- archive:shoreline-2000 -->" in data:
                data = data.replace(b"<!-- archive:shoreline-2000 -->", shoreline_results(SOURCES).encode("utf-8"))
            for meet in ("cal-poly-2004", "walk-2004"):
                marker = f"<!-- archive:{meet} -->".encode("ascii")
                if marker in data:
                    records = SOURCES / "tables" / f"{meet}.json"
                    data = data.replace(marker, meet_results(records).encode("utf-8"))
            if b"<!-- archive:xc-results -->" in data:
                # These editions share rosters but differ in individual cells.
                stem = {"XCTAM2008a": "XCTAM2008", "XCChampsTeam": "XCCHAMPS00ag"}.get(relative.stem, relative.stem)
                records = SOURCES / "tables/xc-results" / f"{stem}.json"
                results = meet_results(records, edition=relative.stem)
                data = data.replace(b"<!-- archive:xc-results -->", results.encode("utf-8"))
            for series in ("youth-xc", "fleet-mile"):
                marker = f"<!-- archive:{series}-results -->".encode("ascii")
                if marker in data:
                    records = SOURCES / "tables" / series / (relative.stem + ".json")
                    data = data.replace(marker, meet_results(records).encode("utf-8"))
            if b"<!-- archive:road-8k-results -->" in data:
                results = road_8k_results(relative, SOURCES)
                data = data.replace(b"<!-- archive:road-8k-results -->", results.encode("utf-8"))
            if b"<!-- archive:racewalk-2006 -->" in data:
                results = racewalk_results(relative, SOURCES)
                data = data.replace(b"<!-- archive:racewalk-2006 -->", results.encode("utf-8"))
            if b"<!-- archive:payout-table -->" in data:
                table = payout_table(relative, SOURCES)
                data = data.replace(b"<!-- archive:payout-table -->", table.encode("utf-8"))
            if b"<tbody data-clearance-list>" in data:
                data = clearance_list(data.decode("utf-8")).encode("utf-8")
            if b'class="race-scroll"' in data:
                text = data.decode("utf-8")
                results = text.count('<table aria-labelledby=') + text.count('<pre class="race-text">')
                data = focus_scroll_regions(text, "race-scroll", results).encode("utf-8")
            for series in ("xc", "road"):
                if f"<!-- archive-{series}-columns".encode() in data or (series == "xc" and b"<!-- archive-xc-team" in data):
                    data = render_standings(data.decode("utf-8"), SOURCES, series).encode("utf-8")
            if b"<!-- archive:race-columns" in data:
                data = render_race_columns(data.decode("utf-8"), SOURCES).encode("utf-8")
            if REPEAT_RACE_HEADER.encode("ascii") in data:
                data = repeat_race_header(data.decode("utf-8")).encode("utf-8")
            if relative.as_posix() in PRINTED_ROW_LABELS or b' data-archive-header-row="' in data:
                data = render_table_headers(data.decode("utf-8"), relative.as_posix()).encode("utf-8")
            if b"<!-- archive:youth-newsletter" in data:
                data = render_newsletter(data, SOURCES)
            if relative.as_posix() in typography_pages:
                data = YouthTypography(data.decode("utf-8")).render().encode("utf-8")
            # Root pages keep their own site navigation.
            if relative.parts[0] == "data" and not static_php:
                data = add_archive_bar(data)
            page.write_bytes(data)
            shutil.copystat(CONTENT / relative, page)
        if normalized:
            raise ValueError(f"Missing source pages: {sorted(normalized)}")
        label_results(stage)
        materialize_aliases(stage)
        subprocess.run([sys.executable, str(ROOT / "scripts/generate_data_index.py"), str(stage / "data"), "--omit-lastmod"], check=True)
        # mkdir exclusively claims the destination, even if two builds finish together.
        destination.mkdir()
        try:
            stage.replace(destination)
        except OSError:
            destination.rmdir()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New static document root")
    args = parser.parse_args()
    try:
        build_archive(args.output)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
