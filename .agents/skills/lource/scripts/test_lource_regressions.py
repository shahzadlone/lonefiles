#!/usr/bin/env python3
"""Offline regression cases from the independent lource forward validation.

Place beside the lource scripts, or run with PYTHONPATH=<skill-dir>/scripts.
Only temporary local fixtures are written. HTTP is in-memory and sockets blocked.
"""
import contextlib
import copy
import datetime as dt
from email.message import Message
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest
import tempfile
from unittest.mock import patch
import urllib.request
import urllib.response

from types import SimpleNamespace
import shutil
from archive import Archive
from github_read import GitHub,ReadError,ApiRedirects
import sync
import standup_activity
import work_activity

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,ensure_ascii=True)+'\n')

def fixture(name):
    path=TEST_ROOT/name
    path.mkdir(parents=True,exist_ok=True)
    return path

def blocked(*args,**kwargs):
    raise AssertionError('Live network forbidden in forward test')

# All tests share one disposable root; guards are restored after this module.
TEST_ROOT=None

def setUpModule():
    global TEST_ROOT,temporary,network_guard,git_environment
    temporary=tempfile.TemporaryDirectory(prefix='lource-regressions-')
    TEST_ROOT=Path(temporary.name)
    network_guard=patch('socket.create_connection',side_effect=blocked)
    network_guard.start()
    git_environment=patch.dict(os.environ,{'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1'})
    git_environment.start()

def tearDownModule():
    git_environment.stop()
    network_guard.stop()
    temporary.cleanup()

class JsonResponse(io.BytesIO):
    def __init__(self,value,headers=None):
        super().__init__(json.dumps(value).encode())
        self.headers=Message()
        for key,value in (headers or {}).items():self.headers[key]=value

class OfflineArchive(unittest.TestCase):
    def test_control_versioning_and_receipt_transaction(self):
        root=fixture(self._testMethodName);a=Archive(root)
        one={'key':'review_comment:1','kind':'review_comment','body':'Original.','pr':1}
        a.put(one);sha=hashlib.sha256(one['body'].encode()).hexdigest()
        receipt=root/'receipt.json';save(receipt,{'records':[{'key':one['key'],'body_sha256':sha,'disposition':'interpreted'}]})
        self.assertEqual(a.receipt(receipt),1)
        self.assertEqual(a.status()['analyzed_current_bodies'],1)
        a.put({**one,'body':'Edited.'})
        self.assertEqual(a.status()['analyzed_current_bodies'],0)
        self.assertEqual(a.db.execute('SELECT count(*) FROM versions').fetchone()[0],2)
        with self.assertRaises(ValueError):a.receipt(receipt)
        save(root/'observed.json',a.status())

    def test_defect_unread_receipt_must_not_count_as_semantic_analysis(self):
        root=fixture(self._testMethodName);a=Archive(root)
        item={'key':'review_comment:2','kind':'review_comment','body':'Not yet read.'}
        a.put(item);receipt=root/'receipt.json'
        save(receipt,{'records':[{'key':item['key'],'body_sha256':hashlib.sha256(item['body'].encode()).hexdigest(),'disposition':'unread'}]})
        with self.assertRaises(ValueError) as rejected:a.receipt(receipt)
        status=a.status();save(root/'observed.json',{'rejection':str(rejected.exception),'status':status})
        self.assertEqual(status['analyzed_current_bodies'],0)
        self.assertEqual(status['unanalyzed_current_bodies'],1)

class ArchiveUpgrade(unittest.TestCase):
    def test_existing_unread_receipt_must_not_become_completed_coverage(self):
        root=fixture(self._testMethodName)
        a=Archive(root);item={'key':'review_comment:legacy','kind':'review_comment','body':'Unread legacy body.'}
        a.put(item)
        body_hash=hashlib.sha256(item['body'].encode()).hexdigest()
        # A persisted row accepted by the prior version, not a new receipt call.
        with a.db:a.db.execute('INSERT INTO analyses VALUES (?,?,?,?)',(item['key'],body_hash,'unread','legacy-receipt.json'))
        a.db.close();a=Archive(root);status=a.status()
        save(root/'observed.json',status)
        self.assertEqual(status['analyzed_current_bodies'],0)
        self.assertEqual(status['unanalyzed_current_bodies'],1)

