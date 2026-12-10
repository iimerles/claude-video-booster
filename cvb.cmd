@echo off
setlocal
if defined CVB_PYTHON goto runtime_found
set "CVB_PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%CVB_PYTHON%" goto runtime_found
set "CVB_PYTHON=python"
where python >nul 2>nul
if errorlevel 1 set "CVB_PYTHON=py"
:runtime_found
if not defined CVB_DEPS set "CVB_DEPS=%~dp0.cvb-deps"
set "PYTHONPATH=%CVB_DEPS%;%PYTHONPATH%"
if /I "%~1"=="setup" goto setup
"%CVB_PYTHON%" -B -X utf8 "%~dp0scripts\cvb.py" %*
exit /b %ERRORLEVEL%
:setup
"%CVB_PYTHON%" -m pip install --disable-pip-version-check --only-binary=:all: --target "%CVB_DEPS%" -r "%~dp0requirements.txt" yt-dlp
exit /b %ERRORLEVEL%
