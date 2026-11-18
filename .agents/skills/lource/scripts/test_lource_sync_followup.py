"""Offline regressions for refresh races, scope and bounded transport recovery."""
import copy
import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from archive import Archive
from github_read import GitHub, ReadError
import sync
from test_lource_regressions import Scenario, comment, run_sync


class TransportRecovery(unittest.TestCase):
    def test_only_a_404_is_accepted_as_confirmed_absence(self):
        class Opener:
            code=404
            def open(self,*args,**kwargs):
                raise urllib.error.HTTPError('https://api.github.com/x',self.code,'fixture',{},None)
        opener=Opener();client=GitHub(token='fixture',opener=opener,sleep=lambda _:None)
        self.assertIsNone(client.get_if_exists('/x'))
        opener.code=403
        with self.assertRaises(ReadError):client.get_if_exists('/x')

    def test_retry_after_is_honored_and_long_delay_is_not_retried_early(self):
        class Response(io.BytesIO):
            headers={}
        errors=[urllib.error.HTTPError('https://api.github.com/x',429,'retry',{'Retry-After':'3'},None),Response(b'[]')]
        class Opener:
            def open(self,*args,**kwargs):
                result=errors.pop(0)
                if isinstance(result,Exception):raise result
                return result
        waits=[];client=GitHub(token='fixture',opener=Opener(),sleep=waits.append)
        self.assertEqual(client.request('/x'),[])
        self.assertEqual(waits,[3])
        errors.append(urllib.error.HTTPError('https://api.github.com/x',429,'retry',{'Retry-After':'120'},None))
        with self.assertRaises(ReadError) as caught:client.request('/x')
        self.assertEqual(caught.exception.retry_after,120)
        self.assertEqual(waits,[3])

    def test_truncated_response_is_retried_and_eventually_reported(self):
        class Broken(io.BytesIO):
            headers={}
            def read(self,*args):raise http.client.IncompleteRead(b'{',2)
        class Opener:
            calls=0
            def open(self,*args,**kwargs):self.calls+=1;return Broken()
        opener=Opener();client=GitHub(token='fixture',opener=opener,sleep=lambda _:None)
        with self.assertRaises(ReadError):client.request('/x')
        self.assertEqual(opener.calls,3)

    def test_nested_request_does_not_erase_the_outer_pagination_link(self):
        client=GitHub(token='fixture');calls=[]
        def request(path,query=None):
            calls.append(path);client.last_headers={}
            if path.startswith('/items'):
                client.last_headers={'Link':'<https://api.github.com/items?page=2>; rel="next"'}
                return [{'id':1}]
            if 'page=2' in path:return [{'id':2}]
            return {}
        client.request=request;ids=[]
        for item in client.pages('/items'):
            ids.append(item['id']);client.request('/nested')
        self.assertEqual(ids,[1,2])


