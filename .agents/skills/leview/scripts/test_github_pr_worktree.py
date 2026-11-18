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

"""Deterministic tests for the narrow GitHub PR worktree helper."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import github_pr_worktree as helper
import leview


def git(
    *arguments: str,
    cwd: Path | None = None,
    capture: bool = False,
    input_text: str | None = None,
) -> str:
    environment = {
        "PATH": os.defpath,
        "HOME": str(cwd or Path("/tmp")),
        "LANG": "C",
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }
    result = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        env=environment,
        check=True,
        input=input_text,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    return result.stdout.strip() if capture else ""


def git_raw(*arguments: str, cwd: Path | None = None) -> bytes:
    environment = {
        "PATH": os.defpath,
        "HOME": str(cwd or Path("/tmp")),
        "LANG": "C",
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }
    return subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        env=environment,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout


def write_synthetic_git_runtime(exec_path: Path) -> None:
    exec_path.mkdir()
    for name in helper.TRUSTED_GIT_RUNTIME_PROGRAMS:
        program = exec_path / name
        program.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
        program.chmod(0o555)


class GrammarTests(unittest.TestCase):
    def test_regular_reader_opens_fifo_nonblocking_and_rejects_promptly(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-fifo-read-") as temporary:
            root = Path(temporary)
            os.mkfifo(root / "candidate", mode=0o600)
            directory_descriptor = os.open(root, helper.directory_flags())
            real_open = helper.os.open

            def guarded_open(
                path: object,
                flags: int,
                mode: int = 0o777,
                *,
                dir_fd: int | None = None,
            ) -> int:
                if path == "candidate":
                    self.assertTrue(flags & os.O_NONBLOCK)
                return real_open(path, flags, mode, dir_fd=dir_fd)

            started = time.monotonic()
            try:
                with (
                    mock.patch.object(helper.os, "open", side_effect=guarded_open),
                    self.assertRaisesRegex(
                        helper.WorktreeError,
                        "type, ownership, mode, or size is unsafe",
                    ),
                ):
                    helper.read_regular_at(
                        directory_descriptor,
                        "candidate",
                        "fault-injected FIFO",
                        maximum=4096,
                    )
            finally:
                helper.close_descriptors(
                    [directory_descriptor], "FIFO-reader test descriptor cleanup"
                )
            self.assertLess(time.monotonic() - started, 1.0)

    def test_small_record_rejects_oversize_before_reading_payload(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-small-record-") as temporary:
            root = Path(temporary)
            path = root / ".git"
            with path.open("wb") as stream:
                stream.truncate(8 * 1024 * 1024)
            path.chmod(0o644)
            metadata = path.stat()
            record = {
                "name": ".git",
                "identity": list(helper.identity(metadata)),
                "state": list(helper.file_state(metadata)),
                "sha256": "0" * 64,
                "content": "gitdir: /bounded/example\n",
            }
            directory_descriptor = os.open(root, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper.os, "read") as read,
                    self.assertRaisesRegex(
                        helper.WorktreeError, "type, ownership, or mode changed"
                    ),
                ):
                    helper.verify_recorded_file(
                        directory_descriptor, record, "oversized worktree .git file"
                    )
                read.assert_not_called()
            finally:
                helper.close_descriptors(
                    [directory_descriptor], "small-record test descriptor cleanup"
                )

    def test_group_writable_pack_file_cannot_be_adopted_or_verified(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-pack-mode-") as temporary:
            root = Path(temporary)
            source_path = root / "source.pack"
            destination_path = root / "destination.pack"
            source_path.write_bytes(b"pack bytes")
            destination_path.write_bytes(b"pack bytes")
            source_path.chmod(0o444)
            destination_path.chmod(0o664)
            source_descriptor = os.open(source_path, helper.regular_read_flags())
            directory_descriptor = os.open(root, helper.directory_flags())
            try:
                metadata = destination_path.stat()
                record = {
                    "name": destination_path.name,
                    "identity": list(helper.identity(metadata)),
                    "state": list(helper.file_state(metadata)),
                    "sha256": hashlib.sha256(b"pack bytes").hexdigest(),
                }
                with self.assertRaisesRegex(
                    helper.WorktreeError, "ownership.*mode"
                ):
                    helper.verify_recorded_file(
                        directory_descriptor,
                        record,
                        "group-writable retained pack",
                    )
                with self.assertRaisesRegex(
                    helper.WorktreeError, "not a regular owned file"
                ):
                    helper.copy_or_match_regular(
                        source_descriptor,
                        directory_descriptor,
                        destination_path.name,
                    )
            finally:
                helper.close_descriptors(
                    [source_descriptor, directory_descriptor],
                    "pack-mode test descriptor cleanup",
                )

    def test_empty_directory_probe_consumes_at_most_one_entry(self) -> None:
        class Entries:
            def __init__(self) -> None:
                self.pulled = 0

            def __enter__(self) -> "Entries":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def __iter__(self) -> "Entries":
                return self

            def __next__(self) -> object:
                self.pulled += 1
                return object()

        entries = Entries()
        with (
            mock.patch.object(helper.os, "scandir", return_value=entries),
            self.assertRaisesRegex(helper.WorktreeError, "no longer empty"),
        ):
            helper.require_empty_directory(123, "fault-injected directory")
        self.assertEqual(entries.pulled, 1)

    def test_manifest_enforces_one_global_nested_entry_limit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-manifest-limit-") as temporary:
            root = Path(temporary)
            (root / "a").mkdir()
            (root / "b").mkdir()
            (root / "a" / "nested").write_text("entry\n", encoding="utf-8")
            descriptor = os.open(root, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper, "BARE_MANIFEST_MAX_ENTRIES", 2),
                    self.assertRaisesRegex(helper.WorktreeError, "unexpectedly large"),
                ):
                    helper.manifest_tree(descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "manifest-limit test descriptor cleanup"
                )

    def test_cleanup_enumeration_stops_at_the_global_entry_limit(self) -> None:
        class Entry:
            def __init__(self, name: str) -> None:
                self.name = name

        class Entries:
            def __init__(self) -> None:
                self.pulled = 0

            def __enter__(self) -> "Entries":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def __iter__(self) -> "Entries":
                return self

            def __next__(self) -> Entry:
                self.pulled += 1
                if self.pulled > 3:
                    raise StopIteration
                return Entry(f"entry-{self.pulled}")

        entries = Entries()
        with tempfile.TemporaryDirectory(prefix="leview-cleanup-limit-") as temporary:
            descriptor = os.open(temporary, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper, "CLEANUP_MAX_ENTRIES", 2),
                    mock.patch.object(helper.os, "scandir", return_value=entries),
                    self.assertRaisesRegex(helper.WorktreeError, "unexpectedly large"),
                ):
                    helper.remove_tree_contents(descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "cleanup-limit test descriptor cleanup"
                )
        self.assertEqual(entries.pulled, 3)

    def test_cleanup_limit_composes_bare_worktree_and_fixed_overhead_caps(self) -> None:
        self.assertEqual(
            helper.CLEANUP_MAX_ENTRIES,
            helper.BARE_MANIFEST_MAX_ENTRIES
            + helper.WORKTREE_LAYOUT_MAX_ENTRIES
            + helper.RUN_LAYOUT_OVERHEAD_MAX_ENTRIES,
        )
        self.assertEqual(helper.RUN_LAYOUT_OVERHEAD_MAX_ENTRIES, 64)

    def test_worktree_layout_preflight_parser_accepts_exact_boundary(self) -> None:
        with mock.patch.object(helper, "WORKTREE_LAYOUT_MAX_ENTRIES", 4):
            self.assertEqual(helper.parse_worktree_layout_preflight(b""), 1)
            self.assertEqual(
                helper.parse_worktree_layout_preflight(
                    b"blob\0directory/file\0commit\0submodule\0"
                ),
                4,
            )
            with self.assertRaisesRegex(helper.WorktreeError, "unexpectedly large"):
                helper.parse_worktree_layout_preflight(
                    b"blob\0directory/file\0commit\0submodule\0blob\0extra\0"
                )

    def test_worktree_layout_preflight_parser_accepts_raw_non_utf8_and_newline_paths(self) -> None:
        self.assertEqual(
            helper.parse_worktree_layout_preflight(
                b"blob\0raw-\xff\0blob\0line\nname\0blob\0tab\tcarriage\rname\0"
            ),
            4,
        )

    def test_worktree_layout_preflight_parser_rejects_malformed_framing(self) -> None:
        for output in (
            b"blob",
            b"blob\0",
            b"blob\0path",
            b"blob\0path\0trailing",
            b"Blob\0path\0",
            b"tree\0path\0",
            b"blob path\0value\0",
            b"blob\0\0",
        ):
            with self.subTest(output=output):
                with self.assertRaisesRegex(helper.WorktreeError, "preflight output is malformed"):
                    helper.parse_worktree_layout_preflight(output)

    def test_worktree_layout_preflight_rejects_path_aliases_and_conflicts(self) -> None:
        for output in (
            b"blob\0/absolute\0",
            b"blob\0a//b\0",
            b"blob\0./a\0",
            b"blob\0a/../b\0",
            b"blob\0.git\0",
            b"blob\0a/.git/config\0",
            b"commit\0a/.git\0",
        ):
            with self.subTest(output=output):
                with self.assertRaisesRegex(helper.WorktreeError, "output is malformed"):
                    helper.parse_worktree_layout_preflight(output)
        with self.assertRaisesRegex(helper.WorktreeError, "duplicate path"):
            helper.parse_worktree_layout_preflight(b"blob\0a\0blob\0a\0")
        for output in (
            b"blob\0a\0blob\0a/b\0",
            b"blob\0a/b\0commit\0a\0",
        ):
            with self.subTest(conflict=output):
                with self.assertRaisesRegex(helper.WorktreeError, "conflicting paths"):
                    helper.parse_worktree_layout_preflight(output)

    def test_worktree_layout_preflight_enforces_depth_and_output_bounds(self) -> None:
        with mock.patch.object(helper, "WORKTREE_LAYOUT_MAX_DEPTH", 2):
            self.assertEqual(
                helper.parse_worktree_layout_preflight(b"blob\0a/b/file\0"),
                4,
            )
            self.assertEqual(
                helper.parse_worktree_layout_preflight(b"commit\0a/b\0"),
                3,
            )
            for output in (
                b"blob\0a/b/c/file\0",
                b"commit\0a/b/c\0",
            ):
                with self.subTest(depth=output):
                    with self.assertRaisesRegex(helper.WorktreeError, "unexpectedly deep"):
                        helper.parse_worktree_layout_preflight(output)
        with (
            mock.patch.object(helper, "WORKTREE_PREFLIGHT_MAX_BYTES", 4),
            self.assertRaisesRegex(helper.WorktreeError, "exceeds its safety limit"),
        ):
            helper.parse_worktree_layout_preflight(b"12345")

    def test_worktree_layout_snapshot_is_deterministic_and_inventories_empty_dirs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-layout-snapshot-") as temporary:
            root = Path(temporary)
            (root / ".git").write_text("gitdir: /tmp/example\n", encoding="utf-8")
            (root / "file.txt").write_text("payload\n", encoding="utf-8")
            (root / "empty").mkdir()
            os.symlink("file.txt", root / "link")
            descriptor = os.open(root, helper.directory_flags())
            try:
                first = helper.worktree_layout_snapshot(descriptor)
                second = helper.worktree_layout_snapshot(descriptor)
                self.assertEqual(first, second)
                self.assertEqual(first["count"], 4)
                self.assertEqual(first["root_identity"], list(helper.identity(root.stat())))
                self.assertRegex(first["sha256"], r"\A[0-9a-f]{64}\Z")
                tampered_digest = dict(first)
                tampered_digest["sha256"] = "0" * 64
                with self.assertRaisesRegex(helper.WorktreeError, "changed after preparation"):
                    helper.verify_worktree_layout(descriptor, tampered_digest)

                (root / "added-empty").mkdir()
                with self.assertRaisesRegex(helper.WorktreeError, "changed after preparation"):
                    helper.verify_worktree_layout(descriptor, first)
                (root / "added-empty").rmdir()
                (root / "file.txt").unlink()
                with self.assertRaisesRegex(helper.WorktreeError, "changed after preparation"):
                    helper.verify_worktree_layout(descriptor, first)
                (root / "file.txt").write_text("payload\n", encoding="utf-8")
                (root / "link").unlink()
                (root / "link").write_text("file.txt", encoding="utf-8")
                with self.assertRaisesRegex(helper.WorktreeError, "changed after preparation"):
                    helper.verify_worktree_layout(descriptor, first)
            finally:
                helper.close_descriptors(
                    [descriptor], "worktree-layout snapshot test cleanup"
                )

    def test_worktree_layout_detects_directory_rebind_and_rejects_unsafe_entries(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-layout-rebind-") as temporary:
            parent = Path(temporary)
            root = parent / "worktree"
            root.mkdir()
            (root / ".git").write_text("gitdir: /tmp/example\n", encoding="utf-8")
            (root / "directory").mkdir()
            descriptor = os.open(root, helper.directory_flags())
            try:
                snapshot = helper.worktree_layout_snapshot(descriptor)
                (root / "directory").rename(parent / "held-original-directory")
                (root / "directory").mkdir()
                with self.assertRaisesRegex(helper.WorktreeError, "changed after preparation"):
                    helper.verify_worktree_layout(descriptor, snapshot)
            finally:
                helper.close_descriptors(
                    [descriptor], "worktree-layout rebind test cleanup"
                )

        for kind in ("nested-git", "fifo"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory(
                prefix="leview-layout-unsafe-"
            ) as temporary:
                root = Path(temporary)
                (root / ".git").write_text("gitdir: /tmp/example\n", encoding="utf-8")
                if kind == "nested-git":
                    (root / "tracked").mkdir()
                    (root / "tracked" / ".git").write_text(
                        "gitdir: /tmp/nested\n", encoding="utf-8"
                    )
                    error = "nested or unsafe .git"
                else:
                    os.mkfifo(root / "pipe", mode=0o600)
                    error = "special filesystem entry"
                descriptor = os.open(root, helper.directory_flags())
                try:
                    with self.assertRaisesRegex(helper.WorktreeError, error):
                        helper.worktree_layout_snapshot(descriptor)
                finally:
                    helper.close_descriptors(
                        [descriptor], "unsafe worktree-layout test cleanup"
                    )

    def test_worktree_layout_enforces_global_entry_and_depth_bounds(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-layout-bounds-") as temporary:
            root = Path(temporary)
            (root / ".git").write_text("gitdir: /tmp/example\n", encoding="utf-8")
            (root / "extra").write_text("entry\n", encoding="utf-8")
            descriptor = os.open(root, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper, "WORKTREE_LAYOUT_MAX_ENTRIES", 1),
                    self.assertRaisesRegex(helper.WorktreeError, "unexpectedly large"),
                ):
                    helper.worktree_layout_snapshot(descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "worktree-layout entry-bound test cleanup"
                )

        with tempfile.TemporaryDirectory(prefix="leview-layout-depth-") as temporary:
            root = Path(temporary)
            (root / ".git").write_text("gitdir: /tmp/example\n", encoding="utf-8")
            (root / "directory").mkdir()
            descriptor = os.open(root, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper, "WORKTREE_LAYOUT_MAX_DEPTH", 0),
                    self.assertRaisesRegex(helper.WorktreeError, "unexpectedly deep"),
                ):
                    helper.worktree_layout_snapshot(descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "worktree-layout depth-bound test cleanup"
                )

    def test_cleanup_checks_opened_directory_identity_before_recursing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-cleanup-race-") as temporary:
            root = Path(temporary)
            victim = root / "victim"
            victim.mkdir()
            (victim / "original.txt").write_text("original\n", encoding="utf-8")
            directory_open_flags = helper.directory_flags()
            descriptor = os.open(root, directory_open_flags)
            real_open = helper.os.open
            replaced = False

            def replace_before_open(
                path: object,
                flags: int,
                mode: int = 0o777,
                *,
                dir_fd: int | None = None,
            ) -> int:
                nonlocal replaced
                if path in {"victim", b"victim"} and dir_fd == descriptor and not replaced:
                    replaced = True
                    os.rename("victim", "original", src_dir_fd=descriptor, dst_dir_fd=descriptor)
                    os.mkdir("victim", mode=0o700, dir_fd=descriptor)
                    replacement = real_open(
                        "victim", helper.directory_flags(), dir_fd=descriptor
                    )
                    try:
                        protected = real_open(
                            "protected.txt",
                            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                            0o600,
                            dir_fd=replacement,
                        )
                        helper.close_descriptors(
                            [protected], "cleanup-race protected file setup"
                        )
                    finally:
                        helper.close_descriptors(
                            [replacement], "cleanup-race replacement setup"
                        )
                return real_open(path, flags, mode, dir_fd=dir_fd)

            try:
                with (
                    mock.patch.object(
                        helper,
                        "directory_flags",
                        return_value=directory_open_flags,
                    ),
                    mock.patch.object(helper.os, "open", side_effect=replace_before_open),
                    self.assertRaisesRegex(helper.WorktreeError, "changed during cleanup"),
                ):
                    helper.remove_tree_contents(descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "cleanup-race root descriptor cleanup"
                )
            self.assertTrue((root / "victim" / "protected.txt").is_file())

    def test_cleanup_iteratively_removes_more_than_one_thousand_levels(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-cleanup-deep-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            current = root
            for _index in range(1_100):
                current /= "d"
                current.mkdir()
            (current / "leaf").write_text("payload\n", encoding="utf-8")
            script = "\n".join(
                (
                    "import os",
                    "import resource",
                    "import sys",
                    "sys.path.insert(0, sys.argv[1])",
                    "import github_pr_worktree as helper",
                    "soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)",
                    "limit = min(32, hard if hard != resource.RLIM_INFINITY else 32)",
                    "assert limit >= 8",
                    "resource.setrlimit(resource.RLIMIT_NOFILE, (limit, hard))",
                    "descriptor = os.open(os.fsencode(sys.argv[2]), helper.directory_flags())",
                    "try:",
                    "    helper.remove_tree_contents(descriptor)",
                    "finally:",
                    "    helper.close_descriptors([descriptor], 'deep cleanup subprocess')",
                )
            )
            environment = dict(os.environ)
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    script,
                    str(Path(helper.__file__).parent),
                    str(root),
                ],
                check=True,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60,
            )
            self.assertEqual(list(root.iterdir()), [])

    def test_cleanup_runner_attempts_every_action_and_preserves_primary_failure(self) -> None:
        events: list[str] = []

        def cleanup_failure() -> None:
            events.append("failed cleanup")
            raise OSError("cleanup failure")

        def cleanup_success() -> None:
            events.append("successful cleanup")

        with self.assertRaisesRegex(ValueError, "primary failure"):
            try:
                raise ValueError("primary failure")
            finally:
                helper.run_cleanup_actions(
                    (cleanup_failure, cleanup_success), "fault-injected cleanup"
                )
        self.assertEqual(events, ["failed cleanup", "successful cleanup"])

        events.clear()
        with self.assertRaisesRegex(OSError, "cleanup failure"):
            helper.run_cleanup_actions(
                (cleanup_failure, cleanup_success), "fault-injected cleanup"
            )
        self.assertEqual(events, ["failed cleanup", "successful cleanup"])

    def test_descriptor_cleanup_continues_after_one_close_failure(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-close-test-") as temporary:
            failed = os.open(temporary, helper.directory_flags())
            survivor = os.open(temporary, helper.directory_flags())
            os.close(failed)
            with self.assertRaises(OSError):
                helper.close_descriptors(
                    (failed, survivor), "fault-injected descriptor cleanup"
                )
            with self.assertRaises(OSError):
                os.fstat(survivor)

    def test_public_cli_accepts_only_the_fixed_coordinate_shapes(self) -> None:
        parser = helper.parser()
        prepare = parser.parse_args(
            [
                "prepare-github-pr",
                "--root",
                "/repo",
                "--slug",
                "pr7",
                "--pr",
                "https://github.com/acme/widgets/pull/7",
            ]
        )
        self.assertEqual(prepare.command, "prepare-github-pr")
        status = parser.parse_args(
            ["worktree-status", "--worktree", "/tmp/run/worktree"]
        )
        self.assertEqual(status.command, "worktree-status")
        cleanup = parser.parse_args(
            ["cleanup-github-pr", "--worktree", "/tmp/run/worktree"]
        )
        self.assertEqual(cleanup.command, "cleanup-github-pr")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(
                    [
                        "worktree-status",
                        "--worktree",
                        "/tmp/run/worktree",
                        "--root",
                        "/repo",
                    ]
                )
        help_output = io.StringIO()
        with redirect_stdout(help_output), self.assertRaises(SystemExit):
            parser.parse_args(["prepare-github-pr", "--help"])
        self.assertIn(
            "canonical concrete non-root absolute repository path",
            help_output.getvalue(),
        )

    def test_provider_interrupt_scrubs_credential_bearing_traceback_frames(self) -> None:
        secret = "github_pat_fault_injection_secret"
        interrupt = KeyboardInterrupt("injected provider interruption")
        observed: helper.WorktreeError | None = None
        with (
            mock.patch.dict(os.environ, {"GH_TOKEN": secret}, clear=False),
            mock.patch.object(
                leview,
                "fetch_github_pull_metadata",
                side_effect=interrupt,
            ),
        ):
            try:
                helper.provider_metadata(
                    "https://github.com/acme/widgets/pull/7",
                    "acme",
                    "widgets",
                    7,
                )
            except helper.WorktreeError as error:
                observed = error
        self.assertIsNotNone(observed)
        assert observed is not None
        self.assertEqual(str(observed), "GitHub provider verification was interrupted")
        self.assertIsNone(observed.__cause__)
        self.assertIsNone(interrupt.__traceback__)
        traceback_cursor = observed.__traceback__
        while traceback_cursor is not None:
            filename = Path(traceback_cursor.tb_frame.f_code.co_filename).name
            if filename in {"github_pr_worktree.py", "leview.py"}:
                self.assertNotIn(secret, repr(traceback_cursor.tb_frame.f_locals))
            traceback_cursor = traceback_cursor.tb_next

    def test_provider_uses_only_compiled_ca_file_despite_environment_overrides(self) -> None:
        paths = helper.ssl.get_default_verify_paths()
        expected_cafile = (
            paths.openssl_cafile
            if paths.openssl_cafile and os.path.isfile(paths.openssl_cafile)
            else None
        )
        fake_context = mock.Mock()
        raw_metadata = {
            "base": {
                "repo": {"full_name": "acme/widgets"},
                "ref": "main",
                "sha": "1" * 40,
            },
            "head": {"sha": "2" * 40},
            "number": 7,
            "html_url": "https://github.com/acme/widgets/pull/7",
            "changed_files": 1,
            "additions": 2,
            "deletions": 3,
        }
        with (
            mock.patch.dict(
                os.environ,
                {
                    "SSL_CERT_FILE": "/tmp/attacker-ca.pem",
                    "SSL_CERT_DIR": "/tmp/attacker-ca-directory",
                },
                clear=False,
            ),
            mock.patch.object(
                leview,
                "trusted_system_path",
                return_value=expected_cafile,
            ),
            mock.patch.object(
                leview,
                "trusted_system_directory",
                side_effect=AssertionError("compiled CA directory must not be trusted"),
            ) as trust_directory,
            mock.patch.object(helper.ssl, "SSLContext", return_value=fake_context),
            mock.patch.object(leview, "build_opener", return_value=object()),
            mock.patch.object(
                helper,
                "_fetch_provider_metadata_result",
                return_value=(raw_metadata, None),
            ),
        ):
            result = helper.provider_metadata(
                "https://github.com/acme/widgets/pull/7",
                "acme",
                "widgets",
                7,
            )
        self.assertEqual(result["head_sha"], "2" * 40)
        fake_context.load_verify_locations.assert_called_once_with(
            cafile=expected_cafile,
            capath=None,
        )
        trust_directory.assert_not_called()

    def test_provider_rejects_relative_and_user_controlled_ca_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-provider-ca-") as temporary:
            root = Path(temporary)
            controlled_cafile = root / "ca.pem"
            controlled_cafile.write_text("fixture", encoding="ascii")
            controlled_cafile.chmod(0o444)
            cases = (
                ("relative-ca.pem", "relative CA file"),
                (str(controlled_cafile), "current-owned read-only CA file"),
            )
            for cafile, label in cases:
                defaults = type(
                    "Defaults",
                    (),
                    {"openssl_cafile": cafile, "openssl_capath": None},
                )()
                with (
                    self.subTest(label=label),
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
                    mock.patch.object(
                        helper,
                        "_fetch_provider_metadata_result",
                        side_effect=AssertionError("unsafe CA path reached provider fetch"),
                    ) as fetch,
                    self.assertRaisesRegex(
                        helper.WorktreeError,
                        "GitHub provider verification transport failed",
                    ),
                ):
                    helper.provider_metadata(
                        "https://github.com/acme/widgets/pull/7",
                        "acme",
                        "widgets",
                        7,
                    )
                build.assert_not_called()
                fetch.assert_not_called()

    def test_provider_semantic_failure_does_not_retain_full_metadata(self) -> None:
        sentinel = "private-provider-payload-sentinel"
        raw_metadata = {
            "base": {
                "repo": {"full_name": "acme/widgets"},
                "ref": "main",
                "sha": "1" * 40,
            },
            "head": {"sha": "2" * 40},
            "number": 7,
            "html_url": "https://github.com/acme/widgets/pull/999",
            "changed_files": 1,
            "additions": 2,
            "deletions": 3,
            "body": sentinel,
            "user": {"private_sentinel": sentinel},
        }
        fake_context = mock.Mock()
        observed: helper.WorktreeError | None = None
        with (
            mock.patch.object(helper.ssl, "SSLContext", return_value=fake_context),
            mock.patch.object(leview, "build_opener", return_value=object()),
            mock.patch.object(
                helper,
                "_fetch_provider_metadata_result",
                return_value=(raw_metadata, None),
            ),
        ):
            try:
                helper.provider_metadata(
                    "https://github.com/acme/widgets/pull/7",
                    "acme",
                    "widgets",
                    7,
                )
            except helper.WorktreeError as error:
                observed = error
        self.assertIsNotNone(observed)
        assert observed is not None
        self.assertEqual(
            str(observed),
            "GitHub provider response does not match the requested PR",
        )
        traceback_cursor = observed.__traceback__
        while traceback_cursor is not None:
            filename = Path(traceback_cursor.tb_frame.f_code.co_filename).name
            if filename in {"github_pr_worktree.py", "leview.py"}:
                self.assertNotIn(sentinel, repr(traceback_cursor.tb_frame.f_locals))
            traceback_cursor = traceback_cursor.tb_next

    def test_run_git_bounds_stdout_and_reaps_timeout_processes(self) -> None:
        self.assertEqual(helper.MAX_GIT_OUTPUT_BYTES, 1024 * 1024)
        with tempfile.TemporaryDirectory(prefix="leview-run-git-") as temporary:
            root = Path(temporary)
            home = root / "home"
            hooks = root / "hooks"
            home.mkdir()
            hooks.mkdir()
            real_popen = helper.subprocess.Popen
            runtime = helper.trusted_git_runtime()
            processes: list[subprocess.Popen[bytes]] = []

            def recording_popen(*arguments: object, **keywords: object) -> subprocess.Popen[bytes]:
                process = real_popen(*arguments, **keywords)  # type: ignore[arg-type]
                processes.append(process)
                return process

            excessive_script = "import os; os.write(1, b'x' * 4096)"
            with (
                mock.patch.object(
                    helper,
                    "fixed_git_prefix",
                    return_value=[sys.executable, "-c", excessive_script],
                ),
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(helper, "MAX_GIT_OUTPUT_BYTES", 128),
                mock.patch.object(
                    helper.subprocess, "Popen", side_effect=recording_popen
                ),
                self.assertRaisesRegex(helper.WorktreeError, "excessive output"),
            ):
                helper.run_git(
                    [],
                    home=home,
                    hooks=hooks,
                    timeout=5,
                    capture_stdout=True,
                    context="fault-injected output",
                )
            self.assertIsNotNone(processes[-1].poll())

            with (
                mock.patch.object(
                    helper,
                    "fixed_git_prefix",
                    return_value=[sys.executable, "-c", excessive_script],
                ),
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(helper, "MAX_GIT_OUTPUT_BYTES", 128),
                mock.patch.object(
                    helper.subprocess, "Popen", side_effect=recording_popen
                ),
            ):
                output = helper.run_git(
                    [],
                    home=home,
                    hooks=hooks,
                    timeout=5,
                    capture_stdout=True,
                    max_output_bytes=8192,
                    context="fault-injected custom output bound",
                )
            self.assertEqual(output, b"x" * 4096)
            self.assertIsNotNone(processes[-1].poll())

            timeout_script = "import time; time.sleep(30)"
            with (
                mock.patch.object(
                    helper,
                    "fixed_git_prefix",
                    return_value=[sys.executable, "-c", timeout_script],
                ),
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(
                    helper.subprocess, "Popen", side_effect=recording_popen
                ),
                self.assertRaisesRegex(helper.WorktreeError, "timed out"),
            ):
                helper.run_git(
                    [],
                    home=home,
                    hooks=hooks,
                    timeout=0.05,
                    capture_stdout=True,
                    context="fault-injected timeout",
                )
            self.assertIsNotNone(processes[-1].poll())

            with (
                mock.patch.object(
                    helper,
                    "fixed_git_prefix",
                    return_value=[sys.executable, "-c", "raise SystemExit(7)"],
                ),
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(helper.os, "killpg") as killpg,
                self.assertRaisesRegex(helper.WorktreeError, "failed"),
            ):
                helper.run_git(
                    [],
                    home=home,
                    hooks=hooks,
                    timeout=5,
                    context="already-reaped nonzero process",
                )
            killpg.assert_not_called()

    def test_run_git_cleanup_faults_do_not_mask_and_all_resources_close(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-run-git-cleanup-") as temporary:
            root = Path(temporary)
            home = root / "home"
            hooks = root / "hooks"
            home.mkdir()
            hooks.mkdir()
            real_popen = helper.subprocess.Popen
            runtime = helper.trusted_git_runtime()
            real_selector = helper.selectors.DefaultSelector
            real_killpg = helper.os.killpg
            inner_processes: list[subprocess.Popen[bytes]] = []
            events: list[str] = []

            class StreamProxy:
                def __init__(self, stream: object) -> None:
                    self.stream = stream

                def fileno(self) -> int:
                    return self.stream.fileno()  # type: ignore[union-attr]

                def close(self) -> None:
                    events.append("stdout closed")
                    self.stream.close()  # type: ignore[union-attr]

            class ProcessProxy:
                def __init__(self, process: subprocess.Popen[bytes]) -> None:
                    self.process = process
                    self.pid = process.pid
                    assert process.stdout is not None
                    self.stdout = StreamProxy(process.stdout)
                    self.wait_calls = 0

                @property
                def returncode(self) -> int | None:
                    return self.process.returncode

                def wait(self, timeout: float | None = None) -> int:
                    self.wait_calls += 1
                    if self.wait_calls == 1:
                        events.append("wait fault")
                        raise KeyboardInterrupt("injected cleanup wait failure")
                    return self.process.wait(timeout=timeout)

            class SelectorProxy:
                def __init__(self) -> None:
                    self.selector = real_selector()

                def register(self, *arguments: object) -> object:
                    return self.selector.register(*arguments)  # type: ignore[arg-type]

                def unregister(self, *arguments: object) -> object:
                    return self.selector.unregister(*arguments)  # type: ignore[arg-type]

                def select(self, *arguments: object) -> object:
                    return self.selector.select(*arguments)  # type: ignore[arg-type]

                def close(self) -> None:
                    events.append("selector closed")
                    self.selector.close()
                    raise OSError("injected selector close failure")

            def proxy_popen(*arguments: object, **keywords: object) -> ProcessProxy:
                process = real_popen(*arguments, **keywords)  # type: ignore[arg-type]
                inner_processes.append(process)
                return ProcessProxy(process)

            def faulting_killpg(pid: int, sent_signal: int) -> None:
                if sent_signal == helper.signal.SIGTERM:
                    events.append("terminate fault")
                    raise KeyboardInterrupt("injected cleanup terminate failure")
                events.append("killed")
                real_killpg(pid, sent_signal)

            script = "import os,time; os.write(1,b'x'*4096); time.sleep(30)"
            observed: helper.WorktreeError | None = None
            with (
                mock.patch.object(
                    helper,
                    "fixed_git_prefix",
                    return_value=[sys.executable, "-c", script],
                ),
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(helper, "MAX_GIT_OUTPUT_BYTES", 128),
                mock.patch.object(helper.subprocess, "Popen", side_effect=proxy_popen),
                mock.patch.object(
                    helper.selectors, "DefaultSelector", side_effect=SelectorProxy
                ),
                mock.patch.object(helper.os, "killpg", side_effect=faulting_killpg),
            ):
                try:
                    helper.run_git(
                        [],
                        home=home,
                        hooks=hooks,
                        timeout=5,
                        capture_stdout=True,
                        context="fault-injected cleanup",
                    )
                except helper.WorktreeError as error:
                    observed = error
            self.assertIsNotNone(observed)
            assert observed is not None
            self.assertEqual(str(observed), "fault-injected cleanup produced excessive output")
            self.assertIsNotNone(inner_processes[-1].poll())
            self.assertEqual(
                events,
                [
                    "terminate fault",
                    "killed",
                    "wait fault",
                    "selector closed",
                    "stdout closed",
                ],
            )

    def test_run_git_kills_term_ignoring_descendant_before_reaping_leader(self) -> None:
        read_descriptor, write_descriptor = os.pipe()
        os.write(write_descriptor, b"too-large")
        os.close(write_descriptor)
        runtime = helper.GitRuntime(
            "/trusted/bin/git",
            "/trusted/libexec/git-core",
            "/trusted/libexec/git-core/git-remote-https",
        )

        class FakeProcess:
            def __init__(self) -> None:
                self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                self.returncode = None
                self.pid = 575757
                self.leader_exited = False
                self.descendant_alive = True
                self.waits: list[float | None] = []

            def wait(self, timeout=None):
                self.waits.append(timeout)
                if self.descendant_alive:
                    raise AssertionError("descendant survived until leader reap")
                self.returncode = -9
                return self.returncode

        process = FakeProcess()
        signals: list[int] = []

        def interposed_killpg(pid: int, requested_signal: int) -> None:
            self.assertEqual(pid, process.pid)
            signals.append(requested_signal)
            if requested_signal == helper.signal.SIGTERM:
                process.leader_exited = True
                return
            self.assertTrue(process.leader_exited)
            process.descendant_alive = False

        with tempfile.TemporaryDirectory(prefix="leview-descendant-cleanup-") as temporary:
            root = Path(temporary)
            home = root / "home"
            hooks = root / "hooks"
            home.mkdir()
            hooks.mkdir()
            with (
                mock.patch.object(helper, "trusted_git_runtime", return_value=runtime),
                mock.patch.object(helper.subprocess, "Popen", return_value=process),
                mock.patch.object(helper.os, "killpg", side_effect=interposed_killpg),
                mock.patch.object(helper, "MAX_GIT_OUTPUT_BYTES", 1),
                self.assertRaisesRegex(helper.WorktreeError, "excessive output"),
            ):
                helper.run_git(
                    [],
                    home=home,
                    hooks=hooks,
                    timeout=10,
                    capture_stdout=True,
                    context="TERM-ignoring descendant",
                )
        self.assertEqual(signals, [helper.signal.SIGTERM, helper.signal.SIGKILL])
        self.assertEqual(process.waits, [1])
        self.assertFalse(process.descendant_alive)
        self.assertTrue(process.stdout.closed)

    def test_run_git_retries_baseexception_reap_and_preserves_primary_failure(self) -> None:
        class WaitAbort(BaseException):
            pass

        runtime = helper.GitRuntime(
            "/trusted/bin/git",
            "/trusted/libexec/git-core",
            "/trusted/libexec/git-core/git-remote-https",
        )
        for wait_error in (WaitAbort("wait interrupted"), KeyboardInterrupt()):
            with self.subTest(wait_error=type(wait_error).__name__):
                read_descriptor, write_descriptor = os.pipe()
                os.write(write_descriptor, b"too-large")
                os.close(write_descriptor)

                class FakeProcess:
                    def __init__(self) -> None:
                        self.stdout = os.fdopen(read_descriptor, "rb", buffering=0)
                        self.returncode = None
                        self.pid = 585858
                        self.waits: list[float | None] = []

                    def wait(self, timeout=None):
                        self.waits.append(timeout)
                        if len(self.waits) == 1:
                            raise wait_error
                        self.returncode = -9
                        return self.returncode

                    def poll(self):
                        raise AssertionError("successful retry must not poll")

                process = FakeProcess()
                with tempfile.TemporaryDirectory(
                    prefix="leview-reap-retry-"
                ) as temporary:
                    root = Path(temporary)
                    home = root / "home"
                    hooks = root / "hooks"
                    home.mkdir()
                    hooks.mkdir()
                    with (
                        mock.patch.object(
                            helper,
                            "trusted_git_runtime",
                            return_value=runtime,
                        ),
                        mock.patch.object(
                            helper.subprocess,
                            "Popen",
                            return_value=process,
                        ),
                        mock.patch.object(helper.os, "killpg") as killpg,
                        mock.patch.object(helper, "MAX_GIT_OUTPUT_BYTES", 1),
                        self.assertRaisesRegex(
                            helper.WorktreeError,
                            "excessive output",
                        ) as caught,
                    ):
                        helper.run_git(
                            [],
                            home=home,
                            hooks=hooks,
                            timeout=10,
                            capture_stdout=True,
                            context="reap retry",
                        )
                self.assertEqual(
                    killpg.call_args_list,
                    [
                        mock.call(process.pid, helper.signal.SIGTERM),
                        mock.call(process.pid, helper.signal.SIGKILL),
                    ],
                )
                self.assertEqual(process.waits, [1, 1])
                self.assertTrue(process.stdout.closed)
                self.assertTrue(
                    any(
                        "Git process termination: 1 cleanup operation" in note
                        for note in getattr(caught.exception, "__notes__", ())
                    )
                )
                wait_error.__traceback__ = None

    def test_open_bound_directory_owns_child_before_faulting_fstat(self) -> None:
        before = len(os.listdir("/proc/self/fd"))
        real_fstat = helper.os.fstat
        calls = 0

        def fault_first_child(descriptor: int) -> os.stat_result:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("injected fstat failure")
            return real_fstat(descriptor)

        with (
            mock.patch.object(helper.os, "fstat", side_effect=fault_first_child),
            self.assertRaisesRegex(OSError, "injected fstat failure"),
        ):
            helper.open_bound_directory(
                Path("/tmp"), "fault-injected bound directory"
            )
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_pull_url_is_exact_github_dot_com_canonical_form(self) -> None:
        self.assertEqual(
            helper.parse_pr("https://github.com/acme/.github/pull/12"),
            ("acme", ".github", 12),
        )
        rejected = (
            "http://github.com/acme/repo/pull/1",
            "https://github.com/acme/repo/pull/1/",
            "https://github.com/acme/repo/pull/01",
            "https://github.com/acme/repo/pull/1?x=y",
            "https://user@github.com/acme/repo/pull/1",
            "https://gitlab.com/acme/repo/pull/1",
            "-c",
        )
        for value in rejected:
            with self.subTest(value=value), self.assertRaises(helper.WorktreeError):
                helper.parse_pr(value)

    def test_git_environment_is_allowlisted_and_contains_no_inherited_controls(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "HTTPS_PROXY": "http://attacker.invalid",
                "SSL_CERT_FILE": "/tmp/fake-ca",
                "GIT_CONFIG_COUNT": "99",
                "GIT_SSH_COMMAND": "bad",
                "SSH_AUTH_SOCK": "/tmp/agent",
                "LD_PRELOAD": "/tmp/inject.so",
            },
            clear=False,
        ):
            environment = helper.git_environment(
                Path("/private/home"),
                "/trusted/git-core",
            )
        self.assertEqual(
            environment,
            {
                "HOME": "/private/home",
                "XDG_CONFIG_HOME": "/private/home",
                "PATH": "/trusted/git-core",
                "LANG": "C",
                "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_ASKPASS": os.devnull,
                "SSH_ASKPASS": os.devnull,
                "GCM_INTERACTIVE": "Never",
                "GIT_PROTOCOL_FROM_USER": "0",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "NO_PROXY": "*",
                "no_proxy": "*",
            },
        )
        for key in (
            "HTTPS_PROXY",
            "SSL_CERT_FILE",
            "GIT_CONFIG_COUNT",
            "GIT_SSH_COMMAND",
            "SSH_AUTH_SOCK",
            "LD_PRELOAD",
        ):
            self.assertNotIn(key, environment)

    def test_git_executable_reuses_whole_chain_trust_and_ignores_parent_path(self) -> None:
        regular = stat.S_IFREG | 0o555
        directory = stat.S_IFDIR | 0o555
        safe_metadata = {
            "/trusted/bin/git": SimpleNamespace(st_mode=regular, st_uid=0),
            "/trusted/bin": SimpleNamespace(st_mode=directory, st_uid=0),
            "/trusted": SimpleNamespace(st_mode=directory, st_uid=0),
            "/": SimpleNamespace(st_mode=directory, st_uid=0),
        }
        cases = (
            (
                {"/trusted": SimpleNamespace(st_mode=stat.S_IFDIR | 0o777, st_uid=0)},
                "writable ancestor",
            ),
            (
                {"/trusted/bin/git": SimpleNamespace(st_mode=regular, st_uid=1000)},
                "current-owned read-only executable",
            ),
            (
                {"/trusted/bin": SimpleNamespace(st_mode=directory, st_uid=1000)},
                "current-owned read-only directory",
            ),
        )
        for changes, label in cases:
            metadata = dict(safe_metadata)
            metadata.update(changes)

            def fake_stat(path, **_kwargs):
                return metadata[str(path)]

            def fake_access(_path, requested_mode, **_kwargs):
                return requested_mode == os.X_OK

            with (
                self.subTest(label=label),
                mock.patch.object(leview.os, "geteuid", return_value=1000),
                mock.patch.object(leview.shutil, "which", return_value="/trusted/bin/git"),
                mock.patch.object(leview.os.path, "realpath", side_effect=lambda value: value),
                mock.patch.object(leview.os, "stat", side_effect=fake_stat),
                mock.patch.object(leview.os, "access", side_effect=fake_access),
                self.assertRaisesRegex(helper.WorktreeError, "owned or writable"),
            ):
                helper.git_executable()

        with tempfile.TemporaryDirectory(prefix="leview-path-shadow-") as temporary:
            fake_git = Path(temporary) / "git"
            fake_git.write_text("#!/bin/sh\nexit 99\n", encoding="ascii")
            fake_git.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": temporary}, clear=False):
                resolved = helper.git_executable()
            self.assertNotEqual(Path(resolved), fake_git)

    def test_trusted_git_runtime_probe_is_bounded_scrubbed_and_path_independent(self) -> None:
        real_popen = helper.subprocess.Popen
        with tempfile.TemporaryDirectory(prefix="leview-runtime-shadow-") as temporary:
            fake_git = Path(temporary) / "git"
            fake_git.write_text("#!/bin/sh\nexit 99\n", encoding="ascii")
            fake_git.chmod(0o755)
            with (
                mock.patch.dict(os.environ, {"PATH": temporary}, clear=False),
                mock.patch.object(
                    helper.subprocess,
                    "Popen",
                    wraps=real_popen,
                ) as popen,
            ):
                runtime = helper.trusted_git_runtime()
        self.assertNotEqual(Path(runtime.executable), fake_git)
        self.assertTrue(os.path.isabs(runtime.executable))
        self.assertTrue(os.path.isabs(runtime.exec_path))
        self.assertTrue(os.path.isabs(runtime.remote_https))
        command, = popen.call_args.args
        self.assertEqual(command, [runtime.executable, "--exec-path"])
        self.assertEqual(
            popen.call_args.kwargs["env"],
            helper.git_exec_path_probe_environment(),
        )
        self.assertNotIn("PATH", popen.call_args.kwargs["env"])
        self.assertNotIn("HOME", popen.call_args.kwargs["env"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_traced_implicit_git_helpers_remain_required(self) -> None:
        self.assertTrue(
            {
                "git-commit-graph",
                "git-multi-pack-index",
                "git-rev-list",
                "git-ls-tree",
            }.issubset(helper.TRUSTED_GIT_RUNTIME_PROGRAMS)
        )

    def test_git_runtime_tree_snapshot_covers_full_path_and_mergetools(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-runtime-tree-") as temporary:
            exec_path = Path(temporary) / "git-core"
            exec_path.mkdir()
            for name in ("git-command", "unprefixed-path-tool"):
                (exec_path / name).write_text("fixture\n", encoding="ascii")
            mergetools = exec_path / "mergetools"
            mergetools.mkdir()
            (mergetools / "vimdiff").write_text("fixture\n", encoding="ascii")
            descriptor = os.open(exec_path, helper.directory_flags())
            try:
                with (
                    mock.patch.object(
                        leview,
                        "trusted_system_path",
                        side_effect=lambda value, *_args, **_kwargs: os.path.realpath(value),
                    ) as trust_leaf,
                    mock.patch.object(
                        leview,
                        "trusted_system_directory",
                        side_effect=lambda value, *_args, **_kwargs: value,
                    ) as trust_directory,
                ):
                    snapshot = helper.git_runtime_tree_snapshot(
                        str(exec_path), descriptor
                    )
            finally:
                helper.close_descriptors(
                    [descriptor], "runtime-tree completeness test cleanup"
                )
        self.assertEqual(
            set(snapshot),
            {
                "git-command",
                "unprefixed-path-tool",
                "mergetools",
                "mergetools/vimdiff",
            },
        )
        validated_leaves = {
            str(Path(call.args[0]).relative_to(exec_path))
            for call in trust_leaf.call_args_list
        }
        self.assertEqual(
            validated_leaves,
            {"git-command", "unprefixed-path-tool", "mergetools/vimdiff"},
        )
        trust_directory.assert_called_once()
        self.assertEqual(
            helper.git_environment(Path("/private/home"), str(exec_path))["PATH"],
            str(exec_path),
        )

    def test_git_runtime_tree_rejects_unchecked_current_owned_and_special_leaves(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-runtime-unsafe-leaf-") as temporary:
            exec_path = Path(temporary) / "git-core"
            exec_path.mkdir()
            current_owned = exec_path / "000-current-owned"
            current_owned.write_text("fixture\n", encoding="ascii")
            current_owned.chmod(0o444)
            descriptor = os.open(exec_path, helper.directory_flags())
            try:
                with self.assertRaisesRegex(
                    helper.WorktreeError, "tree leaf is not trusted"
                ):
                    helper.git_runtime_tree_snapshot(str(exec_path), descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "current-owned runtime-leaf test cleanup"
                )

        with tempfile.TemporaryDirectory(prefix="leview-runtime-special-") as temporary:
            exec_path = Path(temporary) / "git-core"
            exec_path.mkdir()
            os.mkfifo(exec_path / "special")
            descriptor = os.open(exec_path, helper.directory_flags())
            try:
                with self.assertRaisesRegex(helper.WorktreeError, "special entry"):
                    helper.git_runtime_tree_snapshot(str(exec_path), descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "special runtime-leaf test cleanup"
                )

    def test_git_runtime_tree_rejects_indirect_symlink_chains(self) -> None:
        with tempfile.TemporaryDirectory(prefix="leview-runtime-link-chain-") as temporary:
            exec_path = Path(temporary) / "git-core"
            exec_path.mkdir()
            target = exec_path / "target"
            target.write_text("fixture\n", encoding="ascii")
            (exec_path / "intermediate").symlink_to("target")
            (exec_path / "exposed").symlink_to("intermediate")
            descriptor = os.open(exec_path, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper.os, "geteuid", return_value=-1),
                    self.assertRaisesRegex(
                        helper.WorktreeError, "resolve directly to its canonical target"
                    ),
                ):
                    helper.git_runtime_tree_snapshot(str(exec_path), descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "runtime-link-chain test cleanup"
                )

    def test_git_runtime_tree_rejects_entry_addition_and_swap_between_snapshots(self) -> None:
        for mutation in ("add", "swap"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory(
                prefix=f"leview-runtime-{mutation}-"
            ) as temporary:
                root = Path(temporary)
                exec_path = root / "git-core"
                write_synthetic_git_runtime(exec_path)
                replacement = root / "replacement"
                replacement.write_text("replacement\n", encoding="ascii")
                replacement.chmod(0o555)
                real_snapshot = helper.git_runtime_tree_snapshot
                snapshots = 0

                def mutate_after_first_snapshot(path: str, descriptor: int):
                    nonlocal snapshots
                    result = real_snapshot(path, descriptor)
                    snapshots += 1
                    if snapshots == 1:
                        if mutation == "add":
                            added = exec_path / "unprefixed-added-command"
                            added.write_text("added\n", encoding="ascii")
                            added.chmod(0o555)
                        else:
                            os.replace(
                                replacement,
                                exec_path / helper.TRUSTED_GIT_RUNTIME_PROGRAMS[0],
                            )
                    return result

                with (
                    mock.patch.object(helper, "git_executable", return_value="/trusted/git"),
                    mock.patch.object(
                        helper,
                        "probe_git_exec_path",
                        return_value=str(exec_path),
                    ),
                    mock.patch.object(
                        leview,
                        "trusted_system_directory",
                        side_effect=lambda value, *_args, **_kwargs: value,
                    ),
                    mock.patch.object(
                        leview,
                        "trusted_system_executable",
                        side_effect=lambda value, *_args, **_kwargs: os.path.realpath(value),
                    ),
                    mock.patch.object(
                        leview,
                        "trusted_system_path",
                        side_effect=lambda value, *_args, **_kwargs: os.path.realpath(value),
                    ),
                    mock.patch.object(
                        helper,
                        "git_runtime_tree_snapshot",
                        side_effect=mutate_after_first_snapshot,
                    ),
                    self.assertRaisesRegex(helper.WorktreeError, "changed during validation"),
                ):
                    helper.trusted_git_runtime()
                self.assertEqual(snapshots, 2)

    def test_git_runtime_tree_enumeration_is_bounded(self) -> None:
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
                if consumed > helper.MAX_GIT_RUNTIME_ENTRIES + 1:
                    raise AssertionError("runtime enumeration exceeded its hard ceiling")
                return SimpleNamespace(name=f"entry-{consumed:05d}")

        with tempfile.TemporaryDirectory(prefix="leview-runtime-bound-") as temporary:
            exec_path = Path(temporary) / "git-core"
            exec_path.mkdir()
            descriptor = os.open(exec_path, helper.directory_flags())
            try:
                with (
                    mock.patch.object(helper.os, "scandir", return_value=BoundedProbe()),
                    self.assertRaisesRegex(helper.WorktreeError, "entry safety limit"),
                ):
                    helper.git_runtime_tree_snapshot(str(exec_path), descriptor)
            finally:
                helper.close_descriptors(
                    [descriptor], "bounded runtime-tree test cleanup"
                )
        self.assertEqual(consumed, helper.MAX_GIT_RUNTIME_ENTRIES + 1)
        self.assertTrue(exited)

    def test_git_exec_path_probe_bounds_output_timeout_and_reaps(self) -> None:
        real_popen = helper.subprocess.Popen
        processes: list[subprocess.Popen[bytes]] = []

        def recording_popen(*arguments, **keywords):
            process = real_popen(*arguments, **keywords)
            processes.append(process)
            return process

        with tempfile.TemporaryDirectory(prefix="leview-exec-probe-") as temporary:
            root = Path(temporary)
            excessive = root / "excessive"
            excessive.write_text(
                "#!/bin/sh\ni=0\nwhile [ \"$i\" -lt 5000 ]; do "
                "printf x; i=$((i + 1)); done\n",
                encoding="ascii",
            )
            excessive.chmod(0o755)
            with (
                mock.patch.object(
                    helper.subprocess,
                    "Popen",
                    side_effect=recording_popen,
                ),
                self.assertRaisesRegex(helper.WorktreeError, "excessive output"),
            ):
                helper.probe_git_exec_path(str(excessive))
            self.assertIsNotNone(processes[-1].poll())

            timeout = root / "timeout"
            timeout.write_text("#!/bin/sh\nwhile :; do :; done\n", encoding="ascii")
            timeout.chmod(0o755)
            with (
                mock.patch.object(
                    helper.subprocess,
                    "Popen",
                    side_effect=recording_popen,
                ),
                mock.patch.object(helper, "GIT_EXEC_PATH_TIMEOUT_SECONDS", 0.05),
                self.assertRaisesRegex(helper.WorktreeError, "timed out"),
            ):
                helper.probe_git_exec_path(str(timeout))
            self.assertIsNotNone(processes[-1].poll())

    def test_untrusted_git_runtime_fails_before_fetch_process_creation(self) -> None:
        executable = helper.git_executable()
        with tempfile.TemporaryDirectory(prefix="leview-unsafe-runtime-") as temporary:
            root = Path(temporary)
            home = root / "home"
            hooks = root / "hooks"
            home.mkdir()
            hooks.mkdir()
            exec_path = root / "git-core"
            exec_path.mkdir()
            remote = exec_path / "git-remote-https"
            remote.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
            remote.chmod(0o555)

            cases = (
                ("relative/git-core", "relative execution path"),
                ("/", "root execution path"),
                (str(exec_path), "current-owned read-only execution path"),
            )
            for reported, label in cases:
                exec_path.chmod(0o555)
                with (
                    self.subTest(label=label),
                    mock.patch.object(
                        helper,
                        "probe_git_exec_path",
                        return_value=reported,
                    ),
                    mock.patch.object(helper.subprocess, "Popen") as popen,
                    self.assertRaises(helper.WorktreeError),
                ):
                    helper.run_git(
                        ["fetch", "https://github.com/acme/widgets.git"],
                        home=home,
                        hooks=hooks,
                        timeout=1,
                        context="untrusted runtime fetch",
                    )
                popen.assert_not_called()

            exec_path.chmod(0o777)
            with (
                mock.patch.object(
                    helper,
                    "probe_git_exec_path",
                    return_value=str(exec_path),
                ),
                mock.patch.object(helper.subprocess, "Popen") as popen,
                self.assertRaisesRegex(helper.WorktreeError, "execution directory"),
            ):
                helper.run_git(
                    ["fetch", "https://github.com/acme/widgets.git"],
                    home=home,
                    hooks=hooks,
                    timeout=1,
                    context="writable runtime fetch",
                )
            popen.assert_not_called()

            exec_path.chmod(0o555)
            with (
                mock.patch.object(
                    helper,
                    "probe_git_exec_path",
                    return_value=str(exec_path),
                ),
                mock.patch.object(
                    leview,
                    "trusted_system_directory",
                    return_value=str(exec_path),
                ),
                mock.patch.object(helper.subprocess, "Popen") as popen,
                self.assertRaisesRegex(helper.WorktreeError, "transport helper"),
            ):
                helper.run_git(
                    ["fetch", "https://github.com/acme/widgets.git"],
                    home=home,
                    hooks=hooks,
                    timeout=1,
                    context="unsafe helper fetch",
                )
            popen.assert_not_called()
            self.assertTrue(os.path.isabs(executable))

    def test_run_git_pins_validated_runtime_and_exact_environment(self) -> None:
        runtime = helper.GitRuntime(
            "/trusted/bin/git",
            "/trusted/libexec/git-core",
            "/trusted/libexec/git-core/git-remote-https",
        )

        class FakeProcess:
            stdout = None
            returncode = None
            pid = 565656

            def wait(self, timeout=None):
                self.returncode = 0
                return 0

        with tempfile.TemporaryDirectory(prefix="leview-pinned-runtime-") as temporary:
            root = Path(temporary)
            home = root / "home"
            hooks = root / "hooks"
            home.mkdir()
            hooks.mkdir()
            process = FakeProcess()
            with (
                mock.patch.dict(os.environ, {"PATH": str(root)}, clear=False),
                mock.patch.object(
                    helper,
                    "trusted_git_runtime",
                    return_value=runtime,
                ),
                mock.patch.object(
                    helper.subprocess,
                    "Popen",
                    return_value=process,
                ) as popen,
            ):
                helper.run_git(
                    ["fetch", "https://github.com/acme/widgets.git"],
                    home=home,
                    hooks=hooks,
                    timeout=1,
                    context="pinned runtime fetch",
                )
        command, = popen.call_args.args
        self.assertEqual(
            command,
            [
                runtime.executable,
                f"--exec-path={runtime.exec_path}",
                "--no-optional-locks",
                "-c", "protocol.allow=never",
                "-c", "protocol.https.allow=always",
                "-c", "http.followRedirects=false",
                "-c", "credential.helper=",
                "-c", "credential.interactive=false",
                "-c", f"core.hooksPath={hooks}",
                "-c", "core.fsmonitor=false",
                "-c", "core.untrackedCache=false",
                "-c", "submodule.recurse=false",
                "-c", "fetch.fsckObjects=true",
                "-c", "transfer.fsckObjects=true",
                "-c", "fetch.writeCommitGraph=false",
                "-c", "pack.writeReverseIndex=false",
                "-c", "gc.auto=0",
                "-c", "maintenance.auto=false",
                "-c", "advice.detachedHead=false",
                "fetch",
                "https://github.com/acme/widgets.git",
            ],
        )
        self.assertEqual(
            popen.call_args.kwargs["env"],
            helper.git_environment(home, runtime.exec_path),
        )
        self.assertEqual(popen.call_args.kwargs["env"]["PATH"], runtime.exec_path)
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_fenced_status_is_exact_and_schema_validated(self) -> None:
        self.assertEqual(helper.fenced_status(b""), "```text\n<clean>\n```")
        self.assertEqual(
            helper.fenced_status(b" M tracked.txt\n"),
            "```text\n M tracked.txt\n```",
        )
        with self.assertRaises(helper.WorktreeError):
            helper.fenced_status(b"not porcelain\n")


class EndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="leview-helper-test-")
        self.root = Path(self.temporary.name)
        self.author = self.root / "author"
        self.upstream = self.root / "upstream.git"
        self.source = self.root / "source"
        self.author.mkdir()
        git("init", "--initial-branch=main", cwd=self.author)
        git("config", "user.name", "Leview Test", cwd=self.author)
        git("config", "user.email", "leview@example.invalid", cwd=self.author)
        (self.author / ".gitignore").write_text("ignored.log\n", encoding="utf-8")
        (self.author / "review.txt").write_text("base\n", encoding="utf-8")
        (self.author / "tracked").mkdir()
        (self.author / "tracked" / "keep.txt").write_text("tracked\n", encoding="utf-8")
        git("add", ".gitignore", "review.txt", "tracked/keep.txt", cwd=self.author)
        git("commit", "-m", "base", cwd=self.author)
        self.base_sha = git("rev-parse", "HEAD", cwd=self.author, capture=True)
        git("switch", "-c", "feature", cwd=self.author)
        (self.author / "review.txt").write_text("head\n", encoding="utf-8")
        git("commit", "-am", "head", cwd=self.author)
        self.head_sha = git("rev-parse", "HEAD", cwd=self.author, capture=True)
        self.changed_files = 1
        self.additions = 1
        self.deletions = 1
        git("clone", "--bare", str(self.author), str(self.upstream), cwd=self.root)
        git(
            f"--git-dir={self.upstream}",
            "update-ref",
            "refs/pull/7/head",
            self.head_sha,
            cwd=self.root,
        )
        self.source.mkdir()
        git("init", "--initial-branch=main", cwd=self.source)
        suffix = re.sub(r"[^a-z0-9]", "", self.root.name.lower())[-12:]
        self.slug = f"pr7-{suffix}"
        self.pr = "https://github.com/acme/widgets/pull/7"
        self.worktree: Path | None = None

    def tearDown(self) -> None:
        if self.worktree is not None and self.worktree.parent.exists():
            # Test-only emergency cleanup.  Production cleanup is exercised in
            # the successful path and never uses this broad fallback.
            shutil.rmtree(self.worktree.parent, ignore_errors=True)
        self.temporary.cleanup()

    def provider(self, *_arguments: object, **_keywords: object) -> dict[str, object]:
        return {
            "base_ref": "main",
            "base_sha": self.base_sha,
            "head_sha": self.head_sha,
            "changed_files": self.changed_files,
            "additions": self.additions,
            "deletions": self.deletions,
        }

    def publish_current_author_head(self) -> None:
        self.head_sha = git("rev-parse", "HEAD", cwd=self.author, capture=True)
        numstat = git(
            "diff",
            "--numstat",
            self.base_sha,
            self.head_sha,
            cwd=self.author,
            capture=True,
        ).splitlines()
        self.changed_files = len(numstat)
        self.additions = sum(int(line.split("\t", 2)[0]) for line in numstat)
        self.deletions = sum(int(line.split("\t", 2)[1]) for line in numstat)
        git(
            f"--git-dir={self.upstream}",
            "fetch",
            str(self.author),
            "+feature:refs/pull/7/head",
            cwd=self.root,
        )

    def local_fetch_git(self, arguments: object, **keywords: object) -> bytes:
        argv = list(arguments)  # type: ignore[arg-type]
        canonical = "https://github.com/acme/widgets.git"
        if canonical in argv:
            argv[argv.index(canonical)] = str(self.upstream)
            argv[0:0] = ["-c", "protocol.file.allow=always"]
        return self.real_run_git(argv, **keywords)

    def prepare_run(self, *, slug: str | None = None) -> dict[str, object]:
        self.real_run_git = helper.run_git
        stdout = io.StringIO()
        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            redirect_stdout(stdout),
        ):
            helper.prepare_github_pr(str(self.source), slug or self.slug, self.pr)
        worktree_line = next(
            line
            for line in stdout.getvalue().splitlines()
            if line.startswith("Owned worktree: ")
        )
        self.worktree = Path(worktree_line.split("`", 2)[1])
        return json.loads(
            (self.worktree.parent / helper.STATE_NAME).read_text(encoding="utf-8")
        )

    def exact_worktree_statuses(self) -> tuple[bytes, bytes]:
        assert self.worktree is not None
        worktree_path, base, run_fd, state = helper.open_active_run(str(self.worktree))
        runtime: dict[str, int] = {}
        try:
            runtime = helper.verify_runtime_layout(
                worktree_path,
                run_fd,
                state,
                verify_bare_snapshot=False,
            )
            return (
                helper.status_bytes(state, runtime, helper.STATUS_ARGUMENTS),
                helper.status_bytes(state, runtime, helper.FULL_CLEAN_ARGUMENTS),
            )
        finally:
            helper.close_descriptors(runtime.values(), "status-pair test cleanup")
            os.close(run_fd)
            base.close()

    def assert_invisible_layout_refused(
        self, state: dict[str, object], payload: Path
    ) -> None:
        assert self.worktree is not None
        self.assertEqual(self.exact_worktree_statuses(), (b"", b""))
        comparisons = {
            "namespace": state["namespace"],
            "base_ref": state["base_ref"],
            "head_ref": state["head_ref"],
            "expected_base_sha": state["base_tip_sha"],
            "expected_head_sha": state["head_sha"],
        }
        with self.assertRaisesRegex(helper.WorktreeError, "isolated worktree layout"):
            helper.verify_complete_worktree(
                str(self.worktree), **comparisons  # type: ignore[arg-type]
            )
        with self.assertRaisesRegex(helper.WorktreeError, "isolated worktree layout"):
            helper.cleanup_github_pr(str(self.worktree))
        ledger = self.worktree.parent.parent / helper.cleanup_ledger_name(
            state["run_name"]  # type: ignore[arg-type]
        )
        self.assertTrue(self.worktree.is_dir())
        self.assertFalse((self.worktree.parent / helper.CLEANUP_WORKTREE_NAME).exists())
        self.assertFalse(ledger.exists())
        self.assertTrue(payload.exists())

    def test_real_leaf_preflight_matches_materialized_mixed_git_tree(self) -> None:
        submodule = self.root / "leaf-preflight-submodule"
        submodule.mkdir()
        git("init", "--initial-branch=main", cwd=submodule)
        git("config", "user.name", "Leview Test", cwd=submodule)
        git("config", "user.email", "leview@example.invalid", cwd=submodule)
        (submodule / "payload.txt").write_text("submodule\n", encoding="utf-8")
        git("add", "payload.txt", cwd=submodule)
        git("commit", "-m", "submodule head", cwd=submodule)

        executable = self.author / "executable.sh"
        executable.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
        executable.chmod(0o755)
        os.symlink("review.txt", self.author / "review-link")
        git(
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            str(submodule),
            "nested/submodule",
            cwd=self.author,
        )
        git("add", "executable.sh", "review-link", cwd=self.author)
        git("commit", "-m", "add mixed leaf types", cwd=self.author)

        empty_tree = git(
            "hash-object",
            "-t",
            "tree",
            "-w",
            "--stdin",
            cwd=self.author,
            capture=True,
            input_text="",
        )
        root_listing = git("ls-tree", "HEAD", cwd=self.author, capture=True)
        root_tree = git(
            "mktree",
            cwd=self.author,
            capture=True,
            input_text=(
                root_listing
                + f"\n040000 tree {empty_tree}\tempty-chain\n"
            ),
        )
        parent = git("rev-parse", "HEAD", cwd=self.author, capture=True)
        head = git(
            "commit-tree",
            root_tree,
            "-p",
            parent,
            "-m",
            "add explicit empty tree",
            cwd=self.author,
            capture=True,
        )
        git("update-ref", "refs/heads/feature", head, cwd=self.author)
        self.publish_current_author_head()

        raw_preflight = git_raw(
            f"--git-dir={self.upstream}",
            "ls-tree",
            "-r",
            "-z",
            "--format=%(objecttype)%x00%(path)",
            self.head_sha,
            cwd=self.root,
        )
        expected_count = helper.parse_worktree_layout_preflight(raw_preflight)
        self.assertNotIn(b"empty-chain", raw_preflight)

        state = self.prepare_run()
        assert self.worktree is not None
        self.assertEqual(state["worktree_layout"]["count"], expected_count)  # type: ignore[index]
        self.assertFalse((self.worktree / "empty-chain").exists())
        executable_metadata = (self.worktree / "executable.sh").stat()
        self.assertTrue(stat.S_ISREG(executable_metadata.st_mode))
        self.assertTrue(executable_metadata.st_mode & stat.S_IXUSR)
        self.assertTrue((self.worktree / "review-link").is_symlink())
        materialized_gitlink = self.worktree / "nested" / "submodule"
        self.assertTrue(materialized_gitlink.is_dir())
        self.assertEqual(list(materialized_gitlink.iterdir()), [])

        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(self.worktree.parent.exists())
        self.worktree = None

    def test_real_overdepth_head_is_rejected_before_import_and_exact_retry_succeeds(self) -> None:
        valid_head = self.head_sha
        valid_stats = (self.changed_files, self.additions, self.deletions)
        deep_components = [f"d{index:02d}" for index in range(65)]
        deep_file = self.author.joinpath(*deep_components, "leaf.txt")
        deep_file.parent.mkdir(parents=True)
        deep_file.write_text("too deep\n", encoding="utf-8")
        git("add", str(deep_file.relative_to(self.author)), cwd=self.author)
        git("commit", "-m", "add overdepth leaf", cwd=self.author)
        self.publish_current_author_head()

        root_binding = helper.open_bound_directory(self.source, "test repository")
        try:
            _run_id, run_name, base_path, run_path = helper.run_coordinates(
                root_binding, self.slug, self.pr
            )
        finally:
            root_binding.close()
        source_pack = self.source / ".git" / "objects" / "pack"
        pack_entries_before = sorted(path.name for path in source_pack.iterdir())
        calls: list[list[str]] = []
        self.real_run_git = helper.run_git

        def recording_git(arguments: object, **keywords: object) -> bytes:
            calls.append(list(arguments))  # type: ignore[arg-type]
            return self.local_fetch_git(arguments, **keywords)

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=recording_git),
            self.assertRaisesRegex(helper.WorktreeError, "unexpectedly deep"),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)

        self.assertTrue(any("ls-tree" in argv for argv in calls))
        self.assertFalse(any("worktree" in argv and "add" in argv for argv in calls))
        self.assertFalse(run_path.exists())
        self.assertFalse((base_path / helper.cleanup_ledger_name(run_name)).exists())
        self.assertEqual(
            sorted(path.name for path in source_pack.iterdir()), pack_entries_before
        )
        self.assertFalse(list(source_pack.glob("*.keep")))

        self.head_sha = valid_head
        self.changed_files, self.additions, self.deletions = valid_stats
        git(
            f"--git-dir={self.upstream}",
            "update-ref",
            "refs/pull/7/head",
            valid_head,
            cwd=self.root,
        )
        state = self.prepare_run()
        assert self.worktree is not None
        self.assertEqual(Path(state["run_path"]), run_path)  # type: ignore[arg-type]
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(run_path.exists())
        self.worktree = None

    def test_git_invisible_empty_directory_tree_is_refused_before_retirement(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        payload = self.worktree / "empty-tree" / "nested"
        payload.mkdir(parents=True)
        self.assert_invisible_layout_refused(state, payload)

    def test_git_invisible_fifo_is_refused_before_retirement(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        payload = self.worktree / "pipe"
        os.mkfifo(payload, mode=0o600)
        self.assert_invisible_layout_refused(state, payload)

    def test_git_invisible_nested_dot_git_is_refused_before_retirement(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        tracked = self.worktree / "tracked"
        payload = tracked / ".git"
        payload.write_text("gitdir: /tmp/not-used\n", encoding="utf-8")
        self.assert_invisible_layout_refused(state, payload)

    def test_initialized_tracked_submodule_with_ignored_content_is_refused(self) -> None:
        submodule = self.root / "submodule-source"
        submodule.mkdir()
        git("init", "--initial-branch=main", cwd=submodule)
        git("config", "user.name", "Leview Test", cwd=submodule)
        git("config", "user.email", "leview@example.invalid", cwd=submodule)
        (submodule / ".gitignore").write_text("ignored.log\n", encoding="utf-8")
        (submodule / "payload.txt").write_text("tracked\n", encoding="utf-8")
        git("add", ".gitignore", "payload.txt", cwd=submodule)
        git("commit", "-m", "submodule base", cwd=submodule)

        git(
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            str(submodule),
            "tracked-submodule",
            cwd=self.author,
        )
        git("commit", "-am", "add tracked submodule", cwd=self.author)
        self.head_sha = git("rev-parse", "HEAD", cwd=self.author, capture=True)
        numstat = git(
            "diff", "--numstat", self.base_sha, self.head_sha, cwd=self.author, capture=True
        ).splitlines()
        self.changed_files = len(numstat)
        self.additions = sum(int(line.split("\t", 2)[0]) for line in numstat)
        self.deletions = sum(int(line.split("\t", 2)[1]) for line in numstat)
        git(
            f"--git-dir={self.upstream}",
            "fetch",
            str(self.author),
            f"feature:refs/pull/7/head",
            cwd=self.root,
        )

        state = self.prepare_run()
        assert self.worktree is not None
        materialized = self.worktree / "tracked-submodule"
        git(
            "-c",
            "protocol.file.allow=always",
            "clone",
            str(submodule),
            str(materialized),
            cwd=self.worktree,
        )
        payload = materialized / "ignored.log"
        payload.write_text("ignored\n", encoding="utf-8")
        self.assert_invisible_layout_refused(state, payload)

    def test_state_schema_requires_versioned_worktree_layout_snapshot(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        state_path = self.worktree.parent / helper.STATE_NAME
        original = state_path.read_bytes()
        comparisons = {
            "namespace": state["namespace"],
            "base_ref": state["base_ref"],
            "head_ref": state["head_ref"],
            "expected_base_sha": state["base_tip_sha"],
            "expected_head_sha": state["head_sha"],
        }
        malformed = json.loads(original)
        del malformed["worktree_layout"]
        state_path.write_bytes(helper.canonical_json(malformed))
        with self.assertRaisesRegex(helper.WorktreeError, "state schema is malformed"):
            helper.verify_complete_worktree(
                str(self.worktree), **comparisons  # type: ignore[arg-type]
            )
        state_path.write_bytes(original)
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.worktree = None

    def test_dirty_worktree_cannot_be_hidden_by_rebinding_dot_git(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        (self.worktree / "review.txt").write_text("concealed\n", encoding="utf-8")

        alternate = self.root / "alternate"
        alternate.mkdir()
        git("init", "--initial-branch=main", cwd=alternate)
        git("config", "user.name", "Leview Test", cwd=alternate)
        git("config", "user.email", "leview@example.invalid", cwd=alternate)
        (alternate / "review.txt").write_text("concealed\n", encoding="utf-8")
        git("add", "review.txt", cwd=alternate)
        git("commit", "-m", "alternate clean index", cwd=alternate)

        (self.worktree / ".git").write_text(
            f"gitdir: {alternate / '.git'}\n", encoding="utf-8"
        )
        concealed_status = git(
            f"--git-dir={alternate / '.git'}",
            f"--work-tree={self.worktree}",
            "status",
            "--short",
            "--untracked-files=no",
            cwd=self.worktree,
            capture=True,
        )
        self.assertEqual(concealed_status, "")
        with self.assertRaisesRegex(
            helper.WorktreeError, r"worktree \.git file.*changed"
        ):
            helper.verify_complete_worktree(
                str(self.worktree),
                namespace=state["namespace"],  # type: ignore[arg-type]
                base_ref=state["base_ref"],  # type: ignore[arg-type]
                head_ref=state["head_ref"],  # type: ignore[arg-type]
                expected_base_sha=state["base_tip_sha"],  # type: ignore[arg-type]
                expected_head_sha=state["head_sha"],  # type: ignore[arg-type]
            )

    def test_group_writable_object_storage_is_rejected_in_every_phase(self) -> None:
        objects_directory = self.source / ".git" / "objects"
        original_objects_mode = objects_directory.stat().st_mode & 0o7777
        objects_directory.chmod(original_objects_mode | 0o020)
        self.real_run_git = helper.run_git
        try:
            with (
                mock.patch.object(
                    helper, "provider_metadata", side_effect=self.provider
                ),
                mock.patch.object(
                    helper, "run_git", side_effect=self.local_fetch_git
                ),
                self.assertRaisesRegex(
                    helper.WorktreeError, "not writable by group or other"
                ),
            ):
                helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        finally:
            objects_directory.chmod(original_objects_mode)

        state = self.prepare_run()
        assert self.worktree is not None
        pack_directory = Path(state["pack_path"])  # type: ignore[arg-type]
        pack_record = state["packs"][0]["pack"]  # type: ignore[index]
        pack_path = pack_directory / pack_record["name"]
        safe_pack_mode = pack_path.stat().st_mode & 0o7777
        pack_path.chmod(safe_pack_mode | 0o020)
        state_path = self.worktree.parent / helper.STATE_NAME

        def publish_current_pack_state() -> None:
            pack_record["state"] = list(helper.file_state(pack_path.stat()))
            state_path.write_text(
                json.dumps(state, sort_keys=True, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            state_path.chmod(0o600)

        # Record the unsafe mode deliberately so each rejection exercises the
        # permission rule rather than merely detecting a state timestamp diff.
        publish_current_pack_state()
        comparisons = {
            "namespace": state["namespace"],
            "base_ref": state["base_ref"],
            "head_ref": state["head_ref"],
            "expected_base_sha": state["base_tip_sha"],
            "expected_head_sha": state["head_sha"],
        }
        with self.assertRaisesRegex(helper.WorktreeError, "ownership.*mode"):
            helper.verify_complete_worktree(
                str(self.worktree), **comparisons  # type: ignore[arg-type]
            )
        with self.assertRaisesRegex(helper.WorktreeError, "ownership.*mode"):
            helper.worktree_status(str(self.worktree))
        with self.assertRaisesRegex(helper.WorktreeError, "ownership.*mode"):
            helper.cleanup_github_pr(str(self.worktree))
        pack_path.chmod(safe_pack_mode)
        publish_current_pack_state()

        safe_pack_directory_mode = pack_directory.stat().st_mode & 0o7777
        pack_directory.chmod(safe_pack_directory_mode | 0o002)
        with self.assertRaisesRegex(
            helper.WorktreeError, "writable by group or other"
        ):
            helper.verify_complete_worktree(
                str(self.worktree), **comparisons  # type: ignore[arg-type]
            )
        with self.assertRaisesRegex(
            helper.WorktreeError, "writable by group or other"
        ):
            helper.cleanup_github_pr(str(self.worktree))
        pack_directory.chmod(safe_pack_directory_mode)

        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.worktree = None

    def test_partial_index_publication_is_reconciled_on_retry(self) -> None:
        self.real_run_git = helper.run_git
        real_copy = helper.copy_or_match_regular
        interrupted = False

        def publish_index_then_interrupt(
            source_descriptor: int,
            destination_parent: int,
            destination_name: str,
        ) -> dict[str, object]:
            nonlocal interrupted
            result = real_copy(
                source_descriptor, destination_parent, destination_name
            )
            if destination_name.endswith(".idx") and not interrupted:
                interrupted = True
                raise helper.WorktreeError("injected post-index interruption")
            return result

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            mock.patch.object(
                helper,
                "copy_or_match_regular",
                side_effect=publish_index_then_interrupt,
            ),
            self.assertRaisesRegex(
                helper.WorktreeError, "post-index interruption"
            ),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        pack_directory = self.source / ".git" / "objects" / "pack"
        self.assertEqual(len(list(pack_directory.glob("*.idx"))), 1)
        self.assertEqual(list(pack_directory.glob("*.pack")), [])
        self.assertEqual(list(pack_directory.glob("*.keep")), [])

        state = self.prepare_run()
        self.assertFalse(state["packs"][0]["index"]["created"])  # type: ignore[index]
        assert self.worktree is not None
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.worktree = None

    def test_retained_pack_path_swap_is_detected_after_copy(self) -> None:
        self.real_run_git = helper.run_git
        real_copy = helper.copy_or_match_regular
        swapped = False

        def swap_named_source_then_copy(
            source_descriptor: int,
            destination_parent: int,
            destination_name: str,
        ) -> dict[str, object]:
            nonlocal swapped
            if destination_name.endswith(".idx") and not swapped:
                swapped = True
                source_path = Path(
                    os.readlink(f"/proc/self/fd/{source_descriptor}")
                )
                payload = source_path.read_bytes()
                backup_path = source_path.with_name(source_path.name + ".retained")
                os.replace(source_path, backup_path)
                source_path.write_bytes(payload)
                source_path.chmod(0o444)
            return real_copy(
                source_descriptor, destination_parent, destination_name
            )

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            mock.patch.object(
                helper,
                "copy_or_match_regular",
                side_effect=swap_named_source_then_copy,
            ),
            self.assertRaisesRegex(
                helper.WorktreeError, "retained pack pair changed"
            ),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        self.assertTrue(swapped)
        pack_directory = self.source / ".git" / "objects" / "pack"
        self.assertEqual(list(pack_directory.glob("*.keep")), [])

    def test_cleanup_resumes_after_run_removal_and_ignores_source_config(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        # Cleanup must remain possible after an ordinary source-config rewrite;
        # the private worktree and exact imported files remain strictly checked.
        git("config", "user.name", "Changed During Review", cwd=self.source)
        ledger_path = (
            self.worktree.parent.parent
            / helper.cleanup_ledger_name(state["run_name"])  # type: ignore[arg-type]
        )
        real_presence = helper.verify_recorded_file_if_present
        interrupted = False

        def interrupt_before_keep_removal(
            parent: int, record: object, context: str
        ) -> bool:
            nonlocal interrupted
            if not interrupted:
                interrupted = True
                raise KeyboardInterrupt("injected post-run-removal interruption")
            return real_presence(parent, record, context)  # type: ignore[arg-type]

        with (
            mock.patch.object(
                helper,
                "verify_recorded_file_if_present",
                side_effect=interrupt_before_keep_removal,
            ),
            self.assertRaisesRegex(
                KeyboardInterrupt, "post-run-removal interruption"
            ),
        ):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(self.worktree.parent.exists())
        self.assertTrue(ledger_path.is_file())
        self.assertEqual(ledger_path.stat().st_mode & 0o777, 0o600)

        # A second atomic rewrite after durable retirement, including an
        # unsupported-for-import include, must not strand exact cleanup.
        git(
            "config",
            "include.path",
            "/tmp/leview-intentionally-unread-config",
            cwd=self.source,
        )
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(ledger_path.exists())
        self.worktree = None

    def test_cleanup_resumes_after_retired_dot_git_was_deleted(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        run_path = self.worktree.parent
        ledger_path = (
            run_path.parent
            / helper.cleanup_ledger_name(state["run_name"])  # type: ignore[arg-type]
        )
        real_remove_tree = helper.remove_tree_contents
        interrupted = False

        def unlink_dot_git_then_interrupt(
            descriptor: int, remaining: list[int] | None = None
        ) -> None:
            nonlocal interrupted
            if not interrupted:
                interrupted = True
                os.unlink(".git", dir_fd=descriptor)
                os.fsync(descriptor)
                raise KeyboardInterrupt("injected post-.git-unlink interruption")
            real_remove_tree(descriptor, remaining)

        with (
            mock.patch.object(
                helper,
                "remove_tree_contents",
                side_effect=unlink_dot_git_then_interrupt,
            ),
            self.assertRaisesRegex(
                KeyboardInterrupt, "post-.git-unlink interruption"
            ),
        ):
            helper.cleanup_github_pr(str(self.worktree))
        retired = run_path / helper.CLEANUP_WORKTREE_NAME
        self.assertTrue(retired.is_dir())
        self.assertFalse((retired / ".git").exists())
        self.assertTrue(ledger_path.is_file())

        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(run_path.exists())
        self.assertFalse(ledger_path.exists())
        self.worktree = None

    def test_cleanup_resume_accepts_gc_after_exact_keep_removal(self) -> None:
        state = self.prepare_run()
        assert self.worktree is not None
        pack_directory = self.source / ".git" / "objects" / "pack"
        unrelated = pack_directory / "unrelated-preserved.txt"
        unrelated.write_text("do not remove\n", encoding="utf-8")
        ledger_path = (
            self.worktree.parent.parent
            / helper.cleanup_ledger_name(state["run_name"])  # type: ignore[arg-type]
        )
        real_remove = helper.remove_exact_keep
        interrupted = False

        def remove_keep_then_simulate_gc(
            parent: int, record: object
        ) -> None:
            nonlocal interrupted
            real_remove(parent, record)  # type: ignore[arg-type]
            if not interrupted:
                interrupted = True
                first = state["packs"][0]  # type: ignore[index]
                os.unlink(first["pack"]["name"], dir_fd=parent)
                os.unlink(first["index"]["name"], dir_fd=parent)
                os.fsync(parent)
                raise KeyboardInterrupt("injected post-keep GC interruption")

        with (
            mock.patch.object(
                helper, "remove_exact_keep", side_effect=remove_keep_then_simulate_gc
            ),
            self.assertRaisesRegex(KeyboardInterrupt, "post-keep GC interruption"),
        ):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(self.worktree.parent.exists())
        self.assertTrue(ledger_path.is_file())
        self.assertTrue(unrelated.is_file())

        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(ledger_path.exists())
        self.assertEqual(unrelated.read_text(encoding="utf-8"), "do not remove\n")
        self.worktree = None

    def test_oversized_checkout_preflight_rolls_back_and_exact_retry_succeeds(self) -> None:
        self.real_run_git = helper.run_git
        root_binding = helper.open_bound_directory(self.source, "test repository")
        try:
            _run_id, run_name, base_path, run_path = helper.run_coordinates(
                root_binding, self.slug, self.pr
            )
        finally:
            root_binding.close()
        source_pack = self.source / ".git" / "objects" / "pack"
        pack_entries_before = sorted(path.name for path in source_pack.iterdir())
        calls: list[list[str]] = []

        def over_cap_ls_tree(arguments: object, **keywords: object) -> bytes:
            argv = list(arguments)  # type: ignore[arg-type]
            calls.append(argv)
            if "ls-tree" in argv:
                self.assertEqual(
                    argv[-5:],
                    [
                        "ls-tree",
                        "-r",
                        "-z",
                        "--format=%(objecttype)%x00%(path)",
                        self.head_sha,
                    ],
                )
                return b"".join(
                    b"blob\0file-" + str(index).encode("ascii") + b"\0"
                    for index in range(helper.WORKTREE_LAYOUT_MAX_ENTRIES)
                )
            return self.local_fetch_git(arguments, **keywords)

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=over_cap_ls_tree),
            self.assertRaisesRegex(helper.WorktreeError, "layout is unexpectedly large"),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)

        self.assertTrue(any("ls-tree" in argv for argv in calls))
        self.assertFalse(
            any("worktree" in argv and "add" in argv for argv in calls)
        )
        self.assertFalse(run_path.exists())
        self.assertFalse((base_path / helper.cleanup_ledger_name(run_name)).exists())
        self.assertEqual(
            sorted(path.name for path in source_pack.iterdir()),
            pack_entries_before,
        )
        self.assertFalse(list(source_pack.glob("*.keep")))

        state = self.prepare_run()
        assert self.worktree is not None
        self.assertEqual(Path(state["run_path"]), run_path)  # type: ignore[arg-type]
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(run_path.exists())
        self.worktree = None

    def test_prepare_output_failure_rolls_back_run_and_owned_keep(self) -> None:
        self.real_run_git = helper.run_git
        root_binding = helper.open_bound_directory(self.source, "test repository")
        try:
            _run_id, _run_name, _base_path, run_path = helper.run_coordinates(
                root_binding, self.slug, self.pr
            )
        finally:
            root_binding.close()
        calls = 0

        def broken_print(*_arguments: object, **_keywords: object) -> None:
            nonlocal calls
            calls += 1
            if calls == 3:
                raise BrokenPipeError("injected output failure")

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            mock.patch("builtins.print", side_effect=broken_print),
            self.assertRaisesRegex(BrokenPipeError, "injected output failure"),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        self.assertFalse(run_path.exists())
        pack_directory = self.source / ".git" / "objects" / "pack"
        self.assertFalse(list(pack_directory.glob("*.keep")))
        self.assertTrue(list(pack_directory.glob("*.pack")))

    def test_prepare_rechecks_imported_pack_after_state_publication(self) -> None:
        self.real_run_git = helper.run_git
        root_binding = helper.open_bound_directory(self.source, "test repository")
        try:
            _run_id, _run_name, _base_path, run_path = helper.run_coordinates(
                root_binding, self.slug, self.pr
            )
        finally:
            root_binding.close()
        real_write_state = helper.write_state

        def write_then_mutate(run_fd: int, state: object) -> None:
            real_write_state(run_fd, state)  # type: ignore[arg-type]
            record = state["packs"][0]["pack"]  # type: ignore[index]
            path = self.source / ".git" / "objects" / "pack" / record["name"]
            path.chmod(0o644)
            with path.open("ab") as stream:
                stream.write(b"injected mutation")

        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            mock.patch.object(helper, "write_state", side_effect=write_then_mutate),
            self.assertRaisesRegex(
                helper.WorktreeError, "final retained object pack.*changed"
            ),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        self.assertFalse(run_path.exists())
        pack_directory = self.source / ".git" / "objects" / "pack"
        self.assertFalse(list(pack_directory.glob("*.keep")))

    def test_prepare_disables_environment_and_compiled_git_templates(self) -> None:
        template = self.root / "hostile-template"
        (template / "hooks").mkdir(parents=True)
        (template / "info").mkdir()
        (template / "config").write_text(
            "[url \"file:///attacker/\"]\n\tinsteadOf = https://github.com/\n",
            encoding="ascii",
        )
        (template / "info" / "attributes").write_text(
            "* filter=attacker\n", encoding="ascii"
        )
        hook = template / "hooks" / "post-checkout"
        hook.write_text("#!/bin/sh\nexit 99\n", encoding="ascii")
        hook.chmod(0o755)
        (template / "template-marker").write_text("hostile\n", encoding="ascii")

        self.real_run_git = helper.run_git
        calls: list[list[str]] = []

        def recording_fetch_git(arguments: object, **keywords: object) -> bytes:
            calls.append(list(arguments))  # type: ignore[arg-type]
            return self.local_fetch_git(arguments, **keywords)

        stdout = io.StringIO()
        with (
            mock.patch.dict(
                os.environ,
                {"GIT_TEMPLATE_DIR": str(template)},
                clear=False,
            ),
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=recording_fetch_git),
            redirect_stdout(stdout),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        worktree_line = next(
            line
            for line in stdout.getvalue().splitlines()
            if line.startswith("Owned worktree: ")
        )
        self.worktree = Path(worktree_line.split("`", 2)[1])
        bare_path = self.worktree.parent / "bare.git"
        init = next(arguments for arguments in calls if arguments[:2] == ["init", "--bare"])
        self.assertEqual(
            init,
            [
                "init",
                "--bare",
                "--template=",
                "--initial-branch=leview-neutral",
                "--",
                str(bare_path),
            ],
        )
        self.assertFalse((bare_path / "template-marker").exists())
        self.assertFalse((bare_path / "hooks" / "post-checkout").exists())
        self.assertFalse((bare_path / "info" / "attributes").exists())
        self.assertNotIn(
            "attacker",
            (bare_path / "config").read_text(encoding="utf-8"),
        )
        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.worktree = None

    def test_prepare_live_status_dirty_refusal_and_exact_cleanup(self) -> None:
        self.real_run_git = helper.run_git
        stdout = io.StringIO()
        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            redirect_stdout(stdout),
        ):
            helper.prepare_github_pr(str(self.source), self.slug, self.pr)
        lines = stdout.getvalue().splitlines()
        labels = [line.split(":", 1)[0] for line in lines]
        self.assertEqual(
            labels,
            [
                "Ref namespace",
                "Base ref",
                "Head ref",
                "Expected base ref SHA",
                "Expected head ref SHA",
                "Owned worktree",
                "Merge base",
            ],
        )
        worktree_line = next(line for line in lines if line.startswith("Owned worktree: "))
        self.worktree = Path(worktree_line.split("`", 2)[1])
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.worktree.stat().st_mode & 0o777, 0o700)
        state_path = self.worktree.parent / helper.STATE_NAME
        self.assertEqual(state_path.stat().st_mode & 0o777, 0o600)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertNotIn("token", state)
        self.assertEqual(state["base_tip_sha"], self.base_sha)
        self.assertEqual(state["head_sha"], self.head_sha)
        self.assertEqual(state["merge_base"], self.base_sha)
        self.assertEqual(state["version"], helper.STATE_VERSION)
        self.assertEqual(
            set(state["worktree_layout"]),
            {"count", "sha256", "root_identity"},
        )
        self.assertGreaterEqual(state["worktree_layout"]["count"], 1)
        self.assertRegex(state["worktree_layout"]["sha256"], r"\A[0-9a-f]{64}\Z")
        self.assertEqual(
            state["worktree_layout"]["root_identity"], state["worktree_identity"]
        )

        payload = helper.verify_complete_worktree(
            str(self.worktree),
            namespace=state["namespace"],
            base_ref=state["base_ref"],
            head_ref=state["head_ref"],
            expected_base_sha=state["base_tip_sha"],
            expected_head_sha=state["head_sha"],
        )
        self.assertEqual(payload, "<clean>")
        with self.assertRaisesRegex(helper.WorktreeError, "brief coordinates"):
            helper.verify_complete_worktree(
                str(self.worktree),
                namespace=state["namespace"],
                base_ref=state["base_ref"],
                head_ref=state["head_ref"],
                expected_base_sha="0" * 40,
                expected_head_sha=state["head_sha"],
            )

        (self.worktree / "review.txt").write_text("dirty\n", encoding="utf-8")
        with self.assertRaisesRegex(helper.WorktreeError, "worktree is dirty"):
            helper.verify_complete_worktree(
                str(self.worktree),
                namespace=state["namespace"],
                base_ref=state["base_ref"],
                head_ref=state["head_ref"],
                expected_base_sha=state["base_tip_sha"],
                expected_head_sha=state["head_sha"],
            )
        with self.assertRaisesRegex(helper.WorktreeError, "worktree is dirty"):
            helper.cleanup_github_pr(str(self.worktree))
        (self.worktree / "review.txt").write_text("head\n", encoding="utf-8")
        (self.worktree / "scratch.tmp").write_text("scratch\n", encoding="utf-8")
        with self.assertRaisesRegex(helper.WorktreeError, "untracked or ignored"):
            helper.verify_complete_worktree(
                str(self.worktree),
                namespace=state["namespace"],
                base_ref=state["base_ref"],
                head_ref=state["head_ref"],
                expected_base_sha=state["base_tip_sha"],
                expected_head_sha=state["head_sha"],
            )
        with self.assertRaisesRegex(helper.WorktreeError, "untracked or ignored"):
            helper.cleanup_github_pr(str(self.worktree))
        (self.worktree / "scratch.tmp").unlink()
        (self.worktree / "ignored.log").write_text("ignored\n", encoding="utf-8")
        with self.assertRaisesRegex(helper.WorktreeError, "untracked or ignored"):
            helper.verify_complete_worktree(
                str(self.worktree),
                namespace=state["namespace"],
                base_ref=state["base_ref"],
                head_ref=state["head_ref"],
                expected_base_sha=state["base_tip_sha"],
                expected_head_sha=state["head_sha"],
            )
        with self.assertRaisesRegex(helper.WorktreeError, "untracked or ignored"):
            helper.cleanup_github_pr(str(self.worktree))
        (self.worktree / "ignored.log").unlink()

        pack_paths = [
            self.source / ".git" / "objects" / "pack" / record["pack"]["name"]
            for record in state["packs"]
        ]
        keep_paths = [
            self.source / ".git" / "objects" / "pack" / record["keep"]["name"]
            for record in state["packs"]
        ]
        self.assertTrue(all(path.exists() for path in pack_paths + keep_paths))
        cleanup_stdout = io.StringIO()
        with redirect_stdout(cleanup_stdout):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertEqual(
            cleanup_stdout.getvalue(),
            f"Removed clean owned worktree: {self.worktree}\n",
        )
        self.assertFalse(self.worktree.parent.exists())
        self.assertTrue(all(path.exists() for path in pack_paths))
        self.assertTrue(all(not path.exists() for path in keep_paths))
        git(
            f"--git-dir={self.source / '.git'}",
            "cat-file",
            "-e",
            f"{self.head_sha}^{{commit}}",
            cwd=self.source,
        )
        self.worktree = None

    def test_linked_source_worktree_uses_common_store_and_main_glue(self) -> None:
        source_main = self.root / "source-main"
        linked_source = self.root / "linked-source"
        source_main.mkdir()
        git("init", "--initial-branch=main", cwd=source_main)
        git("config", "user.name", "Leview Test", cwd=source_main)
        git("config", "user.email", "leview@example.invalid", cwd=source_main)
        (source_main / "unrelated.txt").write_text("source\n", encoding="utf-8")
        git("add", "unrelated.txt", cwd=source_main)
        git("commit", "-m", "source root", cwd=source_main)
        git("worktree", "add", "--detach", str(linked_source), "HEAD", cwd=source_main)
        self.assertTrue((linked_source / ".git").is_file())

        linked_slug = f"{self.slug}-linked"
        self.real_run_git = helper.run_git
        stdout = io.StringIO()
        with (
            mock.patch.object(helper, "provider_metadata", side_effect=self.provider),
            mock.patch.object(helper, "run_git", side_effect=self.local_fetch_git),
            redirect_stdout(stdout),
        ):
            helper.prepare_github_pr(str(linked_source), linked_slug, self.pr)
        worktree_line = next(
            line
            for line in stdout.getvalue().splitlines()
            if line.startswith("Owned worktree: ")
        )
        self.worktree = Path(worktree_line.split("`", 2)[1])
        state = json.loads(
            (self.worktree.parent / helper.STATE_NAME).read_text(encoding="utf-8")
        )
        common_pack = source_main / ".git" / "objects" / "pack"
        self.assertEqual(Path(state["common_directory"]), source_main / ".git")
        self.assertEqual(Path(state["pack_path"]), common_pack)

        payload = leview.verify_complete_worktree_binding(
            str(self.worktree),
            namespace=state["namespace"],
            base_ref=state["base_ref"],
            head_ref=state["head_ref"],
            expected_base_sha=state["base_tip_sha"],
            expected_head_sha=state["head_sha"],
        )
        self.assertEqual(payload, "<clean>")
        pack_paths = [common_pack / record["pack"]["name"] for record in state["packs"]]
        keep_paths = [common_pack / record["keep"]["name"] for record in state["packs"]]
        self.assertTrue(all(path.exists() for path in pack_paths + keep_paths))

        with redirect_stdout(io.StringIO()):
            helper.cleanup_github_pr(str(self.worktree))
        self.assertFalse(self.worktree.parent.exists())
        self.assertTrue(all(path.exists() for path in pack_paths))
        self.assertTrue(all(not path.exists() for path in keep_paths))
        git(
            f"--git-dir={source_main / '.git'}",
            "cat-file",
            "-e",
            f"{self.head_sha}^{{commit}}",
            cwd=source_main,
        )
        self.worktree = None


if __name__ == "__main__":
    unittest.main()
