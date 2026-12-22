@echo off
cd /d "%~dp0"
setlocal
python build_pipeline.py both
set "BUILD_EXIT=%ERRORLEVEL%"
pause
exit /b %BUILD_EXIT%
