@echo off
rem ClipCrop - first-time setup. Downloads what ClipCrop needs, makes a desktop shortcut, starts ClipCrop.
setlocal
cd /d "%~dp0"
title ClipCrop - first time setup
set "CURL=%SystemRoot%\System32\curl.exe"
set "TAR=%SystemRoot%\System32\tar.exe"
set "FFZIP=%TEMP%\clipcrop_ffmpeg.zip"
set "FFTMP=%TEMP%\clipcrop_ffmpeg"

echo.
echo  ===========================================================
echo                ClipCrop  -  first time setup
echo  ===========================================================
echo.
echo   This downloads what ClipCrop needs to make videos
echo   (about 115 MB). Please keep this window open.
echo.

rem ---------- 1. internet ----------
echo  [1/3] Checking the internet connection...
"%CURL%" -s -I --max-time 15 https://www.gyan.dev >nul 2>nul
if errorlevel 1 (
  echo.
  echo   X  No internet connection.
  echo      Connect to Wi-Fi or mobile data, then run this file again.
  echo.
  pause
  exit /b 1
)
echo        OK - connected.
echo.

rem ---------- 2. FFmpeg ----------
echo  [2/3] FFmpeg - the video engine (required, about 115 MB)
if exist "tools\ffmpeg\ffmpeg.exe" if exist "tools\ffmpeg\ffprobe.exe" (
  echo        Already installed - skipping.
  goto ff_done
)
echo        Downloading... the progress is shown below:
echo        ^(%%  = how much is done,  "Time Left" = how long it still takes^)
echo.
rem --speed-limit/--speed-time: if the download stalls for 20 s it is retried and RESUMED (-C -)
set "CURLOPT=-L --fail --retry 6 --retry-delay 3 --retry-all-errors --speed-limit 3000 --speed-time 20 -C -"
"%CURL%" %CURLOPT% -o "%FFZIP%" "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
if not errorlevel 1 goto ff_unpack
echo.
echo        The main server is slow or not answering - trying the backup server ^(GitHub, ~200 MB^)...
echo.
del /q "%FFZIP%" >nul 2>nul
"%CURL%" %CURLOPT% -o "%FFZIP%" "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
if not errorlevel 1 goto ff_unpack
echo.
echo   X  The download failed. Check your internet and run this file again.
echo      ^(You can also download FFmpeg later inside ClipCrop: Downloads page.^)
pause
exit /b 1
:ff_unpack
echo.
echo        Unpacking FFmpeg ^(about 10-20 seconds^)...
if exist "%FFTMP%" rmdir /s /q "%FFTMP%"
mkdir "%FFTMP%"
"%TAR%" -xf "%FFZIP%" -C "%FFTMP%"
if not exist tools\ffmpeg mkdir tools\ffmpeg
for /r "%FFTMP%" %%F in (ffmpeg.exe ffprobe.exe) do if exist "%%F" copy /y "%%F" "tools\ffmpeg\" >nul
rmdir /s /q "%FFTMP%" >nul 2>nul
del /q "%FFZIP%" >nul 2>nul
if not exist "tools\ffmpeg\ffmpeg.exe" (
  echo   X  Unpacking failed. Run this file again, or use ClipCrop's Downloads page.
  pause
  exit /b 1
)
echo        OK - FFmpeg installed.
:ff_done
echo.

rem ---------- 3. shortcut ----------
echo  [3/3] Creating a ClipCrop shortcut on your desktop...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ClipCrop.lnk'); $s.TargetPath='%~dp0ClipCrop.exe'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0ClipCrop.exe,0'; $s.Save()" >nul 2>nul
echo        OK.
echo.
echo  ===========================================================
echo   Setup complete!  ClipCrop is starting now.
echo.
echo   Next time: double-click ClipCrop on your desktop.
echo   Optional extras (offline voices, Hindi offline voice):
echo   open ClipCrop - "Downloads" in the left menu.
echo  ===========================================================
echo.
start "" "%~dp0ClipCrop.exe"
timeout /t 8
