# PAUSATF Legacy Static Content

**Historical static content and data files for pausatf.org**

This directory of the `pausatf/pausatf` repository contains the legacy static content that was hosted on the PAUSATF website before the migration to WordPress. This content includes historical race results, event information, photos, and other static files dating back to the early 2000s.

## Repository Purpose

- **Preservation:** Archive historical PAUSATF content for posterity
- **Version Control:** Track any changes to legacy files
- **Access:** Provide access to historical data and documents
- **Reference:** Maintain historical race results and event records

## Content Overview

This archive preserves material from the former production document root, `/var/www/legacy/public_html/`.

The build publishes identical bytes at each verified mirror and its canonical
path. For example, results under `data/2004/2005/` also appear under
`data/2005/`. Serving each URL directly preserves its original base URL
for images, stylesheets and links.

The 1999 women's cross-country standings reuse the women's table in
`data/1999/XCIndivStand99.html`. Some pages under `data/2004/2005/` and
its `standings/` subdirectory use an `archive:edition 2005/filename.html`
declaration for the matching source in `data/2005/`. Preserve the local
regions for edition-specific scoring, spelling, links and footers.

The 2007 officials calendar uses the track and field calendar as its source.
Their headings, Novato listing, Eugene contact information and footers differ.
Edit shared dates in `data/2007/TFcalendar2007.html`. Named `archive:region`
comments in `officialscalendar2007.html` replace only those sections.

Road Grand Prix pages with the `archive:team-road` marker use the matching
filename in `archive-src/tables/road-teams/` with a `.json` extension.
Keep divisions and rows in their printed order. Each row contains four
strings for place, team or athlete, time and points (including any prize).
Four empty strings preserve a spacer between teams. The publisher builds
the division links and accessible table headers.

Some youth editions share one historical page. The edition declaration names
its source and any section with different content, such as a featured video.
When editing a shared page, build the archive and check each edition that
uses it. The pages in `archive-src/youth-typography.json` use the archive
stylesheet for their original news, navigation and membership text.

The eight Foundation pages share navigation and donation links in
`archive-src/foundation-*.html`. The original logo, collage and testimonial
poster come from `backups/legacy/public_html/images/` at `167099bc`.
Their copies in `content/data/foundation/` work on the data-only mount.
Keep the poster transcript alongside the original image. The 2011 Foundation
bylaws were missing from that snapshot and the original URL returned 404.

The banner for `data/test-pausatf.html` comes from
`backups/legacy/public_html/images/PAbanner2007.jpg` at `167099bc`.
The five original Yahoo example images returned 404. The tab demo at
`data/test5.html` uses existing youth archive photos in their place.

The three 2011 articles linked from `news.html` and the Junior Olympic
cross-country photo come from `backups/legacy/public_html/` at `167099bc`.
The photo now lives under `data/2006/` so the archive can serve it directly.
The articles omit the tracking scripts and pixels. The officials notice and
the cross-country schedule give different locations for the Tamalpa race.
Each retains its original wording. The nomination form returned 404.

### Main Directories

- **`data/`** - Historical race results, event schedules, and meet information organized by year (2006-2025)
- **`images/`** - Event photos, logos, and historical images
- **`calendar/`** - Legacy calendar files and event listings
- **`pdf/`** - PDF documents including race results, schedules, and official documents
- **`Flash/`** - Legacy Flash content (historical)
- **`pagallery/`** - Photo galleries from various events
- **`index/`** - Legacy index pages and navigation
- **`PHP/`** - Legacy PHP scripts and utilities
- **`teeters/`** - Historical Teeters family content
- **`WysiwygPro/`** - Legacy WYSIWYG editor files

### Root Files

The root directory contains various legacy HTML pages, PHP scripts, images, and other static assets that were part of the original PAUSATF website.

## File Types

This repository contains:
- HTML files (.html, .htm)
- PHP scripts (.php)
- CSS stylesheets (.css)
- JavaScript files (.js)
- Images (.jpg, .jpeg, .png, .gif)
- PDFs (.pdf)
- Word documents (.doc, .docx)
- Excel files (.xls, .xlsx)
- Video files (.mpg, .mp4, .wmv)
- Text files (.txt)
- Flash files (.swf) - historical

## Historical Context

### Time Period

Content in this repository spans approximately:
- **Earliest content:** ~2000s
- **Most active period:** 2006-2015
- **Recent content:** Through 2025

