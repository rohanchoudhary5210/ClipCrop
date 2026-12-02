@echo off
setlocal
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Run scripts\setup.bat first to create the ClipCrop environment.
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -m creatoros --root "%~dp0." approval enroll-owner --key "%USERPROFILE%\creatoros-owner.pem"
exit /b %ERRORLEVEL%
