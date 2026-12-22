"""Verify build routing without invoking PyInstaller or network services."""
import os
import runpy
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class BuildSpecTests(unittest.TestCase):
    def run_spec(self, mode):
        calls = []
        def analysis(*args, **kwargs):
            calls.append(('Analysis', args, kwargs))
            self.assertTrue(Path(kwargs['datas'][0][0]).is_file())
            return types.SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])
        def target(name):
            def create(*args, **kwargs):
                calls.append((name, args, kwargs))
                return object()
            return create
        metadata = types.ModuleType('metadata')
        metadata.local_info = lambda: {'version': 'source'}
        metadata.enrich = lambda info, token: info
        env = {} if mode is None else {'GALLERY_BUILD_MODE': mode}
        with patch.dict(os.environ, env, clear=True), patch.dict(sys.modules, {'metadata': metadata}), patch.object(sys, 'path', sys.path.copy()):
            runpy.run_path(str(ROOT / 'SimpleFolderGallery.spec'), init_globals={
                'SPECPATH': str(ROOT), 'Analysis': analysis,
                **{name: target(name) for name in ('PYZ', 'EXE', 'COLLECT')},
            })
        return calls

    def test_default_standalone(self):
        calls = self.run_spec(None)
        self.assertEqual([c[0] for c in calls], ['Analysis', 'PYZ', 'EXE'])

    def test_both_share_analysis_and_archive(self):
        calls = self.run_spec('both')
        self.assertEqual([c[0] for c in calls], ['Analysis', 'PYZ', 'EXE', 'EXE', 'COLLECT'])
        self.assertIs(calls[2][1][0], calls[3][1][0])
        self.assertTrue(calls[3][2]['exclude_binaries'])
        self.assertEqual(calls[2][2]['icon'], calls[3][2]['icon'])
        self.assertEqual(calls[4][2]['name'], 'Simple Folder Gallery')

    def test_installer_only(self):
        calls = self.run_spec('installer')
        self.assertEqual([c[0] for c in calls], ['Analysis', 'PYZ', 'EXE', 'COLLECT'])
        self.assertTrue(calls[2][2]['exclude_binaries'])

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            self.run_spec('invalid')
