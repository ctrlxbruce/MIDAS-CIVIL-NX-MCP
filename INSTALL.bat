@echo off
rem Sets up the MIDAS Civil NX server and adds it to Codex. Safe to run again after an update.
call "%~dp0MIDAS MCP Server\SETUP.bat" nopause
if errorlevel 1 goto bad
"%~dp0MIDAS MCP Server\.venv\Scripts\python.exe" -X utf8 "%~dp0MIDAS MCP Server\register_codex.py"
if errorlevel 1 goto bad
call "%~dp0MIDAS MCP Server\LIBRARY.bat" auto
echo.
echo DONE. Close Codex (or VS Code) and open it again, then ask: "Use midas-civil and show midas_status".
if not "%~1"=="nopause" pause
exit /b 0
:bad
echo.
echo INSTALL DID NOT FINISH. Read the message above.
if not "%~1"=="nopause" pause
exit /b 1
