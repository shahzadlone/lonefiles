#!/usr/bin/env python3
"""Conversation provenance, rendering, copy fidelity, and build integration tests."""

import copy
import html
import json
from pathlib import Path
import re
import unittest
from unittest import mock

import leview
import leview_multi
import reply_desk
import test_leview


def source_window(data):
    finding = data['findings'][0]
    location = finding['location']
    anchor = location['line']
    return {finding['id']: {
        'path': location['path'], 'side': location['side'],
        'pinned_sha': data['review'][location['side']].split('@')[1],
        'anchor_line': anchor, 'start_line': anchor - 1, 'end_line': anchor + 1,
        'lines': [{'number': n, 'text': '\treturn value', 'anchor': n == anchor}
                  for n in range(anchor - 1, anchor + 2)],
    }}


def snapshot(review):
    return {
        "schema_version": 1, "pr_url": review["target_url"],
        "head_sha": review["head"].split("@")[1], "captured_at": "2026-09-19T12:00:00Z",
        "reviewer": "reviewer", "pr_author": "author", "summary": "Checked source and discussion.",
        "threads": [{
            "id": "ownership", "title": "Keep `Commit` ownership", "status": "partially-fixed",
            "location": None,
            "messages": [
                {"id": "123", "author": "reviewer", "created_at": "2026-09-18T10:00:00Z",
                 "url": review["target_url"] + "#discussion_r123", "body": "Please fix `Commit`.", "in_reply_to": None},
                {"id": "124", "author": "author", "created_at": "2026-09-19T10:00:00Z",
                 "url": review["target_url"] + "#discussion_r124", "body": "Fixed. Is this sufficient?", "in_reply_to": "123"},
            ],
            "assessment": "The guard is present; regression coverage remains outstanding.",
            "verification": "source-verified",
            "evidence": [{"label": "Source", "url": "https://github.com/example/repo/blob/" + review["head"].split("@")[1] + "/client/review.go#L42"}],
            "limitations": "Source only; no runtime test.", "reply_to": "124",
            "reply": "Thanks. `Commit` retains ownership in the source.\n\nCould you add the `attach()` failure test?",
        }],
    }


def audit_records(data, records):
    """Synthetic audit fixtures, not claims of a completed PR audit."""
    digest = reply_desk.research_digest(data, records)
    return {f'evidence/reply-audit-{n}.md': (
        f'# Reply audit {n} at {data["head_sha"]} for {digest}\n\n'
        '## Coverage\n\nEvery thread and its copy text were checked in this synthetic fixture.\n\n'
        '## Challenges\n\nThe fixture tests binding and gate behavior, not PR semantics.\n\n'
        '## Result\n\nclean\n\n'
        '## Limitations\n\nSynthetic audit data used only to exercise validator mechanics.\n'
    ) for n in (1, 2)}


