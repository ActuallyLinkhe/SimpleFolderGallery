import os, sys, json, subprocess, urllib.request, urllib.parse
from pathlib import Path
ROOT = Path(__file__).resolve().parent
REPO = 'ActuallyLinkhe/SimpleFolderGallery'

def git(*args):
    try:
        return subprocess.check_output(['git','-C',str(ROOT),*args], stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', timeout=5, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def local_info():
    commit = git('rev-parse','HEAD')
    names = git('log','--format=%aN', 'HEAD').splitlines() if commit else []
    return dict(version='source',commit=commit or 'unknown',contributors=[dict(name=n,url='') for n in sorted(set(names),key=str.casefold) if n])

def load_info():
    if getattr(sys,'frozen',False):
        try: return json.loads((ROOT/'build_info.json').read_text(encoding='utf-8'))
        except (OSError,ValueError): return dict(version='source',commit='unknown',contributors=[])
    return local_info()

def enrich(info, token=None):
    if info['commit']=='unknown': return info
    people={}; page=1
    headers={'Accept':'application/vnd.github+json','User-Agent':'SimpleFolderGallery'}
    if token: headers['Authorization']='Bearer '+token
    try:
        while True:
            query=urllib.parse.urlencode({'sha':info['commit'],'per_page':100,'page':page})
            req=urllib.request.Request(f'https://api.github.com/repos/{REPO}/commits?{query}',headers=headers)
            with urllib.request.urlopen(req,timeout=5) as response: commits=json.load(response)
            for item in commits:
                author=item.get('author') or {}; name=(item['commit'].get('author') or {}).get('name')
                login=author.get('login')
                if name: people[name.casefold()]=dict(name=login or name,url='https://github.com/'+login if login else '')
            if len(commits)<100: break
            page+=1
    except (OSError,ValueError,KeyError,TypeError): return info
    for person in info['contributors']:
        people.setdefault(person['name'].casefold(),person)
    unique={p['url'] or p['name'].casefold():p for p in people.values()}
    return dict(info,contributors=sorted(unique.values(),key=lambda p:p['name'].casefold()))