class OfflineHTTP(unittest.TestCase):
    def test_control_foreign_host_and_mutations_stay_off_transport(self):
        client=GitHub(token='fixture-token',opener=SimpleNamespace(open=blocked))
        with patch('urllib.request.urlopen',side_effect=blocked):
            with self.assertRaises(ReadError):client.request('https://foreign.invalid/object')
            with self.assertRaises(ReadError):client.graphql('mutation { change }')
            with self.assertRaises(ReadError):client.graphql('query { viewer { login } } mutation { change }')

    def test_defect_lowercase_link_header_must_paginate(self):
        root=fixture(self._testMethodName);calls=[];client=GitHub(token='fixture-token')
        def transport(request,timeout=45):
            calls.append(request.full_url)
            if 'page=2' in request.full_url:return JsonResponse([{'id':2}])
            return JsonResponse([{'id':1}],{'link':'<https://api.github.com/repos/o/r/comments?page=2>; rel="next"'})
        client.opener=SimpleNamespace(open=transport)
        rows=list(client.pages('/repos/o/r/comments'))
        save(root/'observed.json',{'calls':calls,'records':rows,'headers':client.last_headers})
        self.assertEqual(rows,[{'id':1},{'id':2}])

    def test_defect_redirect_must_not_forward_token_to_foreign_host(self):
        root=fixture(self._testMethodName);seen=[]
        class MemoryHTTPS(urllib.request.HTTPSHandler):
            def https_open(self,request):
                seen.append({'url':request.full_url,'authorization':request.get_header('Authorization')})
                headers=Message()
                if request.host=='api.github.com':
                    headers['Location']='https://foreign.invalid/next'
                    response=urllib.response.addinfourl(io.BytesIO(b''),headers,request.full_url,302)
                    response.msg='Found'
                else:
                    response=urllib.response.addinfourl(io.BytesIO(b'{"fixture":true}'),headers,request.full_url,200)
                    response.msg='OK'
                return response
        opener=urllib.request.build_opener(ApiRedirects(),MemoryHTTPS())
        result=None;error=None
        try:
            result=GitHub(token='fixture-token',opener=opener).request('/repos/o/r')
        except ReadError as exc:error=str(exc)
        save(root/'observed.json',{'requests':seen,'result':result,'error':error})
        self.assertFalse(any(r['url'].startswith('https://foreign.invalid/') and r['authorization'] for r in seen))
        self.assertIsNotNone(error)
        self.assertEqual(len(seen),1)

PR={'id':1001,'number':1,'user':{'login':'fixture-user','type':'User'},'title':'fix: Fixture',
    'body':'PR body.','html_url':'https://github.com/sourcenetwork/defradb.rs/pull/1',
    'created_at':'2026-10-01T12:00:00Z','updated_at':'2026-10-26T12:00:00Z','state':'closed',
    'merged_at':'2026-10-26T12:00:00Z','base':{'sha':'base'},'head':{'sha':'head'}}
def comment(identifier,body,kind='issue_comment',pr=1):
    url='https://api.github.com/repos/sourcenetwork/defradb.rs/'+('issues/' if kind=='issue_comment' else 'pulls/')+str(pr)
    return {'id':identifier,'body':body,'user':{'login':'reviewer','type':'User'},
        'html_url':'https://github.com/sourcenetwork/defradb.rs/pull/'+str(pr)+'#comment-'+str(identifier),
        'issue_url':url if kind=='issue_comment' else None,'pull_request_url':url if kind!='issue_comment' else None,
        'created_at':'2026-10-26T12:00:00Z','updated_at':'2026-10-26T12:00:00Z'}
REVIEW={'id':3001,'body':'Full review.','user':{'login':'reviewer','type':'User'},
    'html_url':'https://github.com/sourcenetwork/defradb.rs/pull/1#review-3001',
    'submitted_at':'2026-10-26T12:00:00Z','state':'COMMENTED','commit_id':'head'}
