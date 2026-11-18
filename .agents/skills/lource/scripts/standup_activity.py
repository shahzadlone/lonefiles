#!/usr/bin/env python3
"""Collect standup facts or read a provider-neutral export; never draft or post."""
import argparse
import datetime as dt
import json
import re
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from github_read import GitHub, ReadError

ORG_DEFAULTS=['sourcenetwork','source-inc','gents-ai','shinzonetwork']

KNOWN_ACTIVITY_STATES = {'completed', 'merged', 'closed', 'opened', 'reviewed', 'requested',
                         'updated-only-candidate', 'in-progress', 'blocked', 'draft', 'work-evidence-candidate'}
SECRET = re.compile(
    r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z]+ )?PRIVATE KEY-----'
    r'|(?i:authorization\s*:\s*(?:bearer|basic)\s+[^\s]+)'
    r'|(?i:\bbearer\s+[A-Za-z0-9._~+/-]+=*)'
    r'|[A-Za-z][A-Za-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@'
    r'|(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]{10,}|xox[abprs]-[A-Za-z0-9-]+)'
    r'|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'
    r'|(?i:(?:aws_secret_access_key|secret_access_key)\s*[:=]\s*[\"\']?[A-Za-z0-9/+=]{20,})',
    re.S)


def redact(text):
    return SECRET.sub('[credential redacted]', text) if isinstance(text, str) else text


def activity_time(value, timezone):
    """A calendar date belongs to its local day; naive/invalid times need review."""
    try:
        if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            return dt.datetime.combine(dt.date.fromisoformat(value), dt.time(), tzinfo=ZoneInfo(timezone)), None
        date = stamp(value)
    except (AttributeError, TypeError, ValueError, KeyError):
        return None, 'invalid-time'
    if date is None:
        return None, 'missing-time'
    return (date, None) if date.tzinfo is not None else (None, 'timezone-missing')


def window_bounds(window):
    """Date-only bounds are inclusive local dates; RFC3339 until is exclusive."""
    if not isinstance(window, dict):
        return None
    values = []
    for field in ('since', 'until'):
        value = window.get(field)
        if not isinstance(value, str):
            return None
        try:
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                if not window.get('timezone'):
                    return None
                day = dt.date.fromisoformat(value)
                if field == 'until':
                    day += dt.timedelta(days=1)
                date = dt.datetime.combine(day, dt.time(), tzinfo=ZoneInfo(window['timezone']))
            else:
                date = stamp(value)
        except (ValueError, KeyError, TypeError, OverflowError):
            return None
        if date is None or date.tzinfo is None:
            return None
        values.append(date)
    return tuple(values) if values[0] < values[1] else None


def normalize_record(item):
    item = dict(item)
    item.setdefault('requires_confirmation', True)
    if item.get('state') not in KNOWN_ACTIVITY_STATES:
        item.setdefault('state', 'work-evidence-candidate')
        item['requires_confirmation'] = True
    if 'title' in item:
        item['title'] = redact(item['title'])
    if 'summary' in item:
        item['summary'] = redact(item['summary'])
    if isinstance(item.get('local_evidence'), dict):
        item['local_evidence'] = dict(item['local_evidence'])
        if 'prompt_excerpts' in item['local_evidence']:
            item['local_evidence']['prompt_excerpts'] = [redact(x) for x in item['local_evidence']['prompt_excerpts']]
    return item


def filter_records(records, since, until, timezone):
    kept, ambiguous, excluded = [], [], 0
    for original in records:
        item = normalize_record(original)
        value = item.get('occurred_at')
        if value:
            date, problem = activity_time(value, timezone)
            if problem:
                item['time_scope'] = 'ambiguous-time'
                item['requires_confirmation'] = True
                ambiguous.append({'id': item['id'], 'occurred_at': value, 'reason': problem})
            elif not since <= date < until:
                excluded += 1
                continue
        else:
            bounds = window_bounds(item.get('source_window'))
            if bounds and (bounds[1] <= since or bounds[0] >= until):
                excluded += 1
                continue
            if bounds and since <= bounds[0] and bounds[1] <= until:
                item['time_scope'] = 'source-window-within-period'
            else:
                item['time_scope'] = 'unverified-period'
                item['requires_confirmation'] = True
                ambiguous.append({'id': item['id'], 'occurred_at': value, 'reason': 'unverified-period'})
        kept.append(item)
    return kept, ambiguous, excluded

