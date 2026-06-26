@echo off
setlocal
REM ============================================================
REM  Workstation Monitor Agent - Uninstaller / Stopper (Windows)
REM  Removes the Startup-folder shortcut and stops the agent.
REM  Usage: uninstall_agent.bat WS-01   (or run and type the id)
REM ============================================================

set "WSID=%~1"
if "%WSID%"=="" set /p WSID=Enter workstation id to stop (e.g. WS-01): 

set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LNK=%STARTUP%\WSAgent_%WSID%.lnk"

echo Removing startup shortcut: %LNK%
if exist "%LNK%" ( del /f /q "%LNK%" & echo   removed. ) else ( echo   not found. )

echo Killing background agent processes (pythonw.exe)...
taskkill /F /IM pythonw.exe 2>nul

echo.
echo Done. Agent %WSID% stopped and auto-start removed.
echo (Note: this kills all pythonw.exe processes on this machine.)
pause
