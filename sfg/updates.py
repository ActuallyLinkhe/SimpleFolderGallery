"""Read-only stable release checks, independent of the GUI."""
import json
import re
import urllib.request
from metadata import REPO

API = f'https://api.github.com/repos/{REPO}/releases/latest'
STABLE = re.compile(r'v(\d+)\.(\d+)\.(\d+)r', re.ASCII)
CURRENT = re.compile(r'v?(\d+)\.(\d+)\.(\d+)(?:r|-\d+b)?', re.ASCII)


def version_tuple(value, pattern=CURRENT):
    match = pattern.fullmatch(value) if isinstance(value, str) else None
    return tuple(map(int, match.groups())) if match else None


def newer_release(current, dismissed, release):
    if not isinstance(release, dict) or release.get('draft') is not False or release.get('prerelease') is not False:
        return None
    tag = release.get('tag_name')
    latest = version_tuple(tag, STABLE)
    running = version_tuple(current)
    if latest is None or running is None or latest <= running or tag == dismissed:
        return None
    return tag


def check_release(current, dismissed=''):
    if version_tuple(current) is None:
        return None
    try:
        request = urllib.request.Request(API, headers={
            'Accept': 'application/vnd.github+json', 'User-Agent': 'SimpleFolderGallery'})
        with urllib.request.urlopen(request, timeout=5) as response:
            data = json.loads(response.read(1024 * 1024))
        return newer_release(current, dismissed, data)
    except (OSError, ValueError, TypeError, OverflowError):
        return None


def release_url(tag):
    if version_tuple(tag, STABLE) is None:
        raise ValueError('Invalid release tag')
    return f'https://github.com/{REPO}/releases/tag/{tag}'