FIELDS='''... on PullRequest { number title url state isDraft createdAt updatedAt mergedAt closedAt
 repository { nameWithOwner } author { login } }
 ... on Issue { number title url state createdAt updatedAt closedAt
 repository { nameWithOwner } author { login } }'''
SEARCH='''query($q:String!,$c:String) { search(type:ISSUE,query:$q,first:100,after:$c) {
 issueCount pageInfo { hasNextPage endCursor } nodes { '''+FIELDS+''' } } }'''

def last_standup(today):
    date=today-dt.timedelta(days=1)
    while date.weekday() not in (0,3):date-=dt.timedelta(days=1)
    return date

def stamp(value):
    return dt.datetime.fromisoformat(value.replace('Z','+00:00')) if value else None

def search(client,text):
    cursor=None;seen=set()
    while True:
        data=client.graphql(SEARCH,{'q':text,'c':cursor})['search']
        if data['issueCount']>1000:raise ReadError('Search exceeds GitHub\'s 1000-result cap; narrow the period')
        for node in data['nodes']:
            if node:yield node
        page=data['pageInfo']
        if not page['hasNextPage']:break
        cursor=page['endCursor']
        if not cursor or cursor in seen:raise ReadError('GitHub search pagination did not advance')
        seen.add(cursor)

def record(node,kind,state,occurred_at,provider='github',**extra):
    repo=node['repository']['nameWithOwner']
    return {'id':f'{provider}:{kind}:{repo}:{node["number"]}:{state}',
            'kind':kind,'provider':provider,'repository':repo,'number':node['number'],
            'title':node['title'],'state':state,'occurred_at':occurred_at,
            'evidence_urls':[node['url']],'requires_confirmation':False,**extra}

def collect(client,login,since,until,owners):
    records=[];scope=' '.join('org:'+owner for owner in owners)
    since_day=since.astimezone(dt.timezone.utc).date().isoformat()
    def during(value):return bool(value) and since<=stamp(value)<until
    for node in search(client,f'is:pr author:{login} updated:>={since_day} {scope}'):
        if during(node.get('mergedAt')):state,date='merged',node['mergedAt']
        elif during(node.get('closedAt')):state,date='closed',node['closedAt']
        elif during(node['createdAt']):state,date='opened',node['createdAt']
        elif node['state']=='OPEN' and during(node['updatedAt']):state,date='updated-only-candidate',node['updatedAt']
        else:continue
        item=record(node,'pr',state,date,is_draft=node['isDraft'],role='author',actor=login,verdicts=[],pr_state=node['state'],merged_at=node.get('mergedAt'))
        if state=='updated-only-candidate':item['requires_confirmation']=True
        records.append(item)
    for node in search(client,f'is:pr reviewed-by:{login} -author:{login} updated:>={since_day} {scope}'):
        repo=node['repository']['nameWithOwner']
        # Fully paginate. The upstream last:30 window can miss real reviews.
        reviews=[r for r in client.pages(f'/repos/{repo}/pulls/{node["number"]}/reviews')
                 if ((r.get('user') or {}).get('login') or '').casefold()==login.casefold() and during(r.get('submitted_at'))]
        if not reviews:continue
        item=record(node,'review','reviewed',max(r['submitted_at'] for r in reviews),
                    role='reviewer',actor=login,verdicts=sorted({r['state'] for r in reviews}),pr_state=node['state'],
                    merged_at=node.get('mergedAt'))
        item['evidence_urls']=[r['html_url'] for r in reviews]
        records.append(item)
    for node in search(client,f'is:pr is:open review-requested:{login} {scope}'):
        records.append(record(node,'review','requested',None,requires_confirmation=True,
                              pr_state=node['state'],role='requested-reviewer',actor=login,verdicts=[]))
    for node in search(client,f'is:issue author:{login} created:>={since_day} {scope}'):
        if during(node['createdAt']):records.append(record(node,'issue','opened',node['createdAt'],role='author',actor=login,verdicts=[],pr_state=None,issue_state=node['state']))
    return records

