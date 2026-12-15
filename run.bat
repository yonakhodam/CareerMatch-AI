@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist frontend\out\index.html (echo Run setup.bat first & exit /b 1)
.venv\Scripts\python -B launch.py %1
