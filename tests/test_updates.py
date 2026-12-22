import io
import json
import unittest
from unittest.mock import patch
from sfg.updates import check_release, newer_release, release_url


def release(tag='v1.10.0r', **kwargs):
    return dict(tag_name=tag, draft=False, prerelease=False) | kwargs


class UpdateTests(unittest.TestCase):
    def test_numeric_comparison(self):
        self.assertEqual(newer_release('v1.9.9r', '', release()), 'v1.10.0r')
        for current in ('v1.10.0r', 'v2.0.0r', 'source', 'invalid'):
            self.assertIsNone(newer_release(current, '', release()))

    def test_development_base(self):
        self.assertEqual(newer_release('v1.9.9-03b', '', release()), 'v1.10.0r')
        self.assertIsNone(newer_release('v1.10.0-03b', '', release()))

    def test_dismissal(self):
        self.assertIsNone(newer_release('1.0.0', 'v1.10.0r', release()))
        self.assertEqual(newer_release('1.0.0', 'v1.10.0r', release('v1.10.1r')), 'v1.10.1r')

    def test_invalid_release(self):
        for data in (None, [], {}, release(draft=True), release(prerelease=True), release('v2.0.0-01b'), release('bad')):
            self.assertIsNone(newer_release('1.0.0', '', data))

    @patch('sfg.updates.urllib.request.urlopen')
    def test_network(self, fetch):
        self.assertIsNone(check_release('source'))
        fetch.assert_not_called()
        fetch.return_value = io.BytesIO(json.dumps(release()).encode())
        self.assertEqual(check_release('1.0.0'), 'v1.10.0r')
        fetch.return_value = io.BytesIO(b'invalid')
        self.assertIsNone(check_release('1.0.0'))
        fetch.side_effect = TimeoutError()
        self.assertIsNone(check_release('1.0.0'))

    def test_url(self):
        self.assertEqual(release_url('v1.10.0r'), 'https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases/tag/v1.10.0r')
        with self.assertRaises(ValueError):
            release_url('https://example.com')
