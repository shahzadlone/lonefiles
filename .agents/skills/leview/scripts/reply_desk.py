#!/usr/bin/env python3
# Copyright 2026 Democratized Data Foundation
# Use of this software is governed by licenses/BSL.txt. As of its Change Date,
# use is governed by the Apache License, Version 2.0, in licenses/APL.txt.

"""Validated, offline conversation panels for Leview's normal package builder.

No networking or file access lives here. The caller supplies the existing bounded,
descriptor-bound artifact reader and shared Markdown validation/rendering helpers.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import html
import json
import re
from typing import Any


ARTIFACT = "author-replies.json"
BLOCKED_REPLY_NOTICE = "I could not verify this behavior by execution; this reply remains provisional."
STATUSES = {
    "still-open": "Still open",
    "partially-fixed": "Partially fixed",
    "needs-verification": "Needs verification",
    "external-follow-up": "External follow-up",
    "awaiting-author": "Awaiting author",
    "verified-fixed": "Verified fixed",
    "no-reply-needed": "No reply needed",
}


def validate(raw: str, review: dict, api: Any, *, read_record=None) -> dict:
    """Validate a versioned, manifested conversation snapshot bound to this PR."""
    api.validate_json_nesting(raw, ARTIFACT)
    try:
        data = json.loads(raw, object_pairs_hook=api.unique_json_object)
    except (ValueError, RecursionError) as error:
        raise api.LeviewError("invalid author-replies.json") from error
    api.strict_object(data, {
        "schema_version", "pr_url", "head_sha", "captured_at", "reviewer",
        "pr_author", "summary", "threads",
    }, ARTIFACT)
    if type(data["schema_version"]) is not int or data["schema_version"] not in (1, 2):
        raise api.LeviewError("author-replies.json schema_version must be 1 or 2")
    if review["target"]["kind"] != "github-pr" or data["pr_url"] != review["target_url"]:
        raise api.LeviewError("reply desk must belong to this GitHub PR")
    sha = data["head_sha"]
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise api.LeviewError("reply desk needs a full checked head SHA")
    if sha != api.pinned_digest(review["head"], "reply desk head"):
        raise api.LeviewError("reply desk checked head differs from review head")

    def timestamp(value: Any) -> None:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
            raise api.LeviewError("reply timestamps must be UTC ISO 8601")
        try:
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError as error:
            raise api.LeviewError("invalid reply timestamp") from error

    def prose(value: Any, context: str, *, empty: bool = False) -> None:
        api.clean_text(value, context, allow_empty=empty)
        if len(value) > api.MAX_COMMENT_CHARACTERS:
            raise api.LeviewError(f"{context} exceeds the comment size limit")
        api.validate_markdown_text(value, context)
        if not empty and not api.substantive_markdown_text(value):
            raise api.LeviewError(f"{context} must have visible text")

    timestamp(data["captured_at"])
    for key in ("reviewer", "pr_author"):
        api.single_line_text(data[key], f"reply desk {key}")
    prose(data["summary"], "reply desk summary")
    threads = data["threads"]
    if not isinstance(threads, list) or len(threads) > 256:
        raise api.LeviewError("reply desk permits at most 256 threads")
    ids: set[str] = set()
    message_ids: set[str] = set()
    total = 0
    execution_records: dict[str, str] = {}
    for thread in threads:
        api.strict_object(thread, {
            "id", "title", "status", "location", "messages", "assessment",
            "verification", "evidence", "limitations", "reply_to", "reply",
        } | ({"research"} if data["schema_version"] == 2 else set()), "reply thread")
        identifier = api.single_line_text(thread["id"], "reply thread id")
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", identifier) or identifier in ids:
            raise api.LeviewError("duplicate or invalid reply thread id")
        ids.add(identifier)
        api.single_line_text(thread["title"], "reply thread title")
        prose(thread["title"], "reply thread title")
        if not isinstance(thread["status"], str) or thread["status"] not in STATUSES:
            raise api.LeviewError("invalid reply thread status")
        if not isinstance(thread["verification"], str) or thread["verification"] not in api.VERIFICATION_STATES:
            raise api.LeviewError("invalid reply verification state")
        if thread["status"] == "verified-fixed" and thread["verification"] == "not-reproduced":
            raise api.LeviewError("unverified claims cannot be marked verified-fixed")
        location = thread["location"]
        if location is not None:
            api.strict_object(location, {"path", "line", "commit"}, "reply location")
            api.relative_path(location["path"], "reply location path")
            api.exact_int(location["line"], "reply location line", minimum=1)
            if not isinstance(location["commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", location["commit"]):
                raise api.LeviewError("reply location needs the actual comment commit")
        messages = thread["messages"]
        if not isinstance(messages, list) or len(messages) > 256:
            raise api.LeviewError("reply thread permits at most 256 messages")
        total += len(messages)
        if total > 1024:
            raise api.LeviewError("reply desk permits at most 1024 messages")
        local_ids: set[str] = set()
        previous = ""
        for message in messages:
            api.strict_object(message, {"id", "author", "created_at", "url", "body", "in_reply_to"}, "thread message")
            mid = message["id"]
            if not isinstance(mid, str) or not re.fullmatch(r"[1-9][0-9]*", mid) or mid in message_ids:
                raise api.LeviewError("duplicate or invalid GitHub comment id")
            message_ids.add(mid)
            parent = message["in_reply_to"]
            if parent is not None and (not isinstance(parent, str) or parent not in local_ids):
                raise api.LeviewError("reply parent must precede it in the same thread")
            local_ids.add(mid)
            api.single_line_text(message["author"], "comment author")
            timestamp(message["created_at"])
            if message["created_at"] < previous or message["created_at"] > data["captured_at"]:
                raise api.LeviewError("comments must be chronological and precede capture")
            previous = message["created_at"]
            if not isinstance(message["url"], str) or message["url"] not in {
                data["pr_url"] + "#discussion_r" + mid,
                data["pr_url"] + "#issuecomment-" + mid,
                data["pr_url"] + "#pullrequestreview-" + mid,
            }:
                raise api.LeviewError("comment URL must identify its PR and comment id")
            # Original quotations are not authored review Markdown. Preserve their
            # exact Unicode, HTML-looking text and unmatched syntax, as inert text.
            body = message["body"]
            if not isinstance(body, str) or not body.strip() or len(body) > api.MAX_COMMENT_CHARACTERS:
                raise api.LeviewError("invalid or oversized quoted comment")
            if any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF or ord(c) == 127 for c in body):
                raise api.LeviewError("quoted comment contains unsupported control characters")
        prose(thread["assessment"], "reply assessment")
        prose(thread["limitations"], "reply limitations", empty=True)
        if thread["verification"] == "not-reproduced" and not api.substantive_markdown_text(thread["limitations"]):
            raise api.LeviewError("unverified replies must explain the limitation")
        evidence = thread["evidence"]
        if not isinstance(evidence, list) or len(evidence) > 32:
            raise api.LeviewError("reply evidence permits at most 32 links")
        for link in evidence:
            api.strict_object(link, {"label", "url"}, "reply evidence")
            api.single_line_text(link["label"], "reply evidence label")
            api.validate_url(link["url"], "reply evidence URL")
            if not link["url"]:
                raise api.LeviewError("reply evidence URL must not be empty")
        if thread["verification"] != "not-reproduced" and not evidence:
            raise api.LeviewError("verified reply assessment requires evidence links")
        if thread["reply_to"] is not None and (not isinstance(thread["reply_to"], str) or thread["reply_to"] not in local_ids):
            raise api.LeviewError("recommended reply target is outside this thread")
        reply = thread["reply"]
        if reply is not None:
            prose(reply, "recommended reply")
            if messages and thread["reply_to"] is None:
                raise api.LeviewError("a recommended thread reply needs its target comment")
        elif thread["reply_to"] is not None:
            raise api.LeviewError("reply_to requires recommended reply text")
        if data["schema_version"] == 2:
            retained = validate_research(thread, data["head_sha"], review, api, prose, read_record)
            if retained is not None:
                execution_records[retained[0]] = retained[1]
    if data["schema_version"] == 2:
        validate_reply_audits(data, execution_records, review, api, read_record)
    return data


def validate_research(thread: dict, sha: str, review: dict, api: Any, prose, read_record) -> tuple[str, str] | None:
    """Bind execution claims to retained evidence; never execute artifact commands."""
    research = api.strict_object(thread["research"], {
        "kind", "execution", "reason", "commands", "record",
    }, "reply research")
    kind, execution = research["kind"], research["execution"]
    if not isinstance(kind, str) or kind not in {"behavioral", "non-behavioral", "context-only"}:
        raise api.LeviewError("invalid reply research kind")
    if not isinstance(execution, str) or execution not in {"exercised", "blocked", "not-applicable"}:
        raise api.LeviewError("invalid reply execution state")
    prose(research["reason"], "reply research reason")
    commands = research["commands"]
    if not isinstance(commands, list) or len(commands) > api.MAX_FINDING_COMMANDS:
        raise api.LeviewError("reply research commands exceed the supported bound")
    api.string_list(commands, "reply research commands")
    runtime_backed = thread["verification"] in {"reproduced", "test-backed"}
    if kind == "behavioral" and execution == "not-applicable":
        raise api.LeviewError("behavioral replies require execution or a documented blocker")
    if execution == "exercised" and not runtime_backed:
        raise api.LeviewError("exercised reply claims require reproduced or test-backed verification")
    if execution != "exercised" and runtime_backed:
        raise api.LeviewError("reply verification cannot claim tests without exercised behavior")
    if execution == "blocked":
        prose(thread["limitations"], "blocked reply limitations")
        if thread["status"] not in {"needs-verification", "external-follow-up"}:
            raise api.LeviewError("blocked reply execution must remain explicitly provisional")
        if thread["reply"] is not None and not thread["reply"].startswith(BLOCKED_REPLY_NOTICE + "\n\n"):
            raise api.LeviewError("blocked copy-ready reply must begin with the provisional notice")
    if kind == "context-only" and (
        execution != "not-applicable" or thread["reply"] is not None
        or thread["verification"] != "not-reproduced"
        or thread["status"] not in {"awaiting-author", "no-reply-needed"}
    ):
        raise api.LeviewError("context-only threads cannot contain researched reply claims")
    record = research["record"]
    if execution == "not-applicable":
        if commands or record is not None:
            raise api.LeviewError("non-execution replies must not claim execution records")
        return
    if not commands or not isinstance(record, str):
        raise api.LeviewError("executed or blocked replies need commands and a retained record")
    api.relative_path(record, "reply research record")
    prefix = f'evidence/reply-{thread["id"]}-'
    if not record.startswith(prefix) or not record.endswith((".md", ".txt")):
        raise api.LeviewError("reply research record must be a thread-specific evidence file")
    if record not in review["artifact_manifest"]:
        raise api.LeviewError("reply research record must appear in the artifact manifest")
    if read_record is None:
        raise api.LeviewError("reply execution evidence requires the bounded artifact reader")
    content = read_record(record)
    if not content.startswith(f'# Reply {thread["id"]} at {sha}\n'):
        raise api.LeviewError("reply evidence must bind its thread and checked HEAD")
    api.validate_evidence_record(content, commands, "reply research record")
    return record, content


def research_digest(data: dict, records: dict[str, str]) -> str:
    """Bind audits to exact reply data and retained execution evidence, not filenames."""
    payload = json.dumps({"discussion": data, "execution_records": records},
                         sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def validate_reply_audits(data: dict, records: dict[str, str], review: dict, api: Any, read_record) -> None:
    if not data["threads"]:
        return
    digest = research_digest(data, records)
    for number in (1, 2):
        path = f"evidence/reply-audit-{number}.md"
        if path not in review["artifact_manifest"] or read_record is None:
            raise api.LeviewError("reply research requires two manifested whole-reply-set audits")
        content = read_record(path)
        if not content.startswith(f'# Reply audit {number} at {data["head_sha"]} for {digest}\n'):
            raise api.LeviewError("reply audit must bind the current HEAD, reply set and execution records")
        sections = api.require_sections(content, (
            "## Coverage", "## Challenges", "## Result", "## Limitations",
        ), "reply audit")
        if sections["## Result"].strip("\n") != "clean":
            raise api.LeviewError("the final two reply audits must both be clean")


def escaped(value: str) -> str:
    return html.escape(value, quote=True).encode("ascii", "xmlcharrefreplace").decode("ascii")


def navigation(data: dict | None, api: Any) -> str:
    if data is None:
        return ""
    return '<ol class="toc reply-toc" aria-label="Conversation index">' + ''.join(
        f'<li data-thread-toc="thread-{t["id"]}"><a href="#thread-{t["id"]}">{i:02d} / {api.render_inline(t["title"], link_anchors=False)}</a></li>'
        for i,t in enumerate(data["threads"],1)
    ) + '</ol>'


def render(data: dict | None, api: Any) -> str:
    if data is None:
        return ""
    threads = data["threads"]
    ready = sum(t["reply"] is not None for t in threads)
    legacy = (
        '<p class="reply-limitation">Historical reply snapshot (schema 1). Execution-first reply '
        'verification has not been established for this package. Do not treat its fix statuses '
        'as newly verified.</p>' if data['schema_version'] == 1 else ''
    )
    has_own_comments = any(m['author'] == data['reviewer'] for t in threads for m in t['messages'])
    heading = 'Your comments.' if has_own_comments else 'The discussion.'
    parts = [f'''<section class="reply-desk" id="author-replies" aria-labelledby="reply-desk-title">
      <header class="reply-intro"><p class="eyebrow">Conversation desk</p>
      <h2 id="reply-desk-title">{heading}<br>The next reply.</h2>
      {legacy}
      <div class="comment-prose">{api.render_markdown_blocks(data['summary'])}</div>
      <p class="reply-snapshot">Discussion captured <time>{escaped(data['captured_at'])}</time>
      &middot; Checked against <code>{data['head_sha']}</code></p>
      <p class="reply-tally">{len(threads)} conversations <span>/</span> {ready} suggested replies</p></header>
      <div class="reply-controls"><div><label class="field-label" for="reply-search">Find a conversation</label>
      <input class="filter-field" id="reply-search" type="search" placeholder="Author, comment, file or response..." autocomplete="off"></div>
      <div><label class="field-label" for="reply-status">Follow-up status</label>
      <select class="filter-field" id="reply-status"><option value="">All conversations</option>
      {''.join(f'<option value="{k}">{v}</option>' for k,v in STATUSES.items())}</select></div></div>
      <p class="shown-count" id="reply-count" role="status" aria-live="polite">{len(threads)} conversations shown</p>
      <p class="reply-no-results" id="reply-no-results" hidden>No matching conversations. Clear the search or change the status.</p>''']
    if not threads:
        parts.append('<p class="reply-empty">No recorded conversation threads in this snapshot.</p>')
    for i, t in enumerate(threads, 1):
        tid = "thread-" + t["id"]
        target = next((m for m in t["messages"] if m["id"] == t["reply_to"]), None)
        location = t["location"]
        location_html = '<span>PR discussion</span>'
        if location:
            source = data["pr_url"].split("/pull/")[0] + "/blob/" + location["commit"] + "/" + api.artifact_href(location["path"]) + "#L" + str(location["line"])
            location_html = f'<a href="{escaped(source)}" target="_blank" rel="noopener noreferrer">{escaped(location["path"])}:{location["line"]}</a> <span>&middot; original comment location</span>'
        parts.append(f'''<article class="reply-thread" id="{tid}" data-reply-status="{t['status']}">
          <header class="reply-thread-head"><span class="reply-number">{i:02d}</span><div>
          <p class="reply-state state-{t['status']}">{STATUSES[t['status']]}</p>
          <h3><a href="#{tid}">{api.render_inline(t['title'], link_anchors=False)}</a></h3>
          <p class="reply-location">{location_html}</p></div></header>
          <div class="reply-columns"><div class="conversation-history" aria-label="Recorded conversation">''')
        if not t["messages"]:
            parts.append('<p class="reply-empty">Suggested new comment; no existing thread to quote.</p>')
        for message in t["messages"]:
            role = "You" if message["author"] == data["reviewer"] else "PR author" if message["author"] == data["pr_author"] else "Reviewer"
            role_class = "author" if role == "PR author" else "reviewer"
            # Use the shared renderer only for compatible Markdown; literal fallback
            # preserves arbitrary GitHub text without executing HTML or loading images.
            try:
                api.validate_markdown_text(message["body"], "quoted comment")
                body = api.render_markdown_blocks(message["body"]).encode("ascii", "xmlcharrefreplace").decode("ascii")
            except api.LeviewError:
                body = f'<div class="literal-comment">{escaped(message["body"])}</div>'
            parts.append(f'''<section class="conversation-message message-{role_class}">
              <header><span class="message-role">{role}</span> <strong>@{escaped(message['author'])}</strong>
              <a href="{escaped(message['url'])}" target="_blank" rel="noopener noreferrer"><time>{escaped(message['created_at'][:10])}</time> &nearr;<span class="sr-only"> Open original comment</span></a></header>
              <div class="comment-prose">{body}</div></section>''')
        parts.append(f'''</div><aside class="reply-recommendation" aria-label="Recommended response and evidence">
          <p class="eyebrow">Suggested next step</p>
          <div class="reply-assessment comment-prose">{api.render_markdown_blocks(t['assessment'])}</div>
          <p class="reply-proof">Evidence: <strong>{escaped(t['verification'])}</strong></p>''')
        if "research" in t:
            research = t["research"]
            label = {"exercised": "Behavior exercised", "blocked": "Execution blocked - provisional",
                     "not-applicable": "No behavioral execution claim"}[research["execution"]]
            parts.append(f'<p class="reply-proof">{label}</p><div class="reply-limitation comment-prose">{api.render_markdown_blocks(research["reason"])}</div>')
            if research["record"]:
                link = api.artifact_href(research["record"])
                commands = ''.join(f'<li><code>{escaped(c)}</code></li>' for c in research["commands"])
                parts.append(f'<details class="reply-evidence"><summary>Execution evidence</summary><ul><li><a href="{link}">Commands, exit statuses and observed output</a></li>{commands}</ul></details>')
        if t["limitations"]:
            parts.append(f'<div class="reply-limitation comment-prose">{api.render_markdown_blocks(t["limitations"])}</div>')
        if t["evidence"]:
            links = ''.join(f'<li><a href="{escaped(link["url"])}" target="_blank" rel="noopener noreferrer">{escaped(link["label"])}</a></li>' for link in t["evidence"])
            parts.append(f'<details class="reply-evidence"><summary>Sources checked ({len(t["evidence"])})</summary><ul>{links}</ul></details>')
        if t["reply"] is not None:
            reply_target = (f'Reply to @{escaped(target["author"])}' if target else "New PR comment")
            parts.append(f'''<section class="suggested-reply"><header><h4>{reply_target}</h4>
              <button class="reply-copy" type="button" data-copy-target="copy-{tid}" data-copy-message="Suggested reply copied" aria-label="Copy suggested reply for conversation {i}">Copy reply</button></header>
              <div class="comment-prose">{api.render_markdown_blocks(t['reply'])}</div>
              {api.textarea('copy-' + tid, t['reply'])}</section>''')
        else:
            parts.append('<p class="reply-empty">No reply drafted. See the assessment above.</p>')
        parts.append('</aside></div></article>')
    parts.append('</section>')
    return ''.join(parts)


STYLE = r"""
.reply-desk { margin-top: 5rem; scroll-margin-top: 6rem; }
.reply-intro { border-top: 3px solid var(--ink); padding-top: 2rem; }
.reply-intro h2 { margin: .4rem 0 1.5rem; font: 500 clamp(2.4rem, 5vw, 4.4rem)/1.02 var(--display); letter-spacing: -.045em; }
.reply-intro .comment-prose { max-width: 72ch; }
.reply-snapshot { color: var(--muted); font-size: .78rem; overflow-wrap: anywhere; }
.reply-tally { font-weight: 700; font-size: .88rem; }
.reply-tally span { color: var(--faint); padding: 0 .6rem; }
.reply-controls { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 1rem; margin: 2rem 0 .5rem; }
.reply-thread { padding: 2.4rem 0 3rem; border-bottom: 1px solid var(--rule); scroll-margin-top: 6rem; }
.reply-thread[hidden], .reply-no-results[hidden] { display: none; }
.reply-thread-head { display: grid; grid-template-columns: 3rem minmax(0, 1fr); gap: .75rem; margin-bottom: 1.5rem; }
.reply-number { font: 600 .9rem/1.5 var(--code); color: var(--accent); padding-top: .15rem; }
.reply-thread h3 { margin: .3rem 0; font: 500 clamp(1.5rem, 2.2vw, 2rem)/1.16 var(--display); letter-spacing: -.025em; overflow-wrap: anywhere; }
.reply-thread h3 a { color: var(--ink); text-decoration: none; }
.reply-thread h3 a:hover { text-decoration: underline; }
.reply-state { margin: 0; font-size: .7rem; font-weight: 800; text-transform: uppercase; letter-spacing: .09em; color: var(--warning); }
.state-still-open, .state-partially-fixed { color: var(--accent); }
.state-verified-fixed, .state-no-reply-needed { color: var(--question); }
.reply-location { font: .74rem/1.5 var(--code); color: var(--muted); overflow-wrap: anywhere; }
.reply-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr); border: 1px solid var(--rule); background: var(--paper); }
.conversation-history, .reply-recommendation { min-width: 0; padding: clamp(1rem, 2.2vw, 2rem); }
.reply-recommendation { border-left: 1px solid var(--rule); background: color-mix(in srgb, var(--question-soft) 32%, var(--paper)); }
.conversation-message + .conversation-message { border-top: 1px solid var(--rule); padding-top: 1.4rem; margin-top: 1.4rem; }
.conversation-message header { display: flex; flex-wrap: wrap; align-items: baseline; gap: .35rem .5rem; margin-bottom: 1rem; font-size: .75rem; }
.conversation-message header strong { overflow-wrap: anywhere; }
.conversation-message header a { margin-left: auto; color: var(--muted); }
.message-role { font-size: .65rem; text-transform: uppercase; letter-spacing: .06em; font-weight: 800; color: var(--accent); }
.message-author .message-role { color: var(--question); }
.literal-comment { white-space: pre-wrap; overflow-wrap: anywhere; }
.reply-proof { font-size: .75rem; color: var(--muted); margin-top: 1.4rem; }
.reply-proof strong { color: var(--ink); }
.reply-limitation { color: var(--muted); font-size: .82rem; }
.reply-evidence { margin: 1rem 0; font-size: .8rem; overflow-wrap: anywhere; }
.reply-evidence summary { cursor: pointer; font-weight: 700; }
.reply-evidence ul { padding-left: 1.2rem; }
.suggested-reply { border-top: 2px solid var(--question); margin-top: 1.6rem; padding-top: 1rem; }
.suggested-reply header { display: flex; flex-wrap: wrap; gap: .6rem; align-items: center; justify-content: space-between; margin-bottom: 1rem; }
.suggested-reply h4 { margin: 0; font-size: .8rem; font-weight: 800; color: var(--question); }
.reply-copy { min-height: 2.5rem; padding: .45rem .85rem; border: 1px solid var(--question); background: var(--question); color: var(--paper); font: 700 .75rem var(--body); }
.reply-copy:hover { filter: brightness(.9); }
:root[data-theme="dark"] .reply-copy { color: var(--canvas); }
.reply-empty, .reply-no-results { color: var(--muted); font-size: .9rem; }
.reply-nav { display: flex; flex-wrap: wrap; gap: .5rem 1rem; padding: 1rem 0; border-bottom: 1px solid var(--rule); font-size: .8rem; font-weight: 700; }
.reply-nav a[aria-current="page"] { color: var(--ink); text-decoration-thickness: 2px; }
.reply-toc { display: none; }
body[data-section="conversations"] :is(.hero, .finding-group, .view-toolbar, .audit-panel, #no-filter-results) { display: none; }
body[data-section="conversations"] .rail > :is(.metrics, .field-label, .filter-field, .shown-count, .toc:not(.reply-toc)) { display: none; }
body[data-section="conversations"] .reply-toc { display: block; }
body[data-section="conversations"] .reply-desk { margin-top: 0; }
body[data-section="conversations"] .masthead :is(.primary, .raw-link) { display: none; }
body[data-section="comments"] .reply-desk { display: none; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@media(max-width: 900px) {
  body[data-section="conversations"] .masthead { position: static; }
  body[data-section="conversations"] .reply-toc { display: none; }
  .reply-columns { grid-template-columns: minmax(0, 1fr); }
  .reply-recommendation { border-left: 0; border-top: 1px solid var(--rule); }
}
@media(max-width: 520px) {
  .reply-controls { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .reply-thread-head { grid-template-columns: 2rem minmax(0, 1fr); }
}
@media print {
  body[data-section] :is(.hero, .finding-group, .audit-panel, .reply-desk) { display: block !important; }
  .reply-controls, #reply-count, .reply-no-results, .reply-copy, .reply-nav { display: none !important; }
  .reply-thread[hidden] { display: block !important; }
  .reply-columns { display: block; }
  .reply-recommendation { border: 0; }
  .reply-evidence > ul { display: block !important; }
  .conversation-message, .suggested-reply { break-inside: avoid; }
}
"""

SCRIPT = r"""
(() => {
  const search = document.getElementById('reply-search');
  if (!search) return;
  const status = document.getElementById('reply-status');
  const threads = [...document.querySelectorAll('.reply-thread')];
  function section() {
    const conversation = /^#(?:author-replies|thread-)/.test(window.location.hash);
    document.body.dataset.section = conversation ? 'conversations' : 'comments';
    const topLink = document.querySelector('.masthead a[href="#author-replies"], .masthead a[href="#review-report"]');
    topLink.href = conversation ? '#review-report' : '#author-replies';
    topLink.textContent = conversation ? 'Review comments' : 'Conversations & replies';
    const skip = document.getElementById('skip-to-review');
    skip.href = conversation ? '#author-replies' : '#review-report';
    skip.textContent = conversation ? 'Skip to conversations' : 'Skip to review comments';
    document.querySelectorAll('.reply-nav a').forEach(a => {
      if ((a.hash === '#author-replies') === conversation) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    document.querySelector('.rail-kicker').textContent = conversation ? 'Conversation index' : 'Review index';
    document.querySelector('.rail-title').textContent = conversation ? 'Pick up the conversation.' : 'Find the exact comment you need.';
    const anchor = document.getElementById(window.location.hash.slice(1));
    if (anchor && anchor.classList.contains('reply-thread') && anchor.hidden) {
      search.value = ''; status.value = ''; filter();
    }
    if (anchor) requestAnimationFrame(() => anchor.scrollIntoView({block:'start'}));
  }
  function filter() {
    const query = search.value.trim().toLowerCase();
    let count = 0;
    threads.forEach(thread => {
      const visible = (!query || thread.textContent.toLowerCase().includes(query)) &&
        (!status.value || thread.dataset.replyStatus === status.value);
      thread.hidden = !visible;
      const toc = document.querySelector(`[data-thread-toc="${thread.id}"]`);
      if (toc) toc.hidden = !visible;
      if (visible) count++;
    });
    document.getElementById('reply-count').textContent = `${count} conversation${count === 1 ? '' : 's'} shown`;
    document.getElementById('reply-no-results').hidden = count > 0 || (!search.value && !status.value);
  }
  search.addEventListener('input', filter);
  status.addEventListener('change', filter);
  window.addEventListener('hashchange', section);
  section();
  let closed = [];
  window.addEventListener('beforeprint', () => {
    closed = [...document.querySelectorAll('details.reply-evidence:not([open])')];
    closed.forEach(item => { item.open = true; });
  });
  window.addEventListener('afterprint', () => {
    closed.forEach(item => { item.open = false; });
    closed = [];
  });
})();
"""