class ReplyDeskTests(unittest.TestCase):
    def setUp(self):
        self.review = test_leview.base_review()
        self.data = snapshot(self.review["review"])

    def validate(self, data=None):
        return reply_desk.validate(json.dumps(self.data if data is None else data, ensure_ascii=True), self.review["review"], leview)

    def test_exact_reply_copy_and_separate_original_authorship(self):
        data = self.validate()
        rendered = reply_desk.render(data, leview)
        copied = re.search(r'<textarea[^>]*id="copy-thread-ownership"[^>]*>(.*?)</textarea>', rendered, re.S).group(1)
        self.assertEqual(html.unescape(copied), self.data["threads"][0]["reply"])
        self.assertIn('>You</span>', rendered)
        self.assertIn('>PR author</span>', rendered)
        self.assertIn('#discussion_r124', rendered)
        self.assertIn(self.data["head_sha"], rendered)
        self.assertIn('Historical reply snapshot (schema 1)', rendered)

    def test_arbitrary_quoted_html_unicode_and_backticks_are_inert(self):
        body = '</textarea><script>fetch("https://attacker.invalid")</script> `unclosed \U0001F600'
        self.data["threads"][0]["messages"][0]["body"] = body
        rendered = reply_desk.render(self.validate(), leview)
        self.assertNotIn('<script>', rendered)
        literal = re.search(r'<div class="literal-comment">(.*?)</div>', rendered, re.S).group(1)
        self.assertEqual(html.unescape(literal), body)
        rendered.encode('ascii')

    def test_rejects_wrong_pr_or_stale_sha(self):
        for key, value in [('pr_url','https://github.com/example/repo/pull/2'), ('head_sha','9'*40)]:
            with self.subTest(key=key), self.assertRaises(leview.LeviewError):
                self.validate({**self.data, key: value})

    def test_rejects_invalid_dates_order_parents_and_cross_thread_reply(self):
        for field, value in [('created_at','2026-02-30T12:00:00Z'), ('created_at','2027-01-01T12:00:00Z'), ('in_reply_to','999'), ('url','https://evil.invalid/#discussion_r124')]:
            data = copy.deepcopy(self.data)
            data['threads'][0]['messages'][1][field] = value
            with self.subTest(field=field,value=value), self.assertRaises(leview.LeviewError): self.validate(data)
        self.data['threads'][0]['reply_to']='999'
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_duplicate_message_ids_and_unknown_fields_fail(self):
        thread=copy.deepcopy(self.data['threads'][0]); thread['id']='other'; self.data['threads'].append(thread)
        with self.assertRaises(leview.LeviewError): self.validate()
        self.data['threads'].pop(); self.data['unknown']=True
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_malformed_json_field_types_fail_as_validation_errors(self):
        for field in ['in_reply_to', 'url']:
            for value in [[], {}, True]:
                data = copy.deepcopy(self.data)
                data['threads'][0]['messages'][1][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(leview.LeviewError):
                    self.validate(data)
        for value in [[], {}, True]:
            data = copy.deepcopy(self.data); data['threads'][0]['reply_to'] = value
            with self.subTest(value=value), self.assertRaises(leview.LeviewError):
                self.validate(data)

    def test_verified_claim_requires_evidence_and_unverified_needs_limits(self):
        for changes in [dict(evidence=[]), dict(verification='not-reproduced',status='verified-fixed'), dict(verification='not-reproduced',limitations='')]:
            data=copy.deepcopy(self.data); data['threads'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(leview.LeviewError): self.validate(data)

    def test_authored_reply_rejects_html_and_unsafe_links(self):
        for reply in ['<script>alert(1)</script>', '[source](javascript:alert)', '`unclosed']:
            self.data['threads'][0]['reply']=reply
            with self.subTest(reply=reply), self.assertRaises(leview.LeviewError): self.validate()

    def test_empty_thread_set_and_no_reply_do_not_offer_copy(self):
        self.data['threads'][0].update(reply=None,reply_to=None,status='no-reply-needed')
        self.assertNotIn('data-copy-target=',reply_desk.render(self.validate(),leview))
        self.data['threads']=[]
        self.assertIn('No recorded conversation',reply_desk.render(self.validate(),leview))
        self.assertIn('The discussion.',reply_desk.render(self.validate(),leview))
        self.assertNotIn('Your comments.',reply_desk.render(self.validate(),leview))

    def test_bounds_and_duplicate_json_keys(self):
        self.data['threads']*=257
        with self.assertRaises(leview.LeviewError): self.validate()
        raw=json.dumps(snapshot(self.review['review'])).replace('"schema_version": 1','"schema_version": 1, "schema_version": 1')
        with self.assertRaises(leview.LeviewError): reply_desk.validate(raw,self.review['review'],leview)

    def test_normal_build_validate_and_drift_detection(self):
        fixture=test_leview.LeviewTests('test_build_is_deterministic_and_copy_safe')
        fixture.setUp()
        try:
            data=test_leview.base_review(); data['review']['status']='draft'
            data['review']['artifact_manifest'].append(reply_desk.ARTIFACT)
            data['review']['artifact_manifest'].sort()
            desk=snapshot(data['review'])
            path=fixture.folder/reply_desk.ARTIFACT
            path.write_text(json.dumps(desk,ensure_ascii=True)+'\n')
            fixture.write_review(data)
            leview.build(fixture.folder); leview.validate_generated(fixture.folder)
            output=(fixture.folder/'index.html').read_text()
            self.assertIn('id="author-replies"',output)
            self.assertIn('Pinned code context',output)
            before=(fixture.folder/'review-comments.md').read_bytes()
            desk['threads'][0]['reply']='Thanks. Please keep the regression test.'
            path.write_text(json.dumps(desk)+'\n')
            with self.assertRaisesRegex(leview.LeviewError,'generated file drift'): leview.validate_generated(fixture.folder)
            leview.build(fixture.folder); leview.validate_generated(fixture.folder)
            self.assertEqual(before,(fixture.folder/'review-comments.md').read_bytes())
        finally:
            fixture.tearDown(); fixture.doCleanups()

    def test_aggregate_links_to_html_conversations_and_labels_draft(self):
        import test_leview_multi
        package=test_leview_multi.package('pr1','a'*40,'b'*40)
        package.update(has_replies=True,status='draft')
        rendered=leview_multi.render_html(dict(title='Review',description='Snapshot',packages=[package]))
        self.assertIn('pr1/#author-replies',rendered)
        self.assertIn('>Draft</span>',rendered)
        self.assertNotIn('author-replies.md',rendered)

    def test_draft_source_window_validation_and_tab_preservation(self):
        self.review['review']['artifact_manifest'].append('evidence/source-context.json')
        window = source_window(self.review)
        with mock.patch.object(leview, 'required_text_artifact', return_value=json.dumps(window)):
            loaded = leview.load_draft_source_context(self.review, Path('/unused'), leview.TextArtifactBudget())
        self.assertTrue(loaded['R001']['snapshot'])
        self.assertEqual(loaded['R001']['lines'][0]['text'], '\treturn value')
        self.assertIn('Source snapshot context', leview.render_code_preview(loaded['R001']))

    def test_draft_source_window_rejects_wrong_anchors_sha_and_rows(self):
        self.review['review']['artifact_manifest'].append('evidence/source-context.json')
        window = source_window(self.review)
        for changes in [{'path':'wrong.go'}, {'side':'base'}, {'pinned_sha':'9'*40},
                        {'pinned_sha':'9'*64}, {'anchor_line':True}, {'start_line':1},
                        {'lines':[{'number':42,'text':'one\ntwo','anchor':True}]}]:
            candidate = copy.deepcopy(window); candidate['R001'].update(changes)
            with self.subTest(changes=changes), mock.patch.object(leview, 'required_text_artifact', return_value=json.dumps(candidate)):
                with self.assertRaises(leview.LeviewError):
                    leview.load_draft_source_context(self.review, Path('/unused'), leview.TextArtifactBudget())

    def test_snapshot_fallback_is_only_used_for_drafts_without_git_context(self):
        self.review['review']['artifact_manifest'].append('evidence/source-context.json')
        window = source_window(self.review)
        with mock.patch.object(leview, 'required_text_artifact', return_value=json.dumps(window)):
            with mock.patch.object(leview, 'pinned_source_context', side_effect=leview.LeviewError('missing object')):
                with self.assertRaises(leview.LeviewError):
                    leview.attach_pinned_code_previews(self.review, Path('/unused'))
                self.review['review']['status'] = 'draft'
                rendered = leview.attach_pinned_code_previews(self.review, Path('/unused'))
                self.assertTrue(rendered['findings'][0]['_pinned_code_preview']['snapshot'])
            with mock.patch.object(leview, 'pinned_source_context', return_value=window['R001']):
                rendered = leview.attach_pinned_code_previews(self.review, Path('/unused'))
                self.assertNotIn('snapshot', rendered['findings'][0]['_pinned_code_preview'])


class ReplyResearchTests(unittest.TestCase):
    """Synthetic evidence fixtures test the gate, not the behavior of any reviewed PR."""

    def setUp(self):
        self.review = test_leview.base_review()
        self.data = snapshot(self.review['review'])
        self.data['schema_version'] = 2
        self.thread = self.data['threads'][0]
        self.record_path = 'evidence/reply-ownership-probe.txt'
        self.review['review']['artifact_manifest'].append(self.record_path)
        self.review['review']['artifact_manifest'] += ['evidence/reply-audit-1.md', 'evidence/reply-audit-2.md']
        self.thread.update(verification='test-backed', status='verified-fixed', research={
            'kind': 'behavioral', 'execution': 'exercised',
            'reason': 'The targeted probe reached the failure path and checked retained ownership.',
            'commands': ['python3 ownership_probe.py'], 'record': self.record_path,
        })
        self.record = (
            f'# Reply ownership at {self.data["head_sha"]}\n\n'
            '## Commands\n\n### Command 1\n\n```sh\npython3 ownership_probe.py\n```\n\n'
            '## Exit status\n\n- Command 1: `0`\n\n'
            '## Output\n\n### Command 1\n\n```text\nattach_failed=true retained=1 discarded=1\n```\n\n'
            '## Observation\n\nThe injected failure retained exactly one handle for subsequent discard.\n\n'
            '## Limitations\n\nThis is synthetic test-fixture output, not a PR execution claim.\n'
        )

    def validate(self, record=None):
        body = self.record if record is None else record
        records = {self.record_path: body} if self.thread.get('research', {}).get('execution') in ('exercised', 'blocked') else {}
        records.update(audit_records(self.data, records))
        return reply_desk.validate(json.dumps(self.data), self.review['review'], leview,
                                  read_record=lambda path: records[path])

    def test_exercised_claim_loads_evidence_and_renders_exact_copy(self):
        result = self.validate()
        rendered = reply_desk.render(result, leview)
        self.assertIn('href="evidence/reply-ownership-probe.txt"', rendered)
        self.assertIn('<code>python3 ownership_probe.py</code>', rendered)
        source = re.search(r'<textarea[^>]*id="copy-thread-ownership"[^>]*>(.*?)</textarea>', rendered, re.S).group(1)
        self.assertEqual(html.unescape(source), self.thread['reply'])

    def test_source_inspection_cannot_certify_behavioral_reply(self):
        for changes in [dict(execution='not-applicable',commands=[],record=None), dict(execution='blocked')]:
            with self.subTest(changes=changes):
                old = copy.deepcopy(self.thread['research'])
                self.thread['research'].update(changes)
                self.thread['verification'] = 'source-verified'
                with self.assertRaises(leview.LeviewError): self.validate()
                self.thread['research'] = old

    def test_exercised_and_test_backed_labels_must_agree(self):
        self.thread['verification'] = 'source-verified'
        with self.assertRaises(leview.LeviewError): self.validate()
        self.thread['verification'] = 'test-backed'
        self.thread['research']['execution'] = 'blocked'
        self.thread['status'] = 'needs-verification'
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_blocked_diagnostics_keep_reply_provisional(self):
        self.thread['research']['execution'] = 'blocked'
        self.thread['research']['reason'] = 'Required JNI runtime failed to load during the probe.'
        self.thread.update(status='needs-verification', verification='source-verified',
                           limitations='The JNI runtime was unavailable; no behavior was exercised.',
                           reply=reply_desk.BLOCKED_REPLY_NOTICE + '\n\nI could not exercise the JNI path because the runtime failed to load.')
        self.record = self.record.replace('`0`','`1`').replace(
            'attach_failed=true retained=1 discarded=1', 'error: required JNI library unavailable')
        rendered = reply_desk.render(self.validate(), leview)
        self.assertIn('Execution blocked - provisional', rendered)
        self.thread['research']['commands'] = []
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_blocked_reply_cannot_copy_unqualified_confirmation(self):
        self.thread.update(status='needs-verification', verification='source-verified',
                           reply='Thanks, this fixes the ownership leak. The failure path is safe now.')
        self.thread['research']['execution'] = 'blocked'
        with self.assertRaisesRegex(leview.LeviewError, 'provisional notice'): self.validate()

    def test_non_behavioral_exception_needs_reason_and_cannot_claim_tests(self):
        self.thread.update(verification='source-verified', research={
            'kind':'non-behavioral', 'execution':'not-applicable',
            'reason':'Only a spelling correction is being acknowledged; it has no executable claim.',
            'commands':[], 'record':None,
        })
        self.validate()
        self.thread['research']['reason'] = ''
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_context_only_cannot_hide_a_researched_response(self):
        self.thread.update(status='no-reply-needed', verification='not-reproduced', research={
            'kind':'context-only', 'execution':'not-applicable',
            'reason':'This historical thread is shown without reassessing its claims.',
            'commands':[], 'record':None,
        })
        with self.assertRaises(leview.LeviewError): self.validate()
        self.thread.update(reply=None, reply_to=None)
        self.validate()

    def test_missing_unmanifested_cross_thread_or_escaping_record_rejected(self):
        for record in [None, 'evidence/reply-other-probe.txt', '../outside.txt',
                       'evidence/../reply-ownership-probe.txt', 'evidence/reply-ownership-unlisted.txt']:
            self.thread['research']['record'] = record
            with self.subTest(record=record), self.assertRaises(leview.LeviewError): self.validate()

    def test_missing_reader_or_wrong_head_cannot_certify_evidence(self):
        with self.assertRaises(leview.LeviewError):
            reply_desk.validate(json.dumps(self.data), self.review['review'], leview)
        for record in [self.record.replace(self.data['head_sha'], '9'*40),
                       self.record.replace('# Reply ownership', '# Reply other')]:
            with self.assertRaises(leview.LeviewError): self.validate(record)

    def test_record_commands_exit_status_and_output_are_checked(self):
        for record in [self.record.replace('python3 ownership_probe.py','python3 unrelated.py'),
                       self.record.replace('`0`','`999`'),
                       self.record.replace('attach_failed=true retained=1 discarded=1','passed')]:
            with self.assertRaises(leview.LeviewError): self.validate(record)

    def test_v2_rejects_missing_research_unknown_fields_and_bad_types(self):
        research = self.thread.pop('research')
        with self.assertRaises(leview.LeviewError): self.validate()
        self.thread['research'] = research
        for field, value in [('kind',[]), ('execution',{}), ('commands','run tests'),
                             ('commands',[False]), ('commands',['probe']*257), ('record',True)]:
            original = self.thread['research'][field]
            self.thread['research'][field] = value
            with self.subTest(field=field,value=value), self.assertRaises(leview.LeviewError): self.validate()
            self.thread['research'][field] = original
        self.thread['research']['unknown'] = True
        with self.assertRaises(leview.LeviewError): self.validate()

    def test_normal_builder_checks_record_and_preserves_findings(self):
        fixture = test_leview.LeviewTests('test_build_is_deterministic_and_copy_safe')
        fixture.setUp()
        try:
            # setUp generated fresh Git pins; bind this independent record to them.
            review = test_leview.base_review(); review['review']['status'] = 'draft'
            review['review']['artifact_manifest'] += [reply_desk.ARTIFACT, self.record_path,
                'evidence/reply-audit-1.md', 'evidence/reply-audit-2.md']
            review['review']['artifact_manifest'].sort()
            old_sha = self.data['head_sha']
            self.data['head_sha'] = review['review']['head'].split('@')[1]
            self.record = self.record.replace(old_sha, self.data['head_sha'])
            (fixture.folder / reply_desk.ARTIFACT).write_text(json.dumps(self.data))
            record_path = fixture.folder / self.record_path
            record_path.write_text(self.record)
            for path, content in audit_records(self.data, {self.record_path:self.record}).items():
                (fixture.folder/path).write_text(content)
            fixture.write_review(review)
            leview.build(fixture.folder); leview.validate_generated(fixture.folder)
            copied_findings = (fixture.folder/'review-comments.md').read_bytes()
            record_path.write_text(self.record.replace('`0`','`999`'))
            with self.assertRaises(leview.LeviewError): leview.validate_generated(fixture.folder)
            record_path.write_text(self.record)
            leview.build(fixture.folder)
            self.assertEqual(copied_findings, (fixture.folder/'review-comments.md').read_bytes())
        finally:
            fixture.tearDown(); fixture.doCleanups()

    def test_missing_dirty_or_stale_audits_fail(self):
        records = {self.record_path:self.record}
        records.update(audit_records(self.data, records))
        def check():
            return reply_desk.validate(json.dumps(self.data), self.review['review'], leview,
                                       read_record=lambda path:records[path])
        check()
        self.review['review']['artifact_manifest'].remove('evidence/reply-audit-2.md')
        with self.assertRaisesRegex(leview.LeviewError, 'two manifested'): check()
        self.review['review']['artifact_manifest'].append('evidence/reply-audit-2.md')
        saved = records['evidence/reply-audit-2.md']
        records['evidence/reply-audit-2.md'] = saved.replace('\nclean\n','\ndirty\n')
        with self.assertRaisesRegex(leview.LeviewError, 'both be clean'): check()
        records['evidence/reply-audit-2.md'] = saved
        self.thread['reply'] += '\n\nA new conclusion not covered by the old audit.'
        with self.assertRaisesRegex(leview.LeviewError, 'reply set'): check()

    def test_audits_bind_execution_record_contents_not_just_filenames(self):
        records = {self.record_path:self.record}
        records.update(audit_records(self.data, records))
        records[self.record_path] = self.record.replace('retained=1','retained=2')
        with self.assertRaisesRegex(leview.LeviewError, 'execution records'):
            reply_desk.validate(json.dumps(self.data), self.review['review'], leview,
                               read_record=lambda path: records[path])


if __name__ == '__main__':
    unittest.main()
