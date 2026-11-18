"""Claims remain traceable when bodies, titles, anchors or replies change."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from archive import Archive
from ledger import SourceIndex


def claim_for(archive,item):
    archive.put(item)
    row=archive.db.execute('SELECT * FROM objects WHERE key=?',(item['key'],)).fetchone()
    return {'claim_id':'fixture-claim','source_key':item['key'],'source_url':item['url'],
            'source_author':item.get('author'),'evidence_quote':item.get('body') or item['title'],
            'source_body_sha256':row['body_hash'],'source_object_sha256':row['object_hash'],
            'source_title_sha256':hashlib.sha256(item.get('title','').encode()).hexdigest()}


class LedgerEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.archive=Archive(self.root)
        self.item={'key':'review_comment:1','kind':'review_comment','pr':1,'author':'reviewer',
            'body':'Use engine transactions.','url':'https://github.com/sourcenetwork/defradb.rs/pull/1#discussion_r1'}
        self.claim=claim_for(self.archive,self.item)

    def tearDown(self):self.archive.db.close();self.tmp.cleanup()

    def test_body_edit_is_stale_but_original_evidence_is_preserved(self):
        self.archive.put({**self.item,'body':'Previous advice is retracted.'})
        result=SourceIndex(self.root).validate(self.claim)
        self.assertEqual(result['source_state'],'changed')
        self.assertEqual(result['problems'],[])

    def test_inactive_source_is_not_presented_as_current(self):
        self.archive.deactivate(self.item['key'],reason='Confirmed deleted')
        self.assertEqual(SourceIndex(self.root).state(self.claim)['state'],'inactive')

    def test_moved_anchor_requires_context_review_even_with_same_body(self):
        self.archive.put({**self.item,'path':'other.rs','commit_id':'new-head'})
        result=SourceIndex(self.root).state(self.claim)
        self.assertEqual(result['state'],'changed')
        self.assertIn('metadata',result['reason'])

    def test_title_quote_cannot_survive_an_unrelated_title_change(self):
        item={'key':'pr:7','kind':'pr','pr':7,'author':'author','body':'',
              'title':'fix: Preserve transaction ordering','url':'https://github.com/sourcenetwork/defradb.rs/pull/7'}
        claim=claim_for(self.archive,item)
        self.archive.put({**item,'title':'docs: Explain a different topic'})
        result=SourceIndex(self.root).validate(claim)
        self.assertEqual(result['source_state'],'changed')
        self.assertEqual(result['problems'],[])

    def test_edited_supporting_reply_invalidates_claim_context(self):
        other={**self.item,'key':'review_comment:2','body':'I accept this proposal.'}
        self.archive.put(other)
        row=self.archive.db.execute('SELECT object_hash FROM objects WHERE key=?',(other['key'],)).fetchone()
        self.claim['related_source_versions']={other['key']:{'object_sha256':row['object_hash']}}
        self.archive.put({**other,'body':'I no longer accept this proposal.'})
        result=SourceIndex(self.root).state(self.claim)
        self.assertEqual(result['state'],'changed')
        self.assertEqual(result['related_key'],other['key'])

    def test_missing_archive_is_unverified_without_creating_a_database(self):
        other=self.root/'not-present'
        self.assertEqual(SourceIndex(other).state(self.claim)['state'],'unverified')
        self.assertFalse(other.exists())

    def test_export_import_preserves_object_hash_and_inferred_repository(self):
        path=self.root/'export.jsonl';path.write_text(json.dumps(self.item)+'\n')
        destination=Archive(self.root/'imported')
        destination.import_jsonl(path,source='neutral source export')
        self.assertEqual(SourceIndex(destination.root).state(self.claim)['state'],'current')
        self.assertEqual(destination.db.execute('SELECT repository FROM objects').fetchone()[0],'sourcenetwork/defradb.rs')
        self.assertEqual(destination.objects()[0],self.item)
        destination.db.close()

    def test_import_does_not_guess_repository_when_neither_repo_nor_url_is_supplied(self):
        path=self.root/'unscoped.jsonl';item={k:v for k,v in self.item.items() if k!='url'}
        path.write_text(json.dumps(item)+'\n')
        with self.assertRaises(ValueError):self.archive.import_jsonl(path)


if __name__=='__main__':unittest.main()
