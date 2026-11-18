#!/usr/bin/env python3
"""Check recorded claim evidence against current and preserved archive versions."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

from archive import Archive, DEFAULT_DATA


def body_hash(item):
    return hashlib.sha256((item.get('body') or '').encode()).hexdigest()


class SourceIndex:
    def __init__(self,data_dir=DEFAULT_DATA):
        self.archive=Archive(data_dir) if (Path(data_dir).expanduser()/'evidence.sqlite3').exists() else None
        self.cache={}

    def get(self,key):
        if key not in self.cache:
            row=self.archive.db.execute('SELECT * FROM objects WHERE key=?',(key,)).fetchone() if self.archive else None
            self.cache[key]=dict(row) if row else None
        return self.cache[key]

    def state(self,claim):
        if self.archive is None:return {'state':'unverified','reason':'Private archive is unavailable'}
        row=self.get(claim['source_key'])
        if row is None:return {'state':'missing','reason':'Source key is absent from the archive'}
        if not row['active']:return {'state':'inactive','reason':'Source is inactive; its previous versions remain archived'}
        if claim.get('source_body_sha256')!=row['body_hash']:
            return {'state':'changed','reason':'Source body differs from the interpreted version'}
        item=json.loads(row['payload'])
        quote=claim.get('evidence_quote','')
        if item['kind']=='pr' and quote and quote not in (item.get('body') or '') and quote not in item.get('title',''):
            return {'state':'changed','reason':'Recorded title/body quote is absent from the current PR'}
        expected_title=claim.get('source_title_sha256')
        if expected_title and expected_title!=hashlib.sha256((item.get('title') or '').encode()).hexdigest():
            return {'state':'changed','reason':'Source title changed'}
        expected_object=claim.get('source_object_sha256')
        if expected_object and expected_object!=row['object_hash']:
            return {'state':'changed','reason':'Source metadata or anchor changed'}
        for key,expected in claim.get('related_source_versions',{}).items():
            related=self.get(key)
            if related is None or not related['active'] or related['object_hash']!=expected['object_sha256']:
                return {'state':'changed','reason':'Supporting/retraction context changed','related_key':key}
        return {'state':'current','reason':'Recorded source versions match the archive; current code behavior is not attested'}

    def recorded(self,claim):
        if self.archive is None:return None
        expected=claim.get('source_object_sha256')
        if expected:
            row=self.archive.db.execute('SELECT payload FROM versions WHERE key=? AND object_hash=?',
                                        (claim['source_key'],expected)).fetchone()
            return json.loads(row['payload']) if row else None
        for row in self.archive.db.execute('SELECT payload FROM versions WHERE key=?',(claim['source_key'],)):
            item=json.loads(row['payload'])
            if body_hash(item)==claim.get('source_body_sha256'):return item
        return None

    def validate(self,claim):
        state=self.state(claim);problems=[]
        source=self.recorded(claim)
        if source is None:
            problems.append('Recorded source version is unavailable')
        else:
            quote=claim.get('evidence_quote','')
            if not quote or len(quote.split())>10:problems.append('Evidence quote must contain 1-10 exact words')
            elif quote not in (source.get('body') or '') and not (source['kind']=='pr' and quote in source.get('title','')):
                problems.append('Quote is absent from the recorded body/title')
            if claim.get('source_url')!=source.get('url'):problems.append('Source URL differs from the recorded version')
            if claim.get('source_author') and claim['source_author']!=source.get('author'):
                problems.append('Source author differs from the recorded version')
        return {'claim_id':claim['claim_id'],'source_key':claim['source_key'],
                'source_state':state['state'],'source_validation':state,'problems':problems}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,help='Defaults to the selected data directory under references/')
    parser.add_argument('--data-dir',type=Path,default=DEFAULT_DATA)
    parser.add_argument('--limit',type=int,default=20)
    parser.add_argument('--strict',action='store_true',help='Fail on stale/unverified evidence or invalid recorded quotes')
    args=parser.parse_args()
    references = args.data_dir.expanduser() / 'references'
    if args.ledger is None:
        args.ledger = references / 'rule-ledger.jsonl'
    index=SourceIndex(args.data_dir);states=collections.Counter();findings=[];seen=set()
    for line in args.ledger.read_text().splitlines():
        if not line.strip():continue
        row=json.loads(line);result=index.validate(row);states[result['source_state']]+=1
        if row['claim_id'] in seen:result['problems'].append('Duplicate claim ID')
        seen.add(row['claim_id'])
        if result['problems'] or result['source_state']!='current':findings.append(result)
    limit=max(1,min(args.limit,100))
    print(json.dumps({'claims':sum(states.values()),'source_states':dict(states),
          'findings':len(findings),'shown':min(limit,len(findings)),'more':len(findings)>limit,
          'records':findings[:limit]},indent=2,ensure_ascii=True))
    return 1 if args.strict and findings else 0


if __name__=='__main__':raise SystemExit(main())
