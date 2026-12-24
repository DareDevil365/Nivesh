@echo off
title Nivesh backend
cd /d "%~dp0backend"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.11 or newer, then try again.
  pause
  exit /b 1
)
netstat -ano | findstr /r /c:":8000 .*LISTENING" >nul
if not errorlevel 1 (
  echo Port 8000 is already in use, so the backend is probably running already.
  pause
  exit /b 0
)
echo Nivesh backend: http://localhost:8000
echo Keep this window open. Close it to stop the backend.
echo.
python -m uvicorn main:app --port 8000
echo.
echo The backend has stopped. Any error is shown above.
pause
