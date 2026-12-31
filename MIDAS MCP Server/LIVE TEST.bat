@echo off
cd /d "%~dp0"
if not defined MIDAS_BASE_URL set "MIDAS_BASE_URL=INDIA"
set "MIDAS_KEY_FROM_REGISTRY=1"
".venv\Scripts\python.exe" -X utf8 live_test.py %*
pause
