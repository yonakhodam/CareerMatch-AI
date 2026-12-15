@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set NEXT_TELEMETRY_DISABLED=1
py -3.12 -B verify_runtime.py || goto error
py -3.12 -V || goto error
node -e "if (+process.versions.node.split('.')[0]<20) process.exit(1)" || goto error
call npm.cmd -v || goto error
py -3.12 -m venv .venv || goto error
.venv\Scripts\python -m pip install -r requirements.txt || goto error
.venv\Scripts\python -m pip check || goto error
.venv\Scripts\python -B -c "from integration.runtime import load;print(load()[0].configuration_id)" || goto error
cd frontend
call npm.cmd ci --ignore-scripts --no-audit --no-fund || goto error
call npm.cmd run build || goto error
echo Setup complete. Start run.bat
exit /b 0
:error
echo Setup failed. Check Python 3.12, Node 22, npm, network and private model files above.
exit /b 1
