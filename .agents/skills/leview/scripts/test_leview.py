#!/usr/bin/env python3
# Copyright 2026 Democratized Data Foundation
#
# Use of this software is governed by the Business Source License
# included in the file licenses/BSL.txt.
#
# As of the Change Date specified in that file, in accordance with
# the Business Source License, use of this software will be governed
# by the Apache License, Version 2.0, included in the file
# licenses/APL.txt.

"""Adversarial tests for the Leview artifact generator and bundled server."""

from __future__ import annotations

import errno
import html
import importlib.util
from contextlib import contextmanager
from html.parser import HTMLParser
from http import HTTPStatus
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import urllib.parse


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import leview  # noqa: E402


PINNED_TEST_BASE_SHA = "0" * 40
PINNED_TEST_HEAD_SHA = "1" * 40
REAL_FETCH_GITHUB_PULL_METADATA = leview.fetch_github_pull_metadata


def github_provider_response() -> dict:
    return {
        "number": 1,
        "html_url": "https://github.com/example/repo/pull/1",
        "base": {
            "sha": PINNED_TEST_BASE_SHA,
            "repo": {"full_name": "example/repo"},
        },
        "head": {"sha": PINNED_TEST_HEAD_SHA},
        "changed_files": 1,
        "additions": 1,
        "deletions": 1,
    }


class StubHTTPResponse:
    def __init__(self, body: bytes, *, status: int = 200) -> None:
        self.body = body
        self.status = status
        self.closed = False
        self.offset = 0

    def __enter__(self) -> StubHTTPResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.closed = True

    def close(self) -> None:
        self.closed = True

    def getcode(self) -> int:
        return self.status

    def read(self, amount: int) -> bytes:
        chunk = self.body[self.offset:self.offset + amount]
        self.offset += len(chunk)
        return chunk


