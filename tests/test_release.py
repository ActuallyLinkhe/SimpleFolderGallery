import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('release_tools', Path(__file__).resolve().parents[1] / '.github/workflows/release_tools.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def entry(tag, draft=False, prerelease=False, date='2026-01-01T00:00:00Z'):
    return dict(tag_name=tag, draft=draft, prerelease=prerelease, published_at=date)


class ReleaseTests(unittest.TestCase):
    def test_numeric_version_order(self):
        self.assertEqual(release.official([entry('v1.9.0r'), entry('v1.10.0r')])['tag_name'], 'v1.10.0r')

    def test_exclude_unofficial_releases(self):
        valid = entry('v1.0.0r')
        self.assertEqual(release.official([valid, entry('v9.0.0r', draft=True), entry('v8.0.0r', prerelease=True), entry('v7.0.0-01b'), entry('v01.0.0r')]), valid)

    def test_publication_cutoff(self):
        old = entry('v1.0.0r')
        new = entry('v2.0.0r', date='2026-02-01T00:00:00Z')
        self.assertEqual(release.official([old,new], '2026-01-15T00:00:00Z'), old)

    def test_empty_release_history(self):
        self.assertIsNone(release.official([]))
        self.assertEqual(release.series(None), 'v0.0.0')

    def test_series(self):
        self.assertEqual(release.series(entry('v20.3.422r')), 'v20.3.422')