class IncrementalRefresh(unittest.TestCase):
    def test_selected_issue_context_is_updated_without_becoming_a_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);Archive(root).set('context_issues',[1596])
            scenario=Scenario();context=comment(5436398867,'Issue-only context.',pr=1596)
            scenario.issue.append(context);original=scenario.client
            def client(token=None):
                instance=original(token);pages=instance.pages
                def listing(path):
                    if '/issues/1596/comments' in path:
                        yield from [copy.deepcopy(r) for r in scenario.issue if r['issue_url'].endswith('/1596')]
                    elif '/issues/1/comments' in path:
                        yield from [copy.deepcopy(r) for r in scenario.issue if r['issue_url'].endswith('/1')]
                    else:yield from pages(path)
                instance.pages=listing;return instance
            scenario.client=client
            self.assertEqual(run_sync(root,scenario,'--full')[0],0)
            context['body']='Edited issue-only context.'
            status,archive,report=run_sync(root,scenario,'--rolling-prs','1')
            self.assertEqual(status,0)
            item=next(r for r in archive.objects() if r['key']=='issue_comment:5436398867')
            self.assertIsNone(item['pr']);self.assertEqual(item['issue_number'],1596)
            self.assertEqual(item['body'],'Edited issue-only context.')

    def test_incremental_deletion_is_reconciled_and_durable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scenario=Scenario()
            self.assertEqual(run_sync(root,scenario,'--full')[0],0)
            scenario.issue=[];scenario.expected=(0,1)
            status,archive,report=run_sync(root,scenario,'--rolling-prs','1')
            self.assertEqual(status,0)
            self.assertIn('issue_comment:2001',report['removed_keys'])
            self.assertFalse(archive.db.execute("SELECT active FROM objects WHERE key='issue_comment:2001'").fetchone()[0])
            self.assertTrue(archive.db.execute("SELECT 1 FROM change_events WHERE key='issue_comment:2001' AND kind='tombstone'").fetchone())

    def test_comment_arriving_after_detail_fetch_is_reconciled(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenario=Scenario();original=scenario.client;inserted=[]
            def client(token=None):
                instance=original(token);pages=instance.pages
                def listing(path):
                    if 'issues/comments?since=' in path and not inserted:
                        scenario.issue.append(comment(2003,'Arrived while scanning.'))
                        scenario.expected=(2,1);inserted.append(True)
                    yield from pages(path)
                instance.pages=listing;return instance
            scenario.client=client
            status,archive,report=run_sync(Path(tmp),scenario,'--full')
            self.assertEqual(status,0)
            self.assertEqual(report['count_mismatches'],[])
            self.assertIn('issue_comment:2003',{r['key'] for r in archive.objects()})
            self.assertEqual(archive.setting('review_checks')['1']['expected']['comments'],2)

    def test_missing_listing_item_is_not_deleted_when_direct_get_finds_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scenario=Scenario();run_sync(root,scenario,'--full')
            original=scenario.client
            def client(token=None):
                instance=original(token);pages=instance.pages
                def listing(path):
                    if 'issues/comments' in path and '/issues/1/' not in path:return
                    yield from pages(path)
                instance.pages=listing;return instance
            scenario.client=client
            status,archive,report=run_sync(root,scenario,'--full')
            self.assertEqual(status,0)
            self.assertIn('issue_comment:2001',{r['key'] for r in archive.objects()})
            self.assertNotIn('issue_comment:2001',report.get('removed_keys',[]))

    def test_other_repository_is_not_reconciled_as_this_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=Archive(root)
            archive.put({'key':'issue_comment:9991','kind':'issue_comment','repository':'other/project',
                         'pr':1,'body':'Foreign evidence.','url':'https://github.com/other/project/pull/1#issuecomment-9991'})
            status,archive,report=run_sync(root,Scenario(),'--full')
            self.assertEqual(status,0)
            self.assertIn('issue_comment:9991',{r['key'] for r in archive.objects()})

    def test_full_scan_can_resume_after_git_failure_without_refetching_closed_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scenario=Scenario()
            self.assertEqual(run_sync(root,scenario,'--full',git_error=True)[0],1)
            scenario.fail_review=True
            status,archive,report=run_sync(root,scenario,'--resume','--rolling-prs','0')
            self.assertEqual(status,0)
            self.assertIsNone(archive.setting('full_scan'))

    def test_earlier_failed_run_edits_stay_queued_after_a_clean_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scenario=Scenario();run_sync(root,scenario,'--full')
            scenario.issue[0]['body']='Changed during a failed attempt.';scenario.fail_review=True
            self.assertEqual(run_sync(root,scenario,'--full')[0],1)
            scenario.fail_review=False
            status,archive,_=run_sync(root,scenario,'--full')
            self.assertEqual(status,0)
            self.assertTrue(archive.db.execute("SELECT 1 FROM change_events WHERE key='issue_comment:2001' AND kind='body' AND acknowledged_at IS NULL").fetchone())


class GitReferenceInventory(unittest.TestCase):
    def test_unreachable_commit_is_preserved_but_no_longer_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);mirror=root/'mirror.git'
            subprocess.run(['git','init','--bare','--quiet',str(mirror)],check=True)
            subprocess.run(['git','--git-dir',str(mirror),'remote','add','origin',
                            'https://github.com/sourcenetwork/defradb.rs.git'],check=True)
            env={**os.environ,'GIT_AUTHOR_NAME':'Fixture','GIT_AUTHOR_EMAIL':'fixture@example.invalid',
                 'GIT_COMMITTER_NAME':'Fixture','GIT_COMMITTER_EMAIL':'fixture@example.invalid'}
            def git(*args,input=None):
                return subprocess.run(['git','--git-dir',str(mirror),*args],input=input,
                    text=True,capture_output=True,check=True,env=env).stdout.strip()
            tree=git('mktree',input='')
            first=git('commit-tree',tree,'-m','First fixture message')
            second=git('commit-tree',tree,'-m','Replacement fixture message')
            git('update-ref','refs/heads/main',first)
            archive=Archive(root/'data');real_run=subprocess.run
            def run(command,**kwargs):
                if 'fetch' in command:return subprocess.CompletedProcess(command,0)
                return real_run(command,**kwargs)
            with patch.object(sync.subprocess,'run',side_effect=run):
                self.assertEqual(sync.import_git(archive,mirror),1)
                git('update-ref','refs/heads/main',second)
                self.assertEqual(sync.import_git(archive,mirror),1)
            self.assertEqual({r['key'] for r in archive.objects('commit')},{'commit:'+second})
            self.assertEqual(archive.db.execute('SELECT count(*) FROM versions WHERE key=?',('commit:'+first,)).fetchone()[0],1)
            self.assertEqual(archive.setting('git_reference_inventory')['refs']['refs/heads/main'],second)


if __name__=='__main__':unittest.main()
