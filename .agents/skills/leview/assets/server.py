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

"""Serve one generated Leview artifact on an atomically selected local port."""

from __future__ import annotations

import argparse
import atexit
import datetime
import email.utils
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import io
import os
from pathlib import Path
import re
import stat
import sys
import threading
import urllib.parse
import webbrowser


if (
    globals().get("_LEVIEW_SERVER_IMPORT_COMPLETE", False)
    or "_STARTUP_ROOT_OWNER" in globals()
    or "_ROOT_ANCHOR_CLEANUP" in globals()
    or "_ROOT_ANCHOR_STATE" in globals()
    or "_ROOT_ANCHOR_LOCK" in globals()
    or "ROOT_DESCRIPTOR" in globals()
    or "ROOT_OPEN_ERROR" in globals()
    or "_ROOT_DESCRIPTOR_CLEANUP" in globals()
    or "_ROOT_DESCRIPTOR_LOCK" in globals()
    or "_RETAINED_ROOT_PATH" in globals()
    or "_RETAINED_ROOT_IDENTITY" in globals()
):
    raise RuntimeError(
        "reloading the Leview server module is unsafe; start a new process"
    )
_LEVIEW_SERVER_IMPORT_COMPLETE = True


try:
    ROOT = Path(os.path.abspath(os.path.normpath(os.fspath(Path(__file__))))).parent
except (OSError, TypeError, ValueError) as error:
    raise RuntimeError("unable to normalize the lexical Leview server path") from error
ROOT_RESOLVED = ROOT
MAX_INDEX_BYTES = 8 * 1024 * 1024
MAX_CONCURRENT_REQUESTS = 32
REQUEST_SOCKET_TIMEOUT_SECONDS = 15


def filesystem_identity(metadata: os.stat_result) -> tuple[int, int]:
    return metadata.st_dev, metadata.st_ino


