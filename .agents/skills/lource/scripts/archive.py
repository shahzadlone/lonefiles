#!/usr/bin/env python3
"""Private versioned evidence storage, durable review queues and literal queries."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse

DEFAULT_DATA = Path(os.environ.get('LOURCE_DATA_DIR', Path.home()/'.local/share/lource'))
DEFAULT_REPOSITORY = 'sourcenetwork/defradb.rs'
COMPLETED_DISPOSITIONS = {'interpreted', 'non-substantive-read', 'automation-excluded',
                          'structural-excluded', 'duplicate-of-interpreted'}
INTERPRETED_DISPOSITIONS = {'interpreted', 'non-substantive-read', 'duplicate-of-interpreted'}
KINDS = {'pr', 'issue_comment', 'review_comment', 'review', 'commit_comment', 'commit'}
GENERATED_MERGE = re.compile(r'\s*Merge (?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64}) into (?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\s*\Z')


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def repository_for(item):
    url = urlparse(item.get('url') or '')
    parts = url.path.strip('/').split('/')
    inferred = '/'.join(parts[:2]) if url.hostname in {'github.com', 'www.github.com'} and len(parts) >= 2 else None
    return item.get('repository') or inferred or DEFAULT_REPOSITORY


def validate_item(item):
    if not isinstance(item, dict):
        raise ValueError('Each normalized record must be an object')
    kind = item.get('kind')
    if kind not in KINDS:
        raise ValueError('Unsupported normalized kind: ' + str(kind))
    key = item.get('key')
    pattern = r'commit:(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})' if kind == 'commit' else re.escape(kind) + r':[0-9]+'
    if not isinstance(key, str) or re.fullmatch(pattern, key) is None:
        raise ValueError('Key must use the kind prefix and source ID: ' + str(key))
    if not isinstance(item.get('body'), str):
        raise ValueError('Normalized body must be a string: ' + key)
    pr = item.get('pr')
    if pr is not None and (type(pr) is not int or pr <= 0):
        raise ValueError('pr must be a positive integer: ' + key)
    issue_number = item.get('issue_number')
    if issue_number is not None:
        if type(issue_number) is not int or issue_number <= 0:
            raise ValueError('issue_number must be a positive integer: ' + key)
        if kind != 'issue_comment':
            raise ValueError('Only issue_comment accepts issue_number context: ' + key)
        if pr is not None:
            raise ValueError('Evidence cannot name both pr and issue_number: ' + key)
    ordinary_issue_comment = kind == 'issue_comment' and issue_number is not None
    if kind in {'pr', 'issue_comment', 'review_comment', 'review'} and pr is None and not ordinary_issue_comment:
        raise ValueError('PR evidence requires an integer pr: ' + key)
    if 'bot' in item and type(item['bot']) is not bool:
        raise ValueError('bot must be boolean: ' + key)
    for field in ('author', 'url', 'body_format', 'title'):
        if item.get(field) is not None and not isinstance(item[field], str):
            raise ValueError(field + ' must be a string or null: ' + key)
    for field in ('created_at', 'updated_at', 'submitted_at', 'date'):
        value = item.get(field)
        if value is not None:
            try:
                stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
            except (AttributeError, TypeError, ValueError) as exc:
                raise ValueError('Invalid timestamp ' + field + ': ' + key) from exc
            if stamp.tzinfo is None:
                raise ValueError('Timestamp requires a UTC offset: ' + key)
    repository = repository_for(item)
    parsed = urlparse(item.get('url') or '')
    if not item.get('repository') and (parsed.hostname not in {'github.com', 'www.github.com'} or len(parsed.path.strip('/').split('/')) < 2):
        raise ValueError('Import needs a repository or an identifying GitHub URL: ' + key)
    if not isinstance(repository, str) or re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository) is None:
        raise ValueError('repository must be owner/name: ' + key)
    if item.get('repository') and item.get('url'):
        without = {k: v for k, v in item.items() if k != 'repository'}
        parsed = urlparse(item['url'])
        if parsed.hostname in {'github.com', 'www.github.com'} and repository.casefold() != repository_for(without).casefold():
            raise ValueError('repository disagrees with GitHub URL: ' + key)
    # Index inferred scope separately; changing the supplied payload would
    # invalidate portable object-version hashes on an export/import round trip.
    return dict(item)


class Archive:
    def __init__(self, root=DEFAULT_DATA):
        self.root = Path(root).expanduser()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root/'evidence.sqlite3')
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=NORMAL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS objects (
          key TEXT PRIMARY KEY, kind TEXT NOT NULL, pr INTEGER, author TEXT,
          body_hash TEXT NOT NULL, object_hash TEXT NOT NULL, payload TEXT NOT NULL,
          observed_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS versions (
          key TEXT, object_hash TEXT, payload TEXT NOT NULL, observed_at TEXT NOT NULL,
          PRIMARY KEY(key, object_hash));
        CREATE TABLE IF NOT EXISTS analyses (
          key TEXT, body_hash TEXT, disposition TEXT NOT NULL, receipt TEXT NOT NULL,
          PRIMARY KEY(key, body_hash));
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS receipt_details (
          key TEXT, body_hash TEXT, receipt_sha256 TEXT NOT NULL, reason TEXT,
          duplicate_of TEXT, object_hash TEXT, context_reviewed INTEGER NOT NULL,
          recorded_at TEXT NOT NULL, PRIMARY KEY(key, body_hash));
        CREATE TABLE IF NOT EXISTS context_receipts (
          id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, object_hash TEXT NOT NULL,
          receipt_sha256 TEXT NOT NULL, reason TEXT, recorded_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS archive_state (
          id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, changed_at TEXT);
        INSERT OR IGNORE INTO archive_state VALUES (1,0,NULL);
        CREATE TABLE IF NOT EXISTS change_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, kind TEXT NOT NULL,
          body_hash TEXT NOT NULL, object_hash TEXT NOT NULL, repository TEXT NOT NULL,
          observed_at TEXT NOT NULL, reason TEXT, run_id TEXT,
          acknowledged_at TEXT, acknowledgement TEXT);
        CREATE TABLE IF NOT EXISTS imports (
          id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
          source_path TEXT NOT NULL, source_sha256 TEXT NOT NULL, imported_at TEXT NOT NULL,
          claimed_scope TEXT NOT NULL, claimed_complete INTEGER NOT NULL,
          imported_count INTEGER NOT NULL DEFAULT 0, changed_count INTEGER NOT NULL DEFAULT 0,
          status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS import_records (
          import_id INTEGER NOT NULL, key TEXT NOT NULL, object_hash TEXT NOT NULL,
          PRIMARY KEY(import_id,key));
        CREATE INDEX IF NOT EXISTS object_pr ON objects(pr);
        CREATE INDEX IF NOT EXISTS object_author ON objects(author);
        CREATE INDEX IF NOT EXISTS pending_changes ON change_events(acknowledged_at,key);
        ''')
        columns = {r['name'] for r in self.db.execute('PRAGMA table_info(objects)')}
        with self.db:
            if 'repository' not in columns:
                self.db.execute("ALTER TABLE objects ADD COLUMN repository TEXT NOT NULL DEFAULT 'sourcenetwork/defradb.rs'")
            if 'body_text' not in columns:
                self.db.execute("ALTER TABLE objects ADD COLUMN body_text TEXT NOT NULL DEFAULT ''")
                for row in self.db.execute('SELECT key,payload FROM objects').fetchall():
                    self.db.execute('UPDATE objects SET body_text=? WHERE key=?',
                                    ((json.loads(row['payload']).get('body') or ''), row['key']))
        # Keep analyses' original four columns, including direct legacy INSERT callers.
        for table in ('analyses', 'receipt_details', 'context_receipts', 'change_events'):
            for action in ('INSERT', 'UPDATE', 'DELETE'):
                self.db.execute('''CREATE TRIGGER IF NOT EXISTS revision_{}_{} AFTER {} ON {}
                    BEGIN UPDATE archive_state SET revision=revision+1,
                    changed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=1; END'''.format(table, action, action, table))
        self.db.commit()
        os.chmod(self.root/'evidence.sqlite3', 0o600)

    def _event(self, row, kind, reason=None, run_id=None):
        self.db.execute('''INSERT INTO change_events
            (key,kind,body_hash,object_hash,repository,observed_at,reason,run_id)
            VALUES (?,?,?,?,?,?,?,?)''',
            (row['key'], kind, row['body_hash'], row['object_hash'], row['repository'], now(), reason, run_id))

    def put(self, item, run_id=None):
        body = item.get('body') or ''
        body_hash = hashlib.sha256(body.encode()).hexdigest()
        # Preserve callers' payload/hash convention; repository is also independently indexed.
        object_hash = digest(item)
        old = self.db.execute('SELECT * FROM objects WHERE key=?', (item['key'],)).fetchone()
        repository = repository_for(item)
        changed = old is None or old['object_hash'] != object_hash or not old['active'] or old['repository'] != repository
        if not changed:
            return False
        encoded = json.dumps(item, ensure_ascii=True)
        stamp = now()
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO versions VALUES (?,?,?,?)',
                            (item['key'], object_hash, encoded, stamp))
            self.db.execute('''INSERT INTO objects
              (key,kind,pr,author,body_hash,object_hash,payload,observed_at,active,repository,body_text)
              VALUES (?,?,?,?,?,?,?,?,1,?,?) ON CONFLICT(key) DO UPDATE SET
              kind=excluded.kind,pr=excluded.pr,author=excluded.author,body_hash=excluded.body_hash,
              object_hash=excluded.object_hash,payload=excluded.payload,observed_at=excluded.observed_at,
              active=1,repository=excluded.repository,body_text=excluded.body_text''',
              (item['key'], item['kind'], item.get('pr'), item.get('author'), body_hash,
               object_hash, encoded, stamp, repository, body))
            row = self.db.execute('SELECT * FROM objects WHERE key=?', (item['key'],)).fetchone()
            if old is None:
                self._event(row, 'created', run_id=run_id)
            else:
                if old['body_hash'] != body_hash:
                    self._event(row, 'body', run_id=run_id)
                old_metadata = {k: v for k, v in json.loads(old['payload']).items() if k != 'body'}
                metadata = {k: v for k, v in item.items() if k != 'body'}
                if digest(old_metadata) != digest(metadata) or old['repository'] != repository:
                    self._event(row, 'metadata', run_id=run_id)
                if not old['active']:
                    self._event(row, 'reactivated', run_id=run_id)
        return True

    def deactivate(self, key, reason='source no longer present', run_id=None):
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError('Deactivation requires a reason')
        with self.db:
            row = self.db.execute('SELECT * FROM objects WHERE key=? AND active=1', (key,)).fetchone()
            if row is None:
                return False
            self.db.execute('UPDATE objects SET active=0,observed_at=? WHERE key=?', (now(), key))
            self._event(row, 'tombstone', reason, run_id)
        return True

    def setting(self, key, default=None):
        row = self.db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row['value']) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', (key, json.dumps(value, ensure_ascii=True)))

    def objects(self, kind=None):
        sql = 'SELECT payload FROM objects WHERE active=1'
        args = ()
        if kind:
            sql += ' AND kind=?'
            args = (kind,)
        return [json.loads(r['payload']) for r in self.db.execute(sql, args)]

    def _valid_disposition(self, row, disposition, reason=None, duplicate_of=None, staged=None, visited=None):
        if disposition not in COMPLETED_DISPOSITIONS:
            return False
        item = json.loads(row['payload'])
        if disposition == 'automation-excluded':
            return item.get('bot') is True or (item.get('kind') == 'commit' and
                  isinstance(item.get('author'), str) and item['author'].strip().casefold().endswith('[bot]'))
        if disposition == 'structural-excluded':
            body = item.get('body') or ''
            return not body.strip() or (reason == 'generated-merge-heads-only' and item.get('kind') == 'commit' and GENERATED_MERGE.fullmatch(body) is not None)
        if disposition == 'duplicate-of-interpreted':
            if not duplicate_of or duplicate_of == row['key']:
                return False
            if staged and duplicate_of in staged:
                target = staged[duplicate_of]
                return target['body_hash'] == row['body_hash'] and target['disposition'] in INTERPRETED_DISPOSITIONS
            visited = set(visited or ())
            if row['key'] in visited:
                return False
            visited.add(row['key'])
            target = self.db.execute('''SELECT o.*,a.disposition,d.reason,d.duplicate_of FROM objects o JOIN analyses a
                ON o.key=a.key AND o.body_hash=a.body_hash LEFT JOIN receipt_details d
                ON o.key=d.key AND o.body_hash=d.body_hash WHERE o.key=? AND o.active=1''', (duplicate_of,)).fetchone()
            return bool(target and target['body_hash'] == row['body_hash'] and
                        target['disposition'] in INTERPRETED_DISPOSITIONS and
                        self._valid_disposition(target, target['disposition'], target['reason'], target['duplicate_of'], visited=visited))
        return True

    def changes(self, include_acknowledged=False, key=None):
        clauses, values = [], []
        if not include_acknowledged:
            clauses.append('acknowledged_at IS NULL')
        if key is not None:
            clauses.append('key=?')
            values.append(key)
        sql = 'SELECT * FROM change_events' + (' WHERE ' + ' AND '.join(clauses) if clauses else '') + ' ORDER BY id'
        return [dict(r) for r in self.db.execute(sql, values)]

    def pending(self):
        bodies = []
        for row in self.db.execute('''SELECT o.*,a.disposition,d.reason,d.duplicate_of FROM objects o
          LEFT JOIN analyses a ON o.key=a.key AND o.body_hash=a.body_hash
          LEFT JOIN receipt_details d ON o.key=d.key AND o.body_hash=d.body_hash WHERE o.active=1 ORDER BY o.key'''):
            if not self._valid_disposition(row, row['disposition'], row['reason'], row['duplicate_of']):
                bodies.append({'key': row['key'], 'kind': row['kind'], 'repository': row['repository'],
                               'body_sha256': row['body_hash'], 'object_sha256': row['object_hash']})
        return {'bodies': bodies, 'changes': self.changes()}

    def versions(self, key):
        current = self.db.execute('SELECT object_hash,active FROM objects WHERE key=?', (key,)).fetchone()
        records = []
        for r in self.db.execute('SELECT * FROM versions WHERE key=? ORDER BY observed_at,object_hash', (key,)):
            records.append({'key': key, 'object_sha256': r['object_hash'], 'observed_at': r['observed_at'],
                            'current': bool(current and current['object_hash'] == r['object_hash']),
                            'active': bool(current and current['active']), 'payload': json.loads(r['payload'])})
        return {'key': key, 'versions': records, 'events': self.changes(True, key)}

    def ack(self, event_ids, reason='explicit context review'):
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError('Acknowledgement requires a reason')
        ids = list(dict.fromkeys(event_ids))
        if any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError('Acknowledgement requires positive event IDs')
        if any(self.db.execute('SELECT 1 FROM change_events WHERE id=?', (i,)).fetchone() is None for i in ids):
            raise ValueError('Unknown change event ID')
        count = 0
        with self.db:
            for event_id in ids:
                cursor = self.db.execute('''UPDATE change_events SET acknowledged_at=?,acknowledgement=?
                    WHERE id=? AND acknowledged_at IS NULL''', (now(), reason, event_id))
                count += cursor.rowcount
        return count

    def status(self):
        counts = {r['kind']: r['n'] for r in self.db.execute('SELECT kind,count(*) n FROM objects WHERE active=1 GROUP BY kind')}
        total = sum(counts.values())
        dispositions = {}
        ignored = 0
        for row in self.db.execute('''SELECT o.*,a.disposition,d.reason,d.duplicate_of FROM objects o
          JOIN analyses a ON o.key=a.key AND o.body_hash=a.body_hash
          LEFT JOIN receipt_details d ON o.key=d.key AND o.body_hash=d.body_hash WHERE o.active=1'''):
            if self._valid_disposition(row, row['disposition'], row['reason'], row['duplicate_of']):
                dispositions[row['disposition']] = dispositions.get(row['disposition'], 0) + 1
            else:
                ignored += 1
        accounted = sum(dispositions.values())
        analyzed = sum(dispositions.get(key, 0) for key in INTERPRETED_DISPOSITIONS)
        state = self.db.execute('SELECT * FROM archive_state WHERE id=1').fetchone()
        pending = self.db.execute('SELECT count(*) FROM change_events WHERE acknowledged_at IS NULL').fetchone()[0]
        stored = self.setting('interpretation_checkpoint')
        stale = False
        if stored:
            revision = stored.get('archive_revision')
            if revision is not None:
                stale = revision != state['revision']
            else:
                generated = stored.get('generated_at')
                latest_object = self.db.execute('SELECT max(observed_at) FROM objects').fetchone()[0]
                def stamp(value):
                    try:
                        return dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
                    except (AttributeError, TypeError, ValueError):
                        return None
                baseline = stamp(generated)
                changed = [stamp(x) for x in (latest_object, state['changed_at']) if x]
                stale = baseline is None or any(x is None or x.tzinfo is None or baseline.tzinfo is None or x > baseline for x in changed)
        checkpoint = dict(stored) if stored else stored
        if checkpoint is not None:
            checkpoint['stale'] = stale
            checkpoint['stored_complete'] = stored.get('complete')
            if stale:
                checkpoint['complete'] = False
        return {'counts': counts, 'objects': total, 'analyzed_current_bodies': analyzed,
                'unanalyzed_current_bodies': total-analyzed, 'checkpoint': self.setting('checkpoint'),
                'accounted_current_bodies': accounted, 'unaccounted_current_bodies': total-accounted,
                'ignored_incomplete_legacy_receipts': ignored, 'analysis_dispositions': dispositions,
                'source_pins': self.setting('source_pins'), 'text_collection_checkpoint': self.setting('text_collection_checkpoint'),
                'interpretation_checkpoint': checkpoint, 'interpretation_checkpoint_stale': stale,
                'interpretation_current': total == accounted and pending == 0,
                'pending_changes': pending, 'archive_revision': state['revision'], 'last_attempt': self.setting('last_attempt')}

    def coverage(self):
        status = self.status()
        return {'snapshot_kind': 'dated-archive-snapshot', 'generated_at': now(),
                'archive_revision': status['archive_revision'], 'complete': status['interpretation_current'],
                'pending_source_bodies': status['unaccounted_current_bodies'], 'pending_changes': status['pending_changes'],
                'snapshot_only': True, 'status': status}

    def receipt(self, path):
        path = Path(path)
        raw = path.read_bytes()
        data = json.loads(raw)
        records = data.get('records', data.get('inspected', []))
        if not isinstance(records, list):
            raise ValueError('Receipt must contain a records list')
        checked, seen = [], set()
        for record in records:
            key = record['key']
            if key in seen:
                raise ValueError('Receipt repeats a source: ' + key)
            seen.add(key)
            row = self.db.execute('SELECT * FROM objects WHERE key=?', (key,)).fetchone()
            if row is None:
                raise ValueError('Unknown receipt source: ' + key)
            context = record.get('context_reviewed') is True
            object_hash = record.get('object_sha256', record.get('object_hash'))
            if context and object_hash != row['object_hash']:
                raise ValueError('Context receipt needs matching object_sha256: ' + key)
            disposition = record.get('disposition')
            body_hash = record.get('body_sha256')
            if disposition is not None or not context:
                if disposition not in COMPLETED_DISPOSITIONS:
                    raise ValueError('Receipt needs an explicit completed disposition: ' + key)
                if not row['active'] or row['body_hash'] != body_hash:
                    raise ValueError('Receipt does not match current source: ' + key)
                staged = {c['key']: c for c in checked if c['disposition'] is not None}
                if not self._valid_disposition(row, disposition, record.get('reason'), record.get('duplicate_of'), staged):
                    raise ValueError('Receipt exclusion or duplicate proof is invalid: ' + key)
            checked.append({'key': key, 'body_hash': row['body_hash'], 'disposition': disposition,
                            'reason': record.get('reason'), 'duplicate_of': record.get('duplicate_of'),
                            'object_hash': object_hash, 'context': context})
        receipt_hash = hashlib.sha256(raw).hexdigest()
        with self.db:
            for c in checked:
                if c['disposition'] is not None:
                    values = (c['key'], c['body_hash'], c['disposition'], str(path))
                    old = self.db.execute('SELECT * FROM analyses WHERE key=? AND body_hash=?', values[:2]).fetchone()
                    if old is None or tuple(old) != values:
                        self.db.execute('INSERT OR REPLACE INTO analyses VALUES (?,?,?,?)', values)
                if c['disposition'] is not None:
                    details = (c['key'], c['body_hash'], receipt_hash, c['reason'], c['duplicate_of'], c['object_hash'], int(c['context']))
                    old = self.db.execute('SELECT * FROM receipt_details WHERE key=? AND body_hash=?', details[:2]).fetchone()
                    if old is None or tuple(old)[:-1] != details:
                        self.db.execute('INSERT OR REPLACE INTO receipt_details VALUES (?,?,?,?,?,?,?,?)', (*details, now()))
                if c['context']:
                    self.db.execute('''INSERT INTO context_receipts
                        (key,object_hash,receipt_sha256,reason,recorded_at) VALUES (?,?,?,?,?)''',
                        (c['key'], c['object_hash'], receipt_hash, c['reason'], now()))
                if c['disposition'] is not None:
                    self.db.execute('''UPDATE change_events SET acknowledged_at=?,acknowledgement=?
                      WHERE key=? AND body_hash=? AND kind IN ('created','body') AND acknowledged_at IS NULL''',
                      (now(), 'body receipt sha256:' + receipt_hash, c['key'], c['body_hash']))
                if c['context']:
                    self.db.execute('''UPDATE change_events SET acknowledged_at=?,acknowledgement=?
                      WHERE key=? AND object_hash=? AND acknowledged_at IS NULL''',
                      (now(), 'context receipt sha256:' + receipt_hash, c['key'], c['object_hash']))
        return len(checked)

    def import_jsonl(self, path, source=None, scope=None, complete=False):
        path = Path(path)
        raw = path.read_bytes()
        records, seen = [], set()
        for number, line in enumerate(raw.decode('utf-8').splitlines(), 1):
            if not line.strip():
                continue
            try:
                item = validate_item(json.loads(line))
            except (ValueError, TypeError) as exc:
                raise ValueError('Import line {}: {}'.format(number, exc)) from exc
            if item['key'] in seen:
                raise ValueError('Import repeats a source: ' + item['key'])
            seen.add(item['key'])
            records.append(item)
        with self.db:
            cursor = self.db.execute('''INSERT INTO imports
              (source,source_path,source_sha256,imported_at,claimed_scope,claimed_complete,status)
              VALUES (?,?,?,?,?,?,?)''', (source or str(path), str(path), hashlib.sha256(raw).hexdigest(), now(),
              json.dumps(scope, ensure_ascii=True), int(bool(complete)), 'in-progress'))
            import_id = cursor.lastrowid
        changed = 0
        for item in records:
            changed += self.put(item, run_id='import:' + str(import_id))
            with self.db:
                self.db.execute('INSERT INTO import_records VALUES (?,?,?)', (import_id, item['key'], digest(item)))
                self.db.execute('UPDATE imports SET imported_count=imported_count+1,changed_count=? WHERE id=?', (changed, import_id))
        with self.db:
            self.db.execute("UPDATE imports SET status='finished' WHERE id=?", (import_id,))
        return {'imported': len(records), 'changed': changed, 'import_id': import_id,
                'collection_completeness': 'unverified import claim; API checkpoint unchanged'}

    def search(self, term='', author=None, pr=None, limit=20, include_inactive=False, versions=False):
        term = term.casefold()
        found = []
        for row in self.db.execute('SELECT * FROM objects ORDER BY pr DESC,key'):
            if not row['active'] and not include_inactive:
                continue
            candidates = [(row['object_hash'], row['payload'], True, row['observed_at'])]
            if versions:
                candidates += [(r['object_hash'], r['payload'], False, r['observed_at']) for r in
                    self.db.execute('SELECT * FROM versions WHERE key=? AND object_hash!=? ORDER BY observed_at', (row['key'], row['object_hash']))]
            for object_hash, payload, current, observed in candidates:
                item = json.loads(payload)
                if author is not None and (item.get('author') or '').casefold() != author.casefold():
                    continue
                if pr is not None and item.get('pr') != pr:
                    continue
                text = (item.get('body') or '')
                if term not in text.casefold() and term not in (item.get('title') or '').casefold():
                    continue
                position = text.casefold().find(term)
                start = max(0, position-120)
                found.append({'key': row['key'], 'kind': item['kind'], 'pr': item.get('pr'), 'author': item.get('author'),
                              'repository': repository_for(item), 'url': item.get('url'), 'excerpt': text[start:start+700],
                              'object_sha256': object_hash, 'active': bool(row['active']), 'current_version': current, 'observed_at': observed})
        limit = max(1, min(limit, 100))
        return {'matched': len(found), 'shown': min(len(found), limit), 'more': len(found) > limit, 'records': found[:limit]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    sub.add_parser('pending')
    changes = sub.add_parser('changes'); changes.add_argument('--all', action='store_true'); changes.add_argument('--key')
    versions = sub.add_parser('versions'); versions.add_argument('key')
    ack = sub.add_parser('ack'); ack.add_argument('event_ids', nargs='+', type=int); ack.add_argument('--reason', required=True)
    coverage = sub.add_parser('coverage'); coverage.add_argument('--output', type=Path)
    search = sub.add_parser('search'); search.add_argument('term', nargs='?', default='')
    search.add_argument('--author'); search.add_argument('--pr', type=int); search.add_argument('--limit', type=int, default=20)
    search.add_argument('--include-inactive', action='store_true'); search.add_argument('--versions', action='store_true')
    get = sub.add_parser('get'); get.add_argument('key')
    imp = sub.add_parser('import'); imp.add_argument('path', type=Path); imp.add_argument('--source'); imp.add_argument('--scope'); imp.add_argument('--complete', action='store_true')
    receipt = sub.add_parser('receipt'); receipt.add_argument('path', type=Path)
    args = parser.parse_args()
    archive = Archive(args.data_dir)
    if args.command == 'status':
        result = archive.status()
    elif args.command == 'pending':
        result = archive.pending()
    elif args.command == 'changes':
        result = archive.changes(args.all, args.key)
    elif args.command == 'versions':
        result = archive.versions(args.key)
    elif args.command == 'ack':
        result = {'acknowledged': archive.ack(args.event_ids, args.reason)}
    elif args.command == 'coverage':
        result = archive.coverage()
        if args.output:
            args.output.write_text(json.dumps(result, indent=2, ensure_ascii=True) + '\n')
    elif args.command == 'import':
        result = archive.import_jsonl(args.path, args.source, args.scope, args.complete)
    elif args.command == 'receipt':
        result = {'recorded': archive.receipt(args.path)}
    elif args.command == 'get':
        row = archive.db.execute('SELECT payload FROM objects WHERE key=?', (args.key,)).fetchone()
        if row is None:
            raise SystemExit('Unknown evidence key')
        result = json.loads(row['payload'])
    else:
        result = archive.search(args.term, args.author, args.pr, args.limit, args.include_inactive, args.versions)
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == '__main__':
    main()
