@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
.venv\Scripts\python -m pytest -q tests || exit /b 1
if /I "%1"=="browser" .venv\Scripts\python -u tests/browser.py
exit /b %errorlevel%
