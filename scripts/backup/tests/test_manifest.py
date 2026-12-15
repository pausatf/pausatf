"""Exercise embedded manifest generation without production hosts or credentials."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def embedded_python(script):
    return (ROOT / script).read_text().split("python3 - <<'PY'\n", 1)[1].split('\nPY\n', 1)[0]


class ManifestTests(unittest.TestCase):
    def test_exact_invocation_artifacts_survive_slow_image_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            database = work / 'prod-db-20261215T010000Z.sql.gz.age'
            legacy = work / 'prod-legacy-20261215T010000Z.tar.gz.age'
            database.write_bytes(b'encrypted database fixture')
            legacy.write_bytes(b'encrypted legacy fixture')
            for p in (database, legacy):
                os.utime(p, (1, 1))  # Much older than the removed one-hour cutoff.
            (work / 'prod-db-unrelated.sql.gz.age').write_bytes(b'newer unrelated run')
            receipt = work / 'database-receipt.json'
            env = dict(os.environ, DB_OUT=str(database), LEGACY_OUT=str(legacy),
                       DEST='s3://fixture/prod', BACKUP_RECEIPT=str(receipt))
            subprocess.run([sys.executable, '-c', embedded_python('pausatf-db-backup.sh')],
                           env=env, check=True)
            expected = json.loads(receipt.read_text())
            self.assertEqual(expected['database']['uri'], 's3://fixture/prod/' + database.name)
            self.assertEqual(expected['database']['sha256'], hashlib.sha256(database.read_bytes()).hexdigest())
            set_artifacts = ('deployment.tar.gz.age', 'host-config.tar.gz.age', 'media-inventory.json')
            for name in set_artifacts:
                (work / name).write_bytes(b'encrypted fixture')
            (work / 'media-inventory.json').write_text(json.dumps({
                'objects': 1, 'inventory': {'fixture.jpg': {'destination_version': 'v1'}}
            }))
            destination = 's3://pausatf/backups/recovery'
            (work / 'images.txt').write_text(''.join(
                f'{container} sha256:{digest} {destination}/images/0123456789abcdef/image-{digest}.tar.gz.age\n'
                for container, digest in [('pausatf-wordpress', 'a' * 64), ('pausatf-mail', 'b' * 64)]
            ))
            env.update(work=directory, stamp='20261215T022000Z', DEST=destination)
            subprocess.run([sys.executable, '-c', embedded_python('pausatf-recovery-backup.sh')],
                           env=env, check=True)
            manifest = json.loads((work / 'manifest.json').read_text())
            for kind in ('database', 'legacy'):
                self.assertEqual(manifest['artifacts'][kind], expected[kind])
            self.assertEqual(set(manifest['artifacts']), {'database', 'legacy', *set_artifacts})

            # Simulate a download under the artifact keys used by the offline verifier.
            database.rename(work / 'database')
            legacy.rename(work / 'legacy')
            subprocess.run([sys.executable, '-O', str(ROOT.parent / 'check_recovery_set.py'), directory],
                           check=True, capture_output=True)

    def test_incomplete_database_receipt_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'database-receipt.json').write_text('{"database": {}}')
            result = subprocess.run([sys.executable, '-c', embedded_python('pausatf-recovery-backup.sh')],
                                    env=dict(os.environ, work=directory), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(directory) / 'manifest.json').exists())


if __name__ == '__main__':
    unittest.main()
