@echo off
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=py"
echo Save and close PSC_Section_Optimization.xlsx first. The full search takes several minutes.
"%PY%" "program\optimize.py" %*
if errorlevel 1 goto end
if "%~1"=="" "%PY%" "program\verify.py" --save
:end
echo.
pause
