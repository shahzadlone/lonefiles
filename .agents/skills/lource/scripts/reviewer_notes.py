#!/usr/bin/env python3
"""Render a comprehensive attributed view of the sourced ledger, without promotion."""
import argparse
import collections
import json
from pathlib import Path
from archive import DEFAULT_DATA, now
from ledger import SourceIndex

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--author', help='Defaults to the primary reviewer in the local identity record')
    parser.add_argument('--claim-prefix',help='Render a source-pass subset; use --author all for every author')
    parser.add_argument('--data-dir',type=Path,default=DEFAULT_DATA)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ledger',type=Path,help='Defaults to the selected data directory under references/')
    args=parser.parse_args()
    references = args.data_dir.expanduser() / 'references'
    if args.ledger is None:
        args.ledger = references / 'rule-ledger.jsonl'
    identity_record = json.loads((references / 'reviewer-identities.json').read_text())
    identities = identity_record['identities']
    if args.author is None:
        args.author = identity_record.get('default_author') or (identities[0]['login'] if identities else None)
        if not args.author:
            parser.error('Supply --author or set default_author in the local identity record')
    aliases=[args.author.lower()];display='All reviewers' if args.author=='all' else args.author
    for identity in identities:
        if args.author.lower() in [x.lower() for x in identity['aliases']]:
            aliases=[x.lower() for x in identity['aliases']];display=identity['display_name']
    selected=[];index=SourceIndex(args.data_dir)
    with args.ledger.open() as source:
        for line in source:
            if not line.strip():continue
            row=json.loads(line)
            if args.claim_prefix and not row['claim_id'].startswith(args.claim_prefix):continue
            if args.author=='all' or any(alias in row.get('source_author',row['author']).lower() for alias in aliases):selected.append(row)
    grouped=collections.defaultdict(list)
    for row in selected:grouped[row['classification']].append(row)
    lines=['# '+display+' - '+('selected source-pass' if args.claim_prefix else 'complete assembled')+' evidence notes','',
       'This view includes every attributed entry selected from the assembled ledger,',
       'including PR descriptions, direct comments, review bodies and commit messages.',
       'It does not promote scoped advice, proposals or historical defects into policy.',
       'Current Rust context and code shape govern. See coverage.json for the precise',
       'source cutoff, interpretation gaps and rendered-text/API distinction.','',
       'Generated snapshot: '+now()+'. Recheck evidence with rules.py or ledger.py',
       'before treating a historical claim as current; this file does not update itself.','',
       'Reviewer identity mappings and observed Git aliases are recorded in',
       'reviewer-identities.json; they are attribution context, not identity attestation.','',
       f'Entries: {len(selected)}. Canonical entries: {sum(not row.get("duplicate_of_claim_id") for row in selected)}. Distinct source bodies: {len({row["source_key"] for row in selected})}.','']
    if args.claim_prefix:lines+=['Source-pass filter: `'+args.claim_prefix+'`. Other entries remain in the full ledger.','']
    for classification in ['policy','preference','scoped-advice','one-off-defect','historical','context']:
        rows=grouped.get(classification,[])
        if not rows:continue
        lines+=['## '+classification+' statements (scope and adoption apply)','']
        for row in rows:
            validation=index.state(row)
            lines += ['- **'+row['claim_id']+'** ['+row['source_key']+']('+row['source_url']+'). '+row['statement'],
                      '','  Source author: '+str(row.get('source_author',row['author'])),
                      '','  Scope: '+row['scope'],
                      '','  Adoption: '+row['adoption']+'. Ledger status: '+row.get('ledger_status','evidence-only')+'.',
                      '','  Source state at generation: '+validation['state']+'. '+validation['reason']+'.',
                      '','  Reason/context: '+row['rationale'],'']
            if row.get('duplicate_of_claim_id'):
                lines+=['  Duplicate extraction of `'+row['duplicate_of_claim_id']+'`; not independent evidence.','']
    text='\n'.join(lines)
    if not text.isascii():raise SystemExit('Generated notes need ASCII typography; preserve original text only in the raw archive')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix('.tmp');temp.write_text(text);temp.replace(args.output)
    print(json.dumps({'entries':len(selected),'source_bodies':len({row['source_key'] for row in selected}),'output':str(args.output)}))

if __name__=='__main__':main()
