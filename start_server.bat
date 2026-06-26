@echo off
chcp 65001 >nul
REM Workstation Monitor - Server launcher (Windows)
cd /d "%~dp0server"
echo Current dir: %cd%
echo Installing dependencies...
pip install -q -r requirements.txt
echo Starting server. Dashboard: http://10.30.59.195:8000
python app.py
pause