def load_import(path):
    data=json.loads(Path(path).read_text())
    if data.get('schema_version')!=1 or not isinstance(data.get('records'),list):
        raise ValueError('Expected neutral activity schema_version 1 with records')
    if not isinstance(data.get('principal'),dict) or not isinstance(data.get('window'),dict):
        raise ValueError('Neutral export needs principal and window')
    ids=[]
    for item in data['records']:
        if not isinstance(item,dict) or not item.get('id') or not item.get('provider'):
            raise ValueError('Every imported record needs an id and provider')
        ids.append(item['id'])
    data['records']=[{**normalize_record(item),'provenance':'neutral-import','source_window':item.get('source_window',data['window'])} for item in data['records']]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate activity record ids')
    data.setdefault('coverage',{})['imported_from']=str(path)
    return data

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,help='Neutral export; no network or GitHub CLI required')
    parser.add_argument('--since',type=dt.date.fromisoformat)
    parser.add_argument('--until',type=dt.date.fromisoformat,help='Inclusive local calendar date')
    parser.add_argument('--timezone',help='Local timezone; imports otherwise retain the export timezone')
    parser.add_argument('--author',help='Explicitly confirmed GitHub login; defaults to authenticated identity')
    parser.add_argument('--org',action='append',default=[])
    args=parser.parse_args()
    if args.input:
        data=load_import(args.input)
        if args.author:
            login=data['principal'].get('github_login')
            if not isinstance(login,str) or login.casefold()!=args.author.casefold():
                raise SystemExit('--author does not match the neutral export principal')
            for item in data['records']:
                if isinstance(item.get('actor'),str) and item['actor'].casefold()!=login.casefold():
                    raise SystemExit('An imported actor contradicts the requested principal')
        timezone=args.timezone or data['window'].get('timezone') or 'America/Toronto'
        zone=ZoneInfo(timezone);current=dt.datetime.now(zone)
        bounds=window_bounds(data['window'])
        since=dt.datetime.combine(args.since,dt.time(),tzinfo=zone) if args.since else (bounds[0] if bounds else dt.datetime.combine(last_standup(current.date()),dt.time(),tzinfo=zone))
        until=dt.datetime.combine(args.until+dt.timedelta(days=1),dt.time(),tzinfo=zone) if args.until else (bounds[1] if bounds else current)
        if since>=until:raise SystemExit('The requested period is empty or reversed')
        data['records'],ambiguous,excluded=filter_records(data['records'],since,until,timezone)
        data['window']={'since':since.astimezone(zone).isoformat(),'until':until.astimezone(zone).isoformat(),'timezone':timezone}
        data['coverage'].update({'out_of_period_excluded':excluded,'undated_or_ambiguous_time':ambiguous,
                                 'principal_verification':'matched explicit --author' if args.author else 'export principal retained; confirm intended person'})
        print(json.dumps(data,indent=2,ensure_ascii=True));return 0
    args.timezone=args.timezone or 'America/Toronto'
    zone=ZoneInfo(args.timezone);current=dt.datetime.now(zone)
    day=args.since or last_standup(current.date())
    since=dt.datetime.combine(day,dt.time(),tzinfo=zone)
    until=dt.datetime.combine(args.until+dt.timedelta(days=1),dt.time(),tzinfo=zone) if args.until else current
    if since>=until:raise SystemExit('The requested period is empty or reversed')
    client=GitHub()
    try:
        if not client.token:raise ReadError('Live personal activity needs GitHub authentication or a neutral --input export')
        identity=client.request('/user') if not args.author else None
        login=args.author or identity['login']
        principal={'github_login':login}
        if identity and identity.get('name'):principal['display_name']=identity['name']
        records=collect(client,login,since,until,args.org or ORG_DEFAULTS)
    except ReadError as exc:
        print(json.dumps({'schema_version':1,'principal':{'github_login':args.author},
            'window':{'since':since.isoformat(),'until':until.isoformat(),'timezone':args.timezone},
            'records':[],'coverage':{'github':'unavailable','reason':str(exc)}},indent=2))
        return 1
    print(json.dumps({'schema_version':1,'principal':principal,
        'window':{'since':since.isoformat(),'until':until.isoformat(),'timezone':args.timezone},
        'records':records,'coverage':{'github':'collected listed categories; search-index lag may omit recent activity',
            'collected_categories':['authored PR lifecycle','submitted PR reviews','open review requests (not period-bounded)','authored issues opened'],
            'not_collected_categories':['issue and PR conversation comments','separate inline review comments','commits pushed to other people\'s PRs','issues worked on without opening','non-GitHub work'],
            'owners':args.org or ORG_DEFAULTS,'missing_sources':['Non-GitHub work not yet collected',
            'Mizu repositories outside the configured owners require explicit additional scope']}},indent=2,ensure_ascii=True))
    return 0

if __name__=='__main__':raise SystemExit(main())
