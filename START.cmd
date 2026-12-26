@echo off
setlocal
pushd "%~dp0"
set "POPUTI_CHECK=1"
set "POPUTI_DB="
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8017/ in your browser. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8017
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo Check Python 3.11-3.13, network and port 8017. See README.md.
pause
popd
exit /b 1
