"""Build selected Windows distributions using shared compilation logic."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
NAME = 'Simple Folder Gallery'


def find_iscc():
    override = os.environ.get('ISCC_PATH')
    if override:
        path = Path(override)
        if path.is_file():
            return path.resolve()
        raise RuntimeError('ISCC_PATH does not point to an existing compiler.')
    found = shutil.which('ISCC.exe')
    if found:
        return Path(found).resolve()
    candidates = []
    if sys.platform == 'win32':
        import winreg
        key = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1'
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                        location, _ = winreg.QueryValueEx(handle, 'InstallLocation')
                    candidates.append(Path(location) / 'ISCC.exe')
                except OSError:
                    pass
    for variable in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
        if os.environ.get(variable):
            base = Path(os.environ[variable])
            candidates.extend((base / 'Inno Setup 6' / 'ISCC.exe',
                               base / 'Programs' / 'Inno Setup 6' / 'ISCC.exe'))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise RuntimeError('Inno Setup 6 not found. Install it or set ISCC_PATH to ISCC.exe.')


def build(root=ROOT, mode='both'):
    if mode not in ('standalone', 'installer', 'both'):
        raise ValueError('Invalid build mode: ' + mode)
    version = os.environ.get('GALLERY_VERSION', 'source')
    if not re.fullmatch(r'source|v?[0-9]+\.[0-9]+\.[0-9]+(?:r|-[0-9]+b)?', version):
        raise RuntimeError('Invalid GALLERY_VERSION: ' + version)
    dist = root / 'dist'
    standalone = dist / (NAME + '.exe')
    directory = dist / NAME
    setup = dist / (NAME + ' Setup.exe')
    want_standalone = mode in ('standalone', 'both')
    want_installer = mode in ('installer', 'both')
    if want_installer:
        setup.unlink(missing_ok=True)
        compiler = find_iscc()
        if directory.exists():
            shutil.rmtree(directory)
    if want_standalone:
        standalone.unlink(missing_ok=True)
    env = dict(os.environ, GALLERY_VERSION=version, GALLERY_BUILD_MODE=mode)
    print(f'Building {mode} distribution...', flush=True)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm',
                    'SimpleFolderGallery.spec'], cwd=root, env=env, check=True)
    outputs = []
    if want_standalone:
        if not standalone.is_file():
            raise RuntimeError('PyInstaller did not produce the standalone executable.')
        outputs.append(standalone)
    if want_installer:
        if not (directory / standalone.name).is_file():
            raise RuntimeError('PyInstaller did not produce the one-directory executable.')
        metadata = json.loads((directory / '_internal' / 'build_info.json').read_text(encoding='utf-8'))
        if metadata.get('version') != version:
            raise RuntimeError('Application build version does not match requested installer version.')
        print('Compiling installer...', flush=True)
        try:
            subprocess.run([str(compiler), '/DAppVersion=' + version,
                            str(root / 'installer' / 'SimpleFolderGallery.iss')],
                           cwd=root, check=True)
            if not setup.is_file():
                raise RuntimeError('Inno Setup did not produce the expected installer.')
        except BaseException:
            setup.unlink(missing_ok=True)
            raise
        outputs.append(setup)
    print(f'Build successful ({version}):', flush=True)
    for output in outputs:
        print(f'  {output}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", choices=("standalone", "installer", "both"), default="both")
    args = parser.parse_args()
    try:
        build(mode=args.mode)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'Build failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