class Scenario:
    def __init__(self):
        self.prs=[copy.deepcopy(PR)];self.issue=[comment(2001,'First.')];self.inline=[comment(2002,'Inline.','review_comment')]
        self.reviews=[copy.deepcopy(REVIEW)];self.calls=[];self.fail_stream=False;self.fail_review=False;self.expected=(1,1)
    def client(self,token=None):
        scenario=self
        class Client:
            token='fixture-token'
            def pages(self,path):
                scenario.calls.append(path)
                if 'pulls?state=all' in path:yield from copy.deepcopy(scenario.prs)
                elif '/issues/1/comments' in path:yield from copy.deepcopy(scenario.issue)
                elif '/pulls/1/comments' in path:yield from copy.deepcopy(scenario.inline)
                elif 'issues/comments' in path:
                    yield from copy.deepcopy(scenario.issue)
                    # A complete ordinary issue comment must not become PR evidence.
                    yield comment(2999,'Not a PR comment.',pr=999)
                    if scenario.fail_stream:raise ReadError('Fixture page 2 failure')
                elif 'pulls/comments' in path:yield from copy.deepcopy(scenario.inline)
                elif path.endswith('/comments') or '/comments?' in path:return
                else:raise AssertionError(path)
            def get_if_exists(self,path):
                scenario.calls.append(path)
                identifier=int(path.rsplit('/',1)[1])
                if '/issues/comments/' in path:rows=scenario.issue
                elif '/pulls/comments/' in path:rows=scenario.inline
                elif '/reviews/' in path:rows=scenario.reviews
                else:rows=[]
                return next((copy.deepcopy(row) for row in rows if row['id']==identifier),None)
        return Client()
    def fetch(self,raw,token):
        if self.fail_review:raise ReadError('Fixture review access failure')
        detail=copy.deepcopy(next(row for row in self.prs if row['number']==raw['number']))
        detail.update(comments=self.expected[0],review_comments=self.expected[1])
        return detail,copy.deepcopy(self.reviews)

def run_sync(root,scenario,*extra,git_error=False):
    output=io.StringIO()
    def git(*args):
        if git_error:raise ValueError('Fixture git failure')
        return 0
    argv=['sync.py','--data-dir',str(root),'--workers','1',*extra]
    with patch.object(sys,'argv',argv),patch.object(sync,'GitHub',side_effect=scenario.client),patch.object(sync,'review_fetch',side_effect=scenario.fetch),patch.object(sync,'import_git',side_effect=git),contextlib.redirect_stdout(output):
        status=sync.main()
    # Keep each run's exact local output and a result snapshot.
    index=len(list(root.glob('run-*.stdout')))+1
    (root/f'run-{index}.stdout').write_text(output.getvalue())
    report=json.loads((root/'last-sync.json').read_text());save(root/f'run-{index}.json',report)
    return status,Archive(root),report

class OfflineSync(unittest.TestCase):
    def test_control_full_incremental_edit_and_rolling_review(self):
        root=fixture(self._testMethodName);s=Scenario()
        status,a,report=run_sync(root,s,'--full');self.assertEqual(status,0)
        self.assertNotIn('issue_comment:2999',[x['key'] for x in a.objects()])
        before=a.setting('checkpoint');s.issue[0]['body']='Edited old-PR comment.';s.reviews[0]['body']='Edited old review.'
        status,a,report=run_sync(root,s,'--rolling-prs','1');self.assertEqual(status,0)
        current={x['key']:x for x in a.objects()}
        self.assertEqual(current['issue_comment:2001']['body'],'Edited old-PR comment.')
        self.assertEqual(current['review:3001']['body'],'Edited old review.')
        self.assertIn('issue_comment:2001',report['changed_keys']);self.assertIn('review:3001',report['changed_keys'])
        self.assertTrue(any('since=' in p for p in s.calls))
        save(root/'fixture.json',{'calls':s.calls,'before':before,'after':a.setting('checkpoint')})

    def test_control_partial_listing_does_not_tombstone_or_advance(self):
        root=fixture(self._testMethodName);s=Scenario();_,a,_=run_sync(root,s,'--full');before=a.setting('checkpoint')
        s.issue=[];s.fail_stream=True
        status,a,report=run_sync(root,s,'--full')
        self.assertEqual(status,1);self.assertEqual(a.setting('checkpoint'),before)
        self.assertIn('issue_comment:2001',[x['key'] for x in a.objects()])
        self.assertFalse(report['collection_complete'])
        s.fail_stream=False;s.expected=(0,1)
        status,a,report=run_sync(root,s,'--full');self.assertEqual(status,0)
        self.assertNotIn('issue_comment:2001',[x['key'] for x in a.objects()])
        self.assertGreater(a.db.execute('SELECT count(*) FROM versions WHERE key=?',('issue_comment:2001',)).fetchone()[0],0)

    def test_control_review_failure_count_mismatch_and_git_failure_keep_checkpoint(self):
        root=fixture(self._testMethodName);s=Scenario();_,a,_=run_sync(root,s,'--full');before=a.setting('checkpoint')
        s.fail_review=True
        status,a,report=run_sync(root,s,'--full');self.assertEqual(status,1);self.assertEqual(a.setting('checkpoint'),before)
        s.fail_review=False;s.expected=(2,1)
        status,a,report=run_sync(root,s,'--full');self.assertEqual(status,1);self.assertTrue(report['count_mismatches']);self.assertEqual(a.setting('checkpoint'),before)
        s.expected=(1,1)
        status,a,report=run_sync(root,s,'--full',git_error=True);self.assertEqual(status,1);self.assertEqual(a.setting('checkpoint'),before)

