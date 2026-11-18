#!/usr/bin/env python3
"""Collect versioned PR evidence and advance a checkpoint only after reconciliation."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from archive import Archive, DEFAULT_DATA, now
from github_read import GitHub, ReadError

REPOSITORY='sourcenetwork/defradb.rs'
API='/repos/'+REPOSITORY+'/'

def identity(raw):
    user=raw.get('user') or {}
    return {'author':user.get('login','ghost'),'bot':user.get('type')=='Bot'}

def pr_item(raw):
    return {'key':'pr:'+str(raw['id']),'kind':'pr','pr':raw['number'],**identity(raw),
            'title':raw['title'],'body':raw.get('body') or '', 'url':raw['html_url'],
            'created_at':raw['created_at'],'updated_at':raw['updated_at'],
            'state':raw['state'],'merged_at':raw['merged_at'],
            'base_sha':raw['base']['sha'],'head_sha':raw['head']['sha']}

def comment_item(raw,kind):
    endpoint=raw.get('issue_url') or raw.get('pull_request_url')
    number=int(endpoint.rsplit('/',1)[1]) if endpoint else None
    result={'key':kind+':'+str(raw['id']),'kind':kind,'pr':number,**identity(raw),
            'body':raw.get('body') or '', 'url':raw['html_url'],
            'created_at':raw.get('created_at'),'updated_at':raw.get('updated_at')}
    for key in ('path','line','original_line','diff_hunk','in_reply_to_id','pull_request_review_id','commit_id'):
        if raw.get(key) is not None:result[key]=raw[key]
    return result

def review_item(raw,number):
    return {'key':'review:'+str(raw['id']),'kind':'review','pr':number,**identity(raw),
            'body':raw.get('body') or '', 'url':raw['html_url'],
            'created_at':raw.get('submitted_at'),'updated_at':raw.get('submitted_at'),
            'state':raw['state'],'commit_id':raw.get('commit_id')}

def overlap(stamp,hours=24):
    return (dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))-
            dt.timedelta(hours=hours)).isoformat().replace('+00:00','Z')

def check_counts(archive,checks,numbers):
    counts={}
    for row in archive.db.execute('''SELECT pr,kind,count(*) n FROM objects WHERE active=1
        AND repository=? AND kind IN ('issue_comment','review_comment') GROUP BY pr,kind''',(REPOSITORY,)):
        counts.setdefault(row['pr'],{})[row['kind']]=row['n']
    failures=[]
    for number in numbers:
        expected=checks.get(str(number),{}).get('expected')
        if expected is None:
            failures.append({'pr':number,'reason':'review/detail collection missing'});continue
        for kind,field in [('issue_comment','comments'),('review_comment','review_comments')]:
            actual=counts.get(number,{}).get(kind,0)
            if actual!=expected[field]:failures.append({'pr':number,'kind':kind,'expected':expected[field],'actual':actual})
    return failures

def review_fetch(pr,token):
    client=GitHub(token)
    detail=client.request(API+'pulls/'+str(pr['number']))
    reviews=list(client.pages(API+f'pulls/{pr["number"]}/reviews'))
    return detail,reviews

def remember(archive,item,report):
    if archive.put(item):report['changed_keys'].append(item['key'])

def reconcile_missing(archive,client,kind,seen,report,number=None,issue_number=None):
    sql='SELECT key,payload FROM objects WHERE kind=? AND repository=? AND active=1'
    values=[kind,REPOSITORY]
    if number is not None:sql+=' AND pr=?';values.append(number)
    previous={};tracked=set(archive.setting('context_issues',[]))
    for row in archive.db.execute(sql,values):
        item=json.loads(row['payload'])
        if kind=='issue_comment' and number is None:
            if issue_number is not None:
                if item.get('issue_number')!=issue_number:continue
            elif item.get('pr') is None and item.get('issue_number') not in tracked:continue
        previous[row['key']]=item
    endpoints={'issue_comment':'issues/comments/','review_comment':'pulls/comments/',
               'commit_comment':'comments/','review':f'pulls/{number}/reviews/'}
    for key in sorted(set(previous)-seen):
        # A changing offset-paginated listing is not itself proof of deletion.
        raw=client.get_if_exists(API+endpoints[kind]+key.rsplit(':',1)[1])
        if raw is None:
            if archive.deactivate(key,reason='Confirmed absent through GitHub HTTP 404'):
                report.setdefault('removed_keys',[]).append(key)
        else:
            item=review_item(raw,number) if kind=='review' else comment_item(raw,kind)
            if previous[key].get('issue_number') is not None:
                item['pr']=None;item['issue_number']=previous[key]['issue_number']
            remember(archive,item,report)

def reconcile_issue_context(archive,client,number,report):
    seen=set()
    for raw in client.pages(API+f'issues/{number}/comments'):
        item=comment_item(raw,'issue_comment');item['pr']=None;item['issue_number']=number
        seen.add(item['key']);remember(archive,item,report)
    reconcile_missing(archive,client,'issue_comment',seen,report,issue_number=number)

def reconcile_pr(archive,client,detail,reviews,report):
    number=detail['number'];remember(archive,pr_item(detail),report)
    seen=set()
    for raw in reviews:
        item=review_item(raw,number);seen.add(item['key']);remember(archive,item,report)
    reconcile_missing(archive,client,'review',seen,report,number)
    for kind,endpoint in [('issue_comment',f'issues/{number}/comments'),
                          ('review_comment',f'pulls/{number}/comments')]:
        seen=set()
        for raw in client.pages(API+endpoint):
            item=comment_item(raw,kind)
            if item['pr'] not in (None,number):raise ReadError('Comment is outside its listed PR scope')
            item['pr']=number;seen.add(item['key']);remember(archive,item,report)
        # Reconcile this PR only after its complete listing succeeds.
        reconcile_missing(archive,client,kind,seen,report,number)
    return {'checked_at':now(),'pr_updated_at':detail['updated_at'],
            'reviews':len(reviews),'expected':{'comments':detail['comments'],
                                             'review_comments':detail['review_comments']}}

def import_git(archive,mirror):
    remote='https://github.com/'+REPOSITORY+'.git'
    if mirror.exists():
        # Validate the configured repository, while honoring the user's Git
        # transport rewrites (for example a corporate mirror via insteadOf).
        got=subprocess.run(['git','--git-dir',str(mirror),'config','--get','remote.origin.url'],capture_output=True,text=True,check=True).stdout.strip()
        if got!=remote:raise ValueError('Existing mirror belongs to a different remote')
        subprocess.run(['git','--git-dir',str(mirror),'fetch','--prune','origin','+refs/*:refs/*'],check=True,stdout=subprocess.DEVNULL)
    else:subprocess.run(['git','clone','--mirror',remote,str(mirror)],check=True,stdout=subprocess.DEVNULL)
    data=subprocess.run(['git','--git-dir',str(mirror),'log','--all','-z',
        '--format=%H%x00%an%x00%ae%x00%aI%x00%B'],capture_output=True,check=True).stdout.decode('utf-8','replace')
    fields=data.split('\x00')
    if fields and fields[-1]=='':fields.pop()
    if len(fields)%5:raise ValueError('Git history framing is incomplete')
    count=0
    seen=set()
    for offset in range(0,len(fields),5):
        sha,author,email,date,body=fields[offset:offset+5]
        if not __import__('re').fullmatch(r'[0-9a-f]{40,64}',sha):raise ValueError('Invalid Git commit record')
        key='commit:'+sha;seen.add(key)
        archive.put({'key':key,'kind':'commit',
                     'author':author,'author_email':email,
                     'created_at':date,'updated_at':date,'body':body,'sha':sha,
                     'url':'https://github.com/'+REPOSITORY+'/commit/'+sha})
        count+=1
    previous={r['key'] for r in archive.db.execute(
        "SELECT key FROM objects WHERE kind='commit' AND repository=? AND active=1",(REPOSITORY,))}
    for key in previous-seen:archive.deactivate(key,reason='No longer reachable from advertised Git refs')
    refs=subprocess.run(['git','--git-dir',str(mirror),'for-each-ref',
                         '--format=%(refname)%00%(objectname)'],capture_output=True,text=True,check=True).stdout
    inventory=dict(line.split('\x00',1) for line in refs.splitlines())
    archive.set('git_reference_inventory',{'observed_at':now(),'refs':inventory,
                'reachable_commits':count,'refs_sha256':hashlib.sha256(json.dumps(inventory,sort_keys=True).encode()).hexdigest()})
    return count

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',type=Path,default=DEFAULT_DATA)
    p.add_argument('--full',action='store_true',help='Revisit every PR and every comment stream')
    p.add_argument('--resume',action='store_true',help='Resume PR verification from a failed full scan')
    p.add_argument('--rolling-prs',type=int,default=50,help='Old PRs to recheck in addition to changed/open PRs')
    p.add_argument('--workers',type=int,default=3)
    p.add_argument('--skip-git',action='store_true')
    args=p.parse_args();archive=Archive(args.data_dir);client=GitHub()
    started=now();prior=archive.setting('checkpoint')
    report={'started_at':started,'repository':REPOSITORY,'collection_complete':False,
            'errors':[],'changed_keys':[],'blind_spots':['Deleted content before the first snapshot',
            'Other users\' unsubmitted reviews','Force-pushed commits no longer reachable or advertised',
            'REST does not expose review-thread resolved/outdated status']}
    checks=archive.setting('review_checks',{})
    context_issues=archive.setting('context_issues',[])
    report['context_issue_numbers']=context_issues
    scan=archive.setting('full_scan') if args.resume else None
    if args.resume and not scan:
        raise SystemExit('No saved full scan exists; start with --full')
    full=args.full or args.resume or prior is None
    if full and not scan:
        scan={'started_at':started,'verified_prs':[]}
        archive.set('full_scan',scan)
    try:
        prs=list(client.pages(API+'pulls?state=all&sort=created&direction=asc'))
        numbers={r['number'] for r in prs}
        if len(numbers)!=len(prs):raise ReadError('Duplicate PRs in inventory; retry before advancing checkpoint')
        report.update(pr_count=len(prs),highest_pr_number=max(numbers,default=0))
        for raw in prs:
            item=pr_item(raw)
            if archive.put(item):report['changed_keys'].append(item['key'])
        def streams(since=None):
            for kind,endpoint in [('issue_comment','issues/comments'),('review_comment','pulls/comments'),('commit_comment','comments')]:
                path=API+endpoint
                if since and kind!='commit_comment':path+='?since='+since
                seen=[]
                for raw in client.pages(path):
                    item=comment_item(raw,kind)
                    if kind!='commit_comment' and item['pr'] not in numbers:
                        if kind=='issue_comment' and item['pr'] in context_issues:
                            item['issue_number']=item['pr'];item['pr']=None
                        else:continue
                    if archive.put(item):report['changed_keys'].append(item['key'])
                    seen.append(item['key'])
                if since is None:
                    reconcile_missing(archive,client,kind,set(seen),report)
        streams(overlap(prior.get('delta_since',prior.get('started_at',prior['completed_at']))) if prior and not full else None)
        resumed=set(scan.get('verified_prs',[])) if scan and args.resume else set()
        changed=[raw for raw in prs if (full and (raw['number'] not in resumed or raw['state']=='open')) or raw['state']=='open' or
                 checks.get(str(raw['number']),{}).get('pr_updated_at')!=raw['updated_at'] or
                 'expected' not in checks.get(str(raw['number']),{})]
        selected={raw['number'] for raw in changed}
        old=sorted((raw for raw in prs if raw['number'] not in selected),
                   key=lambda raw:checks.get(str(raw['number']),{}).get('checked_at',''))
        changed+=old[:max(0,args.rolling_prs)]
        print(f'Inventory: {len(prs)} PRs; reviewing {len(changed)} changed/open/rolling PRs',flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(args.workers,4))) as pool:
            futures={pool.submit(review_fetch,raw,client.token):raw for raw in changed}
            completed=0
            for future in concurrent.futures.as_completed(futures):
                raw=futures[future];number=raw['number']
                try:detail,reviews=future.result()
                except Exception as exc:
                    report['errors'].append({'pr':number,'reason':str(exc)})
                    # Rate/access failures stop scheduling work for this attempt.
                    for pending in futures:pending.cancel()
                    break
                checks[str(number)]=reconcile_pr(archive,client,detail,reviews,report)
                archive.set('review_checks',checks);completed+=1
                if scan:
                    scan['verified_prs']=sorted(set(scan['verified_prs'])|{number})
                    archive.set('full_scan',scan)
                if completed%25==0:print(f'Reviews reconciled: {completed}/{len(changed)}',flush=True)
        if not report['errors']:
            for number in context_issues:reconcile_issue_context(archive,client,number,report)
            streams(overlap(started,hours=1))
            report['count_mismatches']=check_counts(archive,checks,numbers)
            # Counts may have changed while the earlier PR detail was fetched.
            # Refetch the complete affected PR scope, bounded to two attempts.
            for _ in range(2):
                if not report['count_mismatches']:break
                for number in sorted({r['pr'] for r in report['count_mismatches']}):
                    detail,reviews=review_fetch({'number':number},client.token)
                    checks[str(number)]=reconcile_pr(archive,client,detail,reviews,report)
                    archive.set('review_checks',checks)
                report['count_mismatches']=check_counts(archive,checks,numbers)
            if not args.skip_git:report['git_commits']=import_git(archive,archive.root/'defradb.rs.git')
            else:report['errors'].append({'reason':'Git history deliberately skipped; collection is partial'})
            if not report['count_mismatches'] and not report['errors']:
                report['collection_complete']=True
                report['completed_at']=now()
                report['delta_since']=started
                if scan:report['review_scan_started_at']=scan['started_at']
                git_refs=archive.setting('git_reference_inventory')
                if git_refs:report['git_reference_inventory']={k:v for k,v in git_refs.items() if k!='refs'}
                report['changed_keys']=sorted(set(report['changed_keys']))
                archive.set('checkpoint',{k:v for k,v in report.items() if k!='changed_keys'})
                if scan:archive.set('full_scan',None)
    except (ReadError,ValueError,OSError,subprocess.CalledProcessError) as exc:
        report['errors'].append({'reason':str(exc)})
    finally:
        archive.set('last_attempt',report)
        path=archive.root/'last-sync.json';temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps(report,indent=2,ensure_ascii=True));temp.replace(path)
    print(json.dumps({k:v for k,v in report.items() if k!='changed_keys'},indent=2,ensure_ascii=True))
    return 0 if report['collection_complete'] else 1

if __name__=='__main__':raise SystemExit(main())
