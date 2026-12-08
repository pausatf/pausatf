# Archived results and coach directories

The 2005 Fleet Feet Davis Mile pages and four coach directories share records
in the corresponding family’s `records.json`. Find a runner or coach by name
to correct the data. Each group lists rows in publication order. The HTML page
refers to a group by the first person’s name. Several editions can refer to
the same group.

Mile records preserve the printed place, athlete, city, state, age, split,
finish, pace and heat when present. Fields ending in `_excel` are the original
spreadsheet values behind displayed times. Directory records preserve the
coach, school and email, including a separate link target when it differs from
the printed address. Numbered parts of a name or school preserve formatting
boundaries in the original export.

Each row’s `layout` selects a definition in the family’s `templates.html`.
Row definitions include shared cell definitions. `{{field}}` inserts escaped
text and `{{field:attr}}` escapes an attribute value. The `space` and `tab`
directives retain trailing whitespace that belonged to the original export.
Exceptional rows and headings retain their original markup in the page source.

The quoted separator in each page marker preserves the spacing between rows.
The `double` option reproduces the extra blank lines in the 2006 directory.
Build the site with `python3 scripts/build_archive.py OUTPUT_DIRECTORY` to
preview the complete published page.
