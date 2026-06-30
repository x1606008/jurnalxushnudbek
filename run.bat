@echo off
cd /d "%~dp0"
python database.py
python app.py
pause
