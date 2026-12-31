@echo off
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=py"
if not "%~1"=="" goto args
echo Save and close PSC_Section_Optimization.xlsx first.
echo.
set "SPAN="
set "GIR="
set /p "SPAN=Span in metres (press Enter for the option chosen in the workbook): "
if not defined SPAN goto book
echo.
echo Girder:  press Enter for the optimised girder of this span
echo          type 1 for the 1.8 m deep girder of the reference 30 m model (24 to 32 m)
set /p "GIR=Girder: "
if "%GIR%"=="1" goto fixed
"%PY%" "program\make_mct.py" --span %SPAN%
goto end
:fixed
"%PY%" "program\make_mct.py" --span %SPAN% --girder 1800
goto end
:book
"%PY%" "program\make_mct.py"
goto end
:args
"%PY%" "program\make_mct.py" %*
:end
echo.
pause