class StubHTTPOpener:
    def __init__(
        self,
        response: StubHTTPResponse | None = None,
        *,
        error: BaseException | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.requests: list[tuple[object, int]] = []

    def open(self, request: object, *, timeout: int) -> StubHTTPResponse:
        self.requests.append((request, timeout))
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def assert_provider_exception_is_sanitized(
    testcase: unittest.TestCase,
    error: BaseException,
    *sentinels: str,
) -> None:
    """Inspect public exception state and Leview traceback locals for secret data."""
    testcase.assertIsNone(error.__cause__)
    testcase.assertIsNone(error.__context__)
    string_sentinels = tuple(sentinels)
    byte_sentinels = tuple(value.encode("utf-8") for value in sentinels)
    visited: set[int] = set()
    examined = 0

    def inspect_value(value: object, path: str, depth: int = 0) -> None:
        nonlocal examined
        if depth > 16 or examined > 20_000:
            return
        examined += 1
        identity = id(value)
        if identity in visited:
            return
        visited.add(identity)
        if isinstance(value, str):
            testcase.assertFalse(
                any(sentinel in value for sentinel in string_sentinels),
                f"sensitive provider data retained at {path}",
            )
            return
        if isinstance(value, bytes):
            testcase.assertFalse(
                any(sentinel in value for sentinel in byte_sentinels),
                f"sensitive provider data retained at {path}",
            )
            return
        if isinstance(value, dict):
            for index, (key, item) in enumerate(value.items()):
                inspect_value(key, f"{path}.key[{index}]", depth + 1)
                inspect_value(item, f"{path}.value[{index}]", depth + 1)
            return
        if isinstance(value, (list, tuple, set, frozenset)):
            for index, item in enumerate(value):
                inspect_value(item, f"{path}[{index}]", depth + 1)
            return
        if isinstance(value, BaseException):
            inspect_value(value.args, f"{path}.args", depth + 1)
            inspect_value(vars(value), f"{path}.__dict__", depth + 1)
            for attribute in (
                "object",
                "reason",
                "request",
                "headers",
                "hdrs",
                "fp",
                "url",
                "text",
                "doc",
            ):
                try:
                    item = getattr(value, attribute)
                except (AttributeError, RuntimeError):
                    continue
                inspect_value(item, f"{path}.{attribute}", depth + 1)
            inspect_value(value.__cause__, f"{path}.__cause__", depth + 1)
            inspect_value(value.__context__, f"{path}.__context__", depth + 1)
            return
        try:
            attributes = vars(value)
        except TypeError:
            return
        inspect_value(attributes, f"{path}.__dict__", depth + 1)

    inspect_value(error, "exception")
    traceback = error.__traceback__
    leview_filename = str(Path(leview.__file__).resolve())
    while traceback is not None:
        frame = traceback.tb_frame
        if str(Path(frame.f_code.co_filename).resolve()) == leview_filename:
            inspect_value(dict(frame.f_locals), f"traceback.{frame.f_code.co_name}.locals")
        traceback = traceback.tb_next


class TextareaCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.current: str | None = None
        self.values: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "textarea":
            return
        attributes = dict(attrs)
        identifier = attributes.get("id")
        if identifier:
            self.current = identifier
            self.values[identifier] = []

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.values[self.current].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "textarea":
            self.current = None

    def value(self, identifier: str) -> str:
        return "".join(self.values[identifier])


def round_auditor(name: str, role: str, round_number: int, focus: str) -> dict:
    return {
        "name": name,
        "role": role,
        "model": "gpt-5.6-sol",
        "reasoning_effort": "xhigh",
        "substitution": "none",
        "focus": focus,
        "known_comments": 1,
        "candidates": 0,
        "adjudication": "No new issues.",
        "result": "clean",
        "limitations": [],
        "artifact": f"rounds/round-{round_number:02d}-{name}.md",
    }


def base_review() -> dict:
    semantic_focus = "whole diff: semantics, authorization, and tests"
    lifecycle_focus = "whole diff: lifecycle, ABI, build, and platforms"
    return {
        "schema_version": 6,
        "review": {
            "slug": "sample-review",
            "title": "Sample review",
            "subtitle": "Adversarial renderer fixture",
            "repository": "example/repo",
            "target_url": "https://github.com/example/repo/pull/1",
            "target": {
                "kind": "github-pr",
                "github": {
                    "owner": "example",
                    "repository": "repo",
                    "number": 1,
                    "base_tip_sha": PINNED_TEST_BASE_SHA,
                    "head_sha": PINNED_TEST_HEAD_SHA,
                    "changed_files": 1,
                    "additions": 1,
                    "deletions": 1,
                    "record": "target-metadata.md",
                },
            },
            "base": f"main@{PINNED_TEST_BASE_SHA}",
            "head": f"topic@{PINNED_TEST_HEAD_SHA}",
            "status": "complete",
            "verdict": "request-changes",
            "summary": "One verified issue needs attention.",
            "validated_issues": 1,
            "limitations": ["No Windows runtime was available."],
            "artifact_manifest": sorted(
                [
                    "adjudication.md",
                    "brief.md",
                    "cross-review-a.md",
                    "cross-review-b.md",
                    "evidence/r001-render.txt",
                    "reviewer-a.md",
                    "reviewer-b.md",
                    "rounds/round-03-orchestrator.md",
                    "rounds/round-03-reviewer-a.md",
                    "rounds/round-03-reviewer-b.md",
                    "rounds/round-04-orchestrator.md",
                    "rounds/round-04-reviewer-a.md",
                    "rounds/round-04-reviewer-b.md",
                    "target-metadata.md",
                    "tone/r001-tone-pair.md",
                ]
            ),
            "first_pass": [
                {
                    "name": "reviewer-a",
                    "role": "reviewer",
                    "primary": True,
                    "model": "gpt-5.6-sol",
                    "reasoning_effort": "xhigh",
                    "substitution": "none",
                    "artifact": "reviewer-a.md",
                },
                {
                    "name": "reviewer-b",
                    "role": "reviewer",
                    "primary": True,
                    "model": "gpt-5.6-sol",
                    "reasoning_effort": "xhigh",
                    "substitution": "none",
                    "artifact": "reviewer-b.md",
                },
            ],
            "clean_rounds": [
                {
                    "round": 3,
                    "baseline_issues": 1,
                    "auditors": [
                        round_auditor("orchestrator", "orchestrator", 3, semantic_focus),
                        round_auditor("reviewer-a", "reviewer", 3, semantic_focus),
                        round_auditor("reviewer-b", "reviewer", 3, semantic_focus),
                    ],
                },
                {
                    "round": 4,
                    "baseline_issues": 1,
                    "auditors": [
                        round_auditor("reviewer-b", "reviewer", 4, lifecycle_focus),
                        round_auditor("orchestrator", "orchestrator", 4, lifecycle_focus),
                        round_auditor("reviewer-a", "reviewer", 4, lifecycle_focus),
                    ],
                },
            ],
        },
        "findings": [
            {
                "id": "R001",
                "label": "todo",
                "question_label": "todo",
                "severity": "high",
                "scope": "inline",
                "title": "Escape executable-looking review text",
                "location": {"path": "client/review.go", "line": 42, "side": "head"},
                "introduced_by_pr": True,
                "verification": {
                    "status": "reproduced",
                    "summary": "The fixture exercises HTML metacharacters and code spans.",
                    "commands": ["go test ./client -run TestReview"],
                    "record": "evidence/r001-render.txt",
                    "artifacts": [],
                },
                "tone_pair_record": "tone/r001-tone-pair.md",
                "direct": (
                    "todo: Preserve `</script>` and ````three```ticks```` when copying "
                    "`<review>` text. I reproduced the renderer behavior with the retained command."
                ),
                "question": (
                    "todo: Could we preserve `</script>` and ````three```ticks```` when copying "
                    "`<review>` text?\n\nI reproduced the renderer behavior with the retained command."
                ),
            }
        ],
    }


def tone_pair_record(finding: dict) -> str:
    direct_digest = leview.hashlib.sha256(finding["direct"].encode("ascii")).hexdigest()
    question_digest = leview.hashlib.sha256(finding["question"].encode("ascii")).hexdigest()
    record = (
        "# R001 semantic tone-pair adjudication\n\n"
        "- Finding: `R001`\n"
        f"- Direct SHA256: `{direct_digest}`\n"
        f"- Question SHA256: `{question_digest}`\n"
        "- Verdict: `EQUIVALENT`\n\n"
        "## Behavior\n\nBoth variants require byte-faithful preservation of the same review text.\n\n"
        "## Impact\n\nBoth variants explain that copied review guidance otherwise changes meaning.\n\n"
        "## Scope\n\nBoth variants address the same renderer path and changed-line behavior.\n\n"
        "## Fix\n\nBoth variants request exact escaping without changing the requested remedy.\n\n"
        "## Regression\n\nBoth variants require a retained test for byte-identical copied output.\n"
    )
    if "casual" in finding:
        casual_digest = leview.hashlib.sha256(finding["casual"].encode("ascii")).hexdigest()
        record = record.replace(
            "- Verdict:", f"- Casual SHA256: `{casual_digest}`\n"
            f"- Claim kind: `{finding['verification']['claim_kind']}`\n- Verdict:", 1
        )
        record += (
            "\n## Evidence basis\n\nAll three styles retain the fixture observation and its "
            "bounded renderer setup; omitting research narration does not change certainty.\n"
        )
    return record


def casual_review() -> dict:
    """Schema-7 synthetic fixture; historical schema-6 fixture remains unchanged."""
    data = base_review()
    data["schema_version"] = 7
    finding = data["findings"][0]
    finding["verification"]["claim_kind"] = "behavioral"
    finding["casual_label"] = "question"
    finding["direct"] = (
        "todo: Preserve `</script>` and ````three```ticks```` when copying `<review>` text. "
        "Losing these bytes changes the posted guidance. Escape them and keep a copy regression."
    )
    finding["question"] = (
        "todo: Could we preserve `</script>` and ````three```ticks```` when copying `<review>` text?\n\n"
        "Losing these bytes changes the posted guidance. Could we escape them and keep a copy regression?"
    )
    finding["casual"] = (
        "question: Copying `<review>` text loses `</script>` and ````three```ticks````, "
        "changing the posted guidance. Can we escape these and keep a copy regression?"
    )
    return data


class LeviewTests(unittest.TestCase):
    def setUp(self) -> None:
        global PINNED_TEST_BASE_SHA, PINNED_TEST_HEAD_SHA
        self.temporary = tempfile.TemporaryDirectory(prefix="leview-test-")
        self.root = Path(self.temporary.name)
        self.folder = self.root / "lreview" / "sample-review"
        (self.folder / "evidence").mkdir(parents=True)
        (self.folder / "rounds").mkdir()
        (self.folder / "tone").mkdir()
        source = self.root / "client" / "review.go"
        source.parent.mkdir()
        source.write_text(
            "\n".join(f"line {index}" for index in range(1, 61)) + "\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Leview", "-c", "user.email=leview@example.invalid", "add", "client/review.go"],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Leview", "-c", "user.email=leview@example.invalid", "commit", "-qm", "fixture"],
            check=True,
        )
        PINNED_TEST_BASE_SHA = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        source_lines = source.read_text(encoding="utf-8").splitlines()
        source_lines[41] = "line 42 changed"
        source.write_text("\n".join(source_lines) + "\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "client/review.go"], check=True)
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Leview", "-c", "user.email=leview@example.invalid", "commit", "-qm", "fixture head"],
            check=True,
        )
        PINNED_TEST_HEAD_SHA = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.github_provider_calls: list[tuple[str, str, int]] = []

        def fixture_github_provider(
            owner: str,
            repository: str,
            number: int,
        ) -> dict:
            self.github_provider_calls.append((owner, repository, number))
            if (owner, repository, number) != ("example", "repo", 1):
                raise leview.LeviewError(
                    "GitHub provider verification failed with HTTP status 404"
                )
            return github_provider_response()

        provider_patch = mock.patch.object(
            leview,
            "fetch_github_pull_metadata",
            side_effect=fixture_github_provider,
        )
        provider_patch.start()
        self.addCleanup(provider_patch.stop)
        worktree_patch = mock.patch.object(
            leview,
            "verify_complete_worktree_binding",
            return_value="<clean>",
        )
        self.worktree_verifier = worktree_patch.start()
        self.addCleanup(worktree_patch.stop)
        with (self.folder / "source.diff").open("wb") as source_diff:
            leview.stream_canonical_source_diff(
                self.root,
                PINNED_TEST_BASE_SHA,
                PINNED_TEST_HEAD_SHA,
                source_diff,
            )
        (self.folder / "evidence" / "r001-render.txt").write_text(
            "# Evidence R001\n\n"
            "## Commands\n\n### Command 1\n\n```bash\n"
            "go test ./client -run TestReview\n```\n\n"
            "## Exit status\n\n- Command 1: `1`\n\n"
            "## Output\n\n### Command 1\n\n```text\nfixture failure\n```\n\n"
            "## Observation\n\nThe renderer fixture failed as expected.\n\n"
            "## Limitations\n\nSynthetic fixture only.\n",
            encoding="utf-8",
        )
        structured = {
            "brief.md": (
                "# Brief\n\n"
                f"- Base: `main@{PINNED_TEST_BASE_SHA}`\n"
                f"- Head: `topic@{PINNED_TEST_HEAD_SHA}`\n"
                "- Ref namespace: `refs/leview/sample-review/run-20260808/`\n"
                "- Base ref: `refs/leview/sample-review/run-20260808/base`\n"
                "- Head ref: `refs/leview/sample-review/run-20260808/head`\n"
                f"- Expected base ref SHA: `{PINNED_TEST_BASE_SHA}`\n"
                f"- Expected head ref SHA: `{PINNED_TEST_HEAD_SHA}`\n"
                f"- Owned worktree: `{self.root / 'worktrees' / 'sample-review'}`\n"
                f"- Status command: `{leview.CANONICAL_STATUS_COMMAND}`\n\n"
                "## Initial git status\n\n```text\n<clean>\n```\n\n"
                "## Final git status\n\n```text\n<clean>\n```\n"
            ),
            "reviewer-a.md": self.reviewer_record("Reviewer A"),
            "reviewer-b.md": self.reviewer_record("Reviewer B"),
            "cross-review-a.md": self.cross_review_record("Cross A", "B"),
            "cross-review-b.md": self.cross_review_record("Cross B", "A"),
            "adjudication.md": (
                "# Adjudication\n\n## Accepted findings\n\nR001.\n\n"
                "## Rejected or merged\n\nNone.\n\n"
                "## Issue accounting\n\n"
                "- R001: `1` - One renderer copy-safety defect.\n\n"
                "## Merge recommendation\n\n`request-changes`\n"
            ),
        }
        for name, content in structured.items():
            (self.folder / name).write_text(content, encoding="utf-8")
        fixture = base_review()
        github = fixture["review"]["target"]["github"]
        (self.folder / "target-metadata.md").write_text(
            leview.canonical_github_target_record(
                github["owner"],
                github["repository"],
                github["number"],
                fixture["review"]["target_url"],
                github["base_tip_sha"],
                github["head_sha"],
                github["changed_files"],
                github["additions"],
                github["deletions"],
            ),
            encoding="utf-8",
        )
        (self.folder / "tone" / "r001-tone-pair.md").write_text(
            tone_pair_record(fixture["findings"][0]),
            encoding="utf-8",
        )
        for round_number in (3, 4):
            for auditor in ("orchestrator", "reviewer-a", "reviewer-b"):
                self.write_round_record(
                    round_number,
                    auditor,
                    "orchestrator" if auditor == "orchestrator" else "reviewer",
                )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def reviewer_record(self, title: str) -> str:
        return (
            f"# {title}\n\n## Scope\n\nWhole diff.\n\n## Findings\n\n"
            "### F1. Copy source integrity\n\n"
            "- Severity: High\n"
            "- Scope: PR-INTRODUCED\n"
            "- Location: client/review.go:42\n"
            "- Side: HEAD\n"
            "- Verification: REPRODUCED\n"
            "- Finding: Copy source can be corrupted.\n"
            "- Impact: Posted guidance changes meaning.\n"
            "- Evidence: The retained renderer probe fails.\n"
            "- Fix direction: Escape the source exactly.\n"
            "- Regression: Assert byte-identical copy output.\n\n"
            "## Clean categories\n\nNo additional issues.\n\n"
            "## Limitations\n\nSynthetic fixture only.\n"
        )

    def cross_review_record(self, title: str, opposing_prefix: str) -> str:
        return (
            f"# {title}\n\n## Verdicts\n\n### {opposing_prefix}1. Copy source integrity\n\n"
            "- Verdict: AGREE\n"
            "- Factual reasoning: The retained renderer evidence supports the candidate.\n"
            "- Severity reasoning: Copy corruption warrants the reported high severity.\n"
            "- Scope reasoning: The changed renderer introduces this behavior.\n"
            "- Evidence still needed: No additional evidence is needed for adjudication.\n\n"
            "## Most valuable\n\nR001 protects copy fidelity.\n\n"
            "## Drop or downgrade\n\nNone.\n"
        )

    def write_review(self, data: dict) -> None:
        (self.folder / "review.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
        )

    def write_tone_record(self, data: dict) -> None:
        (self.folder / "tone" / "r001-tone-pair.md").write_text(
            tone_pair_record(data["findings"][0]),
            encoding="utf-8",
        )

    def write_target_record(self, data: dict) -> None:
        github = data["review"]["target"]["github"]
        (self.folder / "target-metadata.md").write_text(
            leview.canonical_github_target_record(
                github["owner"],
                github["repository"],
                github["number"],
                data["review"]["target_url"],
                github["base_tip_sha"],
                github["head_sha"],
                github["changed_files"],
                github["additions"],
                github["deletions"],
            ),
            encoding="utf-8",
        )

    def test_build_is_deterministic_and_copy_safe(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        first = {name: (self.folder / name).read_bytes() for name in leview.rendered_outputs(data)}
        leview.build(self.folder)
        second = {name: (self.folder / name).read_bytes() for name in leview.rendered_outputs(data)}
        self.assertEqual(first, second)
        page = (self.folder / "index.html").read_text(encoding="utf-8")
        markdown = (self.folder / "review-comments.md").read_text(encoding="utf-8")
        self.assertEqual(page.count("</script>"), 1)
        self.assertIn("&lt;/script&gt;", page)
        self.assertIn('class="code-preview" aria-label="Pinned code context"', page)
        self.assertIn(f'<code title="Frozen review commit">{PINNED_TEST_HEAD_SHA}</code>', page)
        self.assertIn('<span class="code-line-number" aria-hidden="true">41</span>', page)
        self.assertIn('<span class="code-line-number" aria-hidden="true">42</span>', page)
        self.assertIn('<span class="code-line-number" aria-hidden="true">43</span>', page)
        self.assertIn("`</script>`", markdown)
        collector = TextareaCollector()
        collector.feed(page)
        self.assertEqual(collector.value("copy-r001-direct"), data["findings"][0]["direct"])
        self.assertEqual(collector.value("copy-r001-question"), data["findings"][0]["question"])
        leview.validate_generated(self.folder)

    def test_pinned_preview_does_not_follow_later_worktree_edits(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        original = (self.folder / "index.html").read_bytes()
        source = self.root / "client" / "review.go"
        source.write_text(
            source.read_text(encoding="utf-8").replace(
                "line 42 changed", "line 42 moved later"
            ),
            encoding="utf-8",
        )
        leview.validate_generated(self.folder)
        self.assertEqual((self.folder / "index.html").read_bytes(), original)
        page = original.decode("ascii")
        self.assertIn("line 42 changed", page)
        self.assertNotIn("line 42 moved later", page)

    def test_build_fails_if_the_artifact_path_is_rebound_mid_write(self) -> None:
        self.write_review(base_review())
        original_folder = self.folder.with_name("sample-review-original")
        original_atomic_write = leview.atomic_write_at
        swapped = False

        def interposed_write(*args, **kwargs):
            nonlocal swapped
            if not swapped:
                self.folder.rename(original_folder)
                self.folder.mkdir()
                swapped = True
            return original_atomic_write(*args, **kwargs)

        with mock.patch.object(leview, "atomic_write_at", side_effect=interposed_write):
            with self.assertRaisesRegex(leview.LeviewError, "path changed"):
                leview.build(self.folder)
        self.assertTrue(swapped)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_failed_atomic_write_retains_its_private_temporary_file(self) -> None:
        descriptor = os.open(self.folder, leview.secure_directory_flags())
        try:
            with mock.patch.object(
                leview.os,
                "replace",
                side_effect=OSError(errno.EIO, "synthetic publication failure"),
            ):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "cleanup intentionally skipped for temporary output",
                ):
                    leview.atomic_write_at(descriptor, "probe.txt", b"payload\n", 0o644)
        finally:
            os.close(descriptor)
        self.assertFalse((self.folder / "probe.txt").exists())
        retained = list(self.folder.glob(".probe.txt.*.tmp"))
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0].read_bytes(), b"payload\n")

    def test_atomic_write_never_reports_success_after_its_source_name_is_swapped(self) -> None:
        descriptor = os.open(self.folder, leview.secure_directory_flags())
        original_replace = leview.os.replace

        def interposed_replace(source_name, target_name, *, src_dir_fd, dst_dir_fd):
            trusted_name = source_name + ".trusted"
            os.rename(
                source_name,
                trusted_name,
                src_dir_fd=src_dir_fd,
                dst_dir_fd=src_dir_fd,
            )
            attacker = os.open(
                source_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
                dir_fd=src_dir_fd,
            )
            try:
                os.write(attacker, b"attacker\n")
            finally:
                os.close(attacker)
            return original_replace(
                source_name,
                target_name,
                src_dir_fd=src_dir_fd,
                dst_dir_fd=dst_dir_fd,
            )

        try:
            with mock.patch.object(
                leview.os,
                "replace",
                side_effect=interposed_replace,
            ):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "published output identity changed",
                ):
                    leview.atomic_write_at(
                        descriptor,
                        "source-swap.txt",
                        b"trusted\n",
                        0o644,
                    )
        finally:
            os.close(descriptor)
        self.assertEqual((self.folder / "source-swap.txt").read_bytes(), b"attacker\n")
        retained = list(self.folder.glob(".source-swap.txt.*.tmp.trusted"))
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0].read_bytes(), b"trusted\n")

    def test_stable_metadata_reads_reconstruct_short_chunks_and_reject_eof(self) -> None:
        metadata_path = self.root / "metadata-pointer"
        expected = b"gitdir: relative/git-directory\n"
        metadata_path.write_bytes(expected)
        parent = os.open(self.root, leview.secure_directory_flags())
        real_read = os.read

        def short_read(descriptor: int, size: int) -> bytes:
            return real_read(descriptor, min(size, 3))

        try:
            with mock.patch.object(leview.os, "read", side_effect=short_read):
                payload, _identity, _state = leview.read_stable_regular_at(
                    parent, metadata_path.name, "metadata fixture"
                )
            self.assertEqual(payload, expected)

            calls = 0

            def premature_eof(descriptor: int, size: int) -> bytes:
                nonlocal calls
                calls += 1
                if calls == 1:
                    return real_read(descriptor, min(size, 4))
                return b""

            with mock.patch.object(leview.os, "read", side_effect=premature_eof):
                with self.assertRaisesRegex(leview.LeviewError, "changed while reading"):
                    leview.read_stable_regular_at(
                        parent, metadata_path.name, "metadata fixture"
                    )
        finally:
            os.close(parent)

    def test_descriptor_ownership_survives_base_exceptions_after_open(self) -> None:
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")

        parent = os.open(self.root, leview.secure_directory_flags())
        baseline = len(list(descriptor_directory.iterdir()))
        try:
            with mock.patch.object(leview.os, "fstat", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    leview.open_directory_at(parent, "lreview", "root child")
            self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)
        finally:
            os.close(parent)

        with leview.ArtifactDirectory(self.folder) as access:
            baseline = len(list(descriptor_directory.iterdir()))
            real_fstat = os.fstat
            calls = 0

            def interrupted_fstat(descriptor: int):
                nonlocal calls
                calls += 1
                if calls == 3:
                    raise KeyboardInterrupt
                return real_fstat(descriptor)

            with mock.patch.object(leview.os, "fstat", side_effect=interrupted_fstat):
                with self.assertRaises(KeyboardInterrupt):
                    access.open_regular(
                        "evidence/r001-render.txt",
                        "interrupted artifact",
                    )
            self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)

        parent = os.open(self.folder, leview.secure_directory_flags())
        baseline = len(list(descriptor_directory.iterdir()))
        try:
            with mock.patch.object(leview.os, "fstat", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    leview.atomic_write_at(parent, "interrupted.txt", b"data", 0o644)
            self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)
        finally:
            os.close(parent)

    def test_markdown_and_html_expose_all_verification_evidence(self) -> None:
        data = base_review()
        command = "printf '```'\nprintf done"
        data["findings"][0]["verification"]["commands"] = [command]
        data["findings"][0]["verification"]["artifacts"] = [
            "evidence/probe source.go"
        ]
        markdown = leview.render_review_markdown(data)
        page = leview.render_review_html(data)
        self.assertIn(command, markdown)
        self.assertIn("````text\n" + command + "\n````", markdown)
        self.assertIn(
            r"[evidence\/probe source\.go](evidence/probe%20source.go)", markdown
        )
        self.assertIn("evidence/probe%20source.go", page)
        self.assertIn("printf &#x27;```&#x27;", page)
        self.assertIn(
            "<pre><code>printf &#x27;```&#x27;\nprintf done</code></pre>",
            page,
        )
        self.assertEqual(
            leview.markdown_fenced_text("line one\nline two\n"),
            "```text\nline one\nline two\n```",
        )
        self.assertEqual(
            leview.markdown_link_label("evidence/probe[1].txt"),
            r"evidence\/probe\[1\]\.txt",
        )
        injected = "evidence/**bold**_name_<img>.txt"
        escaped_label = leview.markdown_link_label(injected)
        self.assertEqual(
            leview.inline_markdown_plain_text(escaped_label),
            injected,
        )
        self.assertNotIn("<strong>", leview.render_inline(escaped_label))

    def test_empty_review_has_an_intentional_noncopying_state(self) -> None:
        data = base_review()
        data["findings"] = []
        data["review"]["validated_issues"] = 0
        data["review"]["verdict"] = "approve"
        page = leview.render_review_html(data)
        collector = TextareaCollector()
        collector.feed(page)
        self.assertEqual(leview.all_comments_markdown([], "direct"), "")
        self.assertEqual(collector.value("copy-all-direct"), "")
        self.assertEqual(collector.value("copy-all-question"), "")
        self.assertIn("No review comments", page)
        self.assertNotIn('id="no-filter-results"', page)
        self.assertEqual(page.count('title="No review comments are available to copy"'), 2)
        self.assertNotIn('class="finding"', page)

    def test_question_label_may_calibrate_to_evidence(self) -> None:
        data = base_review()
        data["findings"][0]["label"] = "todo"
        data["findings"][0]["question_label"] = "question"
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "todo:", "question:", 1
        )
        self.write_tone_record(data)
        self.write_review(data)
        leview.validate_review(data, self.folder)

    def test_three_styles_build_and_copy_without_research_narration(self) -> None:
        data = casual_review()
        self.write_tone_record(data)
        self.write_review(data)
        leview.build(self.folder)
        leview.validate_generated(self.folder)
        html_text = (self.folder / "index.html").read_text()
        collector = TextareaCollector()
        collector.feed(html_text)
        self.assertIn('<body data-view="casual">', html_text)
        self.assertIn('data-casual-label="question"', html_text)
        self.assertIn('finding.dataset.casualLabel === label', html_text)
        for style in ("direct", "question", "casual"):
            self.assertEqual(collector.value(f"copy-r001-{style}"), data["findings"][0][style])
            self.assertEqual(collector.value(f"copy-all-{style}"), leview.all_comments_markdown(data["findings"], style))
        self.assertIn("#### Casual style", (self.folder / "review-comments.md").read_text())

    def test_casual_is_digest_bound_and_cannot_drop_technical_content(self) -> None:
        data = casual_review()
        self.write_tone_record(data)
        data["findings"][0]["casual"] += " Extra wording."
        with self.assertRaisesRegex(leview.LeviewError, "bind the exact"):
            leview.validate_review(data, self.folder)
        data = casual_review()
        data["findings"][0]["casual"] = data["findings"][0]["casual"].replace("`</script>`", "the token")
        with self.assertRaisesRegex(leview.LeviewError, "casual phrasing drops Markdown code spans"):
            leview.validate_review(data, self.folder)
        data = casual_review()
        for key in ("direct", "question"):
            data["findings"][0][key] += " See [design](https://example.com/design)."
        with self.assertRaisesRegex(leview.LeviewError, "casual phrasing drops Markdown link targets"):
            leview.validate_review(data, self.folder)

    def test_casual_cannot_harden_labels_or_bypass_blocking_verdict(self) -> None:
        data = casual_review()
        data["findings"][0]["label"] = "suggestion"
        data["findings"][0]["question_label"] = "suggestion"
        data["findings"][0]["casual_label"] = "todo"
        with self.assertRaisesRegex(leview.LeviewError, "casual_label may not harden"):
            leview.validate_review(data, self.folder)
        data = casual_review()
        data["review"]["verdict"] = "approve"
        self.write_tone_record(data)
        with self.assertRaises(leview.LeviewError):
            leview.validate_review(data, self.folder)

    def test_schema7_keeps_evidence_and_source_only_limitations(self) -> None:
        data = casual_review()
        finding = data["findings"][0]
        finding["verification"]["record"] = None
        with self.assertRaisesRegex(leview.LeviewError, "evidence record|requires.*record"):
            leview.validate_review(data, self.folder)
        finding["verification"]["status"] = "source-verified"
        with self.assertRaisesRegex(leview.LeviewError, "runtime limitation"):
            leview.validate_review(data, self.folder)
        for key in ("direct", "question", "casual"):
            finding[key] += " I haven't exercised this failure path."
        self.write_tone_record(data)
        leview.validate_review(data, self.folder)
        for limitation in ("I couldn't run this on Windows.", "I could not run this on Windows."):
            with self.subTest(limitation=limitation):
                for key in ("direct", "question", "casual"):
                    finding[key] = finding[key].replace("I haven't exercised this failure path.", limitation)
                self.write_tone_record(data)
                leview.validate_review(data, self.folder)
                for key in ("direct", "question", "casual"):
                    finding[key] = finding[key].replace(limitation, "I haven't exercised this failure path.")
        finding["casual"] += " I reproduced it."
        with self.assertRaisesRegex(leview.LeviewError, "may not claim observed execution"):
            leview.validate_review(data, self.folder)

    def test_schema7_cannot_hide_a_material_limit_in_metadata(self) -> None:
        data = casual_review()
        for key in ("direct", "question"):
            data["findings"][0][key] += " I did not run this on Windows."
        with self.assertRaisesRegex(leview.LeviewError, "retain manual verification limitations"):
            leview.validate_review(data, self.folder)

    def test_schema7_nonbehavioral_prose_needs_no_runtime_disclaimer(self) -> None:
        data = casual_review()
        finding = data["findings"][0]
        finding["verification"].update(status="source-verified", claim_kind="non-behavioral", record=None, commands=[])
        finding["label"] = finding["question_label"] = finding["casual_label"] = "nitpick"
        finding["verification"]["summary"] = "The README spells success as sucess; this is a prose-only correction with no runtime claim."
        finding["direct"] = "nitpick: Correct `sucess` to `success` in this sentence."
        finding["question"] = "nitpick: Could we correct `sucess` to `success` in this sentence?"
        finding["casual"] = "nitpick: Small typo here: `sucess` should be `success`."
        data["review"]["status"] = "draft"
        self.write_tone_record(data)
        leview.validate_review(data, self.folder)
        finding["verification"]["claim_kind"] = "behavioral"
        with self.assertRaisesRegex(leview.LeviewError, "runtime limitation"):
            leview.validate_review(data, self.folder)

    def test_schema7_claim_kind_is_required_exact_and_tone_bound(self) -> None:
        data = casual_review()
        self.write_tone_record(data)
        data["findings"][0]["verification"]["claim_kind"] = "non-behavioral"
        with self.assertRaisesRegex(leview.LeviewError, "bind the exact"):
            leview.validate_review(data, self.folder)
        for invalid in (None, True, "", "NON-BEHAVIORAL", "documentation"):
            with self.subTest(value=invalid):
                data = casual_review()
                data["findings"][0]["verification"]["claim_kind"] = invalid
                with self.assertRaises(leview.LeviewError):
                    leview.validate_review(data, self.folder)
        data = casual_review()
        del data["findings"][0]["verification"]["claim_kind"]
        with self.assertRaises(leview.LeviewError):
            leview.validate_review(data, self.folder)

    def test_new_tone_metadata_names_do_not_reserve_legacy_section_prose(self) -> None:
        for schema, factory in ((6, base_review), (7, casual_review)):
            for line in ("Claim kind: A renderer behavior with a copied-output regression.",
                         "Casual SHA256: This legacy prose is not a canonical digest field."):
                with self.subTest(schema=schema, line=line):
                    data = factory()
                    record = tone_pair_record(data["findings"][0]).replace(
                        "## Behavior\n\n", "## Behavior\n\n" + line + "\n\n", 1
                    )
                    (self.folder / "tone/r001-tone-pair.md").write_text(record, encoding="ascii")
                    if schema == 6:
                        leview.validate_review(data, self.folder)
                    else:
                        with self.assertRaisesRegex(leview.LeviewError, "must not repeat or conflict"):
                            leview.validate_review(data, self.folder)

    def test_schema7_casual_markdown_is_validated_and_required(self) -> None:
        data = casual_review()
        del data["findings"][0]["casual"]
        with self.assertRaises(leview.LeviewError):
            leview.validate_review(data, self.folder)
        for suffix in (" <script>bad()</script>", " `unclosed", " [bad](javascript:alert)"):
            with self.subTest(suffix=suffix):
                data = casual_review()
                data["findings"][0]["casual"] += suffix
                with self.assertRaises(leview.LeviewError):
                    leview.validate_review(data, self.folder)

    def test_schema7_empty_review_has_no_copyable_casual_comments(self) -> None:
        data = casual_review()
        data["findings"] = []
        data["review"]["validated_issues"] = 0
        data["review"]["status"] = "draft"
        data["review"]["verdict"] = "approve"
        self.write_review(data)
        leview.build(self.folder)
        collector = TextareaCollector()
        html_text = (self.folder / "index.html").read_text()
        collector.feed(html_text)
        self.assertEqual(collector.value("copy-all-casual"), "")
        self.assertIn('data-copy-message="Copied all casual comments" disabled', html_text)

    def test_alternative_label_may_not_harden_to_todo(self) -> None:
        data = base_review()
        data["findings"][0]["label"] = "suggestion"
        data["findings"][0]["direct"] = data["findings"][0]["direct"].replace(
            "todo:", "suggestion:", 1
        )
        with self.assertRaisesRegex(leview.LeviewError, "may not harden"):
            leview.validate_review(data, self.folder)

    def test_question_variant_must_open_as_a_question(self) -> None:
        data = base_review()
        data["findings"][0]["question"] = (
            "todo: This opening is declarative.\n\nCould we preserve `</script>` and "
            "````three```ticks```` when copying <review> text?"
        )
        with self.assertRaisesRegex(leview.LeviewError, "must open with a genuine question"):
            leview.validate_review(data, self.folder)

    def test_rejects_mismatched_code_spans(self) -> None:
        data = base_review()
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "`</script>`", "`different`"
        )
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown code spans"):
            leview.validate_review(data, self.folder)

    def test_question_variant_may_add_supporting_code_and_links(self) -> None:
        data = base_review()
        data["findings"][0]["question"] += (
            "\n\nSee `supporting-symbol` in [the design note](https://example.com/design)."
        )
        self.write_tone_record(data)
        leview.validate_review(data, self.folder)

    def test_complete_tone_pair_requires_digest_bound_semantic_adjudication(self) -> None:
        data = base_review()
        data["findings"][0]["question"] = (
            "todo: Could we preserve `</script>`, ````three```ticks````, and `<review>`?\n\n"
            "I reproduced the renderer behavior with the retained command."
        )
        with self.assertRaisesRegex(leview.LeviewError, "bind the exact direct/question text"):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["tone_pair_record"] = None
        with self.assertRaisesRegex(leview.LeviewError, "semantic tone-pair adjudication"):
            leview.validate_review(data, self.folder)

        data = base_review()
        incomplete = tone_pair_record(data["findings"][0]).split("## Regression", 1)[0]
        (self.folder / "tone" / "r001-tone-pair.md").write_text(
            incomplete,
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must contain ## Regression"):
            leview.validate_review(data, self.folder)

    def test_tone_pair_metadata_is_exact_and_forbidden_in_semantic_sections(self) -> None:
        data = base_review()
        canonical = tone_pair_record(data["findings"][0])
        metadata_lines = (
            "- Finding: `R999`",
            "- Direct SHA256: `" + "0" * 64 + "`",
            "- Question SHA256: `" + "1" * 64 + "`",
            "- Verdict: `NOT-EQUIVALENT`",
            "Verdict: `NOT-EQUIVALENT`",
        )
        for metadata_line in metadata_lines:
            with self.subTest(metadata=metadata_line):
                altered = canonical.replace(
                    "## Behavior\n\n",
                    "## Behavior\n\n" + metadata_line + "\n\n",
                    1,
                )
                (self.folder / "tone" / "r001-tone-pair.md").write_text(
                    altered,
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "must not repeat or conflict with tone-pair metadata",
                ):
                    leview.validate_review(data, self.folder)

        extra_preamble_spacing = canonical.replace(
            "\n\n## Behavior\n",
            "\n\n\n## Behavior\n",
            1,
        )
        (self.folder / "tone" / "r001-tone-pair.md").write_text(
            extra_preamble_spacing,
            encoding="utf-8",
        )
        with self.assertRaisesRegex(
            leview.LeviewError,
            "exact canonical tone-pair metadata preamble",
        ):
            leview.validate_review(data, self.folder)

    def test_question_variant_may_not_drop_a_direct_link_target(self) -> None:
        data = base_review()
        data["findings"][0]["direct"] += " See [the design](https://example.com/design)."
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown link targets"):
            leview.validate_review(data, self.folder)

    def test_textarea_closing_text_is_escaped_and_copy_safe(self) -> None:
        data = base_review()
        data["findings"][0]["direct"] += "\n\nPreserve `</textarea>`."
        data["findings"][0]["question"] += "\n\nPreserve `</textarea>`."
        self.write_tone_record(data)
        self.write_review(data)
        leview.build(self.folder)
        page = (self.folder / "index.html").read_text(encoding="utf-8")
        collector = TextareaCollector()
        collector.feed(page)
        self.assertIn("&lt;/textarea&gt;", page)
        self.assertEqual(collector.value("copy-r001-direct"), data["findings"][0]["direct"])

    def test_inline_code_delimiters_require_an_exact_run_length(self) -> None:
        spans = leview.inline_code_spans("Use `one``two` as one code span.")
        self.assertEqual(dict(spans), {"one``two": 1})
        self.assertIn("<code>one``two</code>", leview.render_inline("Use `one``two` now."))

    def test_rejects_traversing_location_and_evidence_paths(self) -> None:
        data = base_review()
        data["findings"][0]["location"]["path"] = "../secret.go"
        with self.assertRaisesRegex(leview.LeviewError, "non-traversing"):
            leview.validate_review(data, self.folder)
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = ["../../secret.txt"]
        with self.assertRaisesRegex(leview.LeviewError, "non-traversing"):
            leview.validate_review(data, self.folder)

    def test_evidence_must_live_under_evidence(self) -> None:
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = ["brief.md"]
        with self.assertRaisesRegex(leview.LeviewError, "must live under evidence"):
            leview.validate_review(data, self.folder)

    def test_finding_evidence_lists_and_validation_work_are_bounded(self) -> None:
        extra = self.folder / "evidence" / "extra.txt"
        extra.write_text("small evidence\n", encoding="utf-8")
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = [
            "evidence/extra.txt",
            "evidence/extra.txt",
        ]
        with self.assertRaisesRegex(leview.LeviewError, "duplicate paths"):
            leview.validate_review(data, self.folder)

        data = base_review()
        with mock.patch.object(leview, "MAX_FINDING_COMMANDS", 0):
            with self.assertRaisesRegex(leview.LeviewError, "at most 0"):
                leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["verification"]["commands"] = (
            ["echo bounded"] * leview.MAX_FINDING_COMMANDS + [object()]
        )
        with self.assertRaisesRegex(
            leview.LeviewError,
            f"at most {leview.MAX_FINDING_COMMANDS}",
        ):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = (
            ["evidence/extra.txt"] * leview.MAX_FINDING_ARTIFACTS + [object()]
        )
        with self.assertRaisesRegex(
            leview.LeviewError,
            f"at most {leview.MAX_FINDING_ARTIFACTS}",
        ):
            leview.validate_review(data, self.folder)

        budget = leview.TextArtifactBudget()
        record = "evidence/r001-render.txt"
        size = (self.folder / record).stat().st_size
        with mock.patch.object(leview, "MAX_REFERENCED_TEXT_BYTES", size):
            first = leview.required_text_artifact(
                self.folder, record, "fixture", budget=budget
            )
            self.assertEqual(
                leview.required_text_artifact(
                    self.folder, record, "fixture", budget=budget
                ),
                first,
            )
            with self.assertRaisesRegex(leview.LeviewError, "aggregate limit"):
                leview.required_text_artifact(
                    self.folder,
                    "evidence/extra.txt",
                    "fixture",
                    budget=budget,
                )

    def test_finding_cap_rejects_before_any_git_work(self) -> None:
        data = base_review()
        data["findings"] = [{}] * (leview.MAX_FINDINGS + 1)
        provider_calls = len(self.github_provider_calls)
        with (
            mock.patch.object(leview, "run_git") as git_run,
            mock.patch.object(leview.subprocess, "Popen") as git_popen,
            self.assertRaisesRegex(
                leview.LeviewError,
                f"findings may contain at most {leview.MAX_FINDINGS}",
            ),
        ):
            leview.validate_review(data, self.folder)
        git_run.assert_not_called()
        git_popen.assert_not_called()
        self.assertEqual(len(self.github_provider_calls), provider_calls)

    def test_relative_paths_reject_aliases_before_evidence_deduplication(self) -> None:
        for alias in (
            "evidence//r001-render.txt",
            "evidence/./r001-render.txt",
            "evidence/r001-render.txt/",
        ):
            with self.subTest(alias=alias), self.assertRaisesRegex(
                leview.LeviewError,
                "canonical relative path",
            ):
                leview.relative_path(alias, "fixture")

        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = [
            "evidence//r001-render.txt"
        ]
        with self.assertRaisesRegex(leview.LeviewError, "canonical relative path"):
            leview.validate_review(data, self.folder)

    def test_rejects_unverified_blocker_and_allows_a_question(self) -> None:
        data = base_review()
        data["findings"][0]["verification"]["status"] = "not-reproduced"
        data["findings"][0]["verification"]["commands"] = []
        data["findings"][0]["verification"]["record"] = None
        data["findings"][0]["direct"] = data["findings"][0]["direct"].replace(
            " I reproduced the renderer behavior with the retained command.", ""
        )
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "\n\nI reproduced the renderer behavior with the retained command.", ""
        )
        with self.assertRaisesRegex(leview.LeviewError, "may not be a todo"):
            leview.validate_review(data, self.folder)
        data = base_review()
        data["findings"][0]["label"] = "question"
        data["findings"][0]["question_label"] = "question"
        data["findings"][0]["direct"] = data["findings"][0]["direct"].replace(
            "todo:", "question:", 1
        )
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "todo:", "question:", 1
        )
        data["findings"][0]["verification"]["status"] = "not-reproduced"
        data["findings"][0]["verification"]["commands"] = []
        data["findings"][0]["verification"]["record"] = None
        data["findings"][0]["verification"]["artifacts"] = []
        data["findings"][0]["direct"] = data["findings"][0]["direct"].replace(
            " I reproduced the renderer behavior with the retained command.", ""
        )
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "\n\nI reproduced the renderer behavior with the retained command.", ""
        )
        data["review"]["verdict"] = "comment"
        data["review"]["status"] = "draft"
        with self.assertRaisesRegex(leview.LeviewError, "must disclose"):
            leview.validate_review(data, self.folder)
        data["findings"][0]["direct"] += " I did not reproduce this path."
        data["findings"][0]["question"] += "\n\nI did not reproduce this path."
        self.write_tone_record(data)
        leview.validate_review(data, self.folder)

    def test_link_titles_cannot_supply_manual_verification_disclosure(self) -> None:
        data = base_review()
        hidden_claim = (
            '[proof](https://example.com/proof '
            '"I reproduced the renderer behavior with the retained command.")'
        )
        data["findings"][0]["direct"] = data["findings"][0]["direct"].replace(
            " I reproduced the renderer behavior with the retained command.",
            " " + hidden_claim,
        )
        data["findings"][0]["question"] = data["findings"][0]["question"].replace(
            "\n\nI reproduced the renderer behavior with the retained command.",
            "\n\n" + hidden_claim,
        )
        with self.assertRaisesRegex(leview.LeviewError, "must disclose observed evidence"):
            leview.validate_review(data, self.folder)

    def test_link_titles_cannot_supply_round_limitations(self) -> None:
        data = base_review()
        auditor = data["review"]["clean_rounds"][0]["auditors"][1]
        limitation = "No Windows runtime was available."
        auditor["limitations"] = [limitation]
        path = self.folder / auditor["artifact"]
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "## Limitations\n\nNone.",
                "## Limitations\n\n"
                f'[details](https://example.com/details "{limitation}")',
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "omits limitation"):
            leview.validate_review(data, self.folder)

    def test_complete_review_requires_two_shared_clean_rounds(self) -> None:
        data = base_review()
        data["review"]["clean_rounds"][-1]["auditors"][0]["result"] = "dirty"
        data["review"]["clean_rounds"][-1]["auditors"][0]["candidates"] = 1
        with self.assertRaisesRegex(leview.LeviewError, "every active auditor"):
            leview.validate_review(data)
        data = base_review()
        data["review"]["clean_rounds"][-1]["auditors"] = data["review"]["clean_rounds"][-1]["auditors"][:2]
        data["review"]["artifact_manifest"].remove(
            "rounds/round-04-reviewer-a.md"
        )
        with self.assertRaisesRegex(leview.LeviewError, "same active auditors"):
            leview.validate_review(data)

    def test_complete_review_requires_consecutive_rounds_and_package(self) -> None:
        data = base_review()
        data["review"]["clean_rounds"][-1]["round"] = 5
        for auditor in data["review"]["clean_rounds"][-1]["auditors"]:
            old = self.folder / auditor["artifact"]
            auditor["artifact"] = auditor["artifact"].replace("round-04-", "round-05-")
            new = self.folder / auditor["artifact"]
            new.write_text(
                old.read_text(encoding="utf-8").replace("# Round 4", "# Round 5"),
                encoding="utf-8",
            )
            old.unlink()
        data["review"]["artifact_manifest"] = sorted(
            path.replace("round-04-", "round-05-")
            for path in data["review"]["artifact_manifest"]
        )
        with self.assertRaisesRegex(leview.LeviewError, "round numbers must be consecutive"):
            leview.validate_review(data, self.folder)

    def test_round_artifacts_are_unique_and_bound_to_structured_records(self) -> None:
        data = base_review()
        data["review"]["clean_rounds"][0]["auditors"][1]["artifact"] = (
            data["review"]["clean_rounds"][0]["auditors"][0]["artifact"]
        )
        with self.assertRaisesRegex(leview.LeviewError, "artifact must be"):
            leview.validate_review(data, self.folder)
        data = base_review()
        path = self.folder / "rounds" / "round-03-reviewer-a.md"
        original = path.read_text(encoding="utf-8")
        path.write_text("# Placeholder\n", encoding="utf-8")
        with self.assertRaisesRegex(leview.LeviewError, "canonical metadata block"):
            leview.validate_review(data, self.folder)
        path.write_text(original, encoding="utf-8")
        data = base_review()
        (self.folder / "cross-review-b.md").unlink()
        with self.assertRaisesRegex(leview.LeviewError, "missing artifact cross-review-b.md"):
            leview.validate_review(data, self.folder)

    def test_reproduction_requires_structured_evidence(self) -> None:
        data = base_review()
        data["findings"][0]["verification"]["record"] = None
        with self.assertRaisesRegex(leview.LeviewError, "structured evidence record"):
            leview.validate_review(data, self.folder)

    def test_evidence_exit_status_rejects_hidden_unconsumed_bytes(self) -> None:
        record = (self.folder / "evidence" / "r001-render.txt").read_text(
            encoding="utf-8"
        )
        record = record.replace(
            "- Command 1: `1`\n",
            "- Command 1: `1`\n"
            "[hidden-status]: https://example.com/hidden\n",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Exit status.*unconsumed"):
            leview.validate_evidence_record(
                record,
                ["go test ./client -run TestReview"],
                "fixture",
            )

    def test_evidence_exit_status_uses_exact_contiguous_decimal_grammar(self) -> None:
        record = (
            "# Evidence\n\n"
            "## Commands\n\n"
            "### Command 1\n\n```bash\nfirst\n```\n\n"
            "### Command 2\n\n```bash\nsecond\n```\n\n"
            "## Exit status\n\n{statuses}\n\n"
            "## Output\n\n"
            "### Command 1\n\n```text\nfirst output\n```\n\n"
            "### Command 2\n\n```text\nsecond output\n```\n\n"
            "## Observation\n\nBoth commands produced observed output.\n\n"
            "## Limitations\n\nSynthetic fixture only.\n"
        )
        canonical = "- Command 1: `1`\n- Command 2: `0`"
        leview.validate_evidence_record(
            record.format(statuses=canonical),
            ["first", "second"],
            "fixture",
        )

        for statuses in (
            "- Command 1: `1`\n\n- Command 2: `0`",
            "- Command 1: `1`\n \n- Command 2: `0`",
        ):
            with self.subTest(statuses=statuses), self.assertRaisesRegex(
                leview.LeviewError,
                "Exit status.*unconsumed or malformed",
            ):
                leview.validate_evidence_record(
                    record.format(statuses=statuses),
                    ["first", "second"],
                    "fixture",
                )

        with self.assertRaisesRegex(
            leview.LeviewError,
            "Exit status.*invalid process exit status",
        ):
            leview.validate_evidence_record(
                record.format(
                    statuses="- Command 1: `01`\n- Command 2: `0`"
                ),
                ["first", "second"],
                "fixture",
            )

    def test_source_verified_copy_discloses_basis_and_runtime_limitation(self) -> None:
        data = base_review()
        finding = data["findings"][0]
        finding["verification"]["status"] = "source-verified"
        finding["verification"]["commands"] = []
        finding["verification"]["record"] = None
        finding["direct"] = (
            "todo: Pinned source shows that copy output changes `</script>`. Preserve it exactly."
        )
        finding["question"] = (
            "todo: Could we preserve `</script>` exactly?\n\n"
            "Pinned source shows that copy output changes it."
        )
        with self.assertRaisesRegex(leview.LeviewError, "runtime limitation"):
            leview.validate_review(data, self.folder)

        finding["direct"] += " I did not run this path."
        finding["question"] += " I did not run this path."
        self.write_tone_record(data)
        leview.validate_review(data, self.folder)

    def test_rejects_bool_for_integer_fields(self) -> None:
        for mutate in (
            lambda data: data.update(schema_version=True),
            lambda data: data["review"].update(validated_issues=True),
            lambda data: data["findings"][0]["location"].update(line=True),
            lambda data: data["review"]["clean_rounds"][0].update(round=True),
        ):
            data = base_review()
            mutate(data)
            with self.assertRaises(leview.LeviewError):
                leview.validate_review(data, self.folder)

    def test_rejects_windows_absolute_and_external_symlink_artifacts(self) -> None:
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = ["C:/outside.txt"]
        with self.assertRaisesRegex(leview.LeviewError, "non-traversing"):
            leview.validate_review(data, self.folder)
        outside = self.root / "outside.txt"
        outside.write_text("secret\n", encoding="utf-8")
        link = self.folder / "evidence" / "external.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = ["evidence/external.txt"]
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.validate_review(data, self.folder)

    def test_rejects_internal_evidence_symlink(self) -> None:
        link = self.folder / "evidence" / "internal.txt"
        try:
            link.symlink_to(self.folder / "brief.md")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        data = base_review()
        data["findings"][0]["verification"]["artifacts"] = ["evidence/internal.txt"]
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.validate_review(data, self.folder)

    def test_artifact_manifest_is_exact_ascii_and_rejects_unknown_entries(self) -> None:
        data = base_review()
        (self.folder / "unlisted.md").write_text("# Unlisted\n", encoding="utf-8")
        with self.assertRaisesRegex(leview.LeviewError, "unmanifested: unlisted.md"):
            leview.validate_review(data, self.folder)

        data = base_review()
        path = self.folder / "non-ascii.md"
        path.write_text("# Non-ASCII \u2192\n", encoding="utf-8")
        data["review"]["artifact_manifest"] = sorted(
            [*data["review"]["artifact_manifest"], "non-ascii.md", "unlisted.md"]
        )
        with self.assertRaisesRegex(leview.LeviewError, "must be ASCII-clean"):
            leview.validate_review(data, self.folder)

    def test_artifact_tree_rejects_special_and_unknown_directory_entries(self) -> None:
        fifo = self.folder / "unexpected-fifo"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(leview.LeviewError, "special filesystem entries"):
            leview.validate_review(base_review(), self.folder)

        fifo.unlink()
        mystery = self.folder / "mystery"
        mystery.mkdir()
        (mystery / "record.md").write_text("# Mystery\n", encoding="utf-8")
        data = base_review()
        data["review"]["artifact_manifest"] = sorted(
            [*data["review"]["artifact_manifest"], "mystery/record.md"]
        )
        with self.assertRaisesRegex(leview.LeviewError, "unknown directory"):
            leview.validate_review(data, self.folder)

    def test_artifact_tree_snapshot_rejects_mid_validation_mutation(self) -> None:
        generated = self.folder / "server.py"
        generated.write_text("before\n", encoding="utf-8")
        original = leview.validate_pinned_revisions

        def interposed(*args, **kwargs):
            original(*args, **kwargs)
            generated.write_text("after\n", encoding="utf-8")

        with mock.patch.object(leview, "validate_pinned_revisions", side_effect=interposed):
            with self.assertRaisesRegex(leview.LeviewError, "tree changed during validation"):
                leview.validate_review(base_review(), self.folder)

    def test_artifact_snapshot_rejects_root_entry_added_after_names_are_read(self) -> None:
        original_scandir = leview.os.scandir
        root_identity = leview.filesystem_identity(self.folder.stat())
        root_snapshots = 0
        injected = False

        @contextmanager
        def interposed_scandir(directory_descriptor):
            nonlocal injected, root_snapshots
            with original_scandir(directory_descriptor) as entries:
                names = list(entries)
            if leview.filesystem_identity(os.fstat(directory_descriptor)) != root_identity:
                yield iter(names)
                return
            root_snapshots += 1
            if root_snapshots == 2:
                extra = os.open(
                    "unexpected.txt",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o644,
                    dir_fd=directory_descriptor,
                )
                os.close(extra)
                injected = True
            yield iter(names)

        with mock.patch.object(
            leview.os,
            "scandir",
            side_effect=interposed_scandir,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "artifact root changed during enumeration",
            ):
                leview.validate_review(base_review(), self.folder)
        self.assertTrue(injected)
        self.assertTrue((self.folder / "unexpected.txt").is_file())

    def test_artifact_snapshot_stops_enumeration_at_the_global_entry_limit(self) -> None:
        consumed = 0

        class BoundedProbe:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def __iter__(self):
                return self

            def __next__(self):
                nonlocal consumed
                consumed += 1
                if consumed > leview.MAX_DURABLE_ARTIFACTS + 1:
                    raise AssertionError("artifact enumeration exceeded its hard ceiling")
                return SimpleNamespace(name=f"entry-{consumed:05d}")

        descriptor = os.open(self.folder, leview.secure_directory_flags())
        try:
            with mock.patch.object(leview.os, "scandir", return_value=BoundedProbe()):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    f"artifact tree exceeds {leview.MAX_DURABLE_ARTIFACTS} entries",
                ):
                    leview.snapshot_open_directory_tree(descriptor, "bounded fixture")
        finally:
            os.close(descriptor)
        self.assertEqual(consumed, leview.MAX_DURABLE_ARTIFACTS + 1)

    def test_artifact_snapshot_stops_at_the_per_directory_limit(self) -> None:
        consumed = 0
        exited = False

        class BoundedProbe:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                nonlocal exited
                exited = True

            def __iter__(self):
                return self

            def __next__(self):
                nonlocal consumed
                consumed += 1
                if consumed > 4:
                    raise AssertionError("directory enumeration exceeded its hard ceiling")
                return SimpleNamespace(name=f"entry-{consumed}")

        descriptor = os.open(self.folder, leview.secure_directory_flags())
        try:
            with (
                mock.patch.object(leview, "MAX_ARTIFACT_DIRECTORY_ENTRIES", 3),
                mock.patch.object(leview, "MAX_DURABLE_ARTIFACTS", 100),
                mock.patch.object(leview.os, "scandir", return_value=BoundedProbe()),
            ):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "one artifact directory exceeds 3 entries",
                ):
                    leview.snapshot_open_directory_tree(descriptor, "bounded fixture")
        finally:
            os.close(descriptor)
        self.assertEqual(consumed, 4)
        self.assertTrue(exited)

    def test_artifact_snapshot_closes_scandir_on_baseexception(self) -> None:
        exited = False

        class SyntheticBaseException(BaseException):
            pass

        class InterruptedProbe:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                nonlocal exited
                exited = True

            def __iter__(self):
                return self

            def __next__(self):
                raise SyntheticBaseException("interrupt directory enumeration")

        descriptor = os.open(self.folder, leview.secure_directory_flags())
        try:
            with mock.patch.object(
                leview.os,
                "scandir",
                return_value=InterruptedProbe(),
            ):
                with self.assertRaises(SyntheticBaseException):
                    leview.snapshot_open_directory_tree(descriptor, "interrupted fixture")
        finally:
            os.close(descriptor)
        self.assertTrue(exited)

    def test_unreferenced_later_round_cannot_hide_a_dirty_candidate(self) -> None:
        self.write_round_record(5, "reviewer-a", "reviewer")
        path = self.folder / "rounds" / "round-05-reviewer-a.md"
        content = path.read_text(encoding="utf-8")
        content = content.replace("- Candidates: `0`", "- Candidates: `1`")
        content = content.replace("- Result: `clean`", "- Result: `dirty`")
        content = content.replace(
            "## Candidates\n\nNone.\n\n## Adjudication\n\nNone.",
            "## Candidates\n\n### Candidate 1\n\nLater issue.\n\n"
            "## Adjudication\n\n### Candidate 1\n\n"
            "- Verdict: ACCEPTED\n- Reason: This candidate is actionable.",
        )
        path.write_text(content, encoding="utf-8")
        data = base_review()
        data["review"]["artifact_manifest"] = sorted(
            [*data["review"]["artifact_manifest"], "rounds/round-05-reviewer-a.md"]
        )
        with self.assertRaisesRegex(leview.LeviewError, "unreferenced round files"):
            leview.validate_review(data, self.folder)

    def test_evidence_href_is_percent_encoded(self) -> None:
        self.assertEqual(
            leview.artifact_href("evidence/proof#one?.txt"),
            "evidence/proof%23one%3F.txt",
        )

    def test_fence_close_requires_a_clean_closing_line(self) -> None:
        rendered = leview.render_markdown_blocks("```\ninside\n```trailing content\nafter\n```")
        self.assertIn("```trailing content", rendered)
        self.assertIn("after", rendered)

    def test_evidence_fences_require_exact_bounded_indentation_and_language(self) -> None:
        for indentation in ("", " ", "  ", "   "):
            with self.subTest(indentation=len(indentation)):
                self.assertEqual(
                    leview.evidence_fenced_payload(
                        f"{indentation}```bash\ncommand\n{indentation}```",
                        "fixture",
                        allowed_languages={"bash"},
                    ),
                    "command",
                )

        for invalid in (
            "    ```bash\ncommand\n    ```",
            "\t```bash\ncommand\n\t```",
            " ```bash\ncommand\n  ```",
            "``` Bash\ncommand\n```",
            "```bash \ncommand\n```",
        ):
            with self.subTest(invalid=repr(invalid)), self.assertRaises(
                leview.LeviewError
            ):
                leview.evidence_fenced_payload(
                    invalid,
                    "fixture",
                    allowed_languages={"bash"},
                )

    def test_failed_init_does_not_leave_a_slug_folder(self) -> None:
        root = self.root / "init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="broken-review",
            title="not ASCII \u2192",
            subtitle="",
            repository="",
            target_url="",
            base="",
            head="",
        )
        with self.assertRaisesRegex(leview.LeviewError, "ASCII-clean"):
            leview.init_artifact(args)
        self.assertFalse((root / "lreview" / "broken-review").exists())

    def test_valid_init_installs_a_complete_draft_atomically(self) -> None:
        root = self.root / "valid-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="fresh-review",
            title="Fresh review",
            subtitle="Draft fixture",
            repository="example/repo",
            target_url="https://example.com/pull/2",
            base="main@abc",
            head="topic@def",
        )
        folder = leview.init_artifact(args)
        self.assertEqual(folder, root / "lreview" / "fresh-review")
        self.assertEqual(
            {path.name for path in folder.iterdir()},
            {
                "evidence",
                "rounds",
                "tone",
                "licenses",
                "review.json",
                "review-comments.md",
                "index.html",
                "server.py",
            },
        )
        self.assertEqual(
            {path.name for path in (folder / "licenses").iterdir()},
            {"APL.txt", "BSL.txt"},
        )
        leview.validate_generated(folder)
        self.assertFalse(any(folder.parent.glob(".fresh-review-*")))

    def test_rejects_non_ascii_review_text(self) -> None:
        data = base_review()
        data["review"]["summary"] = "Unicode arrow: \u2192"
        with self.assertRaisesRegex(leview.LeviewError, "ASCII-clean"):
            leview.validate_review(data, self.folder)

    def test_review_and_structured_records_require_literal_lf_bytes(self) -> None:
        data = base_review()
        self.write_review(data)
        review_path = self.folder / "review.json"
        review_path.write_bytes(review_path.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(leview.LeviewError, "must use LF newlines"):
            leview.load_review(self.folder)

        brief = self.folder / "brief.md"
        brief.write_bytes(brief.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(leview.LeviewError, "must use LF newlines"):
            leview.validate_review(data, self.folder)

    def test_rejects_malformed_target_url(self) -> None:
        data = base_review()
        data["review"]["target_url"] = "https://["
        with self.assertRaisesRegex(leview.LeviewError, "not a valid HTTP"):
            leview.validate_review(data, self.folder)

    def test_load_rejects_duplicate_json_keys(self) -> None:
        source = self.folder / "review.json"
        source.write_text(
            '{"schema_version": 999, "schema_version": 4, "review": {}, "findings": []}\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "duplicate object key"):
            leview.load_review(self.folder)

    def test_load_binds_first_snapshot_to_the_review_json_that_was_read(self) -> None:
        data = base_review()
        self.write_review(data)
        review = self.folder / "review.json"
        retained = self.folder / "review-original.json"
        original = review.read_bytes()
        real_loads = leview.json.loads
        replaced = False

        def replacing_loads(*args, **kwargs):
            nonlocal replaced
            parsed = real_loads(*args, **kwargs)
            review.rename(retained)
            review.write_bytes(original)
            replaced = True
            return parsed

        try:
            with mock.patch.object(leview.json, "loads", side_effect=replacing_loads):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    r"review\.json.*artifact path changed|snapshot.*review\.json",
                ):
                    leview.load_review(self.folder)
            self.assertTrue(replaced)
        finally:
            review.unlink(missing_ok=True)
            if retained.exists():
                retained.rename(review)

    def test_build_rejects_same_inode_review_json_mutation_after_validation(self) -> None:
        data = base_review()
        self.write_review(data)
        review = self.folder / "review.json"
        original = review.read_bytes()
        real_rendered_outputs = leview.rendered_outputs
        mutated = False

        def mutating_rendered_outputs(review_data):
            nonlocal mutated
            outputs = real_rendered_outputs(review_data)
            review.write_bytes(b"!" + original[1:])
            mutated = True
            return outputs

        try:
            with mock.patch.object(
                leview,
                "rendered_outputs",
                side_effect=mutating_rendered_outputs,
            ):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    r"review\.json changed during the operation",
                ):
                    leview.build(self.folder)
            self.assertTrue(mutated)
        finally:
            review.write_bytes(original)

    def test_load_review_descriptor_cleanup_survives_base_exception(self) -> None:
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")
        self.write_review(base_review())
        review = self.folder / "review.json"
        real_read = os.read
        interrupted = False

        def interrupted_read(descriptor, size):
            nonlocal interrupted
            try:
                opened_path = Path(
                    os.readlink(descriptor_directory / str(descriptor))
                )
            except OSError:
                opened_path = None
            if not interrupted and opened_path == review:
                interrupted = True
                raise KeyboardInterrupt("review read interrupted")
            return real_read(descriptor, size)

        baseline = len(list(descriptor_directory.iterdir()))
        with mock.patch.object(leview.os, "read", side_effect=interrupted_read):
            with self.assertRaisesRegex(KeyboardInterrupt, "review read interrupted"):
                leview.load_review(self.folder)
        self.assertTrue(interrupted)
        self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)

        with mock.patch.object(
            leview,
            "validate_review",
            side_effect=KeyboardInterrupt("review validation interrupted"),
        ):
            with self.assertRaisesRegex(
                KeyboardInterrupt,
                "review validation interrupted",
            ):
                leview.load_review(self.folder)
        self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)

    def test_generated_core_and_review_json_must_be_regular_files(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        outside = self.root / "server.py"
        server = self.folder / "server.py"
        outside.write_bytes(server.read_bytes())
        server.unlink()
        try:
            server.symlink_to(outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.validate_generated(self.folder)

        server.unlink()
        review = self.folder / "review.json"
        outside_review = self.root / "review.json"
        outside_review.write_bytes(review.read_bytes())
        review.unlink()
        review.symlink_to(outside_review)
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.load_review(self.folder)

    def test_opened_artifact_rejects_a_rebound_logical_filename(self) -> None:
        path = self.folder / "brief.md"
        retained = self.folder / "brief-original.md"
        original = path.read_bytes()
        try:
            with leview.ArtifactDirectory(self.folder) as access:
                with self.assertRaisesRegex(leview.LeviewError, "artifact path changed"):
                    with leview.opened_artifact(
                        self.folder,
                        "brief.md",
                        "fixture",
                        access=access,
                    ) as handle:
                        path.rename(retained)
                        path.write_bytes(b"replacement\n")
                        self.assertEqual(handle.read(), original)
        finally:
            path.unlink(missing_ok=True)
            if retained.exists():
                retained.rename(path)

    def test_round_record_rejects_contradictory_metadata(self) -> None:
        data = base_review()
        path = self.folder / "rounds" / "round-03-reviewer-a.md"
        path.write_text(
            path.read_text(encoding="utf-8") + "\n- Result: `dirty`\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "exactly one Result"):
            leview.validate_review(data, self.folder)

    def test_complete_review_rejects_empty_structured_section(self) -> None:
        data = base_review()
        path = self.folder / "reviewer-a.md"
        path.write_text(
            "# Reviewer A\n\n## Scope\n\n<!-- placeholder -->\n\n## Findings\n\nOne.\n\n"
            "## Clean categories\n\nNone.\n\n## Limitations\n\nNone.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

    def test_draft_markdown_labels_status_and_reported_rounds(self) -> None:
        data = base_review()
        self.assertIn(
            leview.AUDITOR_METADATA_DISCLOSURE,
            leview.render_review_markdown(data),
        )
        self.assertIn(
            leview.AUDITOR_METADATA_DISCLOSURE,
            leview.render_review_html(data),
        )
        data["review"]["status"] = "draft"
        rendered = leview.render_review_markdown(data)
        self.assertIn("Status: **Draft review**", rendered)
        self.assertIn("Verdict (provisional):", rendered)
        self.assertIn("`reported clean`", rendered)
        self.assertIn(leview.AUDITOR_METADATA_DISCLOSURE, rendered)
        self.assertIn(
            leview.AUDITOR_METADATA_DISCLOSURE,
            leview.render_review_html(data),
        )

    def test_complete_review_requires_changed_clean_round_focus(self) -> None:
        data = base_review()
        prior_focus = data["review"]["clean_rounds"][0]["auditors"][0]["focus"]
        data["review"]["clean_rounds"][1]["auditors"][0]["focus"] = prior_focus
        with self.assertRaisesRegex(leview.LeviewError, "materially change focus"):
            leview.validate_review(data)

    def test_complete_review_rejects_placeholder_primary_model(self) -> None:
        data = base_review()
        for participant in data["review"]["first_pass"]:
            participant["model"] = "not-retained"
            participant["reasoning_effort"] = "not-retained"
            participant["substitution"] = "Historical metadata was unavailable."
        with self.assertRaisesRegex(leview.LeviewError, "declared model identifier"):
            leview.validate_review(data)

    def test_complete_review_rejects_obsolete_primary_gpt_model(self) -> None:
        data = base_review()
        substitution = "GPT 5.6 was unavailable; GPT 4.1 was used instead."
        for participant in data["review"]["first_pass"]:
            participant["model"] = "gpt-4.1"
            participant["substitution"] = substitution
        for round_data in data["review"]["clean_rounds"]:
            for auditor in round_data["auditors"]:
                if auditor["role"] == "reviewer":
                    auditor["model"] = "gpt-4.1"
                    auditor["substitution"] = substitution
        with self.assertRaisesRegex(leview.LeviewError, "older than 5.6"):
            leview.validate_review(data)

    def test_complete_review_rejects_recovery_suffix_and_false_substitution(self) -> None:
        data = base_review()
        for participant in data["review"]["first_pass"]:
            participant["model"] = "not-retained-historical"
            participant["substitution"] = "Historical metadata was unavailable."
        with self.assertRaisesRegex(leview.LeviewError, "declared model identifier"):
            leview.validate_review(data)

        data = base_review()
        for participant in data["review"]["first_pass"]:
            participant["substitution"] = "Actually used another model."
        with self.assertRaisesRegex(leview.LeviewError, "must record substitution as none"):
            leview.validate_review(data)

    def test_every_first_pass_participant_must_finish_clean_rounds(self) -> None:
        data = base_review()
        data["review"]["first_pass"].append(
            {
                "name": "security-audit",
                "role": "specialist",
                "primary": False,
                "model": "claude-opus",
                "reasoning_effort": "high",
                "substitution": "none",
                "artifact": "security-audit.md",
            }
        )
        with self.assertRaisesRegex(leview.LeviewError, "every first-pass reviewer and specialist"):
            leview.validate_review(data)

    def test_all_clean_round_auditor_provenance_must_remain_stable(self) -> None:
        data = base_review()
        data["review"]["clean_rounds"][1]["auditors"][1]["model"] = "gpt-5.5-sol"
        with self.assertRaisesRegex(leview.LeviewError, "declared metadata"):
            leview.validate_review(data)

    def test_complete_review_requires_pinned_refs_and_coherent_verdict(self) -> None:
        data = base_review()
        data["review"]["base"] = "main"
        with self.assertRaisesRegex(leview.LeviewError, "40-character Git SHA"):
            leview.validate_review(data)
        data = base_review()
        data["review"]["verdict"] = "approve"
        with self.assertRaisesRegex(leview.LeviewError, "blocking todo"):
            leview.validate_review(data)

    def test_complete_inline_location_is_bound_to_pinned_source(self) -> None:
        data = base_review()
        data["findings"][0]["location"]["path"] = "client/missing.go"
        with self.assertRaisesRegex(leview.LeviewError, "does not exist"):
            leview.validate_review(data, self.folder)
        data = base_review()
        data["findings"][0]["location"]["line"] = 999
        with self.assertRaisesRegex(leview.LeviewError, "exceeds pinned file length"):
            leview.validate_review(data, self.folder)
        data = base_review()
        data["findings"][0]["location"]["line"] = 41
        with self.assertRaisesRegex(leview.LeviewError, "is not a changed line"):
            leview.validate_review(data, self.folder)

    def test_complete_git_checks_stay_bound_during_a_transient_repo_swap(self) -> None:
        data = base_review()
        git_entry = self.root / ".git"
        moved_git_entry = self.root / ".git-descriptor-original"
        original_run = leview.subprocess.run
        interposed = False

        def interposed_run(*args, **kwargs):
            nonlocal interposed
            command = args[0]
            if (
                not interposed
                and isinstance(command, list)
                and len(command) >= 2
                and command[0] == leview.git_executable()
                and any(
                    isinstance(argument, (str, Path))
                    and str(argument).startswith("--git-dir=")
                    for argument in command[1:]
                )
            ):
                git_entry.rename(moved_git_entry)
                git_entry.mkdir()
                interposed = True
                try:
                    return original_run(*args, **kwargs)
                finally:
                    git_entry.rmdir()
                    moved_git_entry.rename(git_entry)
            return original_run(*args, **kwargs)

        with mock.patch.object(leview.subprocess, "run", side_effect=interposed_run):
            leview.validate_review(data, self.folder)
        self.assertTrue(interposed)

    def test_complete_git_binding_rejects_a_persistently_replaced_git_entry(self) -> None:
        git_entry = self.root / ".git"
        moved_git_entry = self.root / ".git-descriptor-original"
        with leview.ArtifactDirectory(self.folder) as access:
            access.ensure_git_object_descriptor("fixture")
            git_entry.rename(moved_git_entry)
            git_entry.mkdir()
            try:
                with self.assertRaisesRegex(leview.LeviewError, "Git metadata path changed"):
                    access.verify_current_identity("fixture")
            finally:
                git_entry.rmdir()
                moved_git_entry.rename(git_entry)

    def test_git_object_binding_supports_a_linked_worktree(self) -> None:
        linked = self.root / "linked-worktree"
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "worktree",
                "add",
                "--detach",
                "-q",
                str(linked),
                PINNED_TEST_HEAD_SHA,
            ],
            check=True,
        )
        linked_folder = linked / "lreview" / "linked-review"
        linked_folder.mkdir(parents=True)
        with leview.ArtifactDirectory(linked_folder) as access:
            object_descriptor = access.ensure_git_object_descriptor("linked fixture")
            with leview.isolated_git_metadata(
                access.repository,
                access.repository_descriptor,
                object_descriptor,
            ) as (git_dir, environment, pass_fds):
                resolved = subprocess.run(
                    [
                        "git",
                        f"--git-dir={git_dir}",
                        "cat-file",
                        "-e",
                        f"{PINNED_TEST_HEAD_SHA}^{{commit}}",
                    ],
                    check=False,
                    env=environment,
                    pass_fds=pass_fds,
                )
            self.assertEqual(resolved.returncode, 0)
            access.verify_current_identity("linked fixture")

    def test_isolated_git_metadata_ignores_hostile_temp_environment(self) -> None:
        hostile_root = self.root / "hostile-temp"
        hostile_root.mkdir()
        hostile = {
            "TMPDIR": str(hostile_root),
            "TEMP": str(hostile_root),
            "TMP": str(hostile_root),
        }
        with mock.patch.dict(os.environ, hostile, clear=False):
            with leview.isolated_git_metadata(self.root) as (
                git_dir,
                environment,
                pass_fds,
            ):
                retained_path = Path(os.path.realpath(git_dir))
                self.assertEqual(
                    retained_path.parent,
                    Path(os.path.realpath(leview.FIXED_SYSTEM_TEMP_ROOT)),
                )
                self.assertNotEqual(retained_path.parent, hostile_root)
                metadata = os.stat(git_dir)
                self.assertEqual(stat.S_IMODE(metadata.st_mode), 0o700)
                self.assertEqual(metadata.st_uid, os.geteuid())
                self.assertIn(int(git_dir.name), pass_fds)
                self.assertTrue(
                    environment["GIT_OBJECT_DIRECTORY"].startswith(
                        ("/proc/self/fd/", "/dev/fd/")
                    )
                )
        self.assertEqual(list(hostile_root.iterdir()), [])

    def test_expected_source_diff_tempfile_ignores_hostile_temp_environment(self) -> None:
        hostile_root = self.root / "hostile-expected-temp"
        hostile_root.mkdir()
        real_temporary_file = leview.tempfile.TemporaryFile
        observed_roots: list[Path] = []

        def interposed_temporary_file(*args, **kwargs):
            observed_roots.append(Path(os.path.realpath(kwargs["dir"])))
            return real_temporary_file(*args, **kwargs)

        with (
            mock.patch.dict(
                os.environ,
                {
                    "TMPDIR": str(hostile_root),
                    "TEMP": str(hostile_root),
                    "TMP": str(hostile_root),
                },
                clear=False,
            ),
            mock.patch.object(
                leview.tempfile,
                "TemporaryFile",
                side_effect=interposed_temporary_file,
            ),
        ):
            leview.validate_review(base_review(), self.folder)
        self.assertEqual(
            observed_roots,
            [Path(os.path.realpath(leview.FIXED_SYSTEM_TEMP_ROOT))],
        )
        self.assertEqual(list(hostile_root.iterdir()), [])

    def test_isolated_git_metadata_rejects_rename_and_substitution(self) -> None:
        moved: Path | None = None
        substitute: Path | None = None
        try:
            with self.assertRaisesRegex(
                leview.LeviewError,
                "metadata directory binding changed",
            ):
                with leview.isolated_git_metadata(self.root) as (
                    git_dir,
                    _environment,
                    _pass_fds,
                ):
                    substitute = Path(os.path.realpath(git_dir))
                    moved = substitute.with_name(substitute.name + "-moved")
                    substitute.rename(moved)
                    substitute.mkdir(mode=0o700)
                    (substitute / "attacker-sentinel").write_text(
                        "preserve", encoding="ascii"
                    )
            assert substitute is not None
            assert moved is not None
            self.assertEqual(
                (substitute / "attacker-sentinel").read_text(encoding="ascii"),
                "preserve",
            )
            self.assertEqual(list(moved.iterdir()), [])
        finally:
            for path in (substitute, moved):
                if path is not None and path.exists():
                    shutil.rmtree(path)

    def test_isolated_git_metadata_rechecks_private_entry_state(self) -> None:
        retained: Path | None = None
        try:
            with self.assertRaisesRegex(leview.LeviewError, "refs binding changed"):
                with leview.isolated_git_metadata(self.root) as (
                    git_dir,
                    _environment,
                    _pass_fds,
                ):
                    retained = Path(os.path.realpath(git_dir))
                    (retained / "refs").chmod(0o755)
        finally:
            if retained is not None and retained.exists():
                shutil.rmtree(retained)

    def test_code_span_multiplicity_and_markdown_link_targets_are_preserved(self) -> None:
        data = base_review()
        data["findings"][0]["direct"] += " Repeat `</script>` here."
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown code spans"):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["direct"] += " See [target](https://example.com/a(b)c)."
        data["findings"][0]["question"] += "\n\nSee [target](https://example.com/a(b)d)."
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown link targets"):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["direct"] += (
            " See <https://example.com/raw> and [guide][ref].\n\n"
            "[ref]: https://example.com/reference"
        )
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown link targets"):
            leview.validate_review(data, self.folder)

    def test_structured_evidence_rejects_placeholder_content(self) -> None:
        data = base_review()
        (self.folder / "evidence" / "r001-render.txt").write_text(
            "reproduced\n", encoding="utf-8"
        )
        with self.assertRaisesRegex(leview.LeviewError, "must contain ## Commands"):
            leview.validate_review(data, self.folder)

    def test_round_candidates_need_numbered_evidence_and_visible_limitations(self) -> None:
        data = base_review()
        auditor = data["review"]["clean_rounds"][0]["auditors"][1]
        auditor["candidates"] = 1
        path = self.folder / auditor["artifact"]
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "- Candidates: `0`", "- Candidates: `1`"
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "numbered subsections 1..1"):
            leview.validate_review(data, self.folder)

        self.write_round_record(3, "reviewer-a", "reviewer")
        data = base_review()
        auditor = data["review"]["clean_rounds"][0]["auditors"][1]
        auditor["limitations"] = ["Hidden limitation."]
        path = self.folder / auditor["artifact"]
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "## Limitations\n\nNone.",
                "## Limitations\n\n<!-- Hidden limitation. -->\n\nNone.",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

    def test_accepted_round_candidate_cannot_be_marked_clean(self) -> None:
        data = base_review()
        auditor = data["review"]["clean_rounds"][0]["auditors"][1]
        auditor["candidates"] = 1
        path = self.folder / auditor["artifact"]
        path.write_text(
            path.read_text(encoding="utf-8")
            .replace("- Candidates: `0`", "- Candidates: `1`")
            .replace(
                "## Candidates\n\nNone.",
                "## Candidates\n\n### Candidate 1\n\nA new ownership leak is reachable.",
            )
            .replace(
                "## Adjudication\n\nNone.",
                "## Adjudication\n\n### Candidate 1\n\n"
                "- Verdict: ACCEPTED\n"
                "- Reason: The pinned source and reproduction establish the leak.",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "accepted candidate requires a dirty"):
            leview.validate_review(data, self.folder)

    def test_round_baselines_follow_accepted_candidate_transitions(self) -> None:
        data = base_review()
        self.mark_round_candidate_accepted(data, 0, 1)
        with self.assertRaisesRegex(leview.LeviewError, "strictly increase immediately"):
            leview.validate_review(data, self.folder)

        self.set_round_baseline(data, 1, 2)
        data["review"]["validated_issues"] = 2
        data["review"]["status"] = "draft"
        leview.validate_review(data, self.folder)

    def test_round_baselines_cannot_change_without_an_accepted_candidate(self) -> None:
        data = base_review()
        self.set_round_baseline(data, 1, 2)
        with self.assertRaisesRegex(leview.LeviewError, "must remain unchanged immediately"):
            leview.validate_review(data, self.folder)
        self.set_round_baseline(data, 1, 1)

        data = base_review()
        self.set_round_baseline(data, 0, 2)
        with self.assertRaisesRegex(leview.LeviewError, "may never decrease"):
            leview.validate_review(data, self.folder)

    def test_complete_final_round_baseline_remains_issue_accounting(self) -> None:
        data = base_review()
        self.set_round_baseline(data, 0, 2)
        self.set_round_baseline(data, 1, 2)
        with self.assertRaisesRegex(leview.LeviewError, "current validated issue baseline"):
            leview.validate_review(data, self.folder)

    def test_zero_candidate_round_sections_must_say_none(self) -> None:
        data = base_review()
        path = self.folder / "rounds" / "round-03-reviewer-a.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "## Candidates\n\nNone.",
                "## Candidates\n\nA new unnumbered issue exists.",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Candidates.*exact.*None"):
            leview.validate_review(data, self.folder)

        with self.assertRaisesRegex(leview.LeviewError, "Candidates.*exact.*None"):
            leview.validate_round_candidates(
                {
                    "## Candidates": (
                        '[details](https://example.com/details "None.")'
                    ),
                    "## Adjudication": "None.",
                },
                0,
                "round",
            )

    def test_clean_sentinel_is_exact_raw_none_at_every_gate(self) -> None:
        canonical = ("None.", "\nNone.", "None.\n", "\n\nNone.\n\n")
        invalid = (
            "none",
            "None",
            "**None.**",
            "[None.](https://example.com)",
            " None.",
            "None. ",
            "\n \nNone.\n",
        )

        def gates(value: str) -> tuple[object, ...]:
            return (
                lambda: leview.validate_round_candidates(
                    {"## Candidates": value, "## Adjudication": "None."},
                    0,
                    "round",
                ),
                lambda: leview.validate_round_candidates(
                    {"## Candidates": "None.", "## Adjudication": value},
                    0,
                    "round",
                ),
                lambda: leview.validate_issue_accounting(
                    value, [], 0, "adjudication.Issue accounting"
                ),
                lambda: leview.validate_reviewer_findings(value, "reviewer.Findings"),
                lambda: leview.validate_cross_review_verdicts(
                    value, "B", 0, "cross-review.Verdicts"
                ),
            )

        for value in canonical:
            for gate in gates(value):
                with self.subTest(canonical=repr(value), gate=gate):
                    gate()
        for value in invalid:
            for gate in gates(value):
                with self.subTest(invalid=repr(value), gate=gate):
                    with self.assertRaisesRegex(leview.LeviewError, r"exact `None\.`"):
                        gate()

    def test_clean_sentinel_large_boundary_scan_is_linear_and_exact(self) -> None:
        boundary = "\n" * 100_000
        leview.require_exact_none_section(
            boundary + "None." + boundary,
            "large clean sentinel",
        )
        with self.assertRaisesRegex(leview.LeviewError, r"exact `None\.`"):
            leview.require_exact_none_section(
                boundary + "None" + boundary,
                "large clean sentinel",
            )

    def test_rejects_whitespace_in_target_url(self) -> None:
        data = base_review()
        data["review"]["target_url"] = "https://exa mple.com/pull/1"
        with self.assertRaisesRegex(leview.LeviewError, "must not contain whitespace"):
            leview.validate_review(data, self.folder)

    def test_complete_github_target_is_bound_to_remote_metadata_and_local_git(self) -> None:
        data = base_review()
        data["review"]["repository"] = "other/repo"
        with self.assertRaisesRegex(leview.LeviewError, "owner/repository"):
            leview.validate_review(data)

        data = base_review()
        data["review"]["target"]["github"]["head_sha"] = PINNED_TEST_BASE_SHA
        with self.assertRaisesRegex(leview.LeviewError, "review.head must equal"):
            leview.validate_review(data)

        data = base_review()
        data["review"]["target"]["github"]["changed_files"] = 2
        self.write_target_record(data)
        with self.assertRaisesRegex(leview.LeviewError, "diff statistics do not match"):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["review"]["target"]["github"]["base_tip_sha"] = PINNED_TEST_HEAD_SHA
        self.write_target_record(data)
        with self.assertRaisesRegex(leview.LeviewError, "merge-base.*remote base tip"):
            leview.validate_review(data, self.folder)

        data = base_review()
        (self.folder / "target-metadata.md").write_text(
            "# GitHub PR target metadata\n\nAltered.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "exactly retain"):
            leview.validate_review(data, self.folder)

    def test_pr_numstat_uses_stream_bound_before_parsing(self) -> None:
        data = base_review()
        with (
            leview.ArtifactDirectory(self.folder) as access,
            mock.patch.object(
                leview,
                "run_git_streaming_stdout",
                side_effect=leview.LeviewError(
                    "local Git diff statistics exceed the safety limit"
                ),
            ) as streaming_git,
            self.assertRaisesRegex(leview.LeviewError, "statistics exceed"),
        ):
            leview.validate_github_target_binding(
                self.folder,
                data["review"],
                data["review"]["target"]["github"],
                access=access,
            )
        streaming_git.assert_called_once()
        command, = streaming_git.call_args.args
        self.assertEqual(command[0], leview.git_executable())
        self.assertIn("--numstat", command)
        self.assertIn("-z", command)
        self.assertEqual(
            streaming_git.call_args.kwargs["output_limit"],
            leview.MAX_SOURCE_DIFF_BYTES,
        )
        self.assertNotIn("capture_output", streaming_git.call_args.kwargs)

    def test_complete_github_target_requires_live_provider_identity(self) -> None:
        data = base_review()
        provider = mock.Mock(return_value=github_provider_response())
        leview.validate_review(data, self.folder, github_provider=provider)
        provider.assert_called_once_with("example", "repo", 1)

        data["review"]["target"]["github"]["owner"] = "fictional"
        data["review"]["repository"] = "fictional/repo"
        data["review"]["target_url"] = "https://github.com/fictional/repo/pull/1"
        self.write_target_record(data)
        with self.assertRaisesRegex(
            leview.LeviewError,
            "live GitHub PR metadata mismatch for base.repo.full_name",
        ):
            leview.validate_review(
                data,
                self.folder,
                github_provider=mock.Mock(return_value=github_provider_response()),
            )

    def test_complete_github_target_rejects_each_live_provider_mismatch(self) -> None:
        cases = (
            ("base.repo.full_name", ("base", "repo", "full_name"), "other/repo"),
            ("number", ("number",), 2),
            ("html_url", ("html_url",), "https://github.com/example/repo/pull/2"),
            ("base.sha", ("base", "sha"), "2" * 40),
            ("head.sha", ("head", "sha"), "2" * 40),
            ("changed_files", ("changed_files",), 2),
            ("additions", ("additions",), 2),
            ("deletions", ("deletions",), 2),
        )
        for field, path, replacement in cases:
            with self.subTest(field=field):
                response = json.loads(json.dumps(github_provider_response()))
                target = response
                for component in path[:-1]:
                    target = target[component]
                target[path[-1]] = replacement
                with self.assertRaises(leview.LeviewError) as caught:
                    leview.validate_review(
                        base_review(),
                        github_provider=lambda _owner, _repository, _number: response,
                    )
                self.assertIn(
                    f"live GitHub PR metadata mismatch for {field}",
                    str(caught.exception),
                )

    def test_draft_github_target_never_calls_provider(self) -> None:
        data = base_review()
        data["review"]["status"] = "draft"
        provider = mock.Mock(side_effect=AssertionError("unexpected provider call"))
        leview.validate_review(data, self.folder, github_provider=provider)
        self.write_review(data)
        leview.build(self.folder, github_provider=provider)
        leview.validate_generated(self.folder, github_provider=provider)
        provider.assert_not_called()

    def test_github_names_accept_dot_repository_and_reject_path_aliases(self) -> None:
        for valid_owner in ("a", "source-network", "mona-cat_octo", "octo_admin", "a" * 39):
            with self.subTest(valid_owner=valid_owner):
                self.assertTrue(leview.valid_github_owner(valid_owner))
        for invalid_owner in (
            "",
            "-edge",
            "edge-",
            "_edge",
            "edge_",
            "owner.name",
            "owner/name",
            "owner%2Fname",
            "a" * 40,
            "line\nbreak",
        ):
            with self.subTest(invalid_owner=invalid_owner):
                self.assertFalse(leview.valid_github_owner(invalid_owner))

        for valid_repository in (".github", "a..b", "repo_name", "-repo-", "r" * 100):
            with self.subTest(valid_repository=valid_repository):
                self.assertTrue(leview.valid_github_repository(valid_repository))
        for invalid_repository in (
            "",
            ".",
            "..",
            "r" * 101,
            "repo/name",
            "repo\\name",
            "%2e%2e",
            "repo%2Fname",
            "repo?x",
            "repo#x",
            "caf\N{LATIN SMALL LETTER E WITH ACUTE}",
            "line\nbreak",
        ):
            with self.subTest(invalid_repository=invalid_repository):
                self.assertFalse(leview.valid_github_repository(invalid_repository))

        data = base_review()
        data["review"]["status"] = "draft"
        data["review"]["repository"] = "example/.github"
        data["review"]["target_url"] = "https://github.com/example/.github/pull/1"
        data["review"]["target"]["github"]["repository"] = ".github"
        self.write_target_record(data)
        provider = mock.Mock(side_effect=AssertionError("draft must remain offline"))
        leview.validate_review(data, self.folder, github_provider=provider)
        provider.assert_not_called()

    def test_github_provider_binding_accepts_dot_prefixed_repository(self) -> None:
        data = base_review()
        data["review"]["repository"] = "example/.github"
        data["review"]["target_url"] = "https://github.com/example/.github/pull/1"
        data["review"]["target"]["github"]["repository"] = ".github"
        self.write_target_record(data)
        response = github_provider_response()
        response["base"]["repo"]["full_name"] = "example/.github"
        response["html_url"] = "https://github.com/example/.github/pull/1"
        provider = mock.Mock(return_value=response)
        leview.validate_review(data, self.folder, github_provider=provider)
        provider.assert_called_once_with("example", ".github", 1)

        for unsafe in (".", "..", "repo/name", "repo%2Fname"):
            with self.subTest(unsafe=unsafe):
                review = base_review()["review"]
                github = review["target"]["github"]
                github["repository"] = unsafe
                provider = mock.Mock(side_effect=AssertionError("unsafe identity reached provider"))
                with self.assertRaisesRegex(leview.LeviewError, "metadata is malformed"):
                    leview.validate_github_provider_binding(
                        review,
                        github,
                        github_provider=provider,
                    )
                provider.assert_not_called()

    def test_build_and_validate_cannot_bypass_injected_provider(self) -> None:
        data = base_review()
        self.write_review(data)
        load_provider = mock.Mock(return_value=github_provider_response())
        leview.load_review(self.folder, github_provider=load_provider)
        load_provider.assert_called_once_with("example", "repo", 1)

        with mock.patch.object(
            leview,
            "fetch_github_pull_metadata",
            side_effect=AssertionError("rendering must not recertify provider metadata"),
        ) as render_provider:
            leview.rendered_outputs(data)
        render_provider.assert_not_called()

        valid_provider = mock.Mock(return_value=github_provider_response())
        leview.build(self.folder, github_provider=valid_provider)
        valid_provider.assert_called_once_with("example", "repo", 1)

        valid_provider.reset_mock()
        leview.validate_generated(self.folder, github_provider=valid_provider)
        valid_provider.assert_called_once_with("example", "repo", 1)

        failing_provider = mock.Mock(
            side_effect=leview.LeviewError(
                "GitHub provider verification failed with HTTP status 404"
            )
        )
        with self.assertRaisesRegex(leview.LeviewError, "HTTP status 404"):
            leview.build(self.folder, github_provider=failing_provider)
        failing_provider.assert_called_once_with("example", "repo", 1)

    def test_github_provider_client_uses_exact_endpoint_and_safe_auth(self) -> None:
        body = json.dumps(github_provider_response()).encode("utf-8")
        opener = StubHTTPOpener(StubHTTPResponse(body))
        result = REAL_FETCH_GITHUB_PULL_METADATA(
            "example",
            "repo",
            1,
            opener=opener,
            environment={"GH_TOKEN": "preferred-secret", "GITHUB_TOKEN": "fallback-secret"},
        )
        self.assertEqual(result, github_provider_response())
        self.assertEqual(len(opener.requests), 1)
        request, timeout = opener.requests[0]
        self.assertEqual(
            request.full_url,
            "https://api.github.com/repos/example/repo/pulls/1",
        )
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(timeout, leview.GITHUB_PROVIDER_TIMEOUT_SECONDS)
        headers = {name.lower(): value for name, value in request.header_items()}
        self.assertEqual(headers["accept"], "application/vnd.github+json")
        self.assertEqual(headers["x-github-api-version"], "2026-03-10")
        self.assertEqual(headers["authorization"], "Bearer preferred-secret")
        self.assertNotIn("comments", request.full_url)
        self.assertNotIn("reviews", request.full_url)
        self.assertNotIn("issues", request.full_url)

        dot_opener = StubHTTPOpener(StubHTTPResponse(body))
        REAL_FETCH_GITHUB_PULL_METADATA(
            "github",
            ".github",
            641,
            opener=dot_opener,
            environment={},
        )
        self.assertEqual(
            dot_opener.requests[0][0].full_url,
            "https://api.github.com/repos/github/.github/pulls/641",
        )

        fallback_opener = StubHTTPOpener(StubHTTPResponse(body))
        REAL_FETCH_GITHUB_PULL_METADATA(
            "example",
            "repo",
            1,
            opener=fallback_opener,
            environment={"GITHUB_TOKEN": "fallback-secret"},
        )
        fallback_request = fallback_opener.requests[0][0]
        fallback_headers = {
            name.lower(): value for name, value in fallback_request.header_items()
        }
        self.assertEqual(fallback_headers["authorization"], "Bearer fallback-secret")

        public_opener = StubHTTPOpener(StubHTTPResponse(body))
        REAL_FETCH_GITHUB_PULL_METADATA(
            "example", "repo", 1, opener=public_opener, environment={}
        )
        public_request = public_opener.requests[0][0]
        public_headers = {
            name.lower(): value for name, value in public_request.header_items()
        }
        self.assertNotIn("authorization", public_headers)

    def test_github_provider_token_uses_first_present_key_and_rejects_empty(self) -> None:
        body = json.dumps(github_provider_response()).encode("utf-8")
        for environment in (
            {"GH_TOKEN": "", "GITHUB_TOKEN": "fallback-must-not-be-used"},
            {"GITHUB_TOKEN": ""},
        ):
            with self.subTest(environment=environment):
                opener = StubHTTPOpener(StubHTTPResponse(body))
                with self.assertRaisesRegex(leview.LeviewError, "token.*malformed"):
                    REAL_FETCH_GITHUB_PULL_METADATA(
                        "example",
                        "repo",
                        1,
                        opener=opener,
                        environment=environment,
                    )
                self.assertEqual(opener.requests, [])

        opener = StubHTTPOpener(StubHTTPResponse(body))
        with self.assertRaisesRegex(leview.LeviewError, "token.*malformed"):
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=opener,
                environment={
                    "GH_TOKEN": "contains space",
                    "GITHUB_TOKEN": "valid-fallback-must-not-be-used",
                },
            )
        self.assertEqual(opener.requests, [])

    def test_default_github_opener_ignores_proxy_and_ca_environment(self) -> None:
        body = json.dumps(github_provider_response()).encode("utf-8")
        response_opener = StubHTTPOpener(StubHTTPResponse(body))
        context = mock.Mock()
        compiled_cafile = self.root / "compiled-ca.pem"
        compiled_capath = self.root / "compiled-certs"
        compiled_cafile.write_text("fixture", encoding="ascii")
        compiled_capath.mkdir()
        (compiled_capath / "attacker.pem").write_text("attacker", encoding="ascii")
        (compiled_capath / "deadbeef.0").symlink_to(compiled_capath / "attacker.pem")
        defaults = SimpleNamespace(
            openssl_cafile=str(compiled_cafile),
            openssl_capath=str(compiled_capath),
        )
        hostile = {
            "HTTPS_PROXY": "https://secret-proxy.invalid",
            "https_proxy": "https://secret-lower-proxy.invalid",
            "SSL_CERT_FILE": str(self.root / "attacker-ca.pem"),
            "SSL_CERT_DIR": str(self.root / "attacker-certs"),
        }
        captured_handlers: tuple[object, ...] = ()

        def capture_opener(*handlers):
            nonlocal captured_handlers
            captured_handlers = handlers
            return response_opener

        with (
            mock.patch.dict(os.environ, hostile, clear=False),
            mock.patch.object(
                leview.ssl,
                "get_default_verify_paths",
                return_value=defaults,
            ),
            mock.patch.object(
                leview,
                "trusted_system_path",
                return_value=str(compiled_cafile),
            ),
            mock.patch.object(
                leview,
                "trusted_system_directory",
                side_effect=AssertionError("compiled CA directory must not be trusted"),
            ) as trust_directory,
            mock.patch.object(leview.ssl, "SSLContext", return_value=context),
            mock.patch.object(leview, "build_opener", side_effect=capture_opener),
        ):
            result = REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                environment={},
            )
        self.assertEqual(result, github_provider_response())
        context.load_verify_locations.assert_called_once_with(
            cafile=str(compiled_cafile),
            capath=None,
        )
        trust_directory.assert_not_called()
        self.assertIs(context.check_hostname, True)
        self.assertEqual(context.verify_mode, leview.ssl.CERT_REQUIRED)
        proxy_handlers = [
            handler for handler in captured_handlers
            if isinstance(handler, leview.ProxyHandler)
        ]
        self.assertEqual(len(proxy_handlers), 1)
        self.assertEqual(proxy_handlers[0].proxies, {})
        https_handlers = [
            handler for handler in captured_handlers
            if isinstance(handler, leview.HTTPSHandler)
        ]
        self.assertEqual(len(https_handlers), 1)
        self.assertIs(https_handlers[0]._context, context)

    def test_default_github_opener_rejects_missing_compiled_ca_file(self) -> None:
        private_ca = "PRIVATE-CA-PATH-SENTINEL"
        defaults = SimpleNamespace(
            openssl_cafile=str(self.root / private_ca),
            openssl_capath=None,
        )
        with (
            mock.patch.object(
                leview.ssl,
                "get_default_verify_paths",
                return_value=defaults,
            ),
            mock.patch.object(
                leview,
                "build_opener",
                side_effect=AssertionError("unsafe CA fallback reached opener"),
            ) as build,
            self.assertRaisesRegex(leview.LeviewError, "transport failed") as caught,
        ):
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                environment={"GH_TOKEN": "PRIVATE-TOKEN-SENTINEL"},
            )
        build.assert_not_called()
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_ca,
            "PRIVATE-TOKEN-SENTINEL",
        )

    def test_default_github_opener_rejects_relative_and_user_controlled_ca_file(self) -> None:
        controlled_cafile = self.root / "controlled-ca.pem"
        controlled_cafile.write_text("fixture", encoding="ascii")
        controlled_cafile.chmod(0o444)
        cases = (
            ("relative-ca.pem", "relative"),
            (str(controlled_cafile), "current-owned read-only"),
        )
        for cafile, label in cases:
            with self.subTest(label=label):
                defaults = SimpleNamespace(
                    openssl_cafile=cafile,
                    openssl_capath=None,
                )
                with (
                    mock.patch.object(
                        leview.ssl,
                        "get_default_verify_paths",
                        return_value=defaults,
                    ),
                    mock.patch.object(
                        leview,
                        "build_opener",
                        side_effect=AssertionError("unsafe CA path reached opener"),
                    ) as build,
                    self.assertRaisesRegex(leview.LeviewError, "transport failed"),
                ):
                    leview.github_provider_opener()
                build.assert_not_called()

    def test_github_provider_client_fails_closed_on_transport_and_status(self) -> None:
        body = json.dumps(github_provider_response()).encode("utf-8")
        for status in (301, 302, 307, 308, 401, 403, 404, 429, 500):
            with self.subTest(status=status):
                response = StubHTTPResponse(body, status=status)
                with self.assertRaisesRegex(leview.LeviewError, f"HTTP status {status}"):
                    REAL_FETCH_GITHUB_PULL_METADATA(
                        "example",
                        "repo",
                        1,
                        opener=StubHTTPOpener(response),
                        environment={"GH_TOKEN": "never-log-this-secret"},
                    )
                self.assertTrue(response.closed)

        with self.assertRaisesRegex(leview.LeviewError, "transport failed") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(error=TimeoutError("timed out")),
                environment={"GH_TOKEN": "never-log-this-secret"},
            )
        self.assertNotIn("never-log-this-secret", str(caught.exception))
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            "never-log-this-secret",
        )
        self.assertIsNone(
            leview.RejectGitHubRedirects().redirect_request(
                mock.Mock(), mock.Mock(), 302, "redirect", {}, "https://example.com/"
            )
        )

    def test_github_provider_client_rejects_malformed_and_oversized_json(self) -> None:
        malformed_bodies = (
            b"{",
            b"[]",
            b'{"number":1,"number":1}',
            json.dumps({"base": None}).encode("utf-8"),
        )
        for body in malformed_bodies:
            with self.subTest(body=body[:30]):
                with self.assertRaises(leview.LeviewError):
                    metadata = REAL_FETCH_GITHUB_PULL_METADATA(
                        "example",
                        "repo",
                        1,
                        opener=StubHTTPOpener(StubHTTPResponse(body)),
                        environment={},
                    )
                    leview.validate_github_provider_binding(
                        base_review()["review"],
                        base_review()["review"]["target"]["github"],
                        github_provider=lambda _owner, _repository, _number: metadata,
                    )

        oversized = b" " * (leview.MAX_GITHUB_PROVIDER_BYTES + 1)
        with self.assertRaisesRegex(leview.LeviewError, "exceeds the safety limit"):
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(StubHTTPResponse(oversized)),
                environment={},
            )

    def test_github_provider_failures_retain_no_sensitive_inputs(self) -> None:
        private_json = "PRIVATE-JSON-SENTINEL"
        malformed = f'{{"body":"{private_json}",broken}}'.encode("ascii")
        with self.assertRaisesRegex(leview.LeviewError, "valid JSON") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(StubHTTPResponse(malformed)),
                environment={},
            )
        assert_provider_exception_is_sanitized(self, caught.exception, private_json)

        private_bytes = "PRIVATE-BYTES-SENTINEL"
        invalid_utf8 = private_bytes.encode("ascii") + b"\xff"
        with self.assertRaisesRegex(leview.LeviewError, "UTF-8 JSON") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(StubHTTPResponse(invalid_utf8)),
                environment={},
            )
        assert_provider_exception_is_sanitized(self, caught.exception, private_bytes)

        private_token = "PRIVATE-TOKEN-SENTINEL"
        encoding_error = UnicodeEncodeError(
            "latin-1",
            f"Bearer {private_token}",
            7,
            8,
            "synthetic header failure",
        )
        with self.assertRaisesRegex(leview.LeviewError, "transport failed") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(error=encoding_error),
                environment={"GH_TOKEN": private_token},
            )
        assert_provider_exception_is_sanitized(self, caught.exception, private_token)

        unicode_token_marker = "PRIVATE-UNICODE-TOKEN-SENTINEL"
        unicode_token = unicode_token_marker + "-" + chr(0x03B1)
        with self.assertRaisesRegex(leview.LeviewError, "token.*malformed") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(StubHTTPResponse(b"{}")),
                environment={"GH_TOKEN": unicode_token},
            )
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            unicode_token_marker,
        )

        with self.assertRaisesRegex(leview.LeviewError, "token.*malformed"):
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(StubHTTPResponse(b"{}")),
                environment={"GH_TOKEN": "x" * (leview.MAX_GITHUB_TOKEN_CHARACTERS + 1)},
            )

        private_http = "PRIVATE-HTTP-SENTINEL"
        http_error = leview.HTTPError(
            "https://api.github.com/repos/example/repo/pulls/1",
            403,
            private_http,
            {},
            io.BytesIO(private_http.encode("ascii")),
        )
        with self.assertRaisesRegex(leview.LeviewError, "HTTP status 403") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=StubHTTPOpener(error=http_error),
                environment={"GH_TOKEN": private_token},
            )
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_http,
            private_token,
        )

    def test_github_provider_interruptions_retain_no_sensitive_inputs(self) -> None:
        private_token = "PRIVATE-INTERRUPT-TOKEN-SENTINEL"
        private_interrupt = "PRIVATE-INTERRUPT-STATE-SENTINEL"
        opener = StubHTTPOpener(error=KeyboardInterrupt(private_interrupt))
        with self.assertRaises(KeyboardInterrupt) as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=opener,
                environment={"GH_TOKEN": private_token},
            )
        self.assertIs(type(caught.exception), KeyboardInterrupt)
        self.assertEqual(caught.exception.args, ())
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_token,
            private_interrupt,
        )

        class SensitiveAbort(BaseException):
            def __init__(self) -> None:
                super().__init__(private_interrupt)
                self.private_state = private_interrupt

        opener = StubHTTPOpener(error=SensitiveAbort())
        with self.assertRaisesRegex(leview.LeviewError, "transport failed") as caught:
            REAL_FETCH_GITHUB_PULL_METADATA(
                "example",
                "repo",
                1,
                opener=opener,
                environment={"GH_TOKEN": private_token},
            )
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_token,
            private_interrupt,
        )

    def test_injected_provider_interruptions_are_sanitized(self) -> None:
        private_state = "PRIVATE-INJECTED-PROVIDER-INTERRUPT-SENTINEL"

        class InterruptingProvider:
            def __init__(self, error: BaseException) -> None:
                self.private_state = private_state
                self.error = error

            def __call__(self, _owner: str, _repository: str, _number: int) -> dict:
                raise self.error

        data = base_review()
        provider = InterruptingProvider(KeyboardInterrupt(private_state))
        with self.assertRaises(KeyboardInterrupt) as caught:
            leview.validate_github_provider_binding(
                data["review"],
                data["review"]["target"]["github"],
                github_provider=provider,
            )
        self.assertIs(type(caught.exception), KeyboardInterrupt)
        self.assertEqual(caught.exception.args, ())
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_state,
        )

        class SensitiveAbort(BaseException):
            def __init__(self) -> None:
                super().__init__(private_state)
                self.private_state = private_state

        provider = InterruptingProvider(SensitiveAbort())
        with self.assertRaisesRegex(leview.LeviewError, "transport failed") as caught:
            leview.validate_github_provider_binding(
                data["review"],
                data["review"]["target"]["github"],
                github_provider=provider,
            )
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_state,
        )

    def test_github_provider_mismatch_retains_only_the_exact_projection(self) -> None:
        private_body = "PRIVATE-PROVIDER-BODY-SENTINEL"
        private_state = "PRIVATE-PROVIDER-STATE-SENTINEL"
        response = github_provider_response()
        response["body"] = private_body
        response["base"]["repo"]["full_name"] = "other/repo"

        class SensitiveProvider:
            def __init__(self) -> None:
                self.private_state = private_state

            def __bool__(self) -> bool:
                return False

            def __call__(self, owner: str, repository: str, number: int) -> dict:
                self.call = (owner, repository, number)
                return response

        provider = SensitiveProvider()
        data = base_review()
        with self.assertRaisesRegex(
            leview.LeviewError,
            "metadata mismatch for base.repo.full_name",
        ) as caught:
            leview.validate_github_provider_binding(
                data["review"],
                data["review"]["target"]["github"],
                github_provider=provider,
            )
        self.assertEqual(provider.call, ("example", "repo", 1))
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_body,
            private_state,
        )

        provider = SensitiveProvider()
        with self.assertRaisesRegex(
            leview.LeviewError,
            "metadata mismatch for base.repo.full_name",
        ) as caught:
            leview.validate_review(data, github_provider=provider)
        assert_provider_exception_is_sanitized(
            self,
            caught.exception,
            private_body,
            private_state,
        )

        self.write_review(data)
        for operation in (leview.build, leview.validate_generated):
            provider = SensitiveProvider()
            with self.subTest(operation=operation.__name__), self.assertRaisesRegex(
                leview.LeviewError,
                "metadata mismatch for base.repo.full_name",
            ) as caught:
                operation(self.folder, github_provider=provider)
            assert_provider_exception_is_sanitized(
                self,
                caught.exception,
                private_body,
                private_state,
            )

    def test_non_pr_targets_are_explicit_and_cannot_claim_github_provenance(self) -> None:
        data = base_review()
        data["review"]["status"] = "draft"
        data["review"]["target"] = {"kind": "commit-range", "github": None}
        data["review"]["repository"] = ""
        data["review"]["target_url"] = ""
        leview.validate_review(data)
        data["review"]["target"]["github"] = {
            key: None for key in leview.GITHUB_TARGET_FIELDS
        }
        with self.assertRaisesRegex(leview.LeviewError, "must be null"):
            leview.validate_review(data)
        data = base_review()
        data["review"]["status"] = "draft"
        data["review"]["target"] = {"kind": "branch", "github": None}
        with self.assertRaisesRegex(leview.LeviewError, "requires review.target.kind github-pr"):
            leview.validate_review(data)

    def test_target_url_cannot_break_generated_markdown_link_syntax(self) -> None:
        data = base_review()
        data["review"]["status"] = "draft"
        data["review"]["target_url"] = "https://example.com/a)[](<tag>"
        data["review"]["target"] = {"kind": "commit-range", "github": None}
        leview.validate_review(data)
        rendered = leview.render_review_markdown(data)
        self.assertIn(
            "Target: [Open review target](<https://example.com/a)[](%3Ctag%3E>)",
            rendered,
        )

    def test_commonmark_autolinks_share_validation_parity_and_rendering(self) -> None:
        source = "See <HTTPS://example.com/evidence>."
        leview.validate_markdown_text(source, "fixture")
        self.assertEqual(
            leview.markdown_link_targets(source),
            {"HTTPS://example.com/evidence": 1},
        )
        rendered = leview.render_inline(source)
        self.assertIn('href="HTTPS://example.com/evidence"', rendered)
        self.assertIn('target="_blank" rel="noopener noreferrer"', rendered)

        for invalid in (
            "See <javascript:alert(1)>.",
            "See <file:///etc/passwd>.",
            "Contact <reviewer@example.com>.",
            "See [local evidence](evidence/probe.txt).",
            "See [fragment](#finding).",
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(
                leview.LeviewError, "unsupported or relative"
            ):
                leview.validate_markdown_text(invalid, "fixture")

        data = base_review()
        data["findings"][0]["direct"] += " See <HTTPS://example.com/evidence>."
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown link targets"):
            leview.validate_review(data)

    def test_escaped_autolinks_remain_literal_and_even_escapes_stay_active(self) -> None:
        escaped = r"See \<https://example.com/evidence>."
        leview.validate_markdown_text(escaped, "fixture")
        self.assertEqual(leview.markdown_link_targets(escaped), {})
        rendered = leview.render_inline(escaped)
        self.assertNotIn("<a ", rendered)
        self.assertIn("&lt;https://example.com/evidence&gt;", rendered)
        self.assertIn("<https://example.com/evidence>", leview.visible_markdown(escaped))

        active = r"See \\<https://example.com/evidence>."
        self.assertEqual(
            leview.markdown_link_targets(active),
            {"https://example.com/evidence": 1},
        )
        self.assertIn('<a href="https://example.com/evidence"', leview.render_inline(active))

    def test_structured_records_enforce_the_authored_http_link_policy(self) -> None:
        template = (self.folder / "evidence" / "r001-render.txt").read_text(
            encoding="utf-8"
        )
        for unsafe in (
            "[run](javascript:alert(1))",
            "[local](../outside.md)",
            "<reviewer@example.com>",
            "[ref][unsafe]\n\n[unsafe]: file:///tmp/probe",
        ):
            with self.subTest(unsafe=unsafe), self.assertRaisesRegex(
                leview.LeviewError, "unsupported or relative"
            ):
                leview.validate_evidence_record(
                    template.replace(
                        "The renderer fixture failed as expected.", unsafe
                    ),
                    ["go test ./client -run TestReview"],
                    "fixture",
                )

    def test_link_policy_rejects_unsupported_link_shaped_forms(self) -> None:
        for source in (
            "[home]()",
            "[local]( /relative )",
            "[proof]( https://example.com/proof )",
        ):
            with self.subTest(source=source), self.assertRaisesRegex(
                leview.LeviewError,
                "(?:invalid Markdown link target|unsupported link-shaped syntax)",
            ):
                leview.validate_markdown_text(source, "fixture")

        next_line_definition = (
            "See [proof][ref].\n\n"
            "[ref]:\n"
            "  https://example.com/proof\n"
        )
        with self.assertRaisesRegex(leview.LeviewError, "next-line reference"):
            leview.validate_markdown_text(next_line_definition, "fixture")
        with self.assertRaisesRegex(leview.LeviewError, "next-line reference"):
            leview.render_markdown_blocks(next_line_definition)

        malformed_definition = (
            "See [proof][ref].\n\n"
            "[ref]: https://example.com/proof hidden trailing text\n"
        )
        with self.assertRaisesRegex(leview.LeviewError, "reference-definition"):
            leview.validate_markdown_text(malformed_definition, "fixture")
        with self.assertRaisesRegex(leview.LeviewError, "reference-definition"):
            leview.render_markdown_blocks(malformed_definition)

        titled_definition = (
            "See [proof][ref].\n\n"
            '[ref]: <https://example.com/proof(a)> "Proof title"\n'
        )
        leview.validate_markdown_text(titled_definition, "fixture")
        titled_rendered = leview.render_markdown_blocks(titled_definition)
        self.assertIn('href="https://example.com/proof(a)"', titled_rendered)
        self.assertIn('title="Proof title"', titled_rendered)

        duplicate_definition = (
            "See [proof][ref].\n\n"
            "[ref]: https://example.com/proof\n"
            "[ REF ]: javascript:alert(1)\n"
        )
        with self.assertRaisesRegex(leview.LeviewError, "duplicate normalized"):
            leview.validate_markdown_text(duplicate_definition, "fixture")
        with self.assertRaisesRegex(leview.LeviewError, "duplicate normalized"):
            leview.render_markdown_blocks(duplicate_definition)

    def test_links_require_block_local_renderer_visible_nonrecursive_labels(self) -> None:
        target = "https://example.com/proof"
        for source in (
            f"[]({target})",
            f"[   ]({target})",
            f"[**]({target})",
            f"[` `]({target})",
            f"[proof\ncontinued]({target})",
            f"[proof\n\ncontinued]({target})",
            f"[outer [inner]]({target})",
            f"[**][ref]\n\n[ref]: {target}",
        ):
            with self.subTest(source=source), self.assertRaisesRegex(
                leview.LeviewError, "unsupported link-shaped syntax"
            ):
                leview.validate_markdown_text(source, "fixture")

        formatted = f"[**visible proof**]({target})"
        leview.validate_markdown_text(formatted, "fixture")
        self.assertEqual(leview.markdown_link_targets(formatted), {target: 1})
        self.assertIn("<strong>visible proof</strong></a>", leview.render_inline(formatted))

        for malformed_definition in (
            f"[]: {target}",
            f"[]:\n  {target}",
        ):
            with self.subTest(definition=malformed_definition), self.assertRaises(
                leview.LeviewError
            ):
                leview.validate_markdown_text(malformed_definition, "fixture")

    def test_question_link_parity_rejects_cross_block_link_lookalikes(self) -> None:
        data = base_review()
        target = "https://example.com/proof"
        data["findings"][0]["direct"] += f" See [proof]({target})."
        data["findings"][0]["question"] += (
            f"\n\nSee [proof\n\ncontinued]({target})."
        )
        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.validate_review(data, self.folder)

    def test_reference_link_parity_counts_uses_not_unused_definitions(self) -> None:
        target = "https://example.com/reference-proof"
        self.assertEqual(
            leview.markdown_link_targets(f"[proof][ref]\n\n[ref]: {target}"),
            {target: 1},
        )
        self.assertEqual(
            leview.markdown_link_targets(f"[ref]: {target}"),
            {},
        )

        data = base_review()
        data["findings"][0]["direct"] += (
            f"\n\nSee [proof][ref].\n\n[ref]: {target}"
        )
        data["findings"][0]["question"] += f"\n\n[ref]: {target}"
        with self.assertRaisesRegex(leview.LeviewError, "drops Markdown link targets"):
            leview.validate_review(data, self.folder)

    def test_init_rejects_symlinked_lreview_root(self) -> None:
        root = self.root / "symlink-init-root"
        outside = self.root / "symlink-init-outside"
        root.mkdir()
        outside.mkdir()
        try:
            (root / "lreview").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        args = SimpleNamespace(
            root=str(root), slug="escape-review", title="Escape review", subtitle="",
            repository="", target_url="", base="", head="",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.init_artifact(args)
        self.assertFalse((outside / "escape-review").exists())

    def test_init_preserves_a_dangling_slug_symlink(self) -> None:
        root = self.root / "dangling-init-root"
        lreview_root = root / "lreview"
        lreview_root.mkdir(parents=True)
        link = lreview_root / "dangling-review"
        target = root / "missing-target"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        args = SimpleNamespace(
            root=str(root), slug="dangling-review", title="Dangling review", subtitle="",
            repository="", target_url="", base="", head="",
        )
        before = os.readlink(link)
        with self.assertRaisesRegex(leview.LeviewError, "already exists"):
            leview.init_artifact(args)
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), before)
        self.assertFalse(any(lreview_root.glob(".dangling-review-*")))

    def test_init_cli_prints_shell_safe_commands_for_paths_with_spaces(self) -> None:
        root = self.root / "root with spaces"
        root.mkdir()
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_DIR / "leview.py"),
                "init",
                "--root",
                str(root),
                "--slug",
                "quoted-review",
                "--title",
                "Quoted review",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        lines = result.stdout.splitlines()
        commands = [line.split(": ", 1)[1] for line in lines[1:]]
        parsed = [shlex.split(command) for command in commands]
        folder = root / "lreview" / "quoted-review"
        self.assertEqual(parsed[0][-2:], ["build", str(folder)])
        self.assertEqual(parsed[1][-2:], ["validate", str(folder)])
        self.assertEqual(parsed[2][-2:], [str(folder / "server.py"), "--open"])

    def test_load_rejects_excessive_json_nesting(self) -> None:
        (self.folder / "review.json").write_text(
            "[" * 2000 + "0" + "]" * 2000 + "\n", encoding="utf-8"
        )
        with self.assertRaisesRegex(leview.LeviewError, "nested more than"):
            leview.load_review(self.folder)

    def test_load_reports_oversized_json_integer_as_invalid(self) -> None:
        digit_limit = sys.get_int_max_str_digits()
        if digit_limit == 0:
            self.skipTest("this Python runtime has no integer digit limit")
        (self.folder / "review.json").write_text(
            '{"schema_version":' + "9" * (digit_limit + 1) + '}\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "invalid review.json"):
            leview.load_review(self.folder)

    def test_reference_links_render_and_definition_lines_stay_hidden(self) -> None:
        source = (
            "See [the guide][ref], [ref][], and [ref].\n\n"
            "[ref]: <https://example.com/a(b)> \"Guide title\""
        )
        rendered = leview.render_markdown_blocks(source)
        self.assertEqual(rendered.count('href="https://example.com/a(b)"'), 3)
        self.assertEqual(rendered.count('title="Guide title"'), 3)
        self.assertNotIn("[ref]:", rendered)

    def test_supported_link_titles_render_safely_without_changing_target_analysis(self) -> None:
        target = "https://example.com/proof"
        title_forms = (
            ('"Double & 2 < 3 and single \'"', "Double & 2 < 3 and single '"),
            ("'Single & 2 < 3 and double \"'", 'Single & 2 < 3 and double "'),
            ("(Parenthesized & 2 < 3 with \" and ')", 'Parenthesized & 2 < 3 with " and \''),
        )
        for title_token, title in title_forms:
            with self.subTest(kind="inline", title_token=title_token):
                source = f"[proof]({target} {title_token})"
                leview.validate_markdown_text(source, "fixture")
                self.assertEqual(leview.markdown_link_targets(source), {target: 1})
                _active, definitions = leview.markdown_link_analysis(source)
                self.assertEqual(definitions, ())
                self.assertIn(
                    f'title="{html.escape(title, quote=True)}"',
                    leview.render_markdown_blocks(source),
                )

            with self.subTest(kind="reference", title_token=title_token):
                source = f"[proof][ref]\n\n[ref]: {target} {title_token}"
                leview.validate_markdown_text(source, "fixture")
                self.assertEqual(leview.markdown_link_targets(source), {target: 1})
                _active, definitions = leview.markdown_link_analysis(source)
                self.assertEqual(definitions, (target,))
                rendered = leview.render_markdown_blocks(source)
                self.assertIn(f'title="{html.escape(title, quote=True)}"', rendered)
                self.assertNotIn("[ref]:", rendered)

    def test_inline_code_reference_definitions_stay_inert_and_visible(self) -> None:
        source = (
            "`first line\n[unsafe]: javascript:alert(1)\nlast line`\n\n"
            "[unsafe] remains unresolved."
        )
        leview.validate_markdown_text(source, "fixture")
        self.assertEqual(leview.markdown_link_targets(source), {})
        rendered = leview.render_markdown_blocks(source)
        self.assertIn("[unsafe]: javascript:alert(1)", rendered)
        self.assertIn("[unsafe] remains unresolved", rendered)

    def test_link_labels_render_supported_inline_formatting_without_nested_links(self) -> None:
        rendered = leview.render_inline(
            "[**Guide** and `API`](https://example.com/docs)"
        )
        self.assertEqual(rendered.count("<a "), 1)
        self.assertIn("<strong>Guide</strong>", rendered)
        self.assertIn("<code>API</code>", rendered)

        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.render_inline(
                "[[inner](https://example.com/inner)](https://example.com/outer)"
            )

    def test_link_punctuation_inside_code_blocks_is_inert(self) -> None:
        source = (
            "`[not-a-label](javascript:alert(1))` and [safe](https://example.com/ok).\n\n"
            "~~~md\n[hidden]: javascript:alert(1)\n~~~"
        )
        leview.validate_markdown_text(source, "fixture")
        targets = leview.markdown_link_targets(source)
        self.assertEqual(targets, {"https://example.com/ok": 1})
        rendered = leview.render_markdown_blocks(source)
        self.assertIn("<code>[not-a-label](javascript:alert(1))</code>", rendered)
        self.assertIn('href="https://example.com/ok"', rendered)

    def test_focus_rejects_documented_narrowing_forms_but_allows_positive_partial_axis(
        self,
    ) -> None:
        axes = leview.whole_diff_focus_axes(
            "whole diff: partial construction, read-only API safety, cleanup, and ownership",
            "fixture",
        )
        self.assertIn("partial construction", axes)
        self.assertIn("read-only api safety", axes)
        for focus in (
            "whole diff: semantics, not authorization, tests",
            "whole diff: semantics, only authorization, tests",
            "whole diff: semantics, authorization only, tests",
            "whole diff: semantics, only-authorization, tests",
            "whole diff: semantics, authorization-only, tests",
            "whole diff: semantics, security-only review, tests",
            "whole diff: semantics, except authorization, and tests",
            "whole diff: semantics, exclude authorization, and tests",
            "whole diff: semantics, excluding authorization, and tests",
            "whole diff: semantics, narrowed to authorization, and tests",
            "whole diff: semantics, narrow authorization, tests",
            "whole diff: semantics, narrow the review to authorization, tests",
            "whole diff: semantics, narrow: authorization, tests",
            "whole diff: semantics, narrow-review authorization, tests",
            "whole diff: authorization-narrow, semantics, and tests",
            "whole diff: authorization-narrowed, semantics, and tests",
            "whole diff: scope-narrowing authorization, semantics, and tests",
            "whole diff: semantics, partial review, authorization, and tests",
            "whole diff: semantics, partial-review, authorization, tests",
            "whole diff: semantics, partial: review, authorization, tests",
            "whole diff: semantics, partial whole review, authorization, tests",
        ):
            with self.subTest(focus=focus):
                with self.assertRaisesRegex(
                    leview.LeviewError, "may not negate or narrow"
                ):
                    leview.whole_diff_focus_axes(focus, "fixture")

    def test_changed_anchor_caps_the_opposite_side_blob(self) -> None:
        source = self.root / "client" / "asymmetric.go"
        source.write_text("x" * 128 + "\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "client/asymmetric.go"], check=True)
        subprocess.run(
            [
                "git", "-C", str(self.root), "-c", "user.name=Leview", "-c",
                "user.email=leview@example.invalid", "commit", "-qm", "large base",
            ],
            check=True,
        )
        base = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        source.write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "client/asymmetric.go"], check=True)
        subprocess.run(
            [
                "git", "-C", str(self.root), "-c", "user.name=Leview", "-c",
                "user.email=leview@example.invalid", "commit", "-qm", "small head",
            ],
            check=True,
        )
        head = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        with mock.patch.object(leview, "MAX_SOURCE_ANCHOR_BYTES", 32):
            with self.assertRaisesRegex(leview.LeviewError, "source anchor exceeds"):
                leview.validate_changed_anchor(
                    self.folder,
                    f"base@{base}",
                    f"head@{head}",
                    "client/asymmetric.go",
                    1,
                    "head",
                    "fixture.location",
                )

    def test_inline_anchors_reject_git_trees_as_source_files(self) -> None:
        with self.assertRaisesRegex(leview.LeviewError, "must resolve to a Git blob"):
            leview.git_blob_at_location(
                self.folder,
                f"head@{PINNED_TEST_HEAD_SHA}",
                "client",
                1,
                "fixture.location",
            )

        with self.assertRaisesRegex(leview.LeviewError, "must resolve to a Git blob"):
            leview.validate_changed_anchor(
                self.folder,
                f"base@{PINNED_TEST_BASE_SHA}",
                f"head@{PINNED_TEST_HEAD_SHA}",
                "client",
                1,
                "head",
                "fixture.location",
            )

    def test_pinned_source_context_captures_frozen_anchor_window(self) -> None:
        self.assertEqual(
            leview.source_preview_line(b"tab\tNUL\x00 invalid\xff emoji \xf0\x9f\x98\x80"),
            "tab\tNUL\\x00 invalid\\ufffd emoji \\U0001f600",
        )
        preview = leview.pinned_source_context(
            self.folder,
            f"head@{PINNED_TEST_HEAD_SHA}",
            "client/review.go",
            42,
            "fixture.location",
        )
        self.assertEqual(preview["side"], "head")
        self.assertEqual(preview["pinned_sha"], PINNED_TEST_HEAD_SHA)
        self.assertEqual(preview["start_line"], 41)
        self.assertEqual(preview["end_line"], 43)
        self.assertEqual(
            preview["lines"],
            [
                {"number": 41, "text": "line 41", "anchor": False},
                {"number": 42, "text": "line 42 changed", "anchor": True},
                {"number": 43, "text": "line 43", "anchor": False},
            ],
        )

        first_line = leview.pinned_source_context(
            self.folder,
            f"base@{PINNED_TEST_BASE_SHA}",
            "client/review.go",
            1,
            "fixture.location",
        )
        self.assertEqual(
            first_line["lines"],
            [
                {"number": 1, "text": "line 1", "anchor": True},
                {"number": 2, "text": "line 2", "anchor": False},
            ],
        )

    def test_viewer_renders_line_numbered_pinned_code_context(self) -> None:
        data = base_review()
        data["findings"][0]["_pinned_code_preview"] = {
            "path": "client/review.go",
            "side": "head",
            "pinned_sha": PINNED_TEST_HEAD_SHA,
            "anchor_line": 42,
            "start_line": 41,
            "end_line": 43,
            "lines": [
                {"number": 41, "text": "line 41", "anchor": False},
                {"number": 42, "text": "line 42 changed", "anchor": True},
                {"number": 43, "text": "line 43", "anchor": False},
            ],
        }
        page = leview.render_review_html(data)
        self.assertIn('class="code-preview" aria-label="Pinned code context"', page)
        self.assertIn(
            f'data-path="client/review.go" data-side="head" '
            f'data-pinned-sha="{PINNED_TEST_HEAD_SHA}" data-anchor-line="42"',
            page,
        )
        self.assertIn("Pinned code context", page)
        self.assertIn("HEAD &middot; client/review.go &middot; lines 41-43", page)
        self.assertIn(f'<code title="Frozen review commit">{PINNED_TEST_HEAD_SHA}</code>', page)
        self.assertIn('<div class="code-line" data-line="41">', page)
        self.assertIn('<div class="code-line code-line-anchor" data-line="42" aria-current="true">', page)
        self.assertIn('<span class="code-line-number" aria-hidden="true">42</span>', page)
        self.assertIn("line 42 changed", page)
        self.assertIn("Frozen at review time; the highlighted line is the comment anchor.", page)
        self.assertNotIn("line 42 changed", leview.render_review_markdown(data))

    def test_git_anchor_helpers_reject_invalid_lines_and_sides_before_git(self) -> None:
        with mock.patch.object(leview.subprocess, "run") as git_run:
            for invalid_line in (0, -1, True):
                with self.subTest(helper="blob", line=invalid_line):
                    with self.assertRaisesRegex(leview.LeviewError, "positive integer"):
                        leview.git_blob_at_location(
                            self.folder,
                            f"head@{PINNED_TEST_HEAD_SHA}",
                            "client/review.go",
                            invalid_line,
                            "fixture.location",
                        )
                with self.subTest(helper="changed", line=invalid_line):
                    with self.assertRaisesRegex(leview.LeviewError, "positive integer"):
                        leview.validate_changed_anchor(
                            self.folder,
                            f"base@{PINNED_TEST_BASE_SHA}",
                            f"head@{PINNED_TEST_HEAD_SHA}",
                            "client/review.go",
                            invalid_line,
                            "head",
                            "fixture.location",
                        )

            for invalid_side in ("", "HEAD", "not-a-side", None):
                with self.subTest(side=invalid_side):
                    with self.assertRaisesRegex(leview.LeviewError, "must be base or head"):
                        leview.validate_changed_anchor(
                            self.folder,
                            f"base@{PINNED_TEST_BASE_SHA}",
                            f"head@{PINNED_TEST_HEAD_SHA}",
                            "client/review.go",
                            42,
                            invalid_side,
                            "fixture.location",
                        )
            git_run.assert_not_called()

    def test_copy_all_and_toc_identify_review_level_findings(self) -> None:
        data = base_review()
        finding = dict(data["findings"][0])
        finding.update(
            id="R002",
            title="Review-level lifecycle concern",
            scope="review-level",
            location=None,
        )
        data["findings"].append(finding)
        copied = leview.all_comments_markdown(data["findings"], "direct")
        self.assertIn("### R002 - Review-level - Review-level lifecycle concern", copied)
        page = leview.render_review_html(data)
        self.assertIn("02 / Review-level / Review-level lifecycle concern", page)
        self.assertIn(
            "01 / client/review.go:42 on HEAD / Escape executable-looking review text",
            page,
        )
        self.assertIn('aria-label="Copy direct comment R001"', page)
        self.assertIn('aria-label="Copy question-style comment R002"', page)

    def test_cross_review_skip_is_clean_review_only(self) -> None:
        data = base_review()
        (self.folder / "cross-review-a.md").unlink()
        (self.folder / "cross-review-b.md").unlink()
        (self.folder / "cross-review-skip.md").write_text(
            "# Cross-review skip\n\n## Reason\n\nNo findings.\n\n"
            "## Convergence\n\nIndependent outputs matched.\n\n"
            "## Orchestrator verification\n\nWhole diff checked.\n\n"
            "## Offer\n\nA cross-review remains available.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "only when there are no consolidated"):
            leview.validate_review(data, self.folder)

    def test_cross_review_skip_rejects_primary_candidates_even_if_none_are_consolidated(self) -> None:
        data = base_review()
        data["findings"] = []
        data["review"]["validated_issues"] = 0
        data["review"]["verdict"] = "approve"
        for round_data in data["review"]["clean_rounds"]:
            round_data["baseline_issues"] = 0
            for auditor in round_data["auditors"]:
                auditor["known_comments"] = 0
                path = self.folder / auditor["artifact"]
                path.write_text(
                    path.read_text(encoding="utf-8")
                    .replace("- Baseline issues: `1`", "- Baseline issues: `0`")
                    .replace("- Known comments: `1`", "- Known comments: `0`"),
                    encoding="utf-8",
                )
        (self.folder / "adjudication.md").write_text(
            "# Adjudication\n\n## Accepted findings\n\nNone.\n\n"
            "## Rejected or merged\n\nBoth first-pass candidates were rejected.\n\n"
            "## Issue accounting\n\nNone.\n\n"
            "## Merge recommendation\n\n`approve`\n",
            encoding="utf-8",
        )
        (self.folder / "cross-review-a.md").unlink()
        (self.folder / "cross-review-b.md").unlink()
        (self.folder / "cross-review-skip.md").write_text(
            "# Cross-review skip\n\n## Reason\n\nNo consolidated findings.\n\n"
            "## Convergence\n\nIndependent outputs were adjudicated.\n\n"
            "## Orchestrator verification\n\nWhole diff checked.\n\n"
            "## Offer\n\nA cross-review remains available.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "primary-reviewer candidates"):
            leview.validate_review(data, self.folder)

    def test_provider_specific_effort_is_allowed_only_outside_primaries(self) -> None:
        leview.validate_declared_auditor_metadata(
            "claude-opus-4.1", "thinking", "none", "specialist"
        )
        leview.validate_declared_auditor_metadata(
            "kimi-k3", "not-applicable", "none", "specialist"
        )
        with self.assertRaisesRegex(leview.LeviewError, "known declared reasoning effort"):
            leview.validate_declared_auditor_metadata(
                "claude-opus-4.1",
                "thinking",
                "none",
                "reviewer-a",
                require_known_effort=True,
            )

    def test_future_model_identifier_is_accepted_only_as_declared_metadata(self) -> None:
        leview.validate_declared_auditor_metadata(
            "future-provider-model-v2", "xhigh", "none", "reviewer-a"
        )
        disclosure = leview.AUDITOR_METADATA_DISCLOSURE
        self.assertIn("author-recorded", disclosure)
        self.assertIn("not provider-signed", disclosure)
        self.assertIn("cannot be independently verified", disclosure)

        data = base_review()
        substitution = (
            "The orchestration surface selected future-provider-model-v2 instead of "
            "gpt-5.6-sol."
        )
        for participant in data["review"]["first_pass"]:
            participant["model"] = "future-provider-model-v2"
            participant["substitution"] = substitution
        for round_data in data["review"]["clean_rounds"]:
            for auditor in round_data["auditors"]:
                if auditor["role"] == "reviewer":
                    auditor["model"] = "future-provider-model-v2"
                    auditor["substitution"] = substitution
        leview.validate_review(data)

    def test_complete_provenance_tokens_are_exact_lowercase_productions(self) -> None:
        for field, invalid in (
            ("model", "GPT-5.6-Sol"),
            ("reasoning_effort", "XHIGH"),
            ("substitution", "None"),
        ):
            values = {
                "model": "gpt-5.6-sol",
                "reasoning_effort": "xhigh",
                "substitution": "none",
            }
            values[field] = invalid
            with self.subTest(location="direct", field=field, invalid=invalid):
                with self.assertRaises(leview.LeviewError):
                    leview.validate_declared_auditor_metadata(
                        values["model"],
                        values["reasoning_effort"],
                        values["substitution"],
                        "reviewer-a",
                        require_known_effort=False,
                    )
            data = base_review()
            for participant in data["review"]["first_pass"]:
                participant[field] = invalid
                if field == "model":
                    participant["substitution"] = (
                        "The orchestration surface recorded a case-mutated model token."
                    )
            for round_data in data["review"]["clean_rounds"]:
                for auditor in round_data["auditors"]:
                    auditor[field] = invalid
                    if field == "model":
                        auditor["substitution"] = (
                            "The orchestration surface recorded a case-mutated model token."
                        )
            with self.subTest(location="all-declarations", field=field, invalid=invalid):
                with self.assertRaises(leview.LeviewError):
                    leview.validate_review(data)

        data = base_review()
        data["review"]["clean_rounds"][0]["auditors"][0]["focus"] = (
            "Whole diff: semantics, authorization, and tests"
        )
        with self.assertRaisesRegex(leview.LeviewError, r"exact lowercase.*whole diff:"):
            leview.validate_review(data)

    def test_text_artifacts_have_a_hard_size_limit(self) -> None:
        data = base_review()
        with mock.patch.object(leview, "MAX_TEXT_ARTIFACT_BYTES", 32):
            with self.assertRaisesRegex(leview.LeviewError, "text limit"):
                leview.validate_review(data, self.folder)

    def test_markdown_resource_counts_are_bounded(self) -> None:
        with mock.patch.object(leview, "MAX_TEXT_LINES", 1):
            with self.assertRaisesRegex(leview.LeviewError, "more than 1 lines"):
                leview.clean_text("one\ntwo\nthree", "fixture")
        with mock.patch.object(leview, "MAX_MARKDOWN_DELIMITER_RUNS", 2):
            with self.assertRaisesRegex(leview.LeviewError, "too many backtick"):
                leview.markdown_code_ranges("`x``x```x")
        with mock.patch.object(leview, "MAX_MARKDOWN_STRUCTURAL_TOKENS", 7):
            with self.assertRaisesRegex(leview.LeviewError, "structural punctuation"):
                leview.markdown_link_targets("[]()[]()")

    def test_expanded_generated_outputs_have_a_hard_size_limit(self) -> None:
        data = base_review()
        # The fixture's server and Markdown fit below 8,000 bytes, while the
        # self-contained HTML expands beyond it through previews/copy sources.
        with mock.patch.object(leview, "MAX_TEXT_ARTIFACT_BYTES", 8_000):
            with self.assertRaisesRegex(
                leview.LeviewError,
                r"generated text artifact index\.html exceeds.*text limit",
            ):
                leview.rendered_outputs(data)

    def test_bundled_assets_are_read_exactly_through_the_skill_root(self) -> None:
        self.assertEqual(
            leview.read_bundled_asset("assets/server.py", "server fixture"),
            leview.SERVER_ASSET.read_bytes(),
        )
        for name, source in leview.LICENSE_ASSETS.items():
            with self.subTest(asset=name):
                self.assertEqual(
                    leview.read_bundled_asset(name, "license fixture"),
                    source.read_bytes(),
                )

    def test_bundled_asset_reader_rejects_symlinks_and_oversize_before_read(self) -> None:
        asset_root = self.root / "bundled-assets"
        (asset_root / "assets").mkdir(parents=True)
        external = self.root / "external-server.py"
        external.write_bytes(b"external\n")
        link = asset_root / "assets" / "server.py"
        try:
            link.symlink_to(external)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with (
            mock.patch.object(leview, "SKILL_ROOT", asset_root),
            self.assertRaises(leview.LeviewError),
        ):
            leview.read_bundled_asset("assets/server.py", "symlink asset")

        link.unlink()
        with link.open("wb") as handle:
            handle.truncate(leview.MAX_BUNDLED_ASSET_BYTES + 1)
        with (
            mock.patch.object(leview, "SKILL_ROOT", asset_root),
            mock.patch.object(
                leview.os,
                "read",
                side_effect=AssertionError("oversize asset must fail before read"),
            ) as bounded_read,
            self.assertRaisesRegex(leview.LeviewError, "metadata file exceeds"),
        ):
            leview.read_bundled_asset("assets/server.py", "oversize asset")
        bounded_read.assert_not_called()

    def test_bundled_asset_reader_rejects_parent_swap_during_read(self) -> None:
        asset_root = self.root / "swapped-bundled-assets"
        assets = asset_root / "assets"
        assets.mkdir(parents=True)
        (assets / "server.py").write_bytes(b"trusted bundled server\n")
        retained_assets = asset_root / "assets-retained"
        real_read = leview.os.read
        swapped = False

        def swapping_read(descriptor: int, amount: int) -> bytes:
            nonlocal swapped
            if not swapped:
                assets.rename(retained_assets)
                assets.mkdir()
                (assets / "server.py").write_bytes(b"replacement\n")
                swapped = True
            return real_read(descriptor, amount)

        try:
            with (
                mock.patch.object(leview, "SKILL_ROOT", asset_root),
                mock.patch.object(leview.os, "read", side_effect=swapping_read),
                self.assertRaisesRegex(leview.LeviewError, "path changed"),
            ):
                leview.read_bundled_asset("assets/server.py", "swapped asset")
            self.assertTrue(swapped)
        finally:
            if retained_assets.exists():
                shutil.rmtree(assets)
                retained_assets.rename(assets)

    def test_bundled_asset_parent_handoff_closes_child_on_baseexception(self) -> None:
        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("asset binding handoff interrupted")
        original_open = leview.open_directory_identity_at
        opened_child: int | None = None

        def recording_open(parent: int, name: str, context: str):
            nonlocal opened_child
            result = original_open(parent, name, context)
            if context == "asset handoff parent assets":
                opened_child = result[0]
            return result

        def interrupted_retain(bindings, binding) -> None:
            bindings.append(binding)
            raise sentinel

        with (
            mock.patch.object(
                leview,
                "open_directory_identity_at",
                side_effect=recording_open,
            ),
            mock.patch.object(
                leview,
                "retain_bundled_asset_binding",
                side_effect=interrupted_retain,
            ),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            leview.read_bundled_asset("assets/server.py", "asset handoff")
        self.assertIs(raised.exception, sentinel)
        self.assertIsNotNone(opened_child)
        assert opened_child is not None
        with self.assertRaises(OSError) as closed:
            os.fstat(opened_child)
        self.assertEqual(closed.exception.errno, errno.EBADF)

    def test_validate_caps_existing_generated_output_before_reading_it(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        with (self.folder / "index.html").open("wb") as handle:
            handle.truncate(leview.MAX_TEXT_ARTIFACT_BYTES + 1)
        with self.assertRaisesRegex(
            leview.LeviewError,
            r"generated file index\.html exceeds.*text limit",
        ):
            leview.validate_generated(self.folder)

    def test_validate_retains_every_generated_file_through_final_verification(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        index = self.folder / "index.html"
        trusted = self.folder / "index-trusted.html"
        original_open = leview.ArtifactDirectory.open_regular

        def run_interposed(mutation) -> None:
            mutated = False

            def interposed_open(access, value, context, **kwargs):
                nonlocal mutated
                if value == "server.py" and not mutated:
                    mutation()
                    mutated = True
                return original_open(access, value, context, **kwargs)

            with mock.patch.object(
                leview.ArtifactDirectory,
                "open_regular",
                new=interposed_open,
            ):
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    r"generated (?:output index\.html: artifact path changed|file changed during validation: index\.html)",
                ):
                    leview.validate_generated(self.folder)

        def replace_index() -> None:
            index.rename(trusted)
            index.write_text("<script>replacement</script>\n", encoding="ascii")

        run_interposed(replace_index)
        index.unlink()
        trusted.rename(index)

        def overwrite_index() -> None:
            index.write_text("<script>same inode</script>\n", encoding="ascii")

        run_interposed(overwrite_index)

    def test_validate_closes_duplicated_output_fd_when_fdopen_is_interrupted(self) -> None:
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")

        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        index = self.folder / "index.html"
        real_fdopen = os.fdopen
        interrupted = False

        def interrupted_fdopen(descriptor, *args, **kwargs):
            nonlocal interrupted
            try:
                opened_path = Path(
                    os.readlink(descriptor_directory / str(descriptor))
                )
            except OSError:
                opened_path = None
            if not interrupted and opened_path == index:
                interrupted = True
                raise KeyboardInterrupt("fixture interruption")
            return real_fdopen(descriptor, *args, **kwargs)

        baseline = len(list(descriptor_directory.iterdir()))
        with mock.patch.object(
            leview.os,
            "fdopen",
            side_effect=interrupted_fdopen,
        ):
            with self.assertRaisesRegex(KeyboardInterrupt, "fixture interruption"):
                leview.validate_generated(self.folder)
        self.assertTrue(interrupted)
        self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)

    def test_validate_retained_cleanup_attempts_every_close_without_masking_interrupt(self) -> None:
        data = base_review()
        data["review"]["status"] = "draft"
        self.write_review(data)
        leview.build(self.folder)

        retained_descriptors: set[int] = set()
        attempted_retained_closes: list[int] = []
        failed_retained_closes: list[int] = []
        original_open = leview.ArtifactDirectory.open_regular
        original_verify = leview.ArtifactDirectory.verify_current_identity
        original_close = leview.os.close

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("interrupt final generated-output verification")

        def recording_open(access, value, context, **kwargs):
            descriptor, bindings = original_open(access, value, context, **kwargs)
            if context == "generated output":
                retained_descriptors.add(descriptor)
                retained_descriptors.update(
                    parent_descriptor
                    for parent_descriptor, _name, _identity in bindings
                )
            return descriptor, bindings

        def interrupted_verify(access, context):
            if context == "generated output validation":
                raise sentinel
            return original_verify(access, context)

        def failing_retained_close(descriptor):
            original_close(descriptor)
            if descriptor not in retained_descriptors:
                return
            attempted_retained_closes.append(descriptor)
            if len(failed_retained_closes) < 2:
                failed_retained_closes.append(descriptor)
                raise OSError(errno.EIO, "synthetic retained close failure")

        with (
            mock.patch.object(
                leview.ArtifactDirectory,
                "open_regular",
                new=recording_open,
            ),
            mock.patch.object(
                leview.ArtifactDirectory,
                "verify_current_identity",
                new=interrupted_verify,
            ),
            mock.patch.object(leview.os, "close", side_effect=failing_retained_close),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            leview.validate_generated(self.folder)

        self.assertIs(raised.exception, sentinel)
        self.assertGreater(len(retained_descriptors), 2)
        self.assertEqual(set(attempted_retained_closes), retained_descriptors)
        self.assertEqual(len(failed_retained_closes), 2)

    def test_source_diff_is_required_and_bound_to_pinned_commits(self) -> None:
        data = base_review()
        source = self.folder / "source.diff"
        original = source.read_bytes()
        source.unlink()
        with self.assertRaisesRegex(leview.LeviewError, "missing artifact source.diff"):
            leview.validate_review(data, self.folder)
        source.write_bytes(original + b"drift\n")
        with self.assertRaisesRegex(leview.LeviewError, "does not match"):
            leview.validate_review(data, self.folder)

    def test_present_draft_source_diff_must_match_but_may_be_omitted(self) -> None:
        data = base_review()
        data["review"]["status"] = "draft"
        source = self.folder / "source.diff"
        source.write_bytes(source.read_bytes() + b"draft drift\n")
        with self.assertRaisesRegex(
            leview.LeviewError,
            "source\\.diff does not match the canonical pinned Git diff",
        ):
            leview.validate_review(data, self.folder)

        source.unlink()
        leview.validate_review(data, self.folder)

    def test_present_draft_source_diff_requires_git_commit_pins(self) -> None:
        invalid_pin_pairs = (
            ("", ""),
            ("snapshot@" + "2" * 64, "snapshot@" + "3" * 64),
        )
        for base_ref, head_ref in invalid_pin_pairs:
            with self.subTest(base=base_ref, head=head_ref):
                data = base_review()
                data["review"]["status"] = "draft"
                data["review"]["base"] = base_ref
                data["review"]["head"] = head_ref
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "source\\.diff validation requires.*40-character Git commit SHAs",
                ):
                    leview.validate_review(data, self.folder)

        tree_digest = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", f"{PINNED_TEST_BASE_SHA}^{{tree}}"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        data = base_review()
        data["review"]["status"] = "draft"
        data["review"]["base"] = f"tree@{tree_digest}"
        with self.assertRaisesRegex(
            leview.LeviewError,
            "review\\.base.*available Git commit",
        ):
            leview.validate_review(data, self.folder)

    def test_canonical_git_environment_drops_all_inherited_git_controls(self) -> None:
        injected = {
            "GIT_OBJECT_DIRECTORY": "/tmp/untrusted-objects",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "diff.external",
            "GIT_CONFIG_VALUE_0": "/tmp/untrusted-diff",
            "GIT_TRACE": "/tmp/untrusted-trace",
            "PATH": "/tmp/untrusted-path",
            "LD_PRELOAD": "/tmp/untrusted-loader.so",
            "DYLD_INSERT_LIBRARIES": "/tmp/untrusted-loader.dylib",
            "HTTPS_PROXY": "https://secret-proxy.invalid",
            "HOME": "/tmp/untrusted-home",
            "XDG_CONFIG_HOME": "/tmp/untrusted-xdg",
            "GH_TOKEN": "secret-gh-token",
            "GITHUB_TOKEN": "secret-github-token",
            "AWS_SECRET_ACCESS_KEY": "secret-aws-key",
            "LANG": "host-locale",
            "LC_ALL": "host-locale",
        }
        with mock.patch.dict(os.environ, injected, clear=False):
            environment = leview.canonical_source_diff_environment()
        self.assertEqual(
            environment,
            {
                "LANG": "C",
                "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_OPTIONAL_LOCKS": "0",
            },
        )

    def test_git_executable_ignores_parent_path_and_rejects_empty_trusted_path(self) -> None:
        fake_git = self.root / "git"
        fake_git.write_text("#!/bin/sh\nexit 99\n", encoding="ascii")
        fake_git.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.root)}, clear=False):
            trusted_git = leview.git_executable()
        self.assertTrue(os.path.isabs(trusted_git))
        self.assertNotEqual(Path(trusted_git), fake_git)

        previous = Path.cwd()
        try:
            os.chdir(self.root)
            with (
                mock.patch.object(leview, "TRUSTED_GIT_SEARCH_PATH", ""),
                mock.patch.object(
                    leview.shutil,
                    "which",
                    side_effect=AssertionError("empty path must fail before executable lookup"),
                ) as lookup,
                self.assertRaisesRegex(leview.LeviewError, "search path is unavailable"),
            ):
                leview.git_executable()
            lookup.assert_not_called()
        finally:
            os.chdir(previous)

    def test_git_executable_rejects_writable_or_current_owned_path_components(self) -> None:
        regular = stat.S_IFREG | 0o555
        directory = stat.S_IFDIR | 0o555
        safe_metadata = {
            "/trusted/bin/git": SimpleNamespace(st_mode=regular, st_uid=0),
            "/trusted/bin": SimpleNamespace(st_mode=directory, st_uid=0),
            "/trusted": SimpleNamespace(st_mode=directory, st_uid=0),
            "/": SimpleNamespace(st_mode=directory, st_uid=0),
        }

        def exercise(changes, label: str) -> None:
            metadata = dict(safe_metadata)
            metadata.update(changes)

            def fake_stat(path, **_kwargs):
                return metadata[str(path)]

            def fake_access(path, requested_mode, **_kwargs):
                return requested_mode == os.X_OK

            with (
                mock.patch.object(leview.os, "geteuid", return_value=1000),
                mock.patch.object(leview.shutil, "which", return_value="/trusted/bin/git"),
                mock.patch.object(leview.os.path, "realpath", side_effect=lambda value: value),
                mock.patch.object(leview.os, "stat", side_effect=fake_stat),
                mock.patch.object(leview.os, "access", side_effect=fake_access),
                self.assertRaisesRegex(leview.LeviewError, "owned or writable"),
            ):
                leview.git_executable()

        exercise(
            {"/trusted": SimpleNamespace(st_mode=stat.S_IFDIR | 0o777, st_uid=0)},
            "writable ancestor",
        )
        exercise(
            {"/trusted/bin/git": SimpleNamespace(st_mode=regular, st_uid=1000)},
            "current-owned read-only executable",
        )
        exercise(
            {"/trusted/bin": SimpleNamespace(st_mode=directory, st_uid=1000)},
            "current-owned read-only directory",
        )

    def test_git_executable_rejects_root_before_lookup(self) -> None:
        with (
            mock.patch.object(leview.os, "geteuid", return_value=0),
            mock.patch.object(
                leview.shutil,
                "which",
                side_effect=AssertionError("root reached executable lookup"),
            ) as lookup,
            self.assertRaisesRegex(leview.LeviewError, "does not support root"),
        ):
            leview.git_executable()
        lookup.assert_not_called()

    def test_git_work_budget_fails_before_spawning_a_child(self) -> None:
        self.assertGreaterEqual(
            leview.MAX_GIT_COMMANDS_PER_VALIDATION,
            leview.MAX_GIT_COMMANDS_PER_INLINE_FINDING * leview.MAX_FINDINGS
            + leview.MAX_GIT_FIXED_COMMAND_RESERVE,
        )
        environment = leview.canonical_source_diff_environment()
        with leview.bounded_git_validation():
            with (
                mock.patch.object(leview, "MAX_GIT_COMMANDS_PER_VALIDATION", 0),
                mock.patch.object(leview.subprocess, "run") as git_run,
                self.assertRaisesRegex(leview.LeviewError, "command safety limit"),
            ):
                leview.run_git(
                    ["--version"],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                )
            git_run.assert_not_called()

        with leview.bounded_git_validation() as session:
            session.deadline = time.monotonic() - 1
            with (
                mock.patch.object(leview.subprocess, "run") as git_run,
                self.assertRaisesRegex(leview.LeviewError, "wall-time safety limit"),
            ):
                leview.run_git(
                    ["--version"],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                )
            git_run.assert_not_called()

    def test_streaming_git_bounds_output_before_destination_accumulation(self) -> None:
        read_descriptor, write_descriptor = os.pipe()
        os.write(write_descriptor, b"12345")
        os.close(write_descriptor)

        class FakeProcess:
            def __init__(self) -> None:
                self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                self.returncode = None
                self.pid = 424242
                self.waits: list[float | None] = []

            def wait(self, timeout=None):
                self.waits.append(timeout)
                self.returncode = 0
                return self.returncode

        class RecordingDestination:
            def __init__(self) -> None:
                self.writes: list[bytes] = []

            def write(self, payload: bytes) -> int:
                self.writes.append(payload)
                return len(payload)

        process = FakeProcess()
        destination = RecordingDestination()
        trusted_git = leview.git_executable()
        with (
            mock.patch.object(leview.subprocess, "Popen", return_value=process) as popen,
            mock.patch.object(leview.os, "killpg") as killpg,
            self.assertRaisesRegex(leview.LeviewError, "statistics exceed"),
        ):
            leview.run_git_streaming_stdout(
                [trusted_git, "--version"],
                environment=leview.canonical_source_diff_environment(),
                pass_fds=(),
                timeout=10,
                output_limit=4,
                limit_message="local Git diff statistics exceed the safety limit",
                timeout_message="local Git diff statistics calculation timed out",
                destination=destination,
            )
        self.assertEqual(destination.writes, [])
        self.assertEqual(
            killpg.call_args_list,
            [
                mock.call(process.pid, leview.signal.SIGTERM),
                mock.call(process.pid, leview.signal.SIGKILL),
            ],
        )
        self.assertEqual(process.waits, [1])
        self.assertTrue(process.stdout.closed)
        command, = popen.call_args.args
        self.assertEqual(command[0], trusted_git)
        self.assertTrue(os.path.isabs(command[0]))
        self.assertEqual(
            popen.call_args.kwargs["env"],
            leview.canonical_source_diff_environment(),
        )
        self.assertIs(popen.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(popen.call_args.kwargs["stderr"], subprocess.DEVNULL)
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_streaming_git_reaps_on_timeout_and_base_exception(self) -> None:
        class SyntheticBaseException(BaseException):
            pass

        class RaisingDestination:
            def __init__(self, error: BaseException) -> None:
                self.error = error

            def write(self, _payload: bytes) -> int:
                raise self.error

        def fake_process(payload: bytes):
            read_descriptor, write_descriptor = os.pipe()
            if payload:
                os.write(write_descriptor, payload)
            if payload:
                os.close(write_descriptor)

            class FakeProcess:
                def __init__(self) -> None:
                    self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                    self.returncode = None
                    self.pid = 434343
                    self.waits: list[float | None] = []

                def wait(self, timeout=None):
                    self.waits.append(timeout)
                    self.returncode = -15
                    return self.returncode

            return FakeProcess(), None if payload else write_descriptor

        trusted_git = leview.git_executable()
        sentinel = SyntheticBaseException("stop")
        process, open_writer = fake_process(b"x")
        self.assertIsNone(open_writer)
        with (
            mock.patch.object(leview.subprocess, "Popen", return_value=process),
            mock.patch.object(leview.os, "killpg") as killpg,
            self.assertRaises(SyntheticBaseException) as caught,
        ):
            leview.run_git_streaming_stdout(
                [trusted_git, "--version"],
                environment=leview.canonical_source_diff_environment(),
                pass_fds=(),
                timeout=10,
                output_limit=10,
                limit_message="limit",
                timeout_message="timeout",
                destination=RaisingDestination(sentinel),
            )
        self.assertIs(caught.exception, sentinel)
        self.assertEqual(
            killpg.call_args_list,
            [
                mock.call(process.pid, leview.signal.SIGTERM),
                mock.call(process.pid, leview.signal.SIGKILL),
            ],
        )
        self.assertEqual(process.waits, [1])
        self.assertTrue(process.stdout.closed)

        process, open_writer = fake_process(b"")
        assert open_writer is not None
        try:
            with (
                mock.patch.object(leview.subprocess, "Popen", return_value=process),
                mock.patch.object(leview.os, "killpg") as killpg,
                mock.patch.object(leview.time, "monotonic", side_effect=(10.0, 12.0)),
                self.assertRaisesRegex(leview.LeviewError, "timed out"),
            ):
                leview.run_git_streaming_stdout(
                    [trusted_git, "--version"],
                    environment=leview.canonical_source_diff_environment(),
                    pass_fds=(),
                    timeout=1,
                    output_limit=10,
                    limit_message="limit",
                    timeout_message="streaming Git timed out",
                )
            self.assertEqual(
                killpg.call_args_list,
                [
                    mock.call(process.pid, leview.signal.SIGTERM),
                    mock.call(process.pid, leview.signal.SIGKILL),
                ],
            )
            self.assertEqual(process.waits, [1])
            self.assertTrue(process.stdout.closed)
        finally:
            os.close(open_writer)

    def test_streaming_git_kills_term_ignoring_descendant_before_reap(self) -> None:
        read_descriptor, write_descriptor = os.pipe()
        os.write(write_descriptor, b"too-large")
        os.close(write_descriptor)

        class FakeProcess:
            def __init__(self) -> None:
                self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                self.returncode = None
                self.pid = 444444
                self.leader_exited = False
                self.descendant_alive = True
                self.reaped = False

            def wait(self, timeout=None):
                self.assertions.append(timeout)
                if self.descendant_alive:
                    raise AssertionError("descendant survived until leader reap")
                self.reaped = True
                self.returncode = -15
                return self.returncode

        process = FakeProcess()
        process.assertions = []
        signals: list[int] = []

        def interposed_killpg(pid: int, requested_signal: int) -> None:
            self.assertEqual(pid, process.pid)
            signals.append(requested_signal)
            if requested_signal == leview.signal.SIGTERM:
                process.leader_exited = True
                return
            self.assertTrue(process.leader_exited)
            self.assertEqual(requested_signal, leview.signal.SIGKILL)
            process.descendant_alive = False

        with (
            mock.patch.object(leview.subprocess, "Popen", return_value=process),
            mock.patch.object(leview.os, "killpg", side_effect=interposed_killpg),
            self.assertRaisesRegex(leview.LeviewError, "limit"),
        ):
            leview.run_git_streaming_stdout(
                [leview.git_executable(), "--version"],
                environment=leview.canonical_source_diff_environment(),
                pass_fds=(),
                timeout=10,
                output_limit=1,
                limit_message="streaming Git limit",
                timeout_message="timeout",
            )
        self.assertEqual(
            signals,
            [leview.signal.SIGTERM, leview.signal.SIGKILL],
        )
        self.assertTrue(process.reaped)
        self.assertEqual(process.assertions, [1])
        self.assertTrue(process.stdout.closed)

    def test_streaming_git_retries_interrupted_reap_and_preserves_original(self) -> None:
        class OriginalAbort(BaseException):
            pass

        class WaitAbort(BaseException):
            pass

        class RaisingDestination:
            def __init__(self, error: BaseException) -> None:
                self.error = error

            def write(self, _payload: bytes) -> int:
                raise self.error

        for wait_error in (WaitAbort("wait interrupted"), KeyboardInterrupt()):
            with self.subTest(wait_error=type(wait_error).__name__):
                read_descriptor, write_descriptor = os.pipe()
                os.write(write_descriptor, b"x")
                os.close(write_descriptor)

                class FakeProcess:
                    def __init__(self) -> None:
                        self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                        self.returncode = None
                        self.pid = 454545
                        self.waits: list[float | None] = []

                    def wait(self, timeout=None):
                        self.waits.append(timeout)
                        if len(self.waits) == 1:
                            raise wait_error
                        self.returncode = -9
                        return self.returncode

                    def poll(self):
                        raise AssertionError("successful retry must make polling unnecessary")

                process = FakeProcess()
                original = OriginalAbort("original stream failure")
                with (
                    mock.patch.object(
                        leview.subprocess,
                        "Popen",
                        return_value=process,
                    ),
                    mock.patch.object(leview.os, "killpg") as killpg,
                    self.assertRaises(OriginalAbort) as caught,
                ):
                    leview.run_git_streaming_stdout(
                        [leview.git_executable(), "--version"],
                        environment=leview.canonical_source_diff_environment(),
                        pass_fds=(),
                        timeout=10,
                        output_limit=10,
                        limit_message="limit",
                        timeout_message="timeout",
                        destination=RaisingDestination(original),
                    )
                self.assertIs(caught.exception, original)
                self.assertEqual(
                    killpg.call_args_list,
                    [
                        mock.call(process.pid, leview.signal.SIGTERM),
                        mock.call(process.pid, leview.signal.SIGKILL),
                    ],
                )
                self.assertEqual(process.waits, [1, 1])
                self.assertTrue(process.stdout.closed)
                self.assertTrue(
                    any(
                        "streaming Git termination: 1 cleanup operation" in note
                        for note in getattr(original, "__notes__", ())
                    )
                )
                wait_error.__traceback__ = None

    def test_streaming_git_reserves_budget_and_rejects_extra_environment(self) -> None:
        trusted_git = leview.git_executable()
        environment = leview.canonical_source_diff_environment()
        with leview.bounded_git_validation() as session:
            session.deadline = time.monotonic() - 1
            with (
                mock.patch.object(leview.subprocess, "Popen") as popen,
                self.assertRaisesRegex(leview.LeviewError, "wall-time safety limit"),
            ):
                leview.run_git_streaming_stdout(
                    [trusted_git, "--version"],
                    environment=environment,
                    pass_fds=(),
                    timeout=1,
                    output_limit=10,
                    limit_message="limit",
                    timeout_message="timeout",
                )
            popen.assert_not_called()

        hostile_environment = dict(environment)
        hostile_environment["PATH"] = str(self.root)
        with (
            mock.patch.object(leview.subprocess, "Popen") as popen,
            self.assertRaisesRegex(leview.LeviewError, "exact allowlist"),
        ):
            leview.run_git_streaming_stdout(
                [trusted_git, "--version"],
                environment=hostile_environment,
                pass_fds=(),
                timeout=1,
                output_limit=10,
                limit_message="limit",
                timeout_message="timeout",
            )
        popen.assert_not_called()

    def test_repeated_inline_anchors_reuse_one_pinned_git_observation(self) -> None:
        original_run = leview.subprocess.run
        with (
            leview.ArtifactDirectory(self.folder) as access,
            leview.bounded_git_validation(),
            mock.patch.object(leview.subprocess, "run", wraps=original_run) as git_run,
        ):
            def verify_anchor() -> None:
                leview.git_blob_at_location(
                    self.folder,
                    f"head@{PINNED_TEST_HEAD_SHA}",
                    "client/review.go",
                    42,
                    "fixture.location",
                    access=access,
                )
                leview.validate_changed_anchor(
                    self.folder,
                    f"base@{PINNED_TEST_BASE_SHA}",
                    f"head@{PINNED_TEST_HEAD_SHA}",
                    "client/review.go",
                    42,
                    "head",
                    "fixture.location",
                    access=access,
                )

            verify_anchor()
            first_count = git_run.call_count
            self.assertGreater(first_count, 0)
            verify_anchor()
            self.assertEqual(git_run.call_count, first_count)

    def test_canonical_diff_overrides_submodule_ignore_configuration(self) -> None:
        with leview.isolated_git_metadata(self.root) as (
            git_dir,
            _environment,
            _pass_fds,
        ):
            command = leview.canonical_source_diff_command(
                git_dir, PINNED_TEST_BASE_SHA, PINNED_TEST_HEAD_SHA
            )
            self.assertEqual(command[0], leview.git_executable())
            self.assertTrue(os.path.isabs(command[0]))
            self.assertIn("--ignore-submodules=none", command)
            self.assertIn("-c", command)
            self.assertIn("core.bare=true", command)

    def test_canonical_source_diff_is_stream_bounded_before_capture(self) -> None:
        data = base_review()
        (self.folder / "source.diff").write_bytes(b"x")
        with mock.patch.object(leview, "MAX_SOURCE_DIFF_BYTES", 1):
            with self.assertRaisesRegex(leview.LeviewError, "canonical pinned diff exceeds"):
                leview.validate_review(data, self.folder)

    def test_artifact_cli_rejects_symlinked_input_components(self) -> None:
        repository_alias = self.root / "repository-alias"
        try:
            repository_alias.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        alias = repository_alias / "lreview" / "sample-review"
        normalized = leview.resolve_folder(alias)
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.validate_generated(normalized)

        review_alias = self.folder / "review.json"
        review_alias.symlink_to(self.folder / "brief.md")
        normalized = leview.resolve_folder(review_alias)
        with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
            leview.load_review(normalized)

    def test_cli_normalization_has_no_preopen_retarget_gap(self) -> None:
        normalized = leview.resolve_folder(self.folder)
        original = self.folder.with_name("sample-review-original")
        replacement = self.root / "replacement" / "lreview" / "sample-review"
        replacement.mkdir(parents=True)
        self.folder.rename(original)
        try:
            normalized.symlink_to(replacement, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            original.rename(self.folder)
            self.skipTest(f"symlinks unavailable: {error}")
        try:
            with self.assertRaisesRegex(leview.LeviewError, "must not be a symlink"):
                leview.build(normalized)
            self.assertEqual(list(replacement.iterdir()), [])
        finally:
            normalized.unlink()
            original.rename(self.folder)

    def test_cli_validate_uses_one_artifact_descriptor_selection(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        original_enter = leview.ArtifactDirectory.__enter__
        selections = 0

        def counted_enter(access):
            nonlocal selections
            selections += 1
            return original_enter(access)

        arguments = ["leview.py", "validate", str(self.folder / "review.json")]
        with (
            mock.patch.object(sys, "argv", arguments),
            mock.patch.object(
                leview.ArtifactDirectory,
                "__enter__",
                counted_enter,
            ),
            mock.patch.object(sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(leview.main(), 0)
        self.assertEqual(selections, 1)

    def test_structured_headings_inside_fences_or_comments_do_not_count(self) -> None:
        data = base_review()
        path = self.folder / "reviewer-a.md"
        path.write_text(
            "# Hidden reviewer\n\n```md\n## Scope\nAll.\n## Findings\nNone.\n"
            "## Clean categories\nNone.\n## Limitations\nNone.\n```\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must contain ## Scope"):
            leview.validate_review(data, self.folder)

        path.write_text(
            "# Hidden reviewer\n\n<!--\n## Scope\nAll.\n## Findings\nNone.\n"
            "## Clean categories\nNone.\n## Limitations\nNone.\n-->\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

    def test_structured_sections_reject_unconsumed_content(self) -> None:
        with self.assertRaisesRegex(leview.LeviewError, "unexpected section"):
            leview.require_sections(
                "# Record\n\n## One\nBody.\n\n## Unexpected\nHidden issue.\n\n## Two\nBody.\n",
                ("## One", "## Two"),
                "record",
            )

        with self.assertRaisesRegex(leview.LeviewError, "preamble.*unconsumed"):
            leview.require_sections(
                "# Record\n\nUnconsumed payload.\n\n## One\nBody.\n\n## Two\nBody.\n",
                ("## One", "## Two"),
                "record",
            )

        metadata_before_title = (
            "- Base: `main@0000000000000000000000000000000000000000`\n\n"
            "# Record\n\n## One\nBody.\n\n## Two\nBody.\n"
        )
        with self.assertRaisesRegex(leview.LeviewError, "must begin.*H1"):
            leview.require_sections(
                metadata_before_title,
                ("## One", "## Two"),
                "record",
                preamble_consumed=leview.metadata_line_ranges(
                    metadata_before_title,
                    ("Base",),
                ),
            )

        with self.assertRaisesRegex(leview.LeviewError, "section ## One must not be empty"):
            leview.require_sections(
                "# Record\n\n## One\n\n[ref]: https://example.com/evidence\n\n"
                "## Two\nBody.\n",
                ("## One", "## Two"),
                "record",
            )

        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.require_sections(
                "# Record\n\n## One\n\n[](https://example.com/evidence)\n\n"
                "## Two\nBody.\n",
                ("## One", "## Two"),
                "record",
            )

        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.require_sections(
                "# [](https://example.com/evidence)\n\n## One\nBody.\n\n## Two\nBody.\n",
                ("## One", "## Two"),
                "record",
            )

        candidate_sections = {
            "## Candidates": (
                "Unnumbered actionable candidate.\n\n"
                "### Candidate 1\n\nCounted candidate."
            ),
            "## Adjudication": (
                "### Candidate 1\n\n"
                "- Verdict: REJECTED\n"
                "- Reason: Source tracing disproves this candidate."
            ),
        }
        with self.assertRaisesRegex(leview.LeviewError, "before its first"):
            leview.validate_round_candidates(candidate_sections, 1, "round")

        finding_section = leview.require_sections(
            self.reviewer_record("Reviewer"),
            ("## Scope", "## Findings", "## Clean categories", "## Limitations"),
            "reviewer",
        )["## Findings"]
        for malformed in (
            "Uncounted finding.\n\n" + finding_section,
            finding_section + "\n### F01. Uncounted finding\n",
            finding_section + "\nUnconsumed finding prose.\n",
        ):
            with self.subTest(malformed=malformed[:24]), self.assertRaises(
                leview.LeviewError
            ):
                leview.validate_reviewer_findings(malformed, "reviewer.Findings")

        verdict_section = leview.require_sections(
            self.cross_review_record("Cross", "B"),
            ("## Verdicts", "## Most valuable", "## Drop or downgrade"),
            "cross-review",
        )["## Verdicts"]
        for malformed in (
            "Uncounted verdict.\n\n" + verdict_section,
            verdict_section + "\n### B01. Uncounted verdict\n",
            verdict_section + "\nUnconsumed verdict prose.\n",
        ):
            with self.subTest(malformed=malformed[:24]), self.assertRaises(
                leview.LeviewError
            ):
                leview.validate_cross_review_verdicts(
                    malformed, "B", 1, "cross-review.Verdicts"
                )

        with self.assertRaisesRegex(leview.LeviewError, "unconsumed"):
            leview.validate_issue_accounting(
                "- R001: `1` - One complete rationale.\nUncounted issue.",
                [{"id": "R001"}],
                1,
                "adjudication.Issue accounting",
            )

    def test_hidden_html_cannot_supply_structured_section_substance(self) -> None:
        data = base_review()
        path = self.folder / "reviewer-a.md"
        path.write_text(
            self.reviewer_record("Reviewer A").replace(
                "Whole diff.", '<span hidden>Whole diff.</span>', 1
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

        path.write_text(
            self.reviewer_record("Reviewer A").replace(
                "Whole diff.", "<details><summary></summary>Whole diff.</details>", 1
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

    def test_visible_markdown_uses_the_supported_renderer_as_its_authority(self) -> None:
        nested = "<div hidden>" * 2_000 + "concealed" + "</div>" * 2_000
        self.assertEqual(leview.visible_markdown(nested + "visible"), nested + "visible")
        self.assertEqual(
            leview.visible_markdown(
                '<span style="visibility: hidden">concealed</span><em>shown</em>'
            ),
            '<span style="visibility: hidden">concealed</span><em>shown</em>',
        )

    def test_visible_markdown_handles_many_code_spans_in_one_pass(self) -> None:
        value = "prefix " + " ".join(f"`token-{index}`" for index in range(5_000))
        visible = leview.visible_markdown(value)
        self.assertTrue(visible.startswith("prefix token-0"))
        self.assertTrue(visible.endswith("token-4999"))
        self.assertEqual(visible.count("token-"), 5_000)

    def test_markdown_code_ranges_handles_many_unmatched_run_lengths(self) -> None:
        value = " ".join("`" * length for length in range(1, 501))
        self.assertEqual(leview.markdown_code_ranges(value), [])

    def test_complete_records_are_bound_to_canonical_counts_and_verdict(self) -> None:
        data = base_review()
        adjudication = self.folder / "adjudication.md"
        original = adjudication.read_text(encoding="utf-8")
        adjudication.write_text(
            original.replace("- R001: `1`", "- R001: `2`"),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must sum"):
            leview.validate_review(data, self.folder)

        adjudication.write_text(
            original.replace("`request-changes`", "`approve`"),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "merge recommendation"):
            leview.validate_review(data, self.folder)

        adjudication.write_text(
            original.replace(
                "`request-changes`",
                '[Approve](https://example.com/proof "`request-changes`")',
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "merge recommendation"):
            leview.validate_review(data, self.folder)

    def test_structured_metadata_uses_exact_documented_enum_productions(self) -> None:
        data = base_review()
        reviewer = self.folder / "reviewer-a.md"
        original_reviewer = reviewer.read_text(encoding="utf-8")
        sections = leview.require_sections(
            original_reviewer,
            ("## Scope", "## Findings", "## Clean categories", "## Limitations"),
            "reviewer",
        )
        self.assertEqual(
            leview.validate_reviewer_findings(sections["## Findings"], "reviewer"),
            ["F1"],
        )

        for original, invalid, error in (
            ("- Severity: High", "- Severity: `High`", "Severity is invalid"),
            (
                "- Verification: REPRODUCED",
                "- Verification: `REPRODUCED`",
                "Verification is invalid",
            ),
            ("- Severity: High", "- Severity: High   ", "Severity metadata field"),
        ):
            with self.subTest(invalid=invalid):
                reviewer.write_text(
                    original_reviewer.replace(original, invalid),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(leview.LeviewError, error):
                    leview.validate_review(data, self.folder)

        reviewer.write_text(original_reviewer, encoding="utf-8")
        cross_review = self.folder / "cross-review-a.md"
        cross_review.write_text(
            cross_review.read_text(encoding="utf-8").replace(
                "- Verdict: AGREE", "- Verdict: `AGREE`"
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Verdict is invalid"):
            leview.validate_review(data, self.folder)

    def test_canonical_metadata_rejects_boundary_padding(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        brief.write_text(
            brief.read_text(encoding="utf-8").replace(
                f"- Base: `{data['review']['base']}`",
                f"- Base: `{data['review']['base']}`   ",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Base metadata field"):
            leview.validate_review(data, self.folder)

    def test_complete_reviewer_and_cross_review_records_require_structure(self) -> None:
        data = base_review()
        (self.folder / "reviewer-a.md").write_text(
            "# Reviewer A\n\n## Scope\n\nAll.\n\n## Findings\n\nOne.\n\n"
            "## Clean categories\n\nNone.\n\n## Limitations\n\nNone.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "structured ### finding blocks"):
            leview.validate_review(data, self.folder)

        (self.folder / "reviewer-a.md").write_text(
            self.reviewer_record("Reviewer A"), encoding="utf-8"
        )
        (self.folder / "cross-review-a.md").write_text(
            "# Cross A\n\n## Verdicts\n\nAgree.\n\n## Most valuable\n\nR001.\n\n"
            "## Drop or downgrade\n\nNone.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "adjudicate every opposing candidate"):
            leview.validate_review(data, self.folder)

    def test_brief_must_bind_exact_base_and_head(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        brief.write_text(
            brief.read_text(encoding="utf-8").replace(data["review"]["base"], "main@" + "f" * 40),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "bind the exact review.base"):
            leview.validate_review(data, self.folder)

    def test_complete_brief_base_ref_sha_matches_the_live_github_base_tip(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        brief.write_text(
            brief.read_text(encoding="utf-8").replace(
                f"- Expected base ref SHA: `{PINNED_TEST_BASE_SHA}`",
                f"- Expected base ref SHA: `{PINNED_TEST_HEAD_SHA}`",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(
            leview.LeviewError,
            "Expected base ref SHA must match the GitHub remote base tip",
        ):
            leview.validate_review(data, self.folder)

    def test_complete_brief_requires_isolation_and_exact_status_provenance(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        original = brief.read_text(encoding="utf-8")
        brief.write_text(
            original.replace(
                "- Ref namespace: `refs/leview/sample-review/run-20260808/`\n",
                "",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Ref namespace"):
            leview.validate_review(data, self.folder)

        brief.write_text(
            original.replace("```text\n<clean>\n```", "Clean.", 1),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "exactly one fenced block"):
            leview.validate_review(data, self.folder)

        brief.write_text(
            original.replace(
                leview.CANONICAL_STATUS_COMMAND,
                "git status --short --untracked-files=no",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "Status command is not canonical"):
            leview.validate_review(data, self.folder)

    def test_complete_brief_revalidates_the_exact_live_helper_owned_worktree(self) -> None:
        data = base_review()
        leview.validate_review(data, self.folder)
        self.worktree_verifier.assert_called_with(
            str(self.root / "worktrees" / "sample-review"),
            namespace="refs/leview/sample-review/run-20260808/",
            base_ref="refs/leview/sample-review/run-20260808/base",
            head_ref="refs/leview/sample-review/run-20260808/head",
            expected_base_sha=PINNED_TEST_BASE_SHA,
            expected_head_sha=PINNED_TEST_HEAD_SHA,
        )

        self.worktree_verifier.reset_mock()
        self.worktree_verifier.return_value = " M client/review.go"
        with self.assertRaisesRegex(
            leview.LeviewError,
            "final status does not match the live helper-owned worktree",
        ):
            leview.validate_review(data, self.folder)
        self.worktree_verifier.assert_called_once()

        self.worktree_verifier.reset_mock()
        self.worktree_verifier.side_effect = leview.LeviewError(
            "helper-owned run is unavailable"
        )
        with self.assertRaisesRegex(
            leview.LeviewError,
            "helper-owned run is unavailable",
        ):
            leview.validate_review(data, self.folder)

    def test_complete_non_github_targets_fail_closed_as_draft_only(self) -> None:
        for kind in ("branch", "commit-range"):
            data = base_review()
            data["review"]["target"] = {"kind": kind, "github": None}
            data["review"]["repository"] = ""
            data["review"]["target_url"] = ""
            with self.subTest(kind=kind), self.assertRaisesRegex(
                leview.LeviewError,
                "complete certification currently requires.*github-pr",
            ):
                leview.validate_review(data)

    def test_complete_brief_rejects_noncanonical_or_root_equivalent_worktrees(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        original = brief.read_text(encoding="utf-8")
        canonical_line = f"- Owned worktree: `{self.root / 'worktrees' / 'sample-review'}`"
        for invalid in (
            "/tmp/..",
            "/tmp/./review",
            "/tmp//review",
            "C:\\temp\\..",
            "C:\\temp\\.. ",
            "C:\\temp\\review.",
            "C:\\temp\\review ",
            "C:\\temp\\NUL",
            "C:\\temp\\nul.txt",
            "C:\\temp\\COM1.txt",
            "C:\\temp\\file:stream",
            "C:\\",
            "\\\\server\\share",
            "\\\\server\\share\\review\\..",
            "\\\\server\\share\\dir\\.. ",
            "\\\\server\\share\\NUL",
            "\\\\?\\C:\\temp\\review",
            "\\\\.\\C:\\temp\\review",
        ):
            with self.subTest(invalid=invalid):
                brief.write_text(
                    original.replace(canonical_line, f"- Owned worktree: `{invalid}`"),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "Owned worktree.*(?:canonical|path components|Windows|colon|whitespace)",
                ):
                    leview.validate_review(data, self.folder)
        brief.write_text(original, encoding="utf-8")
        for valid in (
            "/tmp/leview-review",
            "C:\\temp\\leview-review",
            "C:/temp/leview-review",
            "\\\\server\\share\\leview-review",
            "C:\\temp\\com10",
            "C:\\temp\\nul-safe",
        ):
            with self.subTest(valid=valid):
                leview.validate_owned_worktree_path(valid, "Owned worktree")

    def test_complete_brief_requires_clean_initial_and_final_tracked_status(self) -> None:
        data = base_review()
        brief = self.folder / "brief.md"
        original = brief.read_text(encoding="utf-8")
        for heading in ("Initial", "Final"):
            with self.subTest(heading=heading):
                dirty = original.replace(
                    f"## {heading} git status\n\n```text\n<clean>\n```",
                    f"## {heading} git status\n\n```text\n M client/review.go\n```",
                )
                brief.write_text(dirty, encoding="utf-8")
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    "requires clean initial and final tracked-source snapshots",
                ):
                    leview.validate_review(data, self.folder)
        brief.write_text(original, encoding="utf-8")

    def test_tracked_only_status_snapshot_rejects_impossible_entries(self) -> None:
        for invalid in (
            "?? untracked.txt",
            "!! ignored.log",
            "   blank.txt",
            "U  lone.txt",
            "AR old -> new",
            "MC old -> new",
            " M raw whitespace.txt",
            " M raw\twhitespace.txt",
            ' M "plain.txt"',
            ' M "unterminated',
            ' M "bad\\x20escape"',
            ' M "nul\\000name"',
            "R  renamed.txt",
            " M old -> new",
            "R  old -> new -> extra",
            " M /etc/passwd",
            " M path//child",
            " M ./child",
            " M path/../child",
            " M path/",
            "R  same -> same",
            "R  /old -> new",
            "R  old -> /new",
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(
                leview.LeviewError,
                "(?:untracked-files=no|porcelain-v1|worktree-relative|self-rename)",
            ):
                leview.validate_status_snapshot(f"```text\n{invalid}\n```", "status")
        valid = (
            " M modified.txt",
            "M  staged.txt",
            "MM both.txt",
            "T  type-change.txt",
            " A intent-to-add.txt",
            " m module",
            "A  added.txt",
            "D  deleted.txt",
            "RM old -> new",
            ' C "old name" -> "new name"',
            'R  "old\\\\name" -> "new\\\\name"',
            ' M "caf\\303\\251"',
            "UU conflict.txt",
        )
        leview.validate_status_snapshot(
            "```text\n" + "\n".join(valid) + "\n```", "status"
        )
        for duplicate in (
            " M same.txt\nA  same.txt",
            " M same.txt\nR  old.txt -> same.txt",
        ):
            with self.subTest(duplicate=duplicate), self.assertRaisesRegex(
                leview.LeviewError, "duplicate/conflicting"
            ):
                leview.validate_status_snapshot(
                    f"```text\n{duplicate}\n```", "status"
                )

    def test_windows_status_snapshot_rejects_normalized_aliases(self) -> None:
        for invalid in (
            " M NUL",
            " M nul.txt",
            " M dir/name.",
            " M dir/name ",
            " M file:stream",
            ' M "dir\\\\name"',
            " M COM1.log",
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(
                leview.LeviewError,
                "(?:Windows|noncanonical porcelain-v1 path syntax)",
            ):
                leview.validate_status_snapshot(
                    f"```text\n{invalid}\n```",
                    "status",
                    windows_style=True,
                )
        with self.assertRaisesRegex(leview.LeviewError, "duplicate/conflicting"):
            leview.validate_status_snapshot(
                "```text\n M Path/File.go\nA  path/file.go\n```",
                "status",
                windows_style=True,
            )
        leview.validate_status_snapshot(
            "```text\n M NUL-safe\nA  COM10.log\n```",
            "status",
            windows_style=True,
        )

    def test_tracked_submodule_question_statuses_are_real_porcelain(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="leview-submodule-source-"
        ) as source_temporary:
            source = Path(source_temporary)

            def git(cwd: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    ["git", "-C", str(cwd), *arguments],
                    check=True,
                    capture_output=True,
                    text=True,
                )

            git(source, "init", "-q")
            git(
                source,
                "-c",
                "user.name=Leview",
                "-c",
                "user.email=leview@example.invalid",
                "commit",
                "--allow-empty",
                "-qm",
                "submodule base",
            )
            git(
                self.root,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                "-q",
                str(source),
                "vendor/sub",
            )
            git(
                self.root,
                "-c",
                "user.name=Leview",
                "-c",
                "user.email=leview@example.invalid",
                "commit",
                "-qm",
                "track submodule",
            )

            submodule = self.root / "vendor" / "sub"
            (submodule / "untracked.txt").write_text(
                "untracked\n",
                encoding="utf-8",
            )
            status_arguments = shlex.split(leview.CANONICAL_STATUS_COMMAND)[1:]
            untracked_status = git(self.root, *status_arguments).stdout
            self.assertEqual(untracked_status, " ? vendor/sub\n")
            leview.validate_status_snapshot(
                leview.markdown_fenced_text(untracked_status.rstrip("\n")),
                "status",
            )

            git(
                submodule,
                "-c",
                "user.name=Leview",
                "-c",
                "user.email=leview@example.invalid",
                "commit",
                "--allow-empty",
                "-qm",
                "advance submodule",
            )
            git(self.root, "add", "vendor/sub")
            staged_status = git(self.root, *status_arguments).stdout
            self.assertEqual(staged_status, "M? vendor/sub\n")
            leview.validate_status_snapshot(
                leview.markdown_fenced_text(staged_status.rstrip("\n")),
                "status",
            )

    def test_canonical_diff_ignores_mutable_repository_attributes(self) -> None:
        def diff_bytes() -> bytes:
            destination = io.BytesIO()
            leview.stream_canonical_source_diff(
                self.root,
                PINNED_TEST_BASE_SHA,
                PINNED_TEST_HEAD_SHA,
                destination,
            )
            return destination.getvalue()

        expected = diff_bytes()
        (self.root / ".git" / "info" / "attributes").write_text(
            "client/review.go -diff\n",
            encoding="utf-8",
        )
        (self.root / ".gitattributes").write_text(
            "client/review.go binary\n",
            encoding="utf-8",
        )
        self.assertEqual(diff_bytes(), expected)
        leview.validate_changed_anchor(
            self.folder,
            f"main@{PINNED_TEST_BASE_SHA}",
            f"topic@{PINNED_TEST_HEAD_SHA}",
            "client/review.go",
            42,
            "head",
            "test anchor",
        )

    def test_source_diff_helper_is_contained_and_atomic(self) -> None:
        output = leview.source_diff_output(
            self.root, "lreview/sample-review/source.diff"
        )
        expected = io.BytesIO()
        leview.stream_canonical_source_diff(
            self.root,
            PINNED_TEST_BASE_SHA,
            PINNED_TEST_HEAD_SHA,
            expected,
        )
        self.assertEqual(output.read_bytes(), expected.getvalue())
        with self.assertRaisesRegex(leview.LeviewError, "already exists"):
            leview.write_canonical_source_diff(
                self.root,
                PINNED_TEST_BASE_SHA,
                PINNED_TEST_HEAD_SHA,
                output,
            )
        self.assertEqual(output.read_bytes(), expected.getvalue())
        absent_folder = self.root / "lreview" / "absent-review"
        absent_folder.mkdir()
        absent = leview.source_diff_output(
            self.root, "lreview/absent-review/source.diff"
        )
        self.assertFalse(absent.exists())
        leview.write_canonical_source_diff(
            self.root,
            PINNED_TEST_BASE_SHA,
            PINNED_TEST_HEAD_SHA,
            absent,
        )
        self.assertEqual(absent.read_bytes(), expected.getvalue())
        (self.root / "outside").mkdir()
        with self.assertRaisesRegex(leview.LeviewError, "must live at repository"):
            leview.source_diff_output(self.root, "outside/source.diff")
        with self.assertRaisesRegex(leview.LeviewError, "lowercase 40-character"):
            leview.write_canonical_source_diff(
                self.root,
                "A" * 40,
                PINNED_TEST_HEAD_SHA,
                output,
            )

    def test_source_diff_generation_rejects_noncommit_pins_before_temporary_output(
        self,
    ) -> None:
        def rev_parse(specification: str) -> str:
            return subprocess.run(
                ["git", "-C", str(self.root), "rev-parse", specification],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()

        base_tree = rev_parse(f"{PINNED_TEST_BASE_SHA}^{{tree}}")
        head_tree = rev_parse(f"{PINNED_TEST_HEAD_SHA}^{{tree}}")
        blob = rev_parse(f"{PINNED_TEST_HEAD_SHA}:client/review.go")
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "-c",
                "user.name=Leview",
                "-c",
                "user.email=leview@example.invalid",
                "tag",
                "-a",
                "noncommit-pin",
                "-m",
                "noncommit pin fixture",
                PINNED_TEST_BASE_SHA,
            ],
            check=True,
        )
        annotated_tag = rev_parse("refs/tags/noncommit-pin")

        pin_pairs = (
            ("base-tree", base_tree, PINNED_TEST_HEAD_SHA, "--base"),
            ("head-tree", PINNED_TEST_BASE_SHA, head_tree, "--head"),
            ("base-tag", annotated_tag, PINNED_TEST_HEAD_SHA, "--base"),
            ("head-blob", PINNED_TEST_BASE_SHA, blob, "--head"),
        )
        for slug, base_digest, head_digest, rejected_pin in pin_pairs:
            with self.subTest(kind=slug):
                folder = self.root / "lreview" / slug
                folder.mkdir()
                output = folder / "source.diff"
                with self.assertRaisesRegex(
                    leview.LeviewError,
                    rf"source-diff generation requires {re.escape(rejected_pin)} "
                    "to identify an available Git commit",
                ):
                    leview.write_canonical_source_diff(
                        self.root,
                        base_digest,
                        head_digest,
                        output,
                    )
                self.assertFalse(output.exists())
                self.assertEqual(list(folder.glob(".source.diff.*.tmp")), [])

    def test_source_diff_cli_uses_one_authoritative_artifact_selection(self) -> None:
        folder = self.root / "lreview" / "single-selection-review"
        folder.mkdir()
        original_enter = leview.ArtifactDirectory.__enter__
        selections = 0

        def counted_enter(access):
            nonlocal selections
            selections += 1
            return original_enter(access)

        arguments = [
            "leview.py",
            "source-diff",
            "--root",
            str(self.root),
            "--base",
            PINNED_TEST_BASE_SHA,
            "--head",
            PINNED_TEST_HEAD_SHA,
            "--output",
            "lreview/single-selection-review/source.diff",
        ]
        with (
            mock.patch.object(sys, "argv", arguments),
            mock.patch.object(leview.ArtifactDirectory, "__enter__", counted_enter),
            mock.patch.object(sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(leview.main(), 0)
        self.assertEqual(selections, 1)
        self.assertTrue((folder / "source.diff").is_file())

    def test_source_diff_repository_rebinding_fails_without_retargeting(self) -> None:
        container = self.root / "source-diff-rebind"
        repository = container / "repository"
        repository.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        tracked = repository / "tracked.txt"
        tracked.write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repository), "add", "tracked.txt"], check=True)
        commit = [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=Leview",
            "-c",
            "user.email=leview@example.invalid",
            "commit",
            "-qm",
        ]
        subprocess.run([*commit, "base"], check=True)
        base_digest = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        tracked.write_text("head\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repository), "add", "tracked.txt"], check=True)
        subprocess.run([*commit, "head"], check=True)
        head_digest = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        artifact = repository / "lreview" / "race-review"
        artifact.mkdir(parents=True)
        output = artifact / "source.diff"
        trusted = container / "trusted-repository"
        original_enter = leview.ArtifactDirectory.__enter__
        swapped = False

        def interposed_enter(access):
            nonlocal swapped
            result = original_enter(access)
            repository.rename(trusted)
            (repository / "lreview" / "race-review").mkdir(parents=True)
            swapped = True
            return result

        with mock.patch.object(
            leview.ArtifactDirectory,
            "__enter__",
            interposed_enter,
        ):
            with self.assertRaisesRegex(leview.LeviewError, "path changed"):
                leview.write_canonical_source_diff(
                    repository,
                    base_digest,
                    head_digest,
                    output,
                )
        self.assertTrue(swapped)
        self.assertFalse((trusted / "lreview" / "race-review" / "source.diff").exists())
        self.assertFalse((repository / "lreview" / "race-review" / "source.diff").exists())

    def test_source_diff_temporary_fstat_interrupt_closes_its_descriptor(self) -> None:
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")
        folder = self.root / "lreview" / "source-fstat-review"
        folder.mkdir()
        output = folder / "source.diff"
        baseline = len(list(descriptor_directory.iterdir()))
        temporary_descriptor: int | None = None
        real_fstat = os.fstat

        def interposed_fstat(descriptor: int):
            nonlocal temporary_descriptor
            try:
                opened_path = os.readlink(descriptor_directory / str(descriptor))
            except OSError:
                opened_path = ""
            if "/.source.diff." in opened_path and opened_path.endswith(".tmp"):
                temporary_descriptor = descriptor
                raise KeyboardInterrupt
            if descriptor == temporary_descriptor:
                raise KeyboardInterrupt
            return real_fstat(descriptor)

        with mock.patch.object(leview.os, "fstat", side_effect=interposed_fstat):
            with self.assertRaises(KeyboardInterrupt):
                leview.write_canonical_source_diff(
                    self.root,
                    PINNED_TEST_BASE_SHA,
                    PINNED_TEST_HEAD_SHA,
                    output,
                )
        self.assertIsNotNone(temporary_descriptor)
        self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)
        self.assertFalse(output.exists())
        self.assertEqual(len(list(folder.glob(".source.diff.*.tmp"))), 1)

    def test_multiline_and_hidden_raw_html_are_rejected(self) -> None:
        data = base_review()
        path = self.folder / "reviewer-a.md"
        path.write_text(
            "# Reviewer A\n\n<details\n>\n## Scope\n</details\n>\nVisible.\n\n"
            "## Findings\nNone.\n\n## Clean categories\nCoverage.\n\n"
            "## Limitations\nNone.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data, self.folder)

        data = base_review()
        data["findings"][0]["direct"] = (
            "todo: Preserve the value. <span hidden>I reproduced the probe</span>"
        )
        data["findings"][0]["question"] = (
            "todo: Could we preserve the value?\n\n"
            "<span hidden>I reproduced the probe</span>"
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data)

        for raw_tag in ("<x:y>", "<foo_bar>", "<x.y>"):
            with self.subTest(raw_tag=raw_tag), self.assertRaisesRegex(
                leview.LeviewError,
                "must not use raw HTML",
            ):
                leview.validate_markdown_text(raw_tag, "fixture")
        leview.validate_markdown_text(r"\<x:y>", "escaped fixture")

    def test_structured_metadata_must_render_visible_text(self) -> None:
        data = base_review()
        data["review"]["title"] = "[](https://example.com/evidence)"
        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.validate_review(data)

        data = base_review()
        data["findings"][0]["verification"]["summary"] = (
            "[](https://example.com/evidence)"
        )
        with self.assertRaisesRegex(leview.LeviewError, "unsupported link-shaped syntax"):
            leview.validate_review(data)

        data = base_review()
        data["findings"][0]["direct"] = (
            "todo: Preserve the value. <!-- I reproduced the probe -->"
        )
        data["findings"][0]["question"] = (
            "todo: Could we preserve the value?\n\n<!-- I reproduced the probe -->"
        )
        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.validate_review(data)

    def test_generated_markdown_metadata_rejects_raw_html(self) -> None:
        data = base_review()
        data["review"]["title"] = "<details>Hidden title</details>"
        with self.assertRaisesRegex(leview.LeviewError, "review.title.*raw HTML"):
            leview.validate_review(data)

        data = base_review()
        data["findings"][0]["location"]["path"] = "client/<details>/review.go"
        with self.assertRaisesRegex(leview.LeviewError, "location.path.*raw HTML"):
            leview.validate_review(data)

        data = base_review()
        data["findings"][0]["verification"]["summary"] = "Summary.\n## Injected"
        with self.assertRaisesRegex(leview.LeviewError, "must be a single line"):
            leview.validate_review(data)

    def test_unmatched_backticks_are_rejected_before_rendering(self) -> None:
        data = base_review()
        data["review"]["summary"] = "Summary with one unmatched ` delimiter."
        with self.assertRaisesRegex(leview.LeviewError, "unmatched backtick"):
            leview.validate_review(data)

        data = base_review()
        data["findings"][0]["direct"] += "\n\n~~~text\nunclosed fence"
        with self.assertRaisesRegex(leview.LeviewError, "unclosed Markdown fence"):
            leview.validate_review(data)

    def test_adversarial_backtick_scanners_scale_linearly(self) -> None:
        value = "x".join("`" * index for index in range(1, 126))
        started = time.perf_counter()
        leview.markdown_link_targets(value)
        leview.render_inline(value)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 1.0)

        mixed = "`x` **a** " * 4_000
        started = time.perf_counter()
        leview.render_inline(mixed)
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_adversarial_raw_html_starts_scale_linearly(self) -> None:
        malformed = "<a" * 16_000
        started = time.perf_counter()
        leview.reject_structural_raw_html(malformed, "fixture")
        self.assertLess(time.perf_counter() - started, 1.0)

        with self.assertRaisesRegex(leview.LeviewError, "must not use raw HTML"):
            leview.reject_structural_raw_html(malformed + "<span>", "fixture")

    def test_escaped_backticks_are_literal_only_outside_code_spans(self) -> None:
        literal = r"escaped \` only"
        leview.validate_markdown_text(literal, "escaped literal")
        self.assertEqual(leview.inline_code_spans(literal), {})
        self.assertEqual(leview.markdown_code_ranges(literal), [])
        self.assertEqual(leview.render_inline(literal), "escaped ` only")

        code = "`C:\\`"
        leview.validate_markdown_text(code, "code with backslash")
        self.assertEqual(leview.inline_code_spans(code), {"C:\\": 1})
        self.assertEqual(leview.render_inline(code), "<code>C:\\</code>")

        escaped_then_code = r"literal \``code`"
        leview.validate_markdown_text(escaped_then_code, "escaped then code")
        self.assertEqual(leview.render_inline(escaped_then_code), "literal `<code>code</code>")

    def test_strong_emphasis_preserves_nested_inline_markdown(self) -> None:
        value = "**Bold [evidence](https://example.com/e) and `token`**"
        self.assertEqual(
            leview.render_inline(value),
            '<strong>Bold <a href="https://example.com/e" target="_blank" '
            'rel="noopener noreferrer">evidence</a> and <code>token</code></strong>',
        )
        self.assertEqual(
            leview.render_inline("**before `literal ** inside` after**"),
            "<strong>before <code>literal ** inside</code> after</strong>",
        )
        self.assertEqual(
            leview.render_inline(r"**one \** two**"),
            "<strong>one ** two</strong>",
        )
        self.assertEqual(
            leview.render_inline("**outer **inner** outer**"),
            "<strong>outer <strong>inner</strong> outer</strong>",
        )
        delimiter_run = leview.render_inline("**a******b**")
        self.assertNotIn("<strong></strong>", delimiter_run)
        self.assertEqual(delimiter_run.count("<strong>"), delimiter_run.count("</strong>"))

    def test_markdown_metadata_has_html_and_plain_title_parity(self) -> None:
        data = base_review()
        data["review"]["title"] = "**Bold `review`**"
        data["review"]["subtitle"] = "[Evidence](https://example.com/e)"
        data["findings"][0]["title"] = "**Bold `finding`**"
        leview.validate_review(data)
        page = leview.render_review_html(data)
        self.assertIn("<title>Bold review - Leview</title>", page)
        self.assertIn('<link rel="icon" href="data:,">', page)
        self.assertIn(
            'content="Copy-ready Leview comments for Bold review"', page
        )
        self.assertIn("<h1><strong>Bold <code>review</code></strong></h1>", page)
        self.assertIn(
            '<p class="subtitle"><a href="https://example.com/e" target="_blank" '
            'rel="noopener noreferrer">Evidence</a></p>',
            page,
        )
        self.assertIn("<h3><strong>Bold <code>finding</code></strong></h3>", page)
        self.assertIn(
            ' / <strong>Bold <code>finding</code></strong></a></li>', page
        )

    def test_source_diff_rechecks_its_descriptor_anchored_parent(self) -> None:
        output = leview.source_diff_output(
            self.root, "lreview/sample-review/source.diff"
        )
        original = self.folder.with_name("sample-review-original")
        self.folder.rename(original)
        outside = self.root / "outside-review"
        outside.mkdir()
        try:
            self.folder.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            original.rename(self.folder)
            self.skipTest(f"symlinks unavailable: {error}")
        with self.assertRaises(leview.LeviewError):
            leview.write_canonical_source_diff(
                self.root,
                PINNED_TEST_BASE_SHA,
                PINNED_TEST_HEAD_SHA,
                output,
            )
        self.assertFalse((outside / "source.diff").exists())

    def test_absent_source_diff_race_does_not_clobber_the_winner(self) -> None:
        folder = self.root / "lreview" / "raced-review"
        folder.mkdir()
        output = leview.source_diff_output(
            self.root, "lreview/raced-review/source.diff"
        )
        original_stream = leview.stream_canonical_source_diff

        def interposed_stream(
            repository,
            base_digest,
            head_digest,
            destination,
            **kwargs,
        ):
            size = original_stream(
                repository,
                base_digest,
                head_digest,
                destination,
                **kwargs,
            )
            output.write_bytes(b"concurrent winner\n")
            return size

        with mock.patch.object(
            leview, "stream_canonical_source_diff", side_effect=interposed_stream
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "appeared.*cleanup intentionally skipped for temporary source diff",
            ):
                leview.write_canonical_source_diff(
                    self.root,
                    PINNED_TEST_BASE_SHA,
                    PINNED_TEST_HEAD_SHA,
                    output,
                )
        self.assertEqual(output.read_bytes(), b"concurrent winner\n")
        retained = list(folder.glob(".source.diff.*.tmp"))
        self.assertEqual(len(retained), 1)
        self.assertNotEqual(retained[0].read_bytes(), b"concurrent winner\n")

    def test_source_diff_never_reports_success_after_its_source_name_is_swapped(self) -> None:
        folder = self.root / "lreview" / "source-swap-review"
        folder.mkdir()
        output = folder / "source.diff"
        original_publish = leview.rename_noreplace_at

        def interposed_publish(parent_descriptor, source_name, target_name):
            trusted_name = source_name + ".trusted"
            os.rename(
                source_name,
                trusted_name,
                src_dir_fd=parent_descriptor,
                dst_dir_fd=parent_descriptor,
            )
            attacker = os.open(
                source_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
                dir_fd=parent_descriptor,
            )
            try:
                os.write(attacker, b"attacker diff\n")
            finally:
                os.close(attacker)
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "published source.diff identity changed",
            ):
                leview.write_canonical_source_diff(
                    self.root,
                    PINNED_TEST_BASE_SHA,
                    PINNED_TEST_HEAD_SHA,
                    output,
                )
        self.assertEqual(output.read_bytes(), b"attacker diff\n")
        trusted = list(folder.glob(".source.diff.*.tmp.trusted"))
        self.assertEqual(len(trusted), 1)
        self.assertNotEqual(trusted[0].read_bytes(), b"attacker diff\n")

    def test_darwin_publication_uses_exclusive_no_follow_any_flags(self) -> None:
        calls: list[tuple[object, ...]] = []

        class FakeRename:
            argtypes = None
            restype = None

            def __call__(self, *arguments):
                calls.append(arguments)
                return 0

        rename = FakeRename()
        library = SimpleNamespace(renameatx_np=rename)
        with (
            mock.patch.object(leview.sys, "platform", "darwin"),
            mock.patch.object(leview.ctypes, "CDLL", return_value=library),
        ):
            leview.rename_noreplace_at(17, "staging", "destination")

        expected = (
            leview.DARWIN_RENAME_EXCL | leview.DARWIN_RENAME_NOFOLLOW_ANY
        )
        self.assertEqual(expected, 0x14)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], (17, b"staging", 17, b"destination", expected))
        self.assertIsNotNone(rename.argtypes)
        self.assertIs(rename.restype, leview.ctypes.c_int)

    def test_init_rejects_an_intermediate_ancestor_symlink_race(self) -> None:
        container = self.root / "ancestor-race"
        trusted_parent = container / "trusted-parent"
        repository = trusted_parent / "repository"
        outside_parent = container / "outside-parent"
        outside_repository = outside_parent / "repository"
        repository.mkdir(parents=True)
        outside_repository.mkdir(parents=True)
        moved_parent = container / "trusted-parent-opened"
        trusted_identity = leview.filesystem_identity(trusted_parent.stat())
        original_open = leview.open_directory_identity_at
        swapped = False

        def interposed_open(parent_descriptor, name, context):
            nonlocal swapped
            if (
                not swapped
                and name == "repository"
                and leview.filesystem_identity(os.fstat(parent_descriptor))
                == trusted_identity
            ):
                trusted_parent.rename(moved_parent)
                trusted_parent.symlink_to(outside_parent, target_is_directory=True)
                swapped = True
            return original_open(parent_descriptor, name, context)

        args = SimpleNamespace(
            root=str(repository),
            slug="ancestor-race-review",
            title="Ancestor race review",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        try:
            with mock.patch.object(
                leview,
                "open_directory_identity_at",
                side_effect=interposed_open,
            ):
                with self.assertRaisesRegex(leview.LeviewError, "path changed"):
                    leview.init_artifact(args)
            self.assertTrue(swapped)
            self.assertFalse(
                (outside_repository / "lreview" / "ancestor-race-review").exists()
            )
            self.assertFalse(
                (moved_parent / "repository" / "lreview" / "ancestor-race-review").exists()
            )
        finally:
            if trusted_parent.is_symlink():
                trusted_parent.unlink()
            if moved_parent.exists():
                moved_parent.rename(trusted_parent)

    def test_init_repository_owner_closes_every_binding_on_baseexception(self) -> None:
        class SyntheticBaseException(BaseException):
            pass

        original_open = leview.open_absolute_directory_bindings
        for repository in (self.root, Path("/")):
            with self.subTest(repository=repository):
                captured: list[int] = []

                def recording_open(*arguments, **kwargs):
                    root, descriptor, bindings = original_open(*arguments, **kwargs)
                    captured.extend(
                        [descriptor, *(parent for parent, _name, _identity in bindings)]
                    )
                    return root, descriptor, bindings

                with (
                    mock.patch.object(
                        leview,
                        "open_absolute_directory_bindings",
                        side_effect=recording_open,
                    ),
                    mock.patch.object(
                        leview,
                        "initialize_artifact_open_repository",
                        side_effect=SyntheticBaseException("interrupt after acquisition"),
                    ),
                ):
                    with self.assertRaises(SyntheticBaseException):
                        leview.initialize_artifact_repository(
                            repository,
                            str(repository),
                            "descriptor-cleanup-review",
                            b"{}\n",
                            {},
                        )
                self.assertTrue(captured)
                for descriptor in captured:
                    with self.assertRaises(OSError) as raised:
                        os.fstat(descriptor)
                    self.assertEqual(raised.exception.errno, errno.EBADF)

    def test_init_fails_if_the_repository_path_is_rebound_during_publish(self) -> None:
        root = self.root / "rebound-init-root"
        root.mkdir()
        moved_root = self.root / "rebound-init-root-original"
        args = SimpleNamespace(
            root=str(root),
            slug="rebound-init",
            title="Rebound init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_publish = leview.rename_noreplace_at
        swapped = False

        def interposed_publish(parent_descriptor, source_name, target_name):
            nonlocal swapped
            if not swapped:
                root.rename(moved_root)
                root.mkdir()
                swapped = True
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(leview.LeviewError, "path changed"):
                leview.init_artifact(args)
        self.assertTrue(swapped)
        self.assertFalse((root / "lreview" / "rebound-init").exists())
        self.assertTrue((moved_root / "lreview" / "rebound-init" / "review.json").is_file())

    def test_raced_init_never_replaces_an_existing_destination(self) -> None:
        root = self.root / "raced-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="raced-init",
            title="Raced init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_publish = leview.rename_noreplace_at

        def interposed_publish(parent_descriptor, source_name, target_name):
            os.mkdir(target_name, 0o755, dir_fd=parent_descriptor)
            target_descriptor = os.open(
                target_name,
                leview.secure_directory_flags(),
                dir_fd=parent_descriptor,
            )
            try:
                winner = os.open(
                    "winner.txt",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o644,
                    dir_fd=target_descriptor,
                )
                try:
                    os.write(winner, b"winner\n")
                finally:
                    os.close(winner)
            finally:
                os.close(target_descriptor)
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(leview.LeviewError, "already exists"):
                leview.init_artifact(args)
        destination = root / "lreview" / "raced-init"
        self.assertEqual((destination / "winner.txt").read_bytes(), b"winner\n")
        retained = list(destination.parent.glob(".raced-init.*.staging"))
        self.assertEqual(len(retained), 1)
        self.assertTrue((retained[0] / "review.json").is_file())

    def test_init_rejects_an_extra_root_entry_before_publication(self) -> None:
        root = self.root / "extra-root-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="extra-root-init",
            title="Extra root init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_fchmod = leview.os.fchmod
        injected = False

        def interposed_fchmod(descriptor, mode):
            nonlocal injected
            original_fchmod(descriptor, mode)
            if injected or mode != 0o755 or not stat.S_ISDIR(os.fstat(descriptor).st_mode):
                return
            injected = True
            extra = os.open(
                "unexpected.txt",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o644,
                dir_fd=descriptor,
            )
            try:
                os.write(extra, b"unexpected\n")
            finally:
                os.close(extra)

        with mock.patch.object(leview.os, "fchmod", side_effect=interposed_fchmod):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "staged package tree is not exact.*extra: unexpected.txt",
            ):
                leview.init_artifact(args)
        self.assertTrue(injected)
        self.assertFalse((root / "lreview" / "extra-root-init").exists())
        retained = list((root / "lreview").glob(".extra-root-init.*.staging"))
        self.assertEqual(len(retained), 1)
        self.assertTrue((retained[0] / "unexpected.txt").is_file())

    def test_init_postpublication_snapshot_rejects_extra_and_missing_entries(self) -> None:
        cases = (
            ("extra-root", "extra: unexpected.txt"),
            ("missing-root", "missing: review.json"),
            ("extra-child", "extra: evidence/unexpected.txt"),
            ("missing-child", "missing: evidence"),
        )
        original_publish = leview.rename_noreplace_at
        for mutation, expected in cases:
            with self.subTest(mutation=mutation):
                root = self.root / f"{mutation}-snapshot-init-root"
                root.mkdir()
                slug = f"{mutation}-snapshot-init"
                args = SimpleNamespace(
                    root=str(root),
                    slug=slug,
                    title="Snapshot init",
                    subtitle="",
                    repository="example/repo",
                    target_url="",
                    base="",
                    head="",
                )

                def interposed_publish(parent_descriptor, source_name, target_name):
                    staging = os.open(
                        source_name,
                        leview.secure_directory_flags(),
                        dir_fd=parent_descriptor,
                    )
                    try:
                        if mutation == "extra-root":
                            extra_parent = staging
                            extra_name = "unexpected.txt"
                        elif mutation == "missing-root":
                            os.unlink("review.json", dir_fd=staging)
                            extra_parent = None
                            extra_name = ""
                        elif mutation == "extra-child":
                            extra_parent = os.open(
                                "evidence",
                                leview.secure_directory_flags(),
                                dir_fd=staging,
                            )
                            extra_name = "unexpected.txt"
                        else:
                            os.rmdir("evidence", dir_fd=staging)
                            extra_parent = None
                            extra_name = ""
                        if extra_parent is not None:
                            try:
                                extra = os.open(
                                    extra_name,
                                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                    0o644,
                                    dir_fd=extra_parent,
                                )
                                os.close(extra)
                            finally:
                                if extra_parent != staging:
                                    os.close(extra_parent)
                    finally:
                        os.close(staging)
                    return original_publish(parent_descriptor, source_name, target_name)

                with mock.patch.object(
                    leview,
                    "rename_noreplace_at",
                    side_effect=interposed_publish,
                ):
                    with self.assertRaisesRegex(
                        leview.LeviewError,
                        re.escape(expected) + ".*manual inspection",
                    ):
                        leview.init_artifact(args)
                self.assertTrue((root / "lreview" / slug).is_dir())

    def test_init_rejects_root_entry_added_after_published_names_are_read(self) -> None:
        root = self.root / "post-listdir-init-root"
        root.mkdir()
        slug = "post-listdir-init"
        args = SimpleNamespace(
            root=str(root),
            slug=slug,
            title="Post-listdir init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        destination = root / "lreview" / slug
        original_scandir = leview.os.scandir
        injected = False

        @contextmanager
        def interposed_scandir(directory_descriptor):
            nonlocal injected
            with original_scandir(directory_descriptor) as entries:
                names = list(entries)
            if injected or not destination.is_dir():
                yield iter(names)
                return
            if leview.filesystem_identity(os.fstat(directory_descriptor)) != (
                leview.filesystem_identity(destination.stat())
            ):
                yield iter(names)
                return
            extra = os.open(
                "unexpected.txt",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o644,
                dir_fd=directory_descriptor,
            )
            os.close(extra)
            injected = True
            yield iter(names)

        with mock.patch.object(
            leview.os,
            "scandir",
            side_effect=interposed_scandir,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "artifact root changed during enumeration",
            ):
                leview.init_artifact(args)
        self.assertTrue(injected)
        self.assertTrue((destination / "unexpected.txt").is_file())

    def test_init_rejects_a_tree_mutation_during_postpublication_fsync(self) -> None:
        root = self.root / "late-fsync-init-root"
        root.mkdir()
        slug = "late-fsync-init"
        args = SimpleNamespace(
            root=str(root),
            slug=slug,
            title="Late fsync init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        destination = root / "lreview" / slug
        original_fsync = leview.os.fsync
        injected = False

        def interposed_fsync(descriptor):
            nonlocal injected
            result = original_fsync(descriptor)
            lreview = root / "lreview"
            if (
                not injected
                and destination.is_dir()
                and lreview.is_dir()
                and leview.filesystem_identity(os.fstat(descriptor))
                == leview.filesystem_identity(lreview.stat())
            ):
                target = os.open(
                    destination,
                    leview.secure_directory_flags(),
                )
                try:
                    extra = os.open(
                        "unexpected.txt",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o644,
                        dir_fd=target,
                    )
                    os.close(extra)
                finally:
                    os.close(target)
                injected = True
            return result

        with mock.patch.object(leview.os, "fsync", side_effect=interposed_fsync):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "(?:tree is not exact|tree changed after publication).*manual inspection",
            ):
                leview.init_artifact(args)
        self.assertTrue(injected)
        self.assertTrue((destination / "unexpected.txt").is_file())

    def test_init_syncs_the_repository_parent_of_lreview(self) -> None:
        root = self.root / "durable-init-root"
        root.mkdir()
        root_identity = leview.filesystem_identity(root.stat())
        root_syncs = 0
        original_fsync = leview.os.fsync

        def recording_fsync(descriptor):
            nonlocal root_syncs
            if leview.filesystem_identity(os.fstat(descriptor)) == root_identity:
                root_syncs += 1
            return original_fsync(descriptor)

        args = SimpleNamespace(
            root=str(root),
            slug="durable-init",
            title="Durable init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        with mock.patch.object(leview.os, "fsync", side_effect=recording_fsync):
            leview.init_artifact(args)
        self.assertGreaterEqual(root_syncs, 2)

    def test_descriptor_cleanup_attempts_every_close_without_masking_interrupt(self) -> None:
        attempted: list[int] = []
        first_close_error = OSError(errno.EIO, "synthetic close failure")

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("synthetic interruption")

        def failed_first_close(descriptor):
            attempted.append(descriptor)
            if len(attempted) == 1:
                raise first_close_error

        with (
            mock.patch.object(leview.os, "close", side_effect=failed_first_close),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            try:
                raise sentinel
            finally:
                leview.close_owned_descriptors(
                    [101, 102, 103],
                    "synthetic cleanup",
                )
        self.assertIs(raised.exception, sentinel)
        self.assertEqual(attempted, [101, 102, 103])

    def test_tree_snapshot_closes_child_descriptor_on_baseexception(self) -> None:
        tree = self.root / "baseexception-snapshot"
        (tree / "child").mkdir(parents=True)
        root_descriptor = os.open(tree, leview.secure_directory_flags())
        opened_children: list[int] = []
        original_open = leview.open_directory_identity_at
        original_state = leview.stable_file_state
        state_calls = 0

        class SyntheticBaseException(BaseException):
            pass

        def recording_open(*args, **kwargs):
            descriptor, identity = original_open(*args, **kwargs)
            opened_children.append(descriptor)
            return descriptor, identity

        def interrupted_state(metadata):
            nonlocal state_calls
            state_calls += 1
            if state_calls == 3:
                raise SyntheticBaseException("interrupt after child traversal")
            return original_state(metadata)

        try:
            with mock.patch.object(
                leview,
                "open_directory_identity_at",
                side_effect=recording_open,
            ), mock.patch.object(
                leview,
                "stable_file_state",
                side_effect=interrupted_state,
            ):
                with self.assertRaises(SyntheticBaseException):
                    leview.snapshot_open_directory_tree(root_descriptor, "snapshot")
        finally:
            os.close(root_descriptor)
        self.assertEqual(len(opened_children), 1)
        with self.assertRaises(OSError):
            os.fstat(opened_children[0])

    def test_tree_snapshot_preserves_baseexception_when_child_close_fails(self) -> None:
        tree = self.root / "baseexception-close-failure-snapshot"
        (tree / "child").mkdir(parents=True)
        root_descriptor = os.open(tree, leview.secure_directory_flags())
        opened_children: list[int] = []
        attempted_child_closes: list[int] = []
        original_open = leview.open_directory_identity_at
        original_state = leview.stable_file_state
        original_close = leview.os.close
        state_calls = 0

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("interrupt child traversal")

        def recording_open(*args, **kwargs):
            descriptor, identity = original_open(*args, **kwargs)
            opened_children.append(descriptor)
            return descriptor, identity

        def interrupted_state(metadata):
            nonlocal state_calls
            state_calls += 1
            if state_calls == 3:
                raise sentinel
            return original_state(metadata)

        def failing_child_close(descriptor):
            original_close(descriptor)
            if descriptor in opened_children:
                attempted_child_closes.append(descriptor)
                raise OSError(errno.EIO, "synthetic child close failure")

        try:
            with (
                mock.patch.object(
                    leview,
                    "open_directory_identity_at",
                    side_effect=recording_open,
                ),
                mock.patch.object(
                    leview,
                    "stable_file_state",
                    side_effect=interrupted_state,
                ),
                mock.patch.object(
                    leview.os,
                    "close",
                    side_effect=failing_child_close,
                ),
                self.assertRaises(SyntheticBaseException) as raised,
            ):
                leview.snapshot_open_directory_tree(root_descriptor, "snapshot")
        finally:
            original_close(root_descriptor)

        self.assertIs(raised.exception, sentinel)
        self.assertEqual(attempted_child_closes, opened_children)

    def test_init_staged_verifier_preserves_baseexception_when_handle_close_fails(self) -> None:
        root = self.root / "staged-handle-close-failure-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="staged-handle-close-failure-init",
            title="Staged handle close failure init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_fdopen = leview.os.fdopen
        injected = False
        close_attempts = 0

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("interrupt staged file read")

        class InterruptedHandle:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.close()
                return False

            def fileno(self):
                return self.handle.fileno()

            def read(self, *_args, **_kwargs):
                raise sentinel

            def close(self):
                nonlocal close_attempts
                close_attempts += 1
                self.handle.close()
                raise OSError(errno.EIO, "synthetic staged handle close failure")

        def interrupted_fdopen(descriptor, mode="r", *fdopen_args, **fdopen_kwargs):
            nonlocal injected
            handle = original_fdopen(descriptor, mode, *fdopen_args, **fdopen_kwargs)
            if mode == "rb" and not injected:
                injected = True
                return InterruptedHandle(handle)
            return handle

        with (
            mock.patch.object(
                leview.os,
                "fdopen",
                side_effect=interrupted_fdopen,
            ),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            leview.init_artifact(args)

        self.assertIs(raised.exception, sentinel)
        self.assertTrue(injected)
        self.assertEqual(close_attempts, 1)

    def test_init_closes_published_snapshot_descriptor_on_baseexception(self) -> None:
        root = self.root / "published-baseexception-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="published-baseexception-init",
            title="Published BaseException init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_snapshot = leview.snapshot_open_directory_tree
        original_open = leview.open_directory_identity_at
        snapshot_calls = 0
        destination_descriptors: list[int] = []

        class SyntheticBaseException(BaseException):
            pass

        def interrupted_snapshot(*snapshot_args, **snapshot_kwargs):
            nonlocal snapshot_calls
            snapshot_calls += 1
            if snapshot_calls == 2:
                raise SyntheticBaseException("interrupt published snapshot")
            return original_snapshot(*snapshot_args, **snapshot_kwargs)

        def recording_open(*open_args, **open_kwargs):
            descriptor, identity = original_open(*open_args, **open_kwargs)
            if open_args[2] == "initialized artifact destination":
                destination_descriptors.append(descriptor)
            return descriptor, identity

        with mock.patch.object(
            leview,
            "snapshot_open_directory_tree",
            side_effect=interrupted_snapshot,
        ), mock.patch.object(
            leview,
            "open_directory_identity_at",
            side_effect=recording_open,
        ):
            with self.assertRaises(SyntheticBaseException):
                leview.init_artifact(args)
        self.assertEqual(snapshot_calls, 2)
        self.assertEqual(len(destination_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(destination_descriptors[0])
        self.assertTrue((root / "lreview" / "published-baseexception-init").is_dir())

    def test_init_never_reports_success_after_its_staging_name_is_swapped(self) -> None:
        root = self.root / "source-swapped-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="source-swapped-init",
            title="Source swapped init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_publish = leview.rename_noreplace_at

        def interposed_publish(parent_descriptor, source_name, target_name):
            trusted_name = source_name + ".trusted"
            os.rename(
                source_name,
                trusted_name,
                src_dir_fd=parent_descriptor,
                dst_dir_fd=parent_descriptor,
            )
            os.mkdir(source_name, 0o700, dir_fd=parent_descriptor)
            attacker_directory = os.open(
                source_name,
                leview.secure_directory_flags(),
                dir_fd=parent_descriptor,
            )
            try:
                poison = os.open(
                    "poison.txt",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                    dir_fd=attacker_directory,
                )
                try:
                    os.write(poison, b"attacker\n")
                finally:
                    os.close(poison)
            finally:
                os.close(attacker_directory)
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "left in place for manual inspection",
            ):
                leview.init_artifact(args)
        installed = root / "lreview" / "source-swapped-init"
        self.assertEqual((installed / "poison.txt").read_bytes(), b"attacker\n")
        trusted = list(
            (root / "lreview").glob(
                ".source-swapped-init.*.staging.trusted"
            )
        )
        self.assertEqual(len(trusted), 1)
        self.assertTrue((trusted[0] / "review.json").is_file())

    def test_init_rejects_a_staging_child_swapped_during_publication(self) -> None:
        root = self.root / "child-swapped-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="child-swapped-init",
            title="Child swapped init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_publish = leview.rename_noreplace_at

        def interposed_publish(parent_descriptor, source_name, target_name):
            staging = os.open(
                source_name,
                leview.secure_directory_flags(),
                dir_fd=parent_descriptor,
            )
            try:
                os.rename(
                    "licenses",
                    "licenses-trusted",
                    src_dir_fd=staging,
                    dst_dir_fd=staging,
                )
                os.mkdir("licenses", 0o755, dir_fd=staging)
                attacker_licenses = os.open(
                    "licenses",
                    leview.secure_directory_flags(),
                    dir_fd=staging,
                )
                try:
                    poison = os.open(
                        "poison.txt",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=attacker_licenses,
                    )
                    try:
                        os.write(poison, b"attacker\n")
                    finally:
                        os.close(poison)
                finally:
                    os.close(attacker_licenses)
            finally:
                os.close(staging)
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "staged package tree is not exact.*manual inspection",
            ):
                leview.init_artifact(args)
        installed = root / "lreview" / "child-swapped-init"
        self.assertEqual(
            (installed / "licenses" / "poison.txt").read_bytes(),
            b"attacker\n",
        )
        self.assertTrue((installed / "licenses-trusted" / "BSL.txt").is_file())

    def test_init_rejects_a_staged_file_swapped_during_publication(self) -> None:
        root = self.root / "file-swapped-init-root"
        root.mkdir()
        args = SimpleNamespace(
            root=str(root),
            slug="file-swapped-init",
            title="File swapped init",
            subtitle="",
            repository="example/repo",
            target_url="",
            base="",
            head="",
        )
        original_publish = leview.rename_noreplace_at

        def interposed_publish(parent_descriptor, source_name, target_name):
            staging = os.open(
                source_name,
                leview.secure_directory_flags(),
                dir_fd=parent_descriptor,
            )
            try:
                os.rename(
                    "review.json",
                    "review-trusted.json",
                    src_dir_fd=staging,
                    dst_dir_fd=staging,
                )
                attacker = os.open(
                    "review.json",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o644,
                    dir_fd=staging,
                )
                try:
                    os.write(attacker, b"attacker\n")
                finally:
                    os.close(attacker)
            finally:
                os.close(staging)
            return original_publish(parent_descriptor, source_name, target_name)

        with mock.patch.object(
            leview,
            "rename_noreplace_at",
            side_effect=interposed_publish,
        ):
            with self.assertRaisesRegex(
                leview.LeviewError,
                "staged package tree is not exact.*manual inspection",
            ):
                leview.init_artifact(args)
        installed = root / "lreview" / "file-swapped-init"
        self.assertEqual((installed / "review.json").read_bytes(), b"attacker\n")
        self.assertTrue((installed / "review-trusted.json").is_file())

    def test_generated_licenses_are_exact_and_required(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        for name, source in leview.LICENSE_ASSETS.items():
            self.assertEqual((self.folder / name).read_bytes(), source.read_bytes())
        (self.folder / "licenses" / "BSL.txt").unlink()
        with self.assertRaisesRegex(leview.LeviewError, "missing artifact licenses/BSL.txt"):
            leview.validate_generated(self.folder)

    @unittest.skipUnless(os.name == "posix", "exact generated modes are POSIX-only")
    def test_validate_requires_exact_generated_output_modes(self) -> None:
        data = base_review()
        self.write_review(data)
        leview.build(self.folder)
        cases = (
            ("server.py", 0o777, r"server\.py \(expected 0755\)"),
            ("index.html", 0o600, r"index\.html \(expected 0644\)"),
            ("licenses/BSL.txt", 0o664, r"licenses/BSL\.txt \(expected 0644\)"),
        )
        for name, unsafe_mode, expected_message in cases:
            path = self.folder / name
            expected_mode = 0o755 if name == "server.py" else 0o644
            path.chmod(unsafe_mode)
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(
                    leview.LeviewError,
                    "generated file mode mismatch: " + expected_message,
                ),
            ):
                leview.validate_generated(self.folder)
            path.chmod(expected_mode)
        leview.validate_generated(self.folder)

    def test_documented_json_shape_passes_the_schema_validator(self) -> None:
        documentation = (
            leview.SKILL_ROOT / "references" / "artifact-schema.md"
        ).read_text(encoding="utf-8")
        block = documentation.split("## 2. JSON shape", 1)[1]
        block = block.split("```json\n", 1)[1].split("\n```", 1)[0]
        block = block.replace("develop@<sha>", "develop@" + "0" * 40)
        block = block.replace("java-client@<sha>", "java-client@" + "1" * 40)
        data = json.loads(block)
        review = data["review"]
        github = review["target"]["github"]
        provider_response = {
            "number": github["number"],
            "html_url": review["target_url"],
            "base": {
                "sha": github["base_tip_sha"],
                "repo": {"full_name": review["repository"]},
            },
            "head": {"sha": github["head_sha"]},
            "changed_files": github["changed_files"],
            "additions": github["additions"],
            "deletions": github["deletions"],
        }
        provider = mock.Mock(return_value=provider_response)
        leview.validate_review(data, github_provider=provider)
        provider.assert_called_once_with("sourcenetwork", "defradb", 5099)

    def test_print_theme_and_filter_status_are_accessible(self) -> None:
        page = leview.render_review_html(base_review())
        self.assertIn("--paper-deep: #eee", page)
        self.assertIn("--question: #15584f", page)
        self.assertIn('id="shown-count" role="status" aria-live="polite"', page)
        self.assertIn('id="manual-copy" role="dialog" aria-modal="true"', page)
        self.assertIn(
            'aria-describedby="manual-copy-instructions" hidden',
            page,
        )
        self.assertIn(
            '<p id="manual-copy-instructions">The exact source is selected below, '
            'including every backtick and link. Press Ctrl/Cmd+C to copy it.</p>',
            page,
        )
        self.assertIn("press Ctrl/Cmd+C to copy the selected Markdown", page)
        self.assertIn('id="theme-toggle" type="button" aria-pressed="false"', page)
        self.assertIn("themeToggle.setAttribute('aria-pressed', String(dark))", page)
        self.assertIn("Switch to light theme", page)
        self.assertIn("const VALID_THEMES = new Set(['light', 'dark'])", page)
        self.assertIn("return VALID_THEMES.has(value) ? value : null", page)
        self.assertIn("readThemeCookie() || localTheme", page)
        self.assertIn("window.location.protocol === 'file:'", page)
        self.assertIn(
            "`${THEME_COOKIE}=${safeTheme}; Path=/; SameSite=Strict; Max-Age=31536000`",
            page,
        )
        self.assertNotIn("; Domain=", page)
        self.assertIn("@media (pointer: coarse)", page)
        self.assertIn(
            ".finding, .finding[hidden] { display: block !important;",
            page,
        )
        self.assertIn(
            ".finding-group, .finding-group[hidden] { display: block !important; }",
            page,
        )
        self.assertIn(".filter-empty-state { display: none !important; }", page)
        self.assertIn(
            ".evidence > .evidence-body { display: block !important; }",
            page,
        )
        self.assertIn(
            "document.querySelectorAll('details.evidence:not([open])')",
            page,
        )
        self.assertIn("window.addEventListener('afterprint'", page)
        self.assertIn(
            ".top-action, .view-button, .copy-button, .filter-field { min-block-size: 2.75rem; }",
            page,
        )
        self.assertIn(".evidence summary, .toc a, .verdict-line a", page)

        modal_key_handler = page.split(
            "document.addEventListener('keydown', event => {", 1
        )[1].split("if (event.key === '/'", 1)[0]
        self.assertIn("if (!manualCopy.hidden) {", modal_key_handler)
        self.assertIn("if (event.key === 'Escape') {", modal_key_handler)
        self.assertIn("if (event.key === 'Tab') {", modal_key_handler)
        self.assertIn(
            "leaving ordinary copy, select, and editing-key defaults untouched.\n"
            "      return;\n    }",
            modal_key_handler,
        )
        self.assertNotIn("event.key === '/'", modal_key_handler)

    def test_filter_placeholder_is_opaque_and_meets_theme_contrast(self) -> None:
        page = leview.render_review_html(base_review())
        style = page.split("<style>", 1)[1].split("</style>", 1)[0]
        self.assertIn(
            ".filter-field::placeholder { color: var(--muted); opacity: 1; }",
            style,
        )

        def tokens(selector: str) -> dict[str, str]:
            block = style.split(selector + " {", 1)[1].split("}", 1)[0]
            return {
                name: value
                for name, value in re.findall(
                    r"--([a-z-]+):\s*(#[0-9a-fA-F]{6});", block
                )
            }

        def relative_luminance(color: str) -> float:
            channels = [
                int(color[index:index + 2], 16) / 255
                for index in (1, 3, 5)
            ]
            linear = [
                channel / 12.92
                if channel <= 0.04045
                else ((channel + 0.055) / 1.055) ** 2.4
                for channel in channels
            ]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        for theme, theme_tokens in (
            ("light", tokens(":root")),
            ("dark", tokens(':root[data-theme="dark"]')),
        ):
            foreground = relative_luminance(theme_tokens["muted"])
            background = relative_luminance(theme_tokens["paper"])
            contrast = (max(foreground, background) + 0.05) / (
                min(foreground, background) + 0.05
            )
            with self.subTest(theme=theme, contrast=contrast):
                self.assertGreaterEqual(contrast, 4.5)

    def test_mobile_manual_copy_and_full_review_actions_remain_reachable(self) -> None:
        page = leview.render_review_html(base_review())
        self.assertIn("place-items: start center; padding: 1rem;", page)
        self.assertIn("overflow: auto; overscroll-behavior: contain;", page)
        self.assertIn("max-block-size: calc(100dvh - 2rem);", page)
        self.assertIn(
            "min-block-size: 8rem; block-size: min(14rem, 40dvh); "
            "max-block-size: 14rem;",
            page,
        )

        mobile_css = page.split("@media (max-width: 620px) {", 1)[1].split(
            "@media (pointer: coarse)", 1
        )[0]
        self.assertNotIn("display: none", mobile_css)
        self.assertIn(".masthead { align-items: stretch; gap: .45rem; }", mobile_css)
        self.assertIn(".top-action { display: inline-flex; flex: 1 1 auto;", mobile_css)
        self.assertIn('class="top-action print-action" id="print"', page)
        self.assertIn('class="top-action raw-link" href="review-comments.md"', page)

    def test_viewer_bypasses_navigation_and_reconciles_filter_groups(self) -> None:
        data = base_review()
        review_level = json.loads(json.dumps(data["findings"][0]))
        review_level["id"] = "R002"
        review_level["scope"] = "review-level"
        data["findings"].append(review_level)
        data["review"]["validated_issues"] = 2
        page = leview.render_review_html(data)

        body = page.split('<body data-view="both">', 1)[1]
        self.assertTrue(
            body.lstrip().startswith(
                '<a class="skip-link" id="skip-to-review" href="#review-report">'
                "Skip to review comments</a>"
            )
        )
        self.assertIn(
            '<main class="report" id="review-report" tabindex="-1">',
            page,
        )
        self.assertIn(".skip-link:focus-visible { transform: translateY(0); }", page)
        self.assertIn(
            "requestAnimationFrame(() => report.focus({ preventScroll: true }))",
            page,
        )
        self.assertIn(
            ".skip-link, .masthead, .rail, .view-toolbar, .copy-button",
            page,
        )

        self.assertEqual(page.count('class="finding-group"'), 2)
        self.assertIn(
            '<section class="finding-group" data-finding-scope="inline" '
            'aria-labelledby="inline-comments-title">',
            page,
        )
        self.assertIn(
            '<section class="finding-group" data-finding-scope="review-level" '
            'aria-labelledby="review-level-comments-title">',
            page,
        )
        self.assertIn(
            "group.hidden = !group.querySelector('.finding:not([hidden])')",
            page,
        )
        self.assertIn("const filtersActive = Boolean(query || label || verification)", page)
        self.assertIn(
            "noFilterResults.hidden = !(filtersActive && visible === 0)",
            page,
        )
        self.assertEqual(page.count('id="no-filter-results"'), 1)
        self.assertIn(
            'id="no-filter-results" role="region" '
            'aria-labelledby="no-filter-results-title" hidden',
            page,
        )

        self.assertIn("Print full review / PDF</button>", page)
        self.assertIn(
            'aria-label="Print or export the full review as PDF" '
            'title="Prints all comments, both phrasings, and verification evidence"',
            page,
        )
        collector = TextareaCollector()
        collector.feed(page)
        self.assertEqual(
            collector.value("copy-r001-direct"),
            data["findings"][0]["direct"],
        )
        self.assertEqual(
            collector.value("copy-r002-question"),
            data["findings"][1]["question"],
        )

    def set_round_baseline(self, data: dict, round_index: int, baseline: int) -> None:
        round_data = data["review"]["clean_rounds"][round_index]
        previous = round_data["baseline_issues"]
        round_data["baseline_issues"] = baseline
        for auditor in round_data["auditors"]:
            path = self.folder / auditor["artifact"]
            path.write_text(
                path.read_text(encoding="utf-8").replace(
                    f"- Baseline issues: `{previous}`",
                    f"- Baseline issues: `{baseline}`",
                ),
                encoding="utf-8",
            )

    def mark_round_candidate_accepted(
        self,
        data: dict,
        round_index: int,
        auditor_index: int,
    ) -> None:
        auditor = data["review"]["clean_rounds"][round_index]["auditors"][auditor_index]
        auditor["candidates"] = 1
        auditor["result"] = "dirty"
        path = self.folder / auditor["artifact"]
        path.write_text(
            path.read_text(encoding="utf-8")
            .replace("- Candidates: `0`", "- Candidates: `1`")
            .replace("- Result: `clean`", "- Result: `dirty`")
            .replace(
                "## Candidates\n\nNone.",
                "## Candidates\n\n### Candidate 1\n\n"
                "A newly accepted issue expands the known baseline.",
            )
            .replace(
                "## Adjudication\n\nNone.",
                "## Adjudication\n\n### Candidate 1\n\n"
                "- Verdict: ACCEPTED\n"
                "- Reason: The retained evidence establishes a distinct issue.",
            ),
            encoding="utf-8",
        )

    def write_round_record(self, round_number: int, auditor: str, role: str) -> None:
        """Write one canonical round fixture."""
        focus = (
            "whole diff: semantics, authorization, and tests"
            if round_number == 3
            else "whole diff: lifecycle, ABI, build, and platforms"
        )
        (self.folder / "rounds" / f"round-{round_number:02d}-{auditor}.md").write_text(
            f"# Round {round_number} / {auditor}\n\n"
            f"- Auditor: `{auditor}`\n"
            f"- Role: `{role}`\n"
            "- Model: `gpt-5.6-sol`\n"
            "- Reasoning effort: `xhigh`\n"
            "- Substitution: none\n"
            f"- Focus: {focus}\n"
            "- Baseline issues: `1`\n"
            "- Known comments: `1`\n"
            "- Candidates: `0`\n"
            "- Adjudication: No new issues.\n"
            "- Result: `clean`\n\n"
            "## Sweep\n\nWhole diff reviewed.\n\n"
            "## Candidates\n\nNone.\n\n"
            "## Adjudication\n\nNone.\n\n"
            "## Limitations\n\nNone.\n",
            encoding="utf-8",
        )


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        asset = leview.SERVER_ASSET
        spec = importlib.util.spec_from_file_location("leview_server", asset)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"unable to import {asset}")
        cls.server_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.server_module)

    def copied_server_module(self):
        """Import a private server copy whose startup root can be path-swapped."""
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-module-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / "review"
        root.mkdir()
        server_path = root / "server.py"
        shutil.copyfile(leview.SERVER_ASSET, server_path)
        (root / "index.html").write_bytes(b"trusted viewer\n")
        module_name = f"leview_server_copy_{time.time_ns()}_{id(self)}"
        spec = importlib.util.spec_from_file_location(module_name, server_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"unable to import copied server {server_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(module_name, None)
            raise

        self.addCleanup(lambda: sys.modules.pop(module_name, None))

        def close_module_anchor() -> None:
            cleanup = getattr(module, "_ROOT_ANCHOR_CLEANUP", None)
            if callable(cleanup):
                module.atexit.unregister(cleanup)
            module.close_startup_root_descriptor()

        self.addCleanup(close_module_anchor)
        return module, root, spec

    @staticmethod
    def attached_handler(module, server, path: str):
        handler = object.__new__(module.ReviewHandler)
        handler.server = server
        handler.path = path
        handler.headers = {}
        handler.index_pages = ("index.html", "index.htm")
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.send_error = mock.Mock()
        handler.date_time_string = mock.Mock(return_value="date")
        return handler

    @staticmethod
    def bounded_server_without_socket(module, capacity: int = 1):
        server = object.__new__(module.ReviewServer)
        server._request_slots = module.threading.BoundedSemaphore(capacity)
        server._threads = module._RequestThreads()
        server.shutdown_request = mock.Mock()
        return server

    def test_module_reexecution_guard_fails_before_mutating_current_state(self) -> None:
        module, _root, spec = self.copied_server_module()
        owner = module._STARTUP_ROOT_OWNER
        identity = owner.identity
        keys = set(module.__dict__)
        assert spec.loader is not None
        with self.assertRaisesRegex(RuntimeError, "start a new process"):
            spec.loader.exec_module(module)
        self.assertIs(module._STARTUP_ROOT_OWNER, owner)
        self.assertEqual(owner.identity, identity)
        self.assertEqual(set(module.__dict__), keys)
        duplicate = module.duplicate_startup_root_descriptor()
        try:
            self.assertEqual(module.filesystem_identity(os.fstat(duplicate)), identity)
        finally:
            os.close(duplicate)

    def test_descriptor_owner_rolls_back_every_partial_assignment_handoff(self) -> None:
        module = self.server_module

        class SyntheticBaseException(BaseException):
            pass

        class FaultingOwner(module._RootDescriptorOwner):
            def __init__(self, sentinel: BaseException) -> None:
                object.__setattr__(self, "_fault_name", None)
                object.__setattr__(self, "_sentinel", sentinel)
                super().__init__()

            def arm(self, name: str) -> None:
                object.__setattr__(self, "_fault_name", name)

            def __setattr__(self, name: str, value: object) -> None:
                if name == object.__getattribute__(self, "_fault_name"):
                    object.__setattr__(self, name, value)
                    object.__setattr__(self, "_fault_name", None)
                    raise object.__getattribute__(self, "_sentinel")
                object.__setattr__(self, name, value)

        def assert_closed(descriptor: int) -> None:
            with self.assertRaises(OSError) as closed:
                os.fstat(descriptor)
            self.assertEqual(closed.exception.errno, errno.EBADF)

        def open_candidates(root: Path):
            final = os.open(root, module.secure_open_flags(directory=True))
            ancestor = os.open(root.parent, module.secure_open_flags(directory=True))
            return final, ancestor, [
                (ancestor, root.name, module.filesystem_identity(os.fstat(final)))
            ]

        with tempfile.TemporaryDirectory(prefix="leview-owner-handoff-") as temporary:
            root = Path(temporary)
            for attribute in ("_descriptor", "_identity", "_bindings", "_error"):
                with self.subTest(operation="acquire", attribute=attribute):
                    sentinel = SyntheticBaseException(f"acquire {attribute}")
                    owner = FaultingOwner(sentinel)
                    final, ancestor, bindings = open_candidates(root)
                    owner.arm(attribute)
                    with self.assertRaises(SyntheticBaseException) as raised:
                        owner.acquire_bound(lambda: (final, bindings))
                    self.assertIs(raised.exception, sentinel)
                    self.assertTrue(owner.closed)
                    assert_closed(final)
                    assert_closed(ancestor)

            for attribute in ("_descriptor", "_identity", "_bindings", "_error"):
                with self.subTest(operation="close", attribute=attribute):
                    sentinel = SyntheticBaseException(f"close {attribute}")
                    owner = FaultingOwner(sentinel)
                    final, ancestor, bindings = open_candidates(root)
                    owner.acquire_bound(lambda: (final, bindings))
                    owner.arm(attribute)
                    with self.assertRaises(SyntheticBaseException) as raised:
                        owner.close()
                    self.assertIs(raised.exception, sentinel)
                    self.assertTrue(owner.closed)
                    assert_closed(final)
                    assert_closed(ancestor)

    def test_descriptor_cleanup_attempts_all_and_preserves_primary_failure(self) -> None:
        module = self.server_module

        class SyntheticBaseException(BaseException):
            pass

        primary = SyntheticBaseException("primary acquisition failure")
        cleanup_failure = SyntheticBaseException("first close interrupted")
        attempted: list[int] = []

        def interrupted_close(descriptor: int) -> None:
            attempted.append(descriptor)
            if len(attempted) == 1:
                raise cleanup_failure

        bindings = [
            (101, "one", (1, 1)),
            (102, "two", (1, 2)),
            (103, "three", (1, 3)),
        ]
        with (
            mock.patch.object(module, "_close_descriptor", side_effect=interrupted_close),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            try:
                raise primary
            except SyntheticBaseException:
                module.close_directory_bindings(bindings)
                raise
        self.assertIs(raised.exception, primary)
        self.assertEqual(attempted, [101, 102, 103])
        self.assertIn(
            "1 cleanup operation(s) also failed",
            "\n".join(getattr(primary, "__notes__", ())),
        )

        owner = module._RootDescriptorOwner()
        object.__setattr__(owner, "_descriptor", 201)
        object.__setattr__(owner, "_identity", (1, 201))
        object.__setattr__(
            owner,
            "_bindings",
            [(202, "two", (1, 202)), (203, "three", (1, 203))],
        )
        attempted.clear()
        with (
            mock.patch.object(module, "_close_descriptor", side_effect=interrupted_close),
            self.assertRaises(SyntheticBaseException) as raised,
        ):
            owner.close()
        self.assertIs(raised.exception, cleanup_failure)
        self.assertEqual(attempted, [201, 202, 203])
        self.assertTrue(owner.closed)

    def test_server_fd_handoffs_close_once_on_baseexception(self) -> None:
        module = self.server_module
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")

        class SyntheticBaseException(BaseException):
            pass

        def interrupt_at(target: str, sentinel: BaseException):
            def checkpoint(context: str) -> None:
                if context == target:
                    raise sentinel
            return checkpoint

        real_close = module._close_descriptor

        def exercise_descriptor_checkpoint(target: str, operation) -> None:
            sentinel = SyntheticBaseException(target)
            attempted: list[int] = []

            def tracking_close(descriptor: int) -> None:
                attempted.append(descriptor)
                real_close(descriptor)

            with (
                mock.patch.object(
                    module,
                    "_descriptor_transfer_checkpoint",
                    side_effect=interrupt_at(target, sentinel),
                ),
                mock.patch.object(
                    module,
                    "_close_descriptor",
                    side_effect=tracking_close,
                ),
                self.assertRaises(SyntheticBaseException) as raised,
            ):
                operation()
            self.assertIs(raised.exception, sentinel)
            self.assertEqual(len(attempted), len(set(attempted)))
            self.assertGreater(len(attempted), 0)

        with tempfile.TemporaryDirectory(prefix="leview-server-transfer-") as temporary:
            root = Path(temporary)
            nested = root / "nested"
            nested.mkdir()
            (nested / "index.html").write_bytes(b"nested index\n")
            (root / "index.html").write_bytes(b"root index\n")
            (root / "artifact.txt").write_bytes(b"artifact\n")

            exercise_descriptor_checkpoint(
                "bound-root child transfer",
                lambda: module.open_bound_root_descriptor(root),
            )
            exercise_descriptor_checkpoint(
                "bound-root result transfer",
                lambda: module.open_bound_root_descriptor(root),
            )
            exercise_descriptor_checkpoint(
                "root-descriptor result transfer",
                lambda: module.open_root_descriptor(root),
            )

            root_descriptor = os.open(
                root,
                module.secure_open_flags(directory=True),
            )
            try:
                exercise_descriptor_checkpoint(
                    "relative-target child transfer",
                    lambda: module.open_relative_target(
                        root_descriptor,
                        ("nested", "index.html"),
                    ),
                )
                exercise_descriptor_checkpoint(
                    "relative-target result transfer",
                    lambda: module.open_relative_target(
                        root_descriptor,
                        ("nested", "index.html"),
                    ),
                )
                exercise_descriptor_checkpoint(
                    "relative-target post-result transfer",
                    lambda: module.open_relative_target(
                        root_descriptor,
                        ("nested", "index.html"),
                    ),
                )

                directory_descriptor = os.open(
                    "nested",
                    module.secure_open_flags(directory=True),
                    dir_fd=root_descriptor,
                )
                try:
                    exercise_descriptor_checkpoint(
                        "directory-index result transfer",
                        lambda: module.open_directory_index(
                            directory_descriptor,
                            ("index.html",),
                        ),
                    )
                    exercise_descriptor_checkpoint(
                        "directory-index post-result transfer",
                        lambda: module.open_directory_index(
                            directory_descriptor,
                            ("index.html",),
                        ),
                    )
                finally:
                    os.close(directory_descriptor)

                baseline = len(list(descriptor_directory.iterdir()))
                sentinel = SyntheticBaseException("index snapshot fdopen")
                with (
                    mock.patch.object(
                        module,
                        "_fdopen_transfer_checkpoint",
                        side_effect=interrupt_at(
                            "index-snapshot file-object transfer",
                            sentinel,
                        ),
                    ),
                    self.assertRaises(SyntheticBaseException) as raised,
                ):
                    module.read_index_snapshot(root_descriptor)
                self.assertIs(raised.exception, sentinel)
                self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)
            finally:
                os.close(root_descriptor)

    def test_send_head_fd_handoffs_do_not_leak_on_baseexception(self) -> None:
        module, root, _spec = self.copied_server_module()
        descriptor_directory = Path("/proc/self/fd")
        if not descriptor_directory.is_dir():
            self.skipTest("descriptor accounting requires /proc/self/fd")
        nested = root / "nested"
        nested.mkdir()
        (nested / "index.html").write_bytes(b"nested index\n")
        (root / "artifact.txt").write_bytes(b"artifact\n")
        server = SimpleNamespace(
            duplicate_root_descriptor=module.duplicate_startup_root_descriptor,
            open_index_snapshot=lambda: (
                (root / "index.html").open("rb"),
                (root / "index.html").stat().st_size,
                (root / "index.html").stat().st_mtime,
            ),
            server_address=("127.0.0.1", 1),
        )

        class SyntheticBaseException(BaseException):
            pass

        def run_checkpoint(path: str, hook_name: str, target: str) -> None:
            sentinel = SyntheticBaseException(target)

            def checkpoint(context: str) -> None:
                if context == target:
                    raise sentinel

            handler = self.attached_handler(module, server, path)
            baseline = len(list(descriptor_directory.iterdir()))
            with (
                mock.patch.object(module, hook_name, side_effect=checkpoint),
                self.assertRaises(SyntheticBaseException) as raised,
            ):
                handler.send_head()
            self.assertIs(raised.exception, sentinel)
            self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)

        run_checkpoint(
            "/nested/",
            "_descriptor_transfer_checkpoint",
            "send-head directory-index transfer",
        )
        run_checkpoint(
            "/artifact.txt",
            "_fdopen_transfer_checkpoint",
            "send-head file-object transfer",
        )
        run_checkpoint(
            "/",
            "_source_return_checkpoint",
            "send-head root-source return",
        )
        run_checkpoint(
            "/artifact.txt",
            "_source_return_checkpoint",
            "send-head file-source return",
        )

    def test_legacy_reload_guards_fail_before_mutating_or_closing_state(self) -> None:
        for marker in (
            "ROOT_DESCRIPTOR",
            "_ROOT_ANCHOR_STATE",
            "_ROOT_DESCRIPTOR_LOCK",
            "_RETAINED_ROOT_IDENTITY",
        ):
            with self.subTest(marker=marker):
                temporary = tempfile.TemporaryDirectory(
                    prefix="leview-server-legacy-guard-"
                )
                self.addCleanup(temporary.cleanup)
                root = Path(temporary.name)
                server_path = root / "server.py"
                shutil.copyfile(leview.SERVER_ASSET, server_path)
                spec = importlib.util.spec_from_file_location(
                    f"legacy_guard_{marker}_{time.time_ns()}", server_path
                )
                assert spec is not None and spec.loader is not None
                module = importlib.util.module_from_spec(spec)
                descriptor = os.open(root, os.O_RDONLY)
                self.addCleanup(os.close, descriptor)
                sentinel = descriptor if marker == "ROOT_DESCRIPTOR" else object()
                module.__dict__[marker] = sentinel
                with self.assertRaisesRegex(RuntimeError, "start a new process"):
                    spec.loader.exec_module(module)
                self.assertIs(module.__dict__[marker], sentinel)
                os.fstat(descriptor)
                self.assertNotIn("_STARTUP_ROOT_OWNER", module.__dict__)
                self.assertNotIn("_LEVIEW_SERVER_IMPORT_COMPLETE", module.__dict__)

    def test_review_server_exposes_only_private_descriptor_closed_state(self) -> None:
        module, _root, _spec = self.copied_server_module()
        with (
            mock.patch.object(module.ThreadingHTTPServer, "__init__", return_value=None),
            mock.patch.object(module.ThreadingHTTPServer, "server_close", return_value=None),
        ):
            server = module.ReviewServer(("127.0.0.1", 0), module.ReviewHandler)
            self.assertFalse(hasattr(server, "root_descriptor"))
            self.assertFalse(server.root_descriptor_closed)
            duplicate = server.duplicate_root_descriptor()
            os.close(duplicate)
            server.server_close()
            self.assertTrue(server.root_descriptor_closed)
            server.server_close()
            self.assertTrue(server.root_descriptor_closed)

    def test_server_creation_rejects_a_rebound_startup_root(self) -> None:
        module, root, _spec = self.copied_server_module()
        trusted = root.with_name(root.name + "-trusted")
        root.rename(trusted)
        root.mkdir()
        try:
            with (
                mock.patch.object(
                    module,
                    "open_bound_root_descriptor",
                    side_effect=AssertionError("startup root was reopened by path"),
                ) as reopen,
                mock.patch.object(
                    module.ThreadingHTTPServer, "__init__", return_value=None
                ) as base_init,
                mock.patch.object(module.ThreadingHTTPServer, "server_close", return_value=None),
            ):
                with self.assertRaisesRegex(
                    module.SecureOpenUnavailable,
                    "path changed while it was opened",
                ):
                    module.ReviewServer(("127.0.0.1", 0), module.ReviewHandler)
                reopen.assert_not_called()
                base_init.assert_not_called()
        finally:
            shutil.rmtree(root)
            trusted.rename(root)

    def test_root_index_requests_use_the_immutable_preflight_snapshot(self) -> None:
        module, root, _spec = self.copied_server_module()
        trusted_payload = b"trusted viewer\n"
        index = root / "index.html"
        with (
            mock.patch.object(module.ThreadingHTTPServer, "__init__", return_value=None),
            mock.patch.object(module.ThreadingHTTPServer, "server_close", return_value=None),
        ):
            server = module.ReviewServer(("127.0.0.1", 0), module.ReviewHandler)
            try:
                self.assertTrue(module.server_index_is_regular(server))
                original_identity = module.filesystem_identity(
                    os.stat(index, follow_symlinks=False)
                )
                index.write_bytes(b"same inode attacker content\n")
                self.assertEqual(
                    module.filesystem_identity(os.stat(index, follow_symlinks=False)),
                    original_identity,
                )

                with mock.patch.object(
                    module,
                    "read_index_snapshot",
                    side_effect=AssertionError("request reopened index.html"),
                ) as reopened:
                    root_handler = self.attached_handler(module, server, "/")
                    source = root_handler.send_head()
                    self.assertIsNotNone(source)
                    assert source is not None
                    with source:
                        self.assertEqual(source.read(), trusted_payload)

                    replaced = root / "index-replaced.html"
                    index.rename(replaced)
                    index.write_bytes(b"replacement inode attacker content\n")
                    replacement_handler = self.attached_handler(
                        module, server, "/index.html"
                    )
                    source = replacement_handler.send_head()
                    self.assertIsNotNone(source)
                    assert source is not None
                    with source:
                        self.assertEqual(source.read(), trusted_payload)

                    reopened.assert_not_called()
                    for handler in (root_handler, replacement_handler):
                        handler.send_response.assert_called_once_with(HTTPStatus.OK)
                        self.assertIn(
                            mock.call("Content-Length", str(len(trusted_payload))),
                            handler.send_header.call_args_list,
                        )
                        self.assertIn(
                            mock.call("Content-type", "text/html; charset=utf-8"),
                            handler.send_header.call_args_list,
                        )
            finally:
                server.server_close()

    def test_snapshot_retirement_is_race_safe_idempotent_and_reader_owned(self) -> None:
        module, _root, _spec = self.copied_server_module()
        with (
            mock.patch.object(module.ThreadingHTTPServer, "__init__", return_value=None),
            mock.patch.object(module.ThreadingHTTPServer, "server_close", return_value=None),
        ):
            server = module.ReviewServer(
                ("127.0.0.1", 0),
                module.ReviewHandler,
            )
            assert server._index_snapshot is not None
            expected_payload = server._index_snapshot[0]
            entered_reader = module.threading.Event()
            release_reader = module.threading.Event()
            close_started = module.threading.Event()
            readers: list[io.BytesIO] = []
            errors: list[BaseException] = []
            real_bytes_io = module.io.BytesIO

            def blocking_reader(payload: bytes) -> io.BytesIO:
                entered_reader.set()
                if not release_reader.wait(5):
                    raise TimeoutError("snapshot reader barrier timed out")
                return real_bytes_io(payload)

            def open_reader() -> None:
                try:
                    source, _size, _modified = server.open_index_snapshot()
                    readers.append(source)
                except BaseException as error:
                    errors.append(error)

            def close_server() -> None:
                close_started.set()
                try:
                    server.server_close()
                except BaseException as error:
                    errors.append(error)

            with mock.patch.object(module.io, "BytesIO", side_effect=blocking_reader):
                reader_thread = module.threading.Thread(target=open_reader)
                reader_thread.start()
                self.assertTrue(entered_reader.wait(5))
                close_thread = module.threading.Thread(target=close_server)
                close_thread.start()
                self.assertTrue(close_started.wait(5))
                close_thread.join(0.05)
                self.assertTrue(close_thread.is_alive())
                release_reader.set()
                reader_thread.join(5)
                close_thread.join(5)

            self.assertFalse(reader_thread.is_alive())
            self.assertFalse(close_thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(len(readers), 1)
            try:
                self.assertEqual(readers[0].read(), expected_payload)
            finally:
                readers[0].close()
            self.assertFalse(server.index_snapshot_available)
            self.assertIsNone(server._index_snapshot)
            with self.assertRaisesRegex(
                module.SecureOpenUnavailable,
                "snapshot is unavailable",
            ):
                server.open_index_snapshot()
            server.server_close()
            self.assertFalse(server.index_snapshot_available)
            self.assertTrue(server.root_descriptor_closed)

    def test_partial_server_initialization_retires_snapshot_without_masking_error(self) -> None:
        module, _root, _spec = self.copied_server_module()
        sentinel = OSError(98, "synthetic bind failure")
        instances = []

        def failed_base_init(instance, *_args, **_kwargs):
            instances.append(instance)
            raise sentinel

        with (
            mock.patch.object(
                module.ThreadingHTTPServer,
                "__init__",
                new=failed_base_init,
            ),
            mock.patch.object(
                module.ThreadingHTTPServer,
                "server_close",
                return_value=None,
            ) as base_close,
        ):
            with self.assertRaises(OSError) as raised:
                module.ReviewServer(("127.0.0.1", 0), module.ReviewHandler)
        self.assertIs(raised.exception, sentinel)
        self.assertEqual(len(instances), 1)
        server = instances[0]
        self.assertEqual(base_close.call_count, 1)
        self.assertFalse(server.index_snapshot_available)
        self.assertIsNone(server._index_snapshot)
        self.assertTrue(server.root_descriptor_closed)

    def test_oversized_index_fails_before_socket_initialization(self) -> None:
        module, _root, _spec = self.copied_server_module()
        server = object.__new__(module.ReviewServer)
        with (
            mock.patch.object(module, "MAX_INDEX_BYTES", 4),
            mock.patch.object(
                module.ThreadingHTTPServer, "__init__", return_value=None
            ) as base_init,
            mock.patch.object(module.ThreadingHTTPServer, "server_close", return_value=None),
        ):
            with self.assertRaisesRegex(
                module.SecureOpenUnavailable,
                "exceeds the 4-byte safety limit",
            ):
                module.ReviewServer.__init__(
                    server,
                    ("127.0.0.1", 0),
                    module.ReviewHandler,
                )
            base_init.assert_not_called()
            self.assertTrue(server.root_descriptor_closed)

    def test_index_snapshot_rejects_a_same_inode_change_during_read(self) -> None:
        module, root, _spec = self.copied_server_module()
        root_descriptor = module.duplicate_startup_root_descriptor()
        index = root / "index.html"
        real_fstat = os.fstat
        regular_file_stats = 0

        def interposed_fstat(descriptor):
            nonlocal regular_file_stats
            metadata = real_fstat(descriptor)
            if module.stat.S_ISREG(metadata.st_mode):
                regular_file_stats += 1
                if regular_file_stats == 2:
                    index.write_bytes(b"changed while snapshotting\n")
                    metadata = real_fstat(descriptor)
            return metadata

        try:
            with mock.patch.object(
                module.os,
                "fstat",
                side_effect=interposed_fstat,
            ):
                with self.assertRaisesRegex(
                    module.SecureOpenUnavailable,
                    "changed while it was snapshotted",
                ):
                    module.read_index_snapshot(root_descriptor)
            self.assertEqual(regular_file_stats, 2)
        finally:
            os.close(root_descriptor)

    def test_attached_handler_with_a_fake_server_fails_closed(self) -> None:
        module, _root, _spec = self.copied_server_module()
        attached = object.__new__(module.ReviewHandler)
        attached.server = SimpleNamespace(server_address=("127.0.0.1", 43123))
        with mock.patch.object(
            module,
            "detached_root_descriptor",
            side_effect=AssertionError("attached handlers must not use a fallback root"),
        ) as fallback:
            with self.assertRaises(module.UnsafeReviewPath):
                attached.request_root_descriptor()
            fallback.assert_not_called()

    def test_startup_root_duplicate_and_cleanup_are_race_safe(self) -> None:
        module, _root, _spec = self.copied_server_module()
        identity = module._STARTUP_ROOT_OWNER.identity
        entered_duplicate = module.threading.Event()
        release_duplicate = module.threading.Event()
        close_started = module.threading.Event()
        duplicates: list[int] = []
        errors: list[BaseException] = []
        real_duplicate = os.dup

        def blocking_duplicate(descriptor: int) -> int:
            entered_duplicate.set()
            if not release_duplicate.wait(5):
                raise TimeoutError("duplicate barrier timed out")
            return real_duplicate(descriptor)

        def duplicate_anchor() -> None:
            try:
                duplicates.append(module.duplicate_startup_root_descriptor())
            except BaseException as error:
                errors.append(error)

        def close_anchor() -> None:
            close_started.set()
            try:
                module.close_startup_root_descriptor()
            except BaseException as error:
                errors.append(error)

        with mock.patch.object(module.os, "dup", side_effect=blocking_duplicate):
            duplicate_thread = module.threading.Thread(target=duplicate_anchor)
            duplicate_thread.start()
            self.assertTrue(entered_duplicate.wait(5))
            close_thread = module.threading.Thread(target=close_anchor)
            close_thread.start()
            self.assertTrue(close_started.wait(5))
            close_thread.join(0.05)
            self.assertTrue(close_thread.is_alive())
            release_duplicate.set()
            duplicate_thread.join(5)
            close_thread.join(5)
        self.assertFalse(duplicate_thread.is_alive())
        self.assertFalse(close_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(duplicates), 1)
        try:
            self.assertEqual(
                module.filesystem_identity(os.fstat(duplicates[0])), identity
            )
        finally:
            os.close(duplicates[0])
        self.assertTrue(module._STARTUP_ROOT_OWNER.closed)
        with self.assertRaises(module.SecureOpenUnavailable):
            module.duplicate_startup_root_descriptor()
        module.close_startup_root_descriptor()

    def test_main_closes_server_when_post_creation_startup_work_raises(self) -> None:
        module, _root, _spec = self.copied_server_module()
        with (
            mock.patch.object(
                module.ThreadingHTTPServer,
                "__init__",
                return_value=None,
            ),
            mock.patch.object(
                module.ThreadingHTTPServer,
                "server_close",
                return_value=None,
            ),
        ):
            server = module.ReviewServer(
                ("127.0.0.1", 0),
                module.ReviewHandler,
            )
            server.server_address = ("127.0.0.1", 43123)
            server.server_close = mock.Mock(wraps=server.server_close)
            with (
                mock.patch.object(
                    module,
                    "parse_args",
                    return_value=SimpleNamespace(
                        host="127.0.0.1",
                        port=0,
                        open=False,
                    ),
                ),
                mock.patch.object(module, "create_server", return_value=server),
                mock.patch(
                    "builtins.print",
                    side_effect=RuntimeError("synthetic output failure"),
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "output failure"):
                    module.main()
            server.server_close.assert_called_once_with()
            self.assertTrue(server.root_descriptor_closed)

            server = module.ReviewServer(
                ("127.0.0.1", 0),
                module.ReviewHandler,
            )
            server.server_address = ("127.0.0.1", 43124)
            server.serve_forever = mock.Mock()
            server.server_close = mock.Mock(wraps=server.server_close)
            with (
                mock.patch.object(
                    module,
                    "parse_args",
                    return_value=SimpleNamespace(
                        host="127.0.0.1",
                        port=0,
                        open=True,
                    ),
                ),
                mock.patch.object(module, "create_server", return_value=server),
                mock.patch("builtins.print"),
                mock.patch.object(
                    module.webbrowser,
                    "open",
                    side_effect=KeyboardInterrupt,
                ),
            ):
                self.assertEqual(module.main(), 0)
            server.serve_forever.assert_not_called()
            server.server_close.assert_called_once_with()
            self.assertTrue(server.root_descriptor_closed)

    def test_port_zero_selects_distinct_available_ports(self) -> None:
        servers = []
        try:
            try:
                servers = [
                    self.server_module.create_server("127.0.0.1", 0),
                    self.server_module.create_server("127.0.0.1", 0),
                ]
            except PermissionError as error:
                self.skipTest(f"sandbox blocks listening sockets: {error}")
            ports = [server.server_address[1] for server in servers]
            self.assertTrue(all(port > 0 for port in ports))
            self.assertEqual(len(set(ports)), 2)
        finally:
            for server in servers:
                server.server_close()

    def test_default_server_delegates_port_zero_to_the_os(self) -> None:
        sentinel = object()
        with mock.patch.object(
            self.server_module,
            "ReviewServer",
            return_value=sentinel,
        ) as constructor:
            result = self.server_module.create_server()
        self.assertIs(result, sentinel)
        self.assertEqual(constructor.call_args.args[0], ("127.0.0.1", 0))

    def test_accepted_socket_gets_timeout_and_closes_on_interruption(self) -> None:
        module = self.server_module
        server = object.__new__(module.ReviewServer)
        request = SimpleNamespace(settimeout=mock.Mock(), close=mock.Mock())
        client_address = ("127.0.0.1", 43123)
        with mock.patch.object(
            module.ThreadingHTTPServer,
            "get_request",
            return_value=(request, client_address),
        ):
            self.assertEqual(server.get_request(), (request, client_address))
        request.settimeout.assert_called_once_with(
            module.REQUEST_SOCKET_TIMEOUT_SECONDS
        )
        request.close.assert_not_called()

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("interrupt while setting timeout")
        close_error = RuntimeError("synthetic close failure")
        request = SimpleNamespace(
            settimeout=mock.Mock(side_effect=sentinel),
            close=mock.Mock(side_effect=close_error),
        )
        with mock.patch.object(
            module.ThreadingHTTPServer,
            "get_request",
            return_value=(request, client_address),
        ):
            with self.assertRaises(SyntheticBaseException) as raised:
                server.get_request()
        self.assertIs(raised.exception, sentinel)
        request.close.assert_called_once_with()

    def test_over_capacity_request_closes_without_constructing_a_thread(self) -> None:
        module = self.server_module
        server = self.bounded_server_without_socket(module)
        self.assertTrue(server._request_slots.acquire(blocking=False))
        request = object()
        with mock.patch.object(
            module.threading,
            "Thread",
            side_effect=AssertionError("overload must not construct a thread"),
        ) as constructor:
            server.process_request(request, ("127.0.0.1", 1))
        constructor.assert_not_called()
        server.shutdown_request.assert_called_once_with(request)
        server._request_slots.release()

    def test_thread_start_failure_closes_request_and_returns_capacity(self) -> None:
        module = self.server_module
        server = self.bounded_server_without_socket(module)

        class SyntheticBaseException(BaseException):
            pass

        sentinel = SyntheticBaseException("thread start interrupted")

        class NeverStartedThread:
            daemon = False

            def __init__(self, *, target, args):
                self.target = target
                self.args = args

            def start(self):
                raise sentinel

            def is_alive(self):
                return False

            def join(self):
                return None

        request = object()
        with mock.patch.object(module.threading, "Thread", NeverStartedThread):
            with self.assertRaises(SyntheticBaseException) as raised:
                server.process_request(request, ("127.0.0.1", 1))
        self.assertIs(raised.exception, sentinel)
        server.shutdown_request.assert_called_once_with(request)
        self.assertTrue(server._request_slots.acquire(blocking=False))
        server._request_slots.release()

    def test_started_worker_owns_capacity_when_start_then_raises_exception(self) -> None:
        module = self.server_module
        server = self.bounded_server_without_socket(module)
        entered = module.threading.Event()
        release = module.threading.Event()
        finished = module.threading.Event()
        workers: list[object] = []

        def blocking_handler(request, client_address):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("worker release barrier timed out")
            finished.set()

        server.process_request_thread = blocking_handler

        original_start = module.threading.Thread.start

        def start_then_raise(thread):
            workers.append(thread)
            original_start(thread)
            if not entered.wait(5):
                raise TimeoutError("worker handoff barrier timed out")
            raise RuntimeError("start reported failure after handoff")

        first_request = object()
        second_request = object()
        with mock.patch.object(
            module.threading.Thread,
            "start",
            new=start_then_raise,
        ):
            server.process_request(first_request, ("127.0.0.1", 1))
            server.process_request(second_request, ("127.0.0.1", 2))
            server.shutdown_request.assert_called_once_with(second_request)
            self.assertFalse(server._request_slots.acquire(blocking=False))
            release.set()
            self.assertTrue(finished.wait(5))

        for worker in workers:
            worker.join(5)
            self.assertFalse(worker.is_alive())
        self.assertTrue(server._request_slots.acquire(blocking=False))
        server._request_slots.release()
        self.assertNotIn(mock.call(first_request), server.shutdown_request.call_args_list)

    def test_started_worker_does_not_swallow_keyboard_interrupt(self) -> None:
        module = self.server_module
        server = self.bounded_server_without_socket(module)
        entered = module.threading.Event()
        release = module.threading.Event()
        finished = module.threading.Event()
        workers: list[object] = []

        def blocking_handler(request, client_address):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("worker release barrier timed out")
            finished.set()

        server.process_request_thread = blocking_handler
        original_start = module.threading.Thread.start

        def start_then_interrupt(thread):
            workers.append(thread)
            original_start(thread)
            if not entered.wait(5):
                raise TimeoutError("worker handoff barrier timed out")
            raise KeyboardInterrupt("interrupt after worker handoff")

        request = object()
        try:
            with mock.patch.object(
                module.threading.Thread,
                "start",
                new=start_then_interrupt,
            ):
                with self.assertRaisesRegex(
                    KeyboardInterrupt,
                    "interrupt after worker handoff",
                ):
                    server.process_request(request, ("127.0.0.1", 1))
            self.assertFalse(server._request_slots.acquire(blocking=False))
            self.assertNotIn(mock.call(request), server.shutdown_request.call_args_list)
        finally:
            release.set()
            self.assertTrue(finished.wait(5))
            for worker in workers:
                worker.join(5)
                self.assertFalse(worker.is_alive())
        self.assertTrue(server._request_slots.acquire(blocking=False))
        server._request_slots.release()

    def test_worker_baseexception_returns_request_capacity(self) -> None:
        module = self.server_module
        server = self.bounded_server_without_socket(module)

        class SyntheticBaseException(BaseException):
            pass

        def interrupted_handler(request, client_address):
            raise SyntheticBaseException("handler interrupted")

        server.process_request_thread = interrupted_handler
        self.assertTrue(server._request_slots.acquire(blocking=False))
        lease = module._RequestLease(server._request_slots)
        with self.assertRaises(SyntheticBaseException):
            server._process_request_with_lease(
                object(),
                ("127.0.0.1", 1),
                lease,
            )
        self.assertTrue(server._request_slots.acquire(blocking=False))
        server._request_slots.release()

    def test_bind_failure_preserves_the_original_socket_error(self) -> None:
        sentinel = OSError(98, "address already in use")

        def failed_base_init(instance, *_args, **_kwargs):
            instance.close_root_descriptor()
            raise sentinel

        with mock.patch.object(
            self.server_module.ThreadingHTTPServer,
            "__init__",
            new=failed_base_init,
        ):
            with self.assertRaises(OSError) as raised:
                self.server_module.ReviewServer(
                    ("127.0.0.1", 0), self.server_module.ReviewHandler
                )
        self.assertIs(raised.exception, sentinel)

    def test_explicit_occupied_port_fails_without_scanning(self) -> None:
        first = None
        try:
            try:
                first = self.server_module.create_server("127.0.0.1", 0)
            except PermissionError as error:
                self.skipTest(f"sandbox blocks listening sockets: {error}")
            port = first.server_address[1]
            with self.assertRaises(OSError):
                self.server_module.create_server("127.0.0.1", port)
        finally:
            if first is not None:
                first.server_close()

    def test_ipv6_host_is_rejected_explicitly(self) -> None:
        with self.assertRaisesRegex(Exception, "IPv4 loopback"):
            self.server_module.loopback_host("::1")

    def test_static_path_resolution_blocks_external_symlink(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-path-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        outside = root.parent / f"{root.name}-outside.txt"
        outside.write_text("secret\n", encoding="utf-8")
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        link = root / "outside.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        original_root = self.server_module.ROOT_RESOLVED
        original_identity = self.server_module.ROOT_IDENTITY
        self.server_module.ROOT_RESOLVED = root.resolve()
        self.server_module.ROOT_IDENTITY = self.server_module.filesystem_identity(
            os.stat(root, follow_symlinks=False)
        )
        self.addCleanup(setattr, self.server_module, "ROOT_RESOLVED", original_root)
        self.addCleanup(setattr, self.server_module, "ROOT_IDENTITY", original_identity)
        handler = object.__new__(self.server_module.ReviewHandler)
        handler.directory = str(root)
        with self.assertRaises(self.server_module.UnsafeReviewPath):
            handler.translate_path("/outside.txt")
        sentinel = root / ".leview-path-blocked"
        sentinel.symlink_to(outside)
        with self.assertRaises(self.server_module.UnsafeReviewPath):
            handler.translate_path("/.leview-path-blocked")
        with self.assertRaises(self.server_module.UnsafeReviewPath):
            handler.translate_path("/%00")

    def test_opened_server_root_survives_an_ancestor_swap_without_escape(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-race-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "index.html").write_bytes(b"trusted viewer\n")
        outside = root.parent / f"{root.name}-outside"
        outside.mkdir()
        self.addCleanup(lambda: outside.rmdir() if outside.exists() else None)
        (outside / "index.html").write_bytes(b"external secret\n")
        self.addCleanup(lambda: (outside / "index.html").unlink(missing_ok=True))
        descriptor = self.server_module.open_root_descriptor(root)
        anchored = root.with_name(root.name + "-anchored")
        root.rename(anchored)
        try:
            root.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            anchored.rename(root)
            os.close(descriptor)
            self.skipTest(f"symlinks unavailable: {error}")
        try:
            opened, _metadata = self.server_module.open_relative_target(
                descriptor, ("index.html",)
            )
            with os.fdopen(opened, "rb") as source:
                self.assertEqual(source.read(), b"trusted viewer\n")
        finally:
            os.close(descriptor)
            root.unlink()
            anchored.rename(root)

    def test_server_rejects_a_root_opened_through_a_replaced_ancestor(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-root-race-")
        self.addCleanup(temporary.cleanup)
        container = Path(temporary.name)
        parent = container / "parent"
        root = parent / "review"
        root.mkdir(parents=True)
        expected_identity = self.server_module.filesystem_identity(
            os.stat(root, follow_symlinks=False)
        )
        trusted_parent = container / "trusted-parent"
        parent.rename(trusted_parent)
        root.mkdir(parents=True)
        try:
            with self.assertRaisesRegex(
                self.server_module.SecureOpenUnavailable,
                "changed while it was opened",
            ):
                self.server_module.open_root_descriptor(root, expected_identity)
        finally:
            shutil.rmtree(parent)
            trusted_parent.rename(parent)

    def test_root_traversal_detects_an_ancestor_swap_during_open(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-root-open-race-")
        self.addCleanup(temporary.cleanup)
        container = Path(temporary.name)
        parent = container / "parent"
        root = parent / "review"
        root.mkdir(parents=True)
        trusted_parent = container / "trusted-parent"
        real_open = os.open
        directory_flags = self.server_module.secure_open_flags(directory=True)
        swapped = False

        def interposed_open(path, flags, mode=0o777, *, dir_fd=None):
            nonlocal swapped
            if path == "review" and dir_fd is not None and not swapped:
                parent.rename(trusted_parent)
                parent.mkdir()
                swapped = True
            return real_open(path, flags, mode, dir_fd=dir_fd)

        try:
            with (
                mock.patch.object(
                    self.server_module,
                    "secure_open_flags",
                    return_value=directory_flags,
                ),
                mock.patch.object(
                    self.server_module.os,
                    "open",
                    side_effect=interposed_open,
                ),
            ):
                with self.assertRaisesRegex(
                    self.server_module.SecureOpenUnavailable,
                    "path changed while it was opened",
                ):
                    self.server_module.open_root_descriptor(root)
            self.assertTrue(swapped)
        finally:
            if parent.exists():
                parent.rmdir()
            if trusted_parent.exists():
                trusted_parent.rename(parent)

    def test_root_traversal_refuses_a_symlinked_component(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-root-symlink-")
        self.addCleanup(temporary.cleanup)
        container = Path(temporary.name)
        trusted = container / "trusted"
        root = trusted / "review"
        root.mkdir(parents=True)
        alias = container / "alias"
        try:
            alias.symlink_to(trusted, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with self.assertRaisesRegex(
            self.server_module.SecureOpenUnavailable,
            "without following links",
        ):
            self.server_module.open_root_descriptor(alias / "review")

    def server_handler(self, root: Path, path: str):
        original_root = self.server_module.ROOT_RESOLVED
        original_identity = self.server_module.ROOT_IDENTITY
        self.server_module.ROOT_RESOLVED = root.resolve()
        self.server_module.ROOT_IDENTITY = self.server_module.filesystem_identity(
            os.stat(root, follow_symlinks=False)
        )
        self.addCleanup(setattr, self.server_module, "ROOT_RESOLVED", original_root)
        self.addCleanup(setattr, self.server_module, "ROOT_IDENTITY", original_identity)
        handler = object.__new__(self.server_module.ReviewHandler)
        handler.directory = str(root)
        handler.path = path
        handler.headers = {}
        handler.index_pages = ("index.html", "index.htm")
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.send_error = mock.Mock()
        handler.date_time_string = mock.Mock(return_value="date")
        return handler

    def test_directory_auto_index_rejects_root_and_nested_symlinks(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-index-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        outside = root.parent / f"{root.name}-outside.html"
        outside.write_text("outside\n", encoding="utf-8")
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        try:
            (root / "index.html").symlink_to(outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        handler = self.server_handler(root, "/")
        self.assertIsNone(handler.send_head())
        handler.send_error.assert_called_once_with(404, "Review artifact not found")

        (root / "index.html").unlink()
        target = root / "real.html"
        target.write_text("inside\n", encoding="utf-8")
        nested = root / "nested"
        nested.mkdir()
        (nested / "index.html").symlink_to(target)
        handler = self.server_handler(root, "/nested/")
        self.assertIsNone(handler.send_head())
        handler.send_error.assert_called_once_with(404, "Review artifact not found")

    def test_directory_auto_index_serves_regular_file_and_preserves_navigation(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-regular-index-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        index = root / "index.html"
        index.write_bytes(b"viewer\n")
        handler = self.server_handler(root, "/")
        source = handler.send_head()
        self.assertIsNotNone(source)
        assert source is not None
        with source:
            self.assertEqual(source.read(), b"viewer\n")
        handler.send_response.assert_called_once_with(HTTPStatus.OK)
        self.assertIn(
            mock.call("Content-type", "text/html; charset=utf-8"),
            handler.send_header.call_args_list,
        )

        empty = root / "empty"
        empty.mkdir()
        handler = self.server_handler(root, "/empty/")
        self.assertIsNone(handler.send_head())
        handler.send_error.assert_called_once_with(403, "Directory listing is disabled")

        handler = self.server_handler(root, "/empty?view=1")
        self.assertIsNone(handler.send_head())
        handler.send_response.assert_called_once_with(HTTPStatus.MOVED_PERMANENTLY)
        self.assertIn(mock.call("Location", "/empty/?view=1"), handler.send_header.call_args_list)
        self.assertIn(mock.call("Content-Length", "0"), handler.send_header.call_args_list)

    def test_directory_redirect_is_canonical_root_relative_and_confined(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-redirect-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "evidence").mkdir()
        reserved_name = "reserved #?%"
        (root / reserved_name).mkdir()
        unicode_name = "caf\N{LATIN SMALL LETTER E WITH ACUTE}"
        (root / unicode_name).mkdir()

        cases = (
            ("////evidence?keep=1", "/evidence/?keep=1"),
            ("/evidence%2F?keep=%2F%2Fhost", "/evidence/?keep=%2F%2Fhost"),
            ("/reserved%20%23%3F%25?keep=1", "/reserved%20%23%3F%25/?keep=1"),
            ("/caf%C3%A9?keep=1", "/caf%C3%A9/?keep=1"),
        )
        for path, expected in cases:
            with self.subTest(path=path):
                handler = self.server_handler(root, path)
                self.assertIsNone(handler.send_head())
                handler.send_response.assert_called_once_with(HTTPStatus.MOVED_PERMANENTLY)
                locations = [
                    call.args[1]
                    for call in handler.send_header.call_args_list
                    if call.args[0] == "Location"
                ]
                self.assertEqual(locations, [expected])
                self.assertTrue(expected.startswith("/"))
                self.assertFalse(expected.startswith("//"))
                self.assertEqual(urllib.parse.urlsplit(expected).netloc, "")

        for path in (
            "/evidence%2F..%2Foutside",
            "/%2e%2e/evidence",
            "/evidence%5C..%5Coutside",
        ):
            with self.subTest(path=path):
                handler = self.server_handler(root, path)
                self.assertIsNone(handler.send_head())
                handler.send_error.assert_called_once_with(
                    404, "Review artifact not found"
                )

    def test_log_message_escapes_terminal_controls(self) -> None:
        handler = object.__new__(self.server_module.ReviewHandler)
        stream = io.StringIO()
        with mock.patch.object(sys, "stderr", stream):
            handler.log_message("request %s", "\x1b[2J\nnext")
        value = stream.getvalue()
        self.assertNotIn("\x1b", value)
        self.assertNotIn("\nnext\n", value)
        self.assertIn(r"\x1b[2J\nnext", value)

    def test_only_generated_index_is_served_as_html(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="leview-server-mime-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        index = root / "index.html"
        evidence = root / "evidence" / "poc.html"
        evidence.parent.mkdir()
        index.write_text("<h1>viewer</h1>\n", encoding="utf-8")
        evidence.write_text("<script>alert(1)</script>\n", encoding="utf-8")
        original_root = self.server_module.ROOT_RESOLVED
        self.server_module.ROOT_RESOLVED = root.resolve()
        self.addCleanup(setattr, self.server_module, "ROOT_RESOLVED", original_root)
        handler = object.__new__(self.server_module.ReviewHandler)
        self.assertEqual(handler.guess_type(str(index)), "text/html; charset=utf-8")
        self.assertEqual(handler.guess_type(str(evidence)), "text/plain; charset=utf-8")
        self.assertEqual(handler.error_content_type, "text/plain; charset=utf-8")

    def test_host_header_must_match_literal_bound_loopback_and_port(self) -> None:
        address = ("127.0.0.1", 43123)
        self.assertTrue(
            self.server_module.host_header_is_allowed("127.0.0.1:43123", address)
        )
        for value in (
            "localhost:43123",
            "127.0.0.1:43124",
            "127.0.0.2:43123",
            "attacker.example:43123",
            "127.0.0.1",
            "user@127.0.0.1:43123",
        ):
            self.assertFalse(self.server_module.host_header_is_allowed(value, address))

        default_http_address = ("127.0.0.1", 80)
        self.assertTrue(
            self.server_module.host_header_is_allowed(
                "127.0.0.1", default_http_address
            )
        )
        self.assertTrue(
            self.server_module.host_header_is_allowed(
                "127.0.0.1:80", default_http_address
            )
        )
        self.assertFalse(
            self.server_module.host_header_is_allowed(
                "127.0.0.2", default_http_address
            )
        )
        self.assertFalse(
            self.server_module.host_header_is_allowed("127.0.0.1", address)
        )
        self.assertEqual(
            self.server_module.browser_url("127.0.0.1", 80),
            "http://127.0.0.1/",
        )
        self.assertEqual(
            self.server_module.browser_url("127.0.0.1", 43123),
            "http://127.0.0.1:43123/",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
