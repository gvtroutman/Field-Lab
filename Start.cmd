@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
py -3.12 -m venv .venv || python -m venv .venv
if errorlevel 1 goto fail
:deps
if exist ".venv\field-ready" goto run
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
if errorlevel 1 goto fail
echo ready>.venv\field-ready
:run
.venv\Scripts\python.exe field.py %*
pause
exit /b
:fail
echo Setup failed. Check Python 3.12 x64 and your internet connection.
pause
