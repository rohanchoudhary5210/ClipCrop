@echo off
setlocal
set ROOT=%~dp0..
cd /d "%ROOT%"

if not exist ".venv\Scripts\python.exe" (
    echo Creating local virtual environment .venv...
    python -m venv .venv || exit /b 1
)

echo Installing ClipCrop and its development dependencies...
".venv\Scripts\python.exe" -m pip install -e ".[dev]" || exit /b 1

if not exist "config.json" (
    ".venv\Scripts\python.exe" -m creatoros workspace init || exit /b 1
)

echo Running environment doctor check...
".venv\Scripts\python.exe" -m creatoros doctor
exit /b %ERRORLEVEL%
