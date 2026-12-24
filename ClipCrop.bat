@echo off
rem ============================================================
rem  ClipCrop - the ONE file you need.
rem  Double-click: installs anything missing, then opens ClipCrop.
rem  (Python, FFmpeg, Python packages, offline Piper voice, desktop shortcut)
rem
rem  Optional (for Task Scheduler / power users):
rem    ClipCrop.bat auto      make all new reels + upload/schedule (log: autorun.log)
rem    ClipCrop.bat make      make all new reels only
rem    ClipCrop.bat debug     open the app with a console that shows errors
rem    ClipCrop.bat share     create ClipCrop_Share.zip    (small, other PC installs itself)
rem    ClipCrop.bat release   create ClipCrop.zip (clean: ClipCrop.exe + first-time setup .bat)
rem    ClipCrop.bat installer create ClipCrop_Setup_<version>.exe (a normal Windows app: Start menu, uninstall)
rem    ClipCrop.bat setup     force re-check / reinstall everything
rem ============================================================
setlocal
cd /d "%~dp0"
title ClipCrop
set MODE=%~1
rem always use the Windows tar/curl (they understand .zip)
set "TAR=%SystemRoot%\System32\tar.exe"
set "CURL=%SystemRoot%\System32\curl.exe"

if /i "%MODE%"=="share" goto share
if /i "%MODE%"=="setup" goto setup
if not exist ".venv\installed.ok" goto setup
rem a venv copied from another PC has the files but its python cannot start
.venv\Scripts\python -c "" >nul 2>nul || goto setup
goto ready

rem ============================================================
:setup
echo.
echo  ==========================================
echo     ClipCrop setup - installs everything
echo  ==========================================
echo.
where winget >nul 2>nul
if errorlevel 1 (
  echo  winget was not found. Install "App Installer" from the Microsoft Store
  echo  ^(or Python 3.12 from python.org^), then double-click ClipCrop.bat again.
  pause & exit /b 1
)

echo  [1/5] Python...
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if defined PY goto py_ok
echo        not found - installing Python 3.12 ...
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3"
if defined PY goto py_ok
echo  Python was installed but can't be found yet. Close this window and double-click ClipCrop.bat again.
pause & exit /b 1
:py_ok
%PY% --version

echo.
echo  [2/5] FFmpeg...
set "FF="
where ffmpeg >nul 2>nul && set FF=1
if exist "tools\ffmpeg\ffmpeg.exe" set FF=1
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set FF=1
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*" set FF=1
if defined FF (echo        already installed.) else (
  echo        installing FFmpeg ^(about 200 MB^)...
  winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements
)

echo.
echo  [3/5] Python packages...
.venv\Scripts\python -c "" >nul 2>nul && goto venv_ok
if exist .venv rmdir /s /q .venv
%PY% -m venv .venv
if errorlevel 1 (echo  Could not create the Python environment. & pause & exit /b 1)
:venv_ok
.venv\Scripts\python -m pip install --upgrade pip --quiet --disable-pip-version-check
echo        downloading Python packages (progress below)...
.venv\Scripts\python -m pip install -r requirements.txt --disable-pip-version-check --progress-bar on
if errorlevel 1 (echo  Package install failed - check your internet and try again. & pause & exit /b 1)
echo        ok.

echo.
echo  [4/5] Offline voice (Piper, about 85 MB) - progress below...
if exist "tools\piper\piper.exe" if exist "tools\piper\en_US-ryan-medium.onnx" (echo        already installed. & goto shortcut)
if exist "tools\piper\piper.exe" goto piper_voice
"%CURL%" -L --fail --retry 6 --retry-delay 3 --retry-all-errors --speed-limit 3000 --speed-time 20 -C - -o piper_win.zip "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
if errorlevel 1 (echo        Piper download failed - the edge / sapi voices still work. & goto shortcut)
if not exist tools mkdir tools
"%TAR%" -xf piper_win.zip -C tools
del piper_win.zip
:piper_voice
if not exist tools\piper mkdir tools\piper
rem pinned revision: newer voice files don't work with this piper.exe
set "HF=https://huggingface.co/rhasspy/piper-voices/resolve/e7229f7d33a1/en/en_US/ryan/medium"
"%CURL%" -L --fail --retry 6 --retry-delay 3 --retry-all-errors --speed-limit 3000 --speed-time 20 -C - -o "tools\piper\en_US-ryan-medium.onnx" "%HF%/en_US-ryan-medium.onnx"
"%CURL%" -L --fail --retry 6 --retry-delay 3 --retry-all-errors --speed-limit 3000 --speed-time 20 -C - -o "tools\piper\en_US-ryan-medium.onnx.json" "%HF%/en_US-ryan-medium.onnx.json"
if exist "tools\piper\en_US-ryan-medium.onnx" (echo        ok.) else (echo        voice download failed - the edge / sapi voices still work.)

