@echo off
cd /d "%~dp0"

set "GALLERY_VERSION=source"

python -m PyInstaller --clean --noconfirm SimpleFolderGallery.spec

pause