@echo off
cd /d "%~dp0"
py -3.12 -B restore_runtime.py
exit /b %errorlevel%
