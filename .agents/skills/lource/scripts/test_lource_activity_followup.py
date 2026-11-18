#!/usr/bin/env python3
"""Offline activity regressions: neutral imports, scope, time and credentials."""
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import standup_activity as standup
import work_activity as work


class ActivityFollowup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='lource-activity-followup-')
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(patch.stopall)
        patch('github_read.gh_token', side_effect=AssertionError('Credentials forbidden')).start()
        patch('socket.create_connection', side_effect=AssertionError('Network forbidden')).start()

    def run_work(self, rows, **metadata):
        path = self.root/'work.json'
        path.write_text(json.dumps({'schema_version':1, 'records':rows, **metadata}))
        output = io.StringIO()
        with patch('sys.argv', ['work_activity.py','--input',str(path),'--since','2026-10-29','--until','2026-10-29']), contextlib.redirect_stdout(output):
            work.main()
        return json.loads(output.getvalue())

    def run_standup(self, rows, *flags, window=None, principal=None):
        path = self.root/'activity.json'
        path.write_text(json.dumps({'schema_version':1,'principal':principal or {'github_login':'Shahzad'},
            'window':window or {'since':'2026-10-22','until':'2026-10-29','timezone':'America/Toronto'},'records':rows}))
        output = io.StringIO()
        with patch('sys.argv', ['standup_activity.py','--input',str(path),*flags]), contextlib.redirect_stdout(output):
            self.assertEqual(standup.main(), 0)
        return json.loads(output.getvalue())

    def record(self, identifier='journal:1', **extra):
        return {'id':identifier,'provider':'any-provider','kind':'manual','summary':'Investigated replication',
                'occurred_at':'2026-10-29','state':'completed',**extra}

    def test_date_only_uses_requested_local_day_and_bounds_are_inclusive_dates(self):
        result = self.run_work([self.record(repository='sourcenetwork/defradb.rs')])
        self.assertEqual(len(result['records']), 1)
        self.assertEqual(result['records'][0]['occurred_at'], '2026-10-29')
        self.assertEqual(result['coverage']['out_of_period_excluded'], 0)
        bounds = work.window_bounds({'since':'2026-10-29','until':'2026-10-29','timezone':'America/Toronto'})
        self.assertEqual((bounds[1]-bounds[0]).days, 1)
        explicit = work.window_bounds({'since':'2026-10-29T00:00:00Z','until':'2026-10-30T00:00:00Z'})
        self.assertEqual(explicit[1].isoformat(), '2026-10-30T00:00:00+00:00')

    def test_naive_and_invalid_times_remain_visible_candidates(self):
        rows = [self.record('journal:naive',occurred_at='2026-10-29T12:00:00',repository='sourcenetwork/defradb.rs',requires_confirmation=False),
                self.record('journal:invalid',occurred_at='not-a-time',source_scope='source',requires_confirmation=False)]
        result = self.run_work(rows)
        self.assertEqual(len(result['records']), 2)
        self.assertTrue(all(x['requires_confirmation'] for x in result['records']))
        self.assertEqual({x['reason'] for x in result['coverage']['undated_or_ambiguous_time']}, {'timezone-missing','invalid-time'})
        self.assertEqual(result['coverage']['out_of_period_excluded'], 0)

    def test_unscoped_manual_notes_keep_summary_for_scope_confirmation(self):
        result = self.run_work([self.record(), self.record('journal:tax',summary='SR&ED prep')])
        self.assertEqual(result['records'], [])
        self.assertEqual({x['summary'] for x in result['coverage']['ambiguous_candidates']}, {'Investigated replication','SR&ED prep'})
        self.assertEqual(result['coverage']['personal_or_unrelated_excluded'], 0)

    def test_explicit_scope_is_honored_and_unknown_state_needs_confirmation(self):
        result = self.run_work([self.record('journal:personal',repository='sourcenetwork/defradb.rs',source_scope='personal'),
             self.record('journal:source',source_scope='source',requires_confirmation=False),
             self.record('journal:confirmed',source_work_confirmed=True),
             self.record('journal:unknown',source_scope='source',state='mysterious',requires_confirmation=False)])
        self.assertEqual({x['id'] for x in result['records']}, {'journal:source','journal:confirmed','journal:unknown'})
        self.assertEqual(result['coverage']['personal_or_unrelated_excluded'], 1)
        self.assertTrue(next(x for x in result['records'] if x['id']=='journal:unknown')['requires_confirmation'])

    def test_repository_name_can_establish_ambiguous_source_relevance(self):
        result = self.run_work([self.record(kind='commit',repository='someone/regolith',summary='Profiled the cache')])
        self.assertEqual(len(result['coverage']['ambiguous_candidates']), 1)
        self.assertEqual(result['coverage']['personal_or_unrelated_excluded'], 0)

    def test_session_ambiguity_omits_private_prompt_excerpts(self):
        result = self.run_work([self.record(kind='session',summary='PRIVATE SUMMARY',local_evidence={'prompt_excerpts':['PRIVATE SOURCE PROMPT DefraDB']})])
        candidate = result['coverage']['ambiguous_candidates'][0]
        self.assertNotIn('local_evidence', candidate)
        self.assertNotIn('PRIVATE', json.dumps(candidate))

    def test_neutral_input_filters_explicit_window_and_matches_author_casefolded(self):
        result = self.run_standup([self.record('journal:old',occurred_at='2026-10-24'),self.record('journal:new')],
                                  '--since','2026-10-29','--until','2026-10-29','--author','shahzad')
        self.assertEqual([x['id'] for x in result['records']], ['journal:new'])
        self.assertEqual(result['coverage']['out_of_period_excluded'], 1)
        self.assertEqual(result['principal']['github_login'], 'Shahzad')
        self.assertEqual(result['records'][0]['provenance'], 'neutral-import')
        self.assertTrue(result['records'][0]['requires_confirmation'])
        self.assertEqual(result['records'][0]['source_window']['since'], '2026-10-22')

    def test_explicit_foreign_or_unverifiable_principal_is_rejected(self):
        for principal in ({'github_login':'someone-else'}, {'display_name':'Another Person'}):
            with self.subTest(principal=principal), self.assertRaises(SystemExit):
                self.run_standup([self.record()], '--author','shahzad', principal=principal)
        with self.assertRaises(SystemExit):
            self.run_standup([self.record(actor='someone-else')], '--author','shahzad')

    def test_import_timezone_argument_controls_local_date_interpretation(self):
        window={'since':'2026-10-29T00:00:00Z','until':'2026-10-30T00:00:00Z','timezone':'UTC'}
        result=self.run_standup([self.record()], '--since','2026-10-29','--until','2026-10-29','--timezone','America/Toronto', window=window)
        self.assertEqual(result['window']['timezone'], 'America/Toronto')
        self.assertEqual(len(result['records']), 1)
        self.assertTrue(result['window']['since'].endswith('-04:00'))
        self.assertEqual(result['records'][0]['source_window'], window)

    def test_standup_untimed_periods_remain_candidates_or_are_excluded(self):
        row=self.record();row.pop('occurred_at')
        result=self.run_standup([row], '--since','2026-10-29','--until','2026-10-29')
        self.assertTrue(result['records'][0]['requires_confirmation'])
        self.assertEqual(result['records'][0]['time_scope'], 'unverified-period')
        result=self.run_standup([row], '--since','2026-10-29','--until','2026-10-29',
            window={'since':'2026-10-20','until':'2026-10-21','timezone':'America/Toronto'})
        self.assertEqual(result['records'], [])
        self.assertEqual(result['coverage']['out_of_period_excluded'], 1)

    def test_standup_naive_time_is_not_silently_dropped(self):
        result=self.run_standup([self.record(occurred_at='2026-10-29T12:00:00')])
        self.assertEqual(len(result['records']), 1)
        self.assertEqual(result['coverage']['undated_or_ambiguous_time'][0]['reason'], 'timezone-missing')
        self.assertTrue(result['records'][0]['requires_confirmation'])

    def test_redaction_covers_known_credentials_in_session_titles_and_prompts(self):
        secrets=['xoxb-FIXTURE-ONLY-1234567890','sk-FIXTURE_ONLY_LEGACY_TOKEN_1234567890',
                 'AKIA' + 'X' * 16,'AWS_SECRET_ACCESS_KEY=' + 'x' * 40,
                 'Authorization: Bearer FIXTURE_ONLY_BEARER_VALUE','postgres://fixture:password@host/db',
                 '-----BEGIN PRIVATE KEY-----\nFIXTURE_ONLY_KEY_MATERIAL\n-----END PRIVATE KEY-----',
                 'sk-proj-' + 'x' * 37,'ghp_' + 'x' * 18]
        path=self.root/'session.jsonl'
        text='DefraDB '+ ' '.join(secrets)
        path.write_text(json.dumps({'type':'custom-title','customTitle':text})+'\n'+json.dumps({
            'type':'user','timestamp':'2026-10-29T12:00:00Z','message':{'content':text}})+'\n')
        since=dt.datetime(2026,10,29,tzinfo=ZoneInfo('America/Toronto'));until=since+dt.timedelta(days=1)
        result=work.session_file(path,'claude',since,until)
        encoded=json.dumps(result)
        for secret in secrets:
            with self.subTest(secret=secret):self.assertNotIn(secret,encoded)
        self.assertNotIn('password',encoded)
        self.assertNotIn('FIXTURE_ONLY_KEY_MATERIAL',encoded)
        self.assertIn('[credential redacted]',encoded)

    def test_imported_titles_and_manual_summaries_are_redacted_too(self):
        token='xoxp-FIXTURE-ONLY-1234567890'
        result=self.run_work([self.record(source_scope='source',title=token,summary='Investigated '+token)])
        self.assertNotIn(token,json.dumps(result))
        result=self.run_standup([self.record(title=token)])
        self.assertNotIn(token,json.dumps(result))

    def test_mixed_case_review_login_keeps_role_actor_verdict_and_pr_state(self):
        node={'number':7,'title':'Exact title','url':'https://github.com/sourcenetwork/r/pull/7',
              'repository':{'nameWithOwner':'sourcenetwork/r'},'state':'OPEN','isDraft':False,
              'createdAt':'2026-10-01T12:00:00Z','updatedAt':'2026-10-29T12:00:00Z','mergedAt':None,'closedAt':None}
        class Fake:
            def pages(self,path):
                return [{'user':{'login':'Shahzad'},'submitted_at':'2026-10-29T12:00:00Z','state':'COMMENTED','html_url':'https://example.invalid/review'}]
        since=dt.datetime(2026,10,29,tzinfo=dt.timezone.utc);until=since+dt.timedelta(days=1)
        with patch.object(standup,'search',side_effect=lambda client,text:[node] if 'reviewed-by:' in text else []):
            records=standup.collect(Fake(),'SHAHZAD',since,until,['sourcenetwork'])
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]['role'],'reviewer')
        self.assertEqual(records[0]['actor'],'SHAHZAD')
        self.assertEqual(records[0]['verdicts'],['COMMENTED'])
        self.assertEqual(records[0]['pr_state'],'OPEN')
        self.assertEqual(records[0]['state'],'reviewed')

    def test_live_coverage_lists_collected_and_missing_categories(self):
        class Fake:
            token='fixture-token'
        output=io.StringIO()
        with patch('sys.argv',['standup_activity.py','--author','fixture','--since','2026-10-29','--until','2026-10-29']), patch.object(standup,'GitHub',return_value=Fake()), patch.object(standup,'collect',return_value=[]), contextlib.redirect_stdout(output):
            self.assertEqual(standup.main(),0)
        coverage=json.loads(output.getvalue())['coverage']
        self.assertIn('authored PR lifecycle',coverage['collected_categories'])
        self.assertIn('issue and PR conversation comments',coverage['not_collected_categories'])
        self.assertNotIn('complete',coverage['github'])


if __name__=='__main__':
    unittest.main(verbosity=2)
