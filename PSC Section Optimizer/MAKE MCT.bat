@echo off
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=py"
if not "%~1"=="" goto args
echo Loads, construction stages and combinations are those of the 30 m reference model; girders with a wide bulb.
echo.
set "SPAN="
set "WIDTH="
set "GIR="
set /p "SPAN=Span in metres (press Enter for the option chosen in the workbook): "
if not defined SPAN goto book
set /p "WIDTH=Deck width in metres (Enter = 8.4): "
set /p "GIR=Number of girders (Enter = 3): "
if not defined WIDTH set "WIDTH=8.4"
if not defined GIR set "GIR=3"
"%PY%" "program\make_mct.py" --span %SPAN% --width %WIDTH% --n %GIR%
goto end
:book
echo Save and close PSC_Section_Optimization.xlsx first.
"%PY%" "program\make_mct.py"
goto end
:args
"%PY%" "program\make_mct.py" %*
:end
echo.
pause
