#!/usr/bin/env python3
"""Fail PHPCS when changed PHP files introduce new violations."""

from __future__ import annotations

import argparse
import codecs
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple


HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def comparison_base(ref: str, root: Path) -> str:
    """Use the same merge base for the diff and its baseline findings."""
    # Batch mode reads one revision per line and keeps the ref out of command arguments.
    if not ref or any(char in ref for char in "\r\n\0"):
        raise ValueError("Expected a single base revision")
    commit = subprocess.check_output(
        ["git", "cat-file", "--batch-check=%(objectname)"],
        input=f"{ref}^{{commit}}\n", cwd=root, text=True, stderr=subprocess.PIPE,
    ).strip()
    # Missing or ambiguous objects produce a diagnostic on stdout with exit status zero.
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("Base revision does not resolve to one commit")
    return subprocess.check_output(
        ["git", "merge-base", commit, "HEAD"], cwd=root, text=True,
    ).strip()


def phpcs_executable(requested: str, root: Path) -> str:
    """Select the installed PHPCS from PATH or Composer's global bin directory."""
    installed = shutil.which("phpcs")
    candidates = [Path.home() / ".composer/vendor/bin/phpcs"]
    if installed:
        candidates.append(Path(installed))
    selected = Path(installed if requested == "phpcs" and installed else requested).resolve()
    for candidate in candidates:
        if (
            candidate.is_file()
            and os.access(candidate, os.X_OK)
            and candidate.resolve() == selected
            and not selected.is_relative_to(root.resolve())
        ):
            return str(candidate.absolute())
    raise ValueError("Use PHPCS from PATH or ~/.composer/vendor/bin/phpcs outside the checkout")


class ChangedFile(NamedTuple):
    original: str
    hunks: list[tuple[int, int, int, int]]


def patch_path(header: bytes) -> str:
    """Decode Git's C-quoted path without splitting on spaces in the path."""
    path = header[4:].removesuffix(b"\t")
    if path.startswith(b'"'):
        path = codecs.escape_decode(path[1:-1])[0]
    return os.fsdecode(path)


def changed_lines(base: str, root: Path) -> dict[str, ChangedFile]:
    """Return old/new line ranges for changed PHP lines by repository-relative path."""
    # Deleted archive lines can use legacy encodings; preserve them while parsing headers.
    result = subprocess.run(
        ["git", "-c", "core.quotePath=true", "diff", "--no-ext-diff", "--no-textconv",
         "--no-color", "--no-prefix", "--unified=0", "--end-of-options", f"{base}...HEAD", "--", "*.php"],
        cwd=root,
        check=True,
        capture_output=True,
    )

    files: dict[str, ChangedFile] = {}
    original = "/dev/null"
    current_file: str | None = None
    for line in result.stdout.split(b"\n"):
        if line.startswith(b"diff --git "):
            current_file = None
            original = "/dev/null"
        elif current_file is None and line.startswith(b"--- "):
            original = patch_path(line)
        elif current_file is None and line.startswith(b"+++ "):
            current_file = patch_path(line)
        if not line.startswith(b"@@ "):
            continue
        hunk_match = HUNK.match(line)
        if hunk_match and current_file:
            if current_file.startswith("content/calendar/"):
                continue
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2) or "1")
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4) or "1")
            if new_count:
                files.setdefault(current_file, ChangedFile(original, [])).hunks.append(
                    (old_start, old_count, new_start, new_count)
                )

    return files


