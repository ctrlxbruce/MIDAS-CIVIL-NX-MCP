@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 tests\run_all.py
if not "%~1"=="nopause" pause