def stable_file_state(metadata: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


HOST_HEADER_RE = re.compile(
    r"(?P<address>[0-9]{1,3}(?:\.[0-9]{1,3}){3})"
    r"(?::(?P<port>[0-9]{1,5}))?\Z"
)


class UnsafeReviewPath(ValueError):
    """Raised when a request cannot be resolved inside the review root."""


class SecureOpenUnavailable(RuntimeError):
    """Raised when the platform cannot confine descriptor-relative traversal."""


class _RequestThreads(list[threading.Thread]):
    """Track non-daemon workers with ``ThreadingMixIn`` close semantics."""

    def append(self, thread: threading.Thread) -> None:
        self.reap()
        if not thread.daemon:
            super().append(thread)

    def reap(self) -> None:
        self[:] = (thread for thread in self if thread.is_alive())

    def join(self) -> None:
        threads = self[:]
        self.clear()
        for thread in threads:
            thread.join()


class _RequestLease:
    """Transfer exactly one bounded request slot from acceptor to worker."""

    def __init__(self, slots: threading.BoundedSemaphore) -> None:
        self._slots = slots
        self._lock = threading.Lock()
        self._state = "pending"

    def claim(self) -> bool:
        """Let the worker own the slot unless the acceptor cancelled first."""
        with self._lock:
            if self._state == "cancelled":
                return False
            if self._state != "pending":
                raise RuntimeError("the request lease was claimed more than once")
            self._state = "worker"
            return True

    def cancel(self) -> bool:
        """Release a slot only when no worker completed the handoff."""
        with self._lock:
            if self._state != "pending":
                return False
            self._state = "cancelled"
        self._slots.release()
        return True

    def finish(self) -> None:
        """Release a successfully claimed worker slot exactly once."""
        with self._lock:
            if self._state != "worker":
                raise RuntimeError("the request lease has no active worker")
            self._state = "finished"
        self._slots.release()


def _close_descriptor(descriptor: int) -> None:
    """Best-effort close for an internally owned descriptor."""
    try:
        os.close(descriptor)
    except OSError:
        pass


def _run_cleanup_actions(actions, context: str) -> None:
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
    add_note = getattr(pending, "add_note", None)
    if callable(add_note):
        add_note(f"{context}: {failures} cleanup operation(s) also failed")


def _close_descriptors(descriptors, context: str) -> None:
    unique = [
        descriptor
        for descriptor in dict.fromkeys(descriptors)
        if isinstance(descriptor, int) and descriptor >= 0
    ]
    _run_cleanup_actions(
        (
            lambda descriptor=descriptor: _close_descriptor(descriptor)
            for descriptor in unique
        ),
        context,
    )


def _descriptor_transfer_checkpoint(_context: str) -> None:
    """Fault-injection checkpoint after an fd is retained by its next owner."""


def _fdopen_transfer_checkpoint(_context: str) -> None:
    """Fault-injection checkpoint after a file object accepts an owned fd."""


def _source_return_checkpoint(_context: str) -> None:
    """Fault-injection checkpoint after a response source is staged for return."""


def _close_owned_resources(source, descriptors, context: str) -> None:
    """Close one file object and distinct raw fds exactly once, all-attempted."""
    aliases: set[int] = set()
    actions = []
    if source is not None:
        try:
            source_descriptor = source.fileno()
        except (AttributeError, OSError, ValueError):
            source_descriptor = None
        if isinstance(source_descriptor, int) and source_descriptor >= 0:
            aliases.add(source_descriptor)
        actions.append(source.close)
    actions.extend(
        lambda descriptor=descriptor: _close_descriptor(descriptor)
        for descriptor in dict.fromkeys(descriptors)
        if isinstance(descriptor, int)
        and descriptor >= 0
        and descriptor not in aliases
    )
    _run_cleanup_actions(actions, context)


def secure_open_flags(*, directory: bool) -> int:
    """Return fail-closed flags for one descriptor-relative path component."""
    if os.open not in getattr(os, "supports_dir_fd", set()):
        raise SecureOpenUnavailable(
            "this platform does not support descriptor-relative file opening"
        )
    required = ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")
    if any(not hasattr(os, name) for name in required):
        raise SecureOpenUnavailable(
            "this platform cannot refuse symlinks during directory traversal"
        )
    flags = os.O_RDONLY
    flags |= getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= os.O_NOFOLLOW
    if directory:
        flags |= os.O_DIRECTORY
    else:
        # Opening a FIFO for reading can otherwise block before fstat can reject
        # it. O_NONBLOCK has no effect on ordinary files.
        flags |= getattr(os, "O_NONBLOCK", 0)
    return flags


def verify_directory_bindings(
    bindings: list[tuple[int, str, tuple[int, int]]],
    context: str,
) -> None:
    """Require every retained lexical path component to keep its opened inode."""
    for parent_descriptor, name, expected_identity in bindings:
        try:
            metadata = os.stat(
                name,
                dir_fd=parent_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            raise SecureOpenUnavailable(
                f"{context} path changed while it was opened"
            ) from error
        if filesystem_identity(metadata) != expected_identity:
            raise SecureOpenUnavailable(
                f"{context} path changed while it was opened"
            )


def close_directory_bindings(
    bindings: list[tuple[int, str, tuple[int, int]]],
) -> None:
    _close_descriptors(
        (parent_descriptor for parent_descriptor, _name, _identity in bindings),
        "directory-binding cleanup",
    )


def open_bound_root_descriptor(
    root: Path,
) -> tuple[int, list[tuple[int, str, tuple[int, int]]]]:
    """Open one lexical absolute directory from ``/`` without following components."""
    try:
        lexical_root = Path(os.path.abspath(os.path.normpath(os.fspath(root))))
    except (OSError, TypeError, ValueError) as error:
        raise SecureOpenUnavailable(
            "unable to normalize the trusted review root"
        ) from error
    if not lexical_root.is_absolute():
        raise SecureOpenUnavailable("the trusted review root must be absolute")

    descriptor: int | None = None
    owned_descriptors: set[int] = set()
    bindings: list[tuple[int, str, tuple[int, int]]] = []
    try:
        try:
            descriptor = os.open(lexical_root.anchor, secure_open_flags(directory=True))
            owned_descriptors.add(descriptor)
        except SecureOpenUnavailable:
            raise
        except OSError as error:
            raise SecureOpenUnavailable(
                f"unable to open the trusted filesystem root: {error}"
            ) from error
        for part in lexical_root.parts[1:]:
            child: int | None = None
            try:
                try:
                    child = os.open(
                        part,
                        secure_open_flags(directory=True),
                        dir_fd=descriptor,
                    )
                except (OSError, TypeError, ValueError) as error:
                    raise SecureOpenUnavailable(
                        "unable to traverse the lexical trusted review root without "
                        f"following links: {part}"
                    ) from error
                metadata = os.fstat(child)
                if not stat.S_ISDIR(metadata.st_mode):
                    raise SecureOpenUnavailable(
                        "the configured review root contains a non-directory component"
                    )
                owned_descriptors.add(child)
                bindings.append(
                    (descriptor, part, filesystem_identity(metadata))
                )
                descriptor = child
                _descriptor_transfer_checkpoint("bound-root child transfer")
                child = None
            finally:
                if child is not None and child not in owned_descriptors:
                    _close_descriptor(child)
                elif child is not None:
                    # ``descriptor`` and ``child`` can temporarily alias after
                    # transfer. The retained owned set is the sole cleanup owner.
                    pass
        verify_directory_bindings(bindings, "the trusted review root")
        result = descriptor
        _descriptor_transfer_checkpoint("bound-root result transfer")
        owned_descriptors.clear()
        return result, bindings
    except BaseException:
        if descriptor is not None:
            owned_descriptors.add(descriptor)
        owned_descriptors.update(
            parent_descriptor for parent_descriptor, _name, _identity in bindings
        )
        _close_descriptors(owned_descriptors, "bound-root acquisition cleanup")
        raise


def open_root_descriptor(
    root: Path,
    expected_identity: tuple[int, int] | None = None,
) -> int:
    """Open a lexical root safely, optionally checking a captured final identity."""
    descriptor: int | None = None
    result: int | None = None
    bindings: list[tuple[int, str, tuple[int, int]]] = []
    try:
        descriptor, bindings = open_bound_root_descriptor(root)
        metadata = os.fstat(descriptor)
        if (
            expected_identity is not None
            and filesystem_identity(metadata) != expected_identity
        ):
            raise SecureOpenUnavailable(
                "the configured review root changed while it was opened"
            )
        result = descriptor
        descriptor = None
        _descriptor_transfer_checkpoint("root-descriptor result transfer")
        return result
    finally:
        if sys.exc_info()[1] is not None and result is not None:
            descriptor = result
        descriptors = [descriptor] if descriptor is not None else []
        descriptors.extend(
            parent_descriptor
            for parent_descriptor, _name, _identity in bindings
        )
        _close_descriptors(descriptors, "root-descriptor acquisition cleanup")


class _RootDescriptorOwner:
    """Privately own one directory fd and issue identity-checked duplicates."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._descriptor = -1
        self._identity: tuple[int, int] | None = None
        self._bindings: list[tuple[int, str, tuple[int, int]]] = []
        self._error: BaseException | None = None

    def acquire(self, opener) -> None:
        """Acquire and validate one fd, closing it on every abnormal exit."""
        self._acquire(opener, retain_bindings=False)

    def acquire_bound(self, opener) -> None:
        """Acquire one fd together with every lexical ancestor binding."""
        self._acquire(opener, retain_bindings=True)

    def _acquire(self, opener, *, retain_bindings: bool) -> None:
        descriptor: int | None = None
        candidate_descriptor: int | None = None
        bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            if retain_bindings:
                descriptor, bindings = opener()
            else:
                descriptor = opener()
            candidate_descriptor = descriptor
            metadata = os.fstat(descriptor)
            if not stat.S_ISDIR(metadata.st_mode):
                raise SecureOpenUnavailable(
                    "the trusted review-root descriptor is not a directory"
                )
            identity = filesystem_identity(metadata)
            with self._lock:
                if self._descriptor >= 0:
                    raise RuntimeError("the descriptor owner is already initialized")
                self._descriptor = descriptor
                self._identity = identity
                self._bindings = bindings
                self._error = None
                descriptor = None
                bindings = []
        except BaseException:
            cleanup_descriptors: list[int] = []
            if descriptor is not None:
                cleanup_descriptors.append(descriptor)
            cleanup_descriptors.extend(
                parent_descriptor
                for parent_descriptor, _name, _identity in bindings
            )
            with self._lock:
                if (
                    candidate_descriptor is not None
                    and self._descriptor == candidate_descriptor
                ):
                    cleanup_descriptors.append(self._descriptor)
                    cleanup_descriptors.extend(
                        parent_descriptor
                        for parent_descriptor, _name, _identity in self._bindings
                    )
                    # Bypass a fault-injecting __setattr__ during rollback so the
                    # owner cannot expose a descriptor that cleanup is retiring.
                    object.__setattr__(self, "_descriptor", -1)
                    object.__setattr__(self, "_identity", None)
                    object.__setattr__(self, "_bindings", [])
                    object.__setattr__(
                        self,
                        "_error",
                        SecureOpenUnavailable(
                            "descriptor acquisition was interrupted"
                        ),
                    )
            _close_descriptors(
                cleanup_descriptors,
                "descriptor-owner acquisition rollback",
            )
            raise

    def set_unavailable(self, error: BaseException) -> None:
        with self._lock:
            if self._descriptor >= 0:
                raise RuntimeError("cannot replace an owned descriptor with an error")
            self._identity = None
            self._bindings = []
            self._error = error

    @property
    def identity(self) -> tuple[int, int] | None:
        with self._lock:
            return self._identity

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._descriptor < 0

    def duplicate(self) -> int:
        """Return one checked, caller-owned duplicate without racing close."""
        duplicate: int | None = None
        with self._lock:
            if self._descriptor < 0 or self._identity is None:
                message = "the trusted review-root descriptor is unavailable"
                if self._error is not None:
                    message += f": {self._error}"
                raise SecureOpenUnavailable(message) from self._error
            try:
                verify_directory_bindings(
                    self._bindings,
                    "the trusted review root",
                )
                try:
                    duplicate = os.dup(self._descriptor)
                except OSError as error:
                    raise SecureOpenUnavailable(
                        "unable to duplicate the trusted review-root descriptor"
                    ) from error
                metadata = os.fstat(duplicate)
                if (
                    not stat.S_ISDIR(metadata.st_mode)
                    or filesystem_identity(metadata) != self._identity
                ):
                    raise SecureOpenUnavailable(
                        "the trusted review-root descriptor changed unexpectedly"
                    )
                return duplicate
            except BaseException:
                if duplicate is not None:
                    _close_descriptor(duplicate)
                raise

    def verify(self) -> None:
        """Recheck the retained descriptor and every lexical ancestor binding."""
        with self._lock:
            if self._descriptor < 0 or self._identity is None:
                message = "the trusted review-root descriptor is unavailable"
                if self._error is not None:
                    message += f": {self._error}"
                raise SecureOpenUnavailable(message) from self._error
            verify_directory_bindings(
                self._bindings,
                "the trusted review root",
            )
            metadata = os.fstat(self._descriptor)
            if (
                not stat.S_ISDIR(metadata.st_mode)
                or filesystem_identity(metadata) != self._identity
            ):
                raise SecureOpenUnavailable(
                    "the trusted review-root descriptor changed unexpectedly"
                )

    def close(self) -> None:
        """Retire the descriptor exactly once."""
        descriptor = -1
        bindings: list[tuple[int, str, tuple[int, int]]] = []
        try:
            with self._lock:
                descriptor = self._descriptor
                bindings = self._bindings
                try:
                    self._descriptor = -1
                    self._identity = None
                    self._bindings = []
                    self._error = SecureOpenUnavailable(
                        "the trusted review-root descriptor has been closed"
                    )
                except BaseException:
                    object.__setattr__(self, "_descriptor", -1)
                    object.__setattr__(self, "_identity", None)
                    object.__setattr__(self, "_bindings", [])
                    object.__setattr__(
                        self,
                        "_error",
                        SecureOpenUnavailable(
                            "the trusted review-root descriptor has been closed"
                        ),
                    )
                    raise
        finally:
            descriptors = [descriptor]
            descriptors.extend(
                parent_descriptor
                for parent_descriptor, _name, _identity in bindings
            )
            _close_descriptors(descriptors, "descriptor-owner close cleanup")


_STARTUP_ROOT_PATH = ROOT_RESOLVED
_STARTUP_ROOT_OWNER = _RootDescriptorOwner()


def duplicate_startup_root_descriptor() -> int:
    """Duplicate the first-import root anchor without reopening its path."""
    return _STARTUP_ROOT_OWNER.duplicate()


def detached_root_descriptor() -> int:
    """Use the startup anchor, except for an identity-checked test override."""
    if (
        ROOT_RESOLVED == _STARTUP_ROOT_PATH
        and ROOT_IDENTITY == _STARTUP_ROOT_OWNER.identity
    ):
        return duplicate_startup_root_descriptor()
    return open_root_descriptor(ROOT_RESOLVED, ROOT_IDENTITY)


def close_startup_root_descriptor() -> None:
    """Idempotently retire the private process-lifetime trust anchor."""
    global ROOT_IDENTITY
    _STARTUP_ROOT_OWNER.close()
    ROOT_IDENTITY = None


try:
    try:
        _STARTUP_ROOT_OWNER.acquire_bound(
            lambda: open_bound_root_descriptor(_STARTUP_ROOT_PATH)
        )
    except SecureOpenUnavailable as error:
        _STARTUP_ROOT_OWNER.set_unavailable(error)
    ROOT_IDENTITY: tuple[int, int] | None = _STARTUP_ROOT_OWNER.identity
    _ROOT_ANCHOR_CLEANUP = close_startup_root_descriptor
    atexit.register(_ROOT_ANCHOR_CLEANUP)
except BaseException:
    _STARTUP_ROOT_OWNER.close()
    raise


def request_path_parts(value: str) -> tuple[tuple[str, ...], urllib.parse.SplitResult]:
    """Decode one request target into non-traversing relative components."""
    try:
        split = urllib.parse.urlsplit(value)
        try:
            decoded = urllib.parse.unquote(split.path, errors="surrogatepass")
        except UnicodeDecodeError:
            decoded = urllib.parse.unquote(split.path)
    except (UnicodeError, ValueError) as error:
        raise UnsafeReviewPath from error
    if split.scheme or split.netloc or "\x00" in decoded or "\\" in decoded:
        raise UnsafeReviewPath
    parts: list[str] = []
    for part in decoded.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise UnsafeReviewPath
        parts.append(part)
    return tuple(parts), split


def directory_redirect_location(
    parts: tuple[str, ...], split: urllib.parse.SplitResult
) -> str:
    """Build one canonical root-relative directory URL from validated components."""
    try:
        encoded_parts = tuple(
            urllib.parse.quote(part, safe="", encoding="utf-8", errors="strict")
            for part in parts
        )
    except UnicodeError as error:
        raise UnsafeReviewPath from error
    # A single literal leading slash keeps the Location root-relative even when
    # the request target used repeated or percent-encoded separators. Fragments
    # are client-side and are never part of a valid HTTP request target here.
    canonical_path = "/" + "/".join(encoded_parts) + "/"
    return urllib.parse.urlunsplit(("", "", canonical_path, split.query, ""))


def open_relative_target(
    root_descriptor: int, parts: tuple[str, ...]
) -> tuple[int, os.stat_result]:
    """Open one request target without ever resolving a pathname outside root."""
    current: int | None = None
    owned_descriptors: set[int] = set()
    result_transferred = False
    try:
        current = os.dup(root_descriptor)
        owned_descriptors.add(current)
        for index, part in enumerate(parts):
            final = index == len(parts) - 1
            following: int | None = None
            try:
                try:
                    following = os.open(
                        part,
                        secure_open_flags(directory=not final),
                        dir_fd=current,
                    )
                except FileNotFoundError:
                    raise
                except (OSError, TypeError, ValueError) as error:
                    raise UnsafeReviewPath from error
                owned_descriptors.add(following)
                current = following
                _descriptor_transfer_checkpoint("relative-target child transfer")
                following = None
            finally:
                if following is not None and following not in owned_descriptors:
                    _close_descriptor(following)
        metadata = os.fstat(current)
        if not (stat.S_ISDIR(metadata.st_mode) or stat.S_ISREG(metadata.st_mode)):
            raise UnsafeReviewPath
        result = current
        _descriptor_transfer_checkpoint("relative-target result transfer")
        owned_descriptors.remove(result)
        result_transferred = True
        _descriptor_transfer_checkpoint("relative-target post-result transfer")
        return result, metadata
    finally:
        if current is not None and (
            sys.exc_info()[1] is not None or not result_transferred
        ):
            owned_descriptors.add(current)
        _close_descriptors(owned_descriptors, "relative-target traversal cleanup")


def open_directory_index(
    directory_descriptor: int, index_pages: tuple[str, ...]
) -> tuple[int, os.stat_result, str] | None:
    """Open the first regular, non-symlink index relative to an opened directory."""
    for index_page in index_pages:
        if not index_page or index_page in {".", ".."} or "/" in index_page:
            raise UnsafeReviewPath
        descriptor: int | None = None
        owned_descriptors: set[int] = set()
        result_transferred = False
        try:
            try:
                descriptor = os.open(
                    index_page,
                    secure_open_flags(directory=False),
                    dir_fd=directory_descriptor,
                )
                owned_descriptors.add(descriptor)
            except FileNotFoundError:
                continue
            except (OSError, TypeError, ValueError) as error:
                raise UnsafeReviewPath from error
            metadata = os.fstat(descriptor)
            if stat.S_ISREG(metadata.st_mode):
                result = descriptor
                _descriptor_transfer_checkpoint("directory-index result transfer")
                owned_descriptors.remove(result)
                result_transferred = True
                _descriptor_transfer_checkpoint("directory-index post-result transfer")
                return result, metadata, index_page
        finally:
            if descriptor is not None and (
                sys.exc_info()[1] is not None or not result_transferred
            ):
                owned_descriptors.add(descriptor)
            _close_descriptors(owned_descriptors, "directory-index selection cleanup")
    return None


def read_index_snapshot(
    root_descriptor: int,
) -> tuple[bytes, int, float] | None:
    """Read one bounded stable root index through an already trusted root fd."""
    descriptor: int | None = None
    source = None
    owned_descriptors: set[int] = set()
    descriptor_transferred_to_source = False
    try:
        try:
            descriptor, metadata = open_relative_target(
                root_descriptor,
                ("index.html",),
            )
            owned_descriptors.add(descriptor)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(metadata.st_mode):
            return None
        if metadata.st_size > MAX_INDEX_BYTES:
            raise SecureOpenUnavailable(
                f"generated viewer exceeds the {MAX_INDEX_BYTES}-byte safety limit"
            )
        source = os.fdopen(descriptor, "rb")
        _fdopen_transfer_checkpoint("index-snapshot file-object transfer")
        owned_descriptors.remove(descriptor)
        descriptor_transferred_to_source = True
        payload = source.read(MAX_INDEX_BYTES + 1)
        final_metadata = os.fstat(source.fileno())
        try:
            named_metadata = os.stat(
                "index.html",
                dir_fd=root_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            raise SecureOpenUnavailable(
                "generated viewer path changed while it was snapshotted"
            ) from error
        if (
            len(payload) != metadata.st_size
            or len(payload) > MAX_INDEX_BYTES
            or stable_file_state(final_metadata) != stable_file_state(metadata)
            or filesystem_identity(named_metadata) != filesystem_identity(metadata)
        ):
            raise SecureOpenUnavailable(
                "generated viewer changed while it was snapshotted"
            )
        return payload, len(payload), metadata.st_mtime
    except UnsafeReviewPath as error:
        raise SecureOpenUnavailable(
            "generated viewer is not a safe regular file"
        ) from error
    finally:
        if descriptor is not None and not descriptor_transferred_to_source:
            owned_descriptors.add(descriptor)
        _close_owned_resources(
            source,
            owned_descriptors,
            "index-snapshot resource cleanup",
        )


def host_header_is_allowed(value: str, server_address: tuple[object, ...]) -> bool:
    """Accept the literal bound loopback and exact effective HTTP port."""
    match = HOST_HEADER_RE.fullmatch(value)
    if match is None:
        return False
    try:
        requested_address = ipaddress.ip_address(match.group("address"))
        bound_address = ipaddress.ip_address(str(server_address[0]))
        port_text = match.group("port")
        requested_port = 80 if port_text is None else int(port_text, 10)
        bound_port = int(server_address[1])
    except (ValueError, IndexError, TypeError):
        return False
    return (
        requested_address.version == 4
        and requested_address.is_loopback
        and requested_address == bound_address
        and requested_port == bound_port
    )


class ReviewHandler(SimpleHTTPRequestHandler):
    """Static handler with review-friendly defaults and no directory listing."""

    error_content_type = "text/plain; charset=utf-8"
    error_message_format = "%(code)d %(message)s\n"

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        host_values = self.headers.get_all("Host", [])
        if len(host_values) != 1 or not host_header_is_allowed(
            host_values[0], self.server.server_address
        ):
            self.send_error(421, "Host must match the local Leview URL")
            return False
        return True

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        super().end_headers()

    def list_directory(self, _path: str):
        self.send_error(403, "Directory listing is disabled")
        return None

    def guess_type(self, path: str) -> str:
        """Execute only the generated viewer; serve every other artifact as inert text."""
        try:
            candidate = Path(path)
        except (TypeError, ValueError):
            return "text/plain; charset=utf-8"
        if candidate.name == "index.html":
            return "text/html; charset=utf-8"
        return "text/plain; charset=utf-8"

    def translate_path(self, path: str) -> str:
        """Validate a path for compatibility; request serving uses the opened fd."""
        parts, _split = request_path_parts(path)
        descriptor: int | None = None
        root_descriptor: int | None = None
        owned_root = False
        try:
            root_descriptor, owned_root = self.request_root_descriptor()
            descriptor, _metadata = open_relative_target(root_descriptor, parts)
            return str(ROOT_RESOLVED.joinpath(*parts))
        except FileNotFoundError as error:
            raise UnsafeReviewPath from error
        finally:
            try:
                if descriptor is not None:
                    _close_descriptor(descriptor)
            finally:
                if owned_root and root_descriptor is not None:
                    _close_descriptor(root_descriptor)

    def request_root_descriptor(self) -> tuple[int, bool]:
        """Return the server trust anchor, or a safe per-request test fallback."""
        descriptor: int | None = None
        try:
            if hasattr(self, "server"):
                server = self.server
                duplicate = getattr(server, "duplicate_root_descriptor", None)
                if not callable(duplicate):
                    raise UnsafeReviewPath
                try:
                    descriptor = duplicate()
                except SecureOpenUnavailable as error:
                    raise UnsafeReviewPath from error
            else:
                # Detached tests may replace both root globals. This path stays
                # confined and identity-checked, and attached handlers never use it.
                descriptor = detached_root_descriptor()
            return descriptor, True
        except BaseException:
            if descriptor is not None:
                _close_descriptor(descriptor)
            raise

    @staticmethod
    def content_type_for(parts: tuple[str, ...]) -> str:
        # Aggregate viewers can link to nested package indexes from a single
        # lreview-root server. Treat only canonical index pages as executable
        # HTML; evidence and source artifacts remain inert text.
        if parts and parts[-1] == "index.html":
            return "text/html; charset=utf-8"
        return "text/plain; charset=utf-8"

    def request_index_snapshot(self) -> tuple[io.BytesIO, int, float]:
        """Open the server's immutable root viewer, with a safe detached fallback."""
        if hasattr(self, "server"):
            duplicate = getattr(self.server, "open_index_snapshot", None)
            if not callable(duplicate):
                raise UnsafeReviewPath
            try:
                return duplicate()
            except SecureOpenUnavailable as error:
                raise UnsafeReviewPath from error

        root_descriptor: int | None = None
        try:
            root_descriptor = detached_root_descriptor()
            try:
                snapshot = read_index_snapshot(root_descriptor)
            except SecureOpenUnavailable as error:
                raise UnsafeReviewPath from error
            if snapshot is None:
                raise FileNotFoundError("missing generated viewer")
            payload, size, modified = snapshot
            return io.BytesIO(payload), size, modified
        finally:
            if root_descriptor is not None:
                _close_descriptor(root_descriptor)

    def send_open_source(
        self,
        source,
        *,
        size: int,
        modified: float,
        content_type: str,
    ):
        """Send headers for one already selected source and transfer its ownership."""
        if "If-Modified-Since" in self.headers and "If-None-Match" not in self.headers:
            try:
                modified_since = email.utils.parsedate_to_datetime(
                    self.headers["If-Modified-Since"]
                )
            except (TypeError, IndexError, OverflowError, ValueError):
                pass
            else:
                if modified_since.tzinfo is None:
                    modified_since = modified_since.replace(
                        tzinfo=datetime.timezone.utc
                    )
                if modified_since.tzinfo is datetime.timezone.utc:
                    last_modified = datetime.datetime.fromtimestamp(
                        modified, datetime.timezone.utc
                    ).replace(microsecond=0)
                    if last_modified <= modified_since:
                        self.send_response(HTTPStatus.NOT_MODIFIED)
                        self.end_headers()
                        source.close()
                        return None

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Last-Modified", self.date_time_string(modified))
        self.end_headers()
        return source

    def send_head(self):
        descriptor: int | None = None
        root_descriptor: int | None = None
        source = None
        returned_source = None
        owned_root = False
        owned_descriptors: set[int] = set()
        descriptor_transferred_to_source = False
        try:
            path_parts, split = request_path_parts(self.path)
            if path_parts == ("index.html",) or (
                not path_parts and split.path.endswith("/")
            ):
                source, size, modified = self.request_index_snapshot()
                result = self.send_open_source(
                    source,
                    size=size,
                    modified=modified,
                    content_type="text/html; charset=utf-8",
                )
                returned_source = result
                source = None
                _source_return_checkpoint("send-head root-source return")
                return returned_source
            root_descriptor, owned_root = self.request_root_descriptor()
            descriptor, metadata = open_relative_target(root_descriptor, path_parts)
            owned_descriptors.add(descriptor)
            logical_parts = path_parts
            if stat.S_ISDIR(metadata.st_mode):
                if not split.path.endswith("/"):
                    self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                    self.send_header(
                        "Location",
                        directory_redirect_location(path_parts, split),
                    )
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                opened_index = open_directory_index(descriptor, tuple(self.index_pages))
                if opened_index is None:
                    return self.list_directory(str(ROOT_RESOLVED.joinpath(*path_parts)))
                index_descriptor, index_metadata, index_page = opened_index
                owned_descriptors.add(index_descriptor)
                descriptor = index_descriptor
                _descriptor_transfer_checkpoint("send-head directory-index transfer")
                metadata = index_metadata
                logical_parts = (*path_parts, index_page)

            content_type = self.content_type_for(logical_parts)
            source = os.fdopen(descriptor, "rb")
            _fdopen_transfer_checkpoint("send-head file-object transfer")
            owned_descriptors.remove(descriptor)
            descriptor_transferred_to_source = True
            result = self.send_open_source(
                source,
                size=metadata.st_size,
                modified=metadata.st_mtime,
                content_type=content_type,
            )
            returned_source = result
            source = None
            _source_return_checkpoint("send-head file-source return")
            return returned_source
        except FileNotFoundError:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        except UnsafeReviewPath:
            self.send_error(404, "Review artifact not found")
            return None
        finally:
            if sys.exc_info()[1] is not None and returned_source is not None:
                source = returned_source
            if descriptor is not None and not descriptor_transferred_to_source:
                owned_descriptors.add(descriptor)
            if owned_root and root_descriptor is not None:
                owned_descriptors.add(root_descriptor)
            _close_owned_resources(
                source,
                owned_descriptors,
                "request resource cleanup",
            )

    def log_message(self, format_string: str, *args: object) -> None:
        message = (format_string % args).encode("unicode_escape").decode("ascii")
        sys.stderr.write("[leview] " + message + "\n")


class ReviewServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = MAX_CONCURRENT_REQUESTS

    def __init__(self, server_address, RequestHandlerClass, bind_and_activate=True):
        self._root_descriptor_owner = _RootDescriptorOwner()
        self._index_snapshot_lock = threading.Lock()
        self._index_snapshot: tuple[bytes, int, float] | None = None
        self._request_slots = threading.BoundedSemaphore(MAX_CONCURRENT_REQUESTS)
        try:
            self._root_descriptor_owner.acquire(
                duplicate_startup_root_descriptor
            )
            root_descriptor: int | None = None
            try:
                root_descriptor = self._root_descriptor_owner.duplicate()
                snapshot = read_index_snapshot(root_descriptor)
                with self._index_snapshot_lock:
                    self._index_snapshot = snapshot
            finally:
                if root_descriptor is not None:
                    _close_descriptor(root_descriptor)
            super().__init__(server_address, RequestHandlerClass, bind_and_activate)
        except BaseException:
            try:
                super().server_close()
            except BaseException:
                # Base initialization may fail before installing its socket;
                # preserve the initiating exception after best-effort cleanup.
                pass
            try:
                self.retire_index_snapshot()
            except BaseException:
                pass
            try:
                self.close_root_descriptor()
            except BaseException:
                pass
            raise

    def get_request(self):
        """Apply a finite read/write deadline before a worker parses HTTP."""
        request = None
        try:
            request, client_address = super().get_request()
            request.settimeout(REQUEST_SOCKET_TIMEOUT_SECONDS)
            return request, client_address
        except BaseException:
            if request is not None:
                try:
                    request.close()
                except BaseException:
                    pass
            raise

    def process_request(self, request, client_address) -> None:
        """Reject excess accepted sockets before allocating another worker."""
        if not self._request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        lease = _RequestLease(self._request_slots)
        try:
            if self.block_on_close:
                vars(self).setdefault("_threads", _RequestThreads())
            thread = threading.Thread(
                target=self._process_request_with_lease,
                args=(request, client_address, lease),
            )
            thread.daemon = self.daemon_threads
            self._threads.append(thread)
            thread.start()
        except BaseException as error:
            if lease.cancel():
                # The accepted socket is still ours when no worker claimed it.
                # Close it here as well as re-raising because BaseServer only
                # catches Exception, not interruption-style BaseException.
                self.shutdown_request(request)
                raise
            # A custom Thread.start implementation can raise after the worker
            # has begun. The worker owns both the request and slot in that race,
            # so suppress an ordinary startup failure to prevent the accept loop
            # from closing its live socket. Interruption-style BaseExceptions
            # must still reach main's shutdown path; BaseServer catches only
            # Exception, so re-raising them does not transfer request ownership.
            if not isinstance(error, Exception):
                raise

    def _process_request_with_lease(
        self,
        request,
        client_address,
        lease: _RequestLease,
    ) -> None:
        """Run one handed-off request and return its slot on every exit."""
        if not lease.claim():
            return
        try:
            self.process_request_thread(request, client_address)
        finally:
            lease.finish()

    def close_root_descriptor(self) -> None:
        """Dispose the trust anchor once, including partial-init failure paths."""
        self._root_descriptor_owner.close()

    @property
    def root_descriptor_closed(self) -> bool:
        return self._root_descriptor_owner.closed

    def duplicate_root_descriptor(self) -> int:
        """Give one caller a checked root fd without racing server shutdown."""
        _STARTUP_ROOT_OWNER.verify()
        return self._root_descriptor_owner.duplicate()

    def open_index_snapshot(self) -> tuple[io.BytesIO, int, float]:
        """Return a request-owned reader for the immutable generated viewer."""
        _STARTUP_ROOT_OWNER.verify()
        with self._index_snapshot_lock:
            snapshot = self._index_snapshot
            if snapshot is None:
                raise SecureOpenUnavailable("the generated viewer snapshot is unavailable")
            payload, size, modified = snapshot
            return io.BytesIO(payload), size, modified

    def retire_index_snapshot(self) -> None:
        """Idempotently prevent new readers and release the retained payload."""
        with self._index_snapshot_lock:
            self._index_snapshot = None

    @property
    def index_snapshot_available(self) -> bool:
        with self._index_snapshot_lock:
            return self._index_snapshot is not None

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            try:
                self.retire_index_snapshot()
            finally:
                self.close_root_descriptor()


def port_number(value: str) -> int:
    try:
        port = int(value, 10)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be an integer") from error
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return port


def loopback_host(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("host must be a numeric IPv4 loopback address") from error
    if address.version != 4 or not address.is_loopback:
        raise argparse.ArgumentTypeError("host must be an IPv4 loopback address")
    return value


def create_server(host: str = "127.0.0.1", port: int = 0) -> ReviewServer:
    handler = partial(ReviewHandler, directory=str(ROOT))
    return ReviewServer((host, port), handler)


def browser_url(host: str, port: int) -> str:
    display_host = f"[{host}]" if ":" in host else host
    if port == 80:
        return f"http://{display_host}/"
    return f"http://{display_host}:{port}/"


def server_index_is_regular(server: ReviewServer) -> bool:
    """Report whether construction retained a bounded stable viewer snapshot."""
    if not server.index_snapshot_available:
        return False

    source = None
    try:
        source, _, _ = server.open_index_snapshot()
        return True
    finally:
        if source is not None:
            source.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve this Leview report on a local available port."
    )
    parser.add_argument(
        "--host",
        type=loopback_host,
        default="127.0.0.1",
        help="numeric IPv4 loopback address (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=port_number,
        default=0,
        help="local port; 0 asks the OS for an available port (default: 0)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="open the selected URL in the default browser",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server: ReviewServer | None = None

    try:
        try:
            server = create_server(args.host, args.port)
            if not server_index_is_regular(server):
                print(
                    f"error: missing generated viewer: {ROOT / 'index.html'}",
                    file=sys.stderr,
                )
                return 2
        except SecureOpenUnavailable as error:
            print(
                f"error: unable to serve this review securely: {error}",
                file=sys.stderr,
            )
            return 2
        except PermissionError as error:
            print(
                "error: this environment does not permit local listening "
                f"sockets: {error}",
                file=sys.stderr,
            )
            return 2
        except OSError as error:
            requested = f"{args.host}:{args.port}"
            print(f"error: unable to bind {requested}: {error}", file=sys.stderr)
            return 2

        try:
            selected_host, selected_port = server.server_address[:2]
            url = browser_url(str(selected_host), int(selected_port))
            print(f"Leview report: {url}", flush=True)
            print("Press Ctrl+C to stop.", flush=True)
            if args.open:
                try:
                    opened = webbrowser.open(url)
                except (OSError, webbrowser.Error) as error:
                    print(
                        f"warning: unable to open the browser automatically: {error}",
                        file=sys.stderr,
                    )
                else:
                    if not opened:
                        print(
                            "warning: no browser accepted the URL; open it manually",
                            file=sys.stderr,
                        )
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopping Leview server.", flush=True)
        return 0
    finally:
        if server is not None:
            server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
