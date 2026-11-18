#!/usr/bin/env python3
"""Search the portable sourced rule ledger without loading the whole archive."""
import argparse
import json
from pathlib import Path
from archive import DEFAULT_DATA
from ledger import SourceIndex

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('term',nargs='?',default='')
    parser.add_argument('--author')
    parser.add_argument('--classification')
    parser.add_argument('--data-dir',type=Path,default=DEFAULT_DATA)
    parser.add_argument('--current-only',action='store_true',help='Show only claims whose source/context versions remain current')
    parser.add_argument('--limit',type=int,default=20)
    parser.add_argument('--ledger',type=Path,help='Defaults to the selected data directory under references/')
    args=parser.parse_args()
    references = args.data_dir.expanduser() / 'references'
    if args.ledger is None:
        args.ledger = references / 'rule-ledger.jsonl'
    if not args.ledger.exists():raise SystemExit('No rule ledger is installed; use the references and report unverified history coverage')
    aliases=[args.author.lower()] if args.author else []
    identity_path=references / 'reviewer-identities.json'
    if args.author and identity_path.exists():
        for identity in json.loads(identity_path.read_text())['identities']:
            names=[name.lower() for name in identity['aliases']]
            if args.author.lower() in names:aliases=names
    matched=0;shown=0;excluded=0;limit=max(1,min(args.limit,100));index=SourceIndex(args.data_dir)
    with args.ledger.open() as source:
        for line in source:
            if not line.strip():continue
            row=json.loads(line)
            if args.term.lower() not in json.dumps(row,ensure_ascii=False).lower():continue
            if args.author and not any(alias in row.get('author','').lower() for alias in aliases):continue
            if args.classification and args.classification!=row.get('classification'):continue
            validation=index.state(row)
            if args.current_only and validation['state']!='current':excluded+=1;continue
            matched+=1
            if shown<limit:
                print(json.dumps({**row,'source_state':validation['state'],'source_validation':validation},ensure_ascii=True));shown+=1
    print(json.dumps({'matched':matched,'shown':shown,'more':matched>shown,'noncurrent_excluded':excluded}))

if __name__=='__main__':main()
