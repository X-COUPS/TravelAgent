@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
".venv\Scripts\python.exe" -B launch_serp.py
if errorlevel 1 pause
