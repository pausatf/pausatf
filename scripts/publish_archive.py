#!/usr/bin/env python3
"""Publish the built archive over a served /data tree without losing files that exist only there.

The served tree holds thousands of results that are not in this repository, and officials can
upload more at any time. A release therefore adds and updates files. It never deletes one, and it
leaves alone any file that changed on the server since the recorded baseline.

The web server can write to the served tree, and this command may run as root. Every access to that
tree therefore goes through directory descriptors that refuse symbolic links.

See docs/runbooks/publish-archive.md.
"""

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile


SCRIPTS = Path(__file__).resolve().parent
GENERATED = ("index.html", "sitemap-data.xml")
TEMPORARY = ".publish-"
PAGES = (".html", ".htm")
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
# Scripts, server settings and databases stay out of a release, under any name such as clubs.php.org.
PRIVATE = re.compile(
    r"(?:^\.)|(?:\.(?:php|pht|phar|htaccess|htpasswd))|(?:\.(?:shtml|cgi|pl|py|sh|inc|ini|log|bak|db|mdb|sql|sqlite)$)",
    re.I,
)
# The public repository hides contact addresses. The served page keeps them.
REDACTED = b"REDACTED_EMAIL"
# Pages that are not in this repository load the unversioned copies, so a release must not
# replace them. Browsers also cache these types for 30 days.
SHARED = {"/legacy-archive.css": "legacy-archive.css", "/data/archive-bar.js": "data/archive-bar.js"}
# Production serves only /data from this repository. Links to these root pages go to the archive index.
UNSERVED = ("/indexrr.html", "/indexyouth.html", "/yfxcountry.html")
DEPLOYMENT_COMPOSES = ("docker-compose.prod.yml", "docker-compose.stage.yml")


class PublishError(Exception):
    """A condition that stops a release before or during publication."""


def cli_path(value, label, kind, output=False):
    """Resolve and check an operator-supplied path before filesystem access."""
    path = Path(value).expanduser()
    if ".." in path.parts:
        raise PublishError(f"{label} must not contain parent-directory traversal")
    if path.is_symlink():
        raise PublishError(f"{label} must not be a symbolic link")

    try:
        if output:
            parent = path.parent.resolve(strict=True)
            if not parent.is_dir() or not path.name:
                raise PublishError(f"{label} must have an existing parent directory")
            path = parent / path.name
            if path.exists():
                if path.is_symlink():
                    raise PublishError(f"{label} must not be a symbolic link")
                if kind == "directory" and not path.is_dir():
                    raise PublishError(f"{label} must be a directory")
                if kind == "file" and not path.is_file():
                    raise PublishError(f"{label} must be a regular file")
        else:
            path = path.resolve(strict=True)
            if kind == "directory" and not path.is_dir():
                raise PublishError(f"{label} must be a directory")
            if kind == "file" and not path.is_file():
                raise PublishError(f"{label} must be a regular file")
    except OSError as error:
        raise PublishError(f"{label} is not accessible: {value}") from error

    return path


def cli_live_root(value):
    """Accept only the mounted archive directory in a deployment checkout."""
    path = cli_path(value, "served directory", "directory")
    checkout = path.parent
    if not any((checkout / name).is_file() for name in DEPLOYMENT_COMPOSES):
        raise PublishError("The served directory must be in a pausatf-deployment checkout")
    if path.name != "legacy-data":
        raise PublishError("The served directory must be legacy-data in this checkout")
    return path


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_json(path, value):
    """Write the file completely before anything relies on it."""
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(value, file, indent=1, sort_keys=True)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def regular_files(root):
    """Yield the relative path of every regular file. Symbolic links are not followed."""
    for folder, folders, names in os.walk(root):
        folders.sort()
        for name in sorted(names):
            path = Path(folder, name)
            if not path.is_symlink() and path.is_file():
                yield path.relative_to(root).as_posix()


