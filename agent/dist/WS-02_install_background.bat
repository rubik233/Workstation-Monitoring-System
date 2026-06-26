@echo off
setlocal enabledelayedexpansion
REM ============================================================
REM  Workstation Monitor Agent - Background Installer (Windows)
REM  Method: pythonw.exe (no window) + Startup-folder shortcut
REM  - No admin rights needed
REM  - Closing the terminal does NOT stop it
REM  - Auto-starts at every logon
REM  Double-click this file once on the workstation.
REM ============================================================

set "SERVER=http://10.30.60.212:8000"
set "WSID=WS-02"

REM ---- Resolve agent directory (parent of this dist folder) ----
pushd "%~dp0.."
set "AGENT_DIR=%CD%"
popd

REM ---- Detect a usable Python interpreter ----
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe" )
if not defined PY ( if exist "%USERPROFILE%\miniconda3\python.exe" set "PY=%USERPROFILE%\miniconda3\python.exe" )
if not defined PY ( if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe" )
if not defined PY ( if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe" )
if not defined PY ( if exist "C:\Python312\python.exe" set "PY=C:\Python312\python.exe" )
if not defined PY ( if exist "C:\Python311\python.exe" set "PY=C:\Python311\python.exe" )

if not defined PY (
  echo [ERROR] Python not found. Install Python 3 and tick "Add Python to PATH".
  echo Download: https://www.python.org/downloads/
  pause
  exit /b 1
)

REM ---- Derive pythonw.exe (windowless) ----
if /I "%PY%"=="python" (
  set "PYW=pythonw"
  for /f "delims=" %%i in ('where pythonw 2^>nul') do set "PYW=%%i"
) else (
  set "PYW=%PY:python.exe=pythonw.exe%"
)

echo Using Python : %PY%
echo Using Pythonw: %PYW%
echo Agent dir    : %AGENT_DIR%
%PY% --version

echo.
echo [1/3] Installing dependencies...
%PY% -m pip install -q -r "%AGENT_DIR%\requirements.txt"

echo.
echo [2/3] Installing background autostart (no window)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_background.ps1" -AgentDir "%AGENT_DIR%" -Pythonw "%PYW%" -Server "%SERVER%" -Wsid "%WSID%"

echo.
echo ============================================================
echo  DONE. Agent "%WSID%" should now be running in background.
echo  - Auto-starts at every logon.
echo  - Closing this window will NOT stop it.
echo  - To stop: run uninstall_agent.bat  (enter %WSID%)
echo ============================================================
pause
