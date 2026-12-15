#!/usr/bin/env python3
"""Generate a searchable /data/index.html and /data/sitemap-data.xml for PAUSATF legacy archive."""
import argparse
import html
import os
import re
import tempfile
import urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ARCHIVE = "/home/somethingwithproof/pausatf-deployment/legacy-data"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archive", nargs="?", default=DEFAULT_ARCHIVE)
parser.add_argument("index", nargs="?")
parser.add_argument("sitemap", nargs="?")
parser.add_argument("--omit-lastmod", action="store_true", help="Omit unreliable checkout modification dates")
args = parser.parse_args()
DATA_DIR = Path(args.archive).resolve()
if not DATA_DIR.is_dir():
    raise SystemExit(f"Archive directory does not exist: {DATA_DIR}")

# Older invocations may spell out the two standard output paths.
for arg, name in ((args.index, "index.html"), (args.sitemap, "sitemap-data.xml")):
    if arg is None:
        continue
    output = Path(arg)
    if output.name != name or output.parent.resolve() != DATA_DIR:
        raise SystemExit(f"Expected output path: {DATA_DIR / name}")
BASE_URL = "https://www.pausatf.org/data"

RE_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
ALLOWED_EXTS = {".html", ".htm", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt"}


def classify_discipline(rel_path: str, title: str) -> str:
    s = f"{rel_path} {title}".lower()
    if any(k in s for k in ("youth", "ytf", "yxc", "jo ", "junior olympic")):
        return "Youth"
    if any(k in s for k in ("mtf", "masters", "master")):
        return "Masters"
    if any(k in s for k in ("xc", "cross country", "xcountry")):
        return "Cross Country"
    if any(k in s for k in ("rw", "racewalk", "race walk", "walk")):
        return "Race Walking"
    if any(k in s for k in ("ultra", "mut", "trail", "50k", "50m", "100k", "100m", "24hr")):
        return "Ultra / MUT"
    if any(k in s for k in ("ldr", "road", "grand prix", "10k", "5k", "12k", "half", "marathon", "mile", "rr")):
        return "Road Racing"
    if any(k in s for k in ("tf", "track", "field", "meet", "throw", "jump", "relay", "decathlon")):
        return "Track & Field"
    if any(k in s for k in ("minute", "boa", "bylaw", "acctg", "manual", "award", "offic", "coach", "agenda", "rules")):
        return "Governance & Info"
    return "Other"


def extract_title(full_path: str, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".html", ".htm"):
        try:
            with open(full_path, "rb") as f:
                head = f.read(16384).decode("utf-8", errors="replace")
            m = RE_TITLE.search(head)
            if m:
                t = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
                if t and t.lower() not in ("untitled", "untitled document", "new page 1"):
                    return t[:140]
        except OSError:
            pass
    stem = os.path.splitext(filename)[0]
    return re.sub(r"[_-]+", " ", stem).strip()


items_by_year = defaultdict(list)
sitemap_urls = []

for dp, dn, fns in os.walk(DATA_DIR):
    dn[:] = sorted(d for d in dn if not d.startswith(".") and not d.endswith("_files"))
    rel_dir = os.path.relpath(dp, DATA_DIR)
    parts = [] if rel_dir == "." else rel_dir.split(os.sep)
    year = parts[0] if parts and parts[0].isdigit() and len(parts[0]) == 4 else "General"

    for fn in sorted(fns):
        if fn.startswith(".") or fn in ("index.html", "sitemap-data.xml"):
            continue
        ext = os.path.splitext(fn)[1].lower()
        if ext not in ALLOWED_EXTS:
            continue
        full = os.path.join(dp, fn)
        # Keep archived aliases, but only index readable files belonging to this archive.
        try:
            target = Path(full).resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if not target.is_relative_to(DATA_DIR) or not target.is_file():
            continue
        rel_path = os.path.relpath(full, DATA_DIR).replace(os.sep, "/")
        # Sanitize any non-UTF8 filename bytes for HTML/XML output
        safe_rel = rel_path.encode("utf-8", errors="replace").decode("utf-8")
        safe_url = urllib.parse.quote(rel_path.encode("utf-8", errors="surrogateescape"), safe="/-._~")
        title = extract_title(target, fn).encode("utf-8", errors="replace").decode("utf-8")
        disc = classify_discipline(safe_rel, title)
        items_by_year[year].append((safe_url, safe_rel, title, disc, ext.lstrip(".").upper()))
        if ext in (".html", ".htm", ".pdf"):
            try:
                mtime = datetime.fromtimestamp(target.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
            except OSError:
                mtime = None
            sitemap_urls.append((f"{BASE_URL}/{safe_url}", mtime))

years_sorted = sorted((y for y in items_by_year if y != "General"), reverse=True)
if "General" in items_by_year:
    years_sorted.append("General")

disciplines = sorted({item[3] for yr in years_sorted for item in items_by_year[yr]})
total_items = sum(len(items_by_year[y]) for y in years_sorted)

sections_html = []
for yr in years_sorted:
    rows = []
    for safe_url, rel_path, title, disc, kind in items_by_year[yr]:
        esc_url = html.escape(safe_url, quote=True)
        esc_title = html.escape(title)
        esc_disc = html.escape(disc)
        rows.append(
            f'<li data-path="{html.escape(rel_path)}">'
            f'<a href="{esc_url}">{esc_title}</a> '
            f'<span class="badge">{esc_disc}</span> <span class="kind">{html.escape(kind)}</span>'
            f"</li>"
        )
    sections_html.append(
        f'<section class="year-group" data-year="{html.escape(yr)}">'
        f'<h2>{html.escape(yr)} <span class="count">({len(rows)})</span></h2>'
        f'<ul>{"".join(rows)}</ul>'
        f"</section>"
    )

year_opts = "".join(f'<option value="{html.escape(y)}">{html.escape(y)}</option>' for y in years_sorted)
disc_opts = "".join(f'<option value="{html.escape(d)}">{html.escape(d)}</option>' for d in disciplines)

index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PAUSATF Historical Archive (1994–2025)</title>
<style>
  :root {{ --primary: #002b7f; --accent: #9a0c22; --bg: #f8f9fa; --card: #ffffff; --border: #dee2e6; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: var(--bg); color: #212529; line-height: 1.5; }}
  header {{ background: var(--primary); color: #fff; padding: 1.25rem 1rem; }}
  header .wrap, main {{ max-width: 1080px; margin: 0 auto; }}
  header h1 {{ margin: 0 0 0.25rem; font-size: 1.5rem; }}
  header p {{ margin: 0; opacity: 0.9; font-size: 0.95rem; }}
  .controls {{ background: var(--card); border-bottom: 1px solid var(--border); padding: 0.75rem 1rem; z-index: 10; }}
  .controls-inner {{ max-width: 1080px; margin: 0 auto; display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }}
  .controls input, .controls select, .controls button {{ min-width: 0; max-width: 100%; padding: 0.5rem 0.65rem; border: 1px solid #6c757d; border-radius: 4px; font-size: 0.95rem; }}
  .controls input {{ flex: 1 1 240px; }}
  .controls button {{ color: #fff; background: var(--primary); cursor: pointer; }}
  :focus-visible {{ outline: 3px solid var(--accent); outline-offset: 2px; }}
  header a:focus-visible {{ outline-color: #fff; }}
  @media (min-width: 58rem) and (min-height: 30rem) {{
    html {{ scroll-padding-top: 7rem; }}
    .controls {{ position: sticky; top: 0; }}
  }}
  .status {{ font-size: 0.85rem; color: #495057; margin-left: auto; }}
  main {{ padding: 1rem; }}
  .year-group {{ background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 1rem 1.25rem; margin-bottom: 1rem; }}
  .year-group h2 {{ margin: 0 0 0.75rem; font-size: 1.2rem; color: var(--primary); border-bottom: 2px solid var(--accent); padding-bottom: 0.35rem; }}
  .count {{ font-weight: 400; font-size: 0.9rem; color: #495057; }}
  ul {{ list-style: none; padding: 0; margin: 0; }}
  li {{ padding: 0.35rem 0; border-bottom: 1px solid #f1f3f5; display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: baseline; }}
  li:last-child {{ border-bottom: 0; }}
  li a {{ overflow-wrap: anywhere; color: var(--primary); text-decoration: none; font-weight: 500; flex: 1 1 300px; }}
  li a:hover {{ text-decoration: underline; color: var(--accent); }}
  .badge {{ font-size: 0.75rem; background: #e9ecef; color: #343a40; padding: 0.1rem 0.45rem; border-radius: 999px; }}
  .kind {{ font-size: 0.72rem; color: #495057; font-family: monospace; }}
  [hidden] {{ display: none !important; }}
</style>
<noscript><style>.controls {{ display: none; }}</style></noscript>
</head>
<body>
<header>
  <div class="wrap">
    <h1>PAUSATF Historical Results &amp; Archive</h1>
    <p>{total_items} archived pages and documents &middot; <a href="/" style="color:#fff;text-decoration:underline;">Back to PAUSATF Home</a></p>
  </div>
</header>
<div class="controls" role="search" aria-label="Historical archive">
  <div class="controls-inner">
    <input type="search" id="q" placeholder="Search race, meet, club, or keyword..." aria-label="Search archive">
    <select id="yr" aria-label="Filter by year"><option value="">All Years</option>{year_opts}</select>
    <select id="disc" aria-label="Filter by discipline"><option value="">All Disciplines</option>{disc_opts}</select>
    <button id="clear" type="button">Clear filters</button>
    <span class="status" id="status" role="status" aria-atomic="true">Showing {total_items} {'item' if total_items == 1 else 'items'}</span>
  </div>
</div>
<main id="archive">
{"".join(sections_html)}
</main>
<script>
(() => {{
  const search = document.getElementById('q');
  const year = document.getElementById('yr');
  const discipline = document.getElementById('disc');
  const status = document.getElementById('status');
  const groups = Array.from(document.querySelectorAll('.year-group'), group => ({{
    group,
    count: group.querySelector('.count'),
    items: Array.from(group.querySelectorAll('li'), row => {{
      const category = row.querySelector('.badge').textContent;
      const title = row.querySelector('a').textContent;
      return {{ row, category, text: [title, row.dataset.path, category].join(' ').toLowerCase() }};
    }}),
  }}));

  function filter() {{
    const needle = search.value.trim().toLowerCase();
    const selectedYear = year.value;
    const category = discipline.value;
    let shown = 0;
    for (const {{ group, count, items }} of groups) {{
      if (selectedYear && group.dataset.year !== selectedYear) {{
        group.hidden = true;
        continue;
      }}
      let matches = 0;
      for (const item of items) {{
        const hidden = (category !== '' && item.category !== category) || !item.text.includes(needle);
        if (item.row.hidden !== hidden) item.row.hidden = hidden;
        if (!hidden) matches++;
      }}
      group.hidden = matches === 0;
      const label = '(' + matches + ')';
      if (count.textContent !== label) count.textContent = label;
      shown += matches;
    }}
    const message = shown
      ? 'Showing ' + shown + (shown === 1 ? ' item' : ' items')
      : 'No matches. Try clearing the filters.';
    if (status.textContent !== message) status.textContent = message;
  }}

  let pending = false;
  function scheduleFilter() {{
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {{
      pending = false;
      filter();
    }});
  }}
  search.addEventListener('input', scheduleFilter);
  year.addEventListener('change', scheduleFilter);
  discipline.addEventListener('change', scheduleFilter);
  document.getElementById('clear').addEventListener('click', () => {{
    search.value = '';
    year.value = '';
    discipline.value = '';
    search.focus();
    scheduleFilter();
  }});
  window.addEventListener('pageshow', scheduleFilter);
}})();
</script>
</body>
</html>
"""

xml_rows = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for url, mtime in sitemap_urls:
    loc = html.escape(url)
    if mtime and not args.omit_lastmod:
        xml_rows.append(f"  <url><loc>{loc}</loc><lastmod>{mtime}</lastmod></url>")
    else:
        xml_rows.append(f"  <url><loc>{loc}</loc></url>")
xml_rows.append("</urlset>\n")

def publish(filename: str, contents: str) -> None:
    # Publishing from the same directory keeps each replacement atomic for Apache readers.
    with tempfile.TemporaryDirectory(dir=".") as staging:
        temp_path = Path(staging, "output")
        # Use normal file creation permissions so the publisher's umask applies.
        temp_path.write_text(contents, encoding="utf-8")
        os.replace(temp_path, filename)


os.chdir(DATA_DIR)
publish("index.html", index_html)
publish("sitemap-data.xml", "\n".join(xml_rows))
print(f"Generated index.html ({total_items} items) and sitemap-data.xml ({len(sitemap_urls)} URLs) in {DATA_DIR}")
