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

"""Scaffold, build, and validate deterministic Leview review artifacts."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from contextlib import contextmanager
import ctypes
import errno
import hashlib
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import secrets
import selectors
import shlex
import shutil
import signal
import ssl
import stat
import string
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, BinaryIO, Callable, Iterable, Iterator, Mapping
from urllib.error import HTTPError
from urllib.parse import quote, urlparse
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

import reply_desk


SCHEMA_VERSION = 7
SUPPORTED_SCHEMA_VERSIONS = {6, 7}
MAX_REVIEW_JSON_BYTES = 8 * 1024 * 1024
MAX_TEXT_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_BUNDLED_ASSET_BYTES = 8 * 1024 * 1024
MAX_SOURCE_ANCHOR_BYTES = 16 * 1024 * 1024
MAX_SOURCE_DIFF_BYTES = 64 * 1024 * 1024
MAX_JSON_NESTING = 128
MAX_COMMENT_CHARACTERS = 65_536
MAX_TEXT_LINES = 200_000
MAX_MARKDOWN_DELIMITER_RUNS = 100_000
MAX_MARKDOWN_STRUCTURAL_TOKENS = 100_000
MAX_FINDINGS = 256
MAX_FINDING_COMMANDS = 256
MAX_FINDING_ARTIFACTS = 256
MAX_REFERENCED_TEXT_ARTIFACTS = 1_024
MAX_REFERENCED_TEXT_BYTES = 64 * 1024 * 1024
MAX_DURABLE_ARTIFACTS = 2_048
MAX_ARTIFACT_TREE_DEPTH = 8
MAX_ARTIFACT_DIRECTORY_ENTRIES = 4_096
MAX_GITHUB_PROVIDER_BYTES = 1024 * 1024
MAX_GITHUB_TOKEN_CHARACTERS = 4_096
GITHUB_PROVIDER_TIMEOUT_SECONDS = 10
MAX_GIT_COMMANDS_PER_INLINE_FINDING = 6
MAX_GIT_FIXED_COMMAND_RESERVE = 512
MAX_GIT_COMMANDS_PER_VALIDATION = (
    MAX_GIT_COMMANDS_PER_INLINE_FINDING * MAX_FINDINGS
    + MAX_GIT_FIXED_COMMAND_RESERVE
)
MAX_GIT_WALL_SECONDS_PER_VALIDATION = 120
GITHUB_API_VERSION = "2026-03-10"
SLUG_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\Z")
ID_RE = re.compile(r"R[0-9]{3}\Z")
PINNED_REF_RE = re.compile(r"[^@\s]+@(?P<digest>[0-9a-f]{40}|[0-9a-f]{64})\Z")
LABELS = {"thought", "question", "nitpick", "suggestion", "todo"}
SEVERITIES = {"critical", "high", "medium", "low", "nit"}
SCOPES = {"inline", "review-level"}
VERIFICATION_STATES = {"reproduced", "test-backed", "source-verified", "not-reproduced"}
REVIEWER_RECORD_SEVERITIES = {"Critical", "High", "Medium", "Low", "Nit"}
REVIEWER_RECORD_VERIFICATIONS = {
    "REPRODUCED",
    "TEST-BACKED",
    "SOURCE-VERIFIED",
    "NOT-REPRODUCED",
}
REVIEW_STATUSES = {"draft", "complete"}
VERDICTS = {"approve", "comment", "request-changes", "blocked"}
ROUND_RESULTS = {"clean", "dirty"}
AUDITOR_ROLES = {"orchestrator", "reviewer", "specialist"}
FIRST_PASS_ROLES = {"reviewer", "specialist"}
STRONG_REASONING_EFFORTS = {"xhigh", "max", "ultra"}
KNOWN_REASONING_EFFORTS = {
    "adaptive",
    "high",
    "low",
    "max",
    "medium",
    "ultra",
    "xhigh",
}
MODEL_ID_RE = re.compile(r"[a-z0-9][a-z0-9._/-]{1,127}\Z")
REASONING_EFFORT_ID_RE = re.compile(r"[a-z0-9][a-z0-9._/-]{1,63}\Z")
RECOVERY_MODEL_MARKERS = {
    "lost",
    "missing",
    "not-retained",
    "not-preserved",
    "not-recorded",
    "redacted",
    "unspecified",
    "unknown",
    "unavailable",
    "top-model",
    "model-identifier-not-exposed",
    "inherited-codex-model",
}
AUDITOR_METADATA_DISCLOSURE = (
    "Auditor model, reasoning-effort, and substitution values are author-recorded from "
    "the orchestration surface; they are not provider-signed and cannot be independently "
    "verified from this package. Complete status certifies workflow and artifact "
    "consistency, not backend model identity."
)

SKILL_ROOT = Path(__file__).resolve().parent.parent
SERVER_ASSET = SKILL_ROOT / "assets" / "server.py"
LICENSE_ASSETS = {
    "licenses/BSL.txt": SKILL_ROOT / "licenses" / "BSL.txt",
    "licenses/APL.txt": SKILL_ROOT / "licenses" / "APL.txt",
}
TRUSTED_GIT_SEARCH_PATH = os.pathsep.join(
    component
    for component in os.defpath.split(os.pathsep)
    if component and os.path.isabs(component)
)
FIXED_SYSTEM_TEMP_ROOT = Path("/private/tmp" if sys.platform == "darwin" else "/tmp")

TOP_LEVEL_FIELDS = {"schema_version", "review", "findings"}
REVIEW_FIELDS = {
    "slug",
    "title",
    "subtitle",
    "repository",
    "target_url",
    "target",
    "base",
    "head",
    "status",
    "verdict",
    "summary",
    "validated_issues",
    "limitations",
    "artifact_manifest",
    "first_pass",
    "clean_rounds",
}
TARGET_FIELDS = {"kind", "github"}
TARGET_KINDS = {"github-pr", "branch", "commit-range"}
GITHUB_TARGET_FIELDS = {
    "owner",
    "repository",
    "number",
    "base_tip_sha",
    "head_sha",
    "changed_files",
    "additions",
    "deletions",
    "record",
}
GITHUB_OWNER_RE = re.compile(
    r"(?=.{1,39}\Z)[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?\Z"
)
GITHUB_REPOSITORY_RE = re.compile(r"[A-Za-z0-9._-]{1,100}\Z")
GENERATED_OR_CORE_ARTIFACTS = {
    "index.html",
    "licenses/APL.txt",
    "licenses/BSL.txt",
    "review-comments.md",
    "review.json",
    "server.py",
    "source.diff",
}
ALLOWED_ARTIFACT_DIRECTORIES = {"evidence", "licenses", "rounds", "tone"}
ROUND_FIELDS = {"round", "baseline_issues", "auditors"}
FIRST_PASS_FIELDS = {
    "name",
    "role",
    "primary",
    "model",
    "reasoning_effort",
    "substitution",
    "artifact",
}
AUDITOR_FIELDS = {
    "name",
    "role",
    "model",
    "reasoning_effort",
    "substitution",
    "focus",
    "known_comments",
    "candidates",
    "adjudication",
    "result",
    "limitations",
    "artifact",
}
FINDING_FIELDS = {
    "id",
    "label",
    "question_label",
    "severity",
    "scope",
    "title",
    "location",
    "introduced_by_pr",
    "verification",
    "tone_pair_record",
    "direct",
    "question",
}
CASUAL_FINDING_FIELDS = FINDING_FIELDS | {"casual_label", "casual"}
LOCATION_FIELDS = {"path", "line", "side"}
LOCATION_SIDES = {"base", "head"}
VERIFICATION_FIELDS = {"status", "summary", "commands", "record", "artifacts"}


class LeviewError(Exception):
    """User-facing schema or artifact error."""


GitHubProviderClient = Callable[[str, str, int], dict[str, Any]]


class GitValidationSession:
    """Bound aggregate Git work and cache immutable source-anchor observations."""

    def __init__(self) -> None:
        self.command_count = 0
        self.deadline = time.monotonic() + MAX_GIT_WALL_SECONDS_PER_VALIDATION
        self.blob_sizes: dict[tuple[str, int | None, str], int | None] = {}
        self.blob_line_counts: dict[tuple[str, int | None, str], int] = {}
        self.changed_ranges: dict[
            tuple[str, int | None, str, str, str],
            tuple[tuple[int, int, int, int], ...],
        ] = {}

    def reserve(self, requested_timeout: float) -> float:
        """Reserve one child process and return its bounded remaining timeout."""
        if self.command_count >= MAX_GIT_COMMANDS_PER_VALIDATION:
            raise LeviewError(
                "Git validation exceeds the aggregate command safety limit of "
                f"{MAX_GIT_COMMANDS_PER_VALIDATION}"
            )
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise LeviewError(
                "Git validation exceeds the aggregate wall-time safety limit of "
                f"{MAX_GIT_WALL_SECONDS_PER_VALIDATION} seconds"
            )
        self.command_count += 1
        return min(float(requested_timeout), remaining)


_GIT_VALIDATION_LOCAL = threading.local()


@contextmanager
def bounded_git_validation() -> Iterator[GitValidationSession]:
    """Give one public validation call a single deterministic Git-work budget."""
    existing = getattr(_GIT_VALIDATION_LOCAL, "session", None)
    if existing is not None:
        yield existing
        return
    session = GitValidationSession()
    _GIT_VALIDATION_LOCAL.session = session
    try:
        yield session
    finally:
        try:
            del _GIT_VALIDATION_LOCAL.session
        except AttributeError:
            pass


def current_git_validation_session() -> GitValidationSession | None:
    return getattr(_GIT_VALIDATION_LOCAL, "session", None)


def _effective_identity_can_write(path: str) -> bool:
    """Return effective-identity writability on POSIX implementations."""
    try:
        return os.access(path, os.W_OK, effective_ids=True)
    except (NotImplementedError, TypeError):
        return os.access(path, os.W_OK)


def trusted_system_path(
    value: str,
    context: str,
    *,
    directory: bool,
    executable: bool,
) -> str:
    """Resolve one system path whose target and ancestors are outside user control."""
    if os.name != "posix":
        raise LeviewError(f"{context} trust validation requires a POSIX platform")
    effective_uid = os.geteuid()
    if effective_uid == 0:
        raise LeviewError(f"{context} trust validation does not support root")
    if type(value) is not str or not value or not os.path.isabs(value):
        raise LeviewError(f"{context} must be an absolute system path")
    resolved = os.path.realpath(value)
    if not os.path.isabs(resolved) or (
        directory and Path(resolved) == Path(resolved).parent
    ):
        raise LeviewError(f"{context} must resolve to an absolute non-root path")
    try:
        metadata = os.stat(resolved, follow_symlinks=False)
    except OSError as error:
        raise LeviewError(f"unable to inspect {context}") from error
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not expected_type(metadata.st_mode)
        or metadata.st_uid == effective_uid
        or stat.S_IMODE(metadata.st_mode) & 0o022
        or _effective_identity_can_write(resolved)
        or (executable and not os.access(resolved, os.X_OK))
    ):
        kind = "directory" if directory else "regular file"
        raise LeviewError(
            f"{context} must be an absolute {kind} not owned or writable by the "
            "current identity, group, or other"
        )
    cursor = Path(resolved).parent
    while True:
        try:
            parent_metadata = os.stat(cursor, follow_symlinks=False)
        except OSError as error:
            raise LeviewError(f"unable to inspect the {context} path") from error
        if (
            not stat.S_ISDIR(parent_metadata.st_mode)
            or parent_metadata.st_uid == effective_uid
            or stat.S_IMODE(parent_metadata.st_mode) & 0o022
            or _effective_identity_can_write(str(cursor))
        ):
            raise LeviewError(
                f"the {context} path must not be owned or writable by the current "
                "identity, group, or other"
            )
        parent = cursor.parent
        if parent == cursor:
            break
        cursor = parent
    return resolved


def trusted_system_executable(value: str, context: str) -> str:
    return trusted_system_path(
        value,
        context,
        directory=False,
        executable=True,
    )


def trusted_system_directory(value: str, context: str) -> str:
    return trusted_system_path(
        value,
        context,
        directory=True,
        executable=True,
    )


def git_executable() -> str:
    """Resolve trusted Git for the v1 POSIX execution boundary without parent PATH."""
    if os.name != "posix":
        raise LeviewError("trusted Git execution currently requires a POSIX platform")
    if os.geteuid() == 0:
        raise LeviewError("trusted Git execution does not support root")
    if not TRUSTED_GIT_SEARCH_PATH:
        raise LeviewError("a trusted Git executable search path is unavailable")
    candidate = shutil.which("git", path=TRUSTED_GIT_SEARCH_PATH)
    if candidate is None:
        raise LeviewError("a trusted Git executable is unavailable on the system path")
    return trusted_system_executable(candidate, "Git executable")


def reserve_git_timeout(requested_timeout: float) -> float:
    session = current_git_validation_session()
    if session is None:
        return float(requested_timeout)
    return session.reserve(requested_timeout)


def run_git(arguments: list[str], *, timeout: float, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    """Run trusted Git within the active aggregate validation budget."""
    return subprocess.run(
        [git_executable(), *arguments],
        timeout=reserve_git_timeout(timeout),
        **kwargs,
    )


def valid_github_owner(value: Any) -> bool:
    return type(value) is str and GITHUB_OWNER_RE.fullmatch(value) is not None


def valid_github_repository(value: Any) -> bool:
    return (
        type(value) is str
        and GITHUB_REPOSITORY_RE.fullmatch(value) is not None
        and value not in {".", ".."}
    )


class RejectGitHubRedirects(HTTPRedirectHandler):
    """Keep provider identity and credentials bound to the exact API endpoint."""

    def redirect_request(
        self,
        request: Request,
        file_pointer: BinaryIO,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> None:
        return None


def github_provider_opener() -> Any:
    """Build a direct TLS opener from OpenSSL's compiled CA file only."""
    defaults = ssl.get_default_verify_paths()
    cafile = defaults.openssl_cafile
    trusted_cafile: str | None = None
    if type(cafile) is str and os.path.isabs(cafile):
        try:
            trusted_cafile = trusted_system_path(
                cafile,
                "compiled CA file",
                directory=False,
                executable=False,
            )
        except LeviewError:
            pass
    if trusted_cafile is None:
        raise LeviewError("GitHub provider verification transport failed")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    try:
        context.load_verify_locations(cafile=trusted_cafile, capath=None)
    except (OSError, ssl.SSLError):
        raise LeviewError("GitHub provider verification transport failed") from None
    return build_opener(
        ProxyHandler({}),
        HTTPSHandler(context=context),
        RejectGitHubRedirects(),
    )


def unique_github_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise LeviewError("GitHub provider response contains a duplicate object key")
        result[key] = value
    return result


def _raise_sanitized_github_provider_error(message: str) -> None:
    """Raise from a frame containing only a fixed, non-sensitive message."""
    raise LeviewError(message)


def _raise_sanitized_github_provider_interrupt() -> None:
    """Preserve Ctrl-C semantics without retaining sensitive provider state."""
    raise KeyboardInterrupt from None


_GITHUB_PROVIDER_INTERRUPTED = object()


def _github_http_failure(status: Any) -> str:
    """Render only a bounded integer status, never an attacker-controlled object."""
    if type(status) is int and 100 <= status <= 599:
        return f"GitHub provider verification failed with HTTP status {status}"
    return "GitHub provider verification failed with an invalid HTTP status"


def _safe_github_provider_exception(error: Exception) -> str:
    """Preserve only the fixed public failures produced by this module."""
    safe_messages = {
        "GitHub provider token environment variable is malformed",
        "GitHub provider verification transport failed",
        "GitHub provider verification failed with an invalid HTTP status",
        "GitHub provider response body must be bytes",
        "GitHub provider response exceeds the safety limit",
        "GitHub provider response must be UTF-8 JSON",
        "GitHub provider response is nested too deeply",
        "GitHub provider response must be valid JSON",
        "GitHub provider response contains a duplicate object key",
        "GitHub provider response must be a JSON object",
    }
    if type(error) is LeviewError and len(error.args) == 1 and type(error.args[0]) is str:
        message = error.args[0]
        if message in safe_messages or re.fullmatch(
            r"GitHub provider verification failed with HTTP status [1-5][0-9]{2}",
            message,
        ):
            return message
    return "GitHub provider verification transport failed"


def _fetch_github_pull_metadata_sensitive_result(
    owner: str,
    repository: str,
    number: int,
    *,
    opener: Any | None = None,
    environment: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Perform sensitive provider work without exporting raw failures or frame locals."""
    try:
        url = f"https://api.github.com/repos/{owner}/{repository}/pulls/{number}"
        source_environment = os.environ if environment is None else environment
        if "GH_TOKEN" in source_environment:
            token = source_environment["GH_TOKEN"]
        elif "GITHUB_TOKEN" in source_environment:
            token = source_environment["GITHUB_TOKEN"]
        else:
            token = None
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "leview-schema-v6",
        }
        if token is not None:
            if (
                type(token) is not str
                or not token
                or len(token) > MAX_GITHUB_TOKEN_CHARACTERS
                or any(ord(character) < 33 or ord(character) > 126 for character in token)
            ):
                return None, "GitHub provider token environment variable is malformed"
            headers["Authorization"] = f"Bearer {token}"
        request = Request(url, headers=headers, method="GET")
        client = opener if opener is not None else github_provider_opener()
        response = client.open(request, timeout=GITHUB_PROVIDER_TIMEOUT_SECONDS)
        try:
            status = getattr(response, "status", None)
            if status is None:
                status = response.getcode()
            if status != 200:
                return None, _github_http_failure(status)
            chunks: list[bytes] = []
            remaining = MAX_GITHUB_PROVIDER_BYTES + 1
            while remaining > 0:
                chunk = response.read(min(64 * 1024, remaining))
                if not isinstance(chunk, bytes):
                    return None, "GitHub provider response body must be bytes"
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            payload = b"".join(chunks)
        finally:
            close_owned_handles([response], "GitHub provider response cleanup")
    except HTTPError as error:
        status = error.code
        close_owned_handles([error], "GitHub provider HTTP error cleanup")
        return None, _github_http_failure(status)
    except Exception:
        return None, "GitHub provider verification transport failed"
    if len(payload) > MAX_GITHUB_PROVIDER_BYTES:
        return None, "GitHub provider response exceeds the safety limit"
    try:
        source = payload.decode("utf-8")
    except UnicodeDecodeError:
        return None, "GitHub provider response must be UTF-8 JSON"
    try:
        validate_json_nesting(source, "GitHub provider response")
    except LeviewError:
        return None, "GitHub provider response is nested too deeply"
    try:
        value = json.loads(source, object_pairs_hook=unique_github_json_object)
    except LeviewError as error:
        return None, _safe_github_provider_exception(error)
    except (json.JSONDecodeError, ValueError):
        return None, "GitHub provider response must be valid JSON"
    except RecursionError:
        return None, "GitHub provider response is nested too deeply"
    except Exception:
        return None, "GitHub provider response must be valid JSON"
    if type(value) is not dict:
        return None, "GitHub provider response must be a JSON object"
    return value, None


def _fetch_github_pull_metadata_result(
    owner: str,
    repository: str,
    number: int,
    *,
    opener: Any | None = None,
    environment: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any] | None, str | object | None]:
    """Collapse every sensitive provider failure before returning to public code."""
    try:
        return _fetch_github_pull_metadata_sensitive_result(
            owner,
            repository,
            number,
            opener=opener,
            environment=environment,
        )
    except KeyboardInterrupt:
        return None, _GITHUB_PROVIDER_INTERRUPTED
    except BaseException:
        return None, "GitHub provider verification transport failed"


def fetch_github_pull_metadata(
    owner: str,
    repository: str,
    number: int,
    *,
    opener: Any | None = None,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Acquire one bounded PR metadata response from GitHub's exact REST endpoint."""
    try:
        value, failure = _fetch_github_pull_metadata_result(
            owner,
            repository,
            number,
            opener=opener,
            environment=environment,
        )
    except Exception:
        value = None
        failure = "GitHub provider verification transport failed"
    if failure is _GITHUB_PROVIDER_INTERRUPTED:
        owner = ""
        repository = ""
        number = 0
        opener = None
        environment = None
        value = None
        failure = None
        _raise_sanitized_github_provider_interrupt()
    if failure is None and type(value) is dict:
        return value
    if failure is None:
        failure = "GitHub provider verification transport failed"

    # Public exception tracebacks must not retain coordinates, injected clients,
    # environment mappings, request headers, response bytes, or parsed metadata.
    owner = ""
    repository = ""
    number = 0
    opener = None
    environment = None
    value = None
    _raise_sanitized_github_provider_error(failure)


def secure_directory_flags() -> int:
    """Return fail-closed flags for descriptor-relative directory traversal."""
    required = ("O_DIRECTORY", "O_NOFOLLOW")
    if any(not hasattr(os, name) for name in required) or os.open not in os.supports_dir_fd:
        raise LeviewError(
            "secure artifact access requires directory-descriptor and no-follow support"
        )
    return (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )


def artifact_coordinates(folder: Path) -> tuple[Path, str]:
    """Return the lexical repository root and artifact slug."""
    try:
        absolute = Path(os.path.abspath(os.fspath(Path(folder).expanduser())))
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError("unable to resolve the review artifact folder") from error
    slug = absolute.name
    if absolute.parent.name != "lreview" or SLUG_RE.fullmatch(slug) is None:
        raise LeviewError(f"artifact must live at repository lreview/<slug>, not {folder}")
    return absolute.parent.parent, slug


def open_directory_at(parent_descriptor: int, name: str, context: str) -> int:
    """Open one real directory component without following a symlink."""
    try:
        descriptor = os.open(name, secure_directory_flags(), dir_fd=parent_descriptor)
    except OSError as error:
        if error.errno in {errno.ELOOP, errno.ENOTDIR}:
            raise LeviewError(f"{context} must not be a symlink or non-directory") from error
        if error.errno == errno.ENOENT:
            raise LeviewError(f"missing {context}") from error
        raise LeviewError(f"unable to open {context}") from error
    try:
        if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise LeviewError(f"{context} must be a directory")
        return descriptor
    except BaseException:
        close_owned_descriptors([descriptor], f"{context} cleanup")
        raise


def open_directory_identity_at(
    parent_descriptor: int,
    name: str,
    context: str,
) -> tuple[int, tuple[int, int]]:
    """Open one child and close it if capturing its identity fails."""
    descriptor = open_directory_at(parent_descriptor, name, context)
    try:
        return descriptor, filesystem_identity(os.fstat(descriptor))
    except BaseException:
        close_owned_descriptors([descriptor], f"{context} identity cleanup")
        raise


def filesystem_identity(metadata: os.stat_result) -> tuple[int, int]:
    return metadata.st_dev, metadata.st_ino


def close_owned_descriptors(descriptors: Iterable[int], context: str) -> None:
    """Attempt every owned close without masking an exception already in flight."""
    pending_error = sys.exc_info()[1]
    first_close_error: BaseException | None = None
    close_failures = 0
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except BaseException as error:
            close_failures += 1
            if first_close_error is None:
                first_close_error = error
    if first_close_error is None:
        return
    if pending_error is None:
        raise first_close_error
    add_note = getattr(pending_error, "add_note", None)
    if callable(add_note):
        add_note(
            f"{context}: {close_failures} descriptor cleanup operation(s) also failed"
        )


def close_owned_handles(handles: Iterable[BinaryIO], context: str) -> None:
    """Close every descriptor-owning file object without masking an active error."""
    pending_error = sys.exc_info()[1]
    first_close_error: BaseException | None = None
    close_failures = 0
    for handle in handles:
        try:
            handle.close()
        except BaseException as error:
            close_failures += 1
            if first_close_error is None:
                first_close_error = error
    if first_close_error is None:
        return
    if pending_error is None:
        raise first_close_error
    add_note = getattr(pending_error, "add_note", None)
    if callable(add_note):
        add_note(
            f"{context}: {close_failures} file-handle cleanup operation(s) also failed"
        )


def run_cleanup_actions(actions: Iterable[Callable[[], None]], context: str) -> None:
    """Attempt every cleanup action without masking an exception already in flight."""
    pending_error = sys.exc_info()[1]
    first_cleanup_error: BaseException | None = None
    cleanup_failures = 0
    for action in actions:
        try:
            action()
        except BaseException as error:
            cleanup_failures += 1
            if first_cleanup_error is None:
                first_cleanup_error = error
    if first_cleanup_error is None:
        return
    if pending_error is None:
        raise first_cleanup_error
    add_note = getattr(pending_error, "add_note", None)
    if callable(add_note):
        add_note(f"{context}: {cleanup_failures} cleanup operation(s) also failed")


def stable_file_state(metadata: os.stat_result) -> tuple[int, int, int, int, int]:
    """Return fields that change when a regular file is replaced or rewritten."""
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def snapshot_open_directory_tree(
    directory_descriptor: int,
    context: str,
) -> dict[str, tuple[str, tuple[int, int, int, int, int]]]:
    """Take a bounded, descriptor-relative, no-follow tree snapshot."""
    snapshot: dict[str, tuple[str, tuple[int, int, int, int, int]]] = {}
    total_entries = 0
    try:
        root_initial_state = stable_file_state(os.fstat(directory_descriptor))
    except OSError as error:
        raise LeviewError(f"{context}: unable to inspect artifact root") from error

    def walk(directory_descriptor: int, parent: str, depth: int) -> None:
        nonlocal total_entries
        if depth > MAX_ARTIFACT_TREE_DEPTH:
            raise LeviewError(
                f"{context}: artifact tree exceeds depth {MAX_ARTIFACT_TREE_DEPTH}"
            )
        names: list[str] = []
        try:
            with os.scandir(directory_descriptor) as entries:
                for entry in entries:
                    if len(names) >= MAX_ARTIFACT_DIRECTORY_ENTRIES:
                        raise LeviewError(
                            f"{context}: one artifact directory exceeds "
                            f"{MAX_ARTIFACT_DIRECTORY_ENTRIES} entries"
                        )
                    if total_entries + len(names) >= MAX_DURABLE_ARTIFACTS:
                        raise LeviewError(
                            f"{context}: artifact tree exceeds "
                            f"{MAX_DURABLE_ARTIFACTS} entries"
                        )
                    names.append(entry.name)
        except OSError as error:
            raise LeviewError(f"{context}: unable to enumerate artifact directory") from error
        names.sort()
        for name in names:
            total_entries += 1
            if total_entries > MAX_DURABLE_ARTIFACTS:
                raise LeviewError(
                    f"{context}: artifact tree exceeds {MAX_DURABLE_ARTIFACTS} entries"
                )
            relative = relative_path(
                f"{parent}/{name}" if parent else name,
                f"{context}.path",
            )
            try:
                metadata = os.stat(
                    name,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise LeviewError(f"{context}: unable to inspect {relative}") from error
            state = stable_file_state(metadata)
            if stat.S_ISLNK(metadata.st_mode):
                raise LeviewError(f"{context}: {relative} must not be a symlink")
            if stat.S_ISREG(metadata.st_mode):
                snapshot[relative] = ("file", state)
                continue
            if stat.S_ISDIR(metadata.st_mode):
                snapshot[relative] = ("directory", state)
                child, identity = open_directory_identity_at(
                    directory_descriptor,
                    name,
                    f"{context}.{relative}",
                )
                try:
                    if identity != filesystem_identity(metadata):
                        raise LeviewError(
                            f"{context}: artifact directory changed during enumeration: {relative}"
                        )
                    walk(child, relative, depth + 1)
                    if stable_file_state(os.fstat(child)) != state:
                        raise LeviewError(
                            f"{context}: artifact directory changed during enumeration: {relative}"
                        )
                finally:
                    close_owned_descriptors(
                        [child],
                        f"{context}.{relative} traversal cleanup",
                    )
                continue
            raise LeviewError(
                f"{context}: special filesystem entries are forbidden: {relative}"
            )

    walk(directory_descriptor, "", 1)
    try:
        root_final_state = stable_file_state(os.fstat(directory_descriptor))
    except OSError as error:
        raise LeviewError(f"{context}: unable to recheck artifact root") from error
    if root_final_state != root_initial_state:
        raise LeviewError(
            f"{context}: artifact root changed during enumeration"
        )
    return snapshot


def snapshot_artifact_tree(
    access: "ArtifactDirectory",
    context: str,
) -> dict[str, tuple[str, tuple[int, int, int, int, int]]]:
    """Snapshot an artifact tree and recheck its retained outer bindings."""
    if access.folder_descriptor is None:
        raise LeviewError(f"{context}: artifact directory is not open")
    snapshot = snapshot_open_directory_tree(access.folder_descriptor, context)
    access.verify_current_identity(context)
    return snapshot


def named_entry_matches(
    directory_descriptor: int,
    name: str,
    expected: tuple[int, int],
) -> bool:
    try:
        metadata = os.stat(name, dir_fd=directory_descriptor, follow_symlinks=False)
    except OSError:
        return False
    return filesystem_identity(metadata) == expected


def open_absolute_directory_bindings(
    value: Path,
    context: str,
) -> tuple[Path, int, list[tuple[int, str, tuple[int, int]]]]:
    """Open one lexical absolute directory while retaining every name binding."""
    try:
        canonical = Path(os.path.abspath(os.path.normpath(os.fspath(value))))
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError(f"{context}: unable to normalize directory") from error
    if not canonical.is_absolute():
        raise LeviewError(f"{context}: directory must be an absolute path")
    try:
        cursor = os.open(canonical.anchor, secure_directory_flags())
    except OSError as error:
        raise LeviewError(f"{context}: unable to open filesystem root") from error
    bindings: list[tuple[int, str, tuple[int, int]]] = []
    owned_descriptors: list[int] = []
    try:
        owned_descriptors.append(cursor)
    except BaseException:
        close_owned_descriptors([cursor], f"{context} root handoff cleanup")
        raise
    try:
        for part in canonical.parts[1:]:
            child, child_identity = open_directory_identity_at(cursor, part, context)
            try:
                owned_descriptors.append(child)
            except BaseException:
                close_owned_descriptors([child], f"{context} child handoff cleanup")
                raise
            bindings.append((cursor, part, child_identity))
            cursor = child
        return canonical, cursor, bindings
    except BaseException:
        close_owned_descriptors(owned_descriptors, f"{context} traversal cleanup")
        raise


def verify_path_bindings(
    bindings: Iterable[tuple[int, str, tuple[int, int]]],
    context: str,
) -> None:
    """Require every retained directory name to still select its opened inode."""
    for parent_descriptor, name, expected_identity in bindings:
        if not named_entry_matches(parent_descriptor, name, expected_identity):
            raise LeviewError(f"{context}: path binding changed during the operation")


@contextmanager
def trusted_system_temp_root() -> Iterator[tuple[int, str]]:
    """Retain the fixed POSIX temp root without consulting ambient temp variables."""
    if os.name != "posix":
        raise LeviewError("secure temporary storage currently requires a POSIX platform")
    _canonical, descriptor, bindings = open_absolute_directory_bindings(
        FIXED_SYSTEM_TEMP_ROOT,
        "fixed system temporary root",
    )
    owned_descriptors = {descriptor}
    owned_descriptors.update(parent for parent, _name, _identity in bindings)
    try:
        try:
            metadata = os.fstat(descriptor)
        except OSError as error:
            raise LeviewError("unable to inspect the fixed system temporary root") from error
        anchor_descriptor = bindings[0][0] if bindings else descriptor
        anchor_metadata = os.fstat(anchor_descriptor)
        anchor_owner = anchor_metadata.st_uid
        for ancestor_descriptor in {
            parent for parent, _name, _identity in bindings
        }:
            ancestor = os.fstat(ancestor_descriptor)
            if (
                not stat.S_ISDIR(ancestor.st_mode)
                or ancestor.st_uid != anchor_owner
                or stat.S_IMODE(ancestor.st_mode) & 0o022
            ):
                raise LeviewError("fixed system temporary root has an unsafe ancestor")
        mode = stat.S_IMODE(metadata.st_mode)
        protected_root = metadata.st_uid == anchor_owner and (
            mode & 0o022 == 0 or mode & stat.S_ISVTX != 0
        )
        if (
            not stat.S_ISDIR(metadata.st_mode)
            or not protected_root
        ):
            raise LeviewError("fixed system temporary root is not securely owned")
        path = descriptor_directory_path(descriptor, "fixed system temporary root")
        try:
            yield descriptor, path
        finally:
            pending_error = sys.exc_info()[1]
            try:
                verify_path_bindings(bindings, "fixed system temporary root")
                if filesystem_identity(os.fstat(descriptor)) != filesystem_identity(metadata):
                    raise LeviewError(
                        "fixed system temporary root changed during the operation"
                    )
            except BaseException as error:
                if pending_error is None:
                    raise
                add_note = getattr(pending_error, "add_note", None)
                if callable(add_note):
                    add_note(f"fixed system temporary root recheck also failed: {error}")
    finally:
        close_owned_descriptors(
            owned_descriptors,
            "fixed system temporary root cleanup",
        )


@contextmanager
def trusted_temporary_file() -> Iterator[BinaryIO]:
    """Create an fd-anchored temporary file below the retained fixed temp root."""
    with trusted_system_temp_root() as (_descriptor, temp_root_path):
        handle = tempfile.TemporaryFile(dir=temp_root_path)
        try:
            yield handle
        finally:
            close_owned_handles([handle], "trusted temporary file cleanup")


def read_stable_regular_at(
    parent_descriptor: int,
    name: str,
    context: str,
    *,
    limit: int = 4096,
) -> tuple[bytes, tuple[int, int], tuple[int, int, int, int, int]]:
    """Read one small no-follow regular file and bind its name and stable state."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        descriptor = os.open(name, flags, dir_fd=parent_descriptor)
    except OSError as error:
        raise LeviewError(f"{context}: unable to open metadata file") from error
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise LeviewError(f"{context}: metadata entry must be a regular file")
        if metadata.st_size > limit:
            raise LeviewError(f"{context}: metadata file exceeds {limit} bytes")
        payload_buffer = bytearray()
        expected_size = metadata.st_size
        while len(payload_buffer) <= expected_size:
            remaining = expected_size + 1 - len(payload_buffer)
            chunk = os.read(descriptor, remaining)
            if not chunk:
                break
            payload_buffer.extend(chunk)
        payload = bytes(payload_buffer)
        final_metadata = os.fstat(descriptor)
        if (
            len(payload) != expected_size
            or len(payload) > limit
            or stable_file_state(final_metadata) != stable_file_state(metadata)
        ):
            raise LeviewError(f"{context}: metadata file changed while reading")
        identity = filesystem_identity(metadata)
        if not named_entry_matches(parent_descriptor, name, identity):
            raise LeviewError(f"{context}: metadata path changed while reading")
        return payload, identity, stable_file_state(metadata)
    finally:
        close_owned_descriptors([descriptor], f"{context} metadata cleanup")


def retain_bundled_asset_binding(
    bindings: list[tuple[int, str, tuple[int, int]]],
    binding: tuple[int, str, tuple[int, int]],
) -> None:
    """Small fault-injection boundary for one owned asset-directory handoff."""
    bindings.append(binding)


def read_bundled_asset(relative_name: str, context: str) -> bytes:
    """Read one bounded asset through the exact no-follow skill-root binding."""
    canonical_name = relative_path(relative_name, f"{context}.asset")
    parts = PurePosixPath(canonical_name).parts
    opened_root_descriptor: int | None = None
    cursor: int | None = None
    handoff_child: int | None = None
    root_bindings: list[tuple[int, str, tuple[int, int]]] = []
    asset_bindings: list[tuple[int, str, tuple[int, int]]] = []
    try:
        (
            opened_root,
            opened_root_descriptor,
            root_bindings,
        ) = open_absolute_directory_bindings(SKILL_ROOT, f"{context} skill root")
        expected_root = Path(
            os.path.abspath(os.path.normpath(os.fspath(SKILL_ROOT)))
        )
        if opened_root != expected_root:
            raise LeviewError(f"{context}: bundled skill root is not exact")
        cursor = os.dup(opened_root_descriptor)
        for part in parts[:-1]:
            child, child_identity = open_directory_identity_at(
                cursor,
                part,
                f"{context} parent {part}",
            )
            handoff_child = child
            retain_bundled_asset_binding(
                asset_bindings,
                (cursor, part, child_identity),
            )
            cursor = handoff_child
            handoff_child = None
        ArtifactDirectory.verify_path_bindings(root_bindings, context)
        ArtifactDirectory.verify_path_bindings(asset_bindings, context)
        payload, _identity, _state = read_stable_regular_at(
            cursor,
            parts[-1],
            context,
            limit=MAX_BUNDLED_ASSET_BYTES,
        )
        ArtifactDirectory.verify_path_bindings(asset_bindings, context)
        ArtifactDirectory.verify_path_bindings(root_bindings, context)
        return payload
    finally:
        descriptors = {
            parent_descriptor
            for parent_descriptor, _name, _identity in (*root_bindings, *asset_bindings)
        }
        if opened_root_descriptor is not None:
            descriptors.add(opened_root_descriptor)
        if cursor is not None:
            descriptors.add(cursor)
        if handoff_child is not None:
            descriptors.add(handoff_child)
        root_bindings.clear()
        asset_bindings.clear()
        close_owned_descriptors(descriptors, f"{context} asset cleanup")


def metadata_pointer_path(payload: bytes, prefix: bytes, base: Path, context: str) -> Path:
    """Parse one Git metadata pointer into a lexical absolute directory path."""
    if b"\0" in payload or b"\r" in payload:
        raise LeviewError(f"{context}: metadata pointer contains invalid bytes")
    line = payload[:-1] if payload.endswith(b"\n") else payload
    if b"\n" in line or not line.startswith(prefix):
        raise LeviewError(f"{context}: metadata pointer is malformed")
    raw_path = line[len(prefix):]
    if not raw_path:
        raise LeviewError(f"{context}: metadata pointer is empty")
    candidate = Path(os.fsdecode(raw_path))
    if not candidate.is_absolute():
        candidate = base / candidate
    try:
        return Path(os.path.abspath(os.path.normpath(os.fspath(candidate))))
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError(f"{context}: metadata pointer cannot be normalized") from error


def atomic_write_at(
    directory_descriptor: int,
    target_name: str,
    payload: bytes,
    mode: int,
) -> None:
    """Atomically replace one file relative to a trusted directory descriptor."""
    if not target_name or "/" in target_name or "\\" in target_name:
        raise LeviewError("generated target must be one path component")
    temporary_name: str | None = None
    descriptor: int | None = None
    temporary_identity: tuple[int, int] | None = None
    for _attempt in range(128):
        candidate = f".{target_name}.{secrets.token_hex(12)}.tmp"
        try:
            descriptor = os.open(
                candidate,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | getattr(os, "O_CLOEXEC", 0)
                | getattr(os, "O_NOFOLLOW", 0),
                0o600,
                dir_fd=directory_descriptor,
            )
        except FileExistsError:
            continue
        except OSError as error:
            raise LeviewError(f"unable to create temporary output for {target_name}") from error
        temporary_name = candidate
        try:
            temporary_identity = filesystem_identity(os.fstat(descriptor))
        except BaseException:
            owned_descriptor = descriptor
            descriptor = None
            close_owned_descriptors(
                [owned_descriptor],
                f"temporary output {target_name} cleanup",
            )
            raise
        break
    if descriptor is None or temporary_name is None or temporary_identity is None:
        raise LeviewError(f"unable to reserve temporary output for {target_name}")
    try:
        handle = os.fdopen(descriptor, "wb")
        descriptor = None
        try:
            handle.write(payload)
            handle.flush()
            os.fchmod(handle.fileno(), mode)
            os.fsync(handle.fileno())
            if not named_entry_matches(
                directory_descriptor,
                temporary_name,
                temporary_identity,
            ):
                raise LeviewError(
                    f"temporary output identity changed before publishing {target_name}"
                )
            os.replace(
                temporary_name,
                target_name,
                src_dir_fd=directory_descriptor,
                dst_dir_fd=directory_descriptor,
            )
            temporary_name = None
            try:
                published_metadata = os.stat(
                    target_name,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise LeviewError(
                    f"published output identity changed for {target_name}; "
                    "publication outcome requires manual inspection"
                ) from error
            if filesystem_identity(published_metadata) != temporary_identity:
                raise LeviewError(
                    f"published output identity changed for {target_name}; "
                    "publication outcome requires manual inspection"
                )
        except (NotImplementedError, TypeError) as error:
            raise LeviewError("secure directory-relative replacement is unavailable") from error
        finally:
            close_owned_handles([handle], f"temporary output {target_name} cleanup")
        try:
            os.fsync(directory_descriptor)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.EROFS}:
                raise
    except Exception as error:
        if temporary_name is not None:
            raise LeviewError(
                f"{error}; cleanup intentionally skipped for temporary output "
                f"{temporary_name}"
            ) from error
        raise
    finally:
        if descriptor is not None:
            close_owned_descriptors(
                [descriptor],
                f"temporary output {target_name} cleanup",
            )


class ArtifactDirectory:
    """A review folder anchored to one trusted repository directory descriptor."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.repository, self.slug = artifact_coordinates(self.folder)
        self.repository_identity: tuple[int, int] | None = None
        self.repository_descriptor: int | None = None
        self.repository_bindings: list[tuple[int, str, tuple[int, int]]] = []
        self.lreview_descriptor: int | None = None
        self.folder_descriptor: int | None = None
        self.lreview_identity: tuple[int, int] | None = None
        self.folder_identity: tuple[int, int] | None = None
        self.git_entry_identity: tuple[int, int] | None = None
        self.git_entry_state: tuple[int, int, int, int, int] | None = None
        self.git_directory_descriptor: int | None = None
        self.git_directory_bindings: list[tuple[int, str, tuple[int, int]]] = []
        self.git_commondir_state: tuple[int, int, int, int, int] | None = None
        self.git_commondir_absent = False
        self.common_directory_descriptor: int | None = None
        self.common_directory_bindings: list[tuple[int, str, tuple[int, int]]] = []
        self.git_object_descriptor: int | None = None
        self.git_object_identity: tuple[int, int] | None = None
        self.review_descriptor: int | None = None
        self.review_bindings: list[tuple[int, str, tuple[int, int]]] = []
        self.review_initial_state: tuple[int, int, int, int, int] | None = None

    def __enter__(self) -> "ArtifactDirectory":
        try:
            (
                self.repository,
                self.repository_descriptor,
                self.repository_bindings,
            ) = open_absolute_directory_bindings(
                self.repository,
                "review artifact repository",
            )
            self.repository_identity = filesystem_identity(
                os.fstat(self.repository_descriptor)
            )
        except BaseException as error:
            self.close()
            if isinstance(error, LeviewError):
                raise
            if isinstance(error, OSError):
                raise LeviewError("unable to open the review artifact repository") from error
            raise
        try:
            self.lreview_descriptor = open_directory_at(
                self.repository_descriptor, "lreview", "repository lreview root"
            )
            self.folder_descriptor = open_directory_at(
                self.lreview_descriptor,
                self.slug,
                f"review artifact lreview/{self.slug}",
            )
            self.lreview_identity = filesystem_identity(
                os.fstat(self.lreview_descriptor)
            )
            self.folder_identity = filesystem_identity(os.fstat(self.folder_descriptor))
            self.verify_current_identity("review artifact")
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(
        self,
        exception_type: object,
        _exception: object,
        _traceback: object,
    ) -> None:
        try:
            if exception_type is None:
                self.verify_review_json("review artifact operation completion")
        finally:
            self.close()

    def close(self) -> None:
        try:
            self.release_review_json()
        finally:
            descriptors: set[int] = set()
            for attribute in (
                "git_object_descriptor",
                "common_directory_descriptor",
                "git_directory_descriptor",
            ):
                descriptor = getattr(self, attribute)
                if descriptor is not None:
                    descriptors.add(descriptor)
                    setattr(self, attribute, None)
            for bindings in (
                self.common_directory_bindings,
                self.git_directory_bindings,
            ):
                descriptors.update(parent for parent, _name, _identity in bindings)
                bindings.clear()
            for attribute in (
                "folder_descriptor",
                "lreview_descriptor",
                "repository_descriptor",
            ):
                descriptor = getattr(self, attribute)
                if descriptor is not None:
                    descriptors.add(descriptor)
                    setattr(self, attribute, None)
            descriptors.update(
                parent for parent, _name, _identity in self.repository_bindings
            )
            self.repository_bindings.clear()
            close_owned_descriptors(descriptors, "review artifact cleanup")

    def retain_review_json(
        self,
        descriptor: int,
        bindings: list[tuple[int, str, tuple[int, int]]],
        initial_state: tuple[int, int, int, int, int],
    ) -> None:
        """Retain the exact review.json selection for the enclosing operation."""
        if (
            self.review_descriptor is not None
            or self.review_bindings
            or self.review_initial_state is not None
        ):
            raise LeviewError("review.json is already retained for this operation")
        self.review_descriptor = descriptor
        self.review_bindings = bindings
        self.review_initial_state = initial_state

    def release_review_json(self) -> None:
        """Release a retained review.json descriptor and every logical-name binding."""
        descriptor = self.review_descriptor
        bindings = self.review_bindings
        self.review_descriptor = None
        self.review_bindings = []
        self.review_initial_state = None
        descriptors = [descriptor] if descriptor is not None else []
        descriptors.extend(parent for parent, _name, _identity in bindings)
        close_owned_descriptors(descriptors, "retained review.json cleanup")

    def verify_review_json(self, context: str) -> None:
        """Require retained review.json content and its logical name to remain unchanged."""
        if self.review_descriptor is None:
            if self.review_bindings or self.review_initial_state is not None:
                raise LeviewError(f"{context}: retained review.json state is incomplete")
            return
        if self.review_initial_state is None:
            raise LeviewError(f"{context}: retained review.json state is incomplete")
        self.verify_path_bindings(self.review_bindings, f"{context} review.json")
        try:
            current_state = stable_file_state(os.fstat(self.review_descriptor))
        except OSError as error:
            raise LeviewError(f"{context}: retained review.json descriptor changed") from error
        if current_state != self.review_initial_state:
            raise LeviewError(f"{context}: review.json changed during the operation")

    def verify_current_identity(self, context: str) -> None:
        """Require the repository path and artifact names to still bind opened inodes."""
        if (
            self.repository_descriptor is None
            or self.lreview_descriptor is None
            or self.folder_descriptor is None
            or self.repository_identity is None
            or self.lreview_identity is None
            or self.folder_identity is None
        ):
            raise LeviewError(f"{context}: review artifact descriptor is not open")
        try:
            repository_metadata = os.fstat(self.repository_descriptor)
            lreview_metadata = os.stat(
                "lreview",
                dir_fd=self.repository_descriptor,
                follow_symlinks=False,
            )
            folder_metadata = os.stat(
                self.slug,
                dir_fd=self.lreview_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            raise LeviewError(
                f"{context}: review artifact path changed during the operation"
            ) from error
        self.verify_path_bindings(self.repository_bindings, context)
        if (
            filesystem_identity(repository_metadata) != self.repository_identity
            or filesystem_identity(lreview_metadata) != self.lreview_identity
            or filesystem_identity(folder_metadata) != self.folder_identity
        ):
            raise LeviewError(
                f"{context}: review artifact path changed during the operation"
            )
        self.verify_review_json(context)
        self.verify_git_identity(context)

    def require_folder_descriptor(self) -> int:
        if self.folder_descriptor is None:
            raise LeviewError("review artifact descriptor is not open")
        return self.folder_descriptor

    @staticmethod
    def verify_path_bindings(
        bindings: list[tuple[int, str, tuple[int, int]]],
        context: str,
    ) -> None:
        """Require every logical path component to retain its opened inode."""
        for parent_descriptor, name, expected_identity in bindings:
            try:
                metadata = os.stat(
                    name,
                    dir_fd=parent_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise LeviewError(
                    f"{context}: artifact path changed during the operation"
                ) from error
            if filesystem_identity(metadata) != expected_identity:
                raise LeviewError(
                    f"{context}: artifact path changed during the operation"
                )

    @staticmethod
    def close_path_bindings(
        bindings: list[tuple[int, str, tuple[int, int]]],
    ) -> None:
        close_owned_descriptors(
            (parent_descriptor for parent_descriptor, _name, _identity in bindings),
            "path-binding cleanup",
        )

    def ensure_git_object_descriptor(self, context: str) -> int:
        """Open and retain the selected repository's Git object-store binding."""
        if self.git_object_descriptor is not None:
            self.verify_git_identity(context)
            return self.git_object_descriptor
        if self.repository_descriptor is None:
            raise LeviewError(f"{context}: repository descriptor is not open")

        git_directory_descriptor: int | None = None
        common_directory_descriptor: int | None = None
        object_descriptor: int | None = None
        git_bindings: list[tuple[int, str, tuple[int, int]]] = []
        common_bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            try:
                entry_metadata = os.stat(
                    ".git",
                    dir_fd=self.repository_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise LeviewError(
                    f"{context}: repository does not expose a usable .git entry"
                ) from error

            git_entry_state: tuple[int, int, int, int, int] | None = None
            if stat.S_ISDIR(entry_metadata.st_mode):
                git_directory_descriptor = open_directory_at(
                    self.repository_descriptor,
                    ".git",
                    f"{context} .git directory",
                )
                git_entry_identity = filesystem_identity(
                    os.fstat(git_directory_descriptor)
                )
                git_directory_path = self.repository / ".git"
            elif stat.S_ISREG(entry_metadata.st_mode):
                payload, git_entry_identity, git_entry_state = read_stable_regular_at(
                    self.repository_descriptor,
                    ".git",
                    f"{context} .git file",
                )
                git_directory_path = metadata_pointer_path(
                    payload,
                    b"gitdir: ",
                    self.repository,
                    f"{context} .git file",
                )
                (
                    git_directory_path,
                    git_directory_descriptor,
                    git_bindings,
                ) = open_absolute_directory_bindings(
                    git_directory_path,
                    f"{context} git directory",
                )
            else:
                raise LeviewError(
                    f"{context}: .git must be a directory or regular gitdir file"
                )

            assert git_directory_descriptor is not None
            try:
                commondir_metadata = os.stat(
                    "commondir",
                    dir_fd=git_directory_descriptor,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                commondir_metadata = None
            except OSError as error:
                raise LeviewError(f"{context}: unable to inspect commondir") from error

            if commondir_metadata is None:
                common_directory_descriptor = git_directory_descriptor
                common_directory_path = git_directory_path
                commondir_state = None
                commondir_absent = True
            else:
                payload, _commondir_identity, commondir_state = read_stable_regular_at(
                    git_directory_descriptor,
                    "commondir",
                    f"{context} commondir",
                )
                common_directory_path = metadata_pointer_path(
                    payload,
                    b"",
                    git_directory_path,
                    f"{context} commondir",
                )
                (
                    common_directory_path,
                    common_directory_descriptor,
                    common_bindings,
                ) = open_absolute_directory_bindings(
                    common_directory_path,
                    f"{context} common Git directory",
                )
                commondir_absent = False

            assert common_directory_descriptor is not None
            object_descriptor = open_directory_at(
                common_directory_descriptor,
                "objects",
                f"{context} Git object directory",
            )
            object_identity = filesystem_identity(os.fstat(object_descriptor))

            self.git_entry_identity = git_entry_identity
            self.git_entry_state = git_entry_state
            self.git_directory_descriptor = git_directory_descriptor
            self.git_directory_bindings = git_bindings
            self.git_commondir_state = commondir_state
            self.git_commondir_absent = commondir_absent
            self.common_directory_descriptor = common_directory_descriptor
            self.common_directory_bindings = common_bindings
            self.git_object_descriptor = object_descriptor
            self.git_object_identity = object_identity
            git_directory_descriptor = None
            common_directory_descriptor = None
            object_descriptor = None
            git_bindings = []
            common_bindings = []
            self.verify_git_identity(context)
            return self.git_object_descriptor
        finally:
            descriptors = {
                descriptor
                for descriptor in (
                    object_descriptor,
                    common_directory_descriptor,
                    git_directory_descriptor,
                )
                if descriptor is not None
            }
            descriptors.update(
                parent for parent, _name, _identity in (*git_bindings, *common_bindings)
            )
            close_owned_descriptors(descriptors, f"{context} Git binding cleanup")

    def verify_git_identity(self, context: str) -> None:
        """Recheck every Git metadata name used by complete-review validation."""
        if self.git_object_descriptor is None:
            return
        if (
            self.repository_descriptor is None
            or self.git_entry_identity is None
            or self.git_directory_descriptor is None
            or self.common_directory_descriptor is None
            or self.git_object_identity is None
        ):
            raise LeviewError(f"{context}: Git metadata binding is incomplete")
        try:
            entry_metadata = os.stat(
                ".git",
                dir_fd=self.repository_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            raise LeviewError(f"{context}: Git metadata path changed") from error
        if filesystem_identity(entry_metadata) != self.git_entry_identity:
            raise LeviewError(f"{context}: Git metadata path changed")
        if (
            self.git_entry_state is not None
            and stable_file_state(entry_metadata) != self.git_entry_state
        ):
            raise LeviewError(f"{context}: .git file changed during validation")

        self.verify_path_bindings(self.git_directory_bindings, context)
        self.verify_path_bindings(self.common_directory_bindings, context)
        try:
            commondir_metadata = os.stat(
                "commondir",
                dir_fd=self.git_directory_descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            commondir_metadata = None
        except OSError as error:
            raise LeviewError(f"{context}: commondir path changed") from error
        if self.git_commondir_absent:
            if commondir_metadata is not None:
                raise LeviewError(f"{context}: commondir appeared during validation")
        elif (
            commondir_metadata is None
            or self.git_commondir_state is None
            or stable_file_state(commondir_metadata) != self.git_commondir_state
        ):
            raise LeviewError(f"{context}: commondir changed during validation")

        try:
            object_metadata = os.stat(
                "objects",
                dir_fd=self.common_directory_descriptor,
                follow_symlinks=False,
            )
            opened_object_metadata = os.fstat(self.git_object_descriptor)
        except OSError as error:
            raise LeviewError(f"{context}: Git object directory changed") from error
        if (
            filesystem_identity(object_metadata) != self.git_object_identity
            or filesystem_identity(opened_object_metadata) != self.git_object_identity
        ):
            raise LeviewError(f"{context}: Git object directory changed")

    def open_regular(
        self,
        value: str,
        context: str,
        *,
        required_parent: str | None = None,
    ) -> tuple[int, list[tuple[int, str, tuple[int, int]]]]:
        """Open one regular file and retain bindings for every logical component."""
        canonical = relative_path(value, f"{context}.artifact")
        parts = PurePosixPath(canonical).parts
        if required_parent is not None:
            parent_parts = PurePosixPath(
                relative_path(required_parent, f"{context}.required_parent")
            ).parts
            if len(parts) <= len(parent_parts) or parts[: len(parent_parts)] != parent_parts:
                raise LeviewError(
                    f"{context}: artifact escapes the {required_parent}/ area: {value}"
                )
        cursor = os.dup(self.require_folder_descriptor())
        bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            for part in parts[:-1]:
                next_descriptor, next_identity = open_directory_identity_at(
                    cursor, part, f"{context} artifact parent {part}"
                )
                bindings.append((cursor, part, next_identity))
                cursor = next_descriptor
            flags = (
                os.O_RDONLY
                | getattr(os, "O_BINARY", 0)
                | getattr(os, "O_CLOEXEC", 0)
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_NONBLOCK", 0)
            )
            try:
                descriptor = os.open(parts[-1], flags, dir_fd=cursor)
            except OSError as error:
                if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                    raise LeviewError(
                        f"{context}: artifact must not be a symlink: {value}"
                    ) from error
                if error.errno == errno.ENOENT:
                    raise LeviewError(f"{context}: missing artifact {value}") from error
                raise LeviewError(f"{context}: unable to open artifact {value}") from error
            try:
                metadata = os.fstat(descriptor)
                if not stat.S_ISREG(metadata.st_mode):
                    raise LeviewError(f"{context}: artifact must be a regular file: {value}")
                bindings.append(
                    (cursor, parts[-1], filesystem_identity(metadata))
                )
                cursor = -1
                self.verify_path_bindings(bindings, context)
                return descriptor, bindings
            except BaseException:
                close_owned_descriptors(
                    [descriptor],
                    f"{context} artifact descriptor cleanup",
                )
                raise
        except BaseException:
            self.close_path_bindings(bindings)
            raise
        finally:
            if cursor >= 0:
                close_owned_descriptors([cursor], f"{context} cursor cleanup")

    def open_or_create_directory(self, name: str, context: str) -> int:
        if not name or "/" in name or "\\" in name or name in {".", ".."}:
            raise LeviewError(f"{context} must be one directory component")
        descriptor = self.require_folder_descriptor()
        try:
            os.mkdir(name, 0o755, dir_fd=descriptor)
        except FileExistsError:
            pass
        except OSError as error:
            raise LeviewError(f"unable to create {context}") from error
        child = open_directory_at(descriptor, name, context)
        try:
            self.verify_open_child(name, child, context)
            return child
        except BaseException:
            close_owned_descriptors([child], f"{context} child cleanup")
            raise

    def verify_open_child(self, name: str, descriptor: int, context: str) -> None:
        """Require one direct child name to retain the inode behind ``descriptor``."""
        try:
            named = os.stat(
                name,
                dir_fd=self.require_folder_descriptor(),
                follow_symlinks=False,
            )
            opened = os.fstat(descriptor)
        except OSError as error:
            raise LeviewError(f"{context}: artifact path changed during the operation") from error
        if filesystem_identity(named) != filesystem_identity(opened):
            raise LeviewError(f"{context}: artifact path changed during the operation")

    def regular_file_exists(self, value: str, context: str) -> bool:
        """Check one logical file without following any path component."""
        canonical = relative_path(value, f"{context}.artifact")
        parts = PurePosixPath(canonical).parts
        cursor = os.dup(self.require_folder_descriptor())
        bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            for part in parts[:-1]:
                next_descriptor, next_identity = open_directory_identity_at(
                    cursor, part, f"{context} artifact parent {part}"
                )
                bindings.append((cursor, part, next_identity))
                cursor = next_descriptor
            try:
                metadata = os.stat(
                    parts[-1],
                    dir_fd=cursor,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                self.verify_path_bindings(bindings, context)
                self.verify_current_identity(context)
                return False
            except OSError as error:
                raise LeviewError(f"{context}: unable to inspect artifact {value}") from error
            if stat.S_ISLNK(metadata.st_mode):
                raise LeviewError(f"{context}: artifact must not be a symlink: {value}")
            if not stat.S_ISREG(metadata.st_mode):
                raise LeviewError(f"{context}: artifact must be a regular file: {value}")
            bindings.append(
                (cursor, parts[-1], filesystem_identity(metadata))
            )
            cursor = -1
            self.verify_path_bindings(bindings, context)
            self.verify_current_identity(context)
            return True
        finally:
            descriptors = {
                parent_descriptor
                for parent_descriptor, _name, _identity in bindings
            }
            if cursor >= 0:
                descriptors.add(cursor)
            bindings.clear()
            close_owned_descriptors(descriptors, f"{context} existence-check cleanup")

    def atomic_write(self, value: str, payload: bytes, mode: int) -> None:
        canonical = relative_path(value, "generated output path")
        parts = PurePosixPath(canonical).parts
        cursor = os.dup(self.require_folder_descriptor())
        bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            for part in parts[:-1]:
                next_descriptor, next_identity = open_directory_identity_at(
                    cursor, part, f"generated output parent {part}"
                )
                bindings.append((cursor, part, next_identity))
                cursor = next_descriptor
            self.verify_path_bindings(bindings, "generated output")
            atomic_write_at(cursor, parts[-1], payload, mode)
            self.verify_path_bindings(bindings, "generated output")
        finally:
            descriptors = {cursor}
            descriptors.update(
                parent_descriptor
                for parent_descriptor, _name, _identity in bindings
            )
            bindings.clear()
            close_owned_descriptors(descriptors, "generated output cleanup")


class TextArtifactBudget:
    """Cache referenced text while bounding unique validation work."""

    def __init__(self, access: ArtifactDirectory | None = None) -> None:
        self.access = access
        self.content: dict[str, str] = {}
        self.states: dict[str, tuple[int, int, int, int, int]] = {}
        self.total_bytes = 0


def strict_object(value: Any, expected: set[str], context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LeviewError(f"{context} must be an object")
    actual = set(value)
    missing = sorted(expected - actual)
    unknown = sorted(actual - expected)
    if missing:
        raise LeviewError(f"{context} is missing fields: {', '.join(missing)}")
    if unknown:
        raise LeviewError(f"{context} has unknown fields: {', '.join(unknown)}")
    return value


def clean_text(value: Any, context: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise LeviewError(f"{context} must be a string")
    if not allow_empty and not value.strip():
        raise LeviewError(f"{context} must not be empty")
    if "\r" in value:
        raise LeviewError(f"{context} must use LF newlines")
    for character in value:
        codepoint = ord(character)
        if character in "\n\t":
            continue
        if codepoint < 32 or codepoint == 127:
            raise LeviewError(f"{context} contains an unsupported control character")
        if codepoint > 127:
            raise LeviewError(f"{context} must be ASCII-clean")
    if value.count("\n") > MAX_TEXT_LINES:
        raise LeviewError(f"{context} contains more than {MAX_TEXT_LINES} lines")
    return value


def single_line_text(value: Any, context: str, *, allow_empty: bool = False) -> str:
    result = clean_text(value, context, allow_empty=allow_empty)
    if "\n" in result or "\t" in result:
        raise LeviewError(f"{context} must be a single line")
    if result != result.strip():
        raise LeviewError(f"{context} must not have leading or trailing whitespace")
    return result


def string_list(value: Any, context: str) -> list[str]:
    if not isinstance(value, list):
        raise LeviewError(f"{context} must be an array")
    return [clean_text(item, f"{context}[{index}]") for index, item in enumerate(value)]


def single_line_string_list(value: Any, context: str) -> list[str]:
    if not isinstance(value, list):
        raise LeviewError(f"{context} must be an array")
    return [
        single_line_text(item, f"{context}[{index}]")
        for index, item in enumerate(value)
    ]


def relative_path(value: Any, context: str) -> str:
    path_text = single_line_text(value, context)
    if "\\" in path_text:
        raise LeviewError(f"{context} must use forward slashes")
    path = PurePosixPath(path_text)
    windows_path = PureWindowsPath(path_text)
    if (
        path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or ".." in path.parts
        or not path.parts
    ):
        raise LeviewError(f"{context} must be a relative non-traversing path")
    if any(part in {"", "."} for part in path.parts):
        raise LeviewError(f"{context} contains an invalid path segment")
    if path_text != path.as_posix():
        raise LeviewError(f"{context} must use a canonical relative path")
    return path_text


def normalized_marker(value: str) -> str:
    """Normalize declared metadata for conservative recovery-placeholder detection."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def is_recovery_marker(value: str) -> bool:
    normalized = normalized_marker(value)
    return any(
        normalized == marker
        or normalized.startswith(marker + "-")
        or normalized.endswith("-" + marker)
        or f"-{marker}-" in normalized
        for marker in RECOVERY_MODEL_MARKERS
    )


def is_recovery_substitution(value: str) -> bool:
    """Reject missing-metadata prose without rejecting a concrete fallback rationale."""
    normalized = normalized_marker(value)
    markers = (
        "historical-metadata",
        "identifier-not-exposed",
        "metadata-not-available",
        "metadata-not-retained",
        "metadata-unavailable",
        "missing",
        "not-preserved",
        "not-recorded",
        "not-retained",
        "not-exposed",
        "redacted",
        "lost",
        "unspecified",
        "unknown",
    )
    return any(
        normalized == marker
        or normalized.startswith(marker + "-")
        or normalized.endswith("-" + marker)
        or f"-{marker}-" in normalized
        for marker in markers
    )


def require_exact_none_section(value: str, context: str) -> None:
    """Require the raw canonical ``None.`` sentinel with only empty boundary lines."""
    lines = value.split("\n")
    start = 0
    end = len(lines)
    while start < end and lines[start] == "":
        start += 1
    while end > start and lines[end - 1] == "":
        end -= 1
    if end - start != 1 or lines[start] != "None.":
        raise LeviewError(f"{context} must say exact `None.`")


def validate_declared_auditor_metadata(
    model: str,
    reasoning_effort: str,
    substitution: str,
    context: str,
    *,
    require_known_effort: bool = False,
) -> None:
    """Validate declared orchestration metadata without claiming provider attestation."""
    if (
        is_recovery_marker(model)
        or MODEL_ID_RE.fullmatch(model) is None
    ):
        raise LeviewError(
            f"a complete review requires a structured declared model identifier for {context}"
        )
    if (
        (require_known_effort and reasoning_effort not in KNOWN_REASONING_EFFORTS)
        or is_recovery_marker(reasoning_effort)
        or REASONING_EFFORT_ID_RE.fullmatch(reasoning_effort) is None
    ):
        requirement = "a known" if require_known_effort else "an exact structured"
        raise LeviewError(
            f"a complete review requires {requirement} declared reasoning effort for {context}"
        )
    if substitution != "none" and (
        len(substitution) < 20 or is_recovery_substitution(substitution)
    ):
        raise LeviewError(
            f"a complete review requires an exact substitution disclosure for {context}"
        )


def gpt_model_version(value: str) -> tuple[int, int] | None:
    """Parse a declared GPT selection for the primary-reviewer version policy."""
    match = re.search(r"(?:^|[-/])gpt-([0-9]+)(?:\.([0-9]+))?(?:[-./]|$)", value)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2) or "0")


def pinned_digest(value: str, context: str) -> str:
    match = PINNED_REF_RE.fullmatch(value)
    if not match:
        raise LeviewError(
            f"{context} must be <ref>@<40-character Git SHA or 64-character snapshot digest>"
        )
    return match.group("digest")


def validate_pinned_revisions(
    folder: Path,
    base_ref: str,
    head_ref: str,
    *,
    access: ArtifactDirectory | None = None,
) -> None:
    """Resolve Git pins and require a Git base pin to be the actual merge base."""
    repository = access.repository if access is not None else folder.parent.parent.resolve(strict=True)
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor("pinned revision validation")
        if access is not None
        else None
    )
    base_digest = pinned_digest(base_ref, "review.base")
    head_digest = pinned_digest(head_ref, "review.head")
    git_digests = [digest for digest in (base_digest, head_digest) if len(digest) == 40]
    with isolated_git_metadata(
        repository,
        repository_descriptor,
        object_descriptor,
    ) as (git_dir, environment, pass_fds):
        for digest in git_digests:
            try:
                result = run_git(
                    [f"--git-dir={git_dir}", "cat-file", "-e", f"{digest}^{{commit}}"],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise LeviewError("unable to resolve a pinned Git revision") from error
            if result.returncode != 0:
                raise LeviewError(f"pinned Git revision is not an available commit: {digest}")

        if len(base_digest) == 40 and len(head_digest) == 40:
            try:
                merge_base = run_git(
                    [f"--git-dir={git_dir}", "merge-base", base_digest, head_digest],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise LeviewError("unable to calculate the pinned merge base") from error
            if merge_base.returncode != 0:
                raise LeviewError("pinned base and head do not have a resolvable merge base")
            if merge_base.stdout.strip() != base_digest:
                raise LeviewError("review.base must pin the actual merge-base commit")


def parse_numstat(payload: bytes) -> tuple[int, int, int]:
    """Parse bounded NUL-delimited Git numstat output, including rename records."""
    if len(payload) > MAX_SOURCE_DIFF_BYTES:
        raise LeviewError("local Git diff statistics exceed the safety limit")
    fields = payload.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    changed_files = 0
    additions = 0
    deletions = 0
    index = 0
    while index < len(fields):
        parts = fields[index].split(b"\t", 2)
        if len(parts) != 3:
            raise LeviewError("local Git diff statistics are malformed")
        added, deleted, path = parts
        index += 1
        if not path:
            if index + 1 >= len(fields) or not fields[index] or not fields[index + 1]:
                raise LeviewError("local Git rename statistics are malformed")
            index += 2
        for raw_count, label in ((added, "addition"), (deleted, "deletion")):
            if raw_count == b"-":
                count = 0
            elif raw_count.isdigit():
                count = int(raw_count)
            else:
                raise LeviewError(f"local Git {label} statistics are malformed")
            if label == "addition":
                additions += count
            else:
                deletions += count
        changed_files += 1
        if changed_files > MAX_DURABLE_ARTIFACTS * 100:
            raise LeviewError("local Git diff contains too many changed files")
    return changed_files, additions, deletions


def _github_provider_binding_sensitive_result(
    review: dict[str, Any],
    github: dict[str, Any],
    *,
    github_provider: GitHubProviderClient | None = None,
) -> str | None:
    """Check one provider binding while confining response and client references."""
    try:
        if type(review) is not dict or type(github) is not dict:
            return "GitHub target metadata is malformed"
        owner = github["owner"]
        repository = github["repository"]
        number = github["number"]
        expected_repository = review["repository"]
        expected_url = review["target_url"]
        expected_base_sha = github["base_tip_sha"]
        expected_head_sha = github["head_sha"]
        expected_changed_files = github["changed_files"]
        expected_additions = github["additions"]
        expected_deletions = github["deletions"]
        if (
            not valid_github_owner(owner)
            or not valid_github_repository(repository)
            or type(number) is not int
            or number < 1
            or type(expected_repository) is not str
            or type(expected_url) is not str
            or type(expected_base_sha) is not str
            or re.fullmatch(r"[0-9a-f]{40}", expected_base_sha) is None
            or type(expected_head_sha) is not str
            or re.fullmatch(r"[0-9a-f]{40}", expected_head_sha) is None
            or type(expected_changed_files) is not int
            or expected_changed_files < 0
            or type(expected_additions) is not int
            or expected_additions < 0
            or type(expected_deletions) is not int
            or expected_deletions < 0
        ):
            return "GitHub target metadata is malformed"
    except Exception:
        return "GitHub target metadata is malformed"

    provider = (
        fetch_github_pull_metadata if github_provider is None else github_provider
    )
    try:
        metadata = provider(owner, repository, number)
    except Exception as error:
        return _safe_github_provider_exception(error)

    try:
        if type(metadata) is not dict:
            return "GitHub provider response must be a JSON object"
        base = metadata.get("base")
        if type(base) is not dict:
            return "GitHub provider response base must be an object"
        base_repository = base.get("repo")
        if type(base_repository) is not dict:
            return "GitHub provider response base.repo must be an object"
        head = metadata.get("head")
        if type(head) is not dict:
            return "GitHub provider response head must be an object"

        full_name = base_repository.get("full_name")
        response_number = metadata.get("number")
        html_url = metadata.get("html_url")
        base_sha = base.get("sha")
        head_sha = head.get("sha")
        changed_files = metadata.get("changed_files")
        additions = metadata.get("additions")
        deletions = metadata.get("deletions")
        if type(full_name) is not str or type(html_url) is not str:
            return "GitHub provider response identity fields must be strings"
        if base_sha is not None and type(base_sha) is not str:
            return "GitHub provider response base.sha must be a string or null"
        if head_sha is not None and type(head_sha) is not str:
            return "GitHub provider response head.sha must be a string or null"
        observed = {
            "base.repo.full_name": single_line_text(
                full_name,
                "GitHub provider response base.repo.full_name",
            ),
            "number": exact_int(
                response_number,
                "GitHub provider response number",
                minimum=1,
            ),
            "html_url": single_line_text(
                html_url,
                "GitHub provider response html_url",
            ),
            "base.sha": nullable_git_sha(
                base_sha,
                "GitHub provider response base.sha",
            ),
            "head.sha": nullable_git_sha(
                head_sha,
                "GitHub provider response head.sha",
            ),
            "changed_files": exact_int(
                changed_files,
                "GitHub provider response changed_files",
            ),
            "additions": exact_int(
                additions,
                "GitHub provider response additions",
            ),
            "deletions": exact_int(
                deletions,
                "GitHub provider response deletions",
            ),
        }
    except LeviewError as error:
        if len(error.args) == 1 and type(error.args[0]) is str:
            return error.args[0]
        return "GitHub provider response is malformed"
    except Exception:
        return "GitHub provider response is malformed"

    expected = {
        "base.repo.full_name": expected_repository,
        "number": number,
        "html_url": expected_url,
        "base.sha": expected_base_sha,
        "head.sha": expected_head_sha,
        "changed_files": expected_changed_files,
        "additions": expected_additions,
        "deletions": expected_deletions,
    }
    for field, expected_value in expected.items():
        if observed[field] != expected_value:
            return f"live GitHub PR metadata mismatch for {field}"
    return None


def _github_provider_binding_result(
    review: dict[str, Any],
    github: dict[str, Any],
    *,
    github_provider: GitHubProviderClient | None = None,
) -> str | object | None:
    """Collapse sensitive injected-provider failures before public validation."""
    try:
        return _github_provider_binding_sensitive_result(
            review,
            github,
            github_provider=github_provider,
        )
    except KeyboardInterrupt:
        return _GITHUB_PROVIDER_INTERRUPTED
    except BaseException:
        return "GitHub provider verification transport failed"


def validate_github_provider_binding(
    review: dict[str, Any],
    github: dict[str, Any],
    *,
    github_provider: GitHubProviderClient | None = None,
) -> None:
    """Bind declared PR identity and revisions to live GitHub provider data."""
    try:
        failure = _github_provider_binding_result(
            review,
            github,
            github_provider=github_provider,
        )
    except Exception:
        failure = "GitHub provider verification transport failed"

    # Keep provider objects, response projections, and review content out of the
    # traceback frames attached to any public certification failure.
    review = {}
    github = {}
    github_provider = None
    if failure is _GITHUB_PROVIDER_INTERRUPTED:
        failure = None
        _raise_sanitized_github_provider_interrupt()
    if failure is not None:
        _raise_sanitized_github_provider_error(failure)


def validate_github_target_binding(
    folder: Path,
    review: dict[str, Any],
    github: dict[str, Any],
    *,
    access: ArtifactDirectory | None = None,
) -> None:
    """Bind complete PR metadata to locally available immutable Git objects."""
    base_digest = pinned_digest(review["base"], "review.base")
    head_digest = pinned_digest(review["head"], "review.head")
    base_tip_sha = github["base_tip_sha"]
    remote_head_sha = github["head_sha"]
    if remote_head_sha != head_digest:
        raise LeviewError("review.head must equal review.target.github.head_sha")
    repository = access.repository if access is not None else folder.parent.parent.resolve(strict=True)
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor("GitHub target validation")
        if access is not None
        else None
    )
    with isolated_git_metadata(
        repository,
        repository_descriptor,
        object_descriptor,
    ) as (git_dir, environment, pass_fds):
        for digest in (base_tip_sha, remote_head_sha):
            try:
                exists = run_git(
                    [f"--git-dir={git_dir}", "cat-file", "-e", f"{digest}^{{commit}}"],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise LeviewError("unable to resolve retained GitHub target revisions") from error
            if exists.returncode != 0:
                raise LeviewError(
                    f"retained GitHub target revision is not locally available: {digest}"
                )
        try:
            merge_base = run_git(
                [f"--git-dir={git_dir}", "merge-base", base_tip_sha, remote_head_sha],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
                env=environment,
                pass_fds=pass_fds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LeviewError("unable to bind the remote base tip to the local merge base") from error
        if merge_base.returncode != 0 or merge_base.stdout.strip() != base_digest:
            raise LeviewError(
                "review.base must equal merge-base(remote base tip, remote head)"
            )
        command = [
            git_executable(),
            "-c",
            "color.ui=false",
            "-c",
            "core.quotePath=true",
            "-c",
            "core.attributesFile=",
            "-c",
            "core.bare=true",
            "-c",
            "diff.renames=true",
            "--literal-pathspecs",
            f"--git-dir={git_dir}",
            "diff",
            "--numstat",
            "-z",
            "--no-ext-diff",
            "--no-textconv",
            "--find-renames",
            "--ignore-submodules=none",
            base_digest,
            remote_head_sha,
        ]
        try:
            stats_returncode, stats_payload, _stats_size = run_git_streaming_stdout(
                command,
                environment=environment,
                pass_fds=pass_fds,
                timeout=30,
                output_limit=MAX_SOURCE_DIFF_BYTES,
                limit_message="local Git diff statistics exceed the safety limit",
                timeout_message="local Git diff statistics calculation timed out",
            )
        except OSError as error:
            raise LeviewError("unable to calculate local Git diff statistics") from error
        if stats_returncode != 0:
            raise LeviewError("unable to calculate local Git diff statistics")
    local_stats = parse_numstat(stats_payload)
    retained_stats = (
        github["changed_files"],
        github["additions"],
        github["deletions"],
    )
    if local_stats != retained_stats:
        raise LeviewError(
            "local Git diff statistics do not match retained GitHub target metadata "
            f"(local={local_stats}, retained={retained_stats})"
        )


def canonical_source_diff_command(
    isolated_git_dir: Path,
    base_digest: str,
    head_digest: str,
) -> list[str]:
    """Return the config- and attribute-neutral canonical diff command."""
    return [
        git_executable(),
        "-c",
        "color.ui=false",
        "-c",
        "core.quotePath=true",
        "-c",
        "core.attributesFile=",
        "-c",
        "core.bare=true",
        "-c",
        "diff.mnemonicPrefix=false",
        "-c",
        "diff.noprefix=false",
        "-c",
        "diff.renames=false",
        "-c",
        "diff.algorithm=myers",
        "-c",
        "diff.submodule=short",
        "-c",
        "diff.suppressBlankEmpty=false",
        "--literal-pathspecs",
        f"--git-dir={isolated_git_dir}",
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--no-renames",
        "--diff-algorithm=myers",
        "--no-indent-heuristic",
        "--unified=3",
        "--inter-hunk-context=0",
        "--output-indicator-new=+",
        "--output-indicator-old=-",
        "--output-indicator-context= ",
        "--submodule=short",
        "--ignore-submodules=none",
        "--abbrev=40",
        "-O",
        os.devnull,
        "--full-index",
        "--binary",
        base_digest,
        head_digest,
    ]


def canonical_source_diff_environment() -> dict[str, str]:
    """Return a host-neutral base environment for read-only Git commands."""
    environment = {
        "LANG": "C",
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    # Windows process creation needs the system root even though the complete
    # remote-preparation workflow is Linux-only. Never carry provider, loader,
    # proxy, credential, HOME/XDG, PATH, or locale controls from the parent.
    if os.name == "nt":
        for key in ("SystemRoot", "WINDIR"):
            value = os.environ.get(key)
            if value and "\0" not in value:
                environment[key] = value
    return environment


def descriptor_directory_path(descriptor: int, context: str) -> str:
    """Return a child-process path that remains bound to an opened directory."""
    for prefix in ("/proc/self/fd", "/dev/fd"):
        if Path(prefix).is_dir():
            return f"{prefix}/{descriptor}"
    raise LeviewError(f"{context}: this platform cannot expose an inherited directory fd")


def git_object_directory(
    repository: Path,
    repository_descriptor: int | None = None,
) -> Path:
    """Resolve the repository object store without inheriting Git control variables."""
    repository_argument = str(repository)
    pass_fds: tuple[int, ...] = ()
    if repository_descriptor is not None:
        repository_argument = descriptor_directory_path(
            repository_descriptor,
            "repository object lookup",
        )
        pass_fds = (repository_descriptor,)
    try:
        result = run_git(
            [
                "-C",
                repository_argument,
                "rev-parse",
                "--path-format=absolute",
                "--git-path",
                "objects",
            ],
            check=False,
            capture_output=True,
            timeout=10,
            env=canonical_source_diff_environment(),
            pass_fds=pass_fds,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LeviewError("unable to resolve the repository object store") from error
    raw_path = result.stdout.rstrip(b"\n")
    if result.returncode != 0 or not raw_path or b"\n" in raw_path or b"\0" in raw_path:
        raise LeviewError("unable to resolve the repository object store")
    try:
        object_directory = Path(os.fsdecode(raw_path)).resolve(strict=True)
    except (OSError, ValueError) as error:
        raise LeviewError("unable to resolve the repository object store") from error
    if not object_directory.is_dir():
        raise LeviewError("repository object store is not a directory")
    return object_directory


@contextmanager
def isolated_git_metadata(
    repository: Path,
    repository_descriptor: int | None = None,
    object_descriptor: int | None = None,
) -> Iterator[tuple[Path, dict[str, str], tuple[int, ...]]]:
    """Expose objects through retained private metadata, never a mutable temp path."""
    owned_object_descriptor: int | None = None
    if object_descriptor is None:
        object_directory = git_object_directory(repository, repository_descriptor)
        try:
            owned_object_descriptor = os.open(
                object_directory,
                secure_directory_flags(),
            )
        except OSError as error:
            raise LeviewError("unable to open the repository object store") from error
        object_descriptor = owned_object_descriptor
    try:
        object_path = descriptor_directory_path(
            object_descriptor,
            "repository object store",
        )
        with trusted_system_temp_root() as (temp_root_descriptor, _temp_root_path):
            metadata_name: str | None = None
            metadata_descriptor: int | None = None
            metadata_identity: tuple[int, int] | None = None
            refs_descriptor: int | None = None
            refs_identity: tuple[int, int] | None = None
            refs_state: tuple[int, int, int, int, int] | None = None
            head_descriptor: int | None = None
            head_identity: tuple[int, int] | None = None
            head_state: tuple[int, int, int, int, int] | None = None
            metadata_state: tuple[int, int, int, int, int] | None = None
            verify_metadata: Callable[[], None] | None = None
            try:
                for _attempt in range(128):
                    candidate = f"leview-git-metadata-{secrets.token_hex(16)}"
                    try:
                        os.mkdir(candidate, 0o700, dir_fd=temp_root_descriptor)
                    except FileExistsError:
                        continue
                    except OSError as error:
                        raise LeviewError(
                            "unable to create private isolated Git metadata"
                        ) from error
                    metadata_name = candidate
                    created_metadata = os.stat(
                        candidate,
                        dir_fd=temp_root_descriptor,
                        follow_symlinks=False,
                    )
                    metadata_identity = filesystem_identity(created_metadata)
                    metadata_descriptor, opened_metadata_identity = open_directory_identity_at(
                        temp_root_descriptor,
                        candidate,
                        "isolated Git metadata directory",
                    )
                    if opened_metadata_identity != metadata_identity or not named_entry_matches(
                        temp_root_descriptor,
                        candidate,
                        metadata_identity,
                    ):
                        raise LeviewError(
                            "isolated Git metadata directory changed during creation"
                        )
                    os.fchmod(metadata_descriptor, 0o700)
                    private_metadata = os.fstat(metadata_descriptor)
                    if (
                        not stat.S_ISDIR(private_metadata.st_mode)
                        or private_metadata.st_uid != os.geteuid()
                        or stat.S_IMODE(private_metadata.st_mode) != 0o700
                    ):
                        raise LeviewError(
                            "isolated Git metadata directory is not private"
                        )
                    break
                if (
                    metadata_name is None
                    or metadata_descriptor is None
                    or metadata_identity is None
                ):
                    raise LeviewError("unable to reserve private isolated Git metadata")

                os.mkdir("refs", 0o700, dir_fd=metadata_descriptor)
                created_refs = os.stat(
                    "refs",
                    dir_fd=metadata_descriptor,
                    follow_symlinks=False,
                )
                refs_identity = filesystem_identity(created_refs)
                refs_descriptor, opened_refs_identity = open_directory_identity_at(
                    metadata_descriptor,
                    "refs",
                    "isolated Git refs directory",
                )
                if opened_refs_identity != refs_identity:
                    raise LeviewError("isolated Git refs binding changed during creation")
                os.fchmod(refs_descriptor, 0o700)
                refs_metadata = os.fstat(refs_descriptor)
                if (
                    not stat.S_ISDIR(refs_metadata.st_mode)
                    or refs_metadata.st_uid != os.geteuid()
                    or stat.S_IMODE(refs_metadata.st_mode) != 0o700
                ):
                    raise LeviewError("isolated Git refs directory is not private")
                refs_state = stable_file_state(refs_metadata)

                head_descriptor = os.open(
                    "HEAD",
                    os.O_RDWR
                    | os.O_CREAT
                    | os.O_EXCL
                    | getattr(os, "O_CLOEXEC", 0)
                    | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                    dir_fd=metadata_descriptor,
                )
                opened_head_metadata = os.fstat(head_descriptor)
                head_identity = filesystem_identity(opened_head_metadata)
                created_head = os.stat(
                    "HEAD",
                    dir_fd=metadata_descriptor,
                    follow_symlinks=False,
                )
                if filesystem_identity(created_head) != head_identity:
                    raise LeviewError("isolated Git HEAD binding changed during creation")
                head_payload = b"ref: refs/heads/leview-neutral\n"
                offset = 0
                while offset < len(head_payload):
                    written = os.write(head_descriptor, head_payload[offset:])
                    if written <= 0:
                        raise LeviewError("unable to initialize isolated Git HEAD")
                    offset += written
                os.fchmod(head_descriptor, 0o600)
                head_metadata = os.fstat(head_descriptor)
                if (
                    not stat.S_ISREG(head_metadata.st_mode)
                    or head_metadata.st_uid != os.geteuid()
                    or head_metadata.st_nlink != 1
                    or stat.S_IMODE(head_metadata.st_mode) != 0o600
                    or head_metadata.st_size != len(head_payload)
                    or os.pread(head_descriptor, len(head_payload) + 1, 0) != head_payload
                ):
                    raise LeviewError("isolated Git HEAD is not a private exact file")
                head_state = stable_file_state(head_metadata)
                metadata_state = stable_file_state(os.fstat(metadata_descriptor))

                def verify_retained_metadata() -> None:
                    assert metadata_name is not None
                    assert metadata_descriptor is not None
                    assert metadata_identity is not None
                    assert metadata_state is not None
                    assert refs_descriptor is not None
                    assert refs_identity is not None
                    assert refs_state is not None
                    assert head_descriptor is not None
                    assert head_identity is not None
                    assert head_state is not None
                    current_metadata = os.fstat(metadata_descriptor)
                    if (
                        not stat.S_ISDIR(current_metadata.st_mode)
                        or current_metadata.st_uid != os.geteuid()
                        or stat.S_IMODE(current_metadata.st_mode) != 0o700
                    ):
                        raise LeviewError("isolated Git metadata directory is not private")
                    if not named_entry_matches(
                        temp_root_descriptor,
                        metadata_name,
                        metadata_identity,
                    ):
                        raise LeviewError(
                            "isolated Git metadata directory binding changed"
                        )
                    if stable_file_state(current_metadata) != metadata_state:
                        raise LeviewError("isolated Git metadata directory changed")
                    current_refs = os.fstat(refs_descriptor)
                    if not named_entry_matches(
                        metadata_descriptor,
                        "refs",
                        refs_identity,
                    ) or (
                        not stat.S_ISDIR(current_refs.st_mode)
                        or current_refs.st_uid != os.geteuid()
                        or stat.S_IMODE(current_refs.st_mode) != 0o700
                        or stable_file_state(current_refs) != refs_state
                    ):
                        raise LeviewError("isolated Git refs binding changed")
                    current_head = os.fstat(head_descriptor)
                    if not named_entry_matches(
                        metadata_descriptor,
                        "HEAD",
                        head_identity,
                    ) or (
                        not stat.S_ISREG(current_head.st_mode)
                        or current_head.st_uid != os.geteuid()
                        or current_head.st_nlink != 1
                        or stat.S_IMODE(current_head.st_mode) != 0o600
                        or current_head.st_size != len(head_payload)
                        or stable_file_state(current_head) != head_state
                        or os.pread(head_descriptor, len(head_payload) + 1, 0)
                        != head_payload
                    ):
                        raise LeviewError("isolated Git HEAD binding changed")
                    names: list[str] = []
                    with os.scandir(metadata_descriptor) as entries:
                        for entry in entries:
                            if len(names) == 2:
                                raise LeviewError("isolated Git metadata contents changed")
                            names.append(entry.name)
                    if sorted(names) != ["HEAD", "refs"]:
                        raise LeviewError("isolated Git metadata contents changed")

                verify_metadata = verify_retained_metadata
                verify_metadata()
                git_dir = Path(
                    descriptor_directory_path(
                        metadata_descriptor,
                        "isolated Git metadata directory",
                    )
                )
                environment = canonical_source_diff_environment()
                environment["GIT_OBJECT_DIRECTORY"] = object_path
                pass_fds = tuple(dict.fromkeys((object_descriptor, metadata_descriptor)))
                yield git_dir, environment, pass_fds
            finally:
                pending_error = sys.exc_info()[1]
                failures: list[BaseException] = []

                def attempt(action: Callable[[], None]) -> None:
                    try:
                        action()
                    except BaseException as error:
                        failures.append(error)

                if verify_metadata is not None:
                    attempt(verify_metadata)
                if metadata_descriptor is not None and head_identity is not None:
                    def remove_head() -> None:
                        if not named_entry_matches(
                            metadata_descriptor,
                            "HEAD",
                            head_identity,
                        ):
                            raise LeviewError(
                                "isolated Git HEAD cleanup skipped after binding change"
                            )
                        os.unlink("HEAD", dir_fd=metadata_descriptor)

                    attempt(remove_head)
                if metadata_descriptor is not None and refs_identity is not None:
                    def remove_refs() -> None:
                        if not named_entry_matches(
                            metadata_descriptor,
                            "refs",
                            refs_identity,
                        ):
                            raise LeviewError(
                                "isolated Git refs cleanup skipped after binding change"
                            )
                        os.rmdir("refs", dir_fd=metadata_descriptor)

                    attempt(remove_refs)
                descriptors = [
                    descriptor
                    for descriptor in (
                        head_descriptor,
                        refs_descriptor,
                        metadata_descriptor,
                    )
                    if descriptor is not None
                ]
                attempt(
                    lambda: close_owned_descriptors(
                        descriptors,
                        "isolated Git metadata descriptor cleanup",
                    )
                )
                metadata_descriptor = None
                refs_descriptor = None
                head_descriptor = None
                if metadata_name is not None and metadata_identity is not None:
                    def remove_metadata() -> None:
                        if not named_entry_matches(
                            temp_root_descriptor,
                            metadata_name,
                            metadata_identity,
                        ):
                            raise LeviewError(
                                "isolated Git metadata cleanup skipped after binding change"
                            )
                        os.rmdir(metadata_name, dir_fd=temp_root_descriptor)

                    attempt(remove_metadata)
                if failures:
                    if pending_error is None:
                        raise failures[0]
                    add_note = getattr(pending_error, "add_note", None)
                    if callable(add_note):
                        add_note(
                            "isolated Git metadata cleanup: "
                            f"{len(failures)} cleanup operation(s) also failed"
                        )
    finally:
        if owned_object_descriptor is not None:
            close_owned_descriptors(
                [owned_object_descriptor],
                "isolated Git object-store cleanup",
            )


def run_git_streaming_stdout(
    command: list[str],
    *,
    environment: Mapping[str, str],
    pass_fds: tuple[int, ...],
    timeout: float,
    output_limit: int,
    limit_message: str,
    timeout_message: str,
    destination: BinaryIO | None = None,
) -> tuple[int, bytes, int]:
    """Run exact trusted Git argv with deadline-aware, bounded stdout streaming."""
    trusted_git = git_executable()
    if not command or command[0] != trusted_git or not os.path.isabs(command[0]):
        raise LeviewError("streaming Git command does not use the trusted executable")
    expected_environment = canonical_source_diff_environment()
    object_path = environment.get("GIT_OBJECT_DIRECTORY")
    if object_path is not None:
        expected_environment["GIT_OBJECT_DIRECTORY"] = object_path
    if dict(environment) != expected_environment:
        raise LeviewError("streaming Git command environment is not the exact allowlist")

    process_timeout = reserve_git_timeout(timeout)
    process: subprocess.Popen[bytes] | None = None
    selector: selectors.BaseSelector | None = None
    output = bytearray()
    output_size = 0

    def terminate_and_reap() -> None:
        if process is None:
            return
        pending_error = sys.exc_info()[1]
        first_error: BaseException | None = None
        failures = 0

        def record(error: BaseException) -> None:
            nonlocal first_error, failures
            failures += 1
            if first_error is None:
                first_error = error

        try:
            returncode = process.returncode
        except BaseException as error:
            record(error)
            returncode = 0
        if returncode is not None:
            if first_error is not None and pending_error is None:
                raise first_error
            return
        # Keep the leader unreaped while signaling its private process group, so
        # its PID/PGID cannot be reused between TERM and KILL. Descendants that
        # ignore TERM must not retain the stdout pipe or outlive validation.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except BaseException as error:
            record(error)
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except BaseException as error:
            record(error)
        reaped = False
        for _attempt in range(2):
            try:
                process.wait(timeout=1)
                reaped = True
                break
            except BaseException as error:
                record(error)
        if not reaped:
            try:
                reaped = process.poll() is not None
            except BaseException as error:
                record(error)
        if not reaped:
            record(LeviewError("streaming Git child could not be reaped"))
        if first_error is None:
            return
        if pending_error is None:
            raise first_error
        add_note = getattr(pending_error, "add_note", None)
        if callable(add_note):
            add_note(
                f"streaming Git termination: {failures} cleanup operation(s) also failed"
            )

    try:
        process = subprocess.Popen(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=dict(environment),
            umask=0o077,
            pass_fds=tuple(dict.fromkeys(pass_fds)),
            start_new_session=True,
        )
        deadline = time.monotonic() + process_timeout
        assert process.stdout is not None
        descriptor = process.stdout.fileno()
        os.set_blocking(descriptor, False)
        selector = selectors.DefaultSelector()
        selector.register(descriptor, selectors.EVENT_READ)
        eof = False
        while not eof:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, process_timeout)
            events = selector.select(min(remaining, 0.25))
            if not events:
                continue
            for _key, _mask in events:
                try:
                    chunk = os.read(descriptor, 64 * 1024)
                except BlockingIOError:
                    continue
                if not chunk:
                    eof = True
                    selector.unregister(descriptor)
                    break
                if len(chunk) > output_limit - output_size:
                    raise LeviewError(limit_message)
                output_size += len(chunk)
                if destination is None:
                    output.extend(chunk)
                else:
                    destination.write(chunk)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, process_timeout)
        returncode = process.wait(timeout=remaining)
        return returncode, bytes(output), output_size
    except subprocess.TimeoutExpired as error:
        terminate_and_reap()
        raise LeviewError(timeout_message) from error
    except BaseException:
        terminate_and_reap()
        raise
    finally:
        actions: list[Callable[[], None]] = []
        if selector is not None:
            actions.append(selector.close)
        if process is not None and process.stdout is not None:
            actions.append(process.stdout.close)
        run_cleanup_actions(actions, "streaming Git process-output cleanup")


def require_git_commit_objects(
    repository: Path,
    pins: tuple[tuple[str, str], ...],
    context: str,
    *,
    repository_descriptor: int | None = None,
    object_descriptor: int | None = None,
) -> None:
    """Require every named pinned object to exist and have Git commit type."""
    try:
        with isolated_git_metadata(
            repository,
            repository_descriptor,
            object_descriptor,
        ) as (git_dir, environment, pass_fds):
            for label, digest in pins:
                result = run_git(
                    [f"--git-dir={git_dir}", "cat-file", "-t", digest],
                    check=False,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
                if result.returncode != 0 or result.stdout.strip() != b"commit":
                    raise LeviewError(
                        f"{context} requires {label} to identify an available "
                        "Git commit"
                    )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LeviewError(
            f"{context} could not inspect the pinned Git commits"
        ) from error


def stream_canonical_source_diff(
    repository: Path,
    base_digest: str,
    head_digest: str,
    destination: BinaryIO,
    *,
    repository_descriptor: int | None = None,
    object_descriptor: int | None = None,
) -> int:
    """Stream bounded canonical diff bytes into ``destination`` and return their size."""
    with isolated_git_metadata(
        repository,
        repository_descriptor,
        object_descriptor,
    ) as (git_dir, environment, pass_fds):
        command = canonical_source_diff_command(git_dir, base_digest, head_digest)
        try:
            return_code, _output, expected_size = run_git_streaming_stdout(
                command,
                environment=environment,
                pass_fds=pass_fds,
                timeout=30,
                output_limit=MAX_SOURCE_DIFF_BYTES,
                limit_message=(
                    f"canonical pinned diff exceeds {MAX_SOURCE_DIFF_BYTES} bytes"
                ),
                timeout_message="canonical pinned source.diff generation timed out",
                destination=destination,
            )
        except OSError as error:
            raise LeviewError("unable to generate the canonical pinned source.diff") from error
        if return_code != 0:
            raise LeviewError("unable to generate the canonical pinned source.diff")
        return expected_size


def validate_source_diff(
    folder: Path,
    base_ref: str,
    head_ref: str,
    *,
    access: ArtifactDirectory | None = None,
) -> None:
    """Require the bounded raw diff to match the canonical pinned Git diff byte-for-byte."""
    pin_message = (
        "source.diff validation requires review.base and review.head to pin "
        "40-character Git commit SHAs"
    )
    try:
        base_digest = pinned_digest(base_ref, "review.base")
        head_digest = pinned_digest(head_ref, "review.head")
    except LeviewError as error:
        raise LeviewError(pin_message) from error
    if len(base_digest) != 40 or len(head_digest) != 40:
        raise LeviewError(pin_message)

    repository = access.repository if access is not None else artifact_coordinates(folder)[0]
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor("source.diff validation")
        if access is not None
        else None
    )
    require_git_commit_objects(
        repository,
        (("review.base", base_digest), ("review.head", head_digest)),
        "source.diff validation",
        repository_descriptor=repository_descriptor,
        object_descriptor=object_descriptor,
    )

    with opened_artifact(
        folder, "source.diff", "source.diff validation", access=access
    ) as actual:
        try:
            source_metadata = os.fstat(actual.fileno())
            source_size = source_metadata.st_size
        except OSError as error:
            raise LeviewError("source.diff validation could not inspect source.diff") from error
        if source_size > MAX_SOURCE_DIFF_BYTES:
            raise LeviewError(
                f"source.diff exceeds {MAX_SOURCE_DIFF_BYTES} bytes"
            )
        with trusted_temporary_file() as expected:
            if access is not None:
                access.verify_current_identity("source.diff validation")
            expected_size = stream_canonical_source_diff(
                repository,
                base_digest,
                head_digest,
                expected,
                repository_descriptor=repository_descriptor,
                object_descriptor=object_descriptor,
            )
            if access is not None:
                access.verify_current_identity("source.diff validation")
            if expected_size != source_size:
                raise LeviewError("source.diff does not match the canonical pinned Git diff")
            expected.seek(0)
            while True:
                expected_chunk = expected.read(1024 * 1024)
                actual_chunk = actual.read(1024 * 1024)
                if expected_chunk != actual_chunk:
                    raise LeviewError(
                        "source.diff does not match the canonical pinned Git diff"
                    )
                if not expected_chunk:
                    break
            if stable_file_state(os.fstat(actual.fileno())) != stable_file_state(
                source_metadata
            ):
                raise LeviewError("source.diff changed while it was being validated")


@contextmanager
def opened_artifact(
    folder: Path,
    value: str,
    context: str,
    *,
    required_parent: str | None = None,
    access: ArtifactDirectory | None = None,
) -> Iterator[BinaryIO]:
    """Yield a contained regular file opened through one trusted directory chain."""
    if access is None:
        with ArtifactDirectory(folder) as owned_access:
            with opened_artifact(
                folder,
                value,
                context,
                required_parent=required_parent,
                access=owned_access,
            ) as handle:
                yield handle
            owned_access.verify_current_identity(context)
        return
    descriptor, bindings = access.open_regular(
        value,
        context,
        required_parent=required_parent,
    )
    try:
        handle = os.fdopen(descriptor, "rb")
        descriptor = -1
        try:
            yield handle
            access.verify_path_bindings(bindings, context)
        finally:
            close_owned_handles([handle], f"{context} artifact handle cleanup")
        access.verify_current_identity(context)
    finally:
        descriptors = {
            parent_descriptor
            for parent_descriptor, _name, _identity in bindings
        }
        if descriptor >= 0:
            descriptors.add(descriptor)
        bindings.clear()
        close_owned_descriptors(descriptors, f"{context} artifact cleanup")


def validate_required_parent(value: str, required_parent: str | None, context: str) -> str:
    """Return a canonical relative path and enforce its logical artifact area."""
    canonical = relative_path(value, f"{context}.artifact")
    if required_parent is not None:
        parent = relative_path(required_parent, f"{context}.required_parent")
        parts = PurePosixPath(canonical).parts
        parent_parts = PurePosixPath(parent).parts
        if len(parts) <= len(parent_parts) or parts[: len(parent_parts)] != parent_parts:
            raise LeviewError(
                f"{context}: artifact escapes the {required_parent}/ area: {value}"
            )
    return canonical


def required_text_artifact(
    folder: Path,
    value: str,
    context: str,
    *,
    required_parent: str | None = None,
    budget: TextArtifactBudget | None = None,
) -> str:
    canonical = validate_required_parent(value, required_parent, context)
    if budget is not None and canonical in budget.content:
        with opened_artifact(
            folder,
            canonical,
            context,
            required_parent=required_parent,
            access=budget.access,
        ) as handle:
            try:
                current_state = stable_file_state(os.fstat(handle.fileno()))
            except OSError as error:
                raise LeviewError(
                    f"{context}: unable to inspect cached artifact {value}"
                ) from error
            if current_state != budget.states[canonical]:
                raise LeviewError(
                    f"{context}: cached artifact changed during validation: {value}"
                )
        return budget.content[canonical]
    if budget is not None and len(budget.content) >= MAX_REFERENCED_TEXT_ARTIFACTS:
        raise LeviewError(
            f"{context}: review references more than "
            f"{MAX_REFERENCED_TEXT_ARTIFACTS} unique text artifacts"
        )
    artifact_access = budget.access if budget is not None else None
    with opened_artifact(
        folder,
        canonical,
        context,
        required_parent=required_parent,
        access=artifact_access,
    ) as handle:
        try:
            metadata = os.fstat(handle.fileno())
            size = metadata.st_size
        except OSError as error:
            raise LeviewError(f"{context}: unable to inspect artifact {value}") from error
        if size > MAX_TEXT_ARTIFACT_BYTES:
            raise LeviewError(
                f"{context}: {value} exceeds the {MAX_TEXT_ARTIFACT_BYTES}-byte text limit"
            )
        if budget is not None and budget.total_bytes + size > MAX_REFERENCED_TEXT_BYTES:
            raise LeviewError(
                f"{context}: referenced text exceeds the "
                f"{MAX_REFERENCED_TEXT_BYTES}-byte aggregate limit"
            )
        read_limit = MAX_TEXT_ARTIFACT_BYTES + 1
        if budget is not None:
            read_limit = min(
                read_limit,
                MAX_REFERENCED_TEXT_BYTES - budget.total_bytes + 1,
            )
        try:
            raw = handle.read(read_limit)
        except OSError as error:
            raise LeviewError(f"{context}: unable to read artifact {value}") from error
        if stable_file_state(os.fstat(handle.fileno())) != stable_file_state(metadata):
            raise LeviewError(f"{context}: artifact changed while being read: {value}")
    if len(raw) > MAX_TEXT_ARTIFACT_BYTES:
        raise LeviewError(
            f"{context}: {value} exceeds the {MAX_TEXT_ARTIFACT_BYTES}-byte text limit"
        )
    if budget is not None and budget.total_bytes + len(raw) > MAX_REFERENCED_TEXT_BYTES:
        raise LeviewError(
            f"{context}: referenced text exceeds the "
            f"{MAX_REFERENCED_TEXT_BYTES}-byte aggregate limit"
        )
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise LeviewError(f"{context}: {value} must be UTF-8 text") from error
    clean_text(content, f"{context}.{value}")
    if budget is not None:
        budget.content[canonical] = content
        budget.states[canonical] = stable_file_state(metadata)
        budget.total_bytes += len(raw)
    return content


def validate_artifact_manifest(value: Any) -> list[str]:
    """Validate the canonical exhaustive list of authored durable artifacts."""
    if not isinstance(value, list):
        raise LeviewError("review.artifact_manifest must be an array")
    if len(value) > MAX_DURABLE_ARTIFACTS:
        raise LeviewError(
            f"review.artifact_manifest may contain at most {MAX_DURABLE_ARTIFACTS} paths"
        )
    manifest = [
        relative_path(path, f"review.artifact_manifest[{index}]")
        for index, path in enumerate(value)
    ]
    if manifest != sorted(set(manifest)):
        raise LeviewError(
            "review.artifact_manifest must be unique and sorted bytewise"
        )
    forbidden = sorted(set(manifest) & GENERATED_OR_CORE_ARTIFACTS)
    if forbidden:
        raise LeviewError(
            "review.artifact_manifest must exclude generated/core artifacts: "
            + ", ".join(forbidden)
        )
    return manifest


def validate_manifest_coverage(
    folder: Path,
    manifest: list[str],
    snapshot: dict[str, tuple[str, tuple[int, int, int, int, int]]],
    budget: TextArtifactBudget,
) -> None:
    """Require exact authored-file coverage and bounded ASCII/LF text for each entry."""
    files = {path for path, (kind, _state) in snapshot.items() if kind == "file"}
    directories = {
        path for path, (kind, _state) in snapshot.items() if kind == "directory"
    }
    authored_files = files - GENERATED_OR_CORE_ARTIFACTS
    manifest_set = set(manifest)
    if authored_files != manifest_set:
        missing = sorted(authored_files - manifest_set)
        absent = sorted(manifest_set - authored_files)
        details: list[str] = []
        if missing:
            details.append("unmanifested: " + ", ".join(missing))
        if absent:
            details.append("not on disk: " + ", ".join(absent))
        raise LeviewError("artifact manifest is not exact (" + "; ".join(details) + ")")

    for directory in sorted(directories):
        parts = PurePosixPath(directory).parts
        if parts[0] not in ALLOWED_ARTIFACT_DIRECTORIES:
            raise LeviewError(f"artifact tree contains an unknown directory: {directory}")
        if len(parts) > 1 and not any(
            path.startswith(directory + "/") for path in files
        ):
            raise LeviewError(f"artifact tree contains an unknown empty directory: {directory}")

    for path in manifest:
        required_text_artifact(folder, path, "artifact manifest", budget=budget)


def ignored_markdown_ranges(value: str) -> list[tuple[int, int]]:
    """Return fenced-code and HTML-comment ranges that cannot define structure."""
    ranges = markdown_fenced_ranges(value)
    ranges.extend(
        (match.start(), match.end())
        for match in re.finditer(r"(?s)<!--.*?(?:-->|\Z)", value)
    )
    ranges.sort()
    merged: list[tuple[int, int]] = []
    for start, end in ranges:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def markdown_position_ignored(position: int, ranges: list[tuple[int, int]]) -> bool:
    low = 0
    high = len(ranges)
    while low < high:
        middle = (low + high) // 2
        start, end = ranges[middle]
        if position < start:
            high = middle
        elif position >= end:
            low = middle + 1
        else:
            return True
    return False


class VisibleHTMLExtractor(HTMLParser):
    """Collect rendered text while suppressing hidden raw-HTML containers in one pass."""

    ALWAYS_HIDDEN = {"details", "head", "script", "style", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[tuple[str, bool]] = []
        self.hidden_roots = 0
        self.output: list[str] = []

    @staticmethod
    def element_is_hidden(tag: str, attrs: list[tuple[str, str | None]]) -> bool:
        attributes = {name.lower(): value for name, value in attrs}
        if tag in VisibleHTMLExtractor.ALWAYS_HIDDEN or "hidden" in attributes:
            return True
        aria_hidden = (attributes.get("aria-hidden") or "").strip().lower()
        if aria_hidden == "true":
            return True
        style = (attributes.get("style") or "").lower()
        return re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", style) is not None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        hidden_root = self.element_is_hidden(tag, attrs)
        self.elements.append((tag, hidden_root))
        if hidden_root:
            self.hidden_roots += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # A hidden self-closing element has no visible body; ordinary tags add no text.
        del tag, attrs

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.elements) - 1, -1, -1):
            if self.elements[index][0] != tag:
                continue
            removed = self.elements[index:]
            del self.elements[index:]
            self.hidden_roots -= sum(hidden for _name, hidden in removed)
            return

    def handle_data(self, data: str) -> None:
        if self.hidden_roots == 0:
            self.output.append(data)


def visible_markdown(value: str) -> str:
    """Return exactly the text produced by the supported Markdown renderer."""
    return substantive_markdown_text(value)


def substantive_markdown_text(value: str) -> str:
    """Return text produced by the supported Markdown renderer, without link-only syntax."""
    extractor = VisibleHTMLExtractor()
    extractor.feed(render_markdown_blocks(value))
    extractor.close()
    return "".join(extractor.output).strip()


RAW_HTML_START_RE = re.compile(
    # Excluding both angle brackets is load-bearing.  If ``<`` is allowed in
    # the greedy tail, every malformed start in a value such as ``<a<a<a``
    # rescans the remainder and turns this untrusted-input gate quadratic.
    r"(?i)</?[a-z][^<>\t\n\f\r /]*(?=[\t\n\f\r />])"
)
RAW_HTML_SPECIAL_RE = re.compile(r"(?i)<!--|<\?|<!\[CDATA\[|<![A-Z]")


def reject_structural_raw_html(value: str, context: str) -> None:
    """Reject raw HTML starts outside code, including multiline and unclosed blocks."""
    validate_markdown_delimiters(value, context)
    ignored = markdown_code_ranges(value)
    ignored.sort()
    merged: list[tuple[int, int]] = []
    for start, end in ignored:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    for pattern in (RAW_HTML_START_RE, RAW_HTML_SPECIAL_RE):
        for match in pattern.finditer(value):
            if markdown_position_ignored(match.start(), merged):
                continue
            if markdown_character_is_escaped(value, match.start()):
                continue
            if pattern is RAW_HTML_START_RE and markdown_autolink_at(
                value,
                match.start(),
            ) is not None:
                continue
            raise LeviewError(
                f"{context} must not use raw HTML outside code spans or fences"
            )


def unignored_line_matches(value: str, pattern: re.Pattern[str]) -> list[re.Match[str]]:
    """Return line-oriented matches outside fenced code and HTML comments."""
    ignored_ranges = ignored_markdown_ranges(value)
    return [
        match
        for match in pattern.finditer(value)
        if not markdown_position_ignored(match.start(), ignored_ranges)
    ]


def reject_unconsumed_content(
    value: str,
    consumed: Iterable[tuple[int, int]],
    context: str,
) -> None:
    """Require every non-whitespace byte to belong to one validated grammar production."""
    cursor = 0
    for start, end in sorted(consumed):
        if start < cursor:
            continue
        if value[cursor:start].strip():
            raise LeviewError(f"{context} contains unconsumed or malformed content")
        cursor = end
    if value[cursor:].strip():
        raise LeviewError(f"{context} contains unconsumed or malformed content")


def metadata_line_ranges(value: str, keys: Iterable[str]) -> list[tuple[int, int]]:
    """Return exact line ranges for the named canonical metadata fields."""
    key_pattern = "|".join(re.escape(key) for key in keys)
    if not key_pattern:
        return []
    pattern = re.compile(rf"(?m)^- (?:{key_pattern}): .+$")
    return [(match.start(), match.end()) for match in unignored_line_matches(value, pattern)]


def require_sections(
    content: str,
    headings: Iterable[str],
    context: str,
    *,
    preamble_consumed: Iterable[tuple[int, int]] = (),
) -> dict[str, str]:
    """Require unique, ordered Markdown sections containing visible substantive text."""
    validate_markdown_text(content, context)
    expected_headings = tuple(headings)
    lines = content.splitlines()
    line_offsets: list[int] = []
    offset = 0
    for line in content.splitlines(keepends=True):
        line_offsets.append(offset)
        offset += len(line)
    if len(line_offsets) < len(lines):
        line_offsets.append(offset)
    ignored_ranges = ignored_markdown_ranges(content)
    visible_level_two = unignored_line_matches(
        content,
        re.compile(r"(?m)^##(?:[ \t].*)?$")
    )
    unexpected = [match.group(0) for match in visible_level_two if match.group(0) not in expected_headings]
    if unexpected:
        raise LeviewError(f"{context} contains unexpected section: {unexpected[0]}")
    positions: list[tuple[str, int]] = []
    previous = -1
    for heading in expected_headings:
        matches = [
            index
            for index, line in enumerate(lines)
            if line == heading
            and not markdown_position_ignored(line_offsets[index], ignored_ranges)
        ]
        if len(matches) != 1:
            raise LeviewError(f"{context} must contain {heading} exactly once")
        position = matches[0]
        if position <= previous:
            raise LeviewError(f"{context} has out-of-order section: {heading}")
        positions.append((heading, position))
        previous = position

    first_section_offset = line_offsets[positions[0][1]]
    preamble = content[:first_section_offset]
    level_one = unignored_line_matches(
        content,
        re.compile(r"(?m)^#(?:[ \t].*)?$"),
    )
    if (
        len(level_one) != 1
        or level_one[0].end() > first_section_offset
        or content[:level_one[0].start()].strip()
        or not substantive_markdown_text(level_one[0].group(0)[1:])
    ):
        raise LeviewError(f"{context} must begin with exactly one substantive H1 title")
    allowed_preamble_ranges = list(preamble_consumed)
    if any(
        start < level_one[0].end()
        or end < start
        or end > first_section_offset
        for start, end in allowed_preamble_ranges
    ):
        raise LeviewError(f"{context} has an invalid preamble grammar")
    reject_unconsumed_content(
        preamble,
        [
            (level_one[0].start(), level_one[0].end()),
            *allowed_preamble_ranges,
        ],
        f"{context} preamble",
    )

    sections: dict[str, str] = {}
    for index, (heading, start) in enumerate(positions):
        end = positions[index + 1][1] if index + 1 < len(positions) else len(lines)
        body = "\n".join(lines[start + 1:end])
        visible = substantive_markdown_text(body)
        if not visible:
            raise LeviewError(f"{context} section {heading} must not be empty")
        sections[heading] = body
    return sections


def numbered_subsections(
    value: str,
    count: int,
    context: str,
    *,
    label: str,
    allow_zero: bool = False,
) -> dict[int, str]:
    """Require exactly ``### Command/Candidate N`` subsections with visible bodies."""
    matches = unignored_line_matches(
        value,
        re.compile(rf"(?m)^### {re.escape(label)} ([1-9][0-9]*)$"),
    )
    level_three = unignored_line_matches(value, re.compile(r"(?m)^###(?:[ \t].*)?$"))
    if [(match.start(), match.end()) for match in level_three] != [
        (match.start(), match.end()) for match in matches
    ]:
        raise LeviewError(f"{context} contains an unexpected or malformed subsection")
    if count == 0:
        if matches:
            raise LeviewError(f"{context} must not contain numbered subsections")
        if not allow_zero:
            raise LeviewError(f"{context} requires numbered subsections")
        return {}
    numbers = [int(match.group(1)) for match in matches]
    expected = list(range(1, count + 1))
    if numbers != expected:
        raise LeviewError(f"{context} must contain exactly numbered subsections 1..{count}")
    if value[:matches[0].start()].strip():
        raise LeviewError(f"{context} contains content before its first numbered subsection")
    result: dict[int, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        body = value[match.end():end]
        if not substantive_markdown_text(body):
            raise LeviewError(f"{context} subsection {numbers[index]} must not be empty")
        result[numbers[index]] = body
    return result


EVIDENCE_SECTIONS = (
    "## Commands",
    "## Exit status",
    "## Output",
    "## Observation",
    "## Limitations",
)


def validate_evidence_record(
    content: str,
    commands: list[str],
    context: str,
) -> None:
    sections = require_sections(content, EVIDENCE_SECTIONS, context)
    command_sections = numbered_subsections(
        sections["## Commands"], len(commands), f"{context}.Commands", label="Command"
    )
    output_sections = numbered_subsections(
        sections["## Output"], len(commands), f"{context}.Output", label="Command"
    )
    for index, command in enumerate(commands, start=1):
        recorded_command = evidence_fenced_payload(
            command_sections[index],
            f"{context}.Commands.Command {index}",
            allowed_languages={"", "bash", "console", "sh", "shell"},
        )
        if recorded_command != command:
            raise LeviewError(f"{context}.Commands must contain exact command {index}")
        recorded_output = evidence_fenced_payload(
            output_sections[index],
            f"{context}.Output.Command {index}",
            allowed_languages={"", "console", "log", "text"},
        )
        normalized_output = re.sub(r"[^a-z0-9]+", "-", recorded_output.lower()).strip("-")
        if not recorded_output.strip() or normalized_output in {
            "clean",
            "done",
            "passed",
            "reproduced",
            "success",
            "tested",
        }:
            raise LeviewError(
                f"{context}.Output.Command {index} must contain bounded observed output"
            )

    status_value = sections["## Exit status"]
    status_body = status_value.strip("\n")
    status_line_pattern = re.compile(
        r"- Command ([1-9][0-9]*): `([0-9]{1,3})`"
    )
    if re.fullmatch(
        rf"{status_line_pattern.pattern}(?:\n{status_line_pattern.pattern})*",
        status_body,
    ) is None:
        raise LeviewError(
            f"{context}.Exit status contains unconsumed or malformed content"
        )
    status_matches = list(status_line_pattern.finditer(status_body))
    status_lines = [(match.group(1), match.group(2)) for match in status_matches]
    expected_numbers = list(range(1, len(commands) + 1))
    if [int(number) for number, _status in status_lines] != expected_numbers:
        raise LeviewError(f"{context}.Exit status must bind one status to every command")
    if any(
        int(status) > 255 or status != str(int(status))
        for _number, status in status_lines
    ):
        raise LeviewError(f"{context}.Exit status contains an invalid process exit status")

    observation = substantive_markdown_text(sections["## Observation"])
    normalized_observation = re.sub(r"[^a-z0-9]+", "-", observation.lower()).strip("-")
    if len(observation) < 12 or normalized_observation in {
        "clean",
        "done",
        "passed",
        "reproduced",
        "success",
        "tested",
    }:
        raise LeviewError(f"{context}.Observation must state the finding-specific result")


def evidence_fenced_payload(
    value: str,
    context: str,
    *,
    allowed_languages: set[str],
) -> str:
    """Return the exact payload from one standalone Markdown fence."""
    lines = value.split("\n")
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    stripped = "\n".join(lines)
    match = re.fullmatch(
        r"(?s)( {0,3})(`{3,}|~{3,})([^\n]*)\n(.*?)\n\1\2[ \t]*",
        stripped,
    )
    if match is None:
        raise LeviewError(f"{context} must contain exactly one fenced block")
    language = match.group(3)
    if language not in allowed_languages:
        raise LeviewError(f"{context} uses unsupported fence language: {language or '<empty>'}")
    return match.group(4)


def validate_round_candidates(
    sections: dict[str, str],
    candidates: int,
    context: str,
) -> int:
    if candidates == 0:
        for heading in ("## Candidates", "## Adjudication"):
            require_exact_none_section(
                sections[heading], f"{context}.{heading[3:]} when candidates is zero"
            )
        return 0
    numbered_subsections(
        sections["## Candidates"], candidates, f"{context}.Candidates", label="Candidate"
    )
    adjudications = numbered_subsections(
        sections["## Adjudication"], candidates, f"{context}.Adjudication", label="Candidate"
    )
    accepted = 0
    for number, body in adjudications.items():
        entry_context = f"{context}.Adjudication.Candidate {number}"
        verdict, verdict_position = canonical_metadata_entry(body, "Verdict", entry_context)
        reason, reason_position = canonical_metadata_entry(body, "Reason", entry_context)
        if verdict_position >= reason_position:
            raise LeviewError(f"{entry_context} fields are out of order")
        if verdict not in {"ACCEPTED", "REJECTED", "DUPLICATE", "MERGED"}:
            raise LeviewError(f"{entry_context}.Verdict is invalid")
        if len(substantive_markdown_text(reason)) < 8:
            raise LeviewError(f"{entry_context}.Reason must be substantive")
        reject_unconsumed_content(
            body,
            metadata_line_ranges(body, ("Verdict", "Reason")),
            entry_context,
        )
        if verdict == "ACCEPTED":
            accepted += 1
    return accepted


def validate_issue_accounting(
    value: str,
    findings: list[dict[str, Any]],
    expected_issues: int,
    context: str,
) -> None:
    """Bind every consolidated finding to a positive issue-unit count."""
    if not findings:
        if expected_issues != 0:
            raise LeviewError(f"{context} must say exact `None.` for a finding-free review")
        require_exact_none_section(value, f"{context} for a finding-free review")
        return
    ignored_ranges = ignored_markdown_ranges(value)
    matches = [
        match
        for match in re.finditer(
            r"(?m)^- (R[0-9]{3}): `([1-9][0-9]*)` - (.+)$",
            value,
        )
        if not markdown_position_ignored(match.start(), ignored_ranges)
    ]
    expected_ids = [finding["id"] for finding in findings]
    actual_ids = [match.group(1) for match in matches]
    if actual_ids != expected_ids:
        raise LeviewError(
            f"{context} must contain one ordered issue-count line for every finding"
        )
    if any(len(substantive_markdown_text(match.group(3))) < 8 for match in matches):
        raise LeviewError(f"{context} requires a meaningful consolidation rationale per finding")
    if sum(int(match.group(2)) for match in matches) != expected_issues:
        raise LeviewError(f"{context} issue counts must sum to review.validated_issues")
    reject_unconsumed_content(
        value,
        ((match.start(), match.end()) for match in matches),
        context,
    )


def canonical_metadata_entry(value: str, key: str, context: str) -> tuple[str, int]:
    ignored_ranges = ignored_markdown_ranges(value)
    matches = [
        (match.group(1), match.start())
        for match in re.finditer(rf"(?m)^- {re.escape(key)}: (.+)$", value)
        if not markdown_position_ignored(match.start(), ignored_ranges)
    ]
    if (
        len(matches) != 1
        or not matches[0][0]
        or matches[0][0] != matches[0][0].strip()
    ):
        raise LeviewError(f"{context} must contain exactly one {key} metadata field")
    return matches[0]


def canonical_metadata_value(value: str, key: str, context: str) -> str:
    return canonical_metadata_entry(value, key, context)[0]


BRIEF_METADATA_KEYS = (
    "Base",
    "Head",
    "Ref namespace",
    "Base ref",
    "Head ref",
    "Expected base ref SHA",
    "Expected head ref SHA",
    "Owned worktree",
    "Status command",
)


def code_metadata_value(value: str, key: str, context: str) -> str:
    """Require one metadata value to be a single exact Markdown code span."""
    match = re.fullmatch(r"`([^`\n]+)`", value)
    if match is None:
        raise LeviewError(f"{context}.{key} must be one Markdown code span")
    return match.group(1)


GIT_C_QUOTE_ESCAPES = {
    "a": 0x07,
    "b": 0x08,
    "t": 0x09,
    "n": 0x0A,
    "v": 0x0B,
    "f": 0x0C,
    "r": 0x0D,
    '"': 0x22,
    "\\": 0x5C,
}
GIT_C_QUOTE_BYTES = {value: key for key, value in GIT_C_QUOTE_ESCAPES.items()}
CANONICAL_STATUS_COMMAND = (
    "git -c color.status=false -c core.quotePath=true status --short "
    "--untracked-files=no --ignore-submodules=none"
)


def verify_complete_worktree_binding(
    worktree: str,
    *,
    namespace: str,
    base_ref: str,
    head_ref: str,
    expected_base_sha: str,
    expected_head_sha: str,
) -> str:
    """Call the exact sibling helper to authenticate and recheck one live PR run."""
    helper_path = Path(__file__).resolve().with_name("github_pr_worktree.py")
    try:
        import github_pr_worktree as helper
    except (ImportError, OSError) as error:
        raise LeviewError(
            "complete review cannot load the GitHub PR worktree verifier"
        ) from error
    try:
        loaded_path = Path(helper.__file__).resolve(strict=True)
    except (AttributeError, OSError, TypeError, ValueError) as error:
        raise LeviewError(
            "complete review cannot bind the GitHub PR worktree verifier"
        ) from error
    if loaded_path != helper_path:
        raise LeviewError(
            "complete review resolved an unexpected GitHub PR worktree verifier"
        )
    try:
        payload = helper.verify_complete_worktree(
            worktree,
            namespace=namespace,
            base_ref=base_ref,
            head_ref=head_ref,
            expected_base_sha=expected_base_sha,
            expected_head_sha=expected_head_sha,
        )
    except helper.WorktreeError as error:
        raise LeviewError(
            f"complete review GitHub PR worktree verification failed: {error}"
        ) from None
    if type(payload) is not str:
        raise LeviewError(
            "complete review GitHub PR worktree verifier returned malformed status"
        )
    return validate_status_snapshot(
        f"```text\n{payload}\n```",
        "complete review live helper status",
        windows_style=False,
    )


def valid_tracked_status_code(value: str) -> bool:
    """Accept the exact XY pairs tracked-only Git short status can emit."""
    if value in {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}:
        return True
    if value in {"??", "!!", "  "} or "U" in value:
        return False
    index, worktree = value
    if worktree in {"m", "?"}:
        return index in " MTARC"
    if index == " ":
        return worktree in "MTDRCA"
    if index == "D":
        return worktree == " "
    return index in "MTARC" and worktree in " MTD"


def canonical_git_status_path(value: bytes) -> str:
    """Encode one path exactly as Git does with ``core.quotePath=true``."""
    if not value or b"\0" in value:
        raise ValueError("Git status paths must be nonempty and NUL-free")
    needs_quotes = any(
        byte <= 0x20 or byte >= 0x7F or byte in {ord('"'), ord("\\")}
        for byte in value
    )
    if not needs_quotes:
        return value.decode("ascii")
    output = ['"']
    for byte in value:
        escaped = GIT_C_QUOTE_BYTES.get(byte)
        if escaped is not None:
            output.append("\\" + escaped)
        elif 0x20 <= byte < 0x7F:
            output.append(chr(byte))
        else:
            output.append(f"\\{byte:03o}")
    output.append('"')
    return "".join(output)


def git_status_path_bytes(value: str, context: str) -> bytes:
    """Decode one complete Git C-quoted or ordinary porcelain path token."""
    if not value:
        raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
    if not value.startswith('"'):
        if any(character in value for character in ('"', "\\", "\x00", "\n", "\r")):
            raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
        try:
            decoded = value.encode("ascii")
        except UnicodeEncodeError as error:
            raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax") from error
        if canonical_git_status_path(decoded) != value:
            raise LeviewError(f"{context} contains noncanonical porcelain-v1 path syntax")
        return decoded

    output = bytearray()
    index = 1
    while index < len(value):
        character = value[index]
        if character == '"':
            if index != len(value) - 1 or not output:
                raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
            decoded = bytes(output)
            if canonical_git_status_path(decoded) != value:
                raise LeviewError(f"{context} contains noncanonical porcelain-v1 path syntax")
            return decoded
        if character != "\\":
            output.extend(character.encode("ascii"))
            index += 1
            continue
        index += 1
        if index >= len(value):
            break
        escaped = value[index]
        if escaped in GIT_C_QUOTE_ESCAPES:
            output.append(GIT_C_QUOTE_ESCAPES[escaped])
            index += 1
            continue
        octal = value[index:index + 3]
        if len(octal) == 3 and re.fullmatch(r"[0-7]{3}", octal):
            decoded = int(octal, 8)
            if decoded == 0 or decoded > 0xFF:
                raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
            output.append(decoded)
            index += 3
            continue
        break
    raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")


def porcelain_arrow_positions(value: str) -> list[int]:
    """Find rename arrows outside Git C-quoted path tokens."""
    positions: list[int] = []
    quoted = False
    escaped = False
    index = 0
    while index < len(value):
        character = value[index]
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            index += 1
            continue
        if character == '"':
            quoted = True
            index += 1
            continue
        if value.startswith(" -> ", index):
            positions.append(index)
            index += 4
            continue
        index += 1
    return positions


def validate_git_worktree_operand(
    value: bytes,
    context: str,
    *,
    windows_style: bool = False,
) -> None:
    """Require one canonical Git worktree-relative pathname operand."""
    components = value.split(b"/")
    if (
        value.startswith(b"/")
        or value.endswith(b"/")
        or any(component in {b"", b".", b".."} for component in components)
    ):
        raise LeviewError(
            f"{context} contains an impossible worktree-relative path operand"
        )
    if windows_style:
        reserved = {b"CON", b"PRN", b"AUX", b"NUL", b"CONIN$", b"CONOUT$"}
        for component in components:
            basename = component.split(b".", 1)[0].upper()
            if b"\\" in component or b":" in component:
                raise LeviewError(
                    f"{context} contains a Windows path alias or alternate data stream"
                )
            if component.endswith((b".", b" ")):
                raise LeviewError(
                    f"{context} contains a Windows component ending in dot or space"
                )
            if basename in reserved or re.fullmatch(rb"(?:COM|LPT)[1-9]", basename):
                raise LeviewError(
                    f"{context} contains a reserved Windows device name"
                )


def validate_status_snapshot(
    value: str,
    context: str,
    *,
    windows_style: bool = False,
) -> str:
    """Require an exact tracked-only porcelain-v1 snapshot or the clean sentinel."""
    payload = evidence_fenced_payload(value, context, allowed_languages={"text"})
    if payload == "<clean>":
        return payload
    if not payload or payload != payload.strip("\n"):
        raise LeviewError(f"{context} must contain an exact nonempty status snapshot")

    identities: set[bytes] = set()
    for line in payload.splitlines():
        if len(line) < 4 or line[2] != " " or not valid_tracked_status_code(line[:2]):
            raise LeviewError(
                f"{context} contains a status code impossible for "
                f"`{CANONICAL_STATUS_COMMAND}`"
            )
        status = line[:2]
        path_text = line[3:]
        arrows = porcelain_arrow_positions(path_text)
        rename_like = "R" in status or "C" in status
        if rename_like:
            if len(arrows) != 1:
                raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
            arrow = arrows[0]
            source = git_status_path_bytes(path_text[:arrow], context)
            destination = git_status_path_bytes(path_text[arrow + 4:], context)
            operands = (source, destination)
            if source == destination:
                raise LeviewError(
                    f"{context} contains an impossible self-rename or self-copy"
                )
        else:
            if arrows:
                raise LeviewError(f"{context} contains malformed porcelain-v1 path syntax")
            operands = (git_status_path_bytes(path_text, context),)
        for identity in operands:
            validate_git_worktree_operand(
                identity,
                context,
                windows_style=windows_style,
            )
            identity_key = identity
            if windows_style:
                try:
                    identity_key = identity.decode("utf-8").casefold().encode("utf-8")
                except UnicodeError:
                    identity_key = identity.lower()
            if identity_key in identities:
                raise LeviewError(
                    f"{context} contains duplicate/conflicting status records for one path"
                )
            identities.add(identity_key)
    return payload


def validate_owned_worktree_path(value: str, context: str) -> bool:
    """Require a canonical absolute non-root POSIX, drive, or UNC worktree path."""
    single_line_text(value, context)
    if any(marker in value for marker in ("<", ">", "$", "~")):
        raise LeviewError(f"{context} must be a concrete non-root absolute path")
    if any(component in {".", ".."} for component in re.split(r"[\\/]", value)):
        raise LeviewError(f"{context} must not contain `.` or `..` path components")

    windows_style = (
        re.match(r"[A-Za-z]:[\\/]", value) is not None
        or re.match(r"[\\/]{2}[^\\/]+[\\/]+[^\\/]+", value) is not None
    )
    if windows_style:
        comparable = value.replace("/", "\\")
        lowered = comparable.casefold()
        if lowered.startswith(("\\\\?\\", "\\\\.\\", "\\??\\")):
            raise LeviewError(f"{context} must not use a Windows device namespace")
        if re.match(r"[A-Za-z]:\\", comparable):
            components = comparable[3:].split("\\")
            if ":" in comparable[2:]:
                raise LeviewError(f"{context} must not use a Windows alternate data stream")
        else:
            components = comparable[2:].split("\\")
            if ":" in comparable:
                raise LeviewError(f"{context} must not contain a colon")
        reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
        for component in components:
            basename = component.split(".", 1)[0].upper()
            if component.endswith((".", " ")):
                raise LeviewError(
                    f"{context} must not contain a Windows component ending in dot or space"
                )
            if basename in reserved or re.fullmatch(r"(?:COM|LPT)[1-9]", basename):
                raise LeviewError(f"{context} must not contain a reserved Windows device name")
        path = PureWindowsPath(value)
        canonical = str(path)
        is_non_root = path.is_absolute() and len(path.parts) > 1
    else:
        path = PurePosixPath(value)
        canonical = str(path)
        comparable = value
        is_non_root = path.is_absolute() and len(path.parts) > 1
    if not is_non_root or comparable != canonical:
        raise LeviewError(f"{context} must be a canonical concrete non-root absolute path")
    return windows_style


def validate_complete_brief(
    content: str,
    review: dict[str, Any],
    repository: Path,
    repository_descriptor: int | None = None,
    object_descriptor: int | None = None,
) -> None:
    """Bind complete-review isolation, fetch, worktree, and status provenance."""
    context = "complete review.brief.md"
    entries = {
        key: canonical_metadata_entry(content, key, context)
        for key in BRIEF_METADATA_KEYS
    }
    if [entries[key][1] for key in BRIEF_METADATA_KEYS] != sorted(
        entries[key][1] for key in BRIEF_METADATA_KEYS
    ):
        raise LeviewError(f"{context} metadata fields are out of order")
    values = {
        key: code_metadata_value(entries[key][0], key, context)
        for key in BRIEF_METADATA_KEYS
    }
    sections = require_sections(
        content,
        ("## Initial git status", "## Final git status"),
        context,
        preamble_consumed=metadata_line_ranges(content, BRIEF_METADATA_KEYS),
    )
    if values["Base"] != review["base"] or values["Head"] != review["head"]:
        raise LeviewError(f"{context} must bind the exact review.base and review.head")

    namespace_pattern = re.compile(
        rf"refs/leview/{re.escape(review['slug'])}/[a-z0-9][a-z0-9-]{{5,63}}/\Z"
    )
    namespace = values["Ref namespace"]
    if namespace_pattern.fullmatch(namespace) is None:
        raise LeviewError(f"{context}.Ref namespace is not a unique Leview run namespace")
    if values["Base ref"] != namespace + "base" or values["Head ref"] != namespace + "head":
        raise LeviewError(f"{context} base/head refs must belong to the recorded namespace")

    sha_pattern = re.compile(r"[0-9a-f]{40}\Z")
    expected_base = values["Expected base ref SHA"]
    expected_head = values["Expected head ref SHA"]
    if sha_pattern.fullmatch(expected_base) is None or sha_pattern.fullmatch(expected_head) is None:
        raise LeviewError(f"{context} expected ref SHAs must be lowercase 40-character Git SHAs")
    if expected_head != pinned_digest(review["head"], "review.head"):
        raise LeviewError(f"{context}.Expected head ref SHA must match review.head")
    github_target = review["target"]["github"]
    if (
        type(github_target) is not dict
        or expected_base != github_target.get("base_tip_sha")
    ):
        raise LeviewError(
            f"{context}.Expected base ref SHA must match the GitHub remote base tip"
        )
    try:
        metadata_context = isolated_git_metadata(
            repository,
            repository_descriptor,
            object_descriptor,
        )
        with metadata_context as (git_dir, environment, pass_fds):
            merge_base = run_git(
                [
                    f"--git-dir={git_dir}",
                    "merge-base",
                    expected_base,
                    expected_head,
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
                env=environment,
                pass_fds=pass_fds,
            )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LeviewError(f"{context} cannot resolve the recorded fetched SHAs") from error
    if (
        merge_base.returncode != 0
        or merge_base.stdout.strip() != pinned_digest(review["base"], "review.base")
    ):
        raise LeviewError(f"{context} fetched SHAs do not resolve to review.base")

    windows_style = validate_owned_worktree_path(
        values["Owned worktree"], f"{context}.Owned worktree"
    )
    if values["Status command"] != CANONICAL_STATUS_COMMAND:
        raise LeviewError(f"{context}.Status command is not canonical")
    initial_status = validate_status_snapshot(
        sections["## Initial git status"],
        f"{context}.Initial status",
        windows_style=windows_style,
    )
    final_status = validate_status_snapshot(
        sections["## Final git status"],
        f"{context}.Final status",
        windows_style=windows_style,
    )
    if initial_status != "<clean>" or final_status != "<clean>":
        raise LeviewError(
            f"{context} requires clean initial and final tracked-source snapshots"
        )
    live_status = verify_complete_worktree_binding(
        values["Owned worktree"],
        namespace=namespace,
        base_ref=values["Base ref"],
        head_ref=values["Head ref"],
        expected_base_sha=expected_base,
        expected_head_sha=expected_head,
    )
    if live_status != final_status:
        raise LeviewError(
            f"{context} final status does not match the live helper-owned worktree"
        )
    if live_status != "<clean>":
        raise LeviewError(f"{context} live helper-owned worktree must be clean")


def validate_reviewer_findings(value: str, context: str) -> list[str]:
    """Require either an explicit clean pass or structured candidate-finding blocks."""
    try:
        require_exact_none_section(value, context)
    except LeviewError:
        pass
    else:
        return []
    matches = unignored_line_matches(
        value,
        re.compile(r"(?m)^### (F[1-9][0-9]*)\. (.+)$"),
    )
    if not matches:
        raise LeviewError(
            f"{context} must contain structured ### finding blocks or exact `None.`"
        )
    level_three = unignored_line_matches(value, re.compile(r"(?m)^###(?:[ \t].*)?$"))
    if [(match.start(), match.end()) for match in level_three] != [
        (match.start(), match.end()) for match in matches
    ]:
        raise LeviewError(f"{context} contains an unexpected or malformed finding heading")
    if value[:matches[0].start()].strip():
        raise LeviewError(f"{context} contains content before its first finding")
    finding_names = [match.group(1) for match in matches]
    if finding_names != [f"F{index}" for index in range(1, len(matches) + 1)]:
        raise LeviewError(f"{context} finding IDs must be exactly F1..Fn in order")
    for index, match in enumerate(matches):
        finding_name = match.group(1)
        if len(substantive_markdown_text(match.group(2))) < 4:
            raise LeviewError(f"{context}.{finding_name} requires a meaningful short title")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        block = value[match.end():end]
        entry_context = f"{context}.{finding_name}"
        required_keys = (
            "Severity",
            "Scope",
            "Location",
            "Side",
            "Verification",
            "Finding",
            "Impact",
            "Evidence",
            "Fix direction",
            "Regression",
        )
        entries = {
            key: canonical_metadata_entry(block, key, entry_context)
            for key in required_keys
        }
        if [entries[key][1] for key in required_keys] != sorted(
            entries[key][1] for key in required_keys
        ):
            raise LeviewError(f"{entry_context} metadata fields are out of order")
        block_ignored_ranges = ignored_markdown_ranges(block)
        status_matches = [
            status_match
            for status_match in re.finditer(r"(?m)^- Status: (.+)$", block)
            if not markdown_position_ignored(status_match.start(), block_ignored_ranges)
        ]
        if len(status_matches) > 1:
            raise LeviewError(f"{entry_context} may contain at most one Status field")
        if status_matches:
            status_match = status_matches[0]
            if not (
                entries["Severity"][1] < status_match.start() < entries["Scope"][1]
            ):
                raise LeviewError(f"{entry_context}.Status must follow Severity")
            elif status_match.group(1) not in {
                "NEW",
                "RESIDUAL",
                "PRIOR-UNADDRESSED",
                "RESOLVED-CONFIRMED",
            }:
                raise LeviewError(f"{entry_context}.Status is invalid")
        severity = entries["Severity"][0]
        scope = entries["Scope"][0]
        location = entries["Location"][0]
        side = entries["Side"][0]
        verification = entries["Verification"][0]
        if scope not in {"PR-INTRODUCED", "PRE-EXISTING", "UNCLEAR"}:
            raise LeviewError(f"{context}.{finding_name}.Scope is invalid")
        if location == "REVIEW-LEVEL":
            if side != "N/A":
                raise LeviewError(f"{context}.{finding_name}.Side must be N/A at review level")
        elif re.fullmatch(r"[^\s:]+(?::[^\s:]+)*:[1-9][0-9]*", location) is None:
            raise LeviewError(f"{context}.{finding_name}.Location must be file:line")
        elif side not in {"HEAD", "BASE"}:
            raise LeviewError(f"{context}.{finding_name}.Side must be HEAD or BASE inline")
        if verification not in REVIEWER_RECORD_VERIFICATIONS:
            raise LeviewError(f"{context}.{finding_name}.Verification is invalid")
        if severity not in REVIEWER_RECORD_SEVERITIES:
            raise LeviewError(f"{context}.{finding_name}.Severity is invalid")
        for key in ("Finding", "Impact", "Evidence", "Fix direction", "Regression"):
            if len(substantive_markdown_text(entries[key][0])) < 8:
                raise LeviewError(f"{entry_context}.{key} must be substantive")
        reject_unconsumed_content(
            block,
            metadata_line_ranges(block, (*required_keys, "Status")),
            entry_context,
        )
    return finding_names


def validate_cross_review_verdicts(
    value: str,
    expected_prefix: str,
    expected_count: int,
    context: str,
) -> None:
    """Require reasoned dispositions for every relabeled opposing first-pass candidate."""
    if expected_count == 0:
        require_exact_none_section(
            value, f"{context} when the opposing pass is clean"
        )
        return
    matches = unignored_line_matches(
        value,
        re.compile(
            rf"(?m)^### ({re.escape(expected_prefix)}[1-9][0-9]*)(?:\. .+)?$"
        ),
    )
    level_three = unignored_line_matches(value, re.compile(r"(?m)^###(?:[ \t].*)?$"))
    if [(match.start(), match.end()) for match in level_three] != [
        (match.start(), match.end()) for match in matches
    ]:
        raise LeviewError(f"{context} contains an unexpected or malformed verdict heading")
    if matches and value[:matches[0].start()].strip():
        raise LeviewError(f"{context} contains content before its first verdict")
    expected_ids = [f"{expected_prefix}{index}" for index in range(1, expected_count + 1)]
    if [match.group(1) for match in matches] != expected_ids:
        raise LeviewError(f"{context} must adjudicate every opposing candidate in order")
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        block = value[match.end():end]
        entry_context = f"{context}.{match.group(1)}"
        keys = (
            "Verdict",
            "Factual reasoning",
            "Severity reasoning",
            "Scope reasoning",
            "Evidence still needed",
        )
        entries = {key: canonical_metadata_entry(block, key, entry_context) for key in keys}
        if [entries[key][1] for key in keys] != sorted(entries[key][1] for key in keys):
            raise LeviewError(f"{entry_context} metadata fields are out of order")
        if entries["Verdict"][0] not in {
            "AGREE",
            "PARTIALLY AGREE",
            "DISAGREE",
        }:
            raise LeviewError(f"{entry_context}.Verdict is invalid")
        for key in keys[1:]:
            if len(substantive_markdown_text(entries[key][0])) < 8:
                raise LeviewError(f"{entry_context}.{key} must be substantive")
        reject_unconsumed_content(
            block,
            metadata_line_ranges(block, keys),
            entry_context,
        )


ROUND_METADATA_KEYS = (
    "Auditor",
    "Role",
    "Model",
    "Reasoning effort",
    "Substitution",
    "Focus",
    "Baseline issues",
    "Known comments",
    "Candidates",
    "Adjudication",
    "Result",
)


def validate_round_record(
    content: str,
    expected: tuple[str, ...],
    context: str,
) -> dict[str, str]:
    """Validate one canonical, contradiction-free round metadata block and its sections."""
    lines = content.splitlines()
    if len(lines) < len(expected) + 3 or not lines[0].startswith("# ") or lines[1] != "":
        raise LeviewError(f"{context} must start with a heading and canonical metadata block")
    if tuple(lines[2:2 + len(expected)]) != expected:
        raise LeviewError(f"{context} has a noncanonical or contradictory metadata block")
    for key in ROUND_METADATA_KEYS:
        count = sum(line.startswith(f"- {key}:") for line in lines)
        if count != 1:
            raise LeviewError(f"{context} must contain exactly one {key} metadata field")
    return require_sections(
        content,
        ("## Sweep", "## Candidates", "## Adjudication", "## Limitations"),
        context,
        preamble_consumed=metadata_line_ranges(content, ROUND_METADATA_KEYS),
    )


def exact_int(value: Any, context: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        qualifier = "positive" if minimum == 1 else "nonnegative"
        raise LeviewError(f"{context} must be a {qualifier} integer")
    return value


def git_blob_size(
    repository: Path,
    object_name: str,
    context: str,
    *,
    missing_message: str,
    allow_missing: bool = False,
    repository_descriptor: int | None = None,
    object_descriptor: int | None = None,
) -> int | None:
    """Return one Git blob's size while enforcing the source-anchor ceiling."""
    session = current_git_validation_session()
    cache_key = (os.fspath(repository), object_descriptor, object_name)
    if session is not None and cache_key in session.blob_sizes:
        cached_size = session.blob_sizes[cache_key]
        if cached_size is None and not allow_missing:
            raise LeviewError(missing_message)
        return cached_size
    try:
        with isolated_git_metadata(
            repository,
            repository_descriptor,
            object_descriptor,
        ) as (git_dir, environment, pass_fds):
            type_result = run_git(
                [f"--git-dir={git_dir}", "cat-file", "-t", object_name],
                check=False,
                capture_output=True,
                timeout=10,
                env=environment,
                pass_fds=pass_fds,
            )
            if type_result.returncode != 0:
                if allow_missing:
                    if session is not None:
                        session.blob_sizes[cache_key] = None
                    return None
                raise LeviewError(missing_message)
            if type_result.stdout.strip() != b"blob":
                raise LeviewError(
                    f"{context}: inline source anchors must resolve to a Git blob"
                )
            size_result = run_git(
                [f"--git-dir={git_dir}", "cat-file", "-s", object_name],
                check=False,
                capture_output=True,
                timeout=10,
                env=environment,
                pass_fds=pass_fds,
            )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LeviewError(f"{context}: unable to inspect pinned source anchor") from error
    if size_result.returncode != 0:
        raise LeviewError(f"{context}: unable to inspect pinned source anchor")
    try:
        size = int(size_result.stdout.strip(), 10)
    except ValueError as error:
        raise LeviewError(f"{context}: Git returned an invalid source size") from error
    if size > MAX_SOURCE_ANCHOR_BYTES:
        raise LeviewError(
            f"{context}: source anchor exceeds {MAX_SOURCE_ANCHOR_BYTES} bytes"
        )
    if session is not None:
        session.blob_sizes[cache_key] = size
    return size


def git_blob_at_location(
    folder: Path,
    pinned_ref: str,
    path_text: str,
    line: int,
    context: str,
    *,
    access: ArtifactDirectory | None = None,
) -> None:
    """Bind a complete inline finding to an existing line at the pinned Git side."""
    line = exact_int(line, f"{context}.line", minimum=1)
    digest = pinned_digest(pinned_ref, f"{context}.pinned_ref")
    if len(digest) != 40:
        raise LeviewError(
            f"{context}: inline source anchors require a 40-character Git commit SHA"
        )
    repository = access.repository if access is not None else folder.parent.parent.resolve(strict=True)
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor(context)
        if access is not None
        else None
    )
    object_name = f"{digest}:{path_text}"
    git_blob_size(
        repository,
        object_name,
        context,
        missing_message=(
            f"{context}: {path_text} does not exist at pinned {object_name.split(':', 1)[0]}"
        ),
        repository_descriptor=repository_descriptor,
        object_descriptor=object_descriptor,
    )
    session = current_git_validation_session()
    cache_key = (os.fspath(repository), object_descriptor, object_name)
    line_count = session.blob_line_counts.get(cache_key) if session is not None else None
    if line_count is None:
        try:
            with isolated_git_metadata(
                repository,
                repository_descriptor,
                object_descriptor,
            ) as (git_dir, environment, pass_fds):
                blob_result = run_git(
                    [f"--git-dir={git_dir}", "show", object_name],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LeviewError(f"{context}: unable to read pinned source anchor") from error
        if blob_result.returncode != 0:
            raise LeviewError(f"{context}: unable to read pinned source file {path_text}")
        line_count = len(blob_result.stdout.splitlines())
        if session is not None:
            session.blob_line_counts[cache_key] = line_count
    if line > line_count:
        raise LeviewError(
            f"{context}.line {line} exceeds pinned file length {line_count}"
        )


def source_preview_line(raw_line: bytes) -> str:
    """Render one pinned source line as safe, ASCII-only viewer text."""
    decoded = raw_line.decode("utf-8", errors="replace")
    rendered: list[str] = []
    for character in decoded:
        codepoint = ord(character)
        if character == "\t" or 0x20 <= codepoint <= 0x7E:
            rendered.append(character)
        elif codepoint <= 0xFF:
            rendered.append(f"\\x{codepoint:02x}")
        elif codepoint <= 0xFFFF:
            rendered.append(f"\\u{codepoint:04x}")
        else:
            rendered.append(f"\\U{codepoint:08x}")
    return "".join(rendered)


def pinned_source_context(
    folder: Path,
    pinned_ref: str,
    path_text: str,
    line: int,
    context: str,
    *,
    access: ArtifactDirectory | None = None,
    source_cache: dict[tuple[str, int | None, str], tuple[str, ...]] | None = None,
) -> dict[str, Any]:
    """Capture the exact anchor line and one available neighbor on each side."""
    line = exact_int(line, f"{context}.line", minimum=1)
    digest = pinned_digest(pinned_ref, f"{context}.pinned_ref")
    if len(digest) != 40:
        raise LeviewError(
            f"{context}: inline source previews require a 40-character Git commit SHA"
        )
    repository = (
        access.repository
        if access is not None
        else folder.parent.parent.resolve(strict=True)
    )
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor(context)
        if access is not None
        else None
    )
    object_name = f"{digest}:{path_text}"
    cache_key = (os.fspath(repository), object_descriptor, object_name)
    lines = source_cache.get(cache_key) if source_cache is not None else None
    if lines is None:
        size = git_blob_size(
            repository,
            object_name,
            context,
            missing_message=(
                f"{context}: {path_text} does not exist at pinned "
                f"{object_name.split(':', 1)[0]}"
            ),
            repository_descriptor=repository_descriptor,
            object_descriptor=object_descriptor,
        )
        assert size is not None
        try:
            with isolated_git_metadata(
                repository,
                repository_descriptor,
                object_descriptor,
            ) as (git_dir, environment, pass_fds):
                blob_result = run_git(
                    [f"--git-dir={git_dir}", "show", object_name],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LeviewError(f"{context}: unable to read pinned source preview") from error
        if blob_result.returncode != 0:
            raise LeviewError(f"{context}: unable to read pinned source file {path_text}")
        if len(blob_result.stdout) > size:
            raise LeviewError(
                f"{context}: pinned source preview exceeded its Git blob size"
            )
        lines = tuple(
            source_preview_line(raw_line)
            for raw_line in blob_result.stdout.splitlines()
        )
        if source_cache is not None:
            source_cache[cache_key] = lines
    if line > len(lines):
        raise LeviewError(
            f"{context}.line {line} exceeds pinned file length {len(lines)}"
        )
    start_line = max(1, line - 1)
    end_line = min(len(lines), line + 1)
    return {
        "path": path_text,
        "side": "base" if pinned_ref.startswith("base@") else "head",
        "pinned_sha": digest,
        "anchor_line": line,
        "start_line": start_line,
        "end_line": end_line,
        "lines": [
            {"number": number, "text": lines[number - 1], "anchor": number == line}
            for number in range(start_line, end_line + 1)
        ],
    }


def attach_pinned_code_previews(
    data: dict[str, Any],
    folder: Path,
    access: ArtifactDirectory | None = None,
) -> dict[str, Any]:
    """Enrich render-only finding copies with immutable pinned source context."""
    if current_git_validation_session() is None:
        with bounded_git_validation():
            return attach_pinned_code_previews(data, folder, access)
    enriched = dict(data)
    enriched_findings: list[dict[str, Any]] = []
    source_cache: dict[tuple[str, int | None, str], tuple[str, ...]] = {}
    review = data["review"]
    snapshots = load_draft_source_context(data, folder, TextArtifactBudget(access))
    for finding in data["findings"]:
        item = dict(finding)
        if finding["scope"] == "inline":
            location = finding["location"]
            pinned_ref = review["head"] if location["side"] == "head" else review["base"]
            digest = pinned_digest(
                pinned_ref,
                f"{finding['id']}.location.pinned_ref",
            )
            if len(digest) == 40:
                try:
                    item["_pinned_code_preview"] = pinned_source_context(
                        folder,
                        pinned_ref,
                        location["path"],
                        location["line"],
                        f"{finding['id']}.location",
                        access=access,
                        source_cache=source_cache,
                    )
                except LeviewError:
                    if review["status"] == "complete":
                        raise
                    if finding["id"] in snapshots:
                        item["_pinned_code_preview"] = snapshots[finding["id"]]
        enriched_findings.append(item)
    enriched["findings"] = enriched_findings
    enriched["_reply_desk"] = load_reply_desk(
        data, folder, TextArtifactBudget(access)
    )
    return enriched


def load_reply_desk(
    data: dict[str, Any], folder: Path, budget: TextArtifactBudget
) -> dict[str, Any] | None:
    if reply_desk.ARTIFACT not in data["review"]["artifact_manifest"]:
        return None
    raw = required_text_artifact(
        folder, reply_desk.ARTIFACT, "conversation desk", budget=budget
    )
    return reply_desk.validate(
        raw, data["review"], sys.modules[__name__],
        read_record=lambda path: required_text_artifact(
            folder, path, "reply execution evidence", required_parent="evidence", budget=budget
        ),
    )


def load_draft_source_context(
    data: dict[str, Any], folder: Path, budget: TextArtifactBudget
) -> dict[str, Any]:
    """Keep honestly labelled draft source windows reproducible through rebuilds."""
    name = "evidence/source-context.json"
    if name not in data["review"]["artifact_manifest"]:
        return {}
    raw = required_text_artifact(folder, name, "source context", budget=budget)
    validate_json_nesting(raw, name)
    try:
        entries = json.loads(raw, object_pairs_hook=unique_json_object)
    except (ValueError, RecursionError) as error:
        raise LeviewError("invalid draft source context") from error
    if not isinstance(entries, dict) or len(entries) > MAX_FINDINGS:
        raise LeviewError("draft source context must map finding IDs to windows")
    findings = {f["id"]: f for f in data["findings"] if f["scope"] == "inline"}
    for identifier, preview in entries.items():
        if identifier not in findings:
            raise LeviewError("source context references an unknown inline finding")
        strict_object(preview, {"path", "side", "pinned_sha", "anchor_line", "start_line", "end_line", "lines"}, "source context")
        location = findings[identifier]["location"]
        if preview["path"] != location["path"] or preview["side"] != location["side"]:
            raise LeviewError("source context location differs from finding")
        if not isinstance(preview["pinned_sha"], str) or not re.fullmatch(r"[0-9a-f]{40}", preview["pinned_sha"]):
            raise LeviewError("source context needs a full Git commit SHA")
        if preview["pinned_sha"] != pinned_digest(data["review"][location["side"]], "source context"):
            raise LeviewError("source context SHA differs from review")
        for key in ("anchor_line", "start_line", "end_line"):
            exact_int(preview[key], "source context " + key, minimum=1)
        anchor = location["line"]
        if preview["anchor_line"] != anchor or preview["start_line"] != max(1, anchor - 1) or preview["end_line"] not in (anchor, anchor + 1):
            raise LeviewError("source context must be the anchor and available neighbors")
        rows = preview["lines"]
        if not isinstance(rows, list) or len(rows) != preview["end_line"] - preview["start_line"] + 1:
            raise LeviewError("source context has invalid rows")
        for number, row in enumerate(rows, preview["start_line"]):
            strict_object(row, {"number", "text", "anchor"}, "source context row")
            exact_int(row["number"], "source row number", minimum=1)
            if row["number"] != number or type(row["anchor"]) is not bool or row["anchor"] != (number == anchor):
                raise LeviewError("source context row numbers or highlight are invalid")
            clean_text(row["text"], "source row text", allow_empty=True)
            if "\n" in row["text"]:
                raise LeviewError("source row text must be one line")
        preview["snapshot"] = True
    return entries


def validate_changed_anchor(
    folder: Path,
    base_ref: str,
    head_ref: str,
    path_text: str,
    line: int,
    side: str,
    context: str,
    *,
    access: ArtifactDirectory | None = None,
) -> None:
    """Require an inline anchor to fall on a zero-context changed line."""
    line = exact_int(line, f"{context}.line", minimum=1)
    if not isinstance(side, str) or side not in LOCATION_SIDES:
        raise LeviewError(f"{context}.side must be base or head")
    base_digest = pinned_digest(base_ref, "review.base")
    head_digest = pinned_digest(head_ref, "review.head")
    if len(base_digest) != 40 or len(head_digest) != 40:
        raise LeviewError(f"{context}: changed-line anchors require Git commit SHAs")
    repository = access.repository if access is not None else folder.parent.parent.resolve(strict=True)
    repository_descriptor = access.repository_descriptor if access is not None else None
    object_descriptor = (
        access.ensure_git_object_descriptor(context)
        if access is not None
        else None
    )
    # Bound both sides before asking Git to materialize a patch. Checking only the
    # selected anchor side would permit a tiny file to replace an arbitrarily large
    # opposite-side blob and make capture_output consume unbounded memory.
    for digest, pinned_side in ((base_digest, "base"), (head_digest, "head")):
        object_name = f"{digest}:{path_text}"
        git_blob_size(
            repository,
            object_name,
            context,
            missing_message=(
                f"{context}: {path_text} does not exist on the pinned {pinned_side} side"
            ),
            allow_missing=True,
            repository_descriptor=repository_descriptor,
            object_descriptor=object_descriptor,
        )
    session = current_git_validation_session()
    cache_key = (
        os.fspath(repository),
        object_descriptor,
        base_digest,
        head_digest,
        path_text,
    )
    ranges = session.changed_ranges.get(cache_key) if session is not None else None
    if ranges is None:
        try:
            with isolated_git_metadata(
                repository,
                repository_descriptor,
                object_descriptor,
            ) as (git_dir, environment, pass_fds):
                result = run_git(
                    [
                        "-c",
                        "color.ui=false",
                        "-c",
                        "core.quotePath=true",
                        "-c",
                        "core.attributesFile=",
                        "-c",
                        "core.bare=true",
                        "-c",
                        "diff.mnemonicPrefix=false",
                        "-c",
                        "diff.noprefix=false",
                        "-c",
                        "diff.renames=false",
                        "-c",
                        "diff.algorithm=myers",
                        "-c",
                        "diff.submodule=short",
                        "-c",
                        "diff.suppressBlankEmpty=false",
                        "--literal-pathspecs",
                        f"--git-dir={git_dir}",
                        "diff",
                        "--no-ext-diff",
                        "--no-textconv",
                        "--no-color",
                        "--no-renames",
                        "--diff-algorithm=myers",
                        "--no-indent-heuristic",
                        "--unified=0",
                        "--inter-hunk-context=0",
                        "--output-indicator-new=+",
                        "--output-indicator-old=-",
                        "--output-indicator-context= ",
                        "--submodule=short",
                        "--ignore-submodules=none",
                        "--abbrev=40",
                        "-O",
                        os.devnull,
                        base_digest,
                        head_digest,
                        "--",
                        path_text,
                    ],
                    check=False,
                    capture_output=True,
                    timeout=10,
                    env=environment,
                    pass_fds=pass_fds,
                )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LeviewError(f"{context}: unable to inspect pinned diff anchor") from error
        if result.returncode != 0:
            raise LeviewError(f"{context}: unable to read the pinned diff")
        text_output = result.stdout.decode("utf-8", errors="replace")
        ranges = tuple(
            (
                int(match.group(1)),
                int(match.group(2) or "1"),
                int(match.group(3)),
                int(match.group(4) or "1"),
            )
            for match in re.finditer(
                r"(?m)^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@",
                text_output,
            )
        )
        if session is not None:
            session.changed_ranges[cache_key] = ranges
    for old_start, old_count, new_start, new_count in ranges:
        start, count = (old_start, old_count) if side == "base" else (new_start, new_count)
        if count > 0 and start <= line < start + count:
            return
    raise LeviewError(
        f"{context}: {path_text}:{line} is not a changed line on the pinned {side} side"
    )


def inline_code_spans(value: str) -> Counter[str]:
    spans: list[str] = []
    index = 0
    while index < len(value):
        if value[index] != "`":
            index += 1
            continue
        if markdown_character_is_escaped(value, index):
            index += 1
            continue
        end_run = index
        while end_run < len(value) and value[end_run] == "`":
            end_run += 1
        delimiter = value[index:end_run]
        close = matching_backtick_close(value, end_run, len(delimiter))
        if close is None:
            raise LeviewError("review phrasing contains an unmatched backtick delimiter")
        close_start, close_end = close
        spans.append(value[end_run:close_start])
        index = close_end
    return Counter(spans)


def matching_backtick_close(value: str, start: int, run_length: int) -> tuple[int, int] | None:
    cursor = start
    while cursor < len(value):
        candidate = value.find("`", cursor)
        if candidate < 0:
            return None
        candidate_end = candidate
        while candidate_end < len(value) and value[candidate_end] == "`":
            candidate_end += 1
        if candidate_end - candidate == run_length:
            return candidate, candidate_end
        cursor = candidate_end
    return None


AUTOLINK_URI_PATTERN = r"[A-Za-z][A-Za-z0-9+.-]{1,31}:[^<>\x00-\x20]*"
AUTOLINK_EMAIL_PATTERN = (
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
)
AUTOLINK_RE = re.compile(
    rf"<({AUTOLINK_URI_PATTERN}|{AUTOLINK_EMAIL_PATTERN})>",
    re.ASCII,
)
AUTOLINK_URI_RE = re.compile(rf"{AUTOLINK_URI_PATTERN}\Z", re.ASCII)
MARKDOWN_LINK_TITLE_PATTERN = r'(?:"[^"\n]*"|\'[^\'\n]*\'|\([^()\n]*\))'
MARKDOWN_LINK_TITLE_RE = re.compile(MARKDOWN_LINK_TITLE_PATTERN)
REFERENCE_DEFINITION_RE = re.compile(
    r"(?m)^[ \t]{0,3}\[([^\]\n]+)\]:[ \t]*"
    r"(?:<([^>\s]+)>|([^\s]+))"
    rf"(?:[ \t]+({MARKDOWN_LINK_TITLE_PATTERN}))?[ \t]*$"
)
REFERENCE_DEFINITION_PREFIX_RE = re.compile(
    r"(?m)^[ \t]{0,3}\[[^\]\n]*\]:"
)
NEXT_LINE_REFERENCE_DEFINITION_RE = re.compile(
    r"(?m)^[ \t]{0,3}\[[^\]\n]*\]:[ \t]*\n[ \t]{0,3}(?=\S)"
)


def markdown_autolink_at(value: str, index: int) -> tuple[str, str, int] | None:
    """Return display text, validated destination, and end for one CommonMark autolink."""
    if markdown_character_is_escaped(value, index):
        return None
    match = AUTOLINK_RE.match(value, index)
    if match is None:
        return None
    display = match.group(1)
    destination = display if AUTOLINK_URI_RE.fullmatch(display) else "mailto:" + display
    return display, destination, match.end()


def markdown_character_is_escaped(value: str, index: int) -> bool:
    """Return whether an odd run of backslashes escapes one Markdown character."""
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and value[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def markdown_fenced_ranges(
    value: str,
    *,
    reject_unclosed: bool = False,
    context: str = "Markdown",
) -> list[tuple[int, int]]:
    """Return block-code ranges for backtick and tilde fences."""
    ranges: list[tuple[int, int]] = []
    lines = value.splitlines(keepends=True)
    offset = 0
    opening: tuple[int, str] | None = None
    for line in lines:
        raw = line.rstrip("\r\n")
        if opening is None:
            match = re.match(r"^ {0,3}(`{3,}|~{3,})(?:[^\n]*)$", raw)
            if match is not None and not (
                match.group(1).startswith("`") and "`" in raw[len(match.group(1)):]
            ):
                opening = (offset, match.group(1))
        else:
            start, delimiter = opening
            stripped = raw.lstrip(" ")
            indentation = len(raw) - len(stripped)
            if indentation <= 3 and re.fullmatch(
                rf"{re.escape(delimiter[0])}{{{len(delimiter)},}}[ \t]*", stripped
            ):
                ranges.append((start, offset + len(line)))
                opening = None
        offset += len(line)
    if opening is not None:
        if reject_unclosed:
            raise LeviewError(f"{context} contains an unclosed Markdown fence")
        ranges.append((opening[0], len(value)))
    return ranges


def validate_markdown_delimiters(value: str, context: str) -> None:
    """Require closed fences and exact inline backtick pairs outside those fences."""
    fenced = markdown_fenced_ranges(value, reject_unclosed=True, context=context)
    cursor = 0
    for start, end in [*fenced, (len(value), len(value))]:
        try:
            inline_code_spans(value[cursor:start])
        except LeviewError as error:
            raise LeviewError(f"{context} contains an unmatched backtick delimiter") from error
        cursor = end


def markdown_code_ranges(value: str) -> list[tuple[int, int]]:
    """Return fenced and inline code ranges so link punctuation inside stays inert."""
    fenced = markdown_fenced_ranges(value)
    ranges = list(fenced)
    segment_start = 0
    delimiter_run_count = 0
    for fence_start, fence_end in [*fenced, (len(value), len(value))]:
        runs: list[tuple[int, int, int]] = []
        index = segment_start
        while index < fence_start:
            run_start = value.find("`", index, fence_start)
            if run_start < 0:
                break
            run_end = run_start + 1
            while run_end < fence_start and value[run_end] == "`":
                run_end += 1
            runs.append((run_start, run_end, run_end - run_start))
            delimiter_run_count += 1
            if delimiter_run_count > MAX_MARKDOWN_DELIMITER_RUNS:
                raise LeviewError(
                    "Markdown contains too many backtick delimiter runs"
                )
            index = run_end

        # Index raw run lengths once. An escaped first backtick is inert while
        # outside code, but a backslash inside an already-open code span is
        # literal and does not prevent the full raw run from closing it.
        positions_by_length: dict[int, list[int]] = {}
        for position, (_start, _end, run_length) in enumerate(runs):
            positions_by_length.setdefault(run_length, []).append(position)
        run_index = 0
        while run_index < len(runs):
            run_start, _run_end, run_length = runs[run_index]
            if markdown_character_is_escaped(value, run_start):
                run_start += 1
                run_length -= 1
            if run_length == 0:
                run_index += 1
                continue
            positions = positions_by_length.get(run_length, [])
            close_position = bisect_right(positions, run_index)
            if close_position >= len(positions):
                run_index += 1
                continue
            close_index = positions[close_position]
            ranges.append((run_start, runs[close_index][1]))
            run_index = close_index + 1
        segment_start = fence_end
    ranges.sort()
    return ranges


def markdown_link_title(value: str | None) -> str | None:
    """Return one validated Markdown title without its surrounding delimiter."""
    if value is None:
        return None
    if MARKDOWN_LINK_TITLE_RE.fullmatch(value) is None:
        raise LeviewError("Markdown contains unsupported link-shaped syntax")
    return value[1:-1]


def reference_definitions(
    value: str,
) -> tuple[dict[str, tuple[str, str | None]], list[tuple[int, int]]]:
    ranges = markdown_code_ranges(value)
    range_index = 0
    for match in NEXT_LINE_REFERENCE_DEFINITION_RE.finditer(value):
        while range_index < len(ranges) and match.start() >= ranges[range_index][1]:
            range_index += 1
        if (
            range_index < len(ranges)
            and ranges[range_index][0] <= match.start() < ranges[range_index][1]
        ):
            continue
        raise LeviewError(
            "Markdown contains an unsupported next-line reference destination"
        )

    definitions: dict[str, tuple[str, str | None]] = {}
    definition_lines: list[tuple[int, int]] = []
    valid_definition_starts: set[int] = set()
    range_index = 0
    for match in REFERENCE_DEFINITION_RE.finditer(value):
        while range_index < len(ranges) and match.start() >= ranges[range_index][1]:
            range_index += 1
        if (
            range_index < len(ranges)
            and ranges[range_index][0] <= match.start() < ranges[range_index][1]
        ):
            continue
        valid_definition_starts.add(match.start())
        key = re.sub(r"\s+", " ", match.group(1).strip()).casefold()
        if not key:
            raise LeviewError("Markdown contains an empty reference-definition label")
        if key in definitions:
            raise LeviewError(
                "Markdown contains a duplicate normalized reference-definition label"
            )
        definitions[key] = (
            match.group(2) or match.group(3),
            markdown_link_title(match.group(4)),
        )
        line_end = value.find("\n", match.end())
        definition_lines.append((match.start(), len(value) if line_end < 0 else line_end + 1))

    # A definition-shaped line is either consumed by the exact grammar above or
    # rejected.  This prevents a valid-looking destination prefix from hiding
    # trailing prose that validation and rendering would otherwise interpret
    # differently.
    range_index = 0
    for match in REFERENCE_DEFINITION_PREFIX_RE.finditer(value):
        while range_index < len(ranges) and match.start() >= ranges[range_index][1]:
            range_index += 1
        if (
            range_index < len(ranges)
            and ranges[range_index][0] <= match.start() < ranges[range_index][1]
        ):
            continue
        if match.start() not in valid_definition_starts:
            raise LeviewError(
                "Markdown contains malformed or unconsumed reference-definition content"
            )
    return definitions, definition_lines


def normalize_reference_label(value: str) -> str:
    """Apply the case-folding and whitespace normalization used for reference links."""
    return re.sub(r"\s+", " ", value.strip()).casefold()


def markdown_label_has_nested_brackets(value: str) -> bool:
    """Detect recursive label syntax while allowing escaped literal brackets."""
    return any(
        character in "[]" and not markdown_character_is_escaped(value, index)
        for index, character in enumerate(value)
    )


def markdown_link_label_has_visible_text(value: str) -> bool:
    """Recognize visible label text without recursively invoking link parsing."""
    if (
        "\n" in value
        or "\r" in value
        or not value.strip()
        or markdown_label_has_nested_brackets(value)
    ):
        return False
    code_ranges = markdown_code_ranges(value)
    code_index = 0
    visible: list[str] = []
    index = 0
    while index < len(value):
        if code_index < len(code_ranges) and code_ranges[code_index][0] == index:
            start, end = code_ranges[code_index]
            delimiter_end = start
            while delimiter_end < end and value[delimiter_end] == "`":
                delimiter_end += 1
            delimiter_length = delimiter_end - start
            visible.append(value[delimiter_end:end - delimiter_length])
            index = end
            code_index += 1
            continue
        if (
            value[index] == "\\"
            and index + 1 < len(value)
            and value[index + 1] in string.punctuation
        ):
            visible.append(value[index + 1])
            index += 2
            continue
        if value[index] not in {"*", "`"}:
            visible.append(value[index])
        index += 1
    return bool("".join(visible).strip())


def reference_markdown_link_at(
    value: str,
    index: int,
    label_ends: dict[int, int],
    definitions: dict[str, tuple[str, str | None]],
) -> tuple[str, str, str | None, int] | None:
    """Resolve full, collapsed, or shortcut Markdown reference-link syntax."""
    label_end = label_ends.get(index)
    if label_end is None:
        return None
    label = value[index + 1:label_end]
    if not markdown_link_label_has_visible_text(label):
        raise LeviewError("Markdown contains unsupported link-shaped syntax")
    reference_label = label
    end = label_end + 1
    if end < len(value) and value[end] == "[":
        reference_end = label_ends.get(end)
        if reference_end is None:
            return None
        explicit_label = value[end + 1:reference_end]
        if explicit_label:
            if (
                "\n" in explicit_label
                or "\r" in explicit_label
                or not explicit_label.strip()
                or markdown_label_has_nested_brackets(explicit_label)
            ):
                raise LeviewError("Markdown contains unsupported link-shaped syntax")
            reference_label = explicit_label
        end = reference_end + 1
    definition = definitions.get(normalize_reference_label(reference_label))
    if definition is None:
        return None
    target, title = definition
    return label, target, title, end


def markdown_structure_maps(value: str) -> tuple[dict[int, int], dict[int, int]]:
    """Pair bounded unescaped label brackets and parentheses in one linear pass."""
    label_stack: list[int] = []
    parenthesis_stack: list[int] = []
    labels: dict[int, int] = {}
    parentheses: dict[int, int] = {}
    code_ranges = markdown_code_ranges(value)
    code_index = 0
    escaped = False
    structural_tokens = 0
    for index, character in enumerate(value):
        while code_index < len(code_ranges) and index >= code_ranges[code_index][1]:
            code_index += 1
        if (
            code_index < len(code_ranges)
            and code_ranges[code_index][0] <= index < code_ranges[code_index][1]
        ):
            escaped = False
            continue
        if escaped:
            escaped = False
            continue
        if character == "\\":
            escaped = True
            continue
        if character not in "[]()":
            continue
        structural_tokens += 1
        if structural_tokens > MAX_MARKDOWN_STRUCTURAL_TOKENS:
            raise LeviewError(
                f"Markdown contains more than {MAX_MARKDOWN_STRUCTURAL_TOKENS} "
                "structural punctuation tokens"
            )
        if character == "[":
            label_stack.append(index)
        elif character == "]" and label_stack:
            labels[label_stack.pop()] = index
        elif character == "(":
            parenthesis_stack.append(index)
        elif character == ")" and parenthesis_stack:
            parentheses[parenthesis_stack.pop()] = index
    return labels, parentheses


def markdown_label_ends(value: str) -> dict[int, int]:
    """Pair bounded unescaped Markdown label brackets."""
    return markdown_structure_maps(value)[0]


def markdown_parenthesis_ends(value: str) -> dict[int, int]:
    """Pair bounded unescaped Markdown parentheses."""
    return markdown_structure_maps(value)[1]


def inline_markdown_link_at(
    value: str,
    index: int,
    label_ends: dict[int, int] | None = None,
    parenthesis_ends: dict[int, int] | None = None,
) -> tuple[str, str, str | None, int] | None:
    """Parse one supported inline-link shape or reject an ambiguous lookalike."""
    if index >= len(value) or value[index] != "[":
        return None
    ends = label_ends if label_ends is not None else markdown_label_ends(value)
    label_end = ends.get(index)
    if label_end is None or label_end + 1 >= len(value) or value[label_end + 1] != "(":
        return None
    label = value[index + 1:label_end]
    if not markdown_link_label_has_visible_text(label):
        raise LeviewError("Markdown contains unsupported link-shaped syntax")
    opening_parenthesis = label_end + 1
    paren_ends = (
        parenthesis_ends
        if parenthesis_ends is not None
        else markdown_parenthesis_ends(value)
    )
    closing_parenthesis = paren_ends.get(opening_parenthesis)
    if closing_parenthesis is None:
        raise LeviewError("Markdown contains unsupported link-shaped syntax")
    cursor = opening_parenthesis + 1
    title: str | None = None
    if value[cursor] == "<":
        destination_end = value.find(">", cursor + 1, closing_parenthesis)
        if destination_end < 0:
            raise LeviewError("Markdown contains unsupported link-shaped syntax")
        destination = value[cursor + 1:destination_end]
        cursor = destination_end + 1
        trailing = value[cursor:closing_parenthesis].strip()
        if trailing:
            title = markdown_link_title(trailing)
        end = closing_parenthesis + 1
    else:
        start = cursor
        depth = 0
        escaped = False
        destination_end: int | None = None
        while cursor < closing_parenthesis:
            character = value[cursor]
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == "(":
                depth += 1
            elif character == ")":
                if depth > 0:
                    depth -= 1
            elif character.isspace() and depth == 0:
                destination_end = cursor
                trailing = value[cursor:closing_parenthesis].strip()
                if trailing:
                    title = markdown_link_title(trailing)
                break
            cursor += 1
        if destination_end is None:
            destination_end = closing_parenthesis
        destination = value[start:destination_end]
        end = closing_parenthesis + 1
    if any(ord(character) < 32 for character in destination):
        raise LeviewError("Markdown contains unsupported link-shaped syntax")
    return label, destination, title, end


def safe_render_href(value: str) -> str | None:
    """Allow HTTP(S), anchors, and relative viewer links; keep active schemes inert."""
    if not value or "\\" in value or any(character.isspace() for character in value):
        return None
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    if parsed.scheme:
        if parsed.scheme not in {"http", "https"}:
            return None
        try:
            validate_url(value, "Markdown link")
        except LeviewError:
            return None
        return value
    if value.startswith("//"):
        return None
    return value


def validate_markdown_target(value: str, context: str) -> None:
    """Require an absolute HTTP(S) destination for authored review Markdown."""
    if not value or "\\" in value or any(character.isspace() for character in value):
        raise LeviewError(f"{context} contains an invalid Markdown link target")
    try:
        parsed = urlparse(value)
    except ValueError as error:
        raise LeviewError(f"{context} contains an invalid Markdown link target") from error
    if parsed.scheme not in {"http", "https"}:
        raise LeviewError(
            f"{context} contains an unsupported or relative Markdown link target"
        )
    validate_url(value, context)


def validate_markdown_text(value: str, context: str) -> None:
    reject_structural_raw_html(value, context)
    link_targets, definition_targets = markdown_link_analysis(value)
    for target in link_targets:
        validate_markdown_target(target, context)
    for target in definition_targets:
        validate_markdown_target(target, context)


CERTAINTY_LIMITATION_RE = re.compile(
    r"(?is)\b(?:have not|haven't|could not|couldn't|did not|didn't|was not|wasn't|not manually)"
    r"\b.{0,100}\b(?:run|rerun|exercise|exercised|test|tested|reproduce|reproduced|execute|executed)\w*"
)
CERTAINTY_OBSERVED_RE = re.compile(
    r"(?i)\b(?:I|we) (?:ran|reproduced|tested|confirmed|executed)\b"
)
SOURCE_BASIS_RE = re.compile(r"(?is)(?:pinned (?:source|diff)|source trac)")
SOURCE_RUNTIME_LIMITATION_RE = re.compile(
    r"(?is)(?:rather than (?:a )?runtime|not a runtime|without (?:running|executing)|"
    r"could not rerun|(?:have|has|did) not.{0,80}(?:exercis|run|test|execut)|"
    r"not manually|runtime.{0,80}unavailable)"
)
PUBLIC_RUNTIME_LIMITATION_RE = re.compile(
    r"(?is)(?:rather than (?:a )?runtime|not a runtime|without (?:running|executing)|"
    r"could not rerun|(?:have not|has not|did not|haven't|hasn't|didn't|could not|couldn't)"
    r".{0,80}(?:exercis|run|test|execut)|"
    r"not manually|runtime.{0,80}unavailable)"
)
OBSERVED_DISCLOSURE_RE = re.compile(
    r"(?is)(?:(?:I|we) (?:ran|reproduced|tested|confirmed|executed)|"
    r"retained .{0,60}\b(?:command|probe|test)\b.{0,100}"
    r"(?:shows|showed|reproduced|returned)|"
    r"`git diff --check` reports)"
)


def evidence_certainty_markers(value: str) -> tuple[bool, bool]:
    """Detect explicit runtime limitations and first-person observed execution claims."""
    return bool(CERTAINTY_LIMITATION_RE.search(value)), bool(CERTAINTY_OBSERVED_RE.search(value))


FOCUS_NARROWING_RE = re.compile(
    r"(?i)(?:^|\W)(?:except|exclude|excluding)(?:\W|$)|"
    r"(?<!\bread-)\bonly\b|(?<!\w)narrow(?:ed|ing)?\b|"
    r"\bpartial[ :-]+(?:whole[ :-]+)?(?:diff|review|scope)\b|\bnot\b"
)


def whole_diff_focus_axes(value: str, context: str) -> frozenset[str]:
    """Parse a positive whole-diff focus with enough axes to represent a real sweep."""
    if not value.startswith("whole diff:"):
        raise LeviewError(f"{context} must start with exact lowercase 'whole diff:'")
    remainder = value.split(":", 1)[1].strip()
    if not remainder:
        raise LeviewError(f"{context} must name whole-diff focus axes")
    if FOCUS_NARROWING_RE.search(remainder):
        raise LeviewError(f"{context} may not negate or narrow the whole-diff sweep")
    normalized = re.sub(r",?\s+and\s+", ",", remainder, flags=re.IGNORECASE)
    axes = frozenset(re.sub(r"\s+", " ", axis.strip().lower()) for axis in normalized.split(","))
    if "" in axes or len(axes) < 3:
        raise LeviewError(f"{context} must name at least three distinct focus axes")
    return axes


def markdown_links(value: str) -> Counter[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    label_ends, parenthesis_ends = markdown_structure_maps(value)
    index = 0
    while index < len(value):
        parsed = inline_markdown_link_at(value, index, label_ends, parenthesis_ends)
        if parsed is None:
            index += 1
            continue
        label, target, _title, end = parsed
        links.append((label, target))
        index = end
    return Counter(links)


def markdown_link_analysis(value: str) -> tuple[Counter[str], tuple[str, ...]]:
    """Return active link-use targets and every parsed definition destination."""
    targets: list[str] = []
    definitions, definition_lines = reference_definitions(value)
    code_ranges = markdown_code_ranges(value)

    index = 0
    label_ends, parenthesis_ends = markdown_structure_maps(value)
    definition_index = 0
    code_index = 0
    while index < len(value):
        while code_index < len(code_ranges) and index >= code_ranges[code_index][1]:
            code_index += 1
        if code_index < len(code_ranges):
            start, end = code_ranges[code_index]
            if start <= index < end:
                index = end
                code_index += 1
                continue
        if definition_index < len(definition_lines):
            start, end = definition_lines[definition_index]
            if index == start:
                index = end
                definition_index += 1
                continue
            if index > start:
                definition_index += 1
                continue
        parsed = inline_markdown_link_at(value, index, label_ends, parenthesis_ends)
        if parsed is None and value[index] == "[":
            parsed = reference_markdown_link_at(
                value,
                index,
                label_ends,
                definitions,
            )
        if parsed is not None:
            _label, target, _title, end = parsed
            targets.append(target)
            index = end
            continue
        autolink = markdown_autolink_at(value, index)
        if autolink:
            _display, target, end = autolink
            targets.append(target)
            index = end
            continue
        index += 1
    return Counter(targets), tuple(target for target, _title in definitions.values())


def markdown_link_targets(value: str) -> Counter[str]:
    """Extract targets for active inline, autolink, and reference-link uses."""
    return markdown_link_analysis(value)[0]


def validate_url(value: str, context: str) -> None:
    if not value:
        return
    if "\\" in value or any(character.isspace() for character in value):
        raise LeviewError(f"{context} must not contain whitespace or backslashes")
    try:
        parsed = urlparse(value)
        hostname = parsed.hostname
        parsed.port
    except ValueError as error:
        raise LeviewError(f"{context} is not a valid HTTP(S) URL") from error
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not hostname:
        raise LeviewError(f"{context} must be an absolute HTTP(S) URL or empty")


def nullable_github_owner(value: Any, context: str) -> str | None:
    if value is None:
        return None
    name = single_line_text(value, context)
    if not valid_github_owner(name):
        raise LeviewError(f"{context} is not a canonical GitHub owner name")
    return name


def nullable_github_repository(value: Any, context: str) -> str | None:
    if value is None:
        return None
    name = single_line_text(value, context)
    if not valid_github_repository(name):
        raise LeviewError(f"{context} is not a canonical GitHub repository name")
    return name


def nullable_git_sha(value: Any, context: str) -> str | None:
    if value is None:
        return None
    digest = single_line_text(value, context)
    if re.fullmatch(r"[0-9a-f]{40}", digest) is None:
        raise LeviewError(f"{context} must be a lowercase 40-character Git SHA or null")
    return digest


def nullable_nonnegative_int(value: Any, context: str) -> int | None:
    if value is None:
        return None
    return exact_int(value, context)


def canonical_github_target_record(
    owner: str,
    repository: str,
    number: int,
    target_url: str,
    base_tip_sha: str,
    head_sha: str,
    changed_files: int,
    additions: int,
    deletions: int,
) -> str:
    return (
        "# GitHub PR target metadata\n\n"
        "- Kind: `github-pr`\n"
        f"- Owner: `{owner}`\n"
        f"- Repository: `{repository}`\n"
        f"- Number: `{number}`\n"
        f"- Target URL: `{target_url}`\n"
        f"- Remote base tip SHA: `{base_tip_sha}`\n"
        f"- Remote head SHA: `{head_sha}`\n"
        f"- Changed files: `{changed_files}`\n"
        f"- Additions: `{additions}`\n"
        f"- Deletions: `{deletions}`\n\n"
        "## Acquisition\n\n"
        "Human-readable projection of metadata checked against GitHub's pull-request endpoint "
        "during live, point-in-time complete validation. It is not a portable provider "
        "attestation. No comments or reviews were retrieved.\n"
    )


def validate_target_metadata(
    value: Any,
    *,
    repository_field: str,
    target_url: str,
    status: str,
    folder: Path | None,
    budget: TextArtifactBudget | None,
) -> dict[str, Any] | None:
    target = strict_object(value, TARGET_FIELDS, "review.target")
    kind = clean_text(target["kind"], "review.target.kind")
    if kind not in TARGET_KINDS:
        raise LeviewError(
            "review.target.kind must be github-pr, branch, or commit-range"
        )
    if kind != "github-pr":
        if target["github"] is not None:
            raise LeviewError(
                "review.target.github must be null for branch and commit-range targets"
            )
        parsed_target = urlparse(target_url) if target_url else None
        if (
            parsed_target is not None
            and (parsed_target.hostname or "").lower() == "github.com"
            and re.fullmatch(r"/[^/]+/[^/]+/pull/[1-9][0-9]*/?", parsed_target.path)
            is not None
        ):
            raise LeviewError(
                "a canonical GitHub pull URL requires review.target.kind github-pr"
            )
        return None

    github = strict_object(target["github"], GITHUB_TARGET_FIELDS, "review.target.github")
    owner = nullable_github_owner(github["owner"], "review.target.github.owner")
    repository = nullable_github_repository(
        github["repository"], "review.target.github.repository"
    )
    number = nullable_nonnegative_int(github["number"], "review.target.github.number")
    if number == 0:
        raise LeviewError("review.target.github.number must be positive or null")
    base_tip_sha = nullable_git_sha(
        github["base_tip_sha"], "review.target.github.base_tip_sha"
    )
    head_sha = nullable_git_sha(github["head_sha"], "review.target.github.head_sha")
    changed_files = nullable_nonnegative_int(
        github["changed_files"], "review.target.github.changed_files"
    )
    additions = nullable_nonnegative_int(github["additions"], "review.target.github.additions")
    deletions = nullable_nonnegative_int(github["deletions"], "review.target.github.deletions")
    record_value = github["record"]
    if record_value is not None and not isinstance(record_value, str):
        raise LeviewError("review.target.github.record must be a path or null")
    record = (
        relative_path(record_value, "review.target.github.record")
        if isinstance(record_value, str)
        else None
    )
    if record is not None and record != "target-metadata.md":
        raise LeviewError("review.target.github.record must be target-metadata.md")

    known_identity = owner is not None and repository is not None and number is not None
    if any(item is not None for item in (owner, repository, number)) and not known_identity:
        raise LeviewError(
            "review.target.github owner, repository, and number must be retained together"
        )
    if known_identity:
        expected_repository = f"{owner}/{repository}"
        expected_url = f"https://github.com/{expected_repository}/pull/{number}"
        if repository_field != expected_repository:
            raise LeviewError(
                "review.repository must equal the GitHub target owner/repository"
            )
        if target_url != expected_url:
            raise LeviewError("review.target_url must equal the canonical GitHub PR URL")
    elif status == "complete":
        raise LeviewError("a complete GitHub PR review requires owner, repository, and number")

    complete_values = (
        owner,
        repository,
        number,
        base_tip_sha,
        head_sha,
        changed_files,
        additions,
        deletions,
        record,
    )
    if status == "complete" and any(item is None for item in complete_values):
        raise LeviewError(
            "a complete GitHub PR review requires exact remote SHAs, diff stats, and target record"
        )
    if status == "complete" and folder is not None:
        assert owner is not None
        assert repository is not None
        assert number is not None
        assert base_tip_sha is not None
        assert head_sha is not None
        assert changed_files is not None
        assert additions is not None
        assert deletions is not None
        assert record is not None
        content = required_text_artifact(
            folder,
            record,
            "review.target.github.record",
            budget=budget,
        )
        expected = canonical_github_target_record(
            owner,
            repository,
            number,
            target_url,
            base_tip_sha,
            head_sha,
            changed_files,
            additions,
            deletions,
        )
        if content != expected:
            raise LeviewError(
                "review.target.github.record must exactly retain the declared target metadata"
            )
    return github


def validate_tone_pair_record(
    folder: Path,
    artifact: str,
    finding_id: str,
    direct: str,
    question: str,
    context: str,
    *,
    budget: TextArtifactBudget | None,
    casual: str | None = None,
    claim_kind: str | None = None,
) -> None:
    content = required_text_artifact(
        folder,
        artifact,
        context,
        required_parent="tone",
        budget=budget,
    )
    direct_digest = hashlib.sha256(direct.encode("ascii")).hexdigest()
    question_digest = hashlib.sha256(question.encode("ascii")).hexdigest()
    casual_metadata = (
        f"- Casual SHA256: `{hashlib.sha256(casual.encode('ascii')).hexdigest()}`\n"
        f"- Claim kind: `{claim_kind}`\n"
        if casual is not None else ""
    )
    metadata = (
        f"- Finding: `{finding_id}`\n"
        f"- Direct SHA256: `{direct_digest}`\n"
        f"- Question SHA256: `{question_digest}`\n"
        f"{casual_metadata}"
        "- Verdict: `EQUIVALENT`"
    )
    expected_title = f"# {finding_id} semantic tone-pair adjudication"
    expected_prefix = expected_title + "\n\n" + metadata + "\n\n"
    if not content.startswith(expected_prefix + "## Behavior\n"):
        raise LeviewError(
            f"{context} must use the exact canonical tone-pair metadata preamble to bind the "
            "exact direct/question text (plus casual when present) and an EQUIVALENT verdict"
        )
    metadata_names = "Finding|Direct SHA256|Question SHA256|Verdict"
    if casual is not None:
        metadata_names += "|Casual SHA256|Claim kind"
    duplicate_metadata = re.search(
        r"(?m)^[ \t]*(?:>[ \t]*)*(?:[-*+][ \t]+)?"
        rf"(?:{metadata_names}):(?:[ \t].*)?$",
        content[len(expected_prefix):],
    )
    if duplicate_metadata is not None:
        raise LeviewError(
            f"{context} must not repeat or conflict with tone-pair metadata "
            "outside the canonical preamble"
        )
    metadata_start = len(expected_title) + 2
    sections = require_sections(
        content,
        ("## Behavior", "## Impact", "## Scope", "## Fix", "## Regression")
        + (("## Evidence basis",) if casual is not None else ()),
        context,
        preamble_consumed=((metadata_start, metadata_start + len(metadata)),),
    )
    for heading, body in sections.items():
        if len(substantive_markdown_text(body)) < 20:
            raise LeviewError(f"{context} section {heading} must be a substantive adjudication")


def validate_json_nesting(value: str, context: str = "review.json") -> None:
    depth = 0
    in_string = False
    escaped = False
    for character in value:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > MAX_JSON_NESTING:
                raise LeviewError(
                    f"{context} is nested more than {MAX_JSON_NESTING} levels"
                )
        elif character in "]}":
            depth -= 1


def validate_review(
    data: Any,
    folder: Path | None = None,
    *,
    github_provider: GitHubProviderClient | None = None,
    _access: ArtifactDirectory | None = None,
) -> dict[str, Any]:
    if current_git_validation_session() is None:
        with bounded_git_validation():
            return validate_review(
                data,
                folder,
                github_provider=github_provider,
                _access=_access,
            )
    if folder is not None and _access is None:
        provider_for_validation = github_provider
        github_provider = None
        try:
            with ArtifactDirectory(folder) as owned_access:
                return validate_review(
                    data,
                    folder,
                    github_provider=provider_for_validation,
                    _access=owned_access,
                )
        finally:
            provider_for_validation = None
    artifact_budget = TextArtifactBudget(_access) if folder is not None else None
    if _access is not None:
        _access.verify_review_json("review artifact snapshot")
        artifact_snapshot_before = snapshot_artifact_tree(
            _access,
            "review artifact snapshot",
        )
        if (
            _access.review_initial_state is not None
            and artifact_snapshot_before.get("review.json")
            != ("file", _access.review_initial_state)
        ):
            raise LeviewError(
                "review artifact snapshot does not match the retained review.json state"
            )
    else:
        artifact_snapshot_before = None
    top = strict_object(data, TOP_LEVEL_FIELDS, "review.json")
    if type(top["schema_version"]) is not int or top["schema_version"] not in SUPPORTED_SCHEMA_VERSIONS:
        raise LeviewError(
            f"schema_version must be 6 or {SCHEMA_VERSION}, got {top['schema_version']!r}"
        )
    casual_schema = top["schema_version"] == 7
    findings = top["findings"]
    if not isinstance(findings, list):
        raise LeviewError("findings must be an array")
    if len(findings) > MAX_FINDINGS:
        raise LeviewError(
            f"findings may contain at most {MAX_FINDINGS} entries"
        )

    review = strict_object(top["review"], REVIEW_FIELDS, "review")
    slug = clean_text(review["slug"], "review.slug")
    if not SLUG_RE.fullmatch(slug):
        raise LeviewError("review.slug must be 1-64 lowercase letters, digits, or hyphens")
    if folder is not None:
        if folder.name != slug or folder.parent.name != "lreview":
            raise LeviewError(
                f"artifact must live at lreview/{slug}, not {folder}"
            )

    review_title = single_line_text(review["title"], "review.title")
    review_subtitle = single_line_text(review["subtitle"], "review.subtitle", allow_empty=True)
    validate_markdown_text(review_title, "review.title")
    if not substantive_markdown_text(review_title):
        raise LeviewError("review.title must contain visible text")
    if review_subtitle:
        validate_markdown_text(review_subtitle, "review.subtitle")
        if not substantive_markdown_text(review_subtitle):
            raise LeviewError("review.subtitle must contain visible text when present")
    repository_field = single_line_text(
        review["repository"], "review.repository", allow_empty=True
    )
    target_url = single_line_text(review["target_url"], "review.target_url", allow_empty=True)
    validate_url(target_url, "review.target_url")
    single_line_text(review["base"], "review.base", allow_empty=True)
    single_line_text(review["head"], "review.head", allow_empty=True)
    status = clean_text(review["status"], "review.status")
    if status not in REVIEW_STATUSES:
        raise LeviewError(f"review.status must be one of: {', '.join(sorted(REVIEW_STATUSES))}")
    github_target = validate_target_metadata(
        review["target"],
        repository_field=repository_field,
        target_url=target_url,
        status=status,
        folder=folder,
        budget=artifact_budget,
    )
    if status == "complete" and github_target is None:
        raise LeviewError(
            "complete certification currently requires review.target.kind github-pr; "
            "keep branch and commit-range reviews draft"
        )
    verdict = clean_text(review["verdict"], "review.verdict")
    if verdict not in VERDICTS:
        raise LeviewError(f"review.verdict must be one of: {', '.join(sorted(VERDICTS))}")
    review_summary = single_line_text(review["summary"], "review.summary")
    validate_markdown_text(review_summary, "review.summary")
    if not substantive_markdown_text(review_summary):
        raise LeviewError("review.summary must contain visible text")
    exact_int(review["validated_issues"], "review.validated_issues")
    review_limitations = single_line_string_list(
        review["limitations"], "review.limitations"
    )
    for index, limitation in enumerate(review_limitations):
        validate_markdown_text(limitation, f"review.limitations[{index}]")
        if not substantive_markdown_text(limitation):
            raise LeviewError(
                f"review.limitations[{index}] must contain visible text"
            )
    artifact_manifest = validate_artifact_manifest(review["artifact_manifest"])

    first_pass = review["first_pass"]
    if not isinstance(first_pass, list):
        raise LeviewError("review.first_pass must be an array")
    validated_first_pass: list[dict[str, Any]] = []
    seen_first_pass_names: set[str] = set()
    seen_first_pass_artifacts: set[str] = set()
    for index, raw_participant in enumerate(first_pass):
        context = f"review.first_pass[{index}]"
        participant = strict_object(raw_participant, FIRST_PASS_FIELDS, context)
        name = single_line_text(participant["name"], f"{context}.name")
        if not SLUG_RE.fullmatch(name):
            raise LeviewError(f"{context}.name must be a lowercase slug")
        if name in seen_first_pass_names:
            raise LeviewError(f"review.first_pass contains duplicate name: {name}")
        seen_first_pass_names.add(name)
        role = single_line_text(participant["role"], f"{context}.role")
        if role not in FIRST_PASS_ROLES:
            raise LeviewError(f"{context}.role must be reviewer or specialist")
        if not isinstance(participant["primary"], bool):
            raise LeviewError(f"{context}.primary must be true or false")
        single_line_text(participant["model"], f"{context}.model")
        single_line_text(participant["reasoning_effort"], f"{context}.reasoning_effort")
        single_line_text(participant["substitution"], f"{context}.substitution")
        artifact = relative_path(participant["artifact"], f"{context}.artifact")
        expected_artifact = f"{name}.md"
        if artifact != expected_artifact:
            raise LeviewError(f"{context}.artifact must be {expected_artifact}")
        if artifact in seen_first_pass_artifacts:
            raise LeviewError(f"first-pass artifact is reused: {artifact}")
        seen_first_pass_artifacts.add(artifact)
        if folder is not None:
            required_text_artifact(folder, artifact, context, budget=artifact_budget)
        validated_first_pass.append(participant)

    if review["validated_issues"] < len(findings):
        raise LeviewError("review.validated_issues may not be less than the finding count")
    if bool(review["validated_issues"]) != bool(findings):
        raise LeviewError(
            "review.validated_issues must be zero exactly when the finding list is empty"
        )

    seen_ids: set[str] = set()
    seen_review_level = False
    for index, raw_finding in enumerate(findings, start=1):
        context = f"findings[{index - 1}]"
        finding = strict_object(
            raw_finding, CASUAL_FINDING_FIELDS if casual_schema else FINDING_FIELDS, context
        )
        finding_id = clean_text(finding["id"], f"{context}.id")
        expected_id = f"R{index:03d}"
        if not ID_RE.fullmatch(finding_id) or finding_id != expected_id:
            raise LeviewError(f"{context}.id must be {expected_id}")
        if finding_id in seen_ids:
            raise LeviewError(f"duplicate finding id: {finding_id}")
        seen_ids.add(finding_id)

        label = clean_text(finding["label"], f"{context}.label")
        if label not in LABELS:
            raise LeviewError(f"{context}.label must be a supported review label")
        question_label = clean_text(finding["question_label"], f"{context}.question_label")
        if question_label not in LABELS:
            raise LeviewError(f"{context}.question_label must be a supported review label")
        if label != "todo" and question_label == "todo":
            raise LeviewError(f"{context}.question_label may not harden a nonblocking disposition")
        if casual_schema:
            casual_label = clean_text(finding["casual_label"], f"{context}.casual_label")
            if casual_label not in LABELS:
                raise LeviewError(f"{context}.casual_label must be a supported review label")
            if label != "todo" and casual_label == "todo":
                raise LeviewError(f"{context}.casual_label may not harden a nonblocking disposition")
        severity = clean_text(finding["severity"], f"{context}.severity")
        if severity not in SEVERITIES:
            raise LeviewError(f"{context}.severity must be a supported severity")
        scope = clean_text(finding["scope"], f"{context}.scope")
        if scope not in SCOPES:
            raise LeviewError(f"{context}.scope must be inline or review-level")
        if scope == "review-level":
            seen_review_level = True
        elif seen_review_level:
            raise LeviewError(
                f"{context}: inline findings must precede review-level findings in display order"
            )
        finding_title = single_line_text(finding["title"], f"{context}.title")
        validate_markdown_text(finding_title, f"{context}.title")
        if not substantive_markdown_text(finding_title):
            raise LeviewError(f"{context}.title must contain visible text")
        if not isinstance(finding["introduced_by_pr"], bool):
            raise LeviewError(f"{context}.introduced_by_pr must be true or false")

        if scope == "inline":
            location = strict_object(finding["location"], LOCATION_FIELDS, f"{context}.location")
            path_text = relative_path(location["path"], f"{context}.location.path")
            validate_markdown_text(path_text, f"{context}.location.path")
            line = exact_int(location["line"], f"{context}.location.line", minimum=1)
            side = single_line_text(location["side"], f"{context}.location.side")
            if side not in LOCATION_SIDES:
                raise LeviewError(f"{context}.location.side must be base or head")
            if status == "complete" and folder is not None:
                git_blob_at_location(
                    folder,
                    review[side],
                    path_text,
                    line,
                    f"{context}.location",
                    access=_access,
                )
                validate_changed_anchor(
                    folder,
                    review["base"],
                    review["head"],
                    path_text,
                    line,
                    side,
                    f"{context}.location",
                    access=_access,
                )
        elif finding["location"] is not None:
            raise LeviewError(f"{context}.location must be null for a review-level finding")

        verification = strict_object(
            finding["verification"],
            VERIFICATION_FIELDS | ({"claim_kind"} if casual_schema else set()),
            f"{context}.verification"
        )
        behavioral_claim = True
        if casual_schema:
            claim_kind = clean_text(verification["claim_kind"], f"{context}.verification.claim_kind")
            if claim_kind not in {"behavioral", "non-behavioral"}:
                raise LeviewError(f"{context}.verification.claim_kind must be behavioral or non-behavioral")
            behavioral_claim = claim_kind == "behavioral"
        verification_status = clean_text(
            verification["status"], f"{context}.verification.status"
        )
        if verification_status not in VERIFICATION_STATES:
            raise LeviewError(f"{context}.verification.status is unsupported")
        verification_summary = single_line_text(
            verification["summary"], f"{context}.verification.summary"
        )
        validate_markdown_text(verification_summary, f"{context}.verification.summary")
        if not substantive_markdown_text(verification_summary):
            raise LeviewError(
                f"{context}.verification.summary must contain visible text"
            )
        raw_commands = verification["commands"]
        if not isinstance(raw_commands, list):
            raise LeviewError(f"{context}.verification.commands must be an array")
        if len(raw_commands) > MAX_FINDING_COMMANDS:
            raise LeviewError(
                f"{context}.verification.commands may contain at most "
                f"{MAX_FINDING_COMMANDS} entries"
            )
        commands = string_list(raw_commands, f"{context}.verification.commands")
        record_value = verification["record"]
        if record_value is not None and not isinstance(record_value, str):
            raise LeviewError(f"{context}.verification.record must be a path or null")
        record = (
            relative_path(record_value, f"{context}.verification.record")
            if isinstance(record_value, str)
            else None
        )
        raw_artifacts = verification["artifacts"]
        if not isinstance(raw_artifacts, list):
            raise LeviewError(f"{context}.verification.artifacts must be an array")
        if len(raw_artifacts) > MAX_FINDING_ARTIFACTS:
            raise LeviewError(
                f"{context}.verification.artifacts may contain at most "
                f"{MAX_FINDING_ARTIFACTS} entries"
            )
        artifacts = [
            relative_path(value, f"{context}.verification.artifacts[{artifact_index}]")
            for artifact_index, value in enumerate(raw_artifacts)
        ]
        if len(set(artifacts)) != len(artifacts):
            raise LeviewError(f"{context}.verification.artifacts contains duplicate paths")
        if any(not artifact.startswith("evidence/") for artifact in artifacts):
            raise LeviewError(f"{context}.verification.artifacts must live under evidence/")
        if record is not None and not record.startswith("evidence/"):
            raise LeviewError(f"{context}.verification.record must live under evidence/")
        if record is not None and record in artifacts:
            raise LeviewError(f"{context}.verification.record must not be duplicated in artifacts")
        if verification_status in {"reproduced", "test-backed"} and not commands:
            raise LeviewError(
                f"{context} with {verification_status} verification needs a reproduction command"
            )
        if verification_status in {"reproduced", "test-backed"} and record is None:
            raise LeviewError(
                f"{context} with {verification_status} verification needs a structured evidence record"
            )
        if verification_status not in {"reproduced", "test-backed"} and record is not None:
            raise LeviewError(
                f"{context} with {verification_status} verification must use record: null"
            )
        if "todo" in {label, question_label} and verification_status == "not-reproduced":
            raise LeviewError(f"{context}: an unverified hypothesis may not be a todo")
        if record is not None:
            expected_prefix = f"evidence/{finding_id.lower()}-"
            if not record.startswith(expected_prefix) or Path(record).suffix not in {".md", ".txt"}:
                raise LeviewError(
                    f"{context}.verification.record must be a finding-specific .md or .txt file"
                )
        if folder is not None:
            if record is not None:
                record_content = required_text_artifact(
                    folder,
                    record,
                    context,
                    required_parent="evidence",
                    budget=artifact_budget,
                )
                validate_evidence_record(record_content, commands, f"{context}.verification.record")
            for artifact in artifacts:
                required_text_artifact(
                    folder,
                    artifact,
                    context,
                    required_parent="evidence",
                    budget=artifact_budget,
                )

        direct = clean_text(finding["direct"], f"{context}.direct")
        question = clean_text(finding["question"], f"{context}.question")
        if len(direct) > MAX_COMMENT_CHARACTERS or len(question) > MAX_COMMENT_CHARACTERS:
            raise LeviewError(
                f"{context}: each copy-ready comment is limited to {MAX_COMMENT_CHARACTERS} characters"
            )
        direct_prefix = f"{label}: "
        question_prefix = f"{question_label}: "
        if not direct.startswith(direct_prefix):
            raise LeviewError(f"{context}.direct must start with {direct_prefix}")
        if not question.startswith(question_prefix):
            raise LeviewError(f"{context}.question must start with {question_prefix}")
        if not substantive_markdown_text(direct[len(direct_prefix):]):
            raise LeviewError(f"{context}.direct must contain visible comment text")
        if not substantive_markdown_text(question[len(question_prefix):]):
            raise LeviewError(f"{context}.question must contain visible comment text")
        if not question.splitlines()[0].rstrip().endswith("?"):
            raise LeviewError(f"{context}.question must open with a genuine question")
        reject_structural_raw_html(direct, f"{context}.direct")
        reject_structural_raw_html(question, f"{context}.question")
        direct_code = inline_code_spans(direct)
        question_code = inline_code_spans(question)
        missing_code = direct_code - question_code
        if missing_code:
            missing = ", ".join(
                f"{value} ({count}x)" for value, count in sorted(missing_code.items())
            )
            raise LeviewError(f"{context}: question phrasing drops Markdown code spans: {missing}")
        direct_urls, direct_definitions = markdown_link_analysis(direct)
        question_urls, question_definitions = markdown_link_analysis(question)
        for target in direct_urls:
            validate_markdown_target(target, f"{context}.direct")
        for target in direct_definitions:
            validate_markdown_target(target, f"{context}.direct")
        for target in question_urls:
            validate_markdown_target(target, f"{context}.question")
        for target in question_definitions:
            validate_markdown_target(target, f"{context}.question")
        if direct_urls - question_urls:
            raise LeviewError(f"{context}: question phrasing drops Markdown link targets")
        visible_direct = substantive_markdown_text(direct)
        visible_question = substantive_markdown_text(question)
        if not casual_schema and evidence_certainty_markers(visible_direct) != evidence_certainty_markers(
            visible_question
        ):
            raise LeviewError(
                f"{context}: direct and question phrasing disagree about manual verification"
            )
        if not casual_schema and verification_status == "source-verified" and (
            SOURCE_BASIS_RE.search(visible_direct) is None
            or SOURCE_BASIS_RE.search(visible_question) is None
        ):
            raise LeviewError(
                f"{context}: source-verified phrasing must disclose its pinned source basis"
            )
        if not casual_schema and verification_status == "source-verified" and (
            SOURCE_RUNTIME_LIMITATION_RE.search(visible_direct) is None
            or SOURCE_RUNTIME_LIMITATION_RE.search(visible_question) is None
        ):
            raise LeviewError(
                f"{context}: source-verified phrasing must disclose its runtime limitation"
            )
        if not casual_schema and verification_status in {"reproduced", "test-backed"} and (
            OBSERVED_DISCLOSURE_RE.search(visible_direct) is None
            or OBSERVED_DISCLOSURE_RE.search(visible_question) is None
        ):
            raise LeviewError(
                f"{context}: reproduced/test-backed phrasing must disclose observed evidence"
            )
        if verification_status == "not-reproduced" and (
            OBSERVED_DISCLOSURE_RE.search(visible_direct) is not None
            or OBSERVED_DISCLOSURE_RE.search(visible_question) is not None
        ):
            raise LeviewError(
                f"{context}: not-reproduced phrasing may not claim observed execution"
            )
        if not casual_schema and verification_status == "not-reproduced" and (
            CERTAINTY_LIMITATION_RE.search(visible_direct) is None
            or CERTAINTY_LIMITATION_RE.search(visible_question) is None
        ):
            raise LeviewError(
                f"{context}: not-reproduced phrasing must disclose that runtime "
                "reproduction was not performed"
            )

        casual = None
        if casual_schema:
            casual = clean_text(finding["casual"], f"{context}.casual")
            if len(casual) > MAX_COMMENT_CHARACTERS:
                raise LeviewError(
                    f"{context}.casual is limited to {MAX_COMMENT_CHARACTERS} characters"
                )
            casual_prefix = f"{casual_label}: "
            if not casual.startswith(casual_prefix):
                raise LeviewError(f"{context}.casual must start with {casual_prefix}")
            if not substantive_markdown_text(casual[len(casual_prefix):]):
                raise LeviewError(f"{context}.casual must contain visible comment text")
            validate_markdown_text(casual, f"{context}.casual")
            missing_code = direct_code - inline_code_spans(casual)
            if missing_code:
                raise LeviewError(f"{context}: casual phrasing drops Markdown code spans")
            casual_urls, _definitions = markdown_link_analysis(casual)
            if direct_urls - casual_urls:
                raise LeviewError(f"{context}: casual phrasing drops Markdown link targets")
            if casual_label == "todo" and verification_status == "not-reproduced":
                raise LeviewError(f"{context}: a not-reproduced casual comment may not use todo")
            visible_variants = (visible_direct, visible_question, substantive_markdown_text(casual))
            if len({bool(CERTAINTY_LIMITATION_RE.search(body)) for body in visible_variants}) != 1:
                raise LeviewError(f"{context}: all phrasings must retain manual verification limitations")
            for body in visible_variants:
                if behavioral_claim and verification_status == "source-verified" and PUBLIC_RUNTIME_LIMITATION_RE.search(body) is None:
                    raise LeviewError(f"{context}: source-verified phrasing must disclose its runtime limitation")
                if verification_status in {"source-verified", "not-reproduced"} and OBSERVED_DISCLOSURE_RE.search(body):
                    raise LeviewError(f"{context}: unexercised phrasing may not claim observed execution")
                if behavioral_claim and verification_status == "not-reproduced" and CERTAINTY_LIMITATION_RE.search(body) is None:
                    raise LeviewError(f"{context}: not-reproduced phrasing must disclose missing runtime evidence")

        tone_record_value = finding["tone_pair_record"]
        if tone_record_value is not None and not isinstance(tone_record_value, str):
            raise LeviewError(f"{context}.tone_pair_record must be a path or null")
        tone_record = (
            relative_path(tone_record_value, f"{context}.tone_pair_record")
            if isinstance(tone_record_value, str)
            else None
        )
        expected_tone_record = f"tone/{finding_id.lower()}-tone-pair.md"
        if tone_record is not None and tone_record != expected_tone_record:
            raise LeviewError(
                f"{context}.tone_pair_record must be {expected_tone_record}"
            )
        if status == "complete" and tone_record is None:
            raise LeviewError(
                f"{context}: a complete review requires semantic tone-pair adjudication"
            )
        if folder is not None and tone_record is not None:
            validate_tone_pair_record(
                folder,
                tone_record,
                finding_id,
                direct,
                question,
                f"{context}.tone_pair_record",
                budget=artifact_budget,
                casual=casual,
                claim_kind=verification.get("claim_kind"),
            )

    rounds = review["clean_rounds"]
    if not isinstance(rounds, list):
        raise LeviewError("review.clean_rounds must be an array")
    previous_round = 0
    validated_rounds: list[dict[str, Any]] = []
    round_accepted_counts: list[int] = []
    seen_round_artifacts: set[str] = set()
    for index, raw_round in enumerate(rounds):
        context = f"review.clean_rounds[{index}]"
        round_data = strict_object(raw_round, ROUND_FIELDS, context)
        round_number = exact_int(round_data["round"], f"{context}.round", minimum=1)
        if round_number <= previous_round:
            raise LeviewError(f"{context}.round must be a strictly increasing positive integer")
        previous_round = round_number
        baseline_issues = exact_int(
            round_data["baseline_issues"], f"{context}.baseline_issues"
        )
        auditors = round_data["auditors"]
        if not isinstance(auditors, list) or not auditors:
            raise LeviewError(f"{context}.auditors must be a nonempty array")
        seen_auditors: set[str] = set()
        round_accepted_candidates = 0
        for auditor_index, raw_auditor in enumerate(auditors):
            auditor_context = f"{context}.auditors[{auditor_index}]"
            auditor = strict_object(raw_auditor, AUDITOR_FIELDS, auditor_context)
            name = clean_text(auditor["name"], f"{auditor_context}.name")
            if not SLUG_RE.fullmatch(name):
                raise LeviewError(
                    f"{auditor_context}.name must be a lowercase slug suitable for its "
                    "record filename"
                )
            if name in seen_auditors:
                raise LeviewError(f"{context}.auditors contains duplicate name: {name}")
            seen_auditors.add(name)
            role = clean_text(auditor["role"], f"{auditor_context}.role")
            if role not in AUDITOR_ROLES:
                raise LeviewError(f"{auditor_context}.role is unsupported")
            model = single_line_text(auditor["model"], f"{auditor_context}.model")
            reasoning_effort = single_line_text(
                auditor["reasoning_effort"], f"{auditor_context}.reasoning_effort"
            )
            substitution = single_line_text(
                auditor["substitution"], f"{auditor_context}.substitution"
            )
            focus = single_line_text(auditor["focus"], f"{auditor_context}.focus")
            whole_diff_focus_axes(focus, f"{auditor_context}.focus")
            known_comments = exact_int(
                auditor["known_comments"], f"{auditor_context}.known_comments"
            )
            candidates = exact_int(auditor["candidates"], f"{auditor_context}.candidates")
            adjudication = single_line_text(
                auditor["adjudication"], f"{auditor_context}.adjudication"
            )
            result = clean_text(auditor["result"], f"{auditor_context}.result")
            if result not in ROUND_RESULTS:
                raise LeviewError(f"{auditor_context}.result must be clean or dirty")
            if result == "dirty" and candidates == 0:
                raise LeviewError(
                    f"{auditor_context}: a dirty result requires at least one candidate"
                )
            accepted_candidates = candidates if result == "dirty" else 0
            limitations = single_line_string_list(
                auditor["limitations"], f"{auditor_context}.limitations"
            )
            artifact = relative_path(auditor["artifact"], f"{auditor_context}.artifact")
            if not artifact.startswith("rounds/"):
                raise LeviewError(f"{auditor_context}.artifact must live under rounds/")
            expected_artifact = f"rounds/round-{round_number:02d}-{name}.md"
            if artifact != expected_artifact:
                raise LeviewError(
                    f"{auditor_context}.artifact must be {expected_artifact}"
                )
            if artifact in seen_round_artifacts:
                raise LeviewError(f"round artifact is reused: {artifact}")
            seen_round_artifacts.add(artifact)
            if folder is not None:
                record = required_text_artifact(
                    folder,
                    artifact,
                    auditor_context,
                    required_parent="rounds",
                    budget=artifact_budget,
                )
                sections = validate_round_record(
                    record,
                    (
                        f"- Auditor: `{name}`",
                        f"- Role: `{role}`",
                        f"- Model: `{model}`",
                        f"- Reasoning effort: `{reasoning_effort}`",
                        f"- Substitution: {substitution}",
                        f"- Focus: {focus}",
                        f"- Baseline issues: `{round_data['baseline_issues']}`",
                        f"- Known comments: `{known_comments}`",
                        f"- Candidates: `{candidates}`",
                        f"- Adjudication: {adjudication}",
                        f"- Result: `{result}`",
                    ),
                    auditor_context,
                )
                accepted_candidates = validate_round_candidates(
                    sections, candidates, auditor_context
                )
                if result == "clean" and accepted_candidates:
                    raise LeviewError(
                        f"{auditor_context}: an accepted candidate requires a dirty result"
                    )
                if result == "dirty" and accepted_candidates == 0:
                    raise LeviewError(
                        f"{auditor_context}: a dirty result requires an accepted candidate"
                    )
                visible_limitations = substantive_markdown_text(
                    sections["## Limitations"]
                )
                for limitation in limitations:
                    rendered_limitation = substantive_markdown_text(limitation)
                    if not rendered_limitation or rendered_limitation not in visible_limitations:
                        raise LeviewError(
                            f"{auditor_context}.artifact omits limitation: {limitation}"
                        )
            round_accepted_candidates += accepted_candidates

        if validated_rounds:
            previous_baseline = validated_rounds[-1]["baseline_issues"]
            previous_accepted = round_accepted_counts[-1]
            if baseline_issues < previous_baseline:
                raise LeviewError(f"{context}.baseline_issues may never decrease")
            if previous_accepted == 0 and baseline_issues != previous_baseline:
                raise LeviewError(
                    f"{context}.baseline_issues must remain unchanged immediately "
                    "after a round with no accepted candidates"
                )
            if previous_accepted > 0 and baseline_issues <= previous_baseline:
                raise LeviewError(
                    f"{context}.baseline_issues must strictly increase immediately "
                    "after a round with accepted candidates"
                )
        validated_rounds.append(round_data)
        round_accepted_counts.append(round_accepted_candidates)

    manifest_round_artifacts = {
        path for path in artifact_manifest if path.startswith("rounds/")
    }
    if manifest_round_artifacts != seen_round_artifacts:
        missing = sorted(seen_round_artifacts - manifest_round_artifacts)
        extra = sorted(manifest_round_artifacts - seen_round_artifacts)
        details: list[str] = []
        if missing:
            details.append("missing from manifest: " + ", ".join(missing))
        if extra:
            details.append("unreferenced round files: " + ", ".join(extra))
        raise LeviewError(
            "review.clean_rounds must chronologically represent every round artifact ("
            + "; ".join(details)
            + ")"
        )

    source_diff_present = (
        artifact_snapshot_before is not None
        and "source.diff" in artifact_snapshot_before
    )
    if source_diff_present:
        assert folder is not None
        validate_source_diff(
            folder,
            review["base"],
            review["head"],
            access=_access,
        )

    if status == "complete":
        complete_base_digest = pinned_digest(review["base"], "review.base")
        complete_head_digest = pinned_digest(review["head"], "review.head")
        if len(complete_base_digest) != 40 or len(complete_head_digest) != 40:
            raise LeviewError("a complete review requires base and head Git commit SHAs")
        if (
            github_target is not None
            and github_target["head_sha"] != complete_head_digest
        ):
            raise LeviewError("review.head must equal review.target.github.head_sha")
        if folder is not None:
            validate_pinned_revisions(
                folder,
                review["base"],
                review["head"],
                access=_access,
            )
            if not source_diff_present:
                validate_source_diff(
                    folder,
                    review["base"],
                    review["head"],
                    access=_access,
                )
            if github_target is not None:
                validate_github_target_binding(
                    folder,
                    review,
                    github_target,
                    access=_access,
                )
        if github_target is not None:
            provider_for_binding = github_provider
            github_provider = None
            try:
                validate_github_provider_binding(
                    review,
                    github_target,
                    github_provider=provider_for_binding,
                )
            finally:
                provider_for_binding = None
        has_blocker = any(finding["label"] == "todo" for finding in findings)
        if has_blocker and verdict not in {
            "request-changes",
            "blocked",
        }:
            raise LeviewError(
                "a complete review with blocking todo findings must request changes or be blocked"
            )
        if not has_blocker and verdict in {"request-changes", "blocked"}:
            raise LeviewError(
                "a complete request-changes or blocked verdict requires a blocking todo finding"
            )
        if not findings and verdict != "approve":
            raise LeviewError("a complete review with no findings must use verdict approve")
        primary_reviewers = [
            participant
            for participant in validated_first_pass
            if participant["primary"]
        ]
        if {
            (participant["name"], participant["role"])
            for participant in primary_reviewers
        } != {("reviewer-a", "reviewer"), ("reviewer-b", "reviewer")}:
            raise LeviewError(
                "a complete review requires exactly reviewer-a and reviewer-b as primary reviewers"
            )
        primary_models = {participant["model"] for participant in primary_reviewers}
        primary_efforts = {
            participant["reasoning_effort"] for participant in primary_reviewers
        }
        if len(primary_models) != 1 or len(primary_efforts) != 1:
            raise LeviewError(
                "primary reviewers must use the same model and reasoning effort"
            )
        primary_model = next(iter(primary_models))
        primary_effort = next(iter(primary_efforts))
        primary_gpt_version = gpt_model_version(primary_model)
        if primary_gpt_version is not None and primary_gpt_version < (5, 6):
            raise LeviewError(
                "primary reviewers may not use a GPT model older than 5.6"
            )
        for participant in validated_first_pass:
            validate_declared_auditor_metadata(
                participant["model"],
                participant["reasoning_effort"],
                participant["substitution"],
                participant["name"],
                require_known_effort=participant["primary"],
            )
            if (
                participant["model"] == "gpt-5.6-sol"
                and participant["substitution"] != "none"
            ):
                raise LeviewError(
                    "gpt-5.6-sol participants must record substitution as none"
                )
            if (
                participant["primary"]
                and participant["model"] != "gpt-5.6-sol"
                and participant["substitution"] == "none"
            ):
                raise LeviewError(
                    "a substituted primary model requires an exact substitution disclosure"
                )
        if primary_effort not in STRONG_REASONING_EFFORTS:
            raise LeviewError(
                "primary reviewers must use xhigh or a stronger supported reasoning effort"
            )
        if len(validated_rounds) < 2:
            raise LeviewError("a complete review requires two consecutive clean rounds")
        last_two = validated_rounds[-2:]
        if last_two[1]["round"] != last_two[0]["round"] + 1:
            raise LeviewError("the final two clean round numbers must be consecutive")
        if any(
            auditor["result"] != "clean"
            for item in last_two
            for auditor in item["auditors"]
        ):
            raise LeviewError("every active auditor must be clean in the final two rounds")
        if any(item["baseline_issues"] != review["validated_issues"] for item in last_two):
            raise LeviewError(
                "the final clean rounds must use the current validated issue baseline"
            )
        participant_sets = [
            {(auditor["name"], auditor["role"]) for auditor in item["auditors"]}
            for item in last_two
        ]
        if participant_sets[0] != participant_sets[1]:
            raise LeviewError("the final clean rounds must include the same active auditors")
        expected_non_orchestrators = {
            (participant["name"], participant["role"])
            for participant in validated_first_pass
        }
        final_non_orchestrators = {
            (auditor["name"], auditor["role"])
            for auditor in last_two[-1]["auditors"]
            if auditor["role"] != "orchestrator"
        }
        if final_non_orchestrators != expected_non_orchestrators:
            raise LeviewError(
                "every first-pass reviewer and specialist must remain active in final clean rounds"
            )
        prior_focus = {
            auditor["name"]: whole_diff_focus_axes(
                auditor["focus"], f"final clean round focus for {auditor['name']}"
            )
            for auditor in last_two[0]["auditors"]
        }
        for auditor in last_two[1]["auditors"]:
            current_axes = whole_diff_focus_axes(
                auditor["focus"], f"final clean round focus for {auditor['name']}"
            )
            previous_axes = prior_focus[auditor["name"]]
            if len(current_axes - previous_axes) < 2 or len(previous_axes - current_axes) < 2:
                raise LeviewError(
                    "every active auditor must materially change focus between final clean rounds"
                )
        final_auditors = last_two[-1]["auditors"]
        if sum(auditor["role"] == "orchestrator" for auditor in final_auditors) != 1:
            raise LeviewError("final clean rounds require exactly one orchestrator")
        if sum(auditor["role"] == "reviewer" for auditor in final_auditors) < 2:
            raise LeviewError("final clean rounds require at least two independent reviewers")
        if any(
            auditor["known_comments"] != len(findings)
            for item in last_two
            for auditor in item["auditors"]
        ):
            raise LeviewError("final clean rounds must use the current consolidated comment count")
        first_pass_by_name = {
            participant["name"]: participant for participant in validated_first_pass
        }
        for item in last_two:
            auditors_by_name = {auditor["name"]: auditor for auditor in item["auditors"]}
            for auditor in item["auditors"]:
                validate_declared_auditor_metadata(
                    auditor["model"],
                    auditor["reasoning_effort"],
                    auditor["substitution"],
                    auditor["name"],
                    require_known_effort=auditor["name"] in {"reviewer-a", "reviewer-b"},
                )
                if (
                    auditor["model"] == "gpt-5.6-sol"
                    and auditor["substitution"] != "none"
                ):
                    raise LeviewError(
                        "gpt-5.6-sol round auditors must record substitution as none"
                    )
            for name, participant in first_pass_by_name.items():
                auditor = auditors_by_name.get(name)
                if auditor is None:
                    raise LeviewError(
                        "every first-pass participant must remain active in final clean rounds"
                    )
                if (
                    auditor["model"] != participant["model"]
                    or auditor["reasoning_effort"] != participant["reasoning_effort"]
                    or auditor["substitution"] != participant["substitution"]
                ):
                    raise LeviewError(
                        "clean-round declared metadata must match first-pass metadata"
                    )
        first_round_by_name = {
            auditor["name"]: auditor for auditor in last_two[0]["auditors"]
        }
        for auditor in last_two[1]["auditors"]:
            prior = first_round_by_name[auditor["name"]]
            if any(
                auditor[field] != prior[field]
                for field in ("model", "reasoning_effort", "substitution")
            ):
                raise LeviewError(
                    "every active auditor must retain identical declared metadata across clean rounds"
                )
        if folder is not None:
            brief_content = required_text_artifact(
                folder, "brief.md", "complete review", budget=artifact_budget
            )
            validate_complete_brief(
                brief_content,
                review,
                _access.repository,
                _access.repository_descriptor,
                _access.ensure_git_object_descriptor("complete review brief"),
            )

            adjudication_content = required_text_artifact(
                folder,
                "adjudication.md",
                "complete review",
                budget=artifact_budget,
            )
            adjudication_sections = require_sections(
                adjudication_content,
                (
                    "## Accepted findings",
                    "## Rejected or merged",
                    "## Issue accounting",
                    "## Merge recommendation",
                ),
                "complete review.adjudication.md",
            )
            validate_issue_accounting(
                adjudication_sections["## Issue accounting"],
                findings,
                review["validated_issues"],
                "complete review.adjudication.md.Issue accounting",
            )
            if adjudication_sections["## Merge recommendation"].strip("\n") != f"`{verdict}`":
                raise LeviewError(
                    "complete review.adjudication.md merge recommendation must match review.verdict"
                )

            first_pass_finding_ids: dict[str, list[str]] = {}
            for participant in validated_first_pass:
                content = required_text_artifact(
                    folder,
                    participant["artifact"],
                    "complete review",
                    budget=artifact_budget,
                )
                reviewer_sections = require_sections(
                    content,
                    ("## Scope", "## Findings", "## Clean categories", "## Limitations"),
                    f"complete review.{participant['artifact']}",
                )
                first_pass_finding_ids[participant["name"]] = validate_reviewer_findings(
                    reviewer_sections["## Findings"],
                    f"complete review.{participant['artifact']}.Findings",
                )

            assert _access is not None
            performed = _access.regular_file_exists(
                "cross-review-a.md", "complete review"
            ) or _access.regular_file_exists(
                "cross-review-b.md", "complete review"
            )
            skipped = _access.regular_file_exists(
                "cross-review-skip.md", "complete review"
            )
            if performed and skipped:
                raise LeviewError("complete review cannot both perform and skip cross-review")
            if performed:
                cross_contracts = (
                    ("cross-review-a.md", "B", "reviewer-b"),
                    ("cross-review-b.md", "A", "reviewer-a"),
                )
                for required, opposing_prefix, opposing_reviewer in cross_contracts:
                    content = required_text_artifact(
                        folder, required, "complete review", budget=artifact_budget
                    )
                    cross_sections = require_sections(
                        content,
                        ("## Verdicts", "## Most valuable", "## Drop or downgrade"),
                        f"complete review.{required}",
                    )
                    validate_cross_review_verdicts(
                        cross_sections["## Verdicts"],
                        opposing_prefix,
                        len(first_pass_finding_ids[opposing_reviewer]),
                        f"complete review.{required}.Verdicts",
                    )
            elif skipped:
                primary_candidate_count = sum(
                    len(first_pass_finding_ids[name])
                    for name in ("reviewer-a", "reviewer-b")
                )
                if findings or primary_candidate_count:
                    raise LeviewError(
                        "cross-review may be skipped only when there are no consolidated "
                        "findings or primary-reviewer candidates"
                    )
                content = required_text_artifact(
                    folder,
                    "cross-review-skip.md",
                    "complete review",
                    budget=artifact_budget,
                )
                require_sections(
                    content,
                    ("## Reason", "## Convergence", "## Orchestrator verification", "## Offer"),
                    "complete review.cross-review-skip.md",
                )
            else:
                raise LeviewError("complete review requires cross-review records or a valid skip")

    if _access is not None:
        assert folder is not None
        assert artifact_budget is not None
        assert artifact_snapshot_before is not None
        load_reply_desk(top, folder, artifact_budget)
        load_draft_source_context(top, folder, artifact_budget)
        validate_manifest_coverage(
            folder,
            artifact_manifest,
            artifact_snapshot_before,
            artifact_budget,
        )
        artifact_snapshot_after = snapshot_artifact_tree(
            _access,
            "review artifact stable snapshot",
        )
        if artifact_snapshot_after != artifact_snapshot_before:
            raise LeviewError("review artifact tree changed during validation")
        _access.verify_current_identity("review validation")
    return top


def load_review(
    folder: Path,
    *,
    github_provider: GitHubProviderClient | None = None,
    _access: ArtifactDirectory | None = None,
) -> dict[str, Any]:
    if _access is None:
        provider_for_loading = github_provider
        github_provider = None
        try:
            with ArtifactDirectory(folder) as owned_access:
                return load_review(
                    folder,
                    github_provider=provider_for_loading,
                    _access=owned_access,
                )
        finally:
            provider_for_loading = None
    descriptor: int | None = None
    bindings: list[tuple[int, str, tuple[int, int]]] = []
    try:
        descriptor, bindings = _access.open_regular("review.json", "review.json")
        try:
            source_metadata = os.fstat(descriptor)
            source_size = source_metadata.st_size
        except OSError as error:
            raise LeviewError("unable to inspect review.json") from error
        if source_size > MAX_REVIEW_JSON_BYTES:
            raise LeviewError(
                f"review.json exceeds the {MAX_REVIEW_JSON_BYTES}-byte safety limit"
            )
        chunks: list[bytes] = []
        remaining = MAX_REVIEW_JSON_BYTES + 1
        try:
            while remaining > 0:
                chunk = os.read(descriptor, min(1024 * 1024, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
        except OSError as error:
            raise LeviewError("unable to read review.json") from error
        raw_bytes = b"".join(chunks)
        if stable_file_state(os.fstat(descriptor)) != stable_file_state(
            source_metadata
        ):
            raise LeviewError("review.json changed while it was being read")
        if len(raw_bytes) > MAX_REVIEW_JSON_BYTES:
            raise LeviewError(
                f"review.json exceeds the {MAX_REVIEW_JSON_BYTES}-byte safety limit"
            )
        try:
            raw = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as error:
            raise LeviewError("review.json must be UTF-8") from error
        if "\r" in raw:
            raise LeviewError("review.json must use LF newlines")
        if raw.count("\n") > MAX_TEXT_LINES:
            raise LeviewError(f"review.json contains more than {MAX_TEXT_LINES} lines")
        if not raw.endswith("\n"):
            raise LeviewError("review.json must end with a newline")
        validate_json_nesting(raw)
        try:
            data = json.loads(raw, object_pairs_hook=unique_json_object)
        except (json.JSONDecodeError, ValueError) as error:
            raise LeviewError(f"invalid review.json: {error}") from error
        except RecursionError as error:
            raise LeviewError("review.json is nested too deeply") from error

        initial_state = stable_file_state(source_metadata)
        _access.retain_review_json(descriptor, bindings, initial_state)
        descriptor = None
        bindings = []
        provider_for_validation = github_provider
        github_provider = None
        try:
            try:
                return validate_review(
                    data,
                    folder,
                    github_provider=provider_for_validation,
                    _access=_access,
                )
            except BaseException:
                _access.release_review_json()
                raise
        finally:
            provider_for_validation = None
    finally:
        descriptors = {
            parent_descriptor
            for parent_descriptor, _name, _identity in bindings
        }
        if descriptor is not None:
            descriptors.add(descriptor)
        bindings.clear()
        close_owned_descriptors(descriptors, "review.json loading cleanup")


def unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise LeviewError(f"review.json contains duplicate object key: {key}")
        result[key] = value
    return result


def resolve_folder(value: str | Path) -> Path:
    try:
        path = Path(os.path.abspath(os.fspath(Path(value).expanduser())))
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError("unable to normalize the artifact input") from error
    folder = path.parent if path.name == "review.json" else path
    artifact_coordinates(folder)
    return folder


def location_label(finding: dict[str, Any]) -> str:
    if finding["scope"] == "review-level":
        return "Review-level"
    location = finding["location"]
    return f"{location['path']}:{location['line']} on {location['side'].upper()}"


def verdict_label(value: str) -> str:
    return value.replace("-", " ").title()


def markdown_fence_for(value: str) -> str:
    """Return a backtick fence longer than every run in an exact payload."""
    longest = max((len(match.group(0)) for match in re.finditer(r"`+", value)), default=0)
    return "`" * max(3, longest + 1)


def markdown_fenced_text(value: str, language: str = "text") -> str:
    """Fence one payload without adding a byte to its logical code contents."""
    fence = markdown_fence_for(value)
    separator = "" if value.endswith("\n") else "\n"
    return f"{fence}{language}\n{value}{separator}{fence}"


def markdown_link_label(value: str) -> str:
    """Escape generated plain-text link labels without changing their display text."""
    return "".join(
        f"\\{character}" if character in string.punctuation else character
        for character in value
    )


def render_review_markdown(data: dict[str, Any]) -> str:
    review = data["review"]
    findings = data["findings"]
    lines = [f"# {review['title']}", ""]
    if review["subtitle"]:
        lines.extend([review["subtitle"], ""])
    status_text = "Complete review" if review["status"] == "complete" else "Draft review"
    verdict_prefix = "Verdict" if review["status"] == "complete" else "Verdict (provisional)"
    lines.extend(
        [
            f"Status: **{status_text}**",
            f"{verdict_prefix}: {verdict_label(review['verdict'])}",
            "",
            review["summary"],
            "",
            f"Validated issues: {review['validated_issues']}",
            f"Consolidated comments: {len(findings)}",
            "",
        ]
    )
    if review["status"] == "draft":
        lines.extend(
            [
                "> Draft artifact: round results are reported historical/current records, not a "
                "completion certification.",
                "",
            ]
        )
    lines.extend(
        [
            "> **Auditor metadata disclosure:** " + AUDITOR_METADATA_DISCLOSURE,
            "",
        ]
    )
    if review["target_url"]:
        markdown_target = review["target_url"].replace("<", "%3C").replace(">", "%3E")
        lines.extend([f"Target: [Open review target](<{markdown_target}>)", ""])

    for scope, heading in (("inline", "Inline comments"), ("review-level", "Review-level comments")):
        scoped = [finding for finding in findings if finding["scope"] == scope]
        if not scoped:
            continue
        lines.extend([f"## {heading}", ""])
        for finding in scoped:
            metadata = [
                f"- Label: `{finding['label']}`",
                f"- Question-style label: `{finding['question_label']}`",
                f"- Severity: `{finding['severity']}`",
                f"- Verification: `{finding['verification']['status']}` - {finding['verification']['summary']}",
                f"- Introduced by this change: `{'yes' if finding['introduced_by_pr'] else 'no'}`",
            ]
            if "casual" in finding:
                metadata.insert(2, f"- Casual-style label: `{finding['casual_label']}`")
                metadata.insert(5, f"- Claim kind: `{finding['verification']['claim_kind']}`")
            record = finding["verification"]["record"]
            if record is not None:
                metadata.append(
                    f"- Evidence record: [{markdown_link_label(record)}]({artifact_href(record)})"
                )
            for artifact in finding["verification"]["artifacts"]:
                metadata.append(
                    f"- Evidence artifact: [{markdown_link_label(artifact)}]"
                    f"({artifact_href(artifact)})"
                )
            lines.extend(
                [
                    f"### {finding['id']} - {location_label(finding)} - {finding['title']}",
                    "",
                    *metadata,
                    "",
                ]
            )
            for command_index, command in enumerate(
                finding["verification"]["commands"], start=1
            ):
                lines.extend(
                    [
                        f"##### Verification command {command_index}",
                        "",
                        markdown_fenced_text(command),
                        "",
                    ]
                )
            lines.extend(
                [
                    "#### Direct",
                    "",
                    finding["direct"],
                    "",
                    "#### Collaborative question style",
                    "",
                    finding["question"],
                    "",
                ]
            )
            if "casual" in finding:
                lines.extend(["#### Casual style", "", finding["casual"], ""])

    if review["limitations"]:
        lines.extend(["## Limitations", ""])
        lines.extend(f"- {item}" for item in review["limitations"])
        lines.append("")

    if review["clean_rounds"]:
        lines.extend(["## Audit rounds", ""])
        for item in review["clean_rounds"]:
            auditors = ", ".join(
                f"`{auditor['name']}` ({auditor['role']}: "
                f"{'reported ' if review['status'] == 'draft' else ''}{auditor['result']})"
                for auditor in item["auditors"]
            )
            result = "clean" if all(
                auditor["result"] == "clean" for auditor in item["auditors"]
            ) else "dirty"
            display_result = result if review["status"] == "complete" else f"reported {result}"
            lines.append(
                f"- Round {item['round']}: `{display_result}` against baseline "
                f"`{item['baseline_issues']}` - {auditors}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def strong_delimiter_positions(
    value: str,
    code_ranges: list[tuple[int, int]],
    label_ends: dict[int, int],
    parenthesis_ends: dict[int, int],
    references: dict[str, tuple[str, str | None]] | None,
) -> tuple[set[int], set[int]]:
    """Pair supported ``**`` runs with CommonMark-style flanking in one pass."""
    stack: list[int] = []
    opening_positions: set[int] = set()
    closing_positions: set[int] = set()
    code_index = 0
    delimiter_pairs = 0
    index = 0
    while index < len(value):
        while code_index < len(code_ranges) and index >= code_ranges[code_index][1]:
            code_index += 1
        if (
            code_index < len(code_ranges)
            and code_ranges[code_index][0] <= index < code_ranges[code_index][1]
        ):
            index = code_ranges[code_index][1]
            continue
        if (
            value[index] == "\\"
            and index + 1 < len(value)
            and value[index + 1] in string.punctuation
        ):
            index += 2
            continue
        if value[index] == "[":
            parsed_link = inline_markdown_link_at(
                value, index, label_ends, parenthesis_ends
            )
            if parsed_link is None and references:
                parsed_link = reference_markdown_link_at(
                    value, index, label_ends, references
                )
            if parsed_link is not None:
                index = parsed_link[3]
                continue
        if value[index] == "<":
            autolink = markdown_autolink_at(value, index)
            if autolink is not None:
                index = autolink[2]
                continue
        if value[index] != "*":
            index += 1
            continue
        run_end = index + 1
        while run_end < len(value) and value[run_end] == "*":
            run_end += 1
        pair_count = (run_end - index) // 2
        if pair_count == 0:
            index = run_end
            continue
        before = value[index - 1] if index > 0 else "\n"
        after = value[run_end] if run_end < len(value) else "\n"
        before_whitespace = before.isspace()
        after_whitespace = after.isspace()
        before_punctuation = before in string.punctuation
        after_punctuation = after in string.punctuation
        can_open = not after_whitespace and (
            not after_punctuation or before_whitespace or before_punctuation
        )
        can_close = not before_whitespace and (
            not before_punctuation or after_whitespace or after_punctuation
        )
        delimiter_pairs += pair_count
        if delimiter_pairs > MAX_MARKDOWN_DELIMITER_RUNS:
            raise LeviewError("Markdown contains too many strong delimiter pairs")
        closing_count = min(pair_count, len(stack)) if can_close else 0
        for pair_index in range(closing_count):
            position = index + pair_index * 2
            opening = stack.pop()
            opening_positions.add(opening)
            closing_positions.add(position)
        if can_open:
            for pair_index in range(closing_count, pair_count):
                position = index + pair_index * 2
                stack.append(position)
        index = run_end
    return opening_positions, closing_positions


def render_inline(
    value: str,
    references: dict[str, tuple[str, str | None]] | None = None,
    *,
    allow_links: bool = True,
    link_anchors: bool = True,
) -> str:
    output: list[str] = []
    if allow_links or "**" in value:
        label_ends, parenthesis_ends = markdown_structure_maps(value)
    else:
        label_ends, parenthesis_ends = {}, {}
    code_ranges = markdown_code_ranges(value)
    strong_openings, strong_closings = strong_delimiter_positions(
        value,
        code_ranges,
        label_ends,
        parenthesis_ends,
        references,
    )
    code_index = 0
    index = 0
    while index < len(value):
        while code_index < len(code_ranges) and index >= code_ranges[code_index][1]:
            code_index += 1
        if (
            value[index] == "\\"
            and index + 1 < len(value)
            and value[index + 1] in string.punctuation
        ):
            output.append(html.escape(value[index + 1]))
            index += 2
            continue
        if code_index < len(code_ranges) and code_ranges[code_index][0] == index:
            code_end = code_ranges[code_index][1]
            run_end = index
            while run_end < len(value) and value[run_end] == "`":
                run_end += 1
            delimiter = value[index:run_end]
            close_start = code_end - len(delimiter)
            if delimiter and value[close_start:code_end] == delimiter:
                output.append("<code>" + html.escape(value[run_end:close_start]) + "</code>")
            else:
                output.append(html.escape(value[index:code_end]))
            index = code_end
            code_index += 1
            continue
        if index in strong_openings:
            output.append("<strong>")
            index += 2
            continue
        if index in strong_closings:
            output.append("</strong>")
            index += 2
            continue
        if allow_links and value[index] == "[":
            parsed_link = inline_markdown_link_at(
                value, index, label_ends, parenthesis_ends
            )
            if parsed_link is None and references:
                parsed_link = reference_markdown_link_at(
                    value, index, label_ends, references
                )
            if parsed_link:
                label, url, title, end = parsed_link
                href = safe_render_href(url)
                if href is None:
                    output.append(html.escape(value[index:end]))
                elif not link_anchors:
                    output.append(
                        render_inline(
                            label,
                            references,
                            allow_links=False,
                            link_anchors=False,
                        )
                    )
                else:
                    external = urlparse(href).scheme in {"http", "https"}
                    external_attributes = (
                        ' target="_blank" rel="noopener noreferrer"' if external else ""
                    )
                    title_attribute = (
                        f' title="{html.escape(title, quote=True)}"'
                        if title is not None
                        else ""
                    )
                    output.append(
                        '<a href="'
                        + html.escape(href, quote=True)
                        + '"'
                        + external_attributes
                        + title_attribute
                        + ">"
                        + render_inline(
                            label,
                            references,
                            allow_links=False,
                            link_anchors=link_anchors,
                        )
                        + "</a>"
                    )
                index = end
                continue
        if allow_links and value[index] == "<":
            autolink = markdown_autolink_at(value, index)
            if autolink:
                display, target, end = autolink
                href = safe_render_href(target)
                if href is None:
                    output.append(html.escape(value[index:end]))
                elif not link_anchors:
                    output.append(html.escape(display))
                else:
                    output.append(
                        '<a href="'
                        + html.escape(href, quote=True)
                        + '" target="_blank" rel="noopener noreferrer">'
                        + html.escape(display)
                        + "</a>"
                    )
                index = end
                continue
        if value[index] == "\n":
            output.append("<br>")
        else:
            output.append(html.escape(value[index]))
        index += 1
    return "".join(output)


def inline_markdown_plain_text(value: str) -> str:
    """Return the visible text of supported inline Markdown for metadata contexts."""
    extractor = VisibleHTMLExtractor()
    extractor.feed(render_inline(value, link_anchors=False))
    extractor.close()
    return "".join(extractor.output)


FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
UNORDERED_RE = re.compile(r"^\s*[-+*]\s+(.+)$")
ORDERED_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$")


def fence_opening(value: str) -> tuple[str, str] | None:
    match = FENCE_RE.match(value)
    if not match:
        return None
    delimiter, info = match.groups()
    if delimiter[0] == "`" and "`" in info:
        return None
    return delimiter, info.strip()


def closes_fence(value: str, delimiter: str) -> bool:
    stripped = value.lstrip(" ")
    if len(value) - len(stripped) > 3:
        return False
    character = re.escape(delimiter[0])
    return re.fullmatch(rf"{character}{{{len(delimiter)},}}[ \t]*", stripped) is not None


def render_markdown_blocks(value: str) -> str:
    references, definition_ranges = reference_definitions(value)
    lines = value.splitlines()
    line_offsets: list[int] = []
    offset = 0
    for line_with_ending in value.splitlines(keepends=True):
        line_offsets.append(offset)
        offset += len(line_with_ending)
    definition_line_indexes: set[int] = set()
    definition_index = 0
    for line_index, line_offset in enumerate(line_offsets):
        while (
            definition_index < len(definition_ranges)
            and line_offset >= definition_ranges[definition_index][1]
        ):
            definition_index += 1
        if (
            definition_index < len(definition_ranges)
            and definition_ranges[definition_index][0]
            <= line_offset
            < definition_ranges[definition_index][1]
        ):
            definition_line_indexes.add(line_index)

    def definition_line(line_index: int) -> bool:
        return line_index in definition_line_indexes

    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        fence = fence_opening(line)
        if fence:
            delimiter, language = fence
            index += 1
            code_lines: list[str] = []
            while index < len(lines) and not closes_fence(lines[index], delimiter):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            language_attr = (
                f' data-language="{html.escape(language, quote=True)}"' if language else ""
            )
            output.append(
                f"<pre{language_attr}><code>{html.escape(chr(10).join(code_lines))}</code></pre>"
            )
            continue
        if definition_line(index):
            # Definitions affect the preview but are not visible Markdown content.
            index += 1
            continue
        unordered = UNORDERED_RE.match(line)
        if unordered:
            items: list[str] = []
            while index < len(lines):
                match = UNORDERED_RE.match(lines[index])
                if not match:
                    break
                items.append(f"<li>{render_inline(match.group(1), references)}</li>")
                index += 1
            output.append("<ul>" + "".join(items) + "</ul>")
            continue
        ordered = ORDERED_RE.match(line)
        if ordered:
            items = []
            while index < len(lines):
                match = ORDERED_RE.match(lines[index])
                if not match:
                    break
                items.append(f"<li>{render_inline(match.group(1), references)}</li>")
                index += 1
            output.append("<ol>" + "".join(items) + "</ol>")
            continue
        if line.startswith("> "):
            quotes: list[str] = []
            while index < len(lines) and lines[index].startswith("> "):
                quotes.append(lines[index][2:])
                index += 1
            output.append(
                "<blockquote>"
                + render_inline("\n".join(quotes), references)
                + "</blockquote>"
            )
            continue
        paragraph = [line]
        index += 1
        while index < len(lines):
            next_line = lines[index]
            if (
                not next_line.strip()
                or fence_opening(next_line)
                or UNORDERED_RE.match(next_line)
                or ORDERED_RE.match(next_line)
                or next_line.startswith("> ")
                or definition_line(index)
            ):
                break
            paragraph.append(next_line)
            index += 1
        output.append(
            "<p>" + render_inline("\n".join(paragraph), references) + "</p>"
        )
    return "".join(output)


STYLE = r"""
:root {
  color-scheme: light;
  --canvas: #e8eae3;
  --paper: #f6f5ef;
  --paper-deep: #dedfd7;
  --ink: #292a27;
  --muted: #686962;
  --faint: #898a82;
  --rule: #c7c8bf;
  --accent: #c4122c;
  --accent-bright: #fa2742;
  --accent-soft: #f7d9dc;
  --question: #1d665d;
  --question-soft: #dbeae5;
  --warning: #8a5a13;
  --display: Charter, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", serif;
  --body: "Avenir Next", Avenir, "Gill Sans", "Trebuchet MS", sans-serif;
  --code: "Berkeley Mono", "Cascadia Code", "SFMono-Regular", Consolas, monospace;
  --ease: cubic-bezier(.16, 1, .3, 1);
  --page: min(96rem, calc(100vw - 2rem));
}

:root[data-theme="dark"] {
  color-scheme: dark;
  --canvas: #191a18;
  --paper: #222320;
  --paper-deep: #2b2c29;
  --ink: #f0efe8;
  --muted: #bbb9af;
  --faint: #929087;
  --rule: #454640;
  --accent: #ff6d80;
  --accent-bright: #ff6d80;
  --accent-soft: #48272c;
  --question: #79cbbb;
  --question-soft: #243c37;
  --warning: #e3b35e;
}

* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  min-width: 20rem;
  color: var(--ink);
  background-color: var(--canvas);
  background-image:
    linear-gradient(90deg, transparent 0 4.4rem, color-mix(in srgb, var(--accent) 24%, transparent) 4.4rem 4.46rem, transparent 4.46rem),
    repeating-linear-gradient(0deg, transparent 0 2.45rem, color-mix(in srgb, var(--rule) 30%, transparent) 2.45rem 2.5rem);
  font: 400 1rem/1.62 var(--body);
  text-rendering: optimizeLegibility;
}

button, input, select { font: inherit; }
button, select { cursor: pointer; }
button:disabled { cursor: not-allowed; opacity: .5; }
a { color: var(--accent); text-underline-offset: .18em; }
button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
.masthead button:focus-visible, .masthead a:focus-visible {
  outline-color: #f6f5ef;
}

.skip-link {
  position: fixed; top: .7rem; left: .7rem; z-index: 100; transform: translateY(calc(-100% - 1rem));
  padding: .62rem .82rem; color: #f6f5ef; background: #292a27; border: 2px solid var(--accent-bright);
  border-radius: .15rem; font-size: .78rem; font-weight: 800; transition: transform 160ms var(--ease);
}
.skip-link:focus-visible { transform: translateY(0); }

.masthead {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  align-items: center;
  gap: .65rem;
  min-height: 4.4rem;
  padding: .72rem max(1rem, calc((100vw - 96rem) / 2));
  color: #f6f5ef;
  background: #292a27;
  background: color-mix(in srgb, #292a27 96%, transparent);
  border-bottom: 3px solid var(--accent-bright);
}

.wordmark {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: .75rem;
  margin-right: auto;
  font-size: .74rem;
  font-weight: 800;
  letter-spacing: .16em;
  text-transform: uppercase;
  overflow-wrap: anywhere;
}

.wordmark-mark {
  display: grid;
  place-items: center;
  width: 2.25rem;
  height: 2.25rem;
  color: #191919;
  background: var(--accent-bright);
  font: 800 .72rem/1 var(--code);
  transform: rotate(-2deg);
}

.top-action {
  min-height: 2.6rem;
  padding: .52rem .78rem;
  color: #f6f5ef;
  background: transparent;
  border: 1px solid #898a82;
  border-radius: .18rem;
  font-size: .76rem;
  font-weight: 750;
  overflow-wrap: anywhere;
}
.top-action:hover { background: #3a3b37; }
.top-action.primary { color: #292a27; background: #f6f5ef; border-color: #f6f5ef; }

.layout {
  display: grid;
  grid-template-columns: minmax(15rem, 19rem) minmax(0, 1fr);
  gap: clamp(2rem, 5vw, 6rem);
  width: var(--page);
  margin: 0 auto;
  padding: clamp(3rem, 7vw, 7.5rem) 0 9rem;
}

.rail {
  position: sticky;
  top: 6.4rem;
  align-self: start;
  max-height: calc(100vh - 7.5rem);
  overflow: auto;
  padding: 0 1rem 2rem 0;
  scrollbar-width: thin;
}

.rail-kicker, .eyebrow {
  margin: 0 0 .75rem;
  color: var(--accent);
  font-size: .7rem;
  font-weight: 850;
  letter-spacing: .17em;
  text-transform: uppercase;
}
.rail-title { margin: 0 0 1.4rem; font: 500 1.5rem/1.1 var(--display); }

.metrics {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1px;
  margin-bottom: 1.5rem;
  background: var(--rule);
  border: 1px solid var(--rule);
}
.metric { padding: .78rem; background: var(--paper); }
.metric strong { display: block; font: 600 1.55rem/1 var(--display); }
.metric span { color: var(--muted); font-size: .68rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }

.field-label { display: block; margin: 1rem 0 .35rem; color: var(--muted); font-size: .72rem; font-weight: 800; text-transform: uppercase; }
.filter-field {
  width: 100%; min-height: 2.7rem; padding: .65rem .72rem; color: var(--ink);
  background: var(--paper); border: 1px solid var(--muted); border-radius: .15rem;
}
.filter-field::placeholder { color: var(--muted); opacity: 1; }
.shown-count { margin: .7rem 0 1.2rem; color: var(--muted); font-size: .74rem; font-weight: 750; }
.toc { display: grid; gap: .1rem; margin: 0; padding: 0; list-style: none; }
.toc a { display: block; padding: .38rem 0; color: var(--muted); font-size: .76rem; line-height: 1.35; text-decoration: none; }
.toc a:hover { color: var(--accent); }
.toc li[hidden] { display: none; }

.report { min-width: 0; }
.hero { position: relative; margin-bottom: clamp(4rem, 8vw, 8rem); }
.hero::before {
  content: ""; position: absolute; top: -1.5rem; left: -.9rem; width: 5.5rem; height: .38rem;
  background: var(--accent); transform: rotate(-3deg); transform-origin: left;
}
.hero h1 {
  max-width: 13ch; margin: 0; font: 500 clamp(3.4rem, 7vw, 7.4rem)/.88 var(--display);
  letter-spacing: -.058em; overflow-wrap: anywhere;
}
.subtitle { max-width: 52rem; margin: 2rem 0 0; color: var(--muted); font: 500 clamp(1.15rem, 2vw, 1.65rem)/1.4 var(--display); overflow-wrap: anywhere; }
.verdict-line { display: flex; flex-wrap: wrap; align-items: center; gap: .75rem; margin: 2.2rem 0 0; }
.verdict-line > * { min-width: 0; overflow-wrap: anywhere; }
.verdict {
  padding: .45rem .64rem; color: var(--paper); background: var(--accent);
  border-radius: .12rem; font-size: .72rem; font-weight: 850; letter-spacing: .09em; text-transform: uppercase;
}
.status { color: var(--muted); font-size: .76rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
.summary { max-width: 70ch; margin: 1.5rem 0 0; padding-left: 1.2rem; border-left: 1px solid var(--accent); overflow-wrap: anywhere; }
.auditor-disclosure { max-width: 78ch; margin: 1.25rem 0 0; color: var(--muted); font-size: .82rem; line-height: 1.55; overflow-wrap: anywhere; }

.view-toolbar {
  position: sticky; top: 5.15rem; z-index: 15; display: flex; flex-wrap: wrap; align-items: center;
  gap: .55rem; margin: 0 0 3rem; padding: .7rem; background: var(--canvas);
  background: color-mix(in srgb, var(--canvas) 94%, transparent);
  border: 1px solid var(--rule);
}
.view-toolbar-label { margin-right: auto; font-size: .72rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
.view-toolbar > * { min-width: 0; }
.view-button {
  min-height: 2.35rem; padding: .42rem .72rem; color: var(--muted); background: transparent;
  border: 1px solid transparent; border-radius: .12rem; font-size: .74rem; font-weight: 800;
}
.view-button[aria-pressed="true"] { color: var(--ink); background: var(--paper); border-color: var(--rule); }

.section-title {
  margin: 5rem 0 1.4rem; padding-bottom: .75rem; border-bottom: 1px solid var(--ink);
  font: 500 clamp(2rem, 3.5vw, 3.2rem)/1 var(--display); letter-spacing: -.035em;
}
.finding-group[hidden] { display: none; }

.finding { container-type: inline-size; position: relative; padding: 2.2rem 0 2.8rem; border-bottom: 1px solid var(--rule); scroll-margin-top: 10rem; }
.finding[hidden] { display: none; }
.finding-head { display: grid; grid-template-columns: 4.2rem minmax(0, 1fr); gap: 1rem; align-items: start; }
.finding-number { color: var(--accent); font: 750 .9rem/1.3 var(--code); }
.finding h3 { margin: 0; font: 550 clamp(1.35rem, 2vw, 1.85rem)/1.15 var(--display); letter-spacing: -.02em; overflow-wrap: anywhere; }
.location { margin: .55rem 0 0; color: var(--muted); font: 650 .78rem/1.4 var(--code); overflow-wrap: anywhere; }
.badges { display: flex; flex-wrap: wrap; gap: .42rem; margin: 1rem 0 0 5.2rem; }
.badge { padding: .3rem .5rem; border: 1px solid var(--rule); border-radius: 999px; color: var(--muted); font-size: .66rem; font-weight: 850; letter-spacing: .065em; text-transform: uppercase; }
.badge.label-todo { color: var(--accent); border-color: color-mix(in srgb, var(--accent) 45%, var(--rule)); }
.badge.label-question, .badge.label-suggestion { color: var(--question); border-color: color-mix(in srgb, var(--question) 45%, var(--rule)); }

.variants { display: grid; grid-template-columns: 1fr 1fr; gap: 1px; margin: 1.7rem 0 0 5.2rem; background: var(--rule); border: 1px solid var(--rule); }
.variant { position: relative; min-width: 0; padding: clamp(1.15rem, 2.6vw, 2rem); background: var(--paper); }
.variant-question { background: color-mix(in srgb, var(--question-soft) 48%, var(--paper)); }
.variant-label { margin: 0 7rem 1.15rem 0; color: var(--muted); font-size: .68rem; font-weight: 850; letter-spacing: .13em; text-transform: uppercase; }
.variant-question .variant-label { color: var(--question); }
.code-preview { margin: 1.7rem 0 0 5.2rem; border: 1px solid var(--rule); background: var(--paper-deep); }
.code-preview-head { display: flex; flex-wrap: wrap; gap: .4rem .8rem; align-items: baseline; padding: .65rem .75rem; border-bottom: 1px solid var(--rule); color: var(--muted); font-size: .72rem; }
.code-preview-head strong { color: var(--ink); letter-spacing: .08em; text-transform: uppercase; }
.code-preview-head code { margin-left: auto; overflow-wrap: anywhere; color: var(--muted); font: .7rem/1.35 var(--code); }
.code-frame { margin: 0; padding: .55rem 0; overflow: auto; font: .78rem/1.6 var(--code); }
.code-line { display: grid; grid-template-columns: 3.5rem minmax(0, 1fr); min-width: max-content; padding: 0 .75rem 0 0; white-space: pre; }
.code-line-anchor { background: color-mix(in srgb, var(--accent) 14%, transparent); box-shadow: inset .22rem 0 var(--accent); }
.code-line-number { padding-right: .8rem; color: var(--faint); text-align: right; user-select: none; }
.code-line-anchor .code-line-number { color: var(--accent); font-weight: 800; }
.code-line > code { color: var(--ink); }
.code-preview-note { margin: 0; padding: .45rem .75rem .65rem; color: var(--muted); font-size: .72rem; }
.copy-button {
  position: absolute; top: 1rem; right: 1rem; min-height: 2.2rem; padding: .36rem .58rem;
  color: var(--accent); background: transparent; border: 1px solid color-mix(in srgb, var(--accent) 38%, var(--rule));
  border-radius: .12rem; font-size: .68rem; font-weight: 850; letter-spacing: .04em; text-transform: uppercase;
}
.variant-question .copy-button { color: var(--question); border-color: color-mix(in srgb, var(--question) 45%, var(--rule)); }
.copy-button:hover { background: var(--accent-soft); }
.variant-question .copy-button:hover { background: var(--question-soft); }
.comment-prose { overflow-wrap: anywhere; }
.comment-prose p { margin: 0 0 .85rem; }
.comment-prose p:last-child { margin-bottom: 0; }
.comment-prose code { padding: .07em .28em; color: var(--ink); background: var(--paper-deep); border-radius: .12rem; font: .88em/1.45 var(--code); overflow-wrap: anywhere; }
.comment-prose pre { overflow: auto; padding: 1rem; background: var(--paper-deep); border: 1px solid var(--rule); }
.comment-prose pre code { padding: 0; background: transparent; }
.comment-prose blockquote { margin: 1rem 0; padding-left: 1rem; border-left: 2px solid var(--accent); }
.comment-prose li + li { margin-top: .35rem; }

.evidence { margin: 1rem 0 0 5.2rem; color: var(--muted); }
.evidence summary { width: fit-content; cursor: pointer; font-size: .75rem; font-weight: 800; }
.evidence-body { max-width: 72ch; margin: .65rem 0 0; padding: .9rem 1rem; background: color-mix(in srgb, var(--paper) 55%, transparent); border-left: 2px solid var(--rule); font-size: .84rem; }
.evidence-body p { margin: .25rem 0; }
.evidence-body code { font-family: var(--code); }
.evidence-body pre {
  margin: .45rem 0; padding: .65rem .75rem; overflow: auto; white-space: pre-wrap;
  color: var(--ink); background: var(--paper-deep); border: 1px solid var(--rule);
}
.evidence-body code, .evidence-body a { overflow-wrap: anywhere; word-break: break-word; }

.audit-panel { margin-top: 5rem; padding: 2rem 0; border-top: 1px solid var(--ink); }
.audit-panel h2 { margin: 0 0 1.2rem; font: 500 2.2rem/1 var(--display); }
.rounds { display: grid; gap: 1px; background: var(--rule); border: 1px solid var(--rule); }
.round { display: grid; grid-template-columns: 6rem 1fr auto; gap: 1rem; padding: 1rem; background: var(--paper); align-items: center; }
.round > * { min-width: 0; overflow-wrap: anywhere; }
.round strong { font-family: var(--code); }
.round-result { color: var(--question); font-size: .72rem; font-weight: 850; text-transform: uppercase; }
.limitations { margin-top: 2rem; color: var(--muted); }
.empty-state { margin: 4rem 0; padding: 2rem; color: var(--muted); background: var(--paper); border: 1px solid var(--rule); }
.empty-state h2 { margin: 0 0 .5rem; color: var(--ink); font: 550 2rem/1.05 var(--display); }
.empty-state p { margin: 0; }

.toast {
  position: fixed; right: 1.2rem; bottom: 1.2rem; z-index: 60; transform: translateY(.8rem);
  padding: .7rem .95rem; color: #f6f5ef; background: #292a27; border: 1px solid #686962;
  border-radius: .15rem; opacity: 0; pointer-events: none; transition: opacity 160ms var(--ease), transform 160ms var(--ease);
}
.toast.show { opacity: 1; transform: translateY(0); }
.copy-source { position: fixed; left: -10000px; top: 0; width: 1px; height: 1px; opacity: 0; }
.manual-copy {
  position: fixed; inset: 0; z-index: 70; display: grid; place-items: start center; padding: 1rem;
  overflow: auto; overscroll-behavior: contain;
  background: rgba(25, 25, 25, .72);
  background: color-mix(in srgb, #191919 72%, transparent);
}
.manual-copy[hidden] { display: none; }
.manual-copy-panel {
  width: min(48rem, 100%); max-height: calc(100vh - 2rem); max-block-size: calc(100dvh - 2rem);
  padding: 1.25rem; overflow: auto; color: var(--ink); background: var(--paper);
  border: 2px solid var(--accent); box-shadow: 0 1.5rem 5rem #0008;
}
.manual-copy-panel h2 { margin: 0 0 .45rem; font: 550 1.5rem/1.1 var(--display); }
.manual-copy-panel p { margin: 0 0 .85rem; color: var(--muted); }
.manual-copy-text {
  width: 100%; min-block-size: 8rem; block-size: min(14rem, 40dvh); max-block-size: 14rem;
  resize: vertical; padding: .85rem; color: var(--ink);
  background: var(--canvas); border: 1px solid var(--muted); font: .82rem/1.5 var(--code);
}
.manual-copy-close {
  position: static; display: block; margin: .8rem 0 0 auto; color: var(--paper);
  background: var(--accent); border-color: var(--accent);
}
.manual-copy-close:hover { background: var(--accent); filter: brightness(.9); }

body[data-view="direct"] .variant-question, body[data-view="question"] .variant-direct { display: none; }
body[data-view="direct"] .variants, body[data-view="question"] .variants { grid-template-columns: 1fr; }

@container (max-width: 47rem) { .variants { grid-template-columns: 1fr; } }

@media (max-width: 900px) {
  body { background-image: repeating-linear-gradient(0deg, transparent 0 2.45rem, color-mix(in srgb, var(--rule) 25%, transparent) 2.45rem 2.5rem); }
  .masthead { flex-wrap: wrap; }
  .wordmark { width: 100%; }
  .layout { display: block; width: min(48rem, calc(100vw - 2rem)); }
  .rail { position: static; max-height: none; margin-bottom: 4rem; padding: 0; }
  .toc { display: none; }
  .hero h1 { font-size: clamp(3rem, 14vw, 5.4rem); }
  .view-toolbar { top: 7.6rem; }
}

@media (max-width: 620px) {
  .masthead { align-items: stretch; gap: .45rem; }
  .top-action { display: inline-flex; flex: 1 1 auto; align-items: center; justify-content: center; padding-inline: .6rem; }
  .finding-head { grid-template-columns: 1fr; }
  .badges, .variants, .evidence, .code-preview { margin-left: 0; }
  .variants { grid-template-columns: 1fr; }
  .code-preview-head code { width: 100%; margin-left: 0; }
  .view-toolbar-label { width: 100%; }
  .view-toolbar { position: static; }
  .round { grid-template-columns: 1fr; }
}

@media (pointer: coarse) {
  .top-action, .view-button, .copy-button, .filter-field { min-block-size: 2.75rem; }
  .evidence summary, .toc a, .verdict-line a {
    min-block-size: 2.75rem; padding-block: .7rem; overflow-wrap: anywhere;
  }
}

@media print {
  :root, :root[data-theme="dark"] {
    --canvas: #fff; --paper: #fff; --paper-deep: #eee; --ink: #191919;
    --muted: #555; --faint: #666; --rule: #aaa; --accent: #9f1024;
    --accent-bright: #9f1024; --accent-soft: #f7d9dc; --question: #15584f;
    --question-soft: #dbeae5; --warning: #70470d;
  }
  body { background: #fff; }
  .skip-link, .masthead, .rail, .view-toolbar, .copy-button, .manual-copy, .toast { display: none !important; }
  .layout { display: block; width: 100%; padding: 0; }
  .finding-group, .finding-group[hidden] { display: block !important; }
  .finding, .finding[hidden] { display: block !important; break-inside: avoid; }
  .variants { grid-template-columns: 1fr 1fr !important; margin-left: 0; }
  .variant { display: block !important; }
  .code-preview { margin-left: 0; break-inside: avoid; }
  .code-frame { overflow: visible; }
  .code-line { min-width: 0; }
  .filter-empty-state { display: none !important; }
  .evidence > summary { display: none !important; }
  .evidence > .evidence-body { display: block !important; }
}

@media (prefers-reduced-motion: no-preference) {
  .hero, .view-toolbar, .finding { animation: enter 620ms var(--ease) both; }
  .view-toolbar { animation-delay: 80ms; }
  .finding:nth-of-type(2n) { animation-delay: 40ms; }
  @keyframes enter { from { opacity: 0; transform: translateY(18px); } to { opacity: 1; transform: translateY(0); } }
}

@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; }
}
"""


CASUAL_STYLE = r"""
.variant-casual { grid-column: 1 / -1; background: var(--paper); }
.variant-casual .comment-prose { max-width: 80ch; }
body[data-view="direct"] .variant-casual,
body[data-view="question"] .variant-casual,
body[data-view="casual"] .variant-direct,
body[data-view="casual"] .variant-question { display: none; }
body[data-view="casual"] .variants { grid-template-columns: 1fr; }
@media print { .variant-casual { display: block !important; } }
"""


SCRIPT = r"""
(() => {
  const root = document.documentElement;
  const body = document.body;
  const skipLink = document.getElementById('skip-to-review');
  const report = document.getElementById('review-report');
  const toast = document.getElementById('toast');
  const search = document.getElementById('search');
  const labelFilter = document.getElementById('label-filter');
  const verificationFilter = document.getElementById('verification-filter');
  const findings = [...document.querySelectorAll('.finding')];
  const findingGroups = [...document.querySelectorAll('.finding-group')];
  const shownCount = document.getElementById('shown-count');
  const noFilterResults = document.getElementById('no-filter-results');
  const manualCopy = document.getElementById('manual-copy');
  const manualCopyText = document.getElementById('manual-copy-text');
  const manualCopyClose = document.getElementById('manual-copy-close');
  const themeToggle = document.getElementById('theme-toggle');
  const THEME_COOKIE = 'leview-theme';
  const VALID_THEMES = new Set(['light', 'dark']);
  let toastTimer;
  let manualCopyReturnFocus = null;
  let printClosedEvidence = [];

  function validTheme(value) {
    return VALID_THEMES.has(value) ? value : null;
  }

  function readThemeCookie() {
    try {
      for (const item of document.cookie.split(';')) {
        const separator = item.indexOf('=');
        if (separator < 0 || item.slice(0, separator).trim() !== THEME_COOKIE) continue;
        return validTheme(item.slice(separator + 1).trim());
      }
    } catch (_) { /* cookies unavailable */ }
    return null;
  }

  function storeTheme(theme) {
    const safeTheme = validTheme(theme);
    if (!safeTheme) return;
    try { localStorage.setItem(THEME_COOKIE, safeTheme); } catch (_) { /* storage unavailable */ }
    if (window.location.protocol !== 'file:') {
      try {
        document.cookie = `${THEME_COOKIE}=${safeTheme}; Path=/; SameSite=Strict; Max-Age=31536000`;
      } catch (_) { /* cookies unavailable */ }
    }
  }

  let localTheme = null;
  try { localTheme = validTheme(localStorage.getItem(THEME_COOKIE)); } catch (_) { /* storage unavailable */ }
  const storedTheme = window.location.protocol === 'file:'
    ? localTheme
    : readThemeCookie() || localTheme;
  const preferredDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = storedTheme || (preferredDark ? 'dark' : 'light');

  function updateThemeControl() {
    const dark = root.dataset.theme === 'dark';
    themeToggle.setAttribute('aria-pressed', String(dark));
    themeToggle.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
    themeToggle.textContent = dark ? 'Use light' : 'Use dark';
  }

  updateThemeControl();

  skipLink.addEventListener('click', () => {
    requestAnimationFrame(() => report.focus({ preventScroll: true }));
  });

  function announce(message) {
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 1500);
  }

  function showManualCopy(value, trigger) {
    manualCopyReturnFocus = trigger || document.activeElement;
    manualCopyText.value = value;
    manualCopy.hidden = false;
    manualCopyText.focus();
    manualCopyText.select();
    announce('Automatic copy failed - press Ctrl/Cmd+C to copy the selected Markdown');
  }

  function closeManualCopy() {
    manualCopy.hidden = true;
    manualCopyText.value = '';
    if (manualCopyReturnFocus && typeof manualCopyReturnFocus.focus === 'function') {
      manualCopyReturnFocus.focus();
    }
    manualCopyReturnFocus = null;
  }

  async function copyFrom(targetId, message, trigger) {
    const source = document.getElementById(targetId);
    if (!source) return;
    const value = source.value;
    let copied = false;
    try {
      await navigator.clipboard.writeText(value);
      copied = true;
    } catch (_) {
      const previousFocus = document.activeElement;
      try {
        source.removeAttribute('hidden');
        source.focus();
        source.select();
        copied = document.execCommand('copy');
      } catch (_) {
        copied = false;
      } finally {
        source.setAttribute('hidden', '');
        if (trigger && typeof trigger.focus === 'function') trigger.focus();
        else if (previousFocus && typeof previousFocus.focus === 'function') previousFocus.focus();
      }
    }
    if (copied) announce(message);
    else showManualCopy(value, trigger);
  }

  document.querySelectorAll('[data-copy-target]').forEach(button => {
    button.addEventListener('click', () => copyFrom(button.dataset.copyTarget, button.dataset.copyMessage || 'Copied', button));
  });

  themeToggle.addEventListener('click', () => {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    storeTheme(root.dataset.theme);
    updateThemeControl();
    announce(`${root.dataset.theme[0].toUpperCase()}${root.dataset.theme.slice(1)} theme`);
  });

  document.getElementById('print').addEventListener('click', () => window.print());
  window.addEventListener('beforeprint', () => {
    printClosedEvidence = [...document.querySelectorAll('details.evidence:not([open])')];
    printClosedEvidence.forEach(details => { details.open = true; });
  });
  window.addEventListener('afterprint', () => {
    printClosedEvidence.forEach(details => { details.open = false; });
    printClosedEvidence = [];
  });
  manualCopyClose.addEventListener('click', closeManualCopy);
  manualCopy.addEventListener('click', event => {
    if (event.target === manualCopy) closeManualCopy();
  });

  document.querySelectorAll('.view-button[data-view]').forEach(button => {
    button.addEventListener('click', () => {
      const view = button.dataset.view;
      body.dataset.view = view;
      document.querySelectorAll('.view-button[data-view]').forEach(peer => {
        peer.setAttribute('aria-pressed', String(peer === button));
      });
    });
  });

  function applyFilters() {
    const query = search.value.trim().toLowerCase();
    const label = labelFilter.value;
    const verification = verificationFilter.value;
    let visible = 0;
    findings.forEach(finding => {
      const matchesText = !query || finding.textContent.toLowerCase().includes(query);
      const matchesLabel = !label || finding.dataset.label === label || finding.dataset.questionLabel === label;
      const matchesVerification = !verification || finding.dataset.verification === verification;
      const shown = matchesText && matchesLabel && matchesVerification;
      finding.hidden = !shown;
      const tocItem = document.querySelector(`[data-toc-for="${finding.id}"]`);
      if (tocItem) tocItem.hidden = !shown;
      if (shown) visible += 1;
    });
    findingGroups.forEach(group => {
      group.hidden = !group.querySelector('.finding:not([hidden])');
    });
    const filtersActive = Boolean(query || label || verification);
    if (noFilterResults) {
      noFilterResults.hidden = !(filtersActive && visible === 0);
    }
    shownCount.textContent = `${visible} comment${visible === 1 ? '' : 's'} shown`;
  }

  search.addEventListener('input', applyFilters);
  labelFilter.addEventListener('change', applyFilters);
  verificationFilter.addEventListener('change', applyFilters);

  document.addEventListener('keydown', event => {
    if (!manualCopy.hidden) {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeManualCopy();
        return;
      }
      if (event.key === 'Tab') {
        const edge = event.shiftKey ? manualCopyText : manualCopyClose;
        if (document.activeElement === edge) {
          event.preventDefault();
          (event.shiftKey ? manualCopyClose : manualCopyText).focus();
        }
        return;
      }
      // Keep application shortcuts from moving focus behind the modal while
      // leaving ordinary copy, select, and editing-key defaults untouched.
      return;
    }
    if (event.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      event.preventDefault();
      const activeSearch = document.body.dataset.section === 'conversations'
        ? document.getElementById('reply-search') : search;
      activeSearch.focus();
    }
  });
})();
"""


def textarea(identifier: str, value: str) -> str:
    return (
        f'<textarea class="copy-source" id="{identifier}" hidden readonly>'
        + html.escape(value, quote=False)
        + "</textarea>"
    )


def all_comments_markdown(findings: Iterable[dict[str, Any]], key: str) -> str:
    sections: list[str] = []
    for finding in findings:
        sections.append(
            f"### {finding['id']} - {location_label(finding)} - {finding['title']}\n\n"
            f"{finding[key]}"
        )
    if not sections:
        return ""
    return "\n\n---\n\n".join(sections).rstrip() + "\n"


def artifact_href(value: str) -> str:
    """Encode a validated relative artifact path for use in an HTML href."""
    return "/".join(quote(part, safe="") for part in PurePosixPath(value).parts)


def render_code_preview(preview: dict[str, Any] | None) -> str:
    """Render a frozen, line-numbered source window for one inline finding."""
    if preview is None:
        return ""
    rendered_rows: list[str] = []
    for row in preview["lines"]:
        row_class = "code-line code-line-anchor" if row["anchor"] else "code-line"
        anchor_attribute = ' aria-current="true"' if row["anchor"] else ""
        rendered_rows.append(
            f'<div class="{row_class}" data-line="{row["number"]}"{anchor_attribute}>'
            f'<span class="code-line-number" aria-hidden="true">{row["number"]}</span>'
            f'<code>{html.escape(row["text"], quote=False)}</code></div>'
        )
    rows = "".join(rendered_rows)
    start_line = preview["start_line"]
    end_line = preview["end_line"]
    label = "Source snapshot context" if preview.get("snapshot") else "Pinned code context"
    note = (
        "Captured source snapshot; Git object verification unavailable for this draft. The highlighted line is the comment anchor."
        if preview.get("snapshot") else
        "Frozen at review time; the highlighted line is the comment anchor."
    )
    return f"""
  <section class="code-preview" aria-label="{label}" data-path="{html.escape(preview['path'], quote=True)}" data-side="{html.escape(preview['side'], quote=True)}" data-pinned-sha="{html.escape(preview['pinned_sha'], quote=True)}" data-anchor-line="{preview['anchor_line']}">
    <div class="code-preview-head">
      <strong>{label}</strong>
      <span>{html.escape(preview['side'].upper())} &middot; {html.escape(preview['path'])} &middot; lines {start_line}-{end_line}</span>
      <code title="Frozen review commit">{html.escape(preview['pinned_sha'])}</code>
    </div>
    <div class="code-frame" role="group" aria-label="Lines {start_line}-{end_line} pinned at commit {html.escape(preview['pinned_sha'])}">{rows}</div>
    <p class="code-preview-note">{note}</p>
  </section>"""


def render_finding(finding: dict[str, Any], index: int) -> str:
    finding_id = finding["id"]
    direct_id = f"copy-{finding_id.lower()}-direct"
    question_id = f"copy-{finding_id.lower()}-question"
    casual_attribute = ""
    casual_badge = ""
    casual_section = ""
    if "casual" in finding:
        casual_id = f"copy-{finding_id.lower()}-casual"
        casual_attribute = f' data-casual-label="{finding["casual_label"]}"'
        casual_badge = (
            f'\n    <span class="badge label-{finding["casual_label"]}">'
            f'casual: {html.escape(finding["casual_label"])}</span>'
        )
        casual_section = f"""
    <section class="variant variant-casual" aria-label="Casual phrasing">
      <p class="variant-label">Casual / {html.escape(finding['casual_label'])}</p>
      <button class="copy-button" type="button" aria-label="Copy casual comment {finding_id}" data-copy-target="{casual_id}" data-copy-message="Copied casual comment {finding_id}">Copy</button>
      <div class="comment-prose">{render_markdown_blocks(finding['casual'])}</div>
      {textarea(casual_id, finding['casual'])}
    </section>"""
    verification = finding["verification"]
    evidence_lines = [
        f"<p><strong>Status:</strong> <code>{html.escape(verification['status'])}</code></p>",
        f"<p>{render_inline(verification['summary'])}</p>",
    ]
    if "claim_kind" in verification:
        evidence_lines.append(f"<p><strong>Claim kind:</strong> <code>{verification['claim_kind']}</code></p>")
    if verification["commands"]:
        evidence_lines.append("<p><strong>Commands:</strong></p><ul>")
        evidence_lines.extend(
            f"<li><pre><code>{html.escape(command)}</code></pre></li>"
            for command in verification["commands"]
        )
        evidence_lines.append("</ul>")
    if verification["record"] is not None:
        record = verification["record"]
        evidence_lines.append(
            '<p><strong>Evidence record:</strong> '
            f'<a href="{artifact_href(record)}">{html.escape(record)}</a></p>'
        )
    if verification["artifacts"]:
        evidence_lines.append("<p><strong>Artifacts:</strong></p><ul>")
        evidence_lines.extend(
            f'<li><a href="{artifact_href(artifact)}">{html.escape(artifact)}</a></li>'
            for artifact in verification["artifacts"]
        )
        evidence_lines.append("</ul>")
    introduced = "PR-introduced" if finding["introduced_by_pr"] else "Pre-existing"
    return f"""
<article class="finding" id="{finding_id.lower()}" data-label="{finding['label']}" data-question-label="{finding['question_label']}" data-verification="{verification['status']}"{casual_attribute}>
  <header class="finding-head">
    <div class="finding-number">{index:02d} / {finding_id}</div>
    <div>
      <h3>{render_inline(finding['title'])}</h3>
      <p class="location">{html.escape(location_label(finding))}</p>
    </div>
  </header>
  <div class="badges">
    <span class="badge label-{finding['label']}">direct: {html.escape(finding['label'])}</span>
    <span class="badge label-{finding['question_label']}">alternative: {html.escape(finding['question_label'])}</span>{casual_badge}
    <span class="badge">{html.escape(finding['severity'])}</span>
    <span class="badge">{html.escape(verification['status'])}</span>
    <span class="badge">{html.escape(finding['scope'])}</span>
    <span class="badge">{introduced}</span>
  </div>
  {render_code_preview(finding.get("_pinned_code_preview"))}
  <div class="variants">
    <section class="variant variant-direct" aria-label="Direct phrasing">
      <p class="variant-label">Direct</p>
      <button class="copy-button" type="button" aria-label="Copy direct comment {finding_id}" data-copy-target="{direct_id}" data-copy-message="Copied direct comment {finding_id}">Copy</button>
      <div class="comment-prose">{render_markdown_blocks(finding['direct'])}</div>
      {textarea(direct_id, finding['direct'])}
    </section>
    <section class="variant variant-question" aria-label="Collaborative question phrasing">
      <p class="variant-label">Question style / {html.escape(finding['question_label'])}</p>
      <button class="copy-button" type="button" aria-label="Copy question-style comment {finding_id}" data-copy-target="{question_id}" data-copy-message="Copied question-style comment {finding_id}">Copy</button>
      <div class="comment-prose">{render_markdown_blocks(finding['question'])}</div>
      {textarea(question_id, finding['question'])}
    </section>{casual_section}
  </div>
  <details class="evidence">
    <summary>Verification evidence</summary>
    <div class="evidence-body">{''.join(evidence_lines)}</div>
  </details>
</article>"""


def render_review_html(data: dict[str, Any]) -> str:
    review = data["review"]
    findings = data["findings"]
    conversations = reply_desk.render(data.get("_reply_desk"), sys.modules[__name__])
    conversation_nav = (
        '<nav class="reply-nav" aria-label="Review sections">'
        '<a href="#review-report">Review comments</a>'
        '<a href="#author-replies">Conversations &amp; replies</a></nav>'
        if conversations else ""
    )
    conversation_link = (
        '<a class="top-action" href="#author-replies">Conversations &amp; replies</a>'
        if conversations else ""
    )
    direct_all = all_comments_markdown(findings, "direct")
    question_all = all_comments_markdown(findings, "question")
    casual_schema = data["schema_version"] == 7
    default_view = "casual" if casual_schema else "both"
    primary_copy = "casual" if casual_schema else "question"
    primary_copy_label = "casual" if casual_schema else "question-style"
    primary_copy_caption = "Copy all casual" if casual_schema else "Copy all questions"
    casual_copy_source = (
        "\n  " + textarea("copy-all-casual", all_comments_markdown(findings, "casual"))
        if casual_schema else ""
    )
    casual_controls = (
        '<button class="view-button" type="button" data-view="casual" aria-pressed="true">Casual only</button>\n        '
        if casual_schema else ""
    )
    question_copy_control = (
        '<button class="view-button" type="button" aria-label="Copy all question-style review comments" '
        'data-copy-target="copy-all-question" data-copy-message="Copied all question-style comments"'
        + (' disabled title="No review comments are available to copy"' if not findings else '')
        + '>Copy all questions</button>\n        '
        if casual_schema else ""
    )
    style = STYLE + (CASUAL_STYLE if casual_schema else "")
    script = SCRIPT
    if casual_schema:
        script = script.replace(
            "finding.dataset.questionLabel === label;",
            "finding.dataset.questionLabel === label || finding.dataset.casualLabel === label;",
        )
    label_counts = Counter(finding["label"] for finding in findings)
    copy_all_disabled = (
        ' disabled title="No review comments are available to copy"'
        if not findings
        else ""
    )

    toc_items = "".join(
        f'<li data-toc-for="{finding["id"].lower()}"><a href="#{finding["id"].lower()}">'
        f'{index:02d} / {html.escape(location_label(finding))}'
        + f' / {render_inline(finding["title"], link_anchors=False)}'
        + "</a></li>"
        for index, finding in enumerate(findings, start=1)
    )
    finding_sections: list[str] = []
    display_index = 1
    for scope, title in (("inline", "Inline comments"), ("review-level", "Review-level comments")):
        scoped = [finding for finding in findings if finding["scope"] == scope]
        if not scoped:
            continue
        heading_id = f"{scope}-comments-title"
        scope_parts = [
            f'<section class="finding-group" data-finding-scope="{scope}" '
            f'aria-labelledby="{heading_id}">',
            f'<h2 class="section-title" id="{heading_id}">{title}</h2>',
        ]
        for finding in scoped:
            scope_parts.append(render_finding(finding, display_index))
            display_index += 1
        scope_parts.append("</section>")
        finding_sections.append("".join(scope_parts))
    if not findings:
        finding_sections.append(
            '<section class="empty-state"><h2>No review comments</h2>'
            '<p>This review currently has no consolidated comments to copy.</p></section>'
        )
    filter_empty_state = ""
    if findings:
        filter_empty_state = (
            '<section class="empty-state filter-empty-state" id="no-filter-results" '
            'role="region" aria-labelledby="no-filter-results-title" hidden>'
            '<h2 id="no-filter-results-title">No matching comments</h2>'
            '<p>Try clearing the search or choosing broader label and evidence filters.</p>'
            '</section>'
        )

    round_rows_parts: list[str] = []
    for item in review["clean_rounds"]:
        names = ", ".join(
            f"{auditor['name']} ({auditor['role']})" for auditor in item["auditors"]
        )
        result = "clean" if all(
            auditor["result"] == "clean" for auditor in item["auditors"]
        ) else "dirty"
        display_result = result if review["status"] == "complete" else f"reported {result}"
        round_rows_parts.append(
            f'<div class="round"><strong>Round {item["round"]}</strong>'
            f'<span>Baseline {item["baseline_issues"]} / {html.escape(names)}</span>'
            f'<span class="round-result">{display_result}</span></div>'
        )
    round_rows = "".join(round_rows_parts)
    limitations = ""
    if review["limitations"]:
        limitations = (
            '<div class="limitations"><h3>Limitations</h3><ul>'
            + "".join(f"<li>{render_inline(item)}</li>" for item in review["limitations"])
            + "</ul></div>"
        )
    audit_panel = ""
    if round_rows or limitations:
        rounds = f'<div class="rounds">{round_rows}</div>' if round_rows else ""
        audit_heading = (
            "Audit convergence"
            if review["status"] == "complete"
            else "Audit record (draft)"
        )
        audit_panel = (
            f'<section class="audit-panel"><h2>{audit_heading}</h2>'
            f"{rounds}{limitations}</section>"
        )

    target_link = ""
    if review["target_url"]:
        target_link = (
            f'<a href="{html.escape(review["target_url"], quote=True)}" target="_blank" '
            'rel="noopener noreferrer">Open review target</a>'
        )

    status_text = "Complete review" if review["status"] == "complete" else "Draft review"
    subtitle = (
        f'<p class="subtitle">{render_inline(review["subtitle"])}</p>'
        if review["subtitle"]
        else ""
    )
    plain_title = inline_markdown_plain_text(review["title"])
    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <meta name="description" content="Copy-ready Leview comments for {html.escape(plain_title, quote=True)}">
  <title>{html.escape(plain_title)} - Leview</title>
  <link rel="icon" href="data:,">
  <style>{style}{reply_desk.STYLE if conversations else ''}</style>
</head>
<body data-view="{default_view}">
  <a class="skip-link" id="skip-to-review" href="#review-report">Skip to review comments</a>
  <header class="masthead">
    <div class="wordmark"><span class="wordmark-mark">L/R</span><span>Leview / review desk</span></div>
    <button class="top-action print-action" id="print" type="button" aria-label="Print or export the full review as PDF" title="Prints all comments, {'all phrasings' if casual_schema else 'both phrasings'}, and verification evidence">Print full review / PDF</button>
    <a class="top-action raw-link" href="review-comments.md">Markdown</a>
    {conversation_link}
    <button class="top-action" id="theme-toggle" type="button" aria-pressed="false" aria-label="Switch to dark theme">Use dark</button>
    <button class="top-action primary" type="button" aria-label="Copy all {primary_copy_label} review comments" data-copy-target="copy-all-{primary_copy}" data-copy-message="Copied all {primary_copy_label} comments"{copy_all_disabled}>{primary_copy_caption}</button>
  </header>
  <div class="layout">
    <aside class="rail" aria-label="Review navigator">
      <p class="rail-kicker">Review index</p>
      <h2 class="rail-title">Find the exact comment you need.</h2>
      {conversation_nav}
      <div class="metrics">
        <div class="metric"><strong>{len(findings)}</strong><span>comments</span></div>
        <div class="metric"><strong>{review['validated_issues']}</strong><span>issues</span></div>
        <div class="metric"><strong>{label_counts.get('todo', 0)}</strong><span>todo</span></div>
        <div class="metric"><strong>{len(review['clean_rounds'])}</strong><span>rounds logged</span></div>
      </div>
      <label class="field-label" for="search">Search (press /)</label>
      <input class="filter-field" id="search" type="search" placeholder="File, symbol, behavior..." autocomplete="off">
      <label class="field-label" for="label-filter">Label</label>
      <select class="filter-field" id="label-filter">
        <option value="">All labels</option>
        {''.join(f'<option value="{label}">{label}</option>' for label in sorted(LABELS))}
      </select>
      <label class="field-label" for="verification-filter">Verification</label>
      <select class="filter-field" id="verification-filter">
        <option value="">All evidence</option>
        {''.join(f'<option value="{state}">{state}</option>' for state in sorted(VERIFICATION_STATES))}
      </select>
      <p class="shown-count" id="shown-count" role="status" aria-live="polite" aria-atomic="true">{len(findings)} comments shown</p>
      <ol class="toc">{toc_items}</ol>
      {reply_desk.navigation(data.get('_reply_desk'), sys.modules[__name__])}
    </aside>
    <main class="report" id="review-report" tabindex="-1">
      <section class="hero">
        <p class="eyebrow">{html.escape(review['repository'] or 'Code review')}</p>
          <h1>{render_inline(review['title'])}</h1>
        {subtitle}
        <div class="verdict-line">
          <span class="verdict">{html.escape(verdict_label(review['verdict']))}</span>
          <span class="status">{status_text}</span>
          {target_link}
        </div>
        <p class="summary">{render_inline(review['summary'])}</p>
        <p class="auditor-disclosure"><strong>Auditor metadata disclosure:</strong> {html.escape(AUDITOR_METADATA_DISCLOSURE)}</p>
      </section>
      <nav class="view-toolbar" aria-label="Phrasing view">
        <span class="view-toolbar-label">Phrasing view</span>
        <button class="view-button" type="button" data-view="both" aria-pressed="{'false' if casual_schema else 'true'}">{'All styles' if casual_schema else 'Side by side'}</button>
        <button class="view-button" type="button" data-view="direct" aria-pressed="false">Direct only</button>
        <button class="view-button" type="button" data-view="question" aria-pressed="false">Question only</button>
        {casual_controls}{question_copy_control}<button class="view-button" type="button" aria-label="Copy all direct review comments" data-copy-target="copy-all-direct" data-copy-message="Copied all direct comments"{copy_all_disabled}>Copy all direct</button>
      </nav>
      {filter_empty_state}
      {''.join(finding_sections)}
      {conversations}
      {audit_panel}
    </main>
  </div>
  {textarea('copy-all-direct', direct_all)}
  {textarea('copy-all-question', question_all)}{casual_copy_source}
  <div class="manual-copy" id="manual-copy" role="dialog" aria-modal="true" aria-labelledby="manual-copy-title" aria-describedby="manual-copy-instructions" hidden>
    <section class="manual-copy-panel">
      <h2 id="manual-copy-title">Copy Markdown manually</h2>
      <p id="manual-copy-instructions">The exact source is selected below, including every backtick and link. Press Ctrl/Cmd+C to copy it.</p>
      <label class="field-label" for="manual-copy-text">Exact review Markdown</label>
      <textarea class="manual-copy-text" id="manual-copy-text" readonly></textarea>
      <button class="top-action manual-copy-close" id="manual-copy-close" type="button">Close</button>
    </section>
  </div>
  <div class="toast" id="toast" role="status" aria-live="polite"></div>
  <script>{script}{reply_desk.SCRIPT if conversations else ''}</script>
</body>
</html>
"""
    return document


def rendered_outputs(data: dict[str, Any]) -> dict[str, bytes]:
    server_asset = read_bundled_asset(
        "assets/server.py",
        "bundled server.py",
    ).replace(b"\r\n", b"\n")
    license_assets = {
        name: read_bundled_asset(name, f"bundled {name}")
        for name in LICENSE_ASSETS
    }
    outputs = {
        "review-comments.md": render_review_markdown(data).encode("utf-8"),
        "index.html": render_review_html(data).encode("utf-8"),
        "server.py": server_asset,
        **license_assets,
    }
    # JSON is bounded before rendering, but HTML repeats each comment in its
    # visible preview, individual copy source, and copy-all source. Enforce the
    # text ceiling again on every expanded output before any atomic write.
    for name, payload in outputs.items():
        if len(payload) > MAX_TEXT_ARTIFACT_BYTES:
            raise LeviewError(
                f"generated text artifact {name} exceeds the "
                f"{MAX_TEXT_ARTIFACT_BYTES}-byte text limit"
            )
        if b"\r" in payload:
            raise LeviewError(f"generated text artifact {name} must use LF newlines")
        if name not in LICENSE_ASSETS:
            try:
                payload.decode("ascii")
            except UnicodeDecodeError as error:
                raise LeviewError(
                    f"generated text artifact {name} must be ASCII-clean"
                ) from error
    return outputs


def source_diff_output(root: Path, value: str) -> Path:
    """Lexically normalize the only permitted canonical source-diff destination."""
    try:
        repository = Path(
            os.path.abspath(os.path.normpath(os.fspath(Path(root).expanduser())))
        )
        logical = Path(value).expanduser()
        if not logical.is_absolute():
            logical = repository / logical
        normalized = Path(os.path.abspath(os.path.normpath(os.fspath(logical))))
        relative = normalized.relative_to(repository)
    except (OSError, TypeError) as error:
        raise LeviewError("unable to normalize --output") from error
    except ValueError as error:
        raise LeviewError("--output must live inside the repository") from error
    if (
        len(relative.parts) != 3
        or relative.parts[0] != "lreview"
        or not SLUG_RE.fullmatch(relative.parts[1])
        or relative.parts[2] != "source.diff"
    ):
        raise LeviewError("--output must live at repository lreview/<slug>/source.diff")
    return repository / "lreview" / relative.parts[1] / "source.diff"


def write_canonical_source_diff(
    repository: Path,
    base_digest: str,
    head_digest: str,
    output: Path,
) -> Path:
    """Atomically create one bounded canonical diff in an existing review folder."""
    sha_pattern = re.compile(r"[0-9a-f]{40}\Z")
    if sha_pattern.fullmatch(base_digest) is None or sha_pattern.fullmatch(head_digest) is None:
        raise LeviewError("--base and --head must be exact lowercase 40-character Git SHAs")
    try:
        normalized_repository = Path(
            os.path.abspath(
                os.path.normpath(os.fspath(Path(repository).expanduser()))
            )
        )
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError("unable to normalize source-diff repository") from error
    canonical_output = source_diff_output(normalized_repository, os.fspath(output))
    with ArtifactDirectory(canonical_output.parent) as access:
        if access.repository != normalized_repository:
            raise LeviewError("--output must live inside the selected repository")
        require_git_commit_objects(
            access.repository,
            (("--base", base_digest), ("--head", head_digest)),
            "source-diff generation",
            repository_descriptor=access.repository_descriptor,
            object_descriptor=access.ensure_git_object_descriptor(
                "source-diff generation"
            ),
        )
        directory_descriptor = access.require_folder_descriptor()
        try:
            destination_metadata = os.stat(
                "source.diff",
                dir_fd=directory_descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            destination_metadata = None
        if destination_metadata is not None and not stat.S_ISREG(
            destination_metadata.st_mode
        ):
            raise LeviewError(
                "--output source.diff must be a regular file when it already exists"
            )
        destination_identity = (
            filesystem_identity(destination_metadata)
            if destination_metadata is not None
            else None
        )
        if destination_identity is None:
            native_noreplace_rename()
        else:
            raise LeviewError(
                "source.diff already exists; move or remove it explicitly before "
                "creating a replacement"
            )
        temporary_name: str | None = None
        temporary_descriptor: int | None = None
        temporary_identity: tuple[int, int] | None = None
        for _attempt in range(128):
            candidate = f".source.diff.{secrets.token_hex(12)}.tmp"
            try:
                temporary_descriptor = os.open(
                    candidate,
                    os.O_RDWR
                    | os.O_CREAT
                    | os.O_EXCL
                    | getattr(os, "O_CLOEXEC", 0)
                    | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                    dir_fd=directory_descriptor,
                )
            except FileExistsError:
                continue
            except OSError as error:
                raise LeviewError("unable to create temporary source.diff") from error
            temporary_name = candidate
            try:
                temporary_identity = filesystem_identity(
                    os.fstat(temporary_descriptor)
                )
            except BaseException:
                owned_descriptor = temporary_descriptor
                temporary_descriptor = None
                close_owned_descriptors(
                    [owned_descriptor],
                    "temporary source.diff identity cleanup",
                )
                raise
            break
        if (
            temporary_descriptor is None
            or temporary_name is None
            or temporary_identity is None
        ):
            raise LeviewError("unable to reserve temporary source.diff")
        try:
            handle = os.fdopen(temporary_descriptor, "w+b")
            temporary_descriptor = None
            try:
                access.verify_current_identity("source-diff generation")
                stream_canonical_source_diff(
                    access.repository,
                    base_digest,
                    head_digest,
                    handle,
                    repository_descriptor=access.repository_descriptor,
                    object_descriptor=access.ensure_git_object_descriptor(
                        "source-diff generation"
                    ),
                )
                access.verify_current_identity("source-diff generation")
                handle.flush()
                os.fchmod(handle.fileno(), 0o644)
                os.fsync(handle.fileno())
                if not named_entry_matches(
                    directory_descriptor,
                    temporary_name,
                    temporary_identity,
                ):
                    raise LeviewError(
                        "temporary source.diff identity changed before publishing"
                    )
                access.verify_current_identity("source-diff publication")
                try:
                    rename_noreplace_at(
                        directory_descriptor,
                        temporary_name,
                        "source.diff",
                    )
                    temporary_name = None
                except FileExistsError as error:
                    raise LeviewError(
                        "source.diff appeared while the canonical diff was generated"
                    ) from error
                try:
                    published_metadata = os.stat(
                        "source.diff",
                        dir_fd=directory_descriptor,
                        follow_symlinks=False,
                    )
                except OSError as error:
                    raise LeviewError(
                        "published source.diff identity changed; publication outcome "
                        "requires manual inspection"
                    ) from error
                if filesystem_identity(published_metadata) != temporary_identity:
                    raise LeviewError(
                        "published source.diff identity changed; publication outcome "
                        "requires manual inspection"
                    )
                access.verify_current_identity("source-diff publication")
            finally:
                close_owned_handles([handle], "temporary source.diff cleanup")
            try:
                os.fsync(directory_descriptor)
            except OSError as error:
                if error.errno not in {errno.EINVAL, errno.EROFS}:
                    raise
        except Exception as error:
            if temporary_name is not None:
                raise LeviewError(
                    f"{error}; cleanup intentionally skipped for temporary source diff "
                    f"{temporary_name}"
                ) from error
            raise
        finally:
            if temporary_descriptor is not None:
                close_owned_descriptors(
                    [temporary_descriptor],
                    "temporary source.diff cleanup",
                )
    return canonical_output


def build(
    folder: Path,
    *,
    github_provider: GitHubProviderClient | None = None,
) -> None:
    with ArtifactDirectory(folder) as access:
        provider_for_loading = github_provider
        github_provider = None
        try:
            data = load_review(
                folder,
                github_provider=provider_for_loading,
                _access=access,
            )
        finally:
            provider_for_loading = None
        render_data = attach_pinned_code_previews(data, folder, access)
        outputs = rendered_outputs(render_data)
        license_descriptor = access.open_or_create_directory(
            "licenses", "generated license area"
        )
        try:
            output_order = [name for name in outputs if name != "index.html"]
            if "index.html" in outputs:
                output_order.append("index.html")
            for name in output_order:
                payload = outputs[name]
                access.verify_current_identity("build")
                access.verify_open_child(
                    "licenses",
                    license_descriptor,
                    "generated license area",
                )
                parts = PurePosixPath(name).parts
                if len(parts) == 1:
                    directory_descriptor = access.require_folder_descriptor()
                    target_name = parts[0]
                elif len(parts) == 2 and parts[0] == "licenses":
                    directory_descriptor = license_descriptor
                    target_name = parts[1]
                else:
                    raise LeviewError(f"unsupported generated output path: {name}")
                atomic_write_at(
                    directory_descriptor,
                    target_name,
                    payload,
                    0o755 if name == "server.py" else 0o644,
                )
                access.verify_open_child(
                    "licenses",
                    license_descriptor,
                    "generated license area",
                )
            access.verify_current_identity("build")
        finally:
            close_owned_descriptors(
                [license_descriptor],
                "generated license-area cleanup",
            )


def validate_generated(
    folder: Path,
    *,
    github_provider: GitHubProviderClient | None = None,
) -> None:
    with ArtifactDirectory(folder) as access:
        provider_for_loading = github_provider
        github_provider = None
        try:
            data = load_review(
                folder,
                github_provider=provider_for_loading,
                _access=access,
            )
        finally:
            provider_for_loading = None
        render_data = attach_pinned_code_previews(data, folder, access)
        expected = rendered_outputs(render_data)
        errors: list[str] = []
        retained: list[
            tuple[
                str,
                int,
                list[tuple[int, str, tuple[int, int]]],
                tuple[int, int, int, int, int],
            ]
        ] = []
        try:
            for name, payload in expected.items():
                descriptor: int | None = None
                bindings: list[tuple[int, str, tuple[int, int]]] = []
                try:
                    descriptor, bindings = access.open_regular(
                        name,
                        "generated output",
                    )
                    metadata = os.fstat(descriptor)
                    initial_state = stable_file_state(metadata)
                    retained.append((name, descriptor, bindings, initial_state))
                    descriptor = None
                    bindings = []
                    retained_descriptor = retained[-1][1]
                    read_descriptor = os.dup(retained_descriptor)
                    try:
                        target = os.fdopen(read_descriptor, "rb")
                    except BaseException:
                        close_owned_descriptors(
                            [read_descriptor],
                            f"generated output {name} read cleanup",
                        )
                        raise
                    try:
                        if metadata.st_size > MAX_TEXT_ARTIFACT_BYTES:
                            errors.append(
                                f"generated file {name} exceeds the "
                                f"{MAX_TEXT_ARTIFACT_BYTES}-byte text limit"
                            )
                            continue
                        actual = target.read(MAX_TEXT_ARTIFACT_BYTES + 1)
                    finally:
                        close_owned_handles(
                            [target],
                            f"generated output {name} read cleanup",
                        )
                    if stable_file_state(os.fstat(retained_descriptor)) != initial_state:
                        errors.append(f"generated file changed while reading: {name}")
                        continue
                    if len(actual) > MAX_TEXT_ARTIFACT_BYTES:
                        errors.append(
                            f"generated file {name} exceeds the "
                            f"{MAX_TEXT_ARTIFACT_BYTES}-byte text limit"
                        )
                        continue
                    if actual != payload:
                        errors.append(f"generated file drift: {name} (run build)")
                    if os.name == "posix":
                        expected_mode = 0o755 if name == "server.py" else 0o644
                        if stat.S_IMODE(metadata.st_mode) != expected_mode:
                            errors.append(
                                f"generated file mode mismatch: {name} "
                                f"(expected {expected_mode:04o})"
                            )
                except (LeviewError, OSError) as error:
                    errors.append(str(error))
                finally:
                    descriptors = {
                        parent_descriptor
                        for parent_descriptor, _name, _identity in bindings
                    }
                    if descriptor is not None:
                        descriptors.add(descriptor)
                    bindings.clear()
                    close_owned_descriptors(
                        descriptors,
                        f"generated output {name} immediate cleanup",
                    )

            for name, descriptor, bindings, initial_state in retained:
                try:
                    access.verify_path_bindings(
                        bindings,
                        f"generated output {name}",
                    )
                    if stable_file_state(os.fstat(descriptor)) != initial_state:
                        errors.append(
                            f"generated file changed during validation: {name}"
                        )
                except (LeviewError, OSError) as error:
                    errors.append(str(error))
            try:
                access.verify_current_identity("generated output validation")
            except LeviewError as error:
                errors.append(str(error))
        finally:
            descriptors: set[int] = set()
            for _name, descriptor, bindings, _initial_state in retained:
                descriptors.add(descriptor)
                descriptors.update(
                    parent_descriptor
                    for parent_descriptor, _binding_name, _identity in bindings
                )
                bindings.clear()
            retained.clear()
            close_owned_descriptors(
                descriptors,
                "generated output retained cleanup",
            )
    if errors:
        raise LeviewError("; ".join(errors))


LINUX_RENAME_NOREPLACE = 0x00000001
DARWIN_RENAME_EXCL = 0x00000004
DARWIN_RENAME_NOFOLLOW_ANY = 0x00000010


def native_noreplace_rename() -> tuple[Any, int]:
    """Return the platform's native exclusive-rename function and safe flags."""
    library = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux"):
        rename_function = getattr(library, "renameat2", None)
        flags = LINUX_RENAME_NOREPLACE
    elif sys.platform == "darwin":
        rename_function = getattr(library, "renameatx_np", None)
        flags = DARWIN_RENAME_EXCL | DARWIN_RENAME_NOFOLLOW_ANY
    else:
        rename_function = None
        flags = 0
    if rename_function is None:
        raise LeviewError(
            "atomic no-replace publication is unavailable on this platform"
        )
    rename_function.argtypes = (
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    )
    rename_function.restype = ctypes.c_int
    return rename_function, flags


def rename_noreplace_at(
    parent_descriptor: int,
    source_name: str,
    target_name: str,
) -> None:
    """Atomically move one entry without replacing a destination entry."""
    rename_function, flags = native_noreplace_rename()
    result = rename_function(
        parent_descriptor,
        os.fsencode(source_name),
        parent_descriptor,
        os.fsencode(target_name),
        flags,
    )
    if result == 0:
        return
    error_number = ctypes.get_errno()
    if error_number in {errno.EEXIST, errno.ENOTEMPTY}:
        raise FileExistsError(error_number, os.strerror(error_number), target_name)
    if error_number in {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP}:
        raise LeviewError(
            "filesystem does not support atomic no-replace publication"
        )
    raise LeviewError(
        f"unable to publish no-replace entry: {os.strerror(error_number)}"
    )


def init_artifact(args: argparse.Namespace) -> Path:
    slug = args.slug
    target_kind = getattr(args, "target_kind", "commit-range")
    if not SLUG_RE.fullmatch(slug):
        raise LeviewError("--slug must be 1-64 lowercase letters, digits, or hyphens")
    try:
        root_input = Path(args.root).expanduser()
    except (OSError, TypeError, ValueError) as error:
        raise LeviewError(f"repository root is malformed: {args.root}") from error
    data = {
        "schema_version": SCHEMA_VERSION,
        "review": {
            "slug": slug,
            "title": args.title,
            "subtitle": args.subtitle,
            "repository": args.repository,
            "target_url": args.target_url,
            "target": {
                "kind": target_kind,
                "github": (
                    {
                        "owner": None,
                        "repository": None,
                        "number": None,
                        "base_tip_sha": None,
                        "head_sha": None,
                        "changed_files": None,
                        "additions": None,
                        "deletions": None,
                        "record": None,
                    }
                    if target_kind == "github-pr"
                    else None
                ),
            },
            "base": args.base,
            "head": args.head,
            "status": "draft",
            "verdict": "comment",
            "summary": "Review in progress.",
            "validated_issues": 0,
            "limitations": [],
            "artifact_manifest": [],
            "first_pass": [],
            "clean_rounds": [],
        },
        "findings": [],
    }
    validate_review(data)
    payload = (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    outputs = rendered_outputs(data)
    return initialize_artifact_repository(
        root_input,
        str(args.root),
        slug,
        payload,
        outputs,
    )


def initialize_artifact_repository(
    root_input: Path,
    root_display: str,
    slug: str,
    payload: bytes,
    outputs: Mapping[str, bytes],
) -> Path:
    """Own the component-bound repository descriptors for one initialization."""
    repository_descriptor: int | None = None
    repository_bindings: list[tuple[int, str, tuple[int, int]]] = []
    try:
        try:
            (
                root,
                repository_descriptor,
                repository_bindings,
            ) = open_absolute_directory_bindings(
                root_input,
                "repository root for initialization",
            )
        except LeviewError as error:
            raise LeviewError(
                "repository root does not exist or cannot be opened safely: "
                f"{root_display}"
            ) from error
        return initialize_artifact_open_repository(
            root,
            repository_descriptor,
            repository_bindings,
            slug,
            payload,
            outputs,
        )
    finally:
        descriptors = [
            *([repository_descriptor] if repository_descriptor is not None else []),
            *(parent for parent, _name, _identity in repository_bindings),
        ]
        close_owned_descriptors(descriptors, "repository initialization cleanup")


def initialize_artifact_open_repository(
    root: Path,
    repository_descriptor: int,
    repository_bindings: list[tuple[int, str, tuple[int, int]]],
    slug: str,
    payload: bytes,
    outputs: Mapping[str, bytes],
) -> Path:
    """Publish one draft under an already component-bound repository root."""
    folder = root / "lreview" / slug
    root_identity = filesystem_identity(os.fstat(repository_descriptor))
    lreview_descriptor: int | None = None
    lreview_identity: tuple[int, int] | None = None
    staging_descriptor: int | None = None
    staging_name: str | None = None
    staging_identity: tuple[int, int] | None = None
    child_descriptors: dict[str, int] = {}
    child_identities: dict[str, tuple[int, int]] = {}
    published = False
    try:
        native_noreplace_rename()
        ArtifactDirectory.verify_path_bindings(
            repository_bindings,
            "repository root initialization",
        )
        if filesystem_identity(os.fstat(repository_descriptor)) != root_identity:
            raise LeviewError("repository root changed while initialization started")
        try:
            os.mkdir("lreview", 0o755, dir_fd=repository_descriptor)
        except FileExistsError:
            pass
        except OSError as error:
            raise LeviewError("unable to create repository lreview root") from error
        lreview_descriptor = open_directory_at(
            repository_descriptor,
            "lreview",
            "repository lreview root",
        )
        lreview_identity = filesystem_identity(os.fstat(lreview_descriptor))
        try:
            os.fsync(repository_descriptor)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.EROFS}:
                raise

        def verify_initialization_path(context: str) -> None:
            try:
                current_root = os.fstat(repository_descriptor)
                current_lreview = os.stat(
                    "lreview",
                    dir_fd=repository_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise LeviewError(
                    f"{context}: initialization path changed during the operation"
                ) from error
            ArtifactDirectory.verify_path_bindings(repository_bindings, context)
            if (
                filesystem_identity(current_root) != root_identity
                or filesystem_identity(current_lreview) != lreview_identity
            ):
                raise LeviewError(
                    f"{context}: initialization path changed during the operation"
                )

        verify_initialization_path("artifact initialization")
        try:
            os.stat(slug, dir_fd=lreview_descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        except OSError as error:
            raise LeviewError(f"unable to inspect artifact destination: {folder}") from error
        else:
            raise LeviewError(f"artifact already exists: {folder}")

        for _attempt in range(128):
            candidate = f".{slug}.{secrets.token_hex(12)}.staging"
            try:
                os.mkdir(candidate, 0o700, dir_fd=lreview_descriptor)
            except FileExistsError:
                continue
            except OSError as error:
                raise LeviewError("unable to reserve artifact staging directory") from error
            staging_name = candidate
            break
        if staging_name is None:
            raise LeviewError("unable to reserve artifact staging directory")
        staging_descriptor = open_directory_at(
            lreview_descriptor,
            staging_name,
            "owned artifact staging directory",
        )
        staging_identity = filesystem_identity(os.fstat(staging_descriptor))
        for child in ("evidence", "rounds", "tone", "licenses"):
            os.mkdir(child, 0o755, dir_fd=staging_descriptor)
            child_descriptors[child] = open_directory_at(
                staging_descriptor,
                child,
                f"staged {child} directory",
            )
            child_identities[child] = filesystem_identity(
                os.fstat(child_descriptors[child])
            )

        def verify_staged_children(context: str) -> None:
            assert staging_descriptor is not None
            for child, descriptor in child_descriptors.items():
                suffix = (
                    "; the destination was left in place for manual inspection"
                    if published
                    else ""
                )
                try:
                    named_metadata = os.stat(
                        child,
                        dir_fd=staging_descriptor,
                        follow_symlinks=False,
                    )
                    opened_metadata = os.fstat(descriptor)
                except OSError as error:
                    raise LeviewError(
                        f"{context}: staged {child} path changed{suffix}"
                    ) from error
                expected_identity = child_identities[child]
                if (
                    filesystem_identity(named_metadata) != expected_identity
                    or filesystem_identity(opened_metadata) != expected_identity
                ):
                    raise LeviewError(
                        f"{context}: staged {child} path changed{suffix}"
                    )

        staged_payloads = {"review.json": payload, **outputs}
        expected_staging_tree = {
            **{child: "directory" for child in child_descriptors},
            **{name: "file" for name in staged_payloads},
        }

        def snapshot_exact_staged_tree(
            directory_descriptor: int,
            context: str,
        ) -> dict[str, tuple[str, tuple[int, int, int, int, int]]]:
            suffix = (
                "; the destination was left in place for manual inspection"
                if published
                else ""
            )
            snapshot = snapshot_open_directory_tree(directory_descriptor, context)
            actual_types = {path: kind for path, (kind, _state) in snapshot.items()}
            if actual_types != expected_staging_tree:
                extra = sorted(actual_types.keys() - expected_staging_tree.keys())
                missing = sorted(expected_staging_tree.keys() - actual_types.keys())
                wrong_type = sorted(
                    path
                    for path in actual_types.keys() & expected_staging_tree.keys()
                    if actual_types[path] != expected_staging_tree[path]
                )
                details: list[str] = []
                if extra:
                    details.append("extra: " + ", ".join(extra))
                if missing:
                    details.append("missing: " + ", ".join(missing))
                if wrong_type:
                    details.append("wrong type: " + ", ".join(wrong_type))
                raise LeviewError(
                    f"{context}: staged package tree is not exact ("
                    + "; ".join(details)
                    + f"){suffix}"
                )
            return snapshot

        def verify_staged_package(context: str) -> None:
            verify_staged_children(context)
            suffix = (
                "; the destination was left in place for manual inspection"
                if published
                else ""
            )
            for name, expected_payload in staged_payloads.items():
                parts = PurePosixPath(name).parts
                if len(parts) == 1:
                    parent_descriptor = staging_descriptor
                    target_name = parts[0]
                elif len(parts) == 2 and parts[0] in child_descriptors:
                    parent_descriptor = child_descriptors[parts[0]]
                    target_name = parts[1]
                else:
                    raise LeviewError(
                        f"unsupported initialized output path: {name}"
                    )
                flags = (
                    os.O_RDONLY
                    | getattr(os, "O_BINARY", 0)
                    | getattr(os, "O_CLOEXEC", 0)
                    | getattr(os, "O_NOFOLLOW", 0)
                    | getattr(os, "O_NONBLOCK", 0)
                )
                try:
                    descriptor = os.open(
                        target_name,
                        flags,
                        dir_fd=parent_descriptor,
                    )
                except OSError as error:
                    raise LeviewError(
                        f"{context}: staged file changed: {name}{suffix}"
                    ) from error
                try:
                    metadata = os.fstat(descriptor)
                    identity = filesystem_identity(metadata)
                    expected_mode = 0o755 if name == "server.py" else 0o644
                    if (
                        not stat.S_ISREG(metadata.st_mode)
                        or stat.S_IMODE(metadata.st_mode) != expected_mode
                        or not named_entry_matches(
                            parent_descriptor,
                            target_name,
                            identity,
                        )
                    ):
                        raise LeviewError(
                            f"{context}: staged file changed: {name}{suffix}"
                        )
                    handle = os.fdopen(descriptor, "rb")
                    descriptor = -1
                    try:
                        actual_payload = handle.read(len(expected_payload) + 1)
                        final_metadata = os.fstat(handle.fileno())
                    finally:
                        close_owned_handles(
                            [handle],
                            f"{context} staged file {name} handle cleanup",
                        )
                    if (
                        actual_payload != expected_payload
                        or stable_file_state(final_metadata)
                        != stable_file_state(metadata)
                        or not named_entry_matches(
                            parent_descriptor,
                            target_name,
                            identity,
                        )
                    ):
                        raise LeviewError(
                            f"{context}: staged file changed: {name}{suffix}"
                        )
                finally:
                    if descriptor >= 0:
                        close_owned_descriptors(
                            [descriptor],
                            f"{context} staged file {name} cleanup",
                        )

        verify_staged_children("artifact staging")
        atomic_write_at(staging_descriptor, "review.json", payload, 0o644)
        for name, rendered in outputs.items():
            parts = PurePosixPath(name).parts
            if len(parts) == 1:
                destination_descriptor = staging_descriptor
                target_name = parts[0]
            elif len(parts) == 2 and parts[0] in child_descriptors:
                destination_descriptor = child_descriptors[parts[0]]
                target_name = parts[1]
            else:
                raise LeviewError(f"unsupported initialized output path: {name}")
            atomic_write_at(
                destination_descriptor,
                target_name,
                rendered,
                0o755 if name == "server.py" else 0o644,
            )
        verify_staged_package("artifact staging")
        for descriptor in child_descriptors.values():
            try:
                os.fsync(descriptor)
            except OSError as error:
                if error.errno not in {errno.EINVAL, errno.EROFS}:
                    raise
        os.fchmod(staging_descriptor, 0o755)
        try:
            os.fsync(staging_descriptor)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.EROFS}:
                raise
        if not named_entry_matches(
            lreview_descriptor,
            staging_name,
            staging_identity,
        ):
            raise LeviewError(
                "artifact staging identity changed before publication"
            )
        verify_initialization_path("artifact publication")
        verify_staged_package("artifact publication")
        if not named_entry_matches(
            lreview_descriptor,
            staging_name,
            staging_identity,
        ):
            raise LeviewError(
                "artifact staging identity changed before publication"
            )
        prepublication_snapshot = snapshot_exact_staged_tree(
            staging_descriptor,
            "artifact publication",
        )
        try:
            rename_noreplace_at(lreview_descriptor, staging_name, slug)
        except FileExistsError as error:
            raise LeviewError(f"artifact already exists: {folder}") from error
        published = True
        try:
            installed_metadata = os.stat(
                slug,
                dir_fd=lreview_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            raise LeviewError("initialized artifact disappeared during publication") from error
        if filesystem_identity(installed_metadata) != staging_identity:
            raise LeviewError(
                "initialized artifact identity changed during publication; "
                "the destination was left in place for manual inspection"
            )
        installed_descriptor, installed_identity = open_directory_identity_at(
            lreview_descriptor,
            slug,
            "initialized artifact destination",
        )
        try:
            if installed_identity != staging_identity:
                raise LeviewError(
                    "initialized artifact identity changed during publication; "
                    "the destination was left in place for manual inspection"
                )
            published_snapshot = snapshot_exact_staged_tree(
                installed_descriptor,
                "artifact publication",
            )
            if published_snapshot != prepublication_snapshot:
                raise LeviewError(
                    "artifact package tree changed during publication; "
                    "the destination was left in place for manual inspection"
                )
            if not named_entry_matches(
                lreview_descriptor,
                slug,
                installed_identity,
            ):
                raise LeviewError(
                    "initialized artifact identity changed after publication; "
                    "the destination was left in place for manual inspection"
                )
        finally:
            close_owned_descriptors(
                [installed_descriptor],
                "initialized destination cleanup",
            )
        verify_staged_package("artifact publication")
        try:
            os.fsync(lreview_descriptor)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.EROFS}:
                raise
        try:
            os.fsync(repository_descriptor)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.EROFS}:
                raise
        verify_staged_package("artifact final publication verification")
        final_snapshot = snapshot_exact_staged_tree(
            staging_descriptor,
            "artifact final publication verification",
        )
        if final_snapshot != prepublication_snapshot:
            raise LeviewError(
                "artifact package tree changed after publication; "
                "the destination was left in place for manual inspection"
            )
        verify_initialization_path("artifact publication")
        if not named_entry_matches(lreview_descriptor, slug, staging_identity):
            raise LeviewError(
                "initialized artifact identity changed after publication; "
                "the destination was left in place for manual inspection"
            )
    except Exception as error:
        if staging_name is not None and not published:
            retained = root / "lreview" / staging_name
            if (
                lreview_descriptor is not None
                and staging_identity is not None
                and named_entry_matches(
                    lreview_descriptor,
                    staging_name,
                    staging_identity,
                )
            ):
                detail = f"retained complete/partial staging at {retained}"
            else:
                detail = (
                    "staging name changed; cleanup intentionally skipped for "
                    f"{retained}"
                )
            raise LeviewError(f"{error}; {detail}") from error
        raise
    finally:
        owned_descriptors = list(child_descriptors.values())
        if staging_descriptor is not None:
            owned_descriptors.append(staging_descriptor)
        if lreview_descriptor is not None:
            owned_descriptors.append(lreview_descriptor)
        close_owned_descriptors(
            owned_descriptors,
            "artifact initialization cleanup",
        )
    return folder


def parser() -> argparse.ArgumentParser:
    root_parser = argparse.ArgumentParser(
        description="Build deterministic Markdown and HTML artifacts for a Leview review."
    )
    subparsers = root_parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="create lreview/<slug> with a draft schema")
    init_parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    init_parser.add_argument("--slug", required=True, help="artifact slug, for example pr5099")
    init_parser.add_argument("--title", required=True, help="human-facing review title")
    init_parser.add_argument("--subtitle", default="", help="optional review subtitle")
    init_parser.add_argument("--repository", default="", help="owner/repository")
    init_parser.add_argument("--target-url", default="", help="optional PR or review URL")
    init_parser.add_argument(
        "--target-kind",
        choices=sorted(TARGET_KINDS),
        default="commit-range",
        help="review target kind (default: commit-range)",
    )
    init_parser.add_argument("--base", default="", help="pinned base reference")
    init_parser.add_argument("--head", default="", help="pinned head reference")

    build_parser = subparsers.add_parser("build", help="validate review.json and rebuild outputs")
    build_parser.add_argument("artifact", help="lreview/<slug> folder or review.json")

    validate_parser = subparsers.add_parser("validate", help="validate schema and generated drift")
    validate_parser.add_argument("artifact", help="lreview/<slug> folder or review.json")

    diff_parser = subparsers.add_parser(
        "source-diff",
        help="atomically create an attribute-isolated canonical source.diff",
    )
    diff_parser.add_argument("--root", default=".", help="repository root")
    diff_parser.add_argument("--base", required=True, help="exact 40-character base commit SHA")
    diff_parser.add_argument("--head", required=True, help="exact 40-character head commit SHA")
    diff_parser.add_argument(
        "--output",
        required=True,
        help="repository-relative lreview/<slug>/source.diff destination",
    )
    return root_parser


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "init":
            folder = init_artifact(args)
            script = str(Path(__file__).resolve())
            print(f"Created {folder}")
            print(
                "After editing, rebuild: "
                + shlex.join(["python3", script, "build", str(folder)])
            )
            print(
                "Then validate: "
                + shlex.join(["python3", script, "validate", str(folder)])
            )
            print(
                "Then serve: "
                + shlex.join(["python3", str(folder / "server.py"), "--open"])
            )
        elif args.command == "build":
            folder = resolve_folder(args.artifact)
            build(folder)
            print(f"Built {folder / 'index.html'}")
        elif args.command == "validate":
            folder = resolve_folder(args.artifact)
            validate_generated(folder)
            print(f"Valid Leview artifact: {folder}")
        elif args.command == "source-diff":
            output = write_canonical_source_diff(
                Path(args.root),
                args.base,
                args.head,
                Path(args.output),
            )
            print(f"Created canonical source diff: {output}")
        else:
            raise LeviewError(f"unsupported command: {args.command}")
    except (LeviewError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
