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

    def test_description_entries(self):
        self.assertEqual(list(release.message_entries('Title [refactor]',
            'New feature [FEAT]\nFix [fix]  \nDetails\nIgnore [skip]\nUnknown [foo]\nNot final [perf] text')),
            [('refactor', 'Title'), ('feat', 'New feature'), ('fix', 'Fix')])

    def test_title_fallback_and_skip(self):
        self.assertEqual(list(release.message_entries('Title', 'Details')), [('other', 'Title')])
        self.assertEqual(list(release.message_entries('Title [skip]', 'Fix [fix]')), [('fix', 'Fix')])

    def test_real_git_messages_and_changelog(self):
        import os
        import subprocess
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            old = os.getcwd()
            try:
                os.chdir(directory)
                def git(*args):
                    return subprocess.check_output(['git', *args], encoding='utf-8').strip()
                git('init', '-q')
                git('config', 'user.name', 'Test')
                git('config', 'user.email', 'test@example.com')
                git('commit', '--allow-empty', '-qm', 'Base')
                git('tag', 'v1.0.0r')
                git('commit', '--allow-empty', '-qm', 'Title [skip]', '-m', 'New *feature* [feat]\nFix [FIX]\nIgnored')
                sha = git('rev-parse', 'HEAD')
                git('commit', '--allow-empty', '-qm', 'Plain title')
                head = git('rev-parse', 'HEAD')
                self.assertTrue(release.has_feature('v1.0.0r..HEAD'))
                self.assertFalse(release.has_feature(sha + '..HEAD'))
                with patch.object(release, 'REPO', 'owner/repo'):
                    release.changelog('v1.0.0r', head, 'v1.1.0r')
                notes = Path('release-notes.md').read_text(encoding='utf-8')
                self.assertIn('### New features\n- New \\*feature\\*', notes)
                self.assertIn('### Bug fixes\n- Fix', notes)
                self.assertIn('### Other changes\n- Plain title', notes)
                self.assertEqual(notes.count('/commit/' + sha), 2)
                self.assertNotIn('Ignored', notes)
                self.assertNotIn('Title [skip]', notes)
                self.assertNotIn('- Base', notes)
            finally:
                os.chdir(old)

    def test_dual_distribution_artifact(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            expected = {'version': 'v1.0.0-01b', 'commit': 'abc'}
            (root / 'artifact-info.json').write_text(json.dumps(expected))
            dist = root / 'dist'
            dist.mkdir()
            standalone = dist / 'Simple Folder Gallery.exe'
            setup = dist / 'Simple Folder Gallery Setup.exe'
            with self.assertRaises(RuntimeError):
                release.validate_artifact(root, expected)
            standalone.write_bytes(b'exe')
            self.assertFalse(release.validate_artifact(root, expected))
            setup.touch()
            with self.assertRaises(RuntimeError):
                release.validate_artifact(root, expected)
            setup.write_bytes(b'setup')
            self.assertTrue(release.validate_artifact(root, expected))
            with self.assertRaises(RuntimeError):
                release.validate_artifact(root, {'version': 'wrong'})
