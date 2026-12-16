# Archived race tables and coach directories

The 2005 Fleet Feet Davis Mile results, four coach directories and the 2007
and 2008 road complimentary entry lists have editable rows in each family’s
`records.json`. Groups list rows in publication order. Mile and coach groups
are named for their first person, and road lists are grouped by season and
division. An HTML page or shared section selects groups with `archive-rows`
comments.

Mile records preserve place, athlete, city, state, age, split, finish, pace
and heat when present. Fields ending in `_excel` hold the original spreadsheet
values behind displayed times. The Mile sections file lists the seven age-group tables and their publication
order. The women’s masters table appears twice in each historical edition. The links above the results remain in each edition.

Directory records preserve the coach, school and email, including a separate
link target when it differs from the printed address. Numbered parts of a name
or school preserve formatting boundaries. Three editions reuse the Bay Area sections and the directory of Central
Valley, northern and central-coast coaches. These sections also include
historical rows whose individual formatting or links need their original HTML.
The `school-column-cell` directive preserves the edition-specific cell markup.
Road list records follow the four short- and long-distance columns. Both
editions also use the same printed footer. A
`blank_rows` count repeats the empty grid rows present in the original export.

Each row’s `layout` selects a definition in the family’s `templates.html`.
Row definitions include shared cell definitions. `{{field}}` inserts escaped
text and `{{field:attr}}` escapes an attribute value. The `space` and `tab`
directives retain trailing whitespace from the export. The quoted separator in
each group marker preserves the spacing between rows. The 2006 coach directory
uses extra blank lines in both its groups and its shared sections.

The 2005 and 2006 race walking reports use `racewalk-teams.json`. Each page
selects events in print order with markers such as `<!-- archive:team-walk aptos -->`.
Both 2005 editions use the same first three events. Put team scores and athlete
scores in the fourth column. Keep repeated places and the original timing notation.

Grand Prix payout pages use `<!-- archive:payout-table -->`. The CSV path
under `payouts/` matches the full path under `content/`, with the extension
changed to `.csv`. Keep the edition directories because report dates and totals
can differ even when filenames match. Preserve the first row of race labels,
the final TOTAL row and the printed currency strings. Empty fields and explicit
zeroes have distinct meanings. The March 2008 team notice has no table.

Other results can identify a row of column labels with
`data-archive-header-row="native"` on the row. The publisher marks named
cells with their corresponding header scope and leaves blank cells empty.
Use `keep-cell-style` on a header row when its original alignment and weight
are part of the printed form. The first labeled cell can be an explicit
header in the editable source.

The 2003 and 2006 cross-country meet exports share a four-column finish list.
The publisher uses the headings Place, Name, Team and Time to identify each of
the ten heats in each original sheet and marks those four cells as column headers.

Build the site with `python3 scripts/build_archive.py OUTPUT_DIRECTORY` to
preview the complete published pages.

## Track exports

The 2002 and 2003 youth results, 2006 volunteer assignments and 2008
track points use numbered groups in page order. Standard youth results
store the result, event, bib, athlete, division and club. Other layouts
use numbered text fragments in reading order to preserve the original
formatting, including breaks within cells. Unique rows stay in the page.
The build expands groups before assigning table headers.

The 2006 volunteer roster groups assignments by date and position status.
Each row stores the position, the printed slot count and the volunteers or
team. Keep empty counts empty and retain the original blank row.

## Repeated headings and spacers

Across the Bay, Golden Gate, Roseville and the 1998 cross-country results
reuse literal rows from each family’s `sections` directory. Each marker
inserts one row. Keep spacing between rows in the page, including the
original line endings, so a section can be reused between different tables.

The 1998 headings share the first five labels in `templates.html` and select
the scoring columns for each meet in `records.json`.
