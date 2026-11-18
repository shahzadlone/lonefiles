#!/usr/bin/env python3
# Copyright 2026 Democratized Data Foundation
#
# Use of this software is governed by the Business Source License included in
# ../licenses/BSL.txt.  On its Change Date it becomes Apache-2.0, as described
# in ../licenses/APL.txt.

"""Prepare and retire an isolated, pinned GitHub pull-request worktree.

This helper deliberately has a very small public interface.  It accepts a
canonical GitHub.com pull URL during preparation, and thereafter accepts only
the exact worktree path it created.  Git never runs against the user's source
repository: fetched objects are verified in a private bare repository and the
resulting non-thin pack files are copied through retained directory
descriptors into the source object store.

The v1 implementation is Linux-only. It fails closed when directory-fd,
``O_NOFOLLOW``, native no-replace publication, or a supported ordinary/linked
SHA-1 Git object store cannot be established safely.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import signal
import ssl
import stat
import subprocess
import sys
import time
from typing import Any, Callable, Iterable, Mapping, Sequence
import leview


STATE_VERSION = 2
STATE_NAME = "state.json"
CLEANUP_LEDGER_VERSION = 1
CLEANUP_LEDGER_PREFIX = "cleanup-"
CLEANUP_WORKTREE_NAME = ".cleanup-worktree"
STATE_MAX_BYTES = 2 * 1024 * 1024
LEDGER_MAX_BYTES = STATE_MAX_BYTES + 64 * 1024
BARE_MANIFEST_MAX_ENTRIES = 16_384
WORKTREE_LAYOUT_MAX_ENTRIES = 16_384
WORKTREE_LAYOUT_MAX_DEPTH = 64
RUN_LAYOUT_OVERHEAD_MAX_ENTRIES = 64
CLEANUP_MAX_ENTRIES = (
    BARE_MANIFEST_MAX_ENTRIES
    + WORKTREE_LAYOUT_MAX_ENTRIES
    + RUN_LAYOUT_OVERHEAD_MAX_ENTRIES
)
MAX_GIT_OUTPUT_BYTES = 1024 * 1024
WORKTREE_PREFLIGHT_MAX_BYTES = 64 * 1024 * 1024
MAX_GIT_EXEC_PATH_BYTES = 4096
GIT_EXEC_PATH_TIMEOUT_SECONDS = 5
MAX_GIT_RUNTIME_ENTRIES = 4096
TRUSTED_GIT_RUNTIME_DATA_DIRECTORIES = ("mergetools",)
TRUSTED_GIT_RUNTIME_PROGRAMS = (
    "git-remote-https",
    "git-commit-graph",
    "git-index-pack",
    "git-multi-pack-index",
    "git-pack-objects",
    "git-reset",
    "git-init",
    "git-check-ref-format",
    "git-fetch",
    "git-rev-parse",
    "git-merge-base",
    "git-cat-file",
    "git-fsck",
    "git-repack",
    "git-rev-list",
    "git-ls-tree",
    "git-prune-packed",
    "git-verify-pack",
    "git-worktree",
    "git-status",
)
MAX_BRANCH_BYTES = 1024
MAX_IMPORTED_PACK_BYTES = 16 * 1024 * 1024 * 1024
RUN_BASE_PREFIX = "leview-github-pr"
RUN_ID_HEX_LENGTH = 20
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
PACK_STEM_RE = re.compile(r"pack-[0-9a-f]{40}\Z")
SLUG_RE = leview.SLUG_RE
PR_RE = re.compile(
    r"https://github\.com/"
    r"(?P<owner>[A-Za-z0-9][A-Za-z0-9_-]{0,38})/"
    r"(?P<repository>[A-Za-z0-9._-]{1,100})/pull/"
    r"(?P<number>[1-9][0-9]{0,9})\Z"
)

STATUS_ARGUMENTS = (
    "status",
    "--short",
    "--untracked-files=no",
    "--ignore-submodules=none",
)
FULL_CLEAN_ARGUMENTS = (
    "status",
    "--short",
    "--ignored=matching",
    "--untracked-files=all",
    "--ignore-submodules=none",
)


class WorktreeError(Exception):
    """A fixed, user-facing preparation or ownership failure."""


def run_cleanup_actions(
    actions: Iterable[Callable[[], None]], context: str
) -> None:
    """Attempt every cleanup without replacing an exception already in flight."""
    pending = sys.exc_info()[1]
    first: BaseException | None = None
    failures = 0
    for action in actions:
        try:
            action()
        except BaseException as error:
            failures += 1
            if first is None:
                first = error
    if first is None:
        return
    if pending is None:
        raise first
    if hasattr(pending, "add_note"):
        pending.add_note(f"{context}: {failures} cleanup operation(s) also failed")


def close_descriptors(descriptors: Iterable[int], context: str) -> None:
    unique = [descriptor for descriptor in dict.fromkeys(descriptors) if descriptor >= 0]
    run_cleanup_actions(
        (lambda descriptor=descriptor: os.close(descriptor) for descriptor in unique),
        context,
    )


def identity(metadata: os.stat_result) -> tuple[int, int]:
    return metadata.st_dev, metadata.st_ino


def file_state(metadata: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        stat.S_IMODE(metadata.st_mode),
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def writable_by_group_or_other(metadata: os.stat_result) -> bool:
    return bool(stat.S_IMODE(metadata.st_mode) & 0o022)


def directory_flags() -> int:
    required = ("O_DIRECTORY", "O_NOFOLLOW")
    if (
        os.name != "posix"
        or not sys.platform.startswith("linux")
        or any(not hasattr(os, name) for name in required)
    ):
        raise WorktreeError(
            "GitHub PR preparation requires Linux directory-fd and no-follow support"
        )
    if os.open not in os.supports_dir_fd or os.stat not in os.supports_dir_fd:
        raise WorktreeError(
            "GitHub PR preparation requires Linux directory-fd and no-follow support"
        )
    return (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
    )


def regular_read_flags() -> int:
    return (
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_NONBLOCK
        | getattr(os, "O_CLOEXEC", 0)
    )


def exact_canonical_absolute(value: str, context: str) -> Path:
    if type(value) is not str or not value or "\0" in value:
        raise WorktreeError(f"{context} must be a canonical absolute path")
    path = Path(value)
    if (
        not path.is_absolute()
        or value == "/"
        or os.path.normpath(value) != value
        or os.path.abspath(value) != value
        or "//" in value
    ):
        raise WorktreeError(f"{context} must be a canonical non-root absolute path")
    return path


@dataclass
class BoundDirectory:
    path: Path
    descriptor: int
    bindings: list[tuple[int, str, tuple[int, int]]]

    @property
    def inode(self) -> tuple[int, int]:
        return identity(os.fstat(self.descriptor))

    def verify(self, context: str) -> None:
        for parent, name, expected in self.bindings:
            try:
                current = os.stat(name, dir_fd=parent, follow_symlinks=False)
            except OSError as error:
                raise WorktreeError(f"{context} path binding changed") from error
            if not stat.S_ISDIR(current.st_mode) or identity(current) != expected:
                raise WorktreeError(f"{context} path binding changed")
        if not stat.S_ISDIR(os.fstat(self.descriptor).st_mode):
            raise WorktreeError(f"{context} is no longer a directory")

    def close(self) -> None:
        descriptors = [self.descriptor]
        descriptors.extend(parent for parent, _name, _expected in self.bindings)
        self.descriptor = -1
        self.bindings.clear()
        close_descriptors(descriptors, "bound-directory cleanup")

    def __enter__(self) -> "BoundDirectory":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def open_bound_directory(path: Path, context: str) -> BoundDirectory:
    """Open every absolute path component without following a symlink."""
    canonical = exact_canonical_absolute(str(path), context)
    flags = directory_flags()
    bindings: list[tuple[int, str, tuple[int, int]]] = []
    current = os.open("/", flags)
    try:
        owned_descriptors = [current]
    except BaseException:
        close_descriptors([current], f"{context} root ownership cleanup")
        raise
    try:
        for component in canonical.parts[1:]:
            try:
                child = os.open(component, flags, dir_fd=current)
            except OSError as error:
                if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                    raise WorktreeError(
                        f"{context} must not contain symlinks or non-directories"
                    ) from error
                raise WorktreeError(f"unable to open {context}") from error
            # Register ownership immediately: even a faulting fstat must not
            # leak the successfully opened child descriptor.
            try:
                owned_descriptors.append(child)
            except BaseException:
                close_descriptors([child], f"{context} child ownership cleanup")
                raise
            expected = identity(os.fstat(child))
            bindings.append((current, component, expected))
            current = child
        result = BoundDirectory(canonical, current, bindings)
        result.verify(context)
        return result
    except BaseException:
        close_descriptors(owned_descriptors, f"{context} traversal cleanup")
        raise


def mkdir_at(parent: int, name: str, mode: int, context: str) -> tuple[int, tuple[int, int]]:
    if not name or "/" in name or name in {".", ".."}:
        raise WorktreeError(f"invalid {context} name")
    try:
        os.mkdir(name, mode=mode, dir_fd=parent)
    except FileExistsError as error:
        raise WorktreeError(f"{context} already exists; cleanup or choose another slug") from error
    except OSError as error:
        raise WorktreeError(f"unable to create {context}") from error
    descriptor: int | None = None
    try:
        descriptor = os.open(name, directory_flags(), dir_fd=parent)
        metadata = os.fstat(descriptor)
        os.fchmod(descriptor, mode)
        metadata = os.fstat(descriptor)
        if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != mode:
            raise WorktreeError(f"{context} ownership or mode is unsafe")
        result = (descriptor, identity(metadata))
        descriptor = None
        return result
    except BaseException:
        actions: list[Callable[[], None]] = []
        if descriptor is not None:
            actions.append(lambda: os.close(descriptor))
        actions.append(lambda: os.rmdir(name, dir_fd=parent))
        run_cleanup_actions(actions, f"{context} creation cleanup")
        raise


def open_private_directory_at(
    parent: int,
    name: str,
    expected_identity: Sequence[int] | None,
    context: str,
) -> int:
    try:
        descriptor = os.open(name, directory_flags(), dir_fd=parent)
    except OSError as error:
        raise WorktreeError(f"unable to open {context}") from error
    try:
        metadata = os.fstat(descriptor)
        if (
            metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or (
                expected_identity is not None
                and identity(metadata) != tuple(expected_identity)
            )
        ):
            raise WorktreeError(f"{context} ownership, mode, or identity changed")
        return descriptor
    except BaseException:
        close_descriptors([descriptor], f"{context} acquisition cleanup")
        raise


def read_regular_at(
    parent: int,
    name: str,
    context: str,
    *,
    maximum: int,
    required_mode: int | None = None,
) -> tuple[bytes, tuple[int, int, int, int, int, int]]:
    try:
        descriptor = os.open(name, regular_read_flags(), dir_fd=parent)
    except OSError as error:
        raise WorktreeError(f"unable to read {context}") from error
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_size > maximum
            or (required_mode is not None and stat.S_IMODE(before.st_mode) != required_mode)
        ):
            raise WorktreeError(f"{context} type, ownership, mode, or size is unsafe")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or file_state(before) != file_state(after):
            raise WorktreeError(f"{context} changed while it was read")
        return payload, file_state(after)
    finally:
        close_descriptors([descriptor], f"{context} read cleanup")


def parse_git_pointer(payload: bytes, base: Path, context: str) -> Path:
    if len(payload) > 4096 or not payload.endswith(b"\n") or payload.count(b"\n") != 1:
        raise WorktreeError(f"{context} is not a canonical Git metadata pointer")
    prefix = b"gitdir: "
    if not payload.startswith(prefix):
        raise WorktreeError(f"{context} is not a canonical Git metadata pointer")
    raw = payload[len(prefix) : -1]
    if not raw or b"\0" in raw:
        raise WorktreeError(f"{context} is not a canonical Git metadata pointer")
    try:
        value = os.fsdecode(raw)
    except UnicodeError as error:
        raise WorktreeError(f"{context} contains an invalid path") from error
    candidate = value if os.path.isabs(value) else os.path.join(str(base), value)
    normalized = os.path.abspath(os.path.normpath(candidate))
    return exact_canonical_absolute(normalized, context)


@dataclass
class SourceObjectStore:
    root: BoundDirectory
    git_directory: BoundDirectory
    common_directory: BoundDirectory
    objects_descriptor: int
    pack_descriptor: int
    git_entry_kind: str
    git_entry_state: tuple[int, int, int, int, int, int]
    config_state: tuple[int, int, int, int, int, int]
    objects_path: Path
    pack_path: Path

    def verify(self, context: str) -> None:
        self.root.verify(f"{context} repository root")
        self.git_directory.verify(f"{context} Git directory")
        self.common_directory.verify(f"{context} common Git directory")
        try:
            entry = os.stat(".git", dir_fd=self.root.descriptor, follow_symlinks=False)
            objects = os.stat(
                "objects", dir_fd=self.common_directory.descriptor, follow_symlinks=False
            )
            pack = os.stat("pack", dir_fd=self.objects_descriptor, follow_symlinks=False)
            config = os.stat(
                "config", dir_fd=self.common_directory.descriptor, follow_symlinks=False
            )
        except OSError as error:
            raise WorktreeError(f"{context} source Git bindings changed") from error
        expected_kind = stat.S_ISDIR(entry.st_mode) if self.git_entry_kind == "directory" else stat.S_ISREG(entry.st_mode)
        if not expected_kind or file_state(entry) != self.git_entry_state:
            raise WorktreeError(f"{context} source .git entry changed")
        if not stat.S_ISREG(config.st_mode) or file_state(config) != self.config_state:
            raise WorktreeError(f"{context} source Git config changed")
        objects_descriptor_state = os.fstat(self.objects_descriptor)
        pack_descriptor_state = os.fstat(self.pack_descriptor)
        if (
            identity(objects) != identity(objects_descriptor_state)
            or objects_descriptor_state.st_uid != os.geteuid()
            or writable_by_group_or_other(objects_descriptor_state)
        ):
            raise WorktreeError(
                f"{context} source object directory changed or became writable by group or other"
            )
        if (
            identity(pack) != identity(pack_descriptor_state)
            or pack_descriptor_state.st_uid != os.geteuid()
            or writable_by_group_or_other(pack_descriptor_state)
        ):
            raise WorktreeError(
                f"{context} source pack directory changed or became writable by group or other"
            )

    def close(self) -> None:
        descriptors = (self.pack_descriptor, self.objects_descriptor)
        self.pack_descriptor = -1
        self.objects_descriptor = -1
        unique: list[BoundDirectory] = []
        seen: set[int] = set()
        for binding in (self.common_directory, self.git_directory, self.root):
            if id(binding) not in seen:
                unique.append(binding)
                seen.add(id(binding))
        run_cleanup_actions(
            [
                lambda: close_descriptors(descriptors, "source object-store descriptors"),
                *(lambda binding=binding: binding.close() for binding in unique),
            ],
            "source object-store cleanup",
        )

    def __enter__(self) -> "SourceObjectStore":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


@dataclass
class CleanupObjectStore:
    """Only the source bindings that remain load-bearing for exact cleanup."""

    root: BoundDirectory
    common_directory: BoundDirectory
    objects_descriptor: int
    pack_descriptor: int
    expected_root_identity: tuple[int, int]
    expected_common_identity: tuple[int, int]
    expected_objects_identity: tuple[int, int]
    expected_pack_identity: tuple[int, int]

    def verify(self, context: str) -> None:
        self.root.verify(f"{context} repository root")
        self.common_directory.verify(f"{context} common Git directory")
        try:
            objects = os.stat(
                "objects",
                dir_fd=self.common_directory.descriptor,
                follow_symlinks=False,
            )
            pack = os.stat(
                "pack", dir_fd=self.objects_descriptor, follow_symlinks=False
            )
            root_metadata = os.fstat(self.root.descriptor)
            common_metadata = os.fstat(self.common_directory.descriptor)
            objects_metadata = os.fstat(self.objects_descriptor)
            pack_metadata = os.fstat(self.pack_descriptor)
        except OSError as error:
            raise WorktreeError(f"{context} source object-store binding changed") from error
        if (
            identity(root_metadata) != self.expected_root_identity
            or identity(common_metadata) != self.expected_common_identity
            or identity(objects_metadata) != self.expected_objects_identity
            or identity(pack_metadata) != self.expected_pack_identity
            or identity(objects) != self.expected_objects_identity
            or identity(pack) != self.expected_pack_identity
            or not all(
                stat.S_ISDIR(metadata.st_mode)
                for metadata in (
                    root_metadata,
                    common_metadata,
                    objects_metadata,
                    pack_metadata,
                    objects,
                    pack,
                )
            )
            or objects_metadata.st_uid != os.geteuid()
            or pack_metadata.st_uid != os.geteuid()
            or writable_by_group_or_other(objects_metadata)
            or writable_by_group_or_other(pack_metadata)
        ):
            raise WorktreeError(
                f"{context} source object-store binding changed or became writable by group or other"
            )

    def close(self) -> None:
        descriptors = (self.pack_descriptor, self.objects_descriptor)
        self.pack_descriptor = -1
        self.objects_descriptor = -1
        run_cleanup_actions(
            (
                lambda: close_descriptors(
                    descriptors, "cleanup object-store descriptors"
                ),
                self.common_directory.close,
                self.root.close,
            ),
            "cleanup object-store cleanup",
        )


def open_cleanup_object_store(state: Mapping[str, Any]) -> CleanupObjectStore:
    """Open exact recorded pack storage without depending on mutable Git config."""
    root_path = exact_canonical_absolute(
        state["root"], "cleanup repository root"
    )
    common_path = exact_canonical_absolute(
        state["common_directory"], "cleanup common Git directory"
    )
    if (
        Path(state["objects_path"]) != common_path / "objects"
        or Path(state["pack_path"]) != common_path / "objects" / "pack"
    ):
        raise WorktreeError("cleanup source object-store coordinates are inconsistent")
    root: BoundDirectory | None = open_bound_directory(
        root_path, "cleanup repository root"
    )
    common: BoundDirectory | None = None
    objects_descriptor: int | None = None
    pack_descriptor: int | None = None
    try:
        common = open_bound_directory(
            common_path, "cleanup common Git directory"
        )
        objects_descriptor = os.open(
            "objects", directory_flags(), dir_fd=common.descriptor
        )
        pack_descriptor = os.open(
            "pack", directory_flags(), dir_fd=objects_descriptor
        )
        result = CleanupObjectStore(
            root=root,
            common_directory=common,
            objects_descriptor=objects_descriptor,
            pack_descriptor=pack_descriptor,
            expected_root_identity=tuple(state["root_identity"]),
            expected_common_identity=tuple(state["common_directory_identity"]),
            expected_objects_identity=tuple(state["objects_identity"]),
            expected_pack_identity=tuple(state["pack_identity"]),
        )
        result.verify("cleanup source discovery")
        root = None
        common = None
        objects_descriptor = None
        pack_descriptor = None
        return result
    except BaseException:
        actions: list[Callable[[], None]] = [
            lambda: close_descriptors(
                (
                    descriptor
                    for descriptor in (pack_descriptor, objects_descriptor)
                    if descriptor is not None
                ),
                "cleanup object-store acquisition descriptors",
            )
        ]
        if common is not None:
            actions.append(common.close)
        if root is not None:
            actions.append(root.close)
        run_cleanup_actions(actions, "cleanup object-store acquisition cleanup")
        raise


def discover_source_object_store(root_path: Path, *, create_pack: bool) -> SourceObjectStore:
    root = open_bound_directory(root_path, "repository root")
    git_directory: BoundDirectory | None = None
    common_directory: BoundDirectory | None = None
    objects_descriptor: int | None = None
    pack_descriptor: int | None = None
    try:
        try:
            entry = os.stat(".git", dir_fd=root.descriptor, follow_symlinks=False)
        except OSError as error:
            raise WorktreeError("repository root has no usable .git entry") from error
        git_entry_state = file_state(entry)
        if stat.S_ISDIR(entry.st_mode):
            git_entry_kind = "directory"
            git_path = root.path / ".git"
        elif stat.S_ISREG(entry.st_mode):
            git_entry_kind = "file"
            payload, stable = read_regular_at(
                root.descriptor, ".git", "repository .git file", maximum=4096
            )
            if stable != git_entry_state:
                raise WorktreeError("repository .git file changed during discovery")
            git_path = parse_git_pointer(payload, root.path, "repository .git file")
        else:
            raise WorktreeError("repository .git entry must be a directory or regular file")
        git_directory = open_bound_directory(git_path, "repository Git directory")

        try:
            commondir_entry = os.stat(
                "commondir", dir_fd=git_directory.descriptor, follow_symlinks=False
            )
        except FileNotFoundError:
            commondir_entry = None
        except OSError as error:
            raise WorktreeError("unable to inspect repository commondir") from error
        if commondir_entry is None:
            common_directory = git_directory
        else:
            if not stat.S_ISREG(commondir_entry.st_mode):
                raise WorktreeError("repository commondir must be a regular file")
            payload, stable = read_regular_at(
                git_directory.descriptor,
                "commondir",
                "repository commondir",
                maximum=4096,
            )
            if stable != file_state(commondir_entry):
                raise WorktreeError("repository commondir changed during discovery")
            if not payload.endswith(b"\n") or payload.count(b"\n") != 1:
                raise WorktreeError("repository commondir is not canonical")
            raw = payload[:-1]
            if not raw or b"\0" in raw:
                raise WorktreeError("repository commondir is not canonical")
            value = os.fsdecode(raw)
            candidate = value if os.path.isabs(value) else os.path.join(str(git_path), value)
            common_path = exact_canonical_absolute(
                os.path.abspath(os.path.normpath(candidate)), "repository common Git directory"
            )
            common_directory = open_bound_directory(
                common_path, "repository common Git directory"
            )

        objects_descriptor = os.open(
            "objects", directory_flags(), dir_fd=common_directory.descriptor
        )
        objects_metadata = os.fstat(objects_descriptor)
        if (
            objects_metadata.st_uid != os.geteuid()
            or writable_by_group_or_other(objects_metadata)
        ):
            raise WorktreeError(
                "repository object store must be owned by the current user and not writable by group or other"
            )
        objects_path = common_directory.path / "objects"
        try:
            pack_descriptor = os.open(
                "pack", directory_flags(), dir_fd=objects_descriptor
            )
        except FileNotFoundError:
            if not create_pack:
                raise WorktreeError("repository object pack directory is missing")
            os.mkdir("pack", mode=0o700, dir_fd=objects_descriptor)
            pack_descriptor = os.open(
                "pack", directory_flags(), dir_fd=objects_descriptor
            )
            os.fchmod(pack_descriptor, 0o700)
        pack_metadata = os.fstat(pack_descriptor)
        if (
            pack_metadata.st_uid != os.geteuid()
            or writable_by_group_or_other(pack_metadata)
        ):
            raise WorktreeError(
                "repository object pack directory must be owned by the current user and not writable by group or other"
            )

        config_payload, config_state = read_regular_at(
            common_directory.descriptor,
            "config",
            "repository Git config",
            maximum=1024 * 1024,
        )
        try:
            config_text = config_payload.decode("utf-8")
        except UnicodeDecodeError:
            raise WorktreeError("repository Git config must be UTF-8 for safe format validation") from None
        if re.search(r"(?im)^\s*\[include(?:if)?\b", config_text):
            raise WorktreeError("repository Git config includes are unsupported for safe object import")
        format_versions = re.findall(
            r"(?im)^\s*repositoryformatversion\s*=\s*([^\s#;]+)", config_text
        )
        if format_versions != ["0"] or re.search(
            r"(?im)^\s*objectformat\s*=", config_text
        ):
            raise WorktreeError("source repository must use the canonical SHA-1 object format")

        result = SourceObjectStore(
            root=root,
            git_directory=git_directory,
            common_directory=common_directory,
            objects_descriptor=objects_descriptor,
            pack_descriptor=pack_descriptor,
            git_entry_kind=git_entry_kind,
            git_entry_state=git_entry_state,
            config_state=config_state,
            objects_path=objects_path,
            pack_path=objects_path / "pack",
        )
        result.verify("repository discovery")
        git_directory = None
        common_directory = None
        objects_descriptor = None
        pack_descriptor = None
        return result
    except BaseException:
        actions: list[Callable[[], None]] = [
            lambda: close_descriptors(
                (
                    descriptor
                    for descriptor in (pack_descriptor, objects_descriptor)
                    if descriptor is not None
                ),
                "source object-store acquisition cleanup",
            )
        ]
        closed: set[int] = set()
        for binding in (common_directory, git_directory, root):
            if binding is not None and id(binding) not in closed:
                closed.add(id(binding))
                actions.append(binding.close)
        run_cleanup_actions(actions, "source object-store acquisition cleanup")
        raise


def git_executable() -> str:
    """Use Leview's fixed-path, whole-chain trusted Git resolver."""
    try:
        return leview.git_executable()
    except leview.LeviewError as error:
        raise WorktreeError(str(error)) from None


