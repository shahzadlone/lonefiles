#!/usr/bin/env python3
"""Small GitHub read client; fixed API host, paginated GETs and query-only GraphQL."""
import json
import datetime as dt
from email.utils import parsedate_to_datetime
import http.client
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

class ReadError(RuntimeError):
    def __init__(self,message,status=None,retry_after=None):
        super().__init__(message)
        self.status=status
        self.retry_after=retry_after

class ApiRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,message,headers,new_url):
        parsed=urllib.parse.urlparse(new_url)
        if parsed.scheme!='https' or parsed.netloc!='api.github.com':
            fp.close()
            raise ReadError('GitHub redirected outside the allowed API host')
        return super().redirect_request(request,fp,code,message,headers,new_url)

def gh_token():
    for name in ('GH_TOKEN','GITHUB_TOKEN'):
        if os.environ.get(name):return os.environ[name]
    try:
        result=subprocess.run(['gh','auth','token','--hostname','github.com'],capture_output=True,text=True,timeout=10)
    except (FileNotFoundError,subprocess.TimeoutExpired):return None
    return result.stdout.strip() if result.returncode==0 else None

class GitHub:
    def __init__(self,token=None,opener=None,sleep=time.sleep,retries=2):
        self.token=token if token is not None else gh_token()
        self.last_headers={}
        self.opener=opener or urllib.request.build_opener(ApiRedirects())
        self.sleep=sleep
        self.retries=max(0,min(retries,3))

    def request(self,path,query=None):
        if path.startswith('https://'):
            url=path
        else:url='https://api.github.com/'+path.lstrip('/')
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!='https' or parsed.netloc!='api.github.com':raise ReadError('Unexpected GitHub API host')
        headers={'Accept':'application/vnd.github+json','User-Agent':'lource-private-skill'}
        if self.token:headers['Authorization']='Bearer '+self.token
        data=None
        if query is not None:
            document=query.get('query','')
            if not re.match(r'^\s*query\b',document) or re.search(r'\bmutation\b',document):
                raise ReadError('Only GraphQL query operations are allowed')
            if parsed.path!='/graphql':raise ReadError('GraphQL requires the query endpoint')
            headers['Content-Type']='application/json';data=json.dumps(query).encode()
        for attempt in range(self.retries+1):
            retry=True;delay=min(2**attempt,4)
            try:
                with self.opener.open(urllib.request.Request(url,headers=headers,data=data,
                     method='POST' if query is not None else 'GET'),timeout=45) as response:
                    self.last_headers=dict(response.headers.items());result=json.load(response)
                break
            except urllib.error.HTTPError as exc:
                status=exc.code
                value=next((v for k,v in (exc.headers or {}).items() if k.lower()=='retry-after'),None)
                if value is not None:
                    try:delay=max(0,float(value))
                    except (ValueError,TypeError):
                        try:delay=max(0,(parsedate_to_datetime(value)-dt.datetime.now(dt.timezone.utc)).total_seconds())
                        except (ValueError,TypeError,OverflowError):delay=1
                retry=status in (429,500,502,503,504) or (status==403 and value is not None)
                message=f'GitHub HTTP {status} for {parsed.path}; saved progress is retained'
                if delay>30:message+=f'; retry after {round(delay)} seconds'
                failure=ReadError(message,status=status,retry_after=delay if value is not None else None)
                exc.close()
            except (urllib.error.URLError,TimeoutError,OSError,http.client.HTTPException,ValueError,UnicodeError):
                failure=ReadError('GitHub response could not be read completely; saved progress is retained')
            if not retry or attempt==self.retries or delay>30:raise failure from None
            self.sleep(delay)
        if isinstance(result,dict) and result.get('errors'):
            raise ReadError('GitHub returned GraphQL errors; results are incomplete')
        return result

    def get_if_exists(self,path):
        try:return self.request(path)
        except ReadError as exc:
            if exc.status==404:return None
            raise

    def pages(self,path):
        if 'per_page=' not in path:path+=('&' if '?' in path else '?')+'per_page=100'
        seen=set()
        while path:
            if path in seen:raise ReadError('Pagination cursor repeated')
            seen.add(path)
            items=self.request(path)
            if not isinstance(items,list):raise ReadError('Expected a GitHub listing')
            link=next((value for name,value in self.last_headers.items() if name.lower()=='link'),'')
            match=re.search(r'<([^>]+)>; rel="next"',link)
            following=match.group(1) if match else None
            yield from items
            path=following

    def graphql(self,document,variables=None):
        return self.request('/graphql',{'query':document,'variables':variables or {}})['data']