def normalized_path(path: str, root: Path) -> str:
    """Normalize a PHPCS report path to a repository-relative path."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.resolve().relative_to(root.resolve()).as_posix()


def base_line_for_changed_line(
    line: int, hunks: list[tuple[int, int, int, int]]
) -> int | None:
    """Map a changed line to its replaced base line, if the hunk has one."""
    for old_start, old_count, new_start, new_count in hunks:
        if new_start <= line < new_start + new_count:
            offset = line - new_start
            if old_count == 0:
                return None
            # A replacement can expand one old line into several new lines,
            # as happens when a PHPDoc block is added after ``<?php``. Map
            # every expanded line to the replaced base line so existing
            # findings on the original code remain non-blocking.
            return old_start + min(offset, old_count - 1)
    return None


def baseline_violations(
    base: str, changed: dict[str, ChangedFile], phpcs: str, root: Path
) -> dict[str, dict[tuple[int, str, str], int]]:
    """Index base violations by line, source, and message for each changed file."""
    result: dict[str, dict[tuple[int, str, str], int]] = {}
    for path, change in changed.items():
        if change.original == "/dev/null":
            continue
        # PHPCS must inspect the original bytes rather than a transcoded baseline.
        source = subprocess.run(
            ["git", "show", "--end-of-options", f"{base}:{change.original}", "--"],
            cwd=root,
            capture_output=True,
            check=False,
        )
        if source.returncode:
            continue

        report = subprocess.run(
            [
                phpcs,
                "-q",
                f"--stdin-path={path}",
                "--standard=phpcs.xml.dist",
                "--report=json",
                "-",
            ],
            cwd=root,
            input=source.stdout,
            capture_output=True,
            check=False,
        )
        try:
            data = json.loads(report.stdout)
        except json.JSONDecodeError:
            continue

        counts: dict[tuple[int, str, str], int] = {}
        for file_data in data.get("files", {}).values():
            for item in file_data.get("messages", []):
                finding = (
                    int(item["line"]),
                    item.get("source", ""),
                    item.get("message", ""),
                )
                counts[finding] = counts.get(finding, 0) + 1
        result[path] = counts
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base commit or ref to compare against")
    parser.add_argument("--phpcs", required=True, help="PHPCS on PATH or in the global Composer bin directory")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    try:
        base = comparison_base(args.base, root)
    except ValueError as error:
        parser.error(str(error))
    changed = changed_lines(base, root)
    if not changed:
        print("No PHP lines changed; PHPCS check skipped.")
        return 0

    paths = sorted(changed)
    try:
        phpcs = phpcs_executable(args.phpcs, root)
    except ValueError as error:
        parser.error(str(error))
    existing = baseline_violations(base, changed, phpcs, root)
    report = subprocess.run(
        [phpcs, "-q", "--standard=phpcs.xml.dist", "--report=json", *(f"./{path}" for path in paths)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        phpcs_report = json.loads(report.stdout)
    except json.JSONDecodeError:
        print(report.stdout, file=sys.stderr)
        print(report.stderr, file=sys.stderr)
        print("PHPCS did not return a valid JSON report.", file=sys.stderr)
        return report.returncode or 1

    violations: list[tuple[str, int, str, str, str]] = []
    ignored = 0
    total_messages = 0
    for reported_path, file_data in phpcs_report.get("files", {}).items():
        relative_path = normalized_path(reported_path, root)
        change = changed.get(relative_path)
        hunks = change.hunks if change else []
        for item in file_data.get("messages", []):
            total_messages += 1
            line = int(item["line"])
            base_line = base_line_for_changed_line(line, hunks)
            if any(new_start <= line < new_start + new_count for _, _, new_start, new_count in hunks):
                finding = (
                    base_line if base_line is not None else -1,
                    item.get("source", ""),
                    item.get("message", ""),
                )
                previous = existing.get(relative_path, {}).get(finding, 0)
                if previous:
                    existing[relative_path][finding] -= 1
                    ignored += 1
                    continue
                violations.append(
                    (
                        relative_path,
                        line,
                        item.get("type", ""),
                        item.get("source", ""),
                        item.get("message", ""),
                    )
                )
            else:
                ignored += 1

    if violations:
        for path, line, kind, source, message in violations:
            print(f"{path}:{line}: {kind} [{source}] {message}")
        print(f"Found {len(violations)} PHPCS violation(s) on changed lines.", file=sys.stderr)
        return 1

    if report.returncode > 3 or (report.returncode and total_messages == 0):
        if report.stderr:
            print(report.stderr, file=sys.stderr)
        print(
            f"PHPCS exited with status {report.returncode} without reporting violations.",
            file=sys.stderr,
        )
        return report.returncode

    print(
        f"PHPCS passed on {len(paths)} changed PHP file(s); "
        f"{ignored} unchanged or location-matched baseline violation(s) were not blocking."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
