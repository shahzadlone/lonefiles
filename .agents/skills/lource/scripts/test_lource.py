#!/usr/bin/env python3
"""Behavioral checks for evidence integrity, read-only access and standup facts."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from archive import Archive
from github_read import GitHub, ReadError
from standup_activity import last_standup, load_import, collect
from sync import check_counts

class EvidenceIntegrity(unittest.TestCase):
    def test_edited_comment_preserves_original_and_invalidates_old_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive=Archive(Path(tmp));key='review_comment:7'
            old={'key':key,'kind':'review_comment','pr':2,'author':'reviewer','body':'Use the engine transaction.'}
            archive.put(old)
            receipt=Path(tmp)/'receipt.json'
            receipt.write_text(json.dumps({'records':[{'key':key,'body_sha256':hashlib.sha256(old['body'].encode()).hexdigest(),'disposition':'interpreted'}]}))
            self.assertEqual(archive.receipt(receipt),1)
            archive.put({**old,'body':'Use the engine transaction, with validated scans.'})
            self.assertEqual(archive.status()['analyzed_current_bodies'],0)
            self.assertEqual(archive.db.execute('SELECT count(*) FROM versions').fetchone()[0],2)
            with self.assertRaises(ValueError):archive.receipt(receipt)

    def test_old_pr_new_comment_is_counted_and_mismatch_stays_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive=Archive(Path(tmp))
            archive.put({'key':'issue_comment:9','kind':'issue_comment','pr':1,'body':'New advice on an old PR.'})
            checks={'1':{'expected':{'comments':1,'review_comments':1}}}
            self.assertEqual(check_counts(archive,checks,{1}),[{'pr':1,'kind':'review_comment','expected':1,'actual':0}])
            archive.put({'key':'review_comment:10','kind':'review_comment','pr':1,'body':'Inline advice.'})
            self.assertEqual(check_counts(archive,checks,{1}),[])

class ReadOnlyClient(unittest.TestCase):
    def test_mutation_and_foreign_pagination_host_are_rejected_before_network(self):
        client=GitHub(token='test-only')
        with patch('urllib.request.urlopen') as request:
            with self.assertRaises(ReadError):client.request('https://example.com/steal')
            with self.assertRaises(ReadError):client.graphql('mutation { unsafe }')
            request.assert_not_called()

    def test_all_pages_are_returned(self):
        client=GitHub(token='test-only');calls=[]
        def request(path,query=None):
            calls.append(path)
            client.last_headers={'Link':'<https://api.github.com/repos/o/r/comments?page=2>; rel="next"'} if len(calls)==1 else {}
            return [{'id':len(calls)}]
        client.request=request
        self.assertEqual(list(client.pages('/repos/o/r/comments')),[{'id':1},{'id':2}])

class StandupFacts(unittest.TestCase):
    def test_previous_standup_is_strictly_before_today(self):
        self.assertEqual(last_standup(dt.date(2026,10,29)),dt.date(2026,10,26))
        self.assertEqual(last_standup(dt.date(2026,11,2)),dt.date(2026,10,29))
        self.assertEqual(last_standup(dt.date(2026,10,30)),dt.date(2026,10,29))

    def test_any_provider_import_needs_no_github_or_agent_specific_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'work.json'
            original={'schema_version':1,'principal':{'display_name':'Shahzad Lone'},
                'window':{'since':'2026-10-26'},'records':[{'id':'journal:1','provider':'some-other-ai','kind':'manual','summary':'Investigated replication'}]}
            path.write_text(json.dumps(original))
            with patch('github_read.gh_token',side_effect=AssertionError('No authentication should run')):
                self.assertEqual(load_import(path)['records'][0]['provider'],'some-other-ai')

    def test_recent_review_is_found_after_thirty_other_reviews_and_utc_boundary_is_filtered(self):
        zone=ZoneInfo('America/Toronto')
        since=dt.datetime(2026,10,26,tzinfo=zone);until=dt.datetime(2026,10,30,tzinfo=zone)
        node={'number':7,'title':'fix: Keep the exact title','url':'https://github.com/sourcenetwork/r/pull/7',
              'repository':{'nameWithOwner':'sourcenetwork/r'},'state':'OPEN','isDraft':False,
              'createdAt':'2026-10-01T12:00:00Z','updatedAt':'2026-10-28T12:00:00Z','mergedAt':None,'closedAt':None}
        class Fake:
            def pages(self,path):
                return [{'user':{'login':'other'},'submitted_at':'2026-10-28T12:00:00Z','state':'COMMENTED','html_url':'x'}]*35+[
                    {'user':{'login':'me'},'submitted_at':'2026-10-26T03:59:59Z','state':'APPROVED','html_url':'old'},
                    {'user':{'login':'me'},'submitted_at':'2026-10-26T04:00:00Z','state':'APPROVED','html_url':'current'}]
        def search(client,text):return [node] if 'reviewed-by:' in text or 'author:me updated:' in text else []
        with patch('standup_activity.search',side_effect=search):records=collect(Fake(),'me',since,until,['sourcenetwork'])
        review=next(r for r in records if r['state']=='reviewed')
        self.assertEqual(review['evidence_urls'],['current'])
        self.assertTrue(next(r for r in records if r['kind']=='pr')['requires_confirmation'])

if __name__=='__main__':unittest.main()
