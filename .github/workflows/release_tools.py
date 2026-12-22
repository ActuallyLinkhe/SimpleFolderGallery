"""Shared development build and weekly and manual publication logic."""
import json
import os
import re
import subprocess
import sys
import tempfile
import shutil
from pathlib import Path

REPO = os.environ.get('GITHUB_REPOSITORY', '')
OFFICIAL = re.compile(r'v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)r')


def run(*args):
    return subprocess.check_output(args, encoding='utf-8').strip()


def api(path):
    return json.loads(run('gh', 'api', f'repos/{REPO}/{path}'))


def pages(path, key=None):
    data = json.loads(run('gh', 'api', '--paginate', '--slurp', f'repos/{REPO}/{path}'))
    return [item for page in data for item in (page[key] if key else page)]


def official(releases, at=None):
    candidates = [r for r in releases if not r['draft'] and not r['prerelease']
                  and OFFICIAL.fullmatch(r['tag_name']) and (at is None or r['published_at'] <= at)]
    return max(candidates, key=lambda r: tuple(map(int, OFFICIAL.fullmatch(r['tag_name']).groups())), default=None)


def series(release):
    return release['tag_name'][:-1] if release else 'v0.0.0'


def ancestor(a, b):
    result = subprocess.run(['git', 'merge-base', '--is-ancestor', a, b]).returncode
    if result not in (0, 1):
        raise RuntimeError('Cannot verify commit ancestry')
    return result == 0


def tag_commit(tag):
    return run('git', 'rev-parse', f'refs/tags/{tag}^{{commit}}')


def env(**values):
    with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as f:
        for k, v in values.items():
            f.write(f'{k}={v}\n')


def build():
    current = api(f"actions/runs/{os.environ['GITHUB_RUN_ID']}")
    release = official(pages('releases'), current['created_at'])
    # Run numbers are immutable across reruns and include unsuccessful runs.
    # Find the last run before publication, rather than counting only successes.
    runs = pages(f"actions/workflows/{current['workflow_id']}/runs?per_page=100", 'workflow_runs')
    before = [r['run_number'] for r in runs if release and r['created_at'] < release['published_at']]
    offset = max(before, default=0)
    number = current['run_number'] - offset
    if number < 1:
        raise RuntimeError('Invalid build counter')
    sha = current['head_sha']
    if release and (sha == tag_commit(release['tag_name']) or not ancestor(tag_commit(release['tag_name']), sha)):
        raise SystemExit('Build commit is not newer than its base release')
    version = f'{series(release)}-{number:02d}b'
    info = dict(version=version, base_release=release['tag_name'] if release else '',
                build_number=number, commit=sha, run_id=current['id'])
    Path('artifact-info.json').write_text(json.dumps(info), encoding='utf-8')
    env(BUILD_VERSION=version)
    print(info)


SUFFIX = re.compile(r'\s*\[(feat|fix|perf|refactor|docs|build|ci|skip)\]\s*$', re.I)


def commit_messages(revision):
    # NUL delimiters preserve multiline bodies and tabs in commit messages.
    raw = subprocess.check_output(['git', 'log', '-z', '--format=%H%x00%s%x00%b', revision], encoding='utf-8')
    fields = raw.split('\0')
    if fields[-1] == '':
        fields.pop()
    if len(fields) % 3:
        raise ValueError('Unexpected git log format')
    return zip(fields[::3], fields[1::3], fields[2::3])


def message_entries(subject, body):
    for index, line in enumerate([subject, *body.splitlines()]):
        match = SUFFIX.search(line)
        if not match and index:
            continue
        key = match.group(1).lower() if match else 'other'
        if key == 'skip':
            continue
        text = line[:match.start()].strip() if match else line.strip()
        if index and not text:
            continue
        yield key, text or '(No subject)'


def has_feature(revision):
    return any(key == 'feat' for _, subject, body in commit_messages(revision)
               for key, _ in message_entries(subject, body))


