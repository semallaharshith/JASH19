@echo off
setlocal
title BhashaGuard AI - Setup
cd /d "%~dp0"

echo ============================================================
echo  BhashaGuard AI - Setup
echo  Correct the language. Protect the meaning.
echo ============================================================
echo.
echo Folder: "%CD%"
echo.

rem ---------- Find a supported Python: 3.10 to 3.13 ----------
set "PYCMD="
where python >nul 2>nul
if errorlevel 1 goto :try_py_launcher
python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul
if errorlevel 1 goto :try_py_launcher
set "PYCMD=python"
goto :python_ok

:try_py_launcher
where py >nul 2>nul
if errorlevel 1 goto :python_missing
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.12"
if defined PYCMD goto :python_ok
py -3.11 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.11"
if defined PYCMD goto :python_ok
py -3.10 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.10"
if defined PYCMD goto :python_ok
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.13"
if defined PYCMD goto :python_ok
goto :python_missing

:python_missing
echo [ERROR] No supported Python was found on this computer.
echo.
echo BhashaGuard AI needs Python 3.10, 3.11, 3.12 or 3.13.
echo What Windows finds for "python" right now:
where python
python --version
echo.
echo Please install Python 3.12 from https://www.python.org/downloads/
echo IMPORTANT: tick "Add python.exe to PATH" on the first installer screen.
echo Then close this window, open a new one and run setup.bat again.
echo.
pause
exit /b 1

:python_ok
for /f "tokens=*" %%v in ('%PYCMD% --version') do echo [OK] %%v found via: %PYCMD%
echo.

rem ---------- Check Node.js ----------
where node >nul 2>nul
if errorlevel 1 goto :node_missing
for /f "tokens=*" %%v in ('node --version') do echo [OK] Node.js %%v found.
echo.
goto :venv_check

:node_missing
echo [ERROR] Node.js was not found on this computer.
echo.
echo Please install the Node.js LTS version from https://nodejs.org/
echo Then run setup.bat again.
echo.
pause
exit /b 1

rem ---------- Backend virtual environment ----------
:venv_check
if exist "backend\.venv\Scripts\python.exe" goto :venv_exists
echo Creating backend virtual environment in backend\.venv ...
%PYCMD% -m venv "backend\.venv"
if errorlevel 1 goto :venv_failed
echo [OK] Virtual environment created.
echo.
goto :backend_packages

:venv_exists
echo [OK] Backend virtual environment already exists: backend\.venv
echo.
goto :backend_packages

:venv_failed
echo.
echo [ERROR] Could not create the Python virtual environment.
echo If this folder is inside OneDrive, try moving the whole
echo BhashaGuard-AI folder to D:\BhashaGuard-AI and run setup.bat there.
echo.
pause
exit /b 1

rem ---------- Backend packages ----------
:backend_packages
echo Installing backend packages from backend\requirements.txt ...
echo This can take a few minutes on the first run.
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip
"backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
if errorlevel 1 goto :backend_failed
echo [OK] Backend packages installed.
echo.
goto :embeddings_check

rem ---------- Optional semantic alignment packages ----------
:embeddings_check
if "%BHASHAGUARD_INSTALL_EMBEDDINGS%"=="1" goto :embeddings_install
echo [NOTE] Optional semantic alignment packages were not installed.
echo        Comparison mode will use the labelled fallback alignment.
echo        To install the optional embeddings packages, set
echo        BHASHAGUARD_INSTALL_EMBEDDINGS=1 and run setup.bat again,
echo        or run this command manually:
echo        backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-embeddings.txt
echo.
goto :env_check

:embeddings_install
echo Installing optional embeddings packages. This is a large download...
"backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements-embeddings.txt"
if errorlevel 1 goto :embeddings_failed
echo [OK] Optional embeddings packages installed.
echo.
goto :env_check

:embeddings_failed
echo [WARNING] Optional embeddings installation failed.
echo           The app still works with fallback alignment.
echo.
goto :env_check

:backend_failed
echo.
echo [ERROR] Backend package installation failed.
echo Check your internet connection and that backend\requirements.txt exists,
echo then run setup.bat again.
echo.
pause
exit /b 1

rem ---------- Backend .env ----------
:env_check
if exist "backend\.env" goto :env_exists
if exist "backend\.env.example" goto :env_from_example
if exist ".env.example" goto :env_from_root_example
echo GROQ_API_KEY=your_groq_api_key_here> "backend\.env"
echo GROQ_MODEL=llama-3.3-70b-versatile>> "backend\.env"
echo [OK] Created backend\.env with placeholder values.
goto :env_done

:env_exists
echo [OK] backend\.env already exists - leaving it unchanged.
goto :env_done

:env_from_example
copy /y "backend\.env.example" "backend\.env" >nul
echo [OK] Created backend\.env from backend\.env.example
goto :env_done

:env_from_root_example
copy /y ".env.example" "backend\.env" >nul
echo [OK] Created backend\.env from .env.example
goto :env_done

:env_done
echo      Remember: paste your free Groq API key into backend\.env
echo      See RUN_GUIDE.md, Step 3 and Step 5. Never share the key.
echo.

rem ---------- Frontend packages ----------
echo Installing frontend packages ...
echo This can take a few minutes on the first run.
pushd "frontend"
call npm install
if errorlevel 1 goto :frontend_failed
popd
echo [OK] Frontend packages installed.
echo.
goto :setup_done

:frontend_failed
popd
echo.
echo [ERROR] Frontend package installation failed.
echo Check your internet connection and that Node.js LTS is installed,
echo then run setup.bat again.
echo.
pause
exit /b 1

:setup_done
echo ============================================================
echo  Setup complete!
echo.
echo  Next steps:
echo    1. Paste your Groq API key into backend\.env
echo       Get a free key at https://console.groq.com
echo    2. Double-click start.bat
echo    3. Open http://localhost:5173 in your browser
echo.
echo  Full beginner guide: RUN_GUIDE.md
echo ============================================================
echo.
pause
endlocal
