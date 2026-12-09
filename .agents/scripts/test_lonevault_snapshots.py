"""Regression tests for managed pass-store mutations, using synthetic files only."""
from datetime import date, datetime, timedelta
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import lonevault
from lonevault_snapshots import SnapshotError, retained, STAMP


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        patcher = patch.object(lonevault, 'ROOT', self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = self.root / 'store'
        self.store.mkdir()
        self.entry = self.store / 'example.gpg'

    def versions(self):
        result = []
        for path in sorted((self.root / 'snapshots').glob('*/store.tar')):
            with tarfile.open(path) as archive:
                name = 'store/example.gpg'
                result.append(archive.extractfile(name).read() if name in archive.getnames() else None)
        return result

    def initialize(self):
        with lonevault.visit('add', 'Initialize fixture'):
            (self.store / '.gpg-id').write_text('test-recipient')

    def test_lifecycle_and_repair_after_corrupt_snapshot(self):
        self.initialize()
        with lonevault.visit('add', 'Create fixture entry'):
            self.entry.write_bytes(b'old')
        with lonevault.visit('modify', 'Change fixture entry'):
            self.entry.write_bytes(b'new')
        for action in ['read', 'modify', 'snapshot']:
            with lonevault.visit(action, 'Exercise unchanged store'):
                pass
        self.assertEqual(self.versions(), [None, b'old', b'new'])
        last = max((self.root / 'snapshots').iterdir())
        (last / 'store.tar').write_bytes(b'damaged')
        with lonevault.visit('delete', 'Remove fixture entry'):
            self.entry.unlink()
        self.assertEqual(len(list((self.root / 'snapshots').iterdir())), 5)
        newest = max((self.root / 'snapshots').iterdir())
        with tarfile.open(newest / 'store.tar') as archive:
            self.assertNotIn('store/example.gpg', archive.getnames())

    def test_unexpected_content_and_overlapping_writers(self):
        self.initialize()
        self.entry.symlink_to(self.root / 'visit.log')
        with self.assertRaisesRegex(SnapshotError, 'before the write'):
            with lonevault.visit('modify', 'Check unsafe store'):
                self.fail('The write ran after a failed snapshot')
        self.entry.unlink()
        with lonevault.visit('modify', 'Hold writer lock'):
            with self.assertRaisesRegex(SnapshotError, 'active'):
                with lonevault.visit('modify', 'Try second writer'):
                    self.fail('The second writer acquired the lock')

    def test_backup_and_crash_leftovers(self):
        self.initialize()
        base = self.root / 'snapshots'
        abandoned = base / '.writing-abc12345'
        abandoned.mkdir()
        (abandoned / 'store.tar').touch()
        with lonevault.visit('backup', 'Hold external copy stable'):
            with self.assertRaisesRegex(SnapshotError, 'active'):
                with lonevault.visit('delete', 'Another writer'):
                    self.fail('Snapshot could be pruned during copy')
        with lonevault.visit('snapshot', 'Clean interrupted snapshot'):
            pass
        self.assertFalse(abandoned.exists())

    def test_failure_after_write_preserves_previous_version(self):
        self.initialize()
        with self.assertRaisesRegex(SnapshotError, 'Write completed'):
            with lonevault.visit('modify', 'Exercise failed post-write snapshot'):
                self.entry.write_bytes(b'changed')
                (self.store / 'unexpected.txt').touch()
        self.assertEqual(self.versions(), [None])
        self.assertEqual(self.entry.read_bytes(), b'changed')
        (self.store / 'unexpected.txt').unlink()
        with lonevault.visit('snapshot', 'Retry snapshot without repeating write'):
            pass
        self.assertEqual(self.versions(), [None, b'changed'])

    def test_calendar_retention_across_year(self):
        today = date(2026, 3, 2)
        stamps = [(datetime(2025, 10, 1) + timedelta(days=i)).strftime(STAMP) for i in range(153)]
        kept = retained(stamps, today)
        self.assertTrue(set(stamps[-7:]) <= kept)
        for day in ['20251231', '20260131', '20260208', '20260215', '20260222', '20260228']:
            self.assertIn(day + 'T000000.000000Z', kept)
        self.assertNotIn('20251130T000000.000000Z', kept)
        self.assertLessEqual(len(kept), 21)
        # Keep a daily version even when many writes occurred today.
        extra = [today.strftime('%Y%m%d') + f'T0000{i:02d}.000000Z' for i in range(1, 11)]
        self.assertIn('20260226T000000.000000Z', retained(stamps + extra, today))


if __name__ == '__main__':
    unittest.main()
