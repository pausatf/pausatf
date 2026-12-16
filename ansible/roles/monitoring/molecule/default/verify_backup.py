"""Exercise the deployed monitoring script on the disposable Molecule host."""

import fcntl
import gzip
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path("/var/backups/molecule wordpress")
SITE = Path("/var/www/html")
LEGACY = Path("/var/www/molecule-legacy")
SCRIPT = "/usr/local/sbin/backup-wordpress.sh"


def sql(statement):
    return subprocess.check_output(
        ["mariadb", "--protocol=socket", "--batch", "--skip-column-names", "-e", statement],
        text=True,
    ).strip()


class BackupTest(unittest.TestCase):
    def backup(self, success, **env):
        result = subprocess.run([SCRIPT], env={**os.environ, **env}, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertEqual(list(ROOT.glob(".wordpress-*")), [])

    def test_recovery(self):
        script = Path(SCRIPT).read_text()
        self.assertTrue(str(ROOT) in script and "molecule_source" in script)
        ROOT.mkdir(parents=True, exist_ok=True)
        sql("CREATE DATABASE molecule_source; CREATE DATABASE molecule_restore")
        sql("CREATE TABLE molecule_source.posts (title VARCHAR(64)); "
            "INSERT INTO molecule_source.posts VALUES ('Restored post')")
        for file in ("uploads/photo.txt", "cache/page", "uploads/cache/image"):
            path = SITE / "wp-content" / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(file)

        # Both retention policies must wait for a successful run.
        old = ROOT / "pausatf-main-db-20200101-000000.sql.gz"
        unrelated = ROOT / "unrelated.sql.gz"
        for path in (old, unrelated):
            path.write_text("untouched")
            os.utime(path, (1, 1))
        recent = ROOT / "pausatf-main-db-20200102-000000.sql.gz"
        recent.write_text("previous")
        older = ROOT / "pausatf-main-db-20200101-010000.sql.gz"
        older.write_text("earlier")
        os.utime(older, (recent.stat().st_mtime - 60,) * 2)
        before = set(ROOT.iterdir())

        # The last archive fails after the database and WordPress files are staged.
        self.assertFalse(LEGACY.exists())
        self.backup(False)
        LEGACY.mkdir()
        (LEGACY / "results.html").write_text("Race results")
        with tempfile.TemporaryDirectory() as temp:
            stub = Path(temp) / "mysqldump"
            for body in ("exit 0", "echo 'CREATE TABLE partial'; exit 1"):
                stub.write_text("#!/bin/bash\n" + body + "\n")
                stub.chmod(0o700)
                self.backup(False, PATH=temp + ":" + os.environ["PATH"])
        # The first link succeeds before a same-second collision on the dump.
        with tempfile.TemporaryDirectory() as temp:
            clock = Path(temp) / "date"
            clock.write_text("#!/bin/bash\necho 20200102-000000\n")
            clock.chmod(0o700)
            self.backup(False, PATH=temp + ":" + os.environ["PATH"])
        lock = os.open(ROOT, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.backup(False)
        finally:
            os.close(lock)
        self.assertEqual(set(ROOT.iterdir()), before)
        self.assertEqual(old.read_text(), "untouched")

        self.backup(True)
        self.assertFalse(old.exists())
        self.assertFalse(older.exists())
        self.assertEqual(recent.read_text(), "previous")
        self.assertEqual(unrelated.read_text(), "untouched")
        created = set(ROOT.iterdir()) - before
        self.assertEqual(len(created), 3)
        dump, = (file for file in created if file.name.endswith(".sql.gz"))
        stamp = dump.name.removeprefix("pausatf-main-db-").removesuffix(".sql.gz")
        self.assertRegex(stamp, r"^\d{8}-\d{6}$")
        for file in created:
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        subprocess.run(["mariadb", "--protocol=socket", "molecule_restore"],
                       input=gzip.decompress(dump.read_bytes()), check=True)
        self.assertEqual(sql("SELECT title FROM molecule_restore.posts"), "Restored post")
        with tempfile.TemporaryDirectory() as temp:
            for name in ("pausatf-main", "legacy-data"):
                archive = ROOT / f"{name}-files-{stamp}.tar.gz"
                subprocess.run(["tar", "-xzf", archive, "-C", temp], check=True)
            content = Path(temp) / "html/wp-content"
            self.assertEqual((content / "uploads/photo.txt").read_text(), "uploads/photo.txt")
            self.assertFalse((content / "cache").exists())
            self.assertFalse((content / "uploads/cache").exists())
            self.assertEqual((Path(temp) / "molecule-legacy/results.html").read_text(), "Race results")


if __name__ == "__main__":
    unittest.main()
