@echo off
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=py"
if "%PY%"=="py" where py >nul 2>nul || set "PY=python"
if not exist ".venv\Scripts\python.exe" "%PY%" -m venv .venv
if errorlevel 1 goto bad
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto bad
".venv\Scripts\python.exe" write_config.py
goto end
:bad
echo SETUP DID NOT FINISH. Python 3.11 or newer and internet are needed.
if not "%~1"=="nopause" pause
exit /b 1
:end
if not "%~1"=="nopause" pause