def terminate_process_group(
    process: subprocess.Popen[bytes], context: str
) -> None:
    """Kill a private child group before bounded, retrying leader reap."""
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
    # Keep the leader unreaped while both signals address its private process
    # group. This prevents a TERM-exiting leader from freeing a reusable PGID
    # while a TERM-ignoring descendant still owns output or other resources.
    for requested_signal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, requested_signal)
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
        record(WorktreeError(f"{context} child could not be reaped"))
    if first_error is None:
        return
    if pending_error is None:
        raise first_error
    add_note = getattr(pending_error, "add_note", None)
    if callable(add_note):
        add_note(
            f"{context}: {failures} cleanup operation(s) also failed"
        )


def git_exec_path_probe_environment() -> dict[str, str]:
    """Return the exact fresh environment for the trusted Git runtime probe."""
    return {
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
    }


def probe_git_exec_path(git: str) -> str:
    """Query Git's exec path with bounded output, time, and environment."""
    command = [git, "--exec-path"]
    process: subprocess.Popen[bytes] | None = None
    selector: selectors.BaseSelector | None = None
    output = bytearray()
    try:
        process = subprocess.Popen(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=git_exec_path_probe_environment(),
            umask=0o077,
            start_new_session=True,
        )
        deadline = time.monotonic() + GIT_EXEC_PATH_TIMEOUT_SECONDS
        assert process.stdout is not None
        descriptor = process.stdout.fileno()
        os.set_blocking(descriptor, False)
        selector = selectors.DefaultSelector()
        selector.register(descriptor, selectors.EVENT_READ)
        eof = False
        while not eof:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, GIT_EXEC_PATH_TIMEOUT_SECONDS)
            events = selector.select(min(remaining, 0.25))
            if not events:
                continue
            for _key, _mask in events:
                try:
                    chunk = os.read(descriptor, 4096)
                except BlockingIOError:
                    continue
                if not chunk:
                    eof = True
                    selector.unregister(descriptor)
                    break
                if len(chunk) > MAX_GIT_EXEC_PATH_BYTES - len(output):
                    raise WorktreeError("trusted Git execution-path probe produced excessive output")
                output.extend(chunk)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, GIT_EXEC_PATH_TIMEOUT_SECONDS)
        if process.wait(timeout=remaining) != 0:
            raise WorktreeError("trusted Git execution-path probe failed")
    except subprocess.TimeoutExpired as error:
        if process is not None:
            terminate_process_group(process, "trusted Git execution-path termination")
        raise WorktreeError("trusted Git execution-path probe failed or timed out") from error
    except OSError as error:
        if process is not None:
            terminate_process_group(process, "trusted Git execution-path termination")
        raise WorktreeError("trusted Git execution-path probe failed") from error
    except BaseException:
        if process is not None:
            terminate_process_group(process, "trusted Git execution-path termination")
        raise
    finally:
        actions: list[Callable[[], None]] = []
        if selector is not None:
            actions.append(selector.close)
        if process is not None and process.stdout is not None:
            actions.append(process.stdout.close)
        run_cleanup_actions(actions, "trusted Git execution-path output cleanup")
    if not output.endswith(b"\n") or output.count(b"\n") != 1 or b"\0" in output:
        raise WorktreeError("trusted Git returned an invalid execution path")
    try:
        return os.fsdecode(bytes(output[:-1]))
    except UnicodeError as error:
        raise WorktreeError("trusted Git returned an invalid execution path") from error


@dataclass(frozen=True)
class GitRuntime:
    executable: str
    exec_path: str
    remote_https: str


GitRuntimeTreeState = tuple[
    str,
    tuple[int, int, int, int, int, int],
    str,
    str | None,
]


def trusted_git_runtime_leaf(
    exec_path: str,
    relative_path: str,
    directory_descriptor: int,
    name: str,
    metadata: os.stat_result,
) -> GitRuntimeTreeState:
    """Validate one descriptor-observed regular or symlink runtime leaf."""
    lexical_path = os.path.join(exec_path, *relative_path.split("/"))
    link_target: str | None = None
    if stat.S_ISLNK(metadata.st_mode):
        if metadata.st_uid == os.geteuid():
            raise WorktreeError("the Git execution tree contains a current-owned leaf")
        try:
            link_target = os.readlink(name, dir_fd=directory_descriptor)
        except OSError as error:
            raise WorktreeError("unable to inspect a Git execution tree leaf") from error
        immediate_target = os.path.normpath(
            link_target
            if os.path.isabs(link_target)
            else os.path.join(os.path.dirname(lexical_path), link_target)
        )
        if not os.path.isabs(immediate_target) or os.path.realpath(lexical_path) != immediate_target:
            raise WorktreeError(
                "a Git execution tree symlink must resolve directly to its canonical target"
            )
        kind = "symlink"
    elif stat.S_ISREG(metadata.st_mode):
        kind = "file"
    else:
        raise WorktreeError("the Git execution tree contains a special entry")
    try:
        resolved = leview.trusted_system_path(
            lexical_path,
            f"Git runtime leaf {relative_path}",
            directory=False,
            executable=False,
        )
    except leview.LeviewError:
        raise WorktreeError("a Git execution tree leaf is not trusted") from None
    return kind, file_state(metadata), resolved, link_target


