"""Keep legacy source bytes intact while comparing PHP coding-standard findings."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'phpcs_check', Path(__file__).with_name('check_phpcs_changed_lines.py'))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class LegacyEncodingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.git('init', '-q')
        self.original = b'<?php\n// Copyright \xa92008\n'
        (self.root / 'legacy.php').write_bytes(self.original)
        self.commit('original fixture')
        self.base = self.git('rev-parse', 'HEAD').stdout.decode().strip()
        (self.root / 'legacy.php').write_bytes(b'<?php\n// Copyright &copy;2008\n')
        self.commit('escaped fixture')

    def git(self, *args):
        # The temporary fixture repo must not invoke the operator's hooks or signing.
        return subprocess.run(
            ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false',
             '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', *args],
            cwd=self.root, capture_output=True, check=True)

    def commit(self, message):
        self.git('add', 'legacy.php')
        self.git('commit', '-q', '-s', '-m', message)

    def test_changed_line_ranges_accept_legacy_bytes_in_git_diff(self):
        self.assertEqual(checker.changed_lines(self.base, self.root),
                         {'legacy.php': checker.ChangedFile('legacy.php', [(2, 1, 2, 1)])})

    def test_baseline_scanner_receives_exact_original_source_bytes(self):
        executable = self.root / 'phpcs-fixture'
        report = {'files': {'STDIN': {'messages': [
            {'line': 2, 'source': 'Fixture.Copyright', 'message': 'Existing warning'}]}}}
        executable.write_text(
            f'#!{sys.executable}\nimport json, sys\n'
            f'expected = bytes.fromhex({self.original.hex()!r})\n'
            'if sys.stdin.buffer.read() != expected:\n    sys.exit(2)\n'
            f'print({json.dumps(report)!r})\n')
        executable.chmod(0o700)
        self.assertEqual(checker.baseline_violations(
            self.base, checker.changed_lines(self.base, self.root), str(executable), self.root),
            {'legacy.php': {(2, 'Fixture.Copyright', 'Existing warning'): 1}})

    def test_git_paths_are_unambiguous_even_when_patch_text_looks_like_a_header(self):
        paths = ['a b/name.php', 'résumé.php', 'quoted "file".php', 'with\ttab.php',
                 '-option.php', 'content/calendar/vendor.php']
        for name in paths:
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'<?php\n++ b/not-a-header.php\n')
        self.git('add', '--', *paths)
        self.commit('unusual filenames')
        expected = {name: checker.ChangedFile("/dev/null", [(0, 0, 1, 2)]) for name in paths[:-1]}
        expected['legacy.php'] = checker.ChangedFile('legacy.php', [(2, 1, 2, 1)])
        self.assertEqual(checker.changed_lines(self.base, self.root), expected)

    def test_deleted_and_renamed_files_do_not_steal_other_hunks(self):
        renamed = self.root / 'révisé.php'
        (self.root / 'legacy.php').rename(renamed)
        renamed.write_bytes(renamed.read_bytes() + b'// new\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-s', '-m', 'rename and edit')
        changed = checker.changed_lines('HEAD~1', self.root)
        self.assertEqual(changed, {'révisé.php': checker.ChangedFile('legacy.php', [(2, 0, 3, 1)])})
        # The baseline must read the original path and associate the result with the new path.
        executable = self.root / 'phpcs-fixture'
        executable.write_text(f'#!{sys.executable}\nprint(dict())\n')
        executable.chmod(0o700)
        self.assertEqual(checker.baseline_violations(
            'HEAD~1', changed, str(executable), self.root), {'révisé.php': {}})
        executable.unlink()
        renamed.unlink()
        self.git('add', '-A')
        self.git('commit', '-q', '-s', '-m', 'delete')
        self.assertEqual(checker.changed_lines('HEAD~1', self.root), {})

    def test_only_one_resolvable_base_commit_is_accepted(self):
        for ref in ('', 'unknown-branch', 'HEAD\nHEAD', 'HEAD^{tree}', 'HEAD\r', '--help'):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                checker.comparison_base(ref, self.root)
        self.assertEqual(checker.comparison_base('HEAD~1', self.root), self.base)
        self.assertEqual(checker.comparison_base(self.base, self.root), self.base)

    def test_baseline_uses_branch_point_when_target_advances(self):
        self.git('branch', 'feature')
        self.git('checkout', '-q', '-b', 'target', self.base)
        (self.root / 'legacy.php').write_bytes(b'<?php\n// target-only change\n')
        self.commit('target moved')
        self.git('checkout', '-q', 'feature')
        self.assertEqual(checker.comparison_base('target', self.root), self.base)


class ExecutableTests(unittest.TestCase):
    def test_only_installed_phpcs_outside_checkout_is_selected(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            root = home / 'checkout'
            installed = home / 'bin/phpcs'
            composer = home / '.composer/vendor/bin/phpcs'
            local = root / 'phpcs'
            other = home / 'other/phpcs'
            for file in (installed, composer, local, other):
                file.parent.mkdir(parents=True)
                file.touch(mode=0o700)
            with patch.dict(os.environ, HOME=directory, PATH=str(installed.parent)):
                for name in ('phpcs', str(installed), str(composer)):
                    self.assertEqual(checker.phpcs_executable(name, root),
                                     str(composer) if name == str(composer) else str(installed))
                with self.assertRaises(ValueError):
                    checker.phpcs_executable(str(other), root)
            with patch.dict(os.environ, HOME=directory, PATH=str(root)):
                with self.assertRaises(ValueError):
                    checker.phpcs_executable(str(local), root)
