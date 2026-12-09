#!/usr/bin/env -S python3 -B
"""Record a vault operation or resolve one configured credential for a consumer."""
import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import uuid

# Under Python safe-path mode, trust only this installed script directory for its sibling.
if __name__ == '__main__' and getattr(sys.flags, 'safe_path', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lonevault_snapshots import SnapshotError, store_change


ROOT = Path.home() / '.lonevault'
GATEWAY_FILE = Path.home() / '.config/source-llm/key'
ACTIONS = ('visit', 'list', 'read', 'add', 'modify', 'delete', 'backup', 'restore', 'verify')


def checked_owner(info, kind):
    if not kind(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError('Expected an owner-only vault directory or file')


def pi_harness():
    # Pi and Pi-Bolt share a provider file. Inspect executable metadata only.
    pid = os.getppid()
    try:
        while pid > 1:
            proc = Path('/proc') / str(pid)
            exe = (proc / 'exe').readlink()
            if Path.home() / '.pi-bolt' in exe.parents:
                return 'pi-bolt'
            if exe.name == 'node' and (proc / 'comm').read_text().strip() == 'pi':
                return 'pi'
            pid = int((proc / 'stat').read_text().rsplit(')', 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 'pi-family'


def append(log, fields):
    record = {'timestamp': datetime.now(timezone.utc).isoformat(), **fields}
    line = json.dumps(record, ensure_ascii=True) + '\n'
    fcntl.flock(log, fcntl.LOCK_EX)
    try:
        log.write(line)
        log.flush()
        os.fsync(log)
    finally:
        fcntl.flock(log, fcntl.LOCK_UN)


@contextmanager
def visit(action, purpose, *, consumer=None, entry=None, harness=None, model=None, writes_store=True):
    # Persist the intent before allowing the credential read or wrapped action.
    ROOT.mkdir(mode=0o700, exist_ok=True)
    directory = os.open(ROOT, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        checked_owner(os.fstat(directory), stat.S_ISDIR)
        flags = os.O_CREAT | os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open('visit.log', flags, 0o600, dir_fd=directory)
    finally:
        os.close(directory)
    with os.fdopen(fd, 'a', encoding='utf-8') as log:
        info = os.fstat(fd)
        checked_owner(info, stat.S_ISREG)
        if info.st_nlink != 1:
            raise PermissionError('Refusing a log with multiple hard links')
        op = uuid.uuid4().hex
        if harness == 'pi-family':
            harness = pi_harness()
            if harness == 'pi-family' and os.environ.get('LONEVAULT_HARNESS') in ('pi', 'pi-bolt'):
                harness = os.environ['LONEVAULT_HARNESS']
        fields = {
            'id': op, 'event': 'begin', 'action': action, 'purpose': purpose,
            'harness': harness or os.environ.get('LONEVAULT_HARNESS') or 'unknown',
            'model': model or os.environ.get('LONEVAULT_MODEL') or 'unknown',
            'session': os.environ.get('LONEVAULT_SESSION') or 'unknown',
            'project': os.environ.get('LONEVAULT_PROJECT') or os.getcwd(),
        }
        if consumer:
            fields['consumer'] = consumer
        if entry:
            fields['entry'] = entry
        for key, value in fields.items():
            if not value.isprintable() or len(value) > (4096 if key == 'project' else 512):
                raise ValueError('Use short, single-line vault metadata')
        append(log, fields)
        result = 'failed'
        try:
            def record(stamp, phase):
                append(log, {'id': op, 'event': 'snapshot', 'snapshot': stamp, 'phase': phase})
            guard = nullcontext()
            if writes_store and action in ('add', 'modify', 'delete', 'restore', 'snapshot', 'backup'):
                guard = store_change(ROOT, action, record)
            with guard:
                yield
            result = 'ok'
        finally:
            append(log, {'id': op, 'event': 'result', 'result': result})


def lookup(entry, consumer, purpose, *, harness=None, model=None):
    """A None entry selects the existing owner-only gateway file."""
    if entry is not None and (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_/-]*', entry)
                              or '..' in entry.split('/')):
        raise ValueError('Invalid vault entry name')
    with visit('runtime_lookup', purpose, consumer=consumer, entry=entry or 'ai/gateway/inference',
               harness=harness, model=model):
        if entry is None:
            if GATEWAY_FILE.parent.resolve() != GATEWAY_FILE.parent:
                raise PermissionError('Linked gateway directory')
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(GATEWAY_FILE, flags), 'rb') as stream:
                checked_owner(os.fstat(stream.fileno()), stat.S_ISREG)
                value = stream.read().strip()
        else:
            store = ROOT / 'store'
            recipient = store / '.gpg-id'
            ciphertext = store / (entry + '.gpg')
            if not recipient.is_file() or recipient.resolve() != recipient:
                raise ValueError('Initialize the Lonevault password store first')
            if not ciphertext.is_file() or ciphertext.resolve() != ciphertext:
                raise ValueError('Expected a regular encrypted entry in Lonevault')
            env = dict(os.environ, PASSWORD_STORE_DIR=str(store))
            result = subprocess.run(['pass', 'show', entry], env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, check=True)
            value = result.stdout.partition(b'\n')[0].removesuffix(b'\r')
        if not value or not all(32 <= byte < 127 for byte in value):
            raise ValueError('Expected a nonempty, single-line token')
        return value


def main(argv):
    # Arguments after -- are passed directly to the program and never logged.
    split = argv.index('--') if '--' in argv else len(argv)
    command = argv[split + 1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=(*ACTIONS, 'lookup', 'snapshot'))
    parser.add_argument('--purpose', required=True)
    parser.add_argument('--consumer')
    parser.add_argument('--harness')
    parser.add_argument('--model')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--entry')
    source.add_argument('--gateway-file', action='store_true')
    args = parser.parse_args(argv[:split])
    if not args.purpose.strip():
        parser.error('A purpose is required')
    if args.action == 'lookup':
        if command or not args.consumer or not (args.entry or args.gateway_file) or sys.stdout.isatty():
            parser.error('Lookup requires a consumer, one credential source and piped output')
        value = lookup(args.entry, args.consumer, args.purpose, harness=args.harness, model=args.model)
        sys.stdout.buffer.write(value + b'\n')
        return
    if args.action == 'snapshot':
        if command or args.entry or args.gateway_file:
            parser.error('The snapshot action takes no command or credential source')
        with visit('snapshot', args.purpose, consumer=args.consumer, harness=args.harness, model=args.model):
            if not (ROOT / 'store/.gpg-id').is_file():
                raise ValueError('Initialize the store before requesting a snapshot')
        return
    if args.entry or args.gateway_file or not command:
        parser.error('Supply the operation as -- program [arguments]')
    with visit(args.action, args.purpose, consumer=args.consumer, harness=args.harness, model=args.model):
        env = os.environ.copy()
        if args.action in ('add', 'modify', 'delete', 'restore'):
            env['PASSWORD_STORE_DIR'] = str(ROOT / 'store')
        subprocess.run(command, check=True, env=env)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode if exc.returncode > 0 else 128 - exc.returncode)
    except SnapshotError as exc:
        sys.exit(str(exc))
    except (ValueError, OSError) as exc:
        sys.exit(f'Vault operation failed ({type(exc).__name__}). Check permissions, storage and audit access.')
