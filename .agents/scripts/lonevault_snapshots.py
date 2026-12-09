"""Atomic local snapshots of the encrypted pass store. Called inside a vault visit."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile


STAMP = '%Y%m%dT%H%M%S.%fZ'
NAME = re.compile(r'\d{8}T\d{6}\.\d{6}Z')
ARCHIVE = 'store.tar'
CHECKSUM = ARCHIVE + '.sha256'


class SnapshotError(OSError):
    """A snapshot diagnostic safe to display without private paths or values."""


def digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
        return result.hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def archive_member(member):
    name = Path(member.name).name
    if member.isdir():
        if name == '.git':
            raise ValueError('Unexpected repository in password store')
        member.mode = 0o700
    elif member.isfile() and (name.endswith('.gpg') or name in ('.gpg-id', '.gpg-id.sig')
                              or (name == '.keep' and member.size == 0)):
        member.mode = 0o600
    else:
        raise ValueError('Unexpected file type in password store')
    member.uid = member.gid = member.mtime = 0
    member.uname = member.gname = ''
    member.pax_headers = {}
    return member


def retained(stamps, today):
    """Seven latest plus daily, weekly and monthly UTC recovery points."""
    keep = set(stamps[-7:])
    week = today - timedelta(days=today.weekday())
    periods = set()
    for stamp in reversed(stamps):
        day = datetime.strptime(stamp, STAMP).date()
        weeks = (week - (day - timedelta(days=day.weekday()))).days // 7
        months = (today.year - day.year) * 12 + today.month - day.month
        for unit, age, limit in [('day', (today - day).days, 7), ('week', weeks, 4), ('month', months, 3)]:
            if 1 <= age <= limit and (unit, age) not in periods:
                keep.add(stamp)
                periods.add((unit, age))
    return keep


def clear_incomplete(base):
    # Only remove helper work directories whose immediate contents we recognize.
    for path in base.iterdir():
        if not re.fullmatch(r'\.writing-[a-z0-9_]{8}|\.retired-' + NAME.pattern, path.name):
            continue
        if path.is_symlink() or not path.is_dir():
            continue
        children = list(path.iterdir())
        if all(p.name in (ARCHIVE, CHECKSUM) and not p.is_symlink() and p.is_file() for p in children):
            for child in children:
                child.unlink()
            path.rmdir()


def prune(base, stamps, today):
    keep = retained(stamps, today)
    for old in stamps:
        if old not in keep:
            folder = base / old
            if {p.name for p in folder.iterdir()} == {ARCHIVE, CHECKSUM}:
                retired = base / ('.retired-' + old)
                folder.rename(retired)
                (retired / ARCHIVE).unlink()
                (retired / CHECKSUM).unlink()
                retired.rmdir()
    sync_dir(base)


def snapshot(root):
    store = root / 'store'
    if store.is_symlink() or (store / '.gpg-id').is_symlink():
        raise ValueError('Linked store or recipient policy')
    if not (store / '.gpg-id').is_file():
        if store.exists() and any(p.name != '.keep' for p in store.iterdir()):
            raise ValueError('Nonempty store has no recipient policy')
        return None
    base = root / 'snapshots'
    base.mkdir(mode=0o700, exist_ok=True)
    info = base.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError('Expected a private snapshot directory')
    clear_incomplete(base)
    stamps = sorted(p.name for p in base.iterdir() if NAME.fullmatch(p.name)
                    and not p.is_symlink() and p.is_dir())
    with tempfile.TemporaryDirectory(prefix='.writing-', dir=base) as name:
        tmp = Path(name)
        path = tmp / ARCHIVE
        with path.open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            with tarfile.open(fileobj=stream, mode='w', dereference=False) as archive:
                archive.add(store, arcname='store', filter=archive_member)
            stream.flush()
            os.fsync(stream.fileno())
        checksum = digest(path)
        line = f'{checksum}  {ARCHIVE}\n'
        if stamps:
            previous = base / stamps[-1]
            manifest, data = previous / CHECKSUM, previous / ARCHIVE
            if (not manifest.is_symlink() and manifest.is_file() and manifest.read_text() == line
                    and not data.is_symlink() and data.is_file() and digest(data) == checksum):
                prune(base, stamps, datetime.now(timezone.utc).date())
                return None
        with (tmp / CHECKSUM).open('x') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
        now = datetime.now(timezone.utc)
        stamp = now.strftime(STAMP)
        if stamps and stamp <= stamps[-1]:
            stamp = (datetime.strptime(stamps[-1], STAMP) + timedelta(microseconds=1)).strftime(STAMP)
        sync_dir(tmp)
        tmp.rename(base / stamp)
        sync_dir(base)
    prune(base, stamps + [stamp], now.date())
    return stamp


@contextmanager
def store_change(root, action, record):
    # Fail promptly on overlapping or nested writers. Lookups never take this lock.
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mode = fcntl.LOCK_SH if action == 'backup' else fcntl.LOCK_EX
        try:
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SnapshotError('Another managed vault write or backup is active. Retry when it finishes.') from None
        if action == 'backup':
            yield
            return

        def capture(phase):
            try:
                stamp = snapshot(root)
            except (OSError, ValueError, tarfile.TarError) as exc:
                if phase == 'after':
                    raise SnapshotError('Write completed but snapshot processing failed. Retry with the snapshot action.') from exc
                raise SnapshotError('Snapshot processing failed before the write. Check space, ownership and store contents.') from exc
            if stamp:
                record(stamp, phase)
        capture('before')
        yield
        if action != 'snapshot':
            capture('after')
    finally:
        os.close(fd)