class NeutralProviders(unittest.TestCase):
    def imported_period(self,window):
        root=fixture(self._testMethodName);path=root/'input.json'
        save(path,{'schema_version':1,'principal':{'github_login':'fixture-user'},
            'window':window,'records':[{'id':'journal:untimed','provider':'any-journal',
            'kind':'manual','repository':'sourcenetwork/test','summary':'Completed work',
            'state':'completed','requires_confirmation':False}]})
        output=io.StringIO()
        with patch.object(sys,'argv',['work_activity.py','--input',str(path),'--since','2026-10-26','--until','2026-10-29']),contextlib.redirect_stdout(output):work_activity.main()
        return json.loads(output.getvalue())

    def test_old_untimed_export_does_not_become_current_work(self):
        data=self.imported_period({'since':'2025-01-01','until':'2025-01-03','timezone':'America/Toronto'})
        self.assertEqual(data['records'],[])
        self.assertEqual(data['coverage']['out_of_period_excluded'],1)

    def test_contained_untimed_export_preserves_verified_period(self):
        window={'since':'2026-10-27','until':'2026-10-28','timezone':'America/Toronto'}
        data=self.imported_period(window)
        self.assertEqual(len(data['records']),1)
        self.assertFalse(data['records'][0]['requires_confirmation'])
        self.assertEqual(data['records'][0]['source_window'],window)

    def test_partly_overlapping_or_unknown_untimed_period_stays_candidate(self):
        for window in [{'since':'2026-10-20','until':'2026-10-28','timezone':'America/Toronto'},{}]:
            with self.subTest(window=window):
                data=self.imported_period(window)
                self.assertTrue(data['records'][0]['requires_confirmation'])
                self.assertEqual(data['records'][0]['time_scope'],'unverified-period')

    def test_control_any_provider_import_stays_off_credentials(self):
        root=fixture(self._testMethodName);original=root/'input.json'
        save(original,{'schema_version':1,'principal':{'display_name':'Fixture'},'window':{'since':'2026-10-26'},'records':[{'id':'other:1','provider':'some-other-ai','kind':'manual','summary':'Source work'}]})
        with patch('github_read.gh_token',side_effect=blocked),patch('urllib.request.urlopen',side_effect=blocked):data=standup_activity.load_import(original)
        self.assertIn('some-other-ai',{r['provider'] for r in data['records']})

    def test_defect_single_record_jsonl_must_import(self):
        root=fixture(self._testMethodName);record={'id':'other:1','provider':'other-assistant','kind':'manual','summary':'Source work','repository':'sourcenetwork/test','occurred_at':'2026-10-28T12:00:00Z'}
        path=root/'one.jsonl';path.write_text(json.dumps(record)+'\n')
        actual=None;error=None
        try:actual=list(work_activity.imports(path,'fallback'))
        except ValueError as exc:error=str(exc)
        save(root/'observed.json',{'input':record,'actual':actual,'error':error})
        self.assertEqual(actual,[{**record,'requires_confirmation':True}])

    def test_defect_neutral_principal_must_not_be_replaced(self):
        root=fixture(self._testMethodName);path=root/'input.json'
        save(path,{'schema_version':1,'principal':{'display_name':'Another Person','github_login':'another-person'},'window':{'since':'2026-10-26','until':'2026-10-29'},'records':[{'id':'journal:someone-else','provider':'another-journal','kind':'manual','repository':'sourcenetwork/test','title':'Another person work','occurred_at':'2026-10-28T12:00:00Z','requires_confirmation':False}]})
        output=io.StringIO()
        with patch.object(sys,'argv',['work_activity.py','--input',str(path),'--since','2026-10-26','--until','2026-10-29']),contextlib.redirect_stdout(output):work_activity.main()
        data=json.loads(output.getvalue());save(root/'observed.json',data)
        self.assertEqual(data['principal']['display_name'],'Another Person')

    def test_defect_common_provider_credential_must_not_be_exported(self):
        root=fixture(self._testMethodName);path=root/'session.jsonl'
        fake='sk-proj-' + 'x' * 50
        path.write_text(json.dumps({'type':'user','cwd':str(root),'timestamp':'2026-10-28T12:00:00Z','message':{'content':'Investigate DefraDB authentication with token '+fake}})+'\n')
        since=dt.datetime(2026,10,26,tzinfo=dt.timezone.utc);until=dt.datetime(2026,10,30,tzinfo=dt.timezone.utc)
        record=work_activity.session_file(path,'claude',since,until);save(root/'observed.json',record)
        self.assertNotIn(fake,json.dumps(record))

