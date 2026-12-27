@echo off
setlocal
cd /d "%~dp0"
set TRAVEL_WEB_EXTRACT=1
call start_web.cmd %*
