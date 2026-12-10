import os, sys, json, subprocess, urllib.request, urllib.parse
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
REPO = 'ActuallyLinkhe/SimpleFolderGallery'
CACHE_DIR = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'SimpleFolderGallery' / 'contributors'


def git(*args):
    try:
        return subprocess.check_output(
            ['git', '-C', str(ROOT), *args],
            stderr=subprocess.DEVNULL,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=5,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def local_info():
    # Keep the full commit hash separate from the working-tree modification flag.
    commit = git('rev-parse', 'HEAD')
    names = git('log', '--format=%aN', 'HEAD').splitlines() if commit else []
    modified = bool(git('status', '--porcelain=v1', '--untracked-files=normal')) if commit else False
    return dict(
        version='source',
        commit=commit or 'unknown',
        modified=modified,
        contributors=[dict(name=n, url='') for n in sorted(set(names), key=str.casefold) if n]
    )


def load_info():
    if getattr(sys, 'frozen', False):
        try:
            return json.loads((ROOT / 'build_info.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return dict(version='source', commit='unknown', contributors=[])
    return local_info()


def cache_path(commit):
    if len(commit) not in (40, 64) or any(c not in '0123456789abcdef' for c in commit):
        return None
    return CACHE_DIR / (commit + '.json')


def read_cache(commit):
    path = cache_path(commit)
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if data['repo'] != REPO or data['commit'] != commit:
            return None
        people = data['people']
        if not isinstance(people, dict):
            return None
        for key, person in people.items():
            if not isinstance(key, str) or not isinstance(person['name'], str) or not isinstance(person['url'], str):
                return None
            if person['url'] and not person['url'].startswith('https://github.com/'):
                return None
        return people
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_cache(commit, people):
    path = cache_path(commit)
    if path is None:
        return
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            json.dump(dict(repo=REPO, commit=commit, people=people), file, ensure_ascii=False)
        # Publish only a complete cache file, even if another process is reading it.
        os.replace(temp, path)
    except OSError:
        pass
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def enrich(info, token=None):
    if info['commit'] == 'unknown':
        return info
    # Cache only runtime source lookups; builds retain their existing behavior.
    use_cache = info['version'] == 'source' and token is None
    people = read_cache(info['commit']) if use_cache else None
    if people is None:
        people = {}
        page = 1
        headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'SimpleFolderGallery'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        try:
            while True:
                query = urllib.parse.urlencode({'sha': info['commit'], 'per_page': 100, 'page': page})
                req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/commits?{query}', headers=headers)
                with urllib.request.urlopen(req, timeout=5) as response:
                    commits = json.load(response)
                if not isinstance(commits, list):
                    return info
                for item in commits:
                    author = item.get('author') or {}
                    name = (item['commit'].get('author') or {}).get('name')
                    login = author.get('login')
                    if name:
                        people[name.casefold()] = dict(name=login or name, url='https://github.com/' + login if login else '')
                if len(commits) < 100:
                    break
                page += 1
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return info
        if use_cache:
            write_cache(info['commit'], people)
    for person in info['contributors']:
        people.setdefault(person['name'].casefold(), person)
    unique = {p['url'] or p['name'].casefold(): p for p in people.values()}
    return dict(info, contributors=sorted(unique.values(), key=lambda p: p['name'].casefold()))