class LocalGit(unittest.TestCase):
    def test_defect_commit_body_separator_must_round_trip(self):
        root=fixture(self._testMethodName);mirror=root/'mirror.git'
        subprocess.run(['git','init','--bare',str(mirror)],check=True,capture_output=True)
        subprocess.run(['git','--git-dir',str(mirror),'config','remote.origin.url','https://github.com/sourcenetwork/defradb.rs.git'],check=True)
        tree=subprocess.run(['git','--git-dir',str(mirror),'mktree'],input=b'',capture_output=True,check=True).stdout.decode().strip()
        env={**os.environ,'GIT_AUTHOR_NAME':'Fixture','GIT_AUTHOR_EMAIL':'fixture@example.invalid','GIT_COMMITTER_NAME':'Fixture','GIT_COMMITTER_EMAIL':'fixture@example.invalid'}
        message=b'Before separator\x1eAfter separator\n'
        sha=subprocess.run(['git','--git-dir',str(mirror),'commit-tree',tree],input=message,env=env,capture_output=True,check=True).stdout.decode().strip()
        subprocess.run(['git','--git-dir',str(mirror),'update-ref','refs/heads/main',sha],check=True)
        raw=subprocess.run(['git','--git-dir',str(mirror),'show','-s','--format=%B',sha],capture_output=True,check=True).stdout.decode()
        original_run=subprocess.run
        def only_local(command,*args,**kwargs):
            if 'fetch' in command:return subprocess.CompletedProcess(command,0,b'',b'')
            return original_run(command,*args,**kwargs)
        a=Archive(root/'archive')
        with patch.object(sync.subprocess,'run',side_effect=only_local):count=sync.import_git(a,mirror)
        body=a.objects('commit')[0]['body'];save(root/'observed.json',{'commit':sha,'git_body':raw,'archived_body':body,'count':count,'note':'Only fetch was stubbed; git object creation and log parsing were real local operations.'})
        self.assertIn('After separator',body)


from urllib.parse import urlparse,parse_qs