def git_runtime_tree_snapshot(
    exec_path: str,
    descriptor: int,
) -> dict[str, GitRuntimeTreeState]:
    """Exhaustively validate a bounded, stable descriptor-relative exec tree."""
    result: dict[str, GitRuntimeTreeState] = {}
    remaining = [MAX_GIT_RUNTIME_ENTRIES]

    def walk(directory_descriptor: int, prefix: str) -> None:
        directory_before = file_state(os.fstat(directory_descriptor))
        names: list[str] = []
        seen_names: set[str] = set()
        try:
            with os.scandir(directory_descriptor) as entries:
                for entry in entries:
                    remaining[0] -= 1
                    if remaining[0] < 0:
                        raise WorktreeError(
                            "the Git execution tree exceeds the entry safety limit"
                        )
                    name = entry.name
                    if (
                        type(name) is not str
                        or not name
                        or name in {".", ".."}
                        or "/" in name
                        or "\0" in name
                        or name in seen_names
                    ):
                        raise WorktreeError(
                            "the Git execution tree contains an invalid entry"
                        )
                    seen_names.add(name)
                    names.append(name)
        except WorktreeError:
            raise
        except OSError as error:
            raise WorktreeError("unable to enumerate the Git execution tree") from error

        for name in sorted(names):
            relative_path = f"{prefix}/{name}" if prefix else name
            try:
                before = os.stat(
                    name,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise WorktreeError("the Git execution tree changed during validation") from error
            if stat.S_ISDIR(before.st_mode):
                if prefix or name not in TRUSTED_GIT_RUNTIME_DATA_DIRECTORIES:
                    raise WorktreeError(
                        "the Git execution tree contains an unexpected directory"
                    )
                lexical_path = os.path.join(exec_path, name)
                try:
                    resolved_directory = leview.trusted_system_directory(
                        lexical_path,
                        f"Git runtime data directory {name}",
                    )
                except leview.LeviewError:
                    raise WorktreeError(
                        "a Git runtime data directory is not trusted"
                    ) from None
                if resolved_directory != lexical_path:
                    raise WorktreeError(
                        "a Git runtime data directory resolved unexpectedly"
                    )
                child: int | None = None
                try:
                    child = os.open(name, directory_flags(), dir_fd=directory_descriptor)
                    if file_state(os.fstat(child)) != file_state(before):
                        raise WorktreeError(
                            "a Git runtime data directory changed during validation"
                        )
                    result[relative_path] = (
                        "directory",
                        file_state(before),
                        resolved_directory,
                        None,
                    )
                    walk(child, relative_path)
                    after = os.stat(
                        name,
                        dir_fd=directory_descriptor,
                        follow_symlinks=False,
                    )
                    if (
                        file_state(after) != file_state(before)
                        or file_state(os.fstat(child)) != file_state(before)
                    ):
                        raise WorktreeError(
                            "a Git runtime data directory changed during validation"
                        )
                except WorktreeError:
                    raise
                except OSError as error:
                    raise WorktreeError(
                        "unable to inspect a Git runtime data directory"
                    ) from error
                finally:
                    close_descriptors(
                        () if child is None else (child,),
                        "Git runtime data-directory cleanup",
                    )
                continue
            state_before = trusted_git_runtime_leaf(
                exec_path,
                relative_path,
                directory_descriptor,
                name,
                before,
            )
            try:
                after = os.stat(
                    name,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise WorktreeError("the Git execution tree changed during validation") from error
            state_after = trusted_git_runtime_leaf(
                exec_path,
                relative_path,
                directory_descriptor,
                name,
                after,
            )
            if state_after != state_before:
                raise WorktreeError("a Git execution tree leaf changed during validation")
            result[relative_path] = state_after
        if file_state(os.fstat(directory_descriptor)) != directory_before:
            raise WorktreeError("the Git execution tree changed during validation")

    walk(descriptor, "")
    return result


def trusted_git_runtime() -> GitRuntime:
    """Resolve Git and exhaustively trust its pinned execution tree."""
    executable = git_executable()
    reported_exec_path = probe_git_exec_path(executable)
    if (
        not os.path.isabs(reported_exec_path)
        or Path(reported_exec_path) == Path(reported_exec_path).parent
    ):
        raise WorktreeError("trusted Git returned a non-absolute or root execution path")
    try:
        exec_path = leview.trusted_system_directory(
            reported_exec_path,
            "Git execution directory",
        )
    except leview.LeviewError:
        raise WorktreeError("the Git execution directory is not trusted") from None

    descriptor: int | None = None
    try:
        descriptor = os.open(exec_path, directory_flags())
        parent_before = file_state(os.fstat(descriptor))
        required_programs: dict[
            str,
            tuple[tuple[int, int, int, int, int, int], str],
        ] = {}
        for entry_name in TRUSTED_GIT_RUNTIME_PROGRAMS:
            entry_before = os.stat(
                entry_name,
                dir_fd=descriptor,
                follow_symlinks=False,
            )
            if not (
                stat.S_ISREG(entry_before.st_mode)
                or stat.S_ISLNK(entry_before.st_mode)
            ):
                raise WorktreeError("a required Git runtime binding is not trusted")
            lexical_path = os.path.join(exec_path, entry_name)
            resolved_program = os.path.realpath(lexical_path)
            try:
                resolved_program = leview.trusted_system_executable(
                    resolved_program,
                    f"Git runtime program {entry_name}",
                )
            except leview.LeviewError:
                if entry_name == "git-remote-https":
                    raise WorktreeError(
                        "the Git HTTPS transport helper is not trusted"
                    ) from None
                raise WorktreeError("a required Git runtime program is not trusted") from None
            required_programs[entry_name] = (
                file_state(entry_before),
                resolved_program,
            )
        tree_before = git_runtime_tree_snapshot(exec_path, descriptor)
        for entry_name, (entry_state, resolved_program) in required_programs.items():
            tree_entry = tree_before.get(entry_name)
            if (
                tree_entry is None
                or tree_entry[0] not in {"file", "symlink"}
                or tree_entry[1] != entry_state
                or tree_entry[2] != resolved_program
            ):
                raise WorktreeError("a required Git runtime binding changed during validation")
        tree_after = git_runtime_tree_snapshot(exec_path, descriptor)
        parent_after = file_state(os.fstat(descriptor))
        if parent_after != parent_before or tree_after != tree_before:
            raise WorktreeError("the Git execution directory changed during validation")
        for entry_name, (entry_state, resolved_program) in required_programs.items():
            entry_after = tree_after.get(entry_name)
            if (
                entry_after is None
                or entry_after[1] != entry_state
                or entry_after[2] != resolved_program
            ):
                raise WorktreeError("a required Git runtime binding changed during validation")
        remote_https = required_programs["git-remote-https"][1]
        return GitRuntime(executable, exec_path, remote_https)
    except WorktreeError:
        raise
    except OSError as error:
        raise WorktreeError("unable to inspect a required Git runtime binding") from error
    finally:
        close_descriptors(
            () if descriptor is None else (descriptor,),
            "trusted Git runtime descriptor cleanup",
        )


def git_environment(home: Path, exec_path: str) -> dict[str, str]:
    """Build a fresh environment rather than trying to blacklist inherited knobs."""
    return {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home),
        "PATH": exec_path,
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
    }


def fixed_git_prefix(hooks: Path, runtime: GitRuntime | None = None) -> list[str]:
    runtime = runtime if runtime is not None else trusted_git_runtime()
    return [
        runtime.executable,
        f"--exec-path={runtime.exec_path}",
        "--no-optional-locks",
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.https.allow=always",
        "-c",
        "http.followRedirects=false",
        "-c",
        "credential.helper=",
        "-c",
        "credential.interactive=false",
        "-c",
        f"core.hooksPath={hooks}",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "core.untrackedCache=false",
        "-c",
        "submodule.recurse=false",
        "-c",
        "fetch.fsckObjects=true",
        "-c",
        "transfer.fsckObjects=true",
        "-c",
        "fetch.writeCommitGraph=false",
        "-c",
        "pack.writeReverseIndex=false",
        "-c",
        "gc.auto=0",
        "-c",
        "maintenance.auto=false",
        "-c",
        "advice.detachedHead=false",
    ]


def run_git(
    arguments: Sequence[str],
    *,
    home: Path,
    hooks: Path,
    timeout: float,
    input_bytes: bytes | None = None,
    capture_stdout: bool = False,
    max_output_bytes: int | None = None,
    pass_fds: Sequence[int] = (),
    context: str,
) -> bytes:
    if input_bytes is not None:
        raise WorktreeError(f"{context} attempted unsupported Git stdin")
    output_limit = MAX_GIT_OUTPUT_BYTES if max_output_bytes is None else max_output_bytes
    if type(output_limit) is not int or isinstance(output_limit, bool) or output_limit <= 0:
        raise WorktreeError(f"{context} has an invalid output limit")
    runtime = trusted_git_runtime()
    command = [*fixed_git_prefix(hooks, runtime=runtime), *arguments]
    process: subprocess.Popen[bytes] | None = None
    output = bytearray()
    selector: selectors.BaseSelector | None = None

    try:
        process = subprocess.Popen(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=git_environment(home, runtime.exec_path),
            umask=0o077,
            pass_fds=tuple(dict.fromkeys(pass_fds)),
            start_new_session=True,
        )
        deadline = time.monotonic() + timeout
        if capture_stdout:
            assert process.stdout is not None
            descriptor = process.stdout.fileno()
            os.set_blocking(descriptor, False)
            selector = selectors.DefaultSelector()
            selector.register(descriptor, selectors.EVENT_READ)
            eof = False
            while not eof:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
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
                    if len(output) + len(chunk) > output_limit:
                        raise WorktreeError(f"{context} produced excessive output")
                    output.extend(chunk)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            returncode = process.wait(timeout=remaining)
        else:
            returncode = process.wait(timeout=timeout)
        if returncode != 0:
            raise WorktreeError(f"{context} failed")
        return bytes(output)
    except subprocess.TimeoutExpired as error:
        if process is not None:
            terminate_process_group(process, "Git process termination")
        raise WorktreeError(f"{context} failed or timed out") from error
    except BaseException:
        if process is not None:
            terminate_process_group(process, "Git process termination")
        raise
    finally:
        actions: list[Callable[[], None]] = []
        if selector is not None:
            actions.append(selector.close)
        if process is not None and process.stdout is not None:
            actions.append(process.stdout.close)
        run_cleanup_actions(actions, f"{context} process-output cleanup")


def parse_pr(pr: str) -> tuple[str, str, int]:
    if type(pr) is not str:
        raise WorktreeError("--pr must be a canonical GitHub.com pull URL")
    match = PR_RE.fullmatch(pr)
    if match is None:
        raise WorktreeError("--pr must be a canonical GitHub.com pull URL")
    owner = match.group("owner")
    repository = match.group("repository")
    number = int(match.group("number"))
    if (
        not leview.valid_github_owner(owner)
        or not leview.valid_github_repository(repository)
        or number > 2_147_483_647
    ):
        raise WorktreeError("--pr must be a canonical GitHub.com pull URL")
    return owner, repository, number


def exact_sha(value: Any, context: str) -> str:
    if type(value) is not str or SHA_RE.fullmatch(value) is None:
        raise WorktreeError(f"GitHub provider {context} must be a 40-character commit SHA")
    return value


def _fetch_provider_metadata_result(
    owner: str,
    repository: str,
    number: int,
    opener: Any,
) -> tuple[dict[str, Any] | None, str | None]:
    """Contain credential-bearing provider frames, including BaseException paths."""
    try:
        token_environment = {
            key: os.environ[key]
            for key in ("GH_TOKEN", "GITHUB_TOKEN")
            if key in os.environ
        }
        metadata = leview.fetch_github_pull_metadata(
            owner,
            repository,
            number,
            opener=opener,
            environment=token_environment,
        )
        return metadata, None
    except leview.LeviewError as error:
        message = str(error)
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None
        return None, message
    except BaseException as error:
        # KeyboardInterrupt/SystemExit must not export the provider traceback:
        # those frames can retain the narrow token mapping and request state.
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None
        return None, "GitHub provider verification was interrupted"


def _raise_provider_failure(message: str) -> None:
    raise WorktreeError(message) from None


def _provider_metadata_result(
    pr: str,
    owner: str,
    repository: str,
    number: int,
    opener: Any,
) -> tuple[dict[str, Any] | None, str | None]:
    """Contain full provider JSON and collapse every semantic failure."""
    metadata, failure = _fetch_provider_metadata_result(
        owner, repository, number, opener
    )
    if failure is not None or metadata is None:
        return None, failure or "GitHub provider verification transport failed"
    try:
        base = metadata["base"]
        head = metadata["head"]
        base_repository = base["repo"]
        observed_number = metadata["number"]
        html_url = metadata["html_url"]
        full_name = base_repository["full_name"]
        base_ref = base["ref"]
        base_sha = exact_sha(base["sha"], "base.sha")
        head_sha = exact_sha(head["sha"], "head.sha")
        changed_files = metadata["changed_files"]
        additions = metadata["additions"]
        deletions = metadata["deletions"]
        if (
            type(observed_number) is not int
            or isinstance(observed_number, bool)
            or observed_number != number
            or type(html_url) is not str
            or html_url != pr
            or type(full_name) is not str
            or full_name != f"{owner}/{repository}"
        ):
            raise WorktreeError(
                "GitHub provider response does not match the requested PR"
            )
        if (
            type(base_ref) is not str
            or not base_ref
            or len(base_ref.encode("utf-8")) > MAX_BRANCH_BYTES
            or any(
                character.isspace()
                or ord(character) < 0x20
                or ord(character) == 0x7F
                for character in base_ref
            )
        ):
            raise WorktreeError("GitHub provider base.ref is unsafe")
        for value, label in (
            (changed_files, "changed_files"),
            (additions, "additions"),
            (deletions, "deletions"),
        ):
            if type(value) is not int or isinstance(value, bool) or value < 0:
                raise WorktreeError(
                    f"GitHub provider {label} must be a nonnegative integer"
                )
        return {
            "base_ref": base_ref,
            "base_sha": base_sha,
            "head_sha": head_sha,
            "changed_files": changed_files,
            "additions": additions,
            "deletions": deletions,
        }, None
    except (KeyError, TypeError) as error:
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None
        return None, "GitHub provider response is missing required PR metadata"
    except WorktreeError as error:
        message = str(error)
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None
        return None, message
    except BaseException as error:
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None
        return None, "GitHub provider verification was interrupted"


def provider_metadata(
    pr: str, owner: str, repository: str, number: int
) -> dict[str, Any]:
    # Bypass inherited proxy and CA override variables.  Authentication is the
    # only inherited provider input and is passed as a narrow mapping to the
    # bounded Leview client; it is never retained in state or diagnostics.
    try:
        opener = leview.github_provider_opener()
    except (leview.LeviewError, OSError, ssl.SSLError):
        raise WorktreeError("GitHub provider verification transport failed") from None
    result, failure = _provider_metadata_result(
        pr, owner, repository, number, opener
    )
    if failure is not None or result is None:
        _raise_provider_failure(
            failure or "GitHub provider verification transport failed"
        )
    return result


def run_coordinates(root: BoundDirectory, slug: str, pr: str) -> tuple[str, str, Path, Path]:
    material = b"\0".join(
        (
            f"v{STATE_VERSION}".encode("ascii"),
            os.fsencode(root.path),
            str(root.inode[0]).encode("ascii"),
            str(root.inode[1]).encode("ascii"),
            slug.encode("ascii"),
            pr.encode("ascii"),
        )
    )
    run_id = hashlib.sha256(material).hexdigest()[:RUN_ID_HEX_LENGTH]
    base_name = f"{RUN_BASE_PREFIX}-{os.geteuid()}"
    run_name = f"run-{slug}-{run_id}"
    base_path = Path("/tmp") / base_name
    return run_id, run_name, base_path, base_path / run_name


def ensure_run_base(base_path: Path) -> BoundDirectory:
    tmp = open_bound_directory(Path("/tmp"), "temporary directory")
    descriptor: int | None = None
    result: BoundDirectory | None = None
    try:
        try:
            descriptor = os.open(base_path.name, directory_flags(), dir_fd=tmp.descriptor)
        except FileNotFoundError:
            os.mkdir(base_path.name, mode=0o700, dir_fd=tmp.descriptor)
            descriptor = os.open(base_path.name, directory_flags(), dir_fd=tmp.descriptor)
            os.fchmod(descriptor, 0o700)
        metadata = os.fstat(descriptor)
        if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != 0o700:
            raise WorktreeError("Leview temporary run base has unsafe ownership or mode")
        bindings = [*tmp.bindings, (tmp.descriptor, base_path.name, identity(metadata))]
        tmp.bindings = []
        result = BoundDirectory(base_path, descriptor, bindings)
        descriptor = None
        tmp.descriptor = -1
        result.verify("Leview temporary run base")
        return result
    except BaseException:
        actions: list[Callable[[], None]] = []
        if descriptor is not None:
            actions.append(lambda: os.close(descriptor))
        if result is not None:
            actions.append(result.close)
        else:
            actions.append(tmp.close)
        run_cleanup_actions(actions, "temporary run-base acquisition cleanup")
        raise


def create_run_layout(
    base: BoundDirectory, run_name: str
) -> tuple[int, dict[str, tuple[int, tuple[int, int]]]]:
    run_fd, _run_identity = mkdir_at(base.descriptor, run_name, 0o700, "Leview PR run")
    children: dict[str, tuple[int, tuple[int, int]]] = {}
    try:
        for name in ("bare.git", "home", "hooks"):
            child_fd, child_identity = mkdir_at(
                run_fd, name, 0o700, f"Leview PR run {name}"
            )
            try:
                children[name] = (child_fd, child_identity)
            except BaseException:
                close_descriptors(
                    [child_fd], f"Leview PR run {name} handoff cleanup"
                )
                raise
        return run_fd, children
    except BaseException:
        run_cleanup_actions(
            (
                lambda: close_descriptors(
                    (descriptor for descriptor, _identity in children.values()),
                    "partial run child cleanup",
                ),
                lambda: remove_tree_contents(run_fd),
                lambda: os.close(run_fd),
                lambda: os.rmdir(run_name, dir_fd=base.descriptor),
            ),
            "partial run-layout cleanup",
        )
        raise


def validate_ref_output(output: bytes, context: str) -> str:
    if len(output) != 41 or not output.endswith(b"\n"):
        raise WorktreeError(f"{context} did not resolve to one exact commit")
    try:
        value = output[:-1].decode("ascii")
    except UnicodeDecodeError:
        raise WorktreeError(f"{context} did not resolve to one exact commit") from None
    if SHA_RE.fullmatch(value) is None:
        raise WorktreeError(f"{context} did not resolve to one exact commit")
    return value


def descriptor_directory_path(descriptor: int) -> str:
    path = f"/proc/self/fd/{descriptor}"
    if not Path("/proc/self/fd").is_dir():
        raise WorktreeError("Linux descriptor paths are unavailable")
    return path


@dataclass
class RetainedPackPair:
    stem: str
    pack_descriptor: int
    index_descriptor: int
    pack_state: tuple[int, int, int, int, int, int]
    index_state: tuple[int, int, int, int, int, int]

    def verify(self, directory_descriptor: int, context: str) -> None:
        for suffix, descriptor, expected_state in (
            (".pack", self.pack_descriptor, self.pack_state),
            (".idx", self.index_descriptor, self.index_state),
        ):
            try:
                descriptor_state = file_state(os.fstat(descriptor))
                named = os.stat(
                    self.stem + suffix,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                raise WorktreeError(f"{context} retained pack pair changed") from error
            if (
                descriptor_state != expected_state
                or file_state(named) != expected_state
                or not stat.S_ISREG(named.st_mode)
            ):
                raise WorktreeError(f"{context} retained pack pair changed")

    def close(self) -> None:
        descriptors = (self.pack_descriptor, self.index_descriptor)
        self.pack_descriptor = -1
        self.index_descriptor = -1
        close_descriptors(descriptors, "retained pack-pair cleanup")


def retain_pack_pairs(
    pack_directory_descriptor: int,
) -> list[RetainedPackPair]:
    try:
        names: list[str] = []
        with os.scandir(pack_directory_descriptor) as entries:
            for entry in entries:
                if len(names) >= 128:
                    raise WorktreeError("isolated object pack set is unexpectedly large")
                names.append(entry.name)
    except OSError as error:
        raise WorktreeError("unable to enumerate the isolated object packs") from error
    suffixes: dict[str, set[str]] = {}
    for name in names:
        if name.endswith(".pack"):
            stem, suffix = name[:-5], ".pack"
        elif name.endswith(".idx"):
            stem, suffix = name[:-4], ".idx"
        else:
            raise WorktreeError("isolated object pack directory contains an unexpected entry")
        try:
            metadata = os.stat(
                name, dir_fd=pack_directory_descriptor, follow_symlinks=False
            )
        except OSError as error:
            raise WorktreeError("isolated object pack directory changed") from error
        if PACK_STEM_RE.fullmatch(stem) is None or not stat.S_ISREG(metadata.st_mode):
            raise WorktreeError("isolated object pack directory contains an unsafe entry")
        suffixes.setdefault(stem, set()).add(suffix)
    if not suffixes or any(value != {".pack", ".idx"} for value in suffixes.values()):
        raise WorktreeError("isolated object packs are incomplete")
    retained: list[RetainedPackPair] = []
    try:
        for stem in sorted(suffixes):
            pack_descriptor: int | None = None
            index_descriptor: int | None = None
            try:
                pack_descriptor = os.open(
                    f"{stem}.pack",
                    regular_read_flags(),
                    dir_fd=pack_directory_descriptor,
                )
                pack_metadata = os.fstat(pack_descriptor)
                index_descriptor = os.open(
                    f"{stem}.idx",
                    regular_read_flags(),
                    dir_fd=pack_directory_descriptor,
                )
                index_metadata = os.fstat(index_descriptor)
                for metadata in (pack_metadata, index_metadata):
                    if (
                        not stat.S_ISREG(metadata.st_mode)
                        or metadata.st_nlink != 1
                        or metadata.st_uid != os.geteuid()
                        or writable_by_group_or_other(metadata)
                        or metadata.st_size > MAX_IMPORTED_PACK_BYTES
                    ):
                        raise WorktreeError(
                            "isolated object pack has unsafe ownership, type, or size"
                        )
                pair = RetainedPackPair(
                    stem=stem,
                    pack_descriptor=pack_descriptor,
                    index_descriptor=index_descriptor,
                    pack_state=file_state(pack_metadata),
                    index_state=file_state(index_metadata),
                )
                pair.verify(pack_directory_descriptor, "initial")
                retained.append(pair)
                pack_descriptor = None
                index_descriptor = None
            finally:
                close_descriptors(
                    (
                        descriptor
                        for descriptor in (pack_descriptor, index_descriptor)
                        if descriptor is not None
                    ),
                    "partial retained pack-pair cleanup",
                )
        return retained
    except BaseException:
        run_cleanup_actions(
            (pair.close for pair in retained), "retained pack-set cleanup"
        )
        raise


def stream_digest(descriptor: int, *, maximum: int) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    os.lseek(descriptor, 0, os.SEEK_SET)
    while True:
        # Read one byte beyond the ceiling only to prove oversize input; never
        # consume an unbounded trailing chunk after the expected length.
        allowance = maximum - size
        chunk = os.read(descriptor, min(1024 * 1024, allowance + 1))
        if not chunk:
            break
        size += len(chunk)
        if size > maximum:
            raise WorktreeError("an imported Git object pack exceeds the safety limit")
        digest.update(chunk)
    return digest.hexdigest(), size


def copy_or_match_regular(
    source_descriptor: int,
    destination_parent: int,
    destination_name: str,
) -> dict[str, Any]:
    source = os.dup(source_descriptor)
    destination: int | None = None
    temporary: int | None = None
    temporary_name: str | None = None
    temporary_identity: tuple[int, int] | None = None
    created = False
    try:
        source_before = os.fstat(source)
        if (
            not stat.S_ISREG(source_before.st_mode)
            or source_before.st_nlink != 1
            or source_before.st_uid != os.geteuid()
            or writable_by_group_or_other(source_before)
        ):
            raise WorktreeError("isolated object pack has unsafe ownership or type")
        source_digest, source_size = stream_digest(source, maximum=MAX_IMPORTED_PACK_BYTES)
        if file_state(source_before) != file_state(os.fstat(source)):
            raise WorktreeError("isolated object pack changed while it was read")
        try:
            destination = os.open(
                destination_name, regular_read_flags(), dir_fd=destination_parent
            )
        except FileNotFoundError:
            temporary_name = (
                f".leview-import-{os.getpid()}-{secrets.token_hex(12)}.tmp"
            )
            temporary = os.open(
                temporary_name,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW
                | getattr(os, "O_CLOEXEC", 0),
                0o400,
                dir_fd=destination_parent,
            )
            os.fchmod(temporary, 0o444)
            temporary_identity = identity(os.fstat(temporary))
            os.lseek(source, 0, os.SEEK_SET)
            copied = 0
            while True:
                chunk = os.read(source, 1024 * 1024)
                if not chunk:
                    break
                view = memoryview(chunk)
                while view:
                    written = os.write(temporary, view)
                    view = view[written:]
                copied += len(chunk)
            if copied != source_size:
                raise WorktreeError("isolated object pack copy was incomplete")
            os.fsync(temporary)
            temporary_to_close = temporary
            temporary = None
            close_descriptors(
                [temporary_to_close], "object-pack temporary publication cleanup"
            )
            try:
                leview.rename_noreplace_at(
                    destination_parent, temporary_name, destination_name
                )
                created = True
                temporary_name = None
                os.fsync(destination_parent)
            except FileExistsError:
                # A concurrent exact byte-identical publication is acceptable;
                # any other collision fails during the comparison below.
                pass
            except leview.LeviewError as error:
                raise WorktreeError(str(error)) from None
            destination = os.open(
                destination_name, regular_read_flags(), dir_fd=destination_parent
            )
        destination_before = os.fstat(destination)
        if (
            not stat.S_ISREG(destination_before.st_mode)
            or destination_before.st_nlink != 1
            or destination_before.st_uid != os.geteuid()
            or writable_by_group_or_other(destination_before)
        ):
            raise WorktreeError("source object pack destination is not a regular owned file")
        destination_digest, destination_size = stream_digest(
            destination, maximum=MAX_IMPORTED_PACK_BYTES
        )
        destination_after = os.fstat(destination)
        if (
            file_state(destination_before) != file_state(destination_after)
            or destination_digest != source_digest
            or destination_size != source_size
        ):
            raise WorktreeError("an existing source object pack does not match verified bytes")
        return {
            "name": destination_name,
            "created": created,
            "identity": list(identity(destination_after)),
            "state": list(file_state(destination_after)),
            "sha256": destination_digest,
        }
    finally:
        actions: list[Callable[[], None]] = [lambda: os.close(source)]
        if temporary is not None:
            actions.append(lambda: os.close(temporary))
        if temporary_name is not None and temporary_identity is not None:
            def remove_temporary() -> None:
                current = os.stat(
                    temporary_name,
                    dir_fd=destination_parent,
                    follow_symlinks=False,
                )
                if identity(current) == temporary_identity:
                    os.unlink(temporary_name, dir_fd=destination_parent)
            actions.append(remove_temporary)
        if destination is not None:
            actions.append(lambda: os.close(destination))
        run_cleanup_actions(actions, "object-pack copy cleanup")


def create_keep(
    pack_parent: int, stem: str, run_id: str, pack_digest: str
) -> dict[str, Any]:
    name = f"{stem}.keep"
    content = f"leview-github-pr-v1 {run_id} {pack_digest}\n".encode("ascii")
    temporary_name = f".leview-keep-{os.getpid()}-{secrets.token_hex(12)}.tmp"
    descriptor: int | None = None
    temporary_identity: tuple[int, int] | None = None
    published = False
    try:
        descriptor = os.open(
            temporary_name,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=pack_parent,
        )
        os.fchmod(descriptor, 0o600)
        temporary_identity = identity(os.fstat(descriptor))
        view = memoryview(content)
        while view:
            written = os.write(descriptor, view)
            view = view[written:]
        os.fsync(descriptor)
        descriptor_to_close = descriptor
        descriptor = None
        close_descriptors(
            [descriptor_to_close], "owned .keep temporary publication cleanup"
        )
        try:
            leview.rename_noreplace_at(pack_parent, temporary_name, name)
        except FileExistsError as error:
            raise WorktreeError(
                "a fetched pack already has a .keep file not owned by this run"
            ) from error
        except leview.LeviewError as error:
            raise WorktreeError(str(error)) from None
        published = True
        temporary_name = ""
        os.fsync(pack_parent)
        payload, state = read_regular_at(
            pack_parent,
            name,
            "new owned object-pack .keep",
            maximum=4096,
            required_mode=0o600,
        )
        if payload != content:
            raise WorktreeError("new owned object-pack .keep changed during publication")
        return {
            "name": name,
            "identity": list(state[:2]),
            "state": list(state),
            "sha256": hashlib.sha256(content).hexdigest(),
            "content": content.decode("ascii"),
        }
    finally:
        actions: list[Callable[[], None]] = []
        if descriptor is not None:
            actions.append(lambda: os.close(descriptor))
        if published and sys.exc_info()[1] is not None and temporary_identity is not None:
            def remove_published_keep() -> None:
                current = os.stat(name, dir_fd=pack_parent, follow_symlinks=False)
                if identity(current) == temporary_identity:
                    os.unlink(name, dir_fd=pack_parent)
            actions.append(remove_published_keep)
        if temporary_name and temporary_identity is not None:
            def remove_temporary_keep() -> None:
                current = os.stat(
                    temporary_name, dir_fd=pack_parent, follow_symlinks=False
                )
                if identity(current) == temporary_identity:
                    os.unlink(temporary_name, dir_fd=pack_parent)
            actions.append(remove_temporary_keep)
        run_cleanup_actions(actions, "owned .keep publication cleanup")


def capture_small_file_record(
    parent: int,
    name: str,
    context: str,
    *,
    maximum: int = 4096,
) -> dict[str, Any]:
    payload, state = read_regular_at(parent, name, context, maximum=maximum)
    return {
        "name": name,
        "identity": list(state[:2]),
        "state": list(state),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "content": payload.decode("utf-8"),
    }


def verify_recorded_file(parent: int, record: Mapping[str, Any], context: str) -> None:
    name = record["name"]
    try:
        descriptor = os.open(name, regular_read_flags(), dir_fd=parent)
    except OSError as error:
        raise WorktreeError(f"unable to read {context}") from error
    try:
        before = os.fstat(descriptor)
        expected_state = tuple(record["state"])
        expected_size = expected_state[3]
        maximum = 4096 if "content" in record else expected_size
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or writable_by_group_or_other(before)
            or (name.endswith(".keep") and stat.S_IMODE(before.st_mode) != 0o600)
            or tuple(record["identity"]) != identity(before)
            or file_state(before) != expected_state
            or expected_size > maximum
            or maximum > MAX_IMPORTED_PACK_BYTES
        ):
            raise WorktreeError(f"{context} type, ownership, or mode changed")
        digest, observed_size = stream_digest(descriptor, maximum=maximum)
        after = os.fstat(descriptor)
        observed_state = file_state(after)
        if (
            expected_state != observed_state
            or tuple(record["identity"]) != identity(after)
            or observed_size != after.st_size
            or digest != record["sha256"]
        ):
            raise WorktreeError(f"{context} changed")
        if name.endswith(".keep"):
            os.lseek(descriptor, 0, os.SEEK_SET)
            payload = os.read(descriptor, 4097)
            if len(payload) > 4096 or payload.decode("ascii") != record["content"]:
                raise WorktreeError(f"{context} changed")
        elif "content" in record:
            expected_content = record["content"]
            if type(expected_content) is not str:
                raise WorktreeError(f"{context} record is malformed")
            os.lseek(descriptor, 0, os.SEEK_SET)
            payload = os.read(descriptor, 4097)
            if (
                len(payload) > 4096
                or payload.decode("utf-8") != expected_content
            ):
                raise WorktreeError(f"{context} changed")
    finally:
        close_descriptors([descriptor], f"{context} verification cleanup")


def remove_exact_keep(parent: int, record: Mapping[str, Any]) -> None:
    verify_recorded_file(parent, record, "owned object-pack .keep file")
    try:
        current = os.stat(record["name"], dir_fd=parent, follow_symlinks=False)
        if identity(current) != tuple(record["identity"]):
            raise WorktreeError("owned object-pack .keep identity changed")
        os.unlink(record["name"], dir_fd=parent)
        os.fsync(parent)
    except OSError as error:
        raise WorktreeError("unable to remove the exact owned object-pack .keep file") from error


def manifest_tree(directory_descriptor: int) -> dict[str, list[Any]]:
    result: dict[str, list[Any]] = {}
    total_entries = 0

    def walk(descriptor: int, parent: str, depth: int) -> None:
        nonlocal total_entries
        if depth > 32:
            raise WorktreeError("isolated Git metadata tree is unexpectedly deep")
        try:
            with os.scandir(descriptor) as entries:
                names: list[str] = []
                for entry in entries:
                    if total_entries >= BARE_MANIFEST_MAX_ENTRIES:
                        raise WorktreeError("isolated Git metadata tree is unexpectedly large")
                    total_entries += 1
                    names.append(entry.name)
        except OSError as error:
            raise WorktreeError("unable to snapshot isolated Git metadata") from error
        for name in sorted(names):
            relative = f"{parent}/{name}" if parent else name
            try:
                metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            except OSError as error:
                raise WorktreeError("isolated Git metadata changed during snapshot") from error
            if stat.S_ISLNK(metadata.st_mode):
                raise WorktreeError("isolated Git metadata contains a symlink")
            if stat.S_ISDIR(metadata.st_mode):
                kind = "directory"
            elif stat.S_ISREG(metadata.st_mode):
                kind = "file"
            else:
                raise WorktreeError("isolated Git metadata contains a special entry")
            result[relative] = [kind, *file_state(metadata)]
            if kind == "directory":
                child = os.open(name, directory_flags(), dir_fd=descriptor)
                try:
                    if identity(os.fstat(child)) != identity(metadata):
                        raise WorktreeError(
                            "isolated Git metadata changed during snapshot"
                        )
                    walk(child, relative, depth + 1)
                    if file_state(os.fstat(child)) != file_state(metadata):
                        raise WorktreeError(
                            "isolated Git metadata changed during snapshot"
                        )
                finally:
                    close_descriptors([child], "manifest child-descriptor cleanup")

    initial = file_state(os.fstat(directory_descriptor))
    walk(directory_descriptor, "", 1)
    if file_state(os.fstat(directory_descriptor)) != initial:
        raise WorktreeError("isolated Git metadata changed during snapshot")
    return result


def verify_manifest(
    directory_descriptor: int, expected: Mapping[str, Any], context: str
) -> None:
    if manifest_tree(directory_descriptor) != expected:
        raise WorktreeError(f"{context} changed outside this helper")


def parse_worktree_layout_preflight(output: bytes) -> int:
    """Validate raw leaf ``ls-tree`` output and count its materialized layout."""
    if len(output) > WORKTREE_PREFLIGHT_MAX_BYTES:
        raise WorktreeError("worktree layout preflight output exceeds its safety limit")
    leaf = object()
    paths: dict[bytes, Any] = {}
    count = 1
    index = 0
    while index < len(output):
        kind_end = output.find(b"\0", index)
        if kind_end < 0:
            raise WorktreeError("worktree layout preflight output is malformed")
        path_end = output.find(b"\0", kind_end + 1)
        if path_end < 0:
            raise WorktreeError("worktree layout preflight output is malformed")
        kind = output[index:kind_end]
        path = output[kind_end + 1:path_end]
        index = path_end + 1
        if kind not in {b"blob", b"commit"} or not path or path.startswith(b"/"):
            raise WorktreeError("worktree layout preflight output is malformed")
        parent_depth = path.count(b"/")
        realized_directory_depth = parent_depth + (kind == b"commit")
        if realized_directory_depth > WORKTREE_LAYOUT_MAX_DEPTH:
            raise WorktreeError("isolated worktree layout is unexpectedly deep")
        components = path.split(b"/")
        if any(
            component in {b"", b".", b"..", b".git"}
            for component in components
        ):
            raise WorktreeError("worktree layout preflight output is malformed")
        node = paths
        for component in components[:-1]:
            child = node.get(component)
            if child is leaf:
                raise WorktreeError("worktree layout preflight contains conflicting paths")
            if child is None:
                child = {}
                node[component] = child
                count += 1
                if count > WORKTREE_LAYOUT_MAX_ENTRIES:
                    raise WorktreeError("isolated worktree layout is unexpectedly large")
            node = child
        final = components[-1]
        existing = node.get(final)
        if existing is leaf:
            raise WorktreeError("worktree layout preflight contains a duplicate path")
        if existing is not None:
            raise WorktreeError("worktree layout preflight contains conflicting paths")
        node[final] = leaf
        count += 1
        if count > WORKTREE_LAYOUT_MAX_ENTRIES:
            raise WorktreeError("isolated worktree layout is unexpectedly large")
    return count


def worktree_layout_snapshot(directory_descriptor: int) -> dict[str, Any]:
    """Snapshot a bounded worktree layout through descriptor-relative traversal."""
    digest = hashlib.sha256()
    digest.update(b"leview-worktree-layout-v1\0")
    total_entries = 0

    def frame(value: bytes) -> None:
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)

    def record(
        relative: bytes,
        kind: bytes,
        directory_identity: tuple[int, int] | None = None,
    ) -> None:
        frame(relative)
        frame(kind)
        if directory_identity is None:
            frame(b"")
            frame(b"")
        else:
            frame(str(directory_identity[0]).encode("ascii"))
            frame(str(directory_identity[1]).encode("ascii"))

    root_metadata = os.fstat(directory_descriptor)
    root_identity = identity(root_metadata)
    record(b"", b"directory", root_identity)

    def walk(descriptor: int, parent: bytes, depth: int) -> None:
        nonlocal total_entries
        if depth > WORKTREE_LAYOUT_MAX_DEPTH:
            raise WorktreeError("isolated worktree layout is unexpectedly deep")
        try:
            names: list[tuple[bytes, str]] = []
            with os.scandir(descriptor) as entries:
                for entry in entries:
                    if total_entries >= WORKTREE_LAYOUT_MAX_ENTRIES:
                        raise WorktreeError(
                            "isolated worktree layout is unexpectedly large"
                        )
                    total_entries += 1
                    names.append((os.fsencode(entry.name), entry.name))
        except OSError as error:
            raise WorktreeError("unable to snapshot isolated worktree layout") from error

        for raw_name, name in sorted(names, key=lambda item: item[0]):
            relative = raw_name if not parent else parent + b"/" + raw_name
            try:
                metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            except OSError as error:
                raise WorktreeError(
                    "isolated worktree layout changed during snapshot"
                ) from error
            if raw_name == b".git":
                if parent or not stat.S_ISREG(metadata.st_mode):
                    raise WorktreeError(
                        "isolated worktree layout contains a nested or unsafe .git entry"
                    )
            if stat.S_ISDIR(metadata.st_mode):
                kind = b"directory"
                directory_identity = identity(metadata)
            elif stat.S_ISREG(metadata.st_mode):
                kind = b"file"
                directory_identity = None
            elif stat.S_ISLNK(metadata.st_mode):
                kind = b"symlink"
                directory_identity = None
            else:
                raise WorktreeError(
                    "isolated worktree layout contains a special filesystem entry"
                )
            record(relative, kind, directory_identity)
            if kind == b"directory":
                try:
                    child = os.open(name, directory_flags(), dir_fd=descriptor)
                except OSError as error:
                    raise WorktreeError(
                        "isolated worktree layout changed during snapshot"
                    ) from error
                try:
                    opened = os.fstat(child)
                    if file_state(opened) != file_state(metadata):
                        raise WorktreeError(
                            "isolated worktree layout changed during snapshot"
                        )
                    walk(child, relative, depth + 1)
                    after = os.fstat(child)
                    rebound = os.stat(
                        name, dir_fd=descriptor, follow_symlinks=False
                    )
                    if (
                        file_state(after) != file_state(metadata)
                        or file_state(rebound) != file_state(metadata)
                    ):
                        raise WorktreeError(
                            "isolated worktree layout changed during snapshot"
                        )
                except OSError as error:
                    raise WorktreeError(
                        "isolated worktree layout changed during snapshot"
                    ) from error
                finally:
                    close_descriptors(
                        [child], "worktree-layout child-descriptor cleanup"
                    )
            else:
                try:
                    after = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
                except OSError as error:
                    raise WorktreeError(
                        "isolated worktree layout changed during snapshot"
                    ) from error
                if file_state(after) != file_state(metadata):
                    raise WorktreeError(
                        "isolated worktree layout changed during snapshot"
                    )

    walk(directory_descriptor, b"", 0)
    if file_state(os.fstat(directory_descriptor)) != file_state(root_metadata):
        raise WorktreeError("isolated worktree layout changed during snapshot")
    return {
        "count": total_entries,
        "sha256": digest.hexdigest(),
        "root_identity": list(root_identity),
    }