:shortcut
echo.
echo  [5/5] Desktop shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ClipCrop.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()" >nul 2>nul
echo ok> .venv\installed.ok
echo.
echo  ==========================================
echo   Setup done!  Next time just double-click
echo   the ClipCrop icon on your desktop.
echo  ==========================================
echo.
if /i "%MODE%"=="setup" (pause & exit /b 0)

rem ============================================================
:ready
if /i "%MODE%"=="auto"     (.venv\Scripts\python cli.py all  >> autorun.log 2>&1 & exit /b)
if /i "%MODE%"=="make"     (.venv\Scripts\python cli.py make & pause & exit /b)
if /i "%MODE%"=="debug"    (.venv\Scripts\python app.py & pause & exit /b)
if /i "%MODE%"=="release"  goto release
if /i "%MODE%"=="installer" (.venv\Scripts\python -B installer\build.py & pause & exit /b)
start "" .venv\Scripts\pythonw app.py
exit /b 0

rem ============================================================
:share
rem Small zip: the code + this file. The other PC double-clicks ClipCrop.bat and it installs itself.
if not exist releases mkdir releases
if exist releases\ClipCrop_Share.zip del /q releases\ClipCrop_Share.zip
"%TAR%" -a -c -f releases\ClipCrop_Share.zip --exclude=__pycache__ ClipCrop.bat app.py cli.py requirements.txt README.md secrets.example.yaml core gui assets installer docs
if errorlevel 1 (echo Zip failed. & pause & exit /b 1)
echo.
echo  Done: releases\ClipCrop_Share.zip  - send it. The other person unzips it and double-clicks ClipCrop.bat.
echo  ^(Your keys in secrets.yaml are NOT included.^)
pause
exit /b 0

rem ============================================================
:release
rem Clean zip for sharing: ClipCrop.exe + "Setup - run this first.bat".
rem FFmpeg is downloaded by the setup; offline voices from the app's Downloads page.
echo.
echo  [1/4] Building ClipCrop.exe  (1-3 minutes, please wait)...
.venv\Scripts\python -m pip install pyinstaller --quiet --disable-pip-version-check
.venv\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --name ClipCrop --icon assets\clipcrop.ico ^
  --add-data "assets;assets" --add-data "core\studio\page.html;core\studio" --add-data "core\studio\gsap.min.js;core\studio" --add-data "core\studio\editor;core\studio\editor" --log-level WARN --exclude-module PIL ^
  --collect-all edge_tts --collect-all sv_ttk --collect-all pyttsx3 --collect-submodules comtypes ^
  --collect-all webview --collect-all pythonnet --collect-all clr_loader ^
  --hidden-import pyttsx3.drivers.sapi5 app.py
if errorlevel 1 (echo Build failed. & pause & exit /b 1)
echo  [2/4] Putting the folder together...
set "OUT=dist\ClipCrop"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
copy /y dist\ClipCrop.exe "%OUT%\" >nul
copy /y "installer\Setup - run this first.bat" "%OUT%\" >nul
copy /y installer\START_HERE.txt "%OUT%\" >nul
xcopy /e /i /q /y docs "%OUT%\docs" >nul
copy /y README.md "%OUT%\docs\" >nul
echo  [3/4] Writing default settings  (your own settings and keys are NOT included)...
.venv\Scripts\python -c "import yaml; from core.config import DEFAULTS; yaml.safe_dump(DEFAULTS, open(r'%OUT%\config.yaml', 'w', encoding='utf-8'), sort_keys=False, allow_unicode=True)"
echo  [4/4] Zipping...
if not exist releases mkdir releases
if exist releases\ClipCrop.zip del /q releases\ClipCrop.zip
"%TAR%" -a -c -f releases\ClipCrop.zip -C dist ClipCrop
if errorlevel 1 (echo Zip failed. & pause & exit /b 1)
rmdir /s /q build >nul 2>nul
rmdir /s /q dist >nul 2>nul
del /q ClipCrop.spec >nul 2>nul
echo.
echo  Done: releases\ClipCrop.zip  - send it. The other person unzips it and runs "Setup - run this first.bat".
pause
exit /b 0
