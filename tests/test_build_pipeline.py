import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_pipeline as pipeline


class BuildPipelineTests(unittest.TestCase):
    def test_build_and_version(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dist = root / 'dist'
            directory = dist / pipeline.NAME
            setup = dist / (pipeline.NAME + ' Setup.exe')
            def run(args, **kwargs):
                if '-m' in args:
                    self.assertEqual(kwargs['env']['GALLERY_BUILD_MODE'], 'both')
                    (directory / '_internal').mkdir(parents=True)
                    (dist / (pipeline.NAME + '.exe')).touch()
                    (directory / (pipeline.NAME + '.exe')).touch()
                    (directory / '_internal' / 'build_info.json').write_text(json.dumps({'version': '1.2.3'}))
                else:
                    self.assertIn('/DAppVersion=1.2.3', args)
                    setup.touch()
            with patch.dict(os.environ, {'GALLERY_VERSION': '1.2.3'}), patch.object(pipeline, 'find_iscc', return_value=Path('ISCC.exe')), patch.object(pipeline.subprocess, 'run', side_effect=run) as mocked:
                pipeline.build(root)
                self.assertEqual(mocked.call_count, 2)
                self.assertTrue(setup.exists())

    def test_missing_compiler_removes_old_setup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'dist').mkdir()
            setup = root / 'dist' / (pipeline.NAME + ' Setup.exe')
            setup.touch()
            with patch.object(pipeline, 'find_iscc', side_effect=RuntimeError('missing')), patch.object(pipeline.subprocess, 'run') as run:
                with self.assertRaises(RuntimeError):
                    pipeline.build(root)
                run.assert_not_called()
                self.assertFalse(setup.exists())

    def test_independent_modes(self):
        for mode in ('standalone', 'installer'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                dist = root / 'dist'
                dist.mkdir()
                standalone = dist / (pipeline.NAME + '.exe')
                setup = dist / (pipeline.NAME + ' Setup.exe')
                directory = dist / pipeline.NAME
                standalone.write_bytes(b'old standalone')
                setup.write_bytes(b'old setup')
                def run(args, **kwargs):
                    if '-m' in args:
                        self.assertEqual(kwargs['env']['GALLERY_BUILD_MODE'], mode)
                        if mode == 'standalone':
                            standalone.write_bytes(b'new standalone')
                        else:
                            (directory / '_internal').mkdir(parents=True)
                            (directory / standalone.name).touch()
                            (directory / '_internal' / 'build_info.json').write_text(json.dumps({'version': 'source'}))
                    else:
                        setup.write_bytes(b'new setup')
                with patch.dict(os.environ, {'GALLERY_VERSION': 'source'}), patch.object(pipeline, 'find_iscc', return_value=Path('ISCC.exe')) as compiler, patch.object(pipeline.subprocess, 'run', side_effect=run) as mocked:
                    pipeline.build(root, mode)
                    self.assertEqual(mocked.call_count, 1 if mode == 'standalone' else 2)
                    self.assertEqual(compiler.call_count, 0 if mode == 'standalone' else 1)
                self.assertEqual(standalone.read_bytes(), b'new standalone' if mode == 'standalone' else b'old standalone')
                self.assertEqual(setup.read_bytes(), b'new setup' if mode == 'installer' else b'old setup')

    def test_invalid_override(self):
        with patch.dict(os.environ, {'ISCC_PATH': 'nonexistent-compiler.exe'}):
            with self.assertRaises(RuntimeError):
                pipeline.find_iscc()