@contextlib.contextmanager
def parent(root, relative):
    """Open the directory that holds relative, and yield its descriptor and the file name."""
    path = PurePosixPath(relative)
    if not path.parts or path.is_absolute() or ".." in path.parts:
        raise PublishError(f"Not an archive path: {relative!r}")
    folder = os.open(root, FOLDER)
    try:
        for part in path.parts[:-1]:
            try:
                inner = os.open(part, FOLDER, dir_fd=folder)
            except FileNotFoundError:
                raise
            except OSError as error:
                raise PublishError(f"Not a directory on the server: {relative}") from error
            os.close(folder)
            folder = inner
        yield folder, path.name
    finally:
        os.close(folder)


def open_file(root, relative):
    """Open a regular file below root for reading."""
    with parent(root, relative) as (folder, name):
        try:
            # A named pipe would otherwise block here.
            file = open(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder), "rb")
        except FileNotFoundError:
            raise
        except OSError as error:
            raise PublishError(f"Not a readable file on the server: {relative}") from error
    if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
        file.close()
        raise PublishError(f"Not a regular file on the server: {relative}")
    return file


def current(root, relative):
    """Return the digest of a regular file, None if it is absent, or "other"."""
    try:
        with open_file(root, relative) as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except FileNotFoundError:
        return None
    except PublishError:
        return "other"


# --- Release -----------------------------------------------------------------------------------


def package(site, release, commit):
    """Copy the publishable part of a built site into a self-contained release directory."""
    release.mkdir()
    data = release / "data"
    data.mkdir()
    links = {f'"{url}"'.encode(): b'"/data/"' for url in UNSERVED}
    for url, relative in SHARED.items():
        source = site / relative
        name = f"{source.stem}.{digest(source)[:12]}{source.suffix}"
        shutil.copyfile(source, data / name)
        links[f'"{url}"'.encode()] = f'"/data/{name}"'.encode()

    held = []
    for relative in regular_files(site / "data"):
        path = PurePosixPath(relative)
        if (
            relative in GENERATED
            or f"data/{relative}" in SHARED.values()
            or any(PRIVATE.search(part) for part in path.parts)
        ):
            continue
        content = (site / "data" / relative).read_bytes()
        if path.suffix.lower() in PAGES:
            if REDACTED in content:
                held.append(relative)
                continue
            for link, served in links.items():
                content = content.replace(link, served)
        target = data / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    for name in ("publish_archive.py", "generate_data_index.py"):
        shutil.copyfile(SCRIPTS / name, release / name)
    files = {relative: digest(data / relative) for relative in regular_files(data)}
    write_json(release / "manifest.json", {"commit": commit, "files": files, "held": held})


def build_release(release):
    """Build a release from a clean checkout."""
    from build_archive import build_archive

    root = SCRIPTS.parent
    git = ["git", "-C", str(root)]
    if subprocess.check_output([*git, "status", "--porcelain"], text=True):
        raise PublishError("Commit or stash the changes in this checkout first")
    if release.exists():
        raise PublishError(f"Already exists: {release}")
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    with tempfile.TemporaryDirectory() as temporary:
        site = Path(temporary, "site")
        build_archive(site)
        package(site, release, commit)


def load_release(release):
    """Read a release and check that every file arrived unchanged."""
    manifest = read_json(release / "manifest.json")
    found = {relative: digest(release / "data" / relative) for relative in regular_files(release / "data")}
    if found != manifest["files"]:
        wrong = sorted(path for path in found.keys() | manifest["files"].keys()
                       if found.get(path) != manifest["files"].get(path))
        raise PublishError(f"The release is damaged or incomplete, starting with {wrong[0]}")
    return manifest


# --- Plan --------------------------------------------------------------------------------------