class EndToEnd(unittest.TestCase):
    def review_listing(self,header):
        root=fixture(self._testMethodName);calls=[]
        reviews=[{**copy.deepcopy(REVIEW),'id':n,'html_url':f'https://github.com/sourcenetwork/defradb.rs/pull/1#review-{n}'} for n in range(5001,5102)]
        detail=copy.deepcopy(PR);detail.update(comments=0,review_comments=0)
        def transport(request,timeout=45):
            calls.append(request.full_url);url=urlparse(request.full_url)
            if url.path.endswith('/pulls/1/reviews'):
                if parse_qs(url.query).get('page')==['2']:return JsonResponse(reviews[100:])
                return JsonResponse(reviews[:100],{header:'<https://api.github.com/repos/sourcenetwork/defradb.rs/pulls/1/reviews?page=2&per_page=100>; rel="next"'})
            if url.path.endswith('/pulls/1'):return JsonResponse(detail)
            if url.path.endswith('/pulls'):return JsonResponse([PR])
            if url.path.endswith('/comments'):return JsonResponse([])
            raise AssertionError(request.full_url)
        output=io.StringIO()
        with patch.object(sys,'argv',['sync.py','--data-dir',str(root),'--full','--workers','1']),patch('github_read.gh_token',return_value='fixture-token'),patch('github_read.urllib.request.build_opener',return_value=SimpleNamespace(open=transport)),patch.object(sync,'import_git',return_value=0),contextlib.redirect_stdout(output):status=sync.main()
        (root/'run.stdout').write_text(output.getvalue())
        a=Archive(root);observed={'exit':status,'expected_reviews':101,'archived_reviews':len(a.objects('review')),'checkpoint':a.setting('checkpoint'),'calls':calls}
        save(root/'observed.json',observed)
        return observed

    def test_control_standard_link_collects_101_reviews(self):
        result=self.review_listing('Link')
        self.assertEqual(result['archived_reviews'],101)
        self.assertTrue(result['checkpoint']['collection_complete'])

    def test_defect_lowercase_link_advances_incomplete_checkpoint(self):
        result=self.review_listing('link')
        self.assertEqual(result['archived_reviews'],101)

    def test_control_skip_git_is_partial_and_keeps_cutoff(self):
        root=fixture(self._testMethodName);s=Scenario();_,a,_=run_sync(root,s,'--full');before=a.setting('checkpoint')
        status,a,report=run_sync(root,s,'--skip-git')
        self.assertEqual(status,1);self.assertEqual(a.setting('checkpoint'),before)
        self.assertFalse(report['collection_complete'])

    def test_control_both_optional_adapters_preserve_candidate_status(self):
        root=fixture(self._testMethodName);since=dt.datetime(2026,10,26,tzinfo=dt.timezone.utc);until=dt.datetime(2026,10,30,tzinfo=dt.timezone.utc)
        claude=root/'claude.jsonl';claude.write_text(json.dumps({'type':'user','timestamp':'2026-10-28T12:00:00Z','cwd':str(root),'message':{'content':'Investigate DefraDB merge'}})+'\n')
        codex=root/'codex.jsonl';codex.write_text(json.dumps({'type':'session_meta','payload':{'cwd':str(root)}})+'\n'+json.dumps({'type':'event_msg','timestamp':'2026-10-28T12:00:00Z','payload':{'type':'user_message','message':'Investigate DefraDB merge'}})+'\n'+json.dumps({'type':'response_item','timestamp':'2026-10-28T13:00:00Z','payload':{'role':'assistant','content':[{'type':'output_text','text':'Done.'}]}})+'\n')
        records=[work_activity.session_file(claude,'claude',since,until),work_activity.session_file(codex,'codex',since,until)]
        save(root/'observed.json',records)
        self.assertTrue(all(r['requires_confirmation'] for r in records))
        self.assertEqual({r['provider'] for r in records},{'claude','codex'})
        self.assertTrue(all(r['local_evidence']['prompt_count']==1 for r in records))

    def test_defect_credential_survives_full_work_export(self):
        root=fixture(self._testMethodName);cwd=root/'source-project';cwd.mkdir(exist_ok=True)
        subprocess.run(['git','init',str(cwd)],check=True,capture_output=True)
        subprocess.run(['git','-C',str(cwd),'config','remote.origin.url','https://github.com/sourcenetwork/fixture.git'],check=True)
        sessions=root/'sessions';sessions.mkdir(exist_ok=True);path=sessions/'source-session.jsonl'
        fake='sk-proj-' + 'x' * 50
        path.write_text(json.dumps({'type':'user','cwd':str(cwd),'timestamp':'2026-10-28T12:00:00Z','message':{'content':'Investigate DefraDB authentication with token '+fake}})+'\n')
        output=io.StringIO()
        with patch.object(sys,'argv',['work_activity.py','--adapter','claude','--claude-dir',str(sessions),'--since','2026-10-26','--until','2026-10-29']),contextlib.redirect_stdout(output):work_activity.main()
        data=json.loads(output.getvalue());save(root/'observed.json',data)
        self.assertEqual(len(data['records']),1)
        self.assertNotIn(fake,output.getvalue())

if __name__=='__main__':unittest.main(verbosity=2)
