"""Publish small releases over a served tree that also holds files of its own."""

import contextlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import publish_archive
from publish_archive import PublishError


def write(root, files):
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def tree(root):
    return {path: (root / path).read_text(encoding="utf-8") for path in publish_archive.regular_files(root)}


def page(title, body=""):
    return (
        '<link rel="stylesheet" href="/legacy-archive.css">\n'
        '<script src="/data/archive-bar.js" defer></script>\n'
        f"<title>{title}</title>{body}"
    )


class PublishArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        (self.work / "docker-compose.prod.yml").touch()
        self.live = self.work / "legacy-data"
        write(self.live, {
            "index.html": "old index",
            "archive-bar.js": "old bar",
            "2005/HK05.html": "old Helen Klein",
            "2005/edited.html": "old edited",
            "2005/same.gif": "gif",
            "2019/upload.html": "<title>Only on the server</title>",
            "elitenews.html": "contact person@example.org",
            ".htaccess": "server rules",
        })
        self.baseline = self.work / "baseline.json"
        self.run_tool("baseline", self.live, self.baseline)
        # An official corrects one result after the baseline was recorded.
        write(self.live, {"2005/edited.html": "corrected on the server"})

        self.site = self.work / "site"
        write(self.site, {
            "legacy-archive.css": "new styles",
            "data/archive-bar.js": "new bar",
            "data/index.html": "repository index",
            "data/sitemap-data.xml": "repository sitemap",
            "data/2005/HK05.html": page("Helen Klein", '<a href="/indexrr.html">Road racing</a>'),
            "data/2005/edited.html": page("Edited"),
            "data/2005/same.gif": "gif",
            "data/2011/news/story.html": page("Story"),
            "data/2011/news/photo.jpg": "photo",
            "data/elitenews.html": page("Elite", "contact REDACTED_EMAIL"),
            "data/.htaccess": "repository rules",
            "data/scorer.php": "<?php",
            "data/scorer.php.org": "<?php",
            "data/2005/old.htaccess": "old rules",
            "data/2005/results.sqlite": "database",
        })
        self.release = self.work / "release"
        publish_archive.package(self.site, self.release, "abc123")
        self.backup = self.work / "backup"

    def run_tool(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                code = publish_archive.main([str(argument) for argument in arguments])
            except SystemExit as exit_:
                code = exit_.code
        return code, output.getvalue()

    def plan(self):
        return publish_archive.make_plan(self.release, self.live, [self.baseline])

    def apply(self, confirm=None):
        with contextlib.redirect_stderr(io.StringIO()):
            publish_archive.apply_plan(
                self.release, self.live, [self.baseline], self.backup, confirm or self.plan()["digest"])

    def test_release_holds_only_public_files_and_versions_the_shared_assets(self):
        files = publish_archive.read_json(self.release / "manifest.json")["files"]
        versioned = [path for path in files if re.fullmatch(r"(?:legacy-archive|archive-bar)\.[0-9a-f]{12}\.(?:css|js)", path)]
        self.assertEqual(len(versioned), 2)
        self.assertEqual(set(files) - set(versioned), {
            "2005/HK05.html", "2005/edited.html", "2005/same.gif", "2011/news/story.html", "2011/news/photo.jpg"})
        published = (self.release / "data/2005/HK05.html").read_text(encoding="utf-8")
        for path in versioned:
            self.assertIn(f'"/data/{path}"', published)
        self.assertNotIn('"/legacy-archive.css"', published)
        self.assertNotIn('"/data/archive-bar.js"', published)
        self.assertIn('<a href="/data/">Road racing</a>', published)

    def test_plan_writes_nothing_and_keeps_server_changes(self):
        before = tree(self.live)
        code, output = self.run_tool("plan", self.release, self.live, "--baseline", self.baseline)
        self.assertEqual(code, 0)
        self.assertEqual(tree(self.live), before)
        plan = self.plan()
        self.assertEqual(set(plan["update"]), {"2005/HK05.html"})
        self.assertEqual(set(plan["conflict"]), {"2005/edited.html"})
        self.assertEqual(plan["held"], ["elitenews.html"])
        self.assertEqual(plan["same"], 1)
        self.assertEqual(len(plan["add"]), 4)
        for text in ("2005/edited.html", "elitenews.html", plan["digest"]):
            self.assertIn(text, output)

    def test_apply_updates_pages_and_keeps_everything_else(self):
        before = tree(self.live)
        os.chmod(self.live / "2005/HK05.html", 0o640)
        self.apply()
        after = tree(self.live)
        self.assertIn("<title>Helen Klein</title>", after["2005/HK05.html"])
        self.assertEqual((self.live / "2005/HK05.html").stat().st_mode & 0o777, 0o640)
        self.assertEqual(after["2011/news/photo.jpg"], "photo")
        for path in ("2005/edited.html", "2019/upload.html", "elitenews.html", "archive-bar.js", ".htaccess"):
            self.assertEqual(after[path], before[path], path)
        # The index lists the repository's pages and the server's own pages.
        for text in ("Helen Klein", "Only on the server", "Story"):
            self.assertIn(text, after["index.html"])
        self.assertIn("2019/upload.html", after["sitemap-data.xml"])
        self.assertFalse([path for path in after if ".publish-" in path])

    def test_next_release_recognizes_the_published_files(self):
        self.apply()
        write(self.site, {"data/2005/HK05.html": page("Helen Klein 50 Mile")})
        following = self.work / "following"
        publish_archive.package(self.site, following, "def456")
        plan = publish_archive.make_plan(following, self.live, [self.backup / "published.json"])
        self.assertEqual(set(plan["update"]), {"2005/HK05.html"})
        self.assertEqual(set(plan["conflict"]), {"2005/edited.html"})

    def test_page_removed_on_the_server_stays_removed_in_later_releases(self):
        (self.live / "2005/HK05.html").unlink()
        self.apply()
        for name in ("second", "third"):
            published = self.backup / "published.json"
            plan = publish_archive.make_plan(self.release, self.live, [published])
            self.assertEqual(plan["conflict"]["2005/HK05.html"][0], None)
            self.assertEqual(plan["add"], {})
            self.backup = self.work / name
            publish_archive.apply_plan(self.release, self.live, [published], self.backup, plan["digest"])

    def test_index_never_reads_outside_the_tree(self):
        write(self.work, {"private.html": "<title>Private title</title>"})
        (self.live / "2019/leak.html").symlink_to(self.work / "private.html")
        (self.live / "2019/alias.html").symlink_to("upload.html")
        os.mkfifo(self.live / "2019/pipe.html")
        self.apply()
        index = (self.live / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Private title", index)
        self.assertNotIn("leak.html", index)
        self.assertNotIn("pipe.html", index)
        self.assertEqual(index.count("Only on the server"), 2)

    def test_folder_swapped_for_a_link_during_the_release(self):
        before = tree(self.live)
        outside = self.work / "outside"
        write(outside, {"same.gif": "gif"})
        install = publish_archive.install

        def swapped(source, live, relative, attributes):
            if relative == "2005/HK05.html":
                (self.live / "2005").rename(self.live / "moved")
                (self.live / "2005").symlink_to(outside)
            install(source, live, relative, attributes)

        with mock.patch.object(publish_archive, "install", swapped), self.assertRaises(PublishError):
            self.apply()
        self.assertEqual(tree(outside), {"same.gif": "gif"})
        (self.live / "2005").unlink()
        (self.live / "moved").rename(self.live / "2005")
        self.assertEqual(tree(self.live), before)

    def test_rollback_restores_the_tree(self):
        before = tree(self.live)
        self.apply()
        self.assertEqual(self.run_tool("rollback", self.backup, self.live), (0, ""))
        self.assertEqual(tree(self.live), before)
        self.assertFalse((self.live / "2011").exists())

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0, "only root can change owners")
    def test_publish_and_rollback_keep_owners(self):
        for path in [self.live, *self.live.rglob("*")]:
            os.chown(path, 33, 33)
        for step in (self.apply, lambda: self.run_tool("rollback", self.backup, self.live)):
            step()
            for path in self.live.rglob("*"):
                self.assertEqual((path.stat().st_uid, path.stat().st_gid), (33, 33), path)

    def test_rollback_keeps_a_later_correction(self):
        self.apply()
        write(self.live, {"2005/HK05.html": "corrected later"})
        code, output = self.run_tool("rollback", self.backup, self.live)
        self.assertEqual(code, 1)
        self.assertIn("2005/HK05.html", output)
        self.assertEqual((self.live / "2005/HK05.html").read_text(encoding="utf-8"), "corrected later")
        self.assertFalse((self.live / "2011").exists())

    def test_failed_index_restores_the_tree(self):
        before = tree(self.live)
        (self.release / "generate_data_index.py").write_text(
            "import pathlib, sys\npathlib.Path(sys.argv[1], 'index.html').write_text('partial')\nsys.exit(3)\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self.apply()
        self.assertEqual(tree(self.live), before)

    def test_interrupted_copy_restores_the_tree(self):
        before = tree(self.live)
        install = publish_archive.install
        calls = []

        def interrupted(source, *arguments):
            calls.append(source)
            if len(calls) == 4:
                raise KeyboardInterrupt
            install(source, *arguments)

        digest = self.plan()["digest"]
        with mock.patch.object(publish_archive, "install", interrupted), self.assertRaises(KeyboardInterrupt):
            self.apply(digest)
        self.assertEqual(tree(self.live), before)

    def test_rollback_of_an_older_release_keeps_the_newer_one(self):
        self.apply()
        first, published = self.backup, self.backup / "published.json"
        write(self.site, {"data/2012/new.html": page("Newer release")})
        second = self.work / "second"
        publish_archive.package(self.site, second, "def456")
        plan = publish_archive.make_plan(second, self.live, [published])
        publish_archive.apply_plan(second, self.live, [published], self.work / "backup2", plan["digest"])
        code, output = self.run_tool("rollback", first, self.live)
        self.assertEqual(code, 1)
        self.assertIn("index.html", output)
        self.assertIn("Newer release", (self.live / "index.html").read_text(encoding="utf-8"))

    def test_rolled_back_release_is_not_a_baseline(self):
        self.apply()
        self.assertTrue((self.backup / "published.json").exists())
        self.run_tool("rollback", self.backup, self.live)
        self.assertFalse((self.backup / "published.json").exists())

    def test_folder_named_like_a_temporary_file_does_not_stop_a_rollback(self):
        self.apply()
        (self.live / ".publish-folder").mkdir()
        self.assertEqual(self.run_tool("rollback", self.backup, self.live), (0, ""))
        self.assertFalse((self.live / "2011").exists())
        self.assertFalse((self.backup / "published.json").exists())

    def test_dropped_connection_restores_the_tree(self):
        before = tree(self.live)
        (self.release / "generate_data_index.py").write_text(
            "import os, signal, time\nos.kill(os.getppid(), signal.SIGHUP)\ntime.sleep(1)\n")
        result = subprocess.run(
            [sys.executable, self.release / "publish_archive.py", "apply", self.release, self.live,
             "--baseline", self.baseline, "--backup", self.backup, "--confirm", self.plan()["digest"]],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 129, result.stderr)
        self.assertEqual(tree(self.live), before)

    def test_rollback_recovers_a_killed_release(self):
        before = tree(self.live)
        with mock.patch.object(publish_archive, "roll_back"), \
                mock.patch.object(publish_archive.os, "replace", side_effect=self.kill_at("story.html")), \
                mock.patch.object(publish_archive.os, "unlink"), self.assertRaises(KeyboardInterrupt):
            self.apply(self.plan()["digest"])
        self.assertTrue(list((self.live / "2011/news").glob(".publish-*")))
        self.assertEqual(self.run_tool("rollback", self.backup, self.live), (0, ""))
        self.assertEqual(tree(self.live), before)
        self.assertFalse((self.live / "2011").exists())

    @staticmethod
    def kill_at(name):
        replace = os.replace

        def killed(source, target, **folders):
            if Path(target).name == name:
                raise KeyboardInterrupt
            replace(source, target, **folders)

        return killed

    def test_apply_refuses_a_plan_that_is_out_of_date(self):
        digest = self.plan()["digest"]
        write(self.live, {"2005/HK05.html": "uploaded after the review"})
        before = tree(self.live)
        with self.assertRaisesRegex(PublishError, "plan changed"):
            self.apply(digest)
        self.assertEqual(tree(self.live), before)
        self.assertFalse(self.backup.exists())

    def test_damaged_release_is_refused(self):
        (self.release / "data/2005/HK05.html").write_text("truncated")
        with self.assertRaisesRegex(PublishError, "2005/HK05.html"):
            self.plan()

    def test_links_never_lead_outside_the_served_tree(self):
        outside = self.work / "outside"
        write(outside, {"HK05.html": "old Helen Klein"})
        shutil.rmtree(self.live / "2005")
        (self.live / "2005").symlink_to(outside)
        self.assertIn("2005/HK05.html", self.plan()["conflict"])
        self.apply()
        self.assertEqual(tree(outside), {"HK05.html": "old Helen Klein"})
        for path in ("../escape.html", "/etc/passwd", ""):
            with self.subTest(path=path), self.assertRaises(PublishError):
                publish_archive.open_file(self.live, path)

    def test_removed_page_does_not_come_back(self):
        (self.live / "2005/HK05.html").unlink()
        plan = self.plan()
        self.assertIn("2005/HK05.html", plan["conflict"])
        self.apply()
        self.assertFalse((self.live / "2005/HK05.html").exists())

    def test_backup_must_be_new_and_outside_the_tree(self):
        self.backup.mkdir()
        with self.assertRaisesRegex(PublishError, "new directory"):
            self.apply()
        self.backup = self.live / "backup"
        with self.assertRaisesRegex(PublishError, "outside"):
            self.apply()

    def test_plan_refuses_a_release_inside_the_served_tree(self):
        with self.assertRaisesRegex(PublishError, "release must be outside"):
            publish_archive.make_plan(self.live / "release", self.live, [self.baseline])

    def test_cli_paths_resolve_relative_paths_and_reject_parent_traversal(self):
        current = Path.cwd()
        try:
            os.chdir(self.work)
            self.assertEqual(
                publish_archive.cli_path("legacy-data", "served tree", "directory"), self.live.resolve())
            self.assertEqual(publish_archive.cli_live_root("legacy-data"), self.live.resolve())
            code, _ = self.run_tool("plan", "release", "legacy-data", "--baseline", "baseline.json")
            self.assertEqual(code, 0)
        finally:
            os.chdir(current)
        other = self.work / "another"
        (other / "legacy-data").mkdir(parents=True)
        with self.assertRaisesRegex(PublishError, "deployment checkout"):
            publish_archive.cli_live_root(other / "legacy-data")
        with self.assertRaisesRegex(PublishError, "parent-directory traversal"):
            publish_archive.cli_path("legacy-data/../release", "release directory", "directory")

    def test_cli_paths_reject_symbolic_link_roots_and_missing_output_parents(self):
        alias = self.work / "live-alias"
        alias.symlink_to(self.live, target_is_directory=True)
        with self.assertRaisesRegex(PublishError, "symbolic link"):
            publish_archive.cli_path(alias, "served tree", "directory")
        with self.assertRaisesRegex(PublishError, "not accessible"):
            publish_archive.cli_path(self.work / "missing" / "baseline.json", "baseline", "file")

    def test_release_runs_without_the_repository(self):
        result = subprocess.run(
            [sys.executable, "-I", self.release / "publish_archive.py", "plan", self.release, self.live,
             "--baseline", self.baseline], cwd="/", capture_output=True, text=True, check=True)
        self.assertIn("update    1", result.stdout)


if __name__ == "__main__":
    unittest.main()