def make_plan(release, live, baselines):
    """Compare a release with the served tree. Nothing is written."""
    if release.resolve().is_relative_to(live.resolve()):
        raise PublishError("The release must be outside the served tree")
    if live.is_symlink() or not live.is_dir():
        raise PublishError(f"Not the served data directory: {live}")
    manifest = load_release(release)
    known = [read_json(path)["files"] for path in baselines]
    plan = {"commit": manifest["commit"], "add": {}, "update": {}, "conflict": {},
            "held": manifest["held"], "same": 0}
    for relative, new in manifest["files"].items():
        old = current(live, relative)
        if old == new:
            plan["same"] += 1
        elif old is None:
            # A file that the baseline had was removed on purpose. Do not bring it back.
            removed = any(relative in files for files in known)
            plan["conflict" if removed else "add"][relative] = [old, new]
        elif any(files.get(relative) == old for files in known):
            plan["update"][relative] = [old, new]
        else:
            plan["conflict"][relative] = [old, new]
    plan["digest"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:16]
    return plan


def show(plan):
    print(f"Release {plan['commit']}")
    print(f"  add       {len(plan['add'])}")
    for path in sorted(plan["add"]):
        print(f"    {path}")
    print(f"  update    {len(plan['update'])}")
    print(f"  unchanged {plan['same']}")
    for label, paths in (
        ("kept, changed or removed on the server", plan["conflict"]),
        ("kept, has contact addresses", plan["held"]),
    ):
        print(f"  {label}: {len(paths)}")
        for path in sorted(paths):
            print(f"    {path}")
    print("  rebuilt: " + ", ".join(GENERATED))
    cached = [path for path in sorted(plan["update"]) if not path.lower().endswith(PAGES)]
    if cached:
        print("  purge from the CDN afterwards:")
        for path in cached:
            print(f"    /data/{path}")
    print(f"Confirm with: {plan['digest']}")


# --- Apply and roll back -----------------------------------------------------------------------


