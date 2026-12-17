# Publish the results archive

`scripts/publish_archive.py` publishes the pages in `content/data/` to <https://www.pausatf.org/data/>. Publishing to
production needs approval each time. Try every release on staging first.

## What a release changes

The web server mounts `legacy-data/` from the
[pausatf-deployment](https://github.com/pausatf/pausatf-deployment) checkout at `/data`. That directory holds thousands
of results that are not in this repository, and officials can upload more at any time. A release therefore:

- adds new files and updates files that still match the last published version
- never deletes a file
- treats a symbolic link on the server as a changed file, and never writes through one
- keeps a file that was changed or removed on the server since then, and lists it in the plan
- keeps the served copy of each page where this public repository shows `REDACTED_EMAIL` instead of a contact address
- leaves out PHP files, server settings and databases
- rebuilds `index.html` and `sitemap-data.xml` from everything on the server

Pages in a release load their own copies of the stylesheet and the search bar, such as
`/data/legacy-archive.<hash>.css`. Browsers keep these files for 30 days, so a changed file needs a new name. The
release does not touch `/legacy-archive.css`, which the server-only pages still use.

Production does not serve `/indexrr.html`, `/indexyouth.html` or `/yfxcountry.html`. Links to them go to the archive
index instead.

The served directory passed to `plan`, `apply` and `rollback` must be the `legacy-data/` directory beside a
`pausatf-deployment` production or staging Compose file. The publisher rejects other served paths and keeps release and
backup directories outside the served tree.

## Build the release

Work from a clean checkout of `main` after CI passes. The directory must not exist yet.

```bash
python3 scripts/publish_archive.py release /path/to/release
```

The release contains the files, their checksums and the two scripts that the server needs. Copy the whole directory to
the host, outside `legacy-data/`. The host needs Python 3.11 or later. Run the commands below on the host, not in the
WordPress container, which has no Python.

## Choose the baseline

The baseline says which version of each file was published last. It is how the plan recognizes later changes on the
server.

- After the first release, use `published.json` from the backup directory of the latest release that is still live. It
  includes the earlier baselines.
- For the first release, record one from the copy that was last published by hand:

  ```bash
  python3 scripts/publish_archive.py baseline /path/to/last-published/data baseline.json
  ```

Do not record a baseline from the server itself. Every change made there would look like the published version, and the
release would overwrite it.

## Plan

```bash
python3 release/publish_archive.py plan release legacy-data --baseline baseline.json
```

This writes nothing. Read the list of kept files. If one should be replaced, compare the two versions first, then merge
the server's change into this repository and build a new release. The last line prints a code for this exact plan.

## Apply

Make sure the latest backup succeeded; see
[BACKUP.md](https://github.com/pausatf/pausatf-deployment/blob/main/docs/BACKUP.md). Ask officials not to upload during
the release. Run the command as root, so that new files get the same owner as the existing ones.

```bash
sudo python3 release/publish_archive.py apply release legacy-data \
  --baseline baseline.json --backup /path/to/backups/archive-YYYY-MM-DD --confirm CODE
```

The command stops if anything changed since the plan. It saves every file that it will replace, publishes images and
styles before pages, and checks the result. If a step fails or the connection drops, it restores the previous files.
Keep the backup directory: the next release needs its `published.json`.

## Check

- Open `/data/`, `/data/2005/HK05.html` and a page that exists only on the server.
- Search for a name in the bar at the top of a results page.
- Purge the URLs that the plan listed for the CDN.
- Run `plan` again with `published.json` as the baseline. It must show nothing to add or update.

## Roll back

```bash
sudo python3 release/publish_archive.py rollback /path/to/backups/archive-YYYY-MM-DD legacy-data
```

This restores the previous files and removes the added ones. It keeps and lists any file that changed after the release,
and then exits with status 1. To undo several releases, start with the latest one. The command deletes `published.json`,
so use the baseline from before that release next time.

If `apply` was killed before it could restore the files, for example by a power failure, run the same command.
