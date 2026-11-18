#!/usr/bin/env python3
"""Offline archive regressions for L1/L4/L5/L14/L15. All databases are temporary."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from archive import Archive, DEFAULT_REPOSITORY, digest, now


def item(number=1, body='Read the transaction.', **extra):
    return {'key': 'review_comment:' + str(number), 'kind': 'review_comment', 'pr': 2,
            'author': 'reviewer', 'bot': False, 'body': body,
            'url': 'https://github.com/sourcenetwork/defradb.rs/pull/2#discussion_r' + str(number), **extra}


class ArchiveFollowup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='lource-archive-followup-')
        self.root = Path(self.tmp.name)
        self.archive = Archive(self.root/'archive')
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.archive.db.close)

    def receipt(self, records):
        path = self.root/'receipt.json'
        path.write_text(json.dumps({'records': records}, ensure_ascii=True))
        return self.archive.receipt(path)

    def body_receipt(self, obj, disposition='interpreted', **extra):
        return {'key': obj['key'], 'body_sha256': hashlib.sha256(obj['body'].encode()).hexdigest(),
                'disposition': disposition, **extra}

    def test_live_status_invalidates_stored_complete_checkpoint_on_edit(self):
        a = self.archive; old = item(); a.put(old)
        self.receipt([self.body_receipt(old)])
        self.assertTrue(a.status()['interpretation_current'])
        checkpoint = {'generated_at': now(), 'archive_revision': a.status()['archive_revision'], 'complete': True}
        a.set('interpretation_checkpoint', checkpoint)
        self.assertFalse(a.status()['interpretation_checkpoint_stale'])
        a.put({**old, 'body': 'Retracted: use the other transaction.'})
        status = a.status()
        self.assertFalse(status['interpretation_current'])
        self.assertTrue(status['interpretation_checkpoint_stale'])
        self.assertFalse(status['interpretation_checkpoint']['complete'])
        self.assertTrue(status['interpretation_checkpoint']['stored_complete'])
        self.assertEqual(a.setting('interpretation_checkpoint'), checkpoint)
        self.assertEqual(status['unaccounted_current_bodies'], 1)

    def test_timestamp_checkpoint_detects_analysis_changes(self):
        a = self.archive; obj = item(); a.put(obj)
        a.set('interpretation_checkpoint', {'generated_at': '2000-01-01T00:00:00Z', 'complete': True})
        self.assertTrue(a.status()['interpretation_checkpoint_stale'])
        before = a.status()['archive_revision']
        with a.db:
            a.db.execute('INSERT INTO analyses VALUES (?,?,?,?)',
                         (obj['key'], hashlib.sha256(obj['body'].encode()).hexdigest(), 'interpreted', 'legacy.json'))
        self.assertGreater(a.status()['archive_revision'], before)

    def test_identical_put_is_noop_and_body_reversion_keeps_chronology(self):
        a = self.archive; old = item(); a.put(old)
        revision = a.status()['archive_revision']
        observed = a.db.execute('SELECT observed_at FROM objects').fetchone()[0]
        self.assertFalse(a.put(dict(old)))
        self.assertEqual(a.status()['archive_revision'], revision)
        self.assertEqual(a.db.execute('SELECT observed_at FROM objects').fetchone()[0], observed)
        a.put({**old, 'body': 'Changed advice.'}); a.put(old)
        history = a.versions(old['key'])
        self.assertEqual(len(history['versions']), 2)
        self.assertEqual([e['kind'] for e in history['events']], ['created', 'body', 'body'])
        self.assertEqual(history['events'][0]['object_hash'], history['events'][2]['object_hash'])
        self.assertNotEqual(history['events'][0]['id'], history['events'][2]['id'])

    def test_metadata_needs_context_review_and_matching_object_hash(self):
        a = self.archive; obj = item(line=4); a.put(obj); self.receipt([self.body_receipt(obj)])
        changed = {**obj, 'line': 12, 'commit_id': 'new-head'}; a.put(changed)
        self.assertEqual(a.status()['unaccounted_current_bodies'], 0)
        self.assertFalse(a.status()['interpretation_current'])
        self.receipt([self.body_receipt(changed)])
        self.assertEqual([e['kind'] for e in a.changes()], ['metadata'])
        with self.assertRaises(ValueError):
            self.receipt([{'key': obj['key'], 'context_reviewed': True, 'object_sha256': digest(obj)}])
        self.receipt([{'key': obj['key'], 'context_reviewed': True, 'object_sha256': digest(changed)}])
        self.assertTrue(a.status()['interpretation_current'])
        self.assertEqual(a.db.execute('SELECT count(*) FROM context_receipts').fetchone()[0], 1)

    def test_tombstone_and_reactivation_are_durable_and_idempotent(self):
        a = self.archive; obj = item(); a.put(obj); self.receipt([self.body_receipt(obj)])
        self.assertTrue(a.deactivate(obj['key'], reason='confirmed 404', run_id='fixture-run'))
        self.assertFalse(a.deactivate(obj['key'], reason='confirmed 404'))
        reopened = Archive(a.root)
        try:
            self.assertEqual(reopened.changes()[0]['kind'], 'tombstone')
            self.assertEqual(reopened.changes()[0]['reason'], 'confirmed 404')
            self.assertEqual(reopened.changes()[0]['run_id'], 'fixture-run')
            self.assertFalse(reopened.status()['interpretation_current'])
        finally:
            reopened.db.close()
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(obj)])
        self.receipt([{'key': obj['key'], 'object_sha256': digest(obj), 'context_reviewed': True}])
        self.assertTrue(a.status()['interpretation_current'])
        self.assertTrue(a.put(obj))
        self.assertEqual([e['kind'] for e in a.changes()], ['reactivated'])
        self.receipt([self.body_receipt(obj)])
        self.assertFalse(a.status()['interpretation_current'])
        self.receipt([self.body_receipt(obj, context_reviewed=True, object_sha256=digest(obj))])
        self.assertTrue(a.status()['interpretation_current'])

    def test_failed_attempt_reports_cannot_erase_pending_changes(self):
        a = self.archive; obj = item(); a.put(obj); self.receipt([self.body_receipt(obj)])
        a.put({**obj, 'body': 'Advice from the interrupted run.'}, run_id='failed-run')
        a.set('last_attempt', {'error': 'fixture failure', 'changed_keys': [obj['key']]})
        a.set('last_attempt', {'changed_keys': []})
        self.assertEqual(a.pending()['bodies'][0]['key'], obj['key'])
        self.assertEqual(a.changes()[0]['run_id'], 'failed-run')

    def test_explicit_ack_is_idempotent_and_does_not_interpret_bodies(self):
        a = self.archive; a.put(item()); a.put(item(2))
        ids = [e['id'] for e in a.changes()]
        with self.assertRaises(ValueError): a.ack([ids[0], 999999], 'reviewed')
        self.assertEqual(len(a.changes()), 2)
        self.assertEqual(a.ack(ids, 'superseded context reviewed'), 2)
        self.assertEqual(a.ack(ids, 'superseded context reviewed'), 0)
        self.assertEqual(a.status()['unaccounted_current_bodies'], 2)
        self.assertFalse(a.status()['interpretation_current'])

    def test_exclusions_require_actual_bot_or_verified_structural_reason(self):
        a = self.archive; human = item(); a.put(human)
        for disposition in ('automation-excluded', 'structural-excluded'):
            with self.subTest(disposition=disposition), self.assertRaises(ValueError):
                self.receipt([self.body_receipt(human, disposition, reason='outside assigned range')])
        self.assertEqual(a.status()['accounted_current_bodies'], 0)
        bot = item(2, bot=True); a.put(bot)
        self.receipt([self.body_receipt(bot, 'automation-excluded', reason='API bot flag')])
        named = item(3, author='dependabot[bot]'); a.put(named)
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(named, 'automation-excluded')])
        commit = {'key': 'commit:'+'a'*40, 'kind': 'commit', 'body': 'Dependency update.', 'author': 'dependabot[bot]'}
        a.put(commit); self.receipt([self.body_receipt(commit, 'automation-excluded', reason='commit bot author suffix')])
        empty = item(4, ''); a.put(empty); self.receipt([self.body_receipt(empty, 'structural-excluded')])
        self.assertEqual(a.status()['accounted_current_bodies'], 3)
        self.assertEqual(a.status()['analyzed_current_bodies'], 0)

    def test_generated_merge_requires_exact_full_body_and_allowlisted_reason(self):
        a = self.archive
        obj = {'key': 'commit:'+'c'*40, 'kind': 'commit', 'author': 'Human',
               'body': 'Merge '+'a'*40+' into '+'b'*40+'\n'}
        a.put(obj)
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(obj, 'structural-excluded')])
        self.receipt([self.body_receipt(obj, 'structural-excluded', reason='generated-merge-heads-only')])
        self.assertEqual(a.status()['accounted_current_bodies'], 1)
        extra = {**obj, 'body': obj['body']+'Human advice must still be read.'}; a.put(extra)
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(extra, 'structural-excluded', reason='generated-merge-heads-only')])
        long = {**obj, 'key': 'commit:'+'d'*64, 'body': 'Merge '+'a'*64+' into '+'b'*64}
        a.put(long); self.receipt([self.body_receipt(long, 'structural-excluded', reason='generated-merge-heads-only')])
        self.assertEqual(a.status()['accounted_current_bodies'], 1)

    def test_receipt_details_keep_hash_reason_and_duplicate_proof(self):
        a = self.archive; primary = item(); duplicate = item(2); a.put(primary); a.put(duplicate)
        records = [self.body_receipt(primary), self.body_receipt(duplicate, 'duplicate-of-interpreted', duplicate_of=primary['key'], reason='exact same body')]
        self.receipt(records)
        details = a.db.execute('SELECT * FROM receipt_details WHERE key=?', (duplicate['key'],)).fetchone()
        self.assertEqual(details['receipt_sha256'], hashlib.sha256((self.root/'receipt.json').read_bytes()).hexdigest())
        self.assertEqual(details['reason'], 'exact same body')
        self.assertEqual(details['duplicate_of'], primary['key'])
        self.assertEqual(len(a.db.execute('PRAGMA table_info(analyses)').fetchall()), 4)
        a.put({**primary, 'body': 'Different current primary.'})
        self.assertEqual(a.status()['accounted_current_bodies'], 0)

    def test_duplicate_chains_preserve_verified_proof_and_reject_self(self):
        a = self.archive; objects = [item(n) for n in range(1, 4)]
        for obj in objects: a.put(obj)
        self.receipt([self.body_receipt(objects[0]), self.body_receipt(objects[1], 'duplicate-of-interpreted', duplicate_of=objects[0]['key']),
                      self.body_receipt(objects[2], 'duplicate-of-interpreted', duplicate_of=objects[1]['key'])])
        self.assertEqual(a.status()['accounted_current_bodies'], 3)
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(objects[2], 'duplicate-of-interpreted', duplicate_of=objects[2]['key'])])

    def test_invalid_receipt_is_atomic_and_context_review_keeps_body_proof(self):
        a = self.archive; first = item(); second = item(2); a.put(first); a.put(second)
        with self.assertRaises(ValueError): self.receipt([self.body_receipt(first), self.body_receipt(second, 'structural-excluded')])
        self.assertEqual(a.db.execute('SELECT count(*) FROM analyses').fetchone()[0], 0)
        obj = {'key': 'commit:'+'e'*40, 'kind': 'commit', 'body': 'Merge '+'a'*40+' into '+'b'*40}
        a.put(obj); self.receipt([self.body_receipt(obj, 'structural-excluded', reason='generated-merge-heads-only')])
        a.put({**obj, 'line': 9}); changed = {**obj, 'line': 9}
        self.receipt([{'key': obj['key'], 'object_sha256': digest(changed), 'context_reviewed': True}])
        self.assertEqual(a.status()['accounted_current_bodies'], 1)
        self.assertEqual(a.db.execute('SELECT reason FROM receipt_details WHERE key=?', (obj['key'],)).fetchone()[0], 'generated-merge-heads-only')

    def test_legacy_database_migrates_additively_and_does_not_trust_bad_exclusions(self):
        root = self.root/'legacy'; root.mkdir(); db = sqlite3.connect(root/'evidence.sqlite3')
        db.executescript('''CREATE TABLE objects (key TEXT PRIMARY KEY,kind TEXT NOT NULL,pr INTEGER,author TEXT,
          body_hash TEXT NOT NULL,object_hash TEXT NOT NULL,payload TEXT NOT NULL,observed_at TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
          CREATE TABLE analyses (key TEXT,body_hash TEXT,disposition TEXT NOT NULL,receipt TEXT NOT NULL,PRIMARY KEY(key,body_hash));''')
        obj = item(); body_hash = hashlib.sha256(obj['body'].encode()).hexdigest()
        db.execute('INSERT INTO objects VALUES (?,?,?,?,?,?,?,?,?)', (obj['key'],obj['kind'],2,'reviewer',body_hash,digest(obj),json.dumps(obj),'2026-01-01T00:00:00Z',1))
        db.execute('INSERT INTO analyses VALUES (?,?,?,?)', (obj['key'],body_hash,'structural-excluded','legacy.json')); db.commit(); db.close()
        upgraded = Archive(root)
        try:
            row = upgraded.db.execute('SELECT * FROM objects').fetchone()
            self.assertEqual(row['repository'], DEFAULT_REPOSITORY)
            self.assertEqual(row['body_text'], obj['body'])
            self.assertEqual(row['object_hash'], digest(obj))
            self.assertEqual(json.loads(row['payload']), obj)
            self.assertEqual(upgraded.status()['accounted_current_bodies'], 0)
            self.assertEqual(upgraded.status()['ignored_incomplete_legacy_receipts'], 1)
            self.assertEqual(upgraded.db.execute('SELECT count(*) FROM analyses').fetchone()[0], 1)
        finally: upgraded.db.close()

    def test_import_validates_all_records_before_writing(self):
        a = self.archive; path = self.root/'bad.jsonl'
        invalid = [item(key='comment:1'), item(kind='comment'), item(pr='2'), item(bot='false'),
                   item(body=None), item(updated_at='2026-10-29'), item(repository='other/repo'),
                   {'key': 'commit:not-a-sha', 'kind': 'commit', 'body': 'x'}]
        for bad in invalid:
            with self.subTest(bad=bad):
                path.write_text(json.dumps(item(100))+'\n'+json.dumps(bad)+'\n')
                with self.assertRaises(ValueError): a.import_jsonl(path)
                self.assertEqual(a.status()['objects'], 0)
                self.assertEqual(a.db.execute('SELECT count(*) FROM imports').fetchone()[0], 0)

    def test_import_ordinary_issue_context_is_explicit_and_does_not_relax_pr_reviews(self):
        a = self.archive; path = self.root/'issue-context.jsonl'
        context = {'key':'issue_comment:5436398867','kind':'issue_comment','pr':None,
                   'issue_number':1596,'author':'vertexclique','body':'Fixture issue advice.',
                   'url':'https://github.com/sourcenetwork/defradb.rs/issues/1596#issuecomment-5436398867'}
        path.write_text(json.dumps(context)+'\n')
        self.assertEqual(a.import_jsonl(path)['imported'], 1)
        stored = a.db.execute('SELECT pr,payload FROM objects WHERE key=?', (context['key'],)).fetchone()
        self.assertIsNone(stored['pr'])
        self.assertEqual(json.loads(stored['payload'])['issue_number'], 1596)
        bad = [{**context,'pr':1596}, {**context,'issue_number':None},
               *[{**context,'issue_number':value} for value in (0,-1,True,'1596')],
               {**context,'kind':'review_comment','key':'review_comment:5436398867'},
               {**context,'kind':'review','key':'review:5436398867'},
               {**context,'kind':'pr','key':'pr:5436398867'}]
        for record in bad:
            with self.subTest(record=record):
                path.write_text(json.dumps(record)+'\n')
                with self.assertRaises(ValueError): a.import_jsonl(path)
        self.assertEqual(a.status()['objects'], 1)

    def test_import_provenance_foreign_repository_and_checkpoint_are_distinct(self):
        a = self.archive; path = self.root/'foreign.jsonl'
        foreign = item(url='https://github.com/sourcenetwork/defradb/pull/2#discussion_r1')
        path.write_text(json.dumps(foreign)+'\n')
        a.set('checkpoint', {'fixture': 'unchanged'})
        result = a.import_jsonl(path, source='neutral-export', scope={'repository':'sourcenetwork/defradb'}, complete=True)
        self.assertEqual(result['imported'], 1)
        row = a.db.execute('SELECT repository FROM objects').fetchone()
        self.assertEqual(row['repository'], 'sourcenetwork/defradb')
        manifest = a.db.execute('SELECT * FROM imports').fetchone()
        self.assertEqual(manifest['source_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(manifest['source'], 'neutral-export')
        self.assertTrue(manifest['claimed_complete'])
        self.assertEqual(json.loads(manifest['claimed_scope']), {'repository':'sourcenetwork/defradb'})
        self.assertEqual(a.setting('checkpoint'), {'fixture':'unchanged'})
        own_keys = [r['key'] for r in a.db.execute('SELECT key FROM objects WHERE repository=?', (DEFAULT_REPOSITORY,))]
        self.assertEqual(own_keys, [])
        self.assertEqual(a.import_jsonl(path)['changed'], 0)
        self.assertEqual(a.db.execute('SELECT count(*) FROM imports').fetchone()[0], 2)

    def test_literal_decoded_search_handles_wildcards_unicode_quotes_and_newlines(self):
        a = self.archive
        text = 'read_txn literal 100% "quoted"\nnext caf\u00e9'
        a.put(item(body=text)); a.put(item(2, 'readXtxn literal 1000 values'))
        for term in ('read_txn', '100%', '"quoted"\nnext', 'caf\u00e9'):
            result = a.search(term)
            self.assertEqual(result['matched'], 1)
            self.assertEqual(result['records'][0]['key'], 'review_comment:1')
        self.assertEqual(a.search('READ_TXN')['matched'], 1)

    def test_search_reports_more_and_prior_retracted_inactive_versions(self):
        a = self.archive
        for n in range(1, 27): a.put(item(n, 'same matching text'))
        result = a.search('matching')
        self.assertEqual((result['matched'], result['shown'], result['more']), (26,20,True))
        old = item(50, 'Retracted old advice.', author='OldReviewer'); a.put(old)
        a.put({**old, 'body':'Current corrected advice.', 'author':'NewReviewer'})
        self.assertEqual(a.search('Retracted')['matched'], 0)
        prior = a.search('Retracted', author='oldreviewer', versions=True)
        self.assertEqual(prior['matched'], 1)
        self.assertFalse(prior['records'][0]['current_version'])
        a.deactivate(old['key'])
        self.assertEqual(a.search('Retracted', versions=True)['matched'], 0)
        self.assertEqual(a.search('Retracted', versions=True, include_inactive=True)['matched'], 1)

    def test_cli_coverage_is_an_explicit_dated_snapshot(self):
        a = self.archive; obj = item(); a.put(obj); self.receipt([self.body_receipt(obj)])
        output = self.root/'coverage.json'
        command = [sys.executable, str(Path(__file__).with_name('archive.py')), '--data-dir', str(a.root), 'coverage', '--output', str(output)]
        result = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
        self.assertEqual(result, json.loads(output.read_text()))
        self.assertEqual(result['snapshot_kind'], 'dated-archive-snapshot')
        self.assertTrue(result['snapshot_only']); self.assertTrue(result['complete'])
        self.assertIn('generated_at', result)
        a.put({**obj, 'body':'New unread body.'})
        self.assertFalse(a.status()['interpretation_current'])
        self.assertTrue(json.loads(output.read_text())['complete'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
