@echo off
setlocal enabledelayedexpansion
REM ===== Workstation Monitor Agent - WS-03 (Windows) =====
set "SERVER=http://10.30.60.212:8000"
set "WSID=WS-03"

cd /d "%~dp0.."

REM ---- Detect a usable Python interpreter ----
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( py -3 --version >nul 2>nul && set "PY=py -3" )
if not defined PY ( if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe" )
if not defined PY ( if exist "%USERPROFILE%\miniconda3\python.exe" set "PY=%USERPROFILE%\miniconda3\python.exe" )
if not defined PY ( if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe" )
if not defined PY ( if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe" )
if not defined PY ( if exist "C:\Python312\python.exe" set "PY=C:\Python312\python.exe" )
if not defined PY ( if exist "C:\Python311\python.exe" set "PY=C:\Python311\python.exe" )

if not defined PY (
  echo [ERROR] Python not found. Please install Python 3 and tick "Add Python to PATH".
  echo Download: https://www.python.org/downloads/
  pause
  exit /b 1
)

echo Using Python: %PY%
%PY% --version

echo Installing dependencies...
%PY% -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo [WARN] pip install failed, retry with default index...
  %PY% -m pip install -r requirements.txt
)

echo Starting agent: %WSID% -^> %SERVER%
%PY% agent.py --server %SERVER% --id %WSID%
pause
