@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import fastapi,uvicorn,webapp" >nul 2>&1
if errorlevel 1 (
  "%PY%" -m pip install -r requirements-web.txt || goto fail
)
if not exist "webui\dist\api-docs.html" (
  pushd webui
  call npm.cmd ci --no-audit --no-fund || goto fail
  call npm.cmd run build || goto fail
  popd
)
if not exist ".venv-rag\Scripts\python.exe" echo RAG environment missing. See WEB_MVP.md for visa search setup.
"%PY%" -B launch_web.py %1
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. See WEB_MVP.md.
pause
exit /b 1
