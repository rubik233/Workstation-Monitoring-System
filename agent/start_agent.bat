@echo off
chcp 65001 >nul
REM ===== Workstation Monitor Agent launcher (Windows) =====
REM Edit the two values below:
REM   SERVER = backend server address
REM   WSID   = this workstation id (WS-01 / WS-02 / WS-03 / WS-04)
set SERVER=http://10.30.60.212:8000
set WSID=WS-01

cd /d "%~dp0"
echo Current dir: %cd%
echo Installing dependencies...
pip install -q -r requirements.txt
echo Starting agent: %WSID% -^> %SERVER%
python agent.py --server %SERVER% --id %WSID%
pause