def verify_worktree_layout(
    directory_descriptor: int, expected: Mapping[str, Any]
) -> None:
    if worktree_layout_snapshot(directory_descriptor) != expected:
        raise WorktreeError("isolated worktree layout changed after preparation")


def canonical_json(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def write_state(run_fd: int, state: Mapping[str, Any]) -> None:
    payload = canonical_json(state)
    if len(payload) > STATE_MAX_BYTES:
        raise WorktreeError("operational state exceeds the safety limit")
    try:
        descriptor = os.open(
            STATE_NAME,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=run_fd,
        )
    except FileExistsError as error:
        raise WorktreeError("operational state already exists") from error
    try:
        os.fchmod(descriptor, 0o600)
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            view = view[written:]
        os.fsync(descriptor)
    finally:
        close_descriptors([descriptor], "operational-state publication cleanup")
    os.fsync(run_fd)


def cleanup_ledger_name(run_name: str) -> str:
    if re.fullmatch(r"run-[a-z0-9][a-z0-9-]{0,63}-[0-9a-f]{20}", run_name) is None:
        raise WorktreeError("cleanup ledger run name is malformed")
    return f"{CLEANUP_LEDGER_PREFIX}{run_name}.json"


def cleanup_ledger_value(state: Mapping[str, Any]) -> dict[str, Any]:
    state_payload = canonical_json(state)
    return {
        "version": CLEANUP_LEDGER_VERSION,
        "kind": "leview-github-pr-cleanup",
        "state_sha256": hashlib.sha256(state_payload).hexdigest(),
        "state": state,
    }


def write_cleanup_ledger(
    base_descriptor: int, state: Mapping[str, Any]
) -> str:
    name = cleanup_ledger_name(state["run_name"])
    payload = canonical_json(cleanup_ledger_value(state))
    if len(payload) > LEDGER_MAX_BYTES:
        raise WorktreeError("cleanup ledger exceeds the safety limit")
    temporary_name = (
        f".{name}.{os.getpid()}-{secrets.token_hex(12)}.tmp"
    )
    descriptor: int | None = None
    temporary_identity: tuple[int, int] | None = None
    try:
        descriptor = os.open(
            temporary_name,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=base_descriptor,
        )
        temporary_identity = identity(os.fstat(descriptor))
        os.fchmod(descriptor, 0o600)
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            view = view[written:]
        os.fsync(descriptor)
        descriptor_to_close = descriptor
        descriptor = None
        close_descriptors(
            [descriptor_to_close], "cleanup-ledger temporary publication cleanup"
        )
        try:
            leview.rename_noreplace_at(
                base_descriptor, temporary_name, name
            )
        except FileExistsError as error:
            raise WorktreeError("cleanup ledger already exists") from error
        except leview.LeviewError as error:
            raise WorktreeError(str(error)) from None
        temporary_name = ""
        os.fsync(base_descriptor)
        return name
    finally:
        actions: list[Callable[[], None]] = []
        if descriptor is not None:
            actions.append(lambda: os.close(descriptor))
        if temporary_name and temporary_identity is not None:
            def remove_temporary_ledger() -> None:
                current = os.stat(
                    temporary_name,
                    dir_fd=base_descriptor,
                    follow_symlinks=False,
                )
                if identity(current) == temporary_identity:
                    os.unlink(temporary_name, dir_fd=base_descriptor)
            actions.append(remove_temporary_ledger)
        run_cleanup_actions(actions, "cleanup-ledger publication cleanup")


def read_cleanup_ledger(
    base_descriptor: int,
    worktree_path: Path,
    run_path: Path,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    name = cleanup_ledger_name(run_path.name)
    try:
        os.stat(name, dir_fd=base_descriptor, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise WorktreeError("unable to inspect cleanup ledger") from error
    payload, observed_state = read_regular_at(
        base_descriptor,
        name,
        "cleanup ledger",
        maximum=LEDGER_MAX_BYTES,
        required_mode=0o600,
    )
    try:
        value = json.loads(
            payload.decode("utf-8"), object_pairs_hook=unique_json_object
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise WorktreeError("cleanup ledger is not valid bounded JSON") from None
    if (
        type(value) is not dict
        or set(value) != {"version", "kind", "state_sha256", "state"}
        or value["version"] != CLEANUP_LEDGER_VERSION
        or value["kind"] != "leview-github-pr-cleanup"
        or type(value["state_sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", value["state_sha256"]) is None
    ):
        raise WorktreeError("cleanup ledger schema is malformed")
    state = validate_state(value["state"], worktree_path, run_path)
    if hashlib.sha256(canonical_json(state)).hexdigest() != value["state_sha256"]:
        raise WorktreeError("cleanup ledger state digest is invalid")
    try:
        named = os.stat(name, dir_fd=base_descriptor, follow_symlinks=False)
    except OSError as error:
        raise WorktreeError("cleanup ledger path binding changed") from error
    if file_state(named) != observed_state:
        raise WorktreeError("cleanup ledger path binding changed")
    record = {
        "name": name,
        "identity": list(observed_state[:2]),
        "state": list(observed_state),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    return state, record


def unlink_cleanup_ledger(
    base_descriptor: int, record: Mapping[str, Any]
) -> None:
    payload, observed_state = read_regular_at(
        base_descriptor,
        record["name"],
        "cleanup ledger",
        maximum=LEDGER_MAX_BYTES,
        required_mode=0o600,
    )
    if (
        list(observed_state) != record["state"]
        or list(observed_state[:2]) != record["identity"]
        or hashlib.sha256(payload).hexdigest() != record["sha256"]
    ):
        raise WorktreeError("cleanup ledger changed")
    try:
        named = os.stat(
            record["name"], dir_fd=base_descriptor, follow_symlinks=False
        )
        if identity(named) != tuple(record["identity"]):
            raise WorktreeError("cleanup ledger identity changed")
        os.unlink(record["name"], dir_fd=base_descriptor)
        os.fsync(base_descriptor)
    except OSError as error:
        raise WorktreeError("unable to remove exact cleanup ledger") from error


def unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WorktreeError("operational state contains duplicate keys")
        result[key] = value
    return result


STATE_KEYS = {
    "version",
    "phase",
    "root",
    "root_identity",
    "slug",
    "pr",
    "owner",
    "repository",
    "number",
    "run_id",
    "run_name",
    "run_path",
    "run_identity",
    "worktree_path",
    "worktree_identity",
    "worktree_git_file",
    "worktree_admin_parent_identity",
    "worktree_git_directory_identity",
    "bare_identity",
    "home_identity",
    "hooks_identity",
    "git_entry_kind",
    "git_entry_state",
    "config_state",
    "git_directory",
    "git_directory_identity",
    "common_directory",
    "common_directory_identity",
    "objects_path",
    "objects_identity",
    "pack_path",
    "pack_identity",
    "remote_url",
    "base_source_ref",
    "head_source_ref",
    "namespace",
    "base_ref",
    "head_ref",
    "base_tip_sha",
    "head_sha",
    "merge_base",
    "changed_files",
    "additions",
    "deletions",
    "initial_status",
    "worktree_layout",
    "packs",
    "bare_manifest",
}


def exact_int_pair(value: Any, context: str) -> list[int]:
    if (
        type(value) is not list
        or len(value) != 2
        or any(type(item) is not int or item < 0 for item in value)
    ):
        raise WorktreeError(f"operational state {context} is malformed")
    return value


def validate_state(value: Any, worktree_path: Path, run_path: Path) -> dict[str, Any]:
    if type(value) is not dict or set(value) != STATE_KEYS:
        raise WorktreeError("operational state schema is malformed")
    state = value
    if state["version"] != STATE_VERSION or state["phase"] != "prepared":
        raise WorktreeError("operational state is not an active prepared run")
    for key in (
        "root",
        "slug",
        "pr",
        "owner",
        "repository",
        "run_id",
        "run_name",
        "run_path",
        "worktree_path",
        "git_entry_kind",
        "git_directory",
        "common_directory",
        "objects_path",
        "pack_path",
        "remote_url",
        "base_source_ref",
        "head_source_ref",
        "namespace",
        "base_ref",
        "head_ref",
        "base_tip_sha",
        "head_sha",
        "merge_base",
        "initial_status",
    ):
        if type(state[key]) is not str:
            raise WorktreeError(f"operational state {key} is malformed")
    if state["run_path"] != str(run_path) or state["worktree_path"] != str(worktree_path):
        raise WorktreeError("worktree path does not match operational state")
    root = exact_canonical_absolute(state["root"], "operational state repository root")
    owner, repository, number = parse_pr(state["pr"])
    if (
        state["owner"] != owner
        or state["repository"] != repository
        or state["number"] != number
        or SLUG_RE.fullmatch(state["slug"]) is None
        or not re.fullmatch(r"[0-9a-f]{20}", state["run_id"])
    ):
        raise WorktreeError("operational state PR coordinates are malformed")
    # The temporary binding used only for derivation must be closed explicitly.
    derivation_root = open_bound_directory(root, "operational state repository root")
    try:
        expected_run_id, expected_run_name, expected_base, expected_run = run_coordinates(
            derivation_root, state["slug"], state["pr"]
        )
    finally:
        derivation_root.close()
    if (
        state["run_id"] != expected_run_id
        or state["run_name"] != expected_run_name
        or run_path != expected_run
        or run_path.parent != expected_base
    ):
        raise WorktreeError("operational state run coordinates are inconsistent")
    expected_namespace = f"refs/leview/{state['slug']}/gpr-{state['run_id']}/"
    expected_remote = f"https://github.com/{owner}/{repository}.git"
    if (
        state["remote_url"] != expected_remote
        or state["head_source_ref"] != f"refs/pull/{number}/head"
        or not state["base_source_ref"].startswith("refs/heads/")
        or state["namespace"] != expected_namespace
        or state["base_ref"] != expected_namespace + "base"
        or state["head_ref"] != expected_namespace + "head"
    ):
        raise WorktreeError("operational state Git coordinates are inconsistent")
    for key in (
        "root_identity",
        "run_identity",
        "worktree_identity",
        "worktree_admin_parent_identity",
        "worktree_git_directory_identity",
        "bare_identity",
        "home_identity",
        "hooks_identity",
        "git_directory_identity",
        "common_directory_identity",
        "objects_identity",
        "pack_identity",
    ):
        exact_int_pair(state[key], key)
    if (
        state["git_entry_kind"] not in {"directory", "file"}
        or type(state["git_entry_state"]) is not list
        or len(state["git_entry_state"]) != 6
        or any(type(item) is not int or item < 0 for item in state["git_entry_state"])
        or type(state["config_state"]) is not list
        or len(state["config_state"]) != 6
        or any(type(item) is not int or item < 0 for item in state["config_state"])
    ):
        raise WorktreeError("operational state source Git entry is malformed")
    worktree_git_file = state["worktree_git_file"]
    if (
        type(worktree_git_file) is not dict
        or set(worktree_git_file)
        != {"name", "identity", "state", "sha256", "content"}
        or worktree_git_file["name"] != ".git"
        or type(worktree_git_file["state"]) is not list
        or len(worktree_git_file["state"]) != 6
        or any(
            type(item) is not int or item < 0
            for item in worktree_git_file["state"]
        )
        or type(worktree_git_file["sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", worktree_git_file["sha256"]) is None
        or type(worktree_git_file["content"]) is not str
        or worktree_git_file["content"]
        != f"gitdir: {run_path}/bare.git/worktrees/worktree\n"
    ):
        raise WorktreeError("operational state worktree .git binding is malformed")
    exact_int_pair(worktree_git_file["identity"], "worktree .git identity")
    if any(SHA_RE.fullmatch(state[key]) is None for key in ("base_tip_sha", "head_sha", "merge_base")):
        raise WorktreeError("operational state commit coordinates are malformed")
    if state["initial_status"] != "<clean>":
        raise WorktreeError("operational state initial status is not clean")
    for key in ("number", "changed_files", "additions", "deletions"):
        if type(state[key]) is not int or isinstance(state[key], bool) or state[key] < 0:
            raise WorktreeError(f"operational state {key} is malformed")
    if type(state["packs"]) is not list or not state["packs"] or len(state["packs"]) > 64:
        raise WorktreeError("operational state object-pack records are malformed")
    observed_pack_stems: set[str] = set()
    for record in state["packs"]:
        if type(record) is not dict or set(record) != {"pack", "index", "keep"}:
            raise WorktreeError("operational state object-pack record is malformed")
        stem: str | None = None
        for kind, suffix in (("pack", ".pack"), ("index", ".idx"), ("keep", ".keep")):
            entry = record[kind]
            required = {"name", "identity", "state", "sha256"}
            if kind in {"pack", "index"}:
                required.add("created")
            else:
                required.add("content")
            if type(entry) is not dict or set(entry) != required:
                raise WorktreeError("operational state object-pack file record is malformed")
            if type(entry["name"]) is not str or not entry["name"].endswith(suffix):
                raise WorktreeError("operational state object-pack filename is malformed")
            current_stem = entry["name"][: -len(suffix)]
            if PACK_STEM_RE.fullmatch(current_stem) is None or (stem is not None and stem != current_stem):
                raise WorktreeError("operational state object-pack filenames are inconsistent")
            stem = current_stem
            exact_int_pair(entry["identity"], "object-pack identity")
            if (
                type(entry["state"]) is not list
                or len(entry["state"]) != 6
                or any(type(item) is not int or item < 0 for item in entry["state"])
            ):
                raise WorktreeError("operational state object-pack state is malformed")
            if type(entry["sha256"]) is not str or re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) is None:
                raise WorktreeError("operational state object-pack digest is malformed")
            if kind in {"pack", "index"} and type(entry["created"]) is not bool:
                raise WorktreeError("operational state object-pack ownership flag is malformed")
            if kind == "keep" and type(entry["content"]) is not str:
                raise WorktreeError("operational state .keep content is malformed")
        assert stem is not None
        if stem in observed_pack_stems:
            raise WorktreeError("operational state contains duplicate object-pack records")
        observed_pack_stems.add(stem)
    layout = state["worktree_layout"]
    if (
        type(layout) is not dict
        or set(layout) != {"count", "sha256", "root_identity"}
        or type(layout["count"]) is not int
        or isinstance(layout["count"], bool)
        or not 1 <= layout["count"] <= WORKTREE_LAYOUT_MAX_ENTRIES
        or type(layout["sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", layout["sha256"]) is None
    ):
        raise WorktreeError("operational state worktree layout snapshot is malformed")
    exact_int_pair(layout["root_identity"], "worktree layout root identity")
    if layout["root_identity"] != state["worktree_identity"]:
        raise WorktreeError("operational state worktree layout identity is inconsistent")
    manifest = state["bare_manifest"]
    if type(manifest) is not dict or len(manifest) > BARE_MANIFEST_MAX_ENTRIES:
        raise WorktreeError("operational state bare-repository manifest is malformed")
    for path, entry in manifest.items():
        if (
            type(path) is not str
            or not path
            or path.startswith("/")
            or any(component in {"", ".", ".."} for component in path.split("/"))
            or type(entry) is not list
            or len(entry) != 7
            or entry[0] not in {"file", "directory"}
            or any(type(item) is not int or item < 0 for item in entry[1:])
        ):
            raise WorktreeError("operational state bare-repository manifest is malformed")
    return state


def read_state(run_fd: int, worktree_path: Path, run_path: Path) -> dict[str, Any]:
    payload, _state = read_regular_at(
        run_fd,
        STATE_NAME,
        "operational state",
        maximum=STATE_MAX_BYTES,
        required_mode=0o600,
    )
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_json_object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise WorktreeError("operational state is not valid bounded JSON") from None
    return validate_state(value, worktree_path, run_path)


def exact_worktree_coordinate(value: str) -> tuple[Path, Path, Path]:
    worktree = exact_canonical_absolute(value, "--worktree")
    if worktree.name != "worktree":
        raise WorktreeError("--worktree must be the exact path created by this helper")
    run_path = worktree.parent
    base_path = run_path.parent
    if (
        base_path.parent != Path("/tmp")
        or base_path.name != f"{RUN_BASE_PREFIX}-{os.geteuid()}"
        or re.fullmatch(r"run-[a-z0-9][a-z0-9-]{0,63}-[0-9a-f]{20}", run_path.name) is None
    ):
        raise WorktreeError("--worktree must be the exact path created by this helper")
    return worktree, run_path, base_path


def open_active_run(worktree_value: str) -> tuple[Path, BoundDirectory, int, dict[str, Any]]:
    worktree_path, run_path, base_path = exact_worktree_coordinate(worktree_value)
    base = open_bound_directory(base_path, "Leview temporary run base")
    run_fd: int | None = None
    try:
        base_metadata = os.fstat(base.descriptor)
        if base_metadata.st_uid != os.geteuid() or stat.S_IMODE(base_metadata.st_mode) != 0o700:
            raise WorktreeError("Leview temporary run base ownership or mode changed")
        run_fd = open_private_directory_at(
            base.descriptor, run_path.name, None, "Leview PR run"
        )
        state = read_state(run_fd, worktree_path, run_path)
        try:
            os.stat(
                cleanup_ledger_name(run_path.name),
                dir_fd=base.descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            pass
        except OSError as error:
            raise WorktreeError("unable to inspect run-retirement state") from error
        else:
            raise WorktreeError("Leview PR run retirement has begun")
        if identity(os.fstat(run_fd)) != tuple(state["run_identity"]):
            raise WorktreeError("Leview PR run identity changed")
        return worktree_path, base, run_fd, state
    except BaseException:
        actions: list[Callable[[], None]] = []
        if run_fd is not None:
            actions.append(lambda: os.close(run_fd))
        actions.append(base.close)
        run_cleanup_actions(actions, "active-run acquisition cleanup")
        raise


def require_empty_directory(descriptor: int, context: str) -> None:
    """Reject a non-empty directory after consuming at most one entry."""
    try:
        with os.scandir(descriptor) as entries:
            first = next(entries, None)
    except OSError as error:
        raise WorktreeError(f"unable to inspect {context}") from error
    if first is not None:
        raise WorktreeError(f"{context} is no longer empty")


def verify_runtime_layout(
    worktree_path: Path,
    run_fd: int,
    state: Mapping[str, Any],
    *,
    require_worktree: bool = True,
    verify_bare_snapshot: bool = True,
) -> dict[str, int]:
    descriptors: dict[str, int] = {}

    def retain(name: str, descriptor: int) -> None:
        try:
            descriptors[name] = descriptor
        except BaseException:
            close_descriptors(
                [descriptor], f"Leview PR runtime {name} handoff cleanup"
            )
            raise

    try:
        for name, key in (
            ("bare.git", "bare_identity"),
            ("home", "home_identity"),
            ("hooks", "hooks_identity"),
        ):
            descriptor = open_private_directory_at(
                run_fd, name, state[key], f"Leview PR run {name}"
            )
            retain(name, descriptor)
        if require_worktree:
            descriptor = open_private_directory_at(
                run_fd, "worktree", state["worktree_identity"], "Leview PR worktree"
            )
            retain("worktree", descriptor)
            if worktree_path != Path(state["worktree_path"]):
                raise WorktreeError("Leview PR worktree coordinate changed")
            descriptor = open_private_directory_at(
                descriptors["bare.git"],
                "worktrees",
                state["worktree_admin_parent_identity"],
                "Leview PR worktree administration parent",
            )
            retain("worktree-admin-parent", descriptor)
            descriptor = open_private_directory_at(
                descriptors["worktree-admin-parent"],
                "worktree",
                state["worktree_git_directory_identity"],
                "Leview PR worktree Git directory",
            )
            retain("worktree-git-directory", descriptor)
            verify_recorded_file(
                descriptors["worktree"],
                state["worktree_git_file"],
                "helper-owned worktree .git file",
            )
        require_empty_directory(descriptors["home"], "isolated HOME directory")
        require_empty_directory(descriptors["hooks"], "isolated hooks directory")
        if verify_bare_snapshot:
            verify_manifest(
                descriptors["bare.git"],
                state["bare_manifest"],
                "isolated bare repository",
            )
        return descriptors
    except BaseException:
        close_descriptors(
            descriptors.values(), "runtime-layout acquisition cleanup"
        )
        raise


def reverify_runtime_layout(
    base: BoundDirectory,
    run_fd: int,
    runtime: Mapping[str, int],
    state: Mapping[str, Any],
    *,
    require_worktree: bool = True,
) -> None:
    """Recheck every pathname used by Git against the still-open descriptors."""
    base.verify("Leview temporary run base")
    try:
        run_entry = os.stat(
            state["run_name"], dir_fd=base.descriptor, follow_symlinks=False
        )
    except OSError as error:
        raise WorktreeError("Leview PR run path binding changed") from error
    if identity(run_entry) != identity(os.fstat(run_fd)) or identity(run_entry) != tuple(
        state["run_identity"]
    ):
        raise WorktreeError("Leview PR run path binding changed")
    expected = {
        "bare.git": "bare_identity",
        "home": "home_identity",
        "hooks": "hooks_identity",
    }
    if require_worktree:
        expected["worktree"] = "worktree_identity"
    for name, key in expected.items():
        descriptor = runtime.get(name)
        if descriptor is None:
            raise WorktreeError("Leview PR runtime descriptor set is incomplete")
        try:
            entry = os.stat(name, dir_fd=run_fd, follow_symlinks=False)
        except OSError as error:
            raise WorktreeError(f"Leview PR run {name} path binding changed") from error
        if identity(entry) != identity(os.fstat(descriptor)) or identity(entry) != tuple(
            state[key]
        ):
            raise WorktreeError(f"Leview PR run {name} path binding changed")
    require_empty_directory(runtime["home"], "isolated HOME directory")
    require_empty_directory(runtime["hooks"], "isolated hooks directory")
    if require_worktree:
        try:
            admin_parent = os.stat(
                "worktrees", dir_fd=runtime["bare.git"], follow_symlinks=False
            )
            git_directory = os.stat(
                "worktree",
                dir_fd=runtime["worktree-admin-parent"],
                follow_symlinks=False,
            )
        except OSError as error:
            raise WorktreeError("Leview PR worktree Git binding changed") from error
        if (
            identity(admin_parent)
            != tuple(state["worktree_admin_parent_identity"])
            or identity(admin_parent)
            != identity(os.fstat(runtime["worktree-admin-parent"]))
            or identity(git_directory)
            != tuple(state["worktree_git_directory_identity"])
            or identity(git_directory)
            != identity(os.fstat(runtime["worktree-git-directory"]))
        ):
            raise WorktreeError("Leview PR worktree Git binding changed")
        verify_recorded_file(
            runtime["worktree"],
            state["worktree_git_file"],
            "helper-owned worktree .git file",
        )


def verify_recorded_file_if_present(
    parent: int, record: Mapping[str, Any], context: str
) -> bool:
    """Verify an exact record, returning false only when its name is absent."""
    try:
        verify_recorded_file(parent, record, context)
    except WorktreeError:
        try:
            os.stat(record["name"], dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return False
        except OSError as error:
            raise WorktreeError(f"unable to inspect {context}") from error
        raise
    return True


def verify_source_from_state(state: Mapping[str, Any]) -> SourceObjectStore:
    source = discover_source_object_store(Path(state["root"]), create_pack=False)
    try:
        if (
            list(source.root.inode) != state["root_identity"]
            or source.git_entry_kind != state["git_entry_kind"]
            or list(source.git_entry_state) != state["git_entry_state"]
            or list(source.config_state) != state["config_state"]
            or str(source.git_directory.path) != state["git_directory"]
            or list(source.git_directory.inode) != state["git_directory_identity"]
            or str(source.common_directory.path) != state["common_directory"]
            or list(source.common_directory.inode) != state["common_directory_identity"]
            or str(source.objects_path) != state["objects_path"]
            or list(identity(os.fstat(source.objects_descriptor))) != state["objects_identity"]
            or str(source.pack_path) != state["pack_path"]
            or list(identity(os.fstat(source.pack_descriptor))) != state["pack_identity"]
        ):
            raise WorktreeError("source repository object-store identity changed")
        for pack in state["packs"]:
            verify_recorded_file(
                source.pack_descriptor, pack["pack"], "retained object pack"
            )
            verify_recorded_file(
                source.pack_descriptor, pack["index"], "retained object index"
            )
            verify_recorded_file(
                source.pack_descriptor,
                pack["keep"],
                "owned object-pack .keep",
            )
        return source
    except BaseException:
        source.close()
        raise


def status_bytes(
    state: Mapping[str, Any],
    runtime: Mapping[str, int],
    arguments: Sequence[str],
) -> bytes:
    git_directory = descriptor_directory_path(runtime["worktree-git-directory"])
    worktree = descriptor_directory_path(runtime["worktree"])
    home = descriptor_directory_path(runtime["home"])
    hooks = descriptor_directory_path(runtime["hooks"])
    output = run_git(
        [
            "-c",
            "color.status=false",
            "-c",
            "core.quotePath=true",
            f"--git-dir={git_directory}",
            f"--work-tree={worktree}",
            *arguments,
        ],
        home=Path(home),
        hooks=Path(hooks),
        timeout=30,
        capture_stdout=True,
        pass_fds=(
            runtime["worktree-git-directory"],
            runtime["worktree"],
            runtime["home"],
            runtime["hooks"],
        ),
        context="isolated worktree status",
    )
    if b"\0" in output or len(output) > MAX_GIT_OUTPUT_BYTES:
        raise WorktreeError("isolated worktree status output is malformed")
    return output


def fenced_status(output: bytes) -> str:
    try:
        text = output.decode("ascii")
    except UnicodeDecodeError:
        raise WorktreeError("canonical Git status output is not ASCII") from None
    if text and not text.endswith("\n"):
        raise WorktreeError("canonical Git status output is incomplete")
    payload = text[:-1] if text else "<clean>"
    value = f"```text\n{payload}\n```"
    try:
        leview.validate_status_snapshot(value, "worktree status")
    except leview.LeviewError as error:
        raise WorktreeError(str(error)) from None
    return value


def status_payload(output: bytes) -> str:
    """Return the exact validated payload used inside the canonical text fence."""
    fence = fenced_status(output)
    return fence[len("```text\n") : -len("\n```")]


def remove_tree_contents(
    directory_fd: int, remaining: list[int] | None = None
) -> None:
    """Descriptor-relative, no-follow iterative removal of one owned private tree.

    The hierarchy is private mode 0700.  Concurrent mutation by another
    process with the same effective UID is unsupported: Linux has no
    identity-conditional unlink primitive, so regular-entry restat detects but
    cannot atomically exclude a final same-UID name replacement.
    """
    if remaining is None:
        remaining = [CLEANUP_MAX_ENTRIES]
    root_identity = identity(os.fstat(directory_fd))

    def names_at(descriptor: int) -> list[bytes]:
        try:
            names: list[bytes] = []
            with os.scandir(descriptor) as entries:
                for entry in entries:
                    if remaining[0] <= 0:
                        raise WorktreeError(
                            "owned run is unexpectedly large during cleanup"
                        )
                    remaining[0] -= 1
                    names.append(os.fsencode(entry.name))
        except OSError as error:
            raise WorktreeError(
                "unable to enumerate the owned run during cleanup"
            ) from error
        return sorted(names)

    def reopen_directory(
        components: tuple[bytes, ...],
        expected_identities: tuple[tuple[int, int], ...],
    ) -> tuple[int, bool]:
        """Reopen one recorded directory using at most two owned descriptors."""
        if len(components) != len(expected_identities):
            raise WorktreeError("owned run changed during cleanup")
        try:
            if identity(os.fstat(directory_fd)) != root_identity:
                raise WorktreeError("owned run changed during cleanup")
        except OSError as error:
            raise WorktreeError("owned run changed during cleanup") from error
        current = directory_fd
        current_is_owned = False
        for component, expected_identity in zip(
            components, expected_identities, strict=True
        ):
            child = -1
            try:
                child = os.open(component, directory_flags(), dir_fd=current)
                if identity(os.fstat(child)) != expected_identity:
                    raise WorktreeError("owned run changed during cleanup")
            except OSError as error:
                close_descriptors(
                    [child], "run-tree reopened-child descriptor cleanup"
                )
                if current_is_owned:
                    close_descriptors(
                        [current], "run-tree reopened-parent descriptor cleanup"
                    )
                raise WorktreeError("owned run changed during cleanup") from error
            except BaseException:
                close_descriptors(
                    [child], "run-tree reopened-child descriptor cleanup"
                )
                if current_is_owned:
                    close_descriptors(
                        [current], "run-tree reopened-parent descriptor cleanup"
                    )
                raise
            if current_is_owned:
                try:
                    close_descriptors(
                        [current], "run-tree ancestor descriptor retirement"
                    )
                except BaseException:
                    close_descriptors(
                        [child], "run-tree reopened-child descriptor cleanup"
                    )
                    raise
            current = child
            current_is_owned = True
        return current, current_is_owned

    stack: list[dict[str, Any]] = [
        {
            "components": (),
            "identities": (),
            "names": None,
            "index": 0,
        }
    ]
    while stack:
        frame = stack[-1]
        components = frame["components"]
        identities = frame["identities"]
        names = frame["names"]
        if names is None:
            descriptor, descriptor_is_owned = reopen_directory(
                components, identities
            )
            try:
                frame["names"] = names_at(descriptor)
            finally:
                if descriptor_is_owned:
                    close_descriptors(
                        [descriptor], "run-tree enumeration descriptor cleanup"
                    )
            continue

        entry_index = frame["index"]
        if entry_index < len(names):
            name = names[entry_index]
            frame["index"] = entry_index + 1
            descriptor, descriptor_is_owned = reopen_directory(
                components, identities
            )
            try:
                try:
                    metadata = os.stat(
                        name, dir_fd=descriptor, follow_symlinks=False
                    )
                except OSError as error:
                    raise WorktreeError("owned run changed during cleanup") from error
                if stat.S_ISDIR(metadata.st_mode):
                    child = -1
                    try:
                        child = os.open(
                            name, directory_flags(), dir_fd=descriptor
                        )
                        child_identity = identity(os.fstat(child))
                        if child_identity != identity(metadata):
                            raise WorktreeError("owned run changed during cleanup")
                    except OSError as error:
                        raise WorktreeError("owned run changed during cleanup") from error
                    finally:
                        close_descriptors(
                            [child], "run-tree discovered-child descriptor cleanup"
                        )
                    stack.append(
                        {
                            "components": components + (name,),
                            "identities": identities + (child_identity,),
                            "names": None,
                            "index": 0,
                        }
                    )
                elif stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
                    try:
                        current = os.stat(
                            name, dir_fd=descriptor, follow_symlinks=False
                        )
                        if identity(current) != identity(metadata):
                            raise WorktreeError("owned run changed during cleanup")
                        os.unlink(name, dir_fd=descriptor)
                    except OSError as error:
                        raise WorktreeError(
                            "unable to remove an owned run entry"
                        ) from error
                else:
                    raise WorktreeError(
                        "owned run contains a special filesystem entry"
                    )
            finally:
                if descriptor_is_owned:
                    close_descriptors(
                        [descriptor], "run-tree operation descriptor cleanup"
                    )
            continue

        stack.pop()
        if not components:
            continue
        parent, parent_is_owned = reopen_directory(
            components[:-1], identities[:-1]
        )
        name = components[-1]
        expected_identity = identities[-1]
        try:
            try:
                current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if (
                    not stat.S_ISDIR(current.st_mode)
                    or identity(current) != expected_identity
                ):
                    raise WorktreeError("owned run changed during cleanup")
                os.rmdir(name, dir_fd=parent)
            except OSError as error:
                raise WorktreeError(
                    "unable to remove an owned run directory"
                ) from error
        finally:
            if parent_is_owned:
                close_descriptors(
                    [parent], "run-tree parent descriptor cleanup"
                )


def prepare_github_pr(root_value: str, slug: str, pr: str) -> None:
    if type(slug) is not str or SLUG_RE.fullmatch(slug) is None:
        raise WorktreeError("--slug must be a canonical Leview slug")
    root_path = exact_canonical_absolute(root_value, "--root")
    owner, repository, number = parse_pr(pr)

    root_for_coordinates = open_bound_directory(root_path, "repository root")
    try:
        run_id, run_name, base_path, run_path = run_coordinates(
            root_for_coordinates, slug, pr
        )
        root_identity = list(root_for_coordinates.inode)
    finally:
        root_for_coordinates.close()
    base = ensure_run_base(base_path)
    run_fd: int | None = None
    children: dict[str, tuple[int, tuple[int, int]]] = {}
    imported_keeps: list[tuple[int, dict[str, Any]]] = []
    source: SourceObjectStore | None = None
    retained_pack_pairs: list[RetainedPackPair] = []
    bare_objects_fd: int | None = None
    bare_pack_fd: int | None = None
    created_run = False
    try:
        try:
            os.stat(
                cleanup_ledger_name(run_name),
                dir_fd=base.descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            pass
        except OSError as error:
            raise WorktreeError("unable to inspect prior cleanup ledger") from error
        else:
            raise WorktreeError(
                "a prior cleanup ledger still owns this Leview PR run coordinate"
            )
        run_fd, children = create_run_layout(base, run_name)
        created_run = True
        run_identity = list(identity(os.fstat(run_fd)))
        bare_path = run_path / "bare.git"
        home_path = run_path / "home"
        hooks_path = run_path / "hooks"
        worktree_path = run_path / "worktree"

        metadata = provider_metadata(pr, owner, repository, number)
        remote_url = f"https://github.com/{owner}/{repository}.git"
        namespace = f"refs/leview/{slug}/gpr-{run_id}/"
        base_ref = namespace + "base"
        head_ref = namespace + "head"
        base_source_ref = f"refs/heads/{metadata['base_ref']}"
        head_source_ref = f"refs/pull/{number}/head"

        run_git(
            [
                "init",
                "--bare",
                "--template=",
                "--initial-branch=leview-neutral",
                "--",
                str(bare_path),
            ],
            home=home_path,
            hooks=hooks_path,
            timeout=30,
            context="isolated bare-repository initialization",
        )
        os.fchmod(children["bare.git"][0], 0o700)
        run_git(
            ["check-ref-format", base_source_ref],
            home=home_path,
            hooks=hooks_path,
            timeout=10,
            context="GitHub base branch validation",
        )
        run_git(
            [
                f"--git-dir={bare_path}",
                "fetch",
                "--quiet",
                "--no-tags",
                "--no-write-fetch-head",
                "--no-recurse-submodules",
                "--",
                remote_url,
                f"{base_source_ref}:{base_ref}",
                f"{head_source_ref}:{head_ref}",
            ],
            home=home_path,
            hooks=hooks_path,
            timeout=300,
            context=(
                "GitHub HTTPS fetch (anonymous fetches only; private PRs remain draft-only)"
            ),
        )
        resolved_base = validate_ref_output(
            run_git(
                [f"--git-dir={bare_path}", "rev-parse", "--verify", f"{base_ref}^{{commit}}"],
                home=home_path,
                hooks=hooks_path,
                timeout=10,
                capture_stdout=True,
                context="fetched base ref resolution",
            ),
            "fetched base ref",
        )
        resolved_head = validate_ref_output(
            run_git(
                [f"--git-dir={bare_path}", "rev-parse", "--verify", f"{head_ref}^{{commit}}"],
                home=home_path,
                hooks=hooks_path,
                timeout=10,
                capture_stdout=True,
                context="fetched head ref resolution",
            ),
            "fetched head ref",
        )
        if resolved_base != metadata["base_sha"] or resolved_head != metadata["head_sha"]:
            raise WorktreeError("fetched GitHub refs changed relative to the API snapshot")
        merge_base = validate_ref_output(
            run_git(
                [f"--git-dir={bare_path}", "merge-base", resolved_base, resolved_head],
                home=home_path,
                hooks=hooks_path,
                timeout=30,
                capture_stdout=True,
                context="fetched commit merge-base calculation",
            ),
            "fetched commit merge base",
        )
        for digest in (resolved_base, resolved_head, merge_base):
            run_git(
                [f"--git-dir={bare_path}", "cat-file", "-e", f"{digest}^{{commit}}"],
                home=home_path,
                hooks=hooks_path,
                timeout=10,
                context="fetched commit verification",
            )
        run_git(
            [f"--git-dir={bare_path}", "fsck", "--full", "--strict", "--no-dangling"],
            home=home_path,
            hooks=hooks_path,
            timeout=300,
            context="fetched object verification",
        )
        run_git(
            [
                f"--git-dir={bare_path}",
                "repack",
                "-a",
                "-d",
                "--no-write-bitmap-index",
                "--quiet",
            ],
            home=home_path,
            hooks=hooks_path,
            timeout=300,
            context="verified object consolidation",
        )
        run_git(
            [f"--git-dir={bare_path}", "prune-packed"],
            home=home_path,
            hooks=hooks_path,
            timeout=300,
            context="redundant loose-object pruning",
        )
        bare_objects_fd = os.open(
            "objects", directory_flags(), dir_fd=children["bare.git"][0]
        )
        bare_pack_fd = os.open("pack", directory_flags(), dir_fd=bare_objects_fd)
        retained_pack_pairs = retain_pack_pairs(bare_pack_fd)
        retained_pack_path = descriptor_directory_path(bare_pack_fd)
        for pair in retained_pack_pairs:
            pair.verify(bare_pack_fd, "pre-verification")
            run_git(
                [
                    f"--git-dir={bare_path}",
                    "verify-pack",
                    "-s",
                    f"{retained_pack_path}/{pair.stem}.idx",
                ],
                home=home_path,
                hooks=hooks_path,
                timeout=300,
                pass_fds=(bare_pack_fd,),
                context="consolidated object-pack verification",
            )
            pair.verify(bare_pack_fd, "post-verification")

        preflight_layout_count = parse_worktree_layout_preflight(
            run_git(
                [
                    f"--git-dir={bare_path}",
                    "ls-tree",
                    "-r",
                    "-z",
                    "--format=%(objecttype)%x00%(path)",
                    resolved_head,
                ],
                home=home_path,
                hooks=hooks_path,
                timeout=30,
                capture_stdout=True,
                max_output_bytes=WORKTREE_PREFLIGHT_MAX_BYTES,
                context="fetched head worktree-layout preflight",
            )
        )

        source = discover_source_object_store(root_path, create_pack=True)
        if list(source.root.inode) != root_identity:
            raise WorktreeError("repository root changed during preparation")
        pack_records: list[dict[str, Any]] = []
        for pair in retained_pack_pairs:
            pair.verify(bare_pack_fd, "pre-import")
            # Publish or reconcile the index first.  A previous interrupted
            # import may have only one exact pair member; exact-byte matching
            # safely completes that journal-free intermediate state.
            index_record = copy_or_match_regular(
                pair.index_descriptor,
                source.pack_descriptor,
                f"{pair.stem}.idx",
            )
            pair.verify(bare_pack_fd, "mid-import")
            pack_record = copy_or_match_regular(
                pair.pack_descriptor,
                source.pack_descriptor,
                f"{pair.stem}.pack",
            )
            pair.verify(bare_pack_fd, "post-import")
            keep_record = create_keep(
                source.pack_descriptor,
                pair.stem,
                run_id,
                pack_record["sha256"],
            )
            try:
                imported_keeps.append((source.pack_descriptor, keep_record))
            except BaseException:
                run_cleanup_actions(
                    [
                        lambda: remove_exact_keep(
                            source.pack_descriptor, keep_record
                        )
                    ],
                    "published .keep handoff cleanup",
                )
                raise
            pack_records.append(
                {"pack": pack_record, "index": index_record, "keep": keep_record}
            )
        os.fsync(source.pack_descriptor)
        source.verify("post-import repository")

        run_git(
            [
                f"--git-dir={bare_path}",
                "worktree",
                "add",
                "--detach",
                "--",
                str(worktree_path),
                resolved_head,
            ],
            home=home_path,
            hooks=hooks_path,
            timeout=300,
            context="detached worktree creation",
        )
        worktree_fd = os.open("worktree", directory_flags(), dir_fd=run_fd)
        worktree_admin_parent_fd: int | None = None
        worktree_git_directory_fd: int | None = None
        try:
            os.fchmod(worktree_fd, 0o700)
            worktree_metadata = os.fstat(worktree_fd)
            if worktree_metadata.st_uid != os.geteuid():
                raise WorktreeError("detached worktree ownership is unsafe")
            worktree_identity = list(identity(worktree_metadata))
            worktree_git_file = capture_small_file_record(
                worktree_fd,
                ".git",
                "new helper-owned worktree .git file",
            )
            expected_worktree_git_pointer = (
                f"gitdir: {bare_path}/worktrees/worktree\n"
            )
            if worktree_git_file["content"] != expected_worktree_git_pointer:
                raise WorktreeError(
                    "new helper-owned worktree .git file is not canonical"
                )
            worktree_admin_parent_fd = os.open(
                "worktrees",
                directory_flags(),
                dir_fd=children["bare.git"][0],
            )
            worktree_admin_parent_identity = list(
                identity(os.fstat(worktree_admin_parent_fd))
            )
            worktree_git_directory_fd = os.open(
                "worktree",
                directory_flags(),
                dir_fd=worktree_admin_parent_fd,
            )
            worktree_git_directory_identity = list(
                identity(os.fstat(worktree_git_directory_fd))
            )

            initial_output = status_bytes(
                {"run_path": str(run_path)},
                {
                    "worktree": worktree_fd,
                    "worktree-git-directory": worktree_git_directory_fd,
                    "home": children["home"][0],
                    "hooks": children["hooks"][0],
                },
                STATUS_ARGUMENTS,
            )
            verify_recorded_file(
                worktree_fd,
                worktree_git_file,
                "new helper-owned worktree .git file",
            )
            worktree_layout = worktree_layout_snapshot(worktree_fd)
            if worktree_layout["count"] != preflight_layout_count:
                raise WorktreeError(
                    "materialized worktree layout count does not match its preflight"
                )
        finally:
            close_descriptors(
                (
                    descriptor
                    for descriptor in (
                        worktree_git_directory_fd,
                        worktree_admin_parent_fd,
                        worktree_fd,
                    )
                    if descriptor is not None
                ),
                "new worktree descriptor cleanup",
            )
        initial_fence = fenced_status(initial_output)
        if initial_fence != "```text\n<clean>\n```":
            raise WorktreeError("new detached worktree is unexpectedly dirty")

        bare_manifest = manifest_tree(children["bare.git"][0])
        state = {
            "version": STATE_VERSION,
            "phase": "prepared",
            "root": str(root_path),
            "root_identity": root_identity,
            "slug": slug,
            "pr": pr,
            "owner": owner,
            "repository": repository,
            "number": number,
            "run_id": run_id,
            "run_name": run_name,
            "run_path": str(run_path),
            "run_identity": run_identity,
            "worktree_path": str(worktree_path),
            "worktree_identity": worktree_identity,
            "worktree_git_file": worktree_git_file,
            "worktree_admin_parent_identity": worktree_admin_parent_identity,
            "worktree_git_directory_identity": worktree_git_directory_identity,
            "bare_identity": list(children["bare.git"][1]),
            "home_identity": list(children["home"][1]),
            "hooks_identity": list(children["hooks"][1]),
            "git_entry_kind": source.git_entry_kind,
            "git_entry_state": list(source.git_entry_state),
            "config_state": list(source.config_state),
            "git_directory": str(source.git_directory.path),
            "git_directory_identity": list(source.git_directory.inode),
            "common_directory": str(source.common_directory.path),
            "common_directory_identity": list(source.common_directory.inode),
            "objects_path": str(source.objects_path),
            "objects_identity": list(identity(os.fstat(source.objects_descriptor))),
            "pack_path": str(source.pack_path),
            "pack_identity": list(identity(os.fstat(source.pack_descriptor))),
            "remote_url": remote_url,
            "base_source_ref": base_source_ref,
            "head_source_ref": head_source_ref,
            "namespace": namespace,
            "base_ref": base_ref,
            "head_ref": head_ref,
            "base_tip_sha": resolved_base,
            "head_sha": resolved_head,
            "merge_base": merge_base,
            "changed_files": metadata["changed_files"],
            "additions": metadata["additions"],
            "deletions": metadata["deletions"],
            "initial_status": "<clean>",
            "worktree_layout": worktree_layout,
            "packs": pack_records,
            "bare_manifest": bare_manifest,
        }
        write_state(run_fd, state)
        source.verify("final repository")
        final_runtime = verify_runtime_layout(worktree_path, run_fd, state)
        try:
            reverify_runtime_layout(base, run_fd, final_runtime, state)
        finally:
            close_descriptors(
                final_runtime.values(), "final runtime-verification cleanup"
            )
        for pack_record in pack_records:
            verify_recorded_file(
                source.pack_descriptor,
                pack_record["pack"],
                "final retained object pack",
            )
            verify_recorded_file(
                source.pack_descriptor,
                pack_record["index"],
                "final retained object index",
            )
            verify_recorded_file(
                source.pack_descriptor,
                pack_record["keep"],
                "final owned object-pack .keep",
            )
        source.verify("final retained object verification")
        for pair in retained_pack_pairs:
            pair.verify(bare_pack_fd, "final retained source-pack")
        print(f"Ref namespace: `{namespace}`")
        print(f"Base ref: `{base_ref}`")
        print(f"Head ref: `{head_ref}`")
        print(f"Expected base ref SHA: `{resolved_base}`")
        print(f"Expected head ref SHA: `{resolved_head}`")
        print(f"Owned worktree: `{worktree_path}`")
        print(f"Merge base: `{merge_base}`")
        sys.stdout.flush()
        imported_keeps.clear()
    except BaseException:
        cleanup_actions: list[Callable[[], None]] = [
            (
                lambda descriptor=descriptor, keep_record=keep_record: remove_exact_keep(
                    descriptor, keep_record
                )
            )
            for descriptor, keep_record in reversed(imported_keeps)
        ]
        if created_run and run_fd is not None:
            cleanup_actions.extend(
                (
                    lambda: remove_tree_contents(run_fd),
                    lambda: os.rmdir(run_name, dir_fd=base.descriptor),
                )
            )
        run_cleanup_actions(cleanup_actions, "failed preparation rollback")
        raise
    finally:
        actions: list[Callable[[], None]] = []
        if source is not None:
            actions.append(source.close)
        actions.extend(pair.close for pair in retained_pack_pairs)
        actions.append(
            lambda: close_descriptors(
                (
                    descriptor
                    for descriptor in (bare_pack_fd, bare_objects_fd)
                    if descriptor is not None
                ),
                "isolated pack-directory cleanup",
            )
        )
        actions.append(
            lambda: close_descriptors(
                (descriptor for descriptor, _identity in children.values()),
                "prepared run child-descriptor cleanup",
            )
        )
        if run_fd is not None:
            actions.append(lambda: os.close(run_fd))
        actions.append(base.close)
        run_cleanup_actions(actions, "prepare command cleanup")


def verify_complete_worktree(
    worktree_value: str,
    *,
    namespace: str,
    base_ref: str,
    head_ref: str,
    expected_base_sha: str,
    expected_head_sha: str,
) -> str:
    """Revalidate helper ownership and return a clean canonical status payload.

    ``leview.py`` uses this callable for complete-review certification.  The
    recorded brief coordinates are comparisons only; none becomes a Git argv
    operand.  A missing/cleaned run, altered state, changed imported pack,
    changed ``.keep``, or altered worktree fails closed.
    """
    worktree_path, base, run_fd, state = open_active_run(worktree_value)
    runtime: dict[str, int] = {}
    source: SourceObjectStore | None = None
    try:
        comparisons = {
            "namespace": namespace,
            "base_ref": base_ref,
            "head_ref": head_ref,
            "base_tip_sha": expected_base_sha,
            "head_sha": expected_head_sha,
        }
        if any(type(value) is not str or state[key] != value for key, value in comparisons.items()):
            raise WorktreeError(
                "complete brief coordinates do not match the helper-owned run"
            )
        runtime = verify_runtime_layout(worktree_path, run_fd, state)
        source = verify_source_from_state(state)
        output = status_bytes(state, runtime, STATUS_ARGUMENTS)
        if output:
            raise WorktreeError(
                "complete verification refused because the isolated worktree is dirty"
            )
        full = status_bytes(state, runtime, FULL_CLEAN_ARGUMENTS)
        if full:
            raise WorktreeError(
                "complete verification refused because the isolated worktree contains "
                "untracked or ignored entries"
            )
        verify_worktree_layout(runtime["worktree"], state["worktree_layout"])
        verify_manifest(
            runtime["bare.git"],
            state["bare_manifest"],
            "isolated bare repository",
        )
        reverify_runtime_layout(base, run_fd, runtime, state)
        source.verify("worktree status")
        return status_payload(output)
    finally:
        actions: list[Callable[[], None]] = []
        if source is not None:
            actions.append(source.close)
        actions.extend(
            (
                lambda: close_descriptors(
                    runtime.values(), "complete-verifier runtime cleanup"
                ),
                lambda: os.close(run_fd),
                base.close,
            )
        )
        run_cleanup_actions(actions, "complete-worktree verification cleanup")


def worktree_status(worktree_value: str) -> None:
    """Print one canonical status fence after full helper-ownership validation."""
    worktree_path, base, run_fd, state = open_active_run(worktree_value)
    runtime: dict[str, int] = {}
    source: SourceObjectStore | None = None
    try:
        runtime = verify_runtime_layout(worktree_path, run_fd, state)
        source = verify_source_from_state(state)
        output = status_bytes(state, runtime, STATUS_ARGUMENTS)
        verify_manifest(
            runtime["bare.git"],
            state["bare_manifest"],
            "isolated bare repository",
        )
        reverify_runtime_layout(base, run_fd, runtime, state)
        source.verify("worktree status")
        print(fenced_status(output))
    finally:
        actions: list[Callable[[], None]] = []
        if source is not None:
            actions.append(source.close)
        actions.extend(
            (
                lambda: close_descriptors(
                    runtime.values(), "worktree-status runtime cleanup"
                ),
                lambda: os.close(run_fd),
                base.close,
            )
        )
        run_cleanup_actions(actions, "worktree-status cleanup")


def open_cleanup_context(
    worktree_value: str,
) -> tuple[
    Path,
    BoundDirectory,
    int | None,
    dict[str, Any],
    dict[str, Any] | None,
]:
    """Open either an active run or its durable base-level cleanup ledger."""
    worktree_path, run_path, base_path = exact_worktree_coordinate(worktree_value)
    base = open_bound_directory(base_path, "Leview temporary run base")
    run_fd: int | None = None
    try:
        metadata = os.fstat(base.descriptor)
        if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != 0o700:
            raise WorktreeError("Leview temporary run base ownership or mode changed")
        ledger = read_cleanup_ledger(base.descriptor, worktree_path, run_path)
        expected_identity = ledger[0]["run_identity"] if ledger is not None else None
        try:
            run_fd = open_private_directory_at(
                base.descriptor,
                run_path.name,
                expected_identity,
                "Leview PR run",
            )
        except WorktreeError:
            try:
                os.stat(
                    run_path.name,
                    dir_fd=base.descriptor,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                run_fd = None
            else:
                raise
        if ledger is None:
            if run_fd is None:
                raise WorktreeError("cleanup requires an active run or exact cleanup ledger")
            state = read_state(run_fd, worktree_path, run_path)
            if identity(os.fstat(run_fd)) != tuple(state["run_identity"]):
                raise WorktreeError("Leview PR run identity changed")
            ledger_record = None
        else:
            state, ledger_record = ledger
        return worktree_path, base, run_fd, state, ledger_record
    except BaseException:
        actions: list[Callable[[], None]] = []
        if run_fd is not None:
            actions.append(lambda: os.close(run_fd))
        actions.append(base.close)
        run_cleanup_actions(actions, "cleanup-context acquisition cleanup")
        raise


def run_entry_kind(run_fd: int, name: str) -> str:
    try:
        metadata = os.stat(name, dir_fd=run_fd, follow_symlinks=False)
    except FileNotFoundError:
        return "absent"
    except OSError as error:
        raise WorktreeError(f"unable to inspect owned run entry {name}") from error
    if stat.S_ISDIR(metadata.st_mode):
        return "directory"
    raise WorktreeError(f"owned run entry {name} has an unsafe type")


def retire_owned_worktree(run_fd: int, state: Mapping[str, Any]) -> None:
    """Atomically retire then descriptor-delete the exact helper worktree."""
    active = run_entry_kind(run_fd, "worktree")
    hidden = run_entry_kind(run_fd, CLEANUP_WORKTREE_NAME)
    newly_retired = False
    if active == "directory" and hidden != "absent":
        raise WorktreeError("cleanup found both active and retired worktree entries")
    if active == "directory":
        try:
            current = os.stat("worktree", dir_fd=run_fd, follow_symlinks=False)
        except OSError as error:
            raise WorktreeError("owned worktree changed before retirement") from error
        if identity(current) != tuple(state["worktree_identity"]):
            raise WorktreeError("owned worktree identity changed before retirement")
        rename_noreplace = leview.rename_noreplace_at
        try:
            rename_noreplace(run_fd, "worktree", CLEANUP_WORKTREE_NAME)
        except leview.LeviewError as error:
            raise WorktreeError(str(error)) from None
        os.fsync(run_fd)
        hidden = "directory"
        newly_retired = True
    if hidden == "absent":
        return
    retired = open_private_directory_at(
        run_fd,
        CLEANUP_WORKTREE_NAME,
        state["worktree_identity"],
        "retired Leview PR worktree",
    )
    try:
        if newly_retired:
            verify_recorded_file(
                retired,
                state["worktree_git_file"],
                "retired helper-owned worktree .git file",
            )
        else:
            verify_recorded_file_if_present(
                retired,
                state["worktree_git_file"],
                "retired helper-owned worktree .git file",
            )
        remove_tree_contents(retired)
    finally:
        close_descriptors([retired], "retired worktree descriptor cleanup")
    try:
        current = os.stat(
            CLEANUP_WORKTREE_NAME,
            dir_fd=run_fd,
            follow_symlinks=False,
        )
        if identity(current) != tuple(state["worktree_identity"]):
            raise WorktreeError("retired worktree identity changed during deletion")
        os.rmdir(CLEANUP_WORKTREE_NAME, dir_fd=run_fd)
        os.fsync(run_fd)
    except OSError as error:
        raise WorktreeError("unable to remove exact retired worktree") from error


def cleanup_github_pr(worktree_value: str) -> None:
    worktree_path, base, run_fd, state, ledger_record = open_cleanup_context(
        worktree_value
    )
    runtime: dict[str, int] = {}
    source: CleanupObjectStore | None = None
    run_name = state["run_name"]
    try:
        active_worktree = (
            run_fd is not None and run_entry_kind(run_fd, "worktree") == "directory"
        )
        if active_worktree:
            assert run_fd is not None
            runtime = verify_runtime_layout(worktree_path, run_fd, state)
            source = open_cleanup_object_store(state)
            for pack in state["packs"]:
                verify_recorded_file(
                    source.pack_descriptor, pack["pack"], "retained object pack"
                )
                verify_recorded_file(
                    source.pack_descriptor, pack["index"], "retained object index"
                )
                verify_recorded_file(
                    source.pack_descriptor,
                    pack["keep"],
                    "owned object-pack .keep",
                )
            tracked = status_bytes(state, runtime, STATUS_ARGUMENTS)
            if tracked:
                raise WorktreeError(
                    "cleanup refused because the isolated worktree is dirty"
                )
            full = status_bytes(state, runtime, FULL_CLEAN_ARGUMENTS)
            if full:
                raise WorktreeError(
                    "cleanup refused because the isolated worktree contains untracked or ignored entries"
                )
            verify_worktree_layout(runtime["worktree"], state["worktree_layout"])
            verify_manifest(
                runtime["bare.git"],
                state["bare_manifest"],
                "isolated bare repository",
            )
            reverify_runtime_layout(base, run_fd, runtime, state)
            source.verify("pre-cleanup repository")
            if ledger_record is None:
                write_cleanup_ledger(base.descriptor, state)
                ledger = read_cleanup_ledger(
                    base.descriptor, worktree_path, Path(state["run_path"])
                )
                if ledger is None:
                    raise WorktreeError("cleanup ledger disappeared after publication")
                _ledger_state, ledger_record = ledger
            close_descriptors(runtime.values(), "pre-retirement runtime cleanup")
            runtime = {}
        else:
            if ledger_record is None:
                raise WorktreeError(
                    "cleanup cannot retire a missing worktree without its exact ledger"
                )
            source = open_cleanup_object_store(state)
            for pack in state["packs"]:
                keep_present = verify_recorded_file_if_present(
                    source.pack_descriptor,
                    pack["keep"],
                    "owned object-pack .keep",
                )
                # A durable cleanup may have removed this exact .keep before
                # interruption.  From then on Git GC owns the pair lifetime,
                # so an absent keep marks this pack's cleanup phase complete.
                if not keep_present:
                    continue
                verify_recorded_file(
                    source.pack_descriptor, pack["pack"], "retained object pack"
                )
                verify_recorded_file(
                    source.pack_descriptor, pack["index"], "retained object index"
                )

        assert ledger_record is not None
        if run_fd is not None:
            retire_owned_worktree(run_fd, state)
            remove_tree_contents(run_fd)
            run_to_close = run_fd
            run_fd = None
            close_descriptors([run_to_close], "retired run descriptor cleanup")
            try:
                os.rmdir(run_name, dir_fd=base.descriptor)
                os.fsync(base.descriptor)
            except OSError as error:
                raise WorktreeError("unable to remove the exact owned Leview PR run") from error

        for pack in state["packs"]:
            keep_present = verify_recorded_file_if_present(
                source.pack_descriptor,
                pack["keep"],
                "owned object-pack .keep",
            )
            if not keep_present:
                continue
            verify_recorded_file(
                source.pack_descriptor, pack["pack"], "retained object pack"
            )
            verify_recorded_file(
                source.pack_descriptor, pack["index"], "retained object index"
            )
            remove_exact_keep(source.pack_descriptor, pack["keep"])
        source.verify("post-cleanup repository")
        source_to_close = source
        source = None
        source_to_close.close()
        unlink_cleanup_ledger(base.descriptor, ledger_record)
        print(f"Removed clean owned worktree: {worktree_path}")
    finally:
        actions: list[Callable[[], None]] = []
        if source is not None:
            actions.append(source.close)
        actions.append(
            lambda: close_descriptors(runtime.values(), "cleanup runtime cleanup")
        )
        if run_fd is not None:
            actions.append(lambda: os.close(run_fd))
        actions.append(base.close)
        run_cleanup_actions(actions, "cleanup command resource cleanup")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Prepare and clean an isolated GitHub.com PR worktree",
        allow_abbrev=False,
    )
    commands = result.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare-github-pr", allow_abbrev=False)
    prepare.add_argument(
        "--root",
        required=True,
        help=(
            "canonical concrete non-root absolute repository path "
            "(relative paths such as '.' and unresolved symlink forms are rejected)"
        ),
    )
    prepare.add_argument("--slug", required=True)
    prepare.add_argument("--pr", required=True)
    status = commands.add_parser("worktree-status", allow_abbrev=False)
    status.add_argument("--worktree", required=True)
    cleanup = commands.add_parser("cleanup-github-pr", allow_abbrev=False)
    cleanup.add_argument("--worktree", required=True)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "prepare-github-pr":
            prepare_github_pr(arguments.root, arguments.slug, arguments.pr)
        elif arguments.command == "worktree-status":
            worktree_status(arguments.worktree)
        elif arguments.command == "cleanup-github-pr":
            cleanup_github_pr(arguments.worktree)
        else:  # pragma: no cover - argparse owns this invariant.
            raise WorktreeError("unsupported command")
    except WorktreeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
