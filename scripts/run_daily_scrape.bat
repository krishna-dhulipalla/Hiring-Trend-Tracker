@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -m src.main --all --days 7
exit /b %errorlevel%