### Technology

This content represents the pre-WordPress era of pausatf.org:
- Static HTML pages
- PHP-based dynamic content
- Legacy calendar system
- Manual file uploads
- Direct FTP management

## Current Status

### Production paths

The production WordPress Compose project mounts the host directory
`./legacy-data/` at `/var/www/legacy/public_html/data/`. Apache serves it at
`/data/`. The shared stylesheet is requested at `/legacy-archive.css` in
the site root. The portable archive also contains historical root-level pages. The production
site serves the root-level paths configured for that environment.

[Production Compose configuration](https://github.com/pausatf/pausatf-deployment/blob/main/docker-compose.prod.yml)
and [Apache configuration](https://github.com/pausatf/pausatf-deployment/blob/main/docker/pausatf-apache.conf)
define the production mapping.

## Build and preview

Run the build from a clean Git checkout with Python 3. On a case-sensitive
filesystem, mixed-case archive names retain their distinct public paths.
Use a new output directory inside a temporary workspace.

```bash
workdir=$(mktemp -d)
python3 scripts/build_archive.py "$workdir/site"
python3 -m http.server --bind 127.0.0.1 --directory "$workdir/site" 8000
```

Open `http://127.0.0.1:8000/data/index.html`. The server root must be
`site/` so root-relative stylesheets, images and links resolve. After
rendering the pages and creating the aliases, the build generates
`data/index.html` and `data/sitemap-data.xml` from the assembled tree.
The build omits modification dates from the sitemap because checkout dates
do not identify when historical results last changed.

From another terminal, run the acceptance tests from the repository root.

```bash
python3 -m unittest discover -s scripts -p 'test_archive_build.py'
```

The tests compare every declared mirror with its canonical file. They also
request both URLs for the 2005 Helen Klein results and their root stylesheet,
check the index and sitemap, and restore a sample package with an additional
operator file into a separate directory.

### Preparing a production update

Prepare a copy of the current served tree from the matching recovery backup.
Compare the release with that copy before applying any changes. For example,
`rsync -ain "$workdir/site/data/" "$restored_data/"` previews an overlay
against a restored copy. Inspect paths that would replace newer uploads,
operator-maintained files, or files with different capitalization. Keep
live-only files in the copy. Remove a path only when its prior release and
the current change identify it as an intentional retirement.

Invoke `scripts/generate_data_index.py "$restored_data"` after assembling an
overlay that includes operator files. This builds the index and sitemap from
the actual archive that will be served. In the release review, verify the
two results URLs and their stylesheet against that assembled tree. Also
verify any intentionally published root assets at their existing URLs.
Synchronizing the contents of `site/data/` into the `legacy-data/` mount
covers the `/data/` paths. Publishing the matching root stylesheet requires
a separate mapping at `/legacy-archive.css`. Keep the portable root outside the
WordPress document root to preserve WordPress-managed files.

The build places copies of `PAstylesheet.css` and `PAstylesheet_green.css`
directly in `data/`. Two historical directory links still depend on siblings
of the data directory. `data/images` points to `../images/`, whose contents
come from outside this repository. `data/teeters` points to `../teeters/`;
the checkout contains its access configuration and README. Before publishing
or restoring a data-only mount, verify that the serving environment provides
the intended directories and access controls. Preserve operator-managed
content already serving these URLs.

### Making Changes

⚠️ **Important:** This is archival content and should generally NOT be modified.

If changes are absolutely necessary:
1. Document the reason in the commit message
2. Create a backup before modifying
3. Test thoroughly before deploying
4. Update this README if structure changes

### Adding New Content

New content should generally go into the WordPress site, not here. However, if legacy-format content needs to be added:
1. Follow existing directory structure
2. Maintain naming conventions
3. Document in commit message
4. Update relevant index pages

## Directory structure

The tree below illustrates the historical archive layout.

```
site/
├── data/                   # Race results and event data by year
│   ├── 2006/
│   ├── 2007/
│   ├── ...
│   └── 2025/
├── images/                 # Event photos and images
├── calendar/               # Legacy calendar system
├── pdf/                    # PDF documents
├── pagallery/              # Photo galleries
├── Flash/                  # Legacy Flash content
├── PHP/                    # Legacy PHP utilities
├── index/                  # Legacy navigation
├── teeters/                # Historical Teeters content
├── WysiwygPro/             # Legacy editor files
├── cgi-bin/                # Legacy CGI scripts
├── .smileys/               # Emoticon images
├── *.html                  # Legacy HTML pages
├── *.php                   # Legacy PHP scripts
├── *.css                   # Legacy stylesheets
└── *.js                    # Legacy JavaScript
```

## Integration with WordPress

The current WordPress site (pausatf.org) may link to or reference some of this legacy content for:
- Historical race results
- Archive pages
- Historical event information
- Legacy photo galleries

Links from WordPress to legacy content should use relative paths or proper URL structure.

## Backup & Recovery

Production backs up the host's `legacy-data/` tree as an encrypted
`prod-legacy-*.tar.gz.age` object. The recovery manifest identifies the
matching database and legacy objects. Its deployment-code bundle excludes
this separately backed-up directory. Follow the
[encrypted backup instructions](../scripts/backup/README.md) and the
[deployment recovery guide](https://github.com/pausatf/pausatf-deployment/blob/main/docs/BACKUP.md)
to select and authenticate the recovery set.

### Isolated restore rehearsal

Use a private temporary directory on the recovery machine. Populate
`LEGACY_OBJECT` with the local path of the manifest-referenced encrypted
legacy object and `BACKUP_AGE_IDENTITY` with the authorized identity path.
Check the encrypted object's checksum against the manifest before extracting it.

```bash
umask 077
restore_work=$(mktemp -d)
age -d -i "$BACKUP_AGE_IDENTITY" -o "$restore_work/legacy.tar.gz" "$LEGACY_OBJECT"
tar -tzf "$restore_work/legacy.tar.gz" | less
mkdir -p "$restore_work/site/data"
tar -xzf "$restore_work/legacy.tar.gz" -C "$restore_work/site/data"
```

Inspect the listing for the expected data-relative paths before extraction.
The backup's root corresponds to `data/`. For a full-site preview, copy the
matching release's `legacy-archive.css` into `$restore_work/site/` and serve
that directory on loopback as above. Check `/data/2005/HK05.html` and
`/data/2004/2005/HK05.html` return identical bytes at both original URLs.
Check the root stylesheet and a binary asset, then check both URLs appear in
the restored index and sitemap. Compare any live-only files recorded at
backup time before using the restored tree as the basis for a release.

## Known Issues

### Character Encoding

The converted HTML is UTF-8. Historical filenames may retain unusual bytes or capitalization. Preserve their URL spelling when moving or restoring the archive.

### Deprecated Technology

Some content uses deprecated technologies:
- Flash (.swf files) - requires Flash Player (no longer supported)
- Legacy PHP syntax - may not work on PHP 8+
- Outdated HTML/CSS - may not display correctly on modern browsers

### Broken Links

Some legacy HTML pages may have:
- Broken internal links
- Missing images
- References to removed files
- Absolute URLs to old domains

## Maintenance

### Regular Maintenance

This repository should be reviewed:
- **Annually:** Check for any needed updates or corrections
- **After Events:** Verify new content is added to WordPress, not here
- **Before Migration:** When planning infrastructure changes

### Cleanup Considerations

Consider removing:
- Empty directories
- Duplicate files
- Temporary files (.tmp, .bak)
- System files (.DS_Store, Thumbs.db)
- Editor files (.swp, *~)

## Related components and documentation

This content is tracked in the PAUSATF infrastructure repository. Component guidance:

- [Infrastructure documentation](../docs/README.md)
- [Terraform provisioning](../terraform/README.md)
- [Ansible configuration](../ansible/README.md)
- [Automation scripts](../scripts/README.md)
- [WordPress themes](../ansible/roles/wordpress/files/README.md)
- [Server migration guide](../docs/guides/05-server-migration-guide.md)
- [Operational procedures](../docs/guides/10-operational-procedures.md)

## Contact

**For questions about legacy content:**
- Review: [Infrastructure Documentation](https://github.com/pausatf/pausatf/tree/main/docs)
- Questions: [Repository issues](https://github.com/pausatf/pausatf/issues)
- Contact: @somethingwithproof

## License

Historical content belonging to Pacific Association of USA Track and Field (PAUSATF).
Not for public redistribution without permission.

---

**Repository Maintainer:** Thomas Vincent
**Organization:** Pacific Association of USA Track and Field (PAUSATF)
**Last Updated:** December 21, 2025
