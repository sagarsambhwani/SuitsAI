@echo off
setlocal EnableExtensions EnableDelayedExpansion
title SuitsAI Laptop Worker

set "REPO_ROOT=%~dp0..\.."
for %%I in ("%REPO_ROOT%") do set "REPO_ROOT=%%~fI"
set "ENV_FILE=%REPO_ROOT%\.env.worker"
set "PY_EXE=F:\NewWorkspace\VoyagerAI-phase24\.venv\Scripts\python.exe"

if not exist "%PY_EXE%" (
  echo [ERROR] Phase 24 Python venv not found at:
  echo   %PY_EXE%
  echo Set PY_EXE in apps\worker\start-worker.cmd if your venv moved.
  pause
  exit /b 1
)

if not exist "%ENV_FILE%" (
  echo [SETUP NEEDED] Missing %ENV_FILE%
  echo Create that file ^(it is gitignored^) with:
  echo   SUITSAI_API_URL=https://suitsai-jobs-api.djsagarsambhwani.workers.dev
  echo   SUITSAI_WORKER_TOKEN=^<your-worker-bearer-token^>
  echo Then double-click start-worker.cmd again.
  pause
  exit /b 1
)

for /f "usebackq tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
  set "KEY=%%A"
  if not "!KEY!"=="" if not "!KEY:~0,1!"=="#" (
    set "%%A=%%B"
  )
)

set "PYTHONPATH=%REPO_ROOT%"
echo Starting SuitsAI outbound laptop worker...
echo Repo: %REPO_ROOT%
echo API:  %SUITSAI_API_URL%
echo Keep this window open while processing jobs. Press Ctrl+C to stop.
echo.

"%PY_EXE%" -m apps.worker.poller
set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo Worker exited with code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%
