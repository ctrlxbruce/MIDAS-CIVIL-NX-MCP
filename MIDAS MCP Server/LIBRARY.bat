@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" echo Run INSTALL.bat or SETUP.bat first.& goto end
set "PY=.venv\Scripts\python.exe"
if /i "%~1"=="auto" goto auto
echo 1. Downloading the official MIDAS manual text to this PC (about 1 minute)...
"%PY%" -X utf8 library.py manual
echo.
echo 2. Your code books (IRC:6, IRC:112, handbooks) as PDF files.
set "C="
set /p "C=Paste the folder path (Enter = the folder codes of this package): "
if not defined C set "C=%~dp0..\codes"
set C=%C:"=%
"%PY%" -X utf8 library.py codes "%C%"
goto end
:auto
if not exist "library\manual.db" echo Downloading the official MIDAS manual text (about 1 minute)...& "%PY%" -X utf8 library.py manual || echo The manual was not downloaded. Run LIBRARY.bat later.
if not exist "library\codes.db" if exist "%~dp0..\codes\*.pdf" "%PY%" -X utf8 library.py codes "%~dp0..\codes"
exit /b 0
:end
pause