def changelog(previous, sha, tag):
    base = f'https://github.com/{REPO}'
    revision = f'{tag_commit(previous)}..{sha}' if previous else sha
    categories = {'feat':'New features','fix':'Bug fixes','perf':'Performance improvements',
                  'refactor':'Code improvements','docs':'Documentation','build':'Build and compilation',
                  'ci':'GitHub Actions','other':'Other changes'}
    entries = {k: [] for k in categories}
    for commit, subject, body in commit_messages(revision):
        for key, text in message_entries(subject, body):
            text = re.sub(r'([\\`*_{}\[\]<>])', r'\\\1', text)
            entries[key].append(f'- {text} ([{commit[:7]}]({base}/commit/{commit}))')
    notes = ["## What's changed", '']
    for key, heading in categories.items():
        if entries[key]:
            notes.extend([f'### {heading}', *entries[key], ''])
    if not any(entries.values()):
        notes.extend(['No changelog entries.', ''])
    notes.append(f'**Full changelog:** [{previous}...{tag}]({base}/compare/{previous}...{tag})' if previous else f'**Commit history:** [{tag}]({base}/commits/{tag})')
    Path('release-notes.md').write_text('\n'.join(notes)+'\n',encoding='utf-8')


def validate_artifact(directory, expected):
    """Reject mismatched artifacts; skip valid legacy standalone-only builds."""
    info = json.loads((directory / 'artifact-info.json').read_text(encoding='utf-8'))
    if info != expected:
        raise RuntimeError('Artifact metadata does not match selected run')
    standalone = directory / 'dist' / 'Simple Folder Gallery.exe'
    setup = directory / 'dist' / 'Simple Folder Gallery Setup.exe'
    if not standalone.is_file() or not standalone.stat().st_size:
        raise RuntimeError('Missing or empty standalone executable')
    if not setup.exists():
        return False
    if not setup.is_file() or not setup.stat().st_size:
        raise RuntimeError('Invalid installer executable')
    return True


def publish():
    releases = pages('releases')
    release = official(releases)
    base = release['tag_name'] if release else ''
    pattern = re.compile(re.escape(series(release)) + r'-(\d{2,})b')
    published = [r for r in releases if not r['draft'] and r['prerelease'] and pattern.fullmatch(r['tag_name'])]
    latest = max(published,key=lambda r:int(pattern.fullmatch(r['tag_name']).group(1)),default=None)
    previous = latest['tag_name'] if latest else base
    minimum = int(pattern.fullmatch(latest['tag_name']).group(1)) if latest else 0
    runs = pages('actions/workflows/build.yml/runs?per_page=100','workflow_runs')
    for r in sorted(runs,key=lambda r:r['run_number'],reverse=True):
        if r['conclusion'] != 'success' or r['head_branch'] != 'main' or r['event'] != 'push':
            continue
        if release and r['created_at'] < release['published_at']:
            continue
        sha = r['head_sha']
        if not ancestor(sha,'HEAD') or (previous and (sha == tag_commit(previous) or not ancestor(tag_commit(previous),sha))):
            continue
        artifacts = pages(f"actions/runs/{r['id']}/artifacts?per_page=100",'artifacts')
        for artifact in artifacts:
            tag = artifact['name']
            match = pattern.fullmatch(tag)
            if artifact['expired'] or not match or int(match.group(1)) <= minimum:
                continue
            if any(x['tag_name']==tag for x in releases) or run('git','ls-remote','--tags','origin',f'refs/tags/{tag}'):
                raise RuntimeError(f'Unexpected existing tag or release: {tag}')
            expected = dict(version=tag,base_release=base,build_number=int(match.group(1)),commit=sha,run_id=r['id'])
            with tempfile.TemporaryDirectory(dir='.') as temp:
                run('gh','run','download',str(r['id']),'--name',tag,'--dir',temp,'--repo',REPO)
                if not validate_artifact(Path(temp), expected):
                    print(f'Skipping legacy standalone-only artifact {tag}')
                    continue
                if Path('downloaded').exists():
                    raise RuntimeError('Unexpected existing download directory')
                shutil.copytree(temp, 'downloaded')
            changelog(previous,sha,tag)
            env(PUBLISH_VERSION=tag,PUBLISH_SHA=sha)
            print(f'Publishing {tag} from {sha}')
            return
    print('No new eligible build; nothing to publish.')


if __name__ == '__main__':
    if sys.argv[1] == 'changelog':
        changelog(os.environ['PREVIOUS_RELEASE'], os.environ['GITHUB_SHA'], os.environ['RELEASE_TAG'])
    else:
        {'build':build,'publish':publish}[sys.argv[1]]()