def install(source, live, relative, attributes):
    """Write a new file next to the old one and replace it in one step."""
    uid, gid, mode = attributes
    temporary = TEMPORARY + secrets.token_hex(8)
    with parent(live, relative) as (folder, name):
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        try:
            with open(descriptor, "wb") as output, open(source, "rb") as file:
                shutil.copyfileobj(file, output)
                output.flush()
                set_attributes(descriptor, uid, gid, mode)
                os.fsync(descriptor)
            os.replace(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
        except BaseException:
            os.unlink(temporary, dir_fd=folder)
            raise


def set_attributes(descriptor, uid, gid, mode):
    created = os.fstat(descriptor)
    # Only root can change the owner, so skip the call when it already matches.
    if (created.st_uid, created.st_gid) != (uid, gid):
        os.fchown(descriptor, uid, gid)
    os.fchmod(descriptor, mode)


def attributes_of(descriptor, mask=0o777):
    status = os.fstat(descriptor)
    return [status.st_uid, status.st_gid, status.st_mode & mask]


def make_folders(live, relative, journal, save):
    """Create missing parent directories like their own parent, and record each one."""
    parts = PurePosixPath(relative).parts[:-1]
    for depth in range(1, len(parts) + 1):
        path = "/".join(parts[:depth])
        with parent(live, path) as (folder, name):
            if name in os.listdir(folder):
                continue
            journal["folders"].append(path)
            save()
            os.mkdir(name, 0o700, dir_fd=folder)
            created = os.open(name, FOLDER, dir_fd=folder)
            try:
                if os.listdir(created):
                    raise PublishError(f"Changed on the server during the release: {path}")
                set_attributes(created, *attributes_of(folder))
            finally:
                os.close(created)


def generate(release, live, output):
    """Build the index and the sitemap outside the served tree, from its names, titles and dates."""
    root = os.path.realpath(live)

    def stop(error):
        raise error

    for folder, folders, names, _ in os.fwalk(root, onerror=stop):
        folders[:] = [name for name in folders if not name.startswith(".")]
        target = output / os.path.relpath(folder, root)
        target.mkdir(parents=True, exist_ok=True)
        for name in names:
            # An alias is listed only when it leads to another file in the archive.
            source = os.path.relpath(os.path.realpath(os.path.join(folder, name)), root)
            if name.startswith(".") or source.startswith(".."):
                continue
            with contextlib.suppress(FileNotFoundError, PublishError), open_file(root, source) as file:
                is_page = name.lower().endswith(PAGES)
                (target / name).write_bytes(file.read(16384) if is_page else b"")
                os.utime(target / name, ns=(0, os.fstat(file.fileno()).st_mtime_ns))
    subprocess.run([sys.executable, str(release / "generate_data_index.py"), str(output)],
                   check=True, stdout=subprocess.DEVNULL)


def save_copies(live, backup, journal):
    """Copy every file that will be replaced, and record its owner and mode."""
    needed = 0
    for path, (old, _) in journal["changes"].items():
        if old:
            with open_file(live, path) as file:
                needed += os.fstat(file.fileno()).st_size
    if shutil.disk_usage(backup).free < 2 * needed:
        raise PublishError("Not enough free space for the backup")
    for path, (old, _) in journal["changes"].items():
        if old:
            copy = backup / "files" / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            with open_file(live, path) as file, open(copy, "wb") as output:
                journal["attributes"][path] = attributes_of(file.fileno())
                shutil.copyfileobj(file, output)
            if digest(copy) != old:
                raise PublishError(f"Changed during the backup: {path}")


def apply_plan(release, live, baselines, backup, confirm):
    """Back up every file that will change, then publish. Undo everything if a step fails."""
    plan = make_plan(release, live, baselines)
    if confirm != plan["digest"]:
        raise PublishError("The plan changed or was not reviewed. Run plan again")
    if backup.is_symlink() or backup.exists() or backup.resolve().is_relative_to(live.resolve()):
        raise PublishError("The backup must be a new directory outside the served tree")

    files = {**plan["add"], **plan["update"]}
    changes = {**files, **{name: [current(live, name), None] for name in GENERATED}}
    for name in GENERATED:
        if changes[name][0] == "other":
            raise PublishError(f"Not a regular file on the server: {name}")
    journal = {"commit": plan["commit"], "changes": changes, "attributes": {}, "folders": []}
    backup.mkdir(mode=0o700, parents=True)
    save_copies(live, backup, journal)

    def save():
        write_json(backup / "journal.json", journal)

    def publish(source, path):
        if current(live, path) != changes[path][0]:
            raise PublishError(f"Changed on the server during the release: {path}")
        attributes = journal["attributes"].get(path)
        if attributes is None:
            with parent(live, path) as (folder, _):
                attributes = attributes_of(folder, 0o666)
        install(source, live, path, attributes)

    save()
    try:
        # A page must not go live before the images and styles it needs.
        for path in sorted(files, key=lambda item: (item.lower().endswith(PAGES), item)):
            make_folders(live, path, journal, save)
            publish(release / "data" / path, path)
        with tempfile.TemporaryDirectory() as temporary:
            generate(release, live, Path(temporary))
            for name in GENERATED:
                changes[name][1] = digest(Path(temporary, name))
            save()
            for name in GENERATED:
                publish(Path(temporary, name), name)
        wrong = [path for path, (_, new) in changes.items() if current(live, path) != new]
        if wrong:
            raise PublishError(f"Not published correctly: {wrong[0]}")
        # The next release uses this as a baseline. Earlier entries stay, so that a file which was
        # removed on the server does not come back.
        published = {}
        for path in baselines:
            published.update(read_json(path)["files"])
        published.update((path, value) for path, value in read_json(release / "manifest.json")["files"].items()
                         if path not in plan["conflict"])
        write_json(backup / "published.json", {"commit": plan["commit"], "files": published})
    except BaseException:
        kept = roll_back(backup, live)
        listed = ", except those listed above" if kept else ""
        print(f"The release failed. The previous files are back{listed}.", file=sys.stderr)
        raise


def roll_back(backup, live):
    """Restore the files that a release changed. Keep any file that changed again since."""
    if backup.is_symlink() or backup.resolve().is_relative_to(live.resolve()):
        raise PublishError("The backup must be outside the served tree")
    journal = read_json(backup / "journal.json")
    kept = []
    # This release is no longer what the server holds, so it cannot be the next baseline.
    (backup / "published.json").unlink(missing_ok=True)
    # Restore pages first, so that none of them refers to a file that is already gone.
    for path in sorted(journal["changes"], key=lambda item: (not item.lower().endswith(PAGES), item)):
        old, new = journal["changes"][path]
        now = current(live, path)
        if now == old:
            continue
        if now != new:
            kept.append(path)
        elif old:
            install(backup / "files" / path, live, path, journal["attributes"][path])
        elif now:
            with parent(live, path) as (folder, name):
                os.unlink(name, dir_fd=folder)
    # A killed release leaves its last temporary file behind.
    for path in {str(PurePosixPath(path).with_name(TEMPORARY)) for path in journal["changes"]}:
        with contextlib.suppress(FileNotFoundError, PublishError), parent(live, path) as (folder, _):
            for name in os.listdir(folder):
                # A directory with such a name is not ours, and must not stop the rollback.
                if name.startswith(TEMPORARY) and not stat.S_ISDIR(os.lstat(name, dir_fd=folder).st_mode):
                    os.unlink(name, dir_fd=folder)
    for path in reversed(journal["folders"]):
        # A directory that holds later uploads stays.
        with contextlib.suppress(OSError, PublishError), parent(live, path) as (folder, name):
            os.rmdir(name, dir_fd=folder)
    for path in kept:
        print(f"Kept, changed since the release: {path}", file=sys.stderr)
    return kept


def stop_on_signal(number, _):
    """Let apply_plan restore the files after a dropped connection, and do not interrupt that."""
    for name in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(name, signal.SIG_IGN)
    raise SystemExit(128 + number)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("release", help="build a release directory from this checkout")
    command.add_argument("release", type=Path)

    command = commands.add_parser("baseline", help="record the files in a copy of the served tree")
    command.add_argument("tree", type=Path)
    command.add_argument("output", type=Path)

    for name, text in (("plan", "show what a release would change"), ("apply", "publish a reviewed plan")):
        command = commands.add_parser(name, help=text)
        command.add_argument("release", type=Path)
        command.add_argument("live", type=Path)
        command.add_argument("--baseline", type=Path, action="append", default=[], required=True,
                             help="a recorded baseline or published.json; repeat to accept several")
        if name == "apply":
            command.add_argument("--backup", type=Path, required=True, help="new directory for the replaced files")
            command.add_argument("--confirm", required=True, help="the code that plan printed")

    command = commands.add_parser("rollback", help="restore the files that a release changed")
    command.add_argument("backup", type=Path)
    command.add_argument("live", type=Path)

    options = parser.parse_args(arguments)
    try:
        if options.command == "release":
            build_release(cli_path(options.release, "release directory", "directory", output=True))
        elif options.command == "baseline":
            tree = cli_path(options.tree, "served tree", "directory")
            output = cli_path(options.output, "baseline output", "file", output=True)
            files = {path: digest(tree / path) for path in regular_files(tree)}
            if not files:
                raise PublishError(f"No files in {tree}")
            write_json(output, {"files": files})
        elif options.command == "plan":
            release = cli_path(options.release, "release directory", "directory")
            live = cli_live_root(options.live)
            baselines = [cli_path(path, "baseline", "file") for path in options.baseline]
            show(make_plan(release, live, baselines))
        elif options.command == "apply":
            release = cli_path(options.release, "release directory", "directory")
            live = cli_live_root(options.live)
            baselines = [cli_path(path, "baseline", "file") for path in options.baseline]
            backup = cli_path(options.backup, "backup directory", "directory", output=True)
            for name in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
                signal.signal(name, stop_on_signal)
            apply_plan(release, live, baselines, backup, options.confirm)
        elif options.command == "rollback":
            backup = cli_path(options.backup, "backup directory", "directory")
            live = cli_live_root(options.live)
            if roll_back(backup, live):
                return 1
    except (PublishError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
