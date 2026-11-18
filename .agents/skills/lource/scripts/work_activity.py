#!/usr/bin/env python3
"""Normalize local work evidence from optional adapters or any provider export."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from standup_activity import (last_standup, stamp, window_bounds, activity_time,
                              filter_records, redact, SECRET)

SOURCE_OWNERS={'sourcenetwork','source-inc','gents-ai','shinzonetwork'}
SOURCE_TERMS=re.compile(r'\b(defradb|sourcehub|regolith|shinzo|mizu|gents|SR&ED)\b',re.I)

def repository(cwd,cache):
    if not cwd:return None
    if cwd not in cache:
        try:
            raw=subprocess.run(['git','-C',cwd,'config','--get','remote.origin.url'],
                capture_output=True,text=True,timeout=5).stdout.strip()
        except (FileNotFoundError,subprocess.TimeoutExpired):raw=''
        if raw.startswith('git@github.com:'):name=raw.split(':',1)[1]
        else:
            parsed=urlparse(raw)
            name=parsed.path.lstrip('/') if parsed.hostname=='github.com' else ''
        cache[cwd]=name.removesuffix('.git') or None
    return cache[cwd]

def text_content(content):
    if isinstance(content,list):
        return ' '.join(x.get('text','') for x in content if isinstance(x,dict) and x.get('type') in ('text','input_text'))
    return content if isinstance(content,str) else ''

def session_file(path,provider,since,until):
    cwd=None;title=None;first=None;last=None;prompts=[];count=0;ambiguous_times=[]
    with path.open(errors='replace') as source:
        for line in source:
            try:row=json.loads(line)
            except ValueError:continue
            kind=row.get('type');payload=row.get('payload') or {}
            cwd=cwd or row.get('cwd') or (payload.get('cwd') if isinstance(payload,dict) else None)
            if kind in ('custom-title','ai-title'):title=row.get('customTitle') or row.get('aiTitle') or title
            if provider=='claude':
                if kind!='user' or row.get('isMeta') or row.get('isSidechain'):continue
                text=text_content((row.get('message') or {}).get('content'))
            else:
                if kind!='event_msg' or payload.get('type')!='user_message':continue
                text=text_content(payload.get('message'))
            value=row.get('timestamp')
            date,problem=activity_time(value,str(since.tzinfo))
            if problem:
                ambiguous_times.append({'value':value,'reason':problem})
            elif not since<=date<until:continue
            text=text.strip()
            if not text or text.startswith('<') or text.startswith('[Request interrupted'):continue
            first=first or value;last=value;count+=1
            if len(prompts)<4:prompts.append(re.sub(r'\s+',' ',redact(text))[:400])
    if not count:return None
    return {'id':provider+':session:'+hashlib.sha256(str(path).encode()).hexdigest()[:24],
        'kind':'session','provider':provider,'title':redact(title),'cwd':cwd,'occurred_at':first,
        'last_at':last,'state':'work-evidence-candidate','requires_confirmation':True,
        'local_evidence':{'prompt_count':count,'prompt_excerpts':prompts,'ambiguous_times':ambiguous_times},'evidence_urls':[]}

def imports(path,provider,metadata=None):
    text=path.read_text()
    try:data=json.loads(text)
    except ValueError:data=[json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(data,dict) and 'records' in data:
        rows=data['records']
        if metadata is not None:
            metadata.update({key:data[key] for key in ('principal','window') if key in data})
    else:rows=[data] if isinstance(data,dict) and data.get('id') else data
    if not isinstance(rows,list):raise ValueError('Import must contain a neutral records list or JSONL records')
    for row in rows:
        if not isinstance(row,dict) or not row.get('id'):raise ValueError('Each work record needs an id')
        result=dict(row);result.setdefault('provider',provider);result.setdefault('requires_confirmation',True)
        yield result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,action='append',default=[],help='Neutral JSON/JSONL from any AI or work journal')
    parser.add_argument('--provider',default='imported-work-history',help='Free-form provider for imports lacking one')
    parser.add_argument('--adapter',action='append',default=[],help='Optional built-in: claude or codex; no provider is required')
    parser.add_argument('--claude-dir',type=Path,default=Path.home()/'.claude/projects')
    parser.add_argument('--codex-dir',type=Path,default=Path.home()/'.codex/sessions')
    parser.add_argument('--since',type=dt.date.fromisoformat)
    parser.add_argument('--until',type=dt.date.fromisoformat)
    parser.add_argument('--timezone',default='America/Toronto')
    args=parser.parse_args();zone=ZoneInfo(args.timezone);current=dt.datetime.now(zone)
    day=args.since or last_standup(current.date())
    since=dt.datetime.combine(day,dt.time(),tzinfo=zone)
    until=dt.datetime.combine(args.until+dt.timedelta(days=1),dt.time(),tzinfo=zone) if args.until else current
    if since>=until:raise SystemExit('The requested period is empty or reversed')
    candidates=[];coverage=[];cache={};principal={}
    for path in args.input:
        metadata={};rows=list(imports(path,args.provider,metadata))
        for item in rows:
            if metadata.get('window'):item.setdefault('source_window',metadata['window'])
        candidates.extend(rows)
        incoming=metadata.get('principal') or {}
        if principal and incoming and principal!=incoming:raise SystemExit('Imported work histories name different principals; separate them before drafting')
        principal=principal or incoming
        coverage.append({'source':'neutral import','path':str(path)})
    adapters={'claude':args.claude_dir,'codex':args.codex_dir}
    for provider in args.adapter:
        if provider not in adapters:raise SystemExit('Unknown built-in adapter; use --input for any other provider export')
        root=adapters[provider]
        if not root.exists():coverage.append({'source':provider,'available':False});continue
        scanned=0
        for path in root.rglob('*.jsonl'):
            if path.stat().st_mtime<since.timestamp():continue
            item=session_file(path,provider,since,until);scanned+=1
            if item:candidates.append(item)
        coverage.append({'source':provider,'available':True,'files_scanned':scanned})
    included=[];ambiguous=[];excluded=0
    candidates,ambiguous_time,out_of_period=filter_records(candidates,since,until,args.timezone)
    for item in candidates:
        scope=item.get('source_scope')
        scope=scope.casefold() if isinstance(scope,str) else None
        if scope in {'personal','unrelated'}:
            excluded+=1;continue
        repo=item.get('repository') or repository(item.get('cwd'),cache)
        item['repository']=repo
        owner=repo.split('/',1)[0].casefold() if repo and '/' in repo else None
        if scope=='source' or owner in SOURCE_OWNERS or item.get('source_work_confirmed') is True:
            item['source_scope']='source';included.append(item)
        else:
            evidence=item.get('local_evidence') or {}
            haystack=' '.join([repo or '',item.get('title') or '',item.get('summary') or '',*evidence.get('prompt_excerpts',[])])
            manual=item.get('kind') in {'manual','journal'} or 'journal' in item.get('provider','').casefold()
            if manual or not repo or SOURCE_TERMS.search(haystack) or scope in {'unknown','ambiguous','candidate'}:
                # Human-authored summaries are useful questions; session prompts stay private.
                fields=('id','provider','kind','title','repository','occurred_at','state','time_scope')
                candidate={k:item.get(k) for k in fields if k in item}
                if item.get('kind')!='session' and item.get('summary') is not None:
                    candidate['summary']=item['summary']
                candidate.update(source_scope='unknown',requires_confirmation=True,reason='Source work scope needs confirmation')
                ambiguous.append(candidate)
            else:excluded+=1
    ids=[item['id'] for item in included]
    if len(ids)!=len(set(ids)):raise SystemExit('Duplicate work record ids; reconcile imports/adapters first')
    print(json.dumps({'schema_version':1,'principal':principal,
        'window':{'since':since.isoformat(),'until':until.isoformat(),'timezone':args.timezone},
        'records':included,'coverage':{'sources':coverage,'personal_or_unrelated_excluded':excluded,
        'out_of_period_excluded':out_of_period,'undated_or_ambiguous_time':ambiguous_time,
        'ambiguous_candidates':ambiguous,'no_provider_selected':not bool(args.input or args.adapter),
        'note':'Candidate session prompts establish requested work, not successful outcomes; never quote them in the post'}},indent=2,ensure_ascii=True))

if __name__=='__main__':main()
