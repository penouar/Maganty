@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -m venv .venv
  if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe run_local.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Startup failed. Please copy the error above.
pause
exit /b 1
