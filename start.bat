@echo off
setlocal
title BhashaGuard AI - Start
cd /d "%~dp0"

echo ============================================================
echo  BhashaGuard AI - Starting
echo  Correct the language. Protect the meaning.
echo ============================================================
echo.
echo Folder: "%CD%"
echo.

rem ---------- Sanity checks ----------
if exist "backend\.venv\Scripts\python.exe" goto :check_frontend
echo [ERROR] Backend is not set up yet - backend\.venv was not found.
echo Please run setup.bat first, then run start.bat again.
echo.
pause
exit /b 1

:check_frontend
if exist "frontend\node_modules" goto :check_env
echo [ERROR] Frontend packages are not installed yet.
echo Please run setup.bat first, then run start.bat again.
echo.
pause
exit /b 1

:check_env
if exist "backend\.env" goto :check_key
echo [WARNING] backend\.env was not found.
echo The app will run with deterministic checks only, no AI analysis.
echo Run setup.bat and paste your Groq API key into backend\.env
echo to enable AI.
echo.
goto :detect_entry

:check_key
findstr /b /c:"GROQ_API_KEY=gsk_" "backend\.env" >nul 2>nul
if not errorlevel 1 goto :detect_entry
echo [NOTE] No Groq API key detected in backend\.env yet.
echo The app will run with deterministic checks only, no AI analysis.
echo Paste your free key from https://console.groq.com into
echo backend\.env and restart to enable the AI agents.
echo See RUN_GUIDE.md.
echo.

rem ---------- Detect backend entry point ----------
:detect_entry
set "BACKEND_APP=main:app"
if exist "backend\app.py" set "BACKEND_APP=app:app"
if exist "backend\app\main.py" set "BACKEND_APP=app.main:app"
if exist "backend\main.py" set "BACKEND_APP=main:app"
echo Backend entry point: %BACKEND_APP%
echo.

rem ---------- Start backend ----------
echo Starting backend on http://localhost:8000 ...
start "BhashaGuard AI - Backend" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn %BACKEND_APP% --reload --port 8000"

rem ---------- Start frontend ----------
echo Starting frontend on http://localhost:5173 ...
start "BhashaGuard AI - Frontend" /D "%~dp0frontend" cmd /k "call npm run dev"

echo.
echo ============================================================
echo  BhashaGuard AI is starting in two new windows.
echo.
echo    Website:       http://localhost:5173
echo    Backend API:   http://localhost:8000
echo    Health check:  http://localhost:8000/api/health
echo.
echo  Wait a few seconds, then open the website in your browser.
echo  Keep both new windows open while you use the app.
echo  To stop the app, close both windows.
echo ============================================================
echo.
pause
endlocal
