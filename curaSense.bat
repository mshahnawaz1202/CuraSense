@echo off
setlocal EnableExtensions EnableDelayedExpansion
title CuraSense - Local Development
cd /d "%~dp0"
set "ROOT=%CD%"
set "BACKEND_PY=%ROOT%\backend\venv\Scripts\python.exe"
set "FRONTEND_DIR=%ROOT%\frontend"

:menu
cls
echo ============================================================
echo    CuraSense - Local Development Console
echo ============================================================
echo    Repo: %ROOT%
echo    Use your own clinician account - no demo data is seeded.
echo.
echo    [1]  First-time setup (venv + dependencies + .env)
echo    [2]  Apply database migrations
echo    [3]  Verify database schema
echo    [4]  Start backend API        http://localhost:8000
echo    [5]  Start frontend            http://localhost:5173
echo    [6]  Start backend + frontend
echo    [7]  Run API verification checks
echo    [8]  Show status / health
echo    [0]  Exit
echo.
set "CHOICE="
set /p "CHOICE=Select an option: "
if not defined CHOICE goto menu
set "CHOICE=%CHOICE: =%"
if "%CHOICE%"=="1"  goto setup
if "%CHOICE%"=="2"  goto migrate
if "%CHOICE%"=="3"  goto verify_schema
if "%CHOICE%"=="4"  goto start_backend_only
if "%CHOICE%"=="5"  goto start_frontend_only
if "%CHOICE%"=="6"  goto start_both
if "%CHOICE%"=="7"  goto checks
if "%CHOICE%"=="8"  goto status
if "%CHOICE%"=="0"  goto finish
echo Invalid option: %CHOICE%
timeout /t 1 >nul
goto menu

rem ============================================================
rem  Setup
rem ============================================================
:setup
cls
echo [Setup] CuraSense local development
echo.
call :check_prereqs || goto menu

echo [1/4] Backend virtual environment
if exist "%BACKEND_PY%" (
    echo       Already exists: backend\venv
) else (
    echo       Creating backend\venv ...
    set "PY_CMD=py"
    where py >nul 2>&1
    if errorlevel 1 set "PY_CMD=python"
    call !PY_CMD! -m venv "%ROOT%\backend\venv"
    if errorlevel 1 (
        echo [ERROR] Could not create the backend virtual environment.
        pause
        goto menu
    )
)

echo [2/4] Backend dependencies
"%BACKEND_PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Could not upgrade pip.
    pause
    goto menu
)
"%BACKEND_PY%" -m pip install -r "%ROOT%\backend\requirements.txt"
if errorlevel 1 (
    echo [ERROR] Could not install backend requirements.
    pause
    goto menu
)

echo [3/4] Frontend dependencies
pushd "%FRONTEND_DIR%"
call npm install
if errorlevel 1 (
    echo [ERROR] npm install failed.
    popd
    pause
    goto menu
)
popd

echo [4/4] Backend environment file
if exist "%ROOT%\backend\.env" (
    echo       backend\.env already exists - leaving it unchanged.
) else (
    call :create_env
)

echo.
echo Setup complete.
echo.
echo   Next steps:
echo     1. Edit backend\.env if your database URL is different.
echo     2. Choose option 2 to create/update the database schema.
echo     3. Choose option 6 to start the backend and frontend.
echo     4. Sign up in the app with your own credentials.
echo.
pause
goto menu

rem ============================================================
rem  Database
rem ============================================================
:migrate
cls
call :require_backend || goto menu
echo [Database] Applying migrations...
echo.
"%BACKEND_PY%" "%ROOT%\backend\db\migrate.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Migration failed. Check that PostgreSQL is running and
    echo         that DATABASE_URL in backend\.env is correct.
)
echo.
pause
goto menu

:verify_schema
cls
call :require_backend || goto menu
echo [Database] Verifying schema...
echo.
"%BACKEND_PY%" "%ROOT%\backend\db\verify_schema.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Schema verification found problems.
)
echo.
pause
goto menu

rem ============================================================
rem  Run
rem ============================================================
:start_backend_only
call :require_backend || goto menu
cls
echo Starting backend API in a new window...
start "CuraSense API" /D "%ROOT%\backend" cmd /k "venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
timeout /t 2 >nul
echo.
echo   API:      http://localhost:8000
echo   Health:   http://localhost:8000/health
echo   API docs: http://localhost:8000/docs
echo.
pause
goto menu

:start_frontend_only
if not exist "%FRONTEND_DIR%\node_modules" (
    echo [ERROR] frontend\node_modules not found.
    echo         Run option 1 first to install frontend dependencies.
    pause
    goto menu
)
cls
echo Starting frontend in a new window...
start "CuraSense Frontend" /D "%FRONTEND_DIR%" cmd /k "npm run dev"
timeout /t 2 >nul
echo.
echo   Frontend: http://localhost:5173
echo.
pause
goto menu

:start_both
call :require_backend || goto menu
if not exist "%FRONTEND_DIR%\node_modules" (
    echo [ERROR] frontend\node_modules not found.
    echo         Run option 1 first to install frontend dependencies.
    pause
    goto menu
)
cls
echo Starting backend and frontend in separate windows...
start "CuraSense API" /D "%ROOT%\backend" cmd /k "venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
timeout /t 2 >nul
start "CuraSense Frontend" /D "%FRONTEND_DIR%" cmd /k "npm run dev"
timeout /t 2 >nul
echo.
echo   API:      http://localhost:8000
echo   Health:   http://localhost:8000/health
echo   API docs: http://localhost:8000/docs
echo   Frontend: http://localhost:5173
echo.
echo Close the two new windows to stop the servers.
pause
goto menu

rem ============================================================
rem  Checks
rem ============================================================
:checks
cls
call :require_backend || goto menu
call :load_env
echo [Checks] The backend API must already be running on port 8000.
echo.
echo --- verify_api.py -------------------------------------------
"%BACKEND_PY%" "%ROOT%\backend\checks\verify_api.py"
echo.
echo --- verify_auth.py ------------------------------------------
"%BACKEND_PY%" "%ROOT%\backend\checks\verify_auth.py"
echo.
echo --- verify_data_isolation.py --------------------------------
"%BACKEND_PY%" "%ROOT%\backend\checks\verify_data_isolation.py" --api http://localhost:8000
echo.
pause
goto menu

rem ============================================================
rem  Status
rem ============================================================
:status
cls
echo [Status] CuraSense local development
echo.
powershell -NoProfile -Command "try { $r = Invoke-RestMethod -Uri 'http://localhost:8000/health' -TimeoutSec 5; 'API health: ' + ($r | ConvertTo-Json -Compress) } catch { 'API health: not responding on http://localhost:8000' }"
echo.
echo   Frontend expected: http://localhost:5173
echo   API docs:          http://localhost:8000/docs
echo.
echo Ports currently listening:
netstat -ano | findstr /R /C:":8000 .*LISTENING" /C:":5173 .*LISTENING"
echo.
pause
goto menu

rem ============================================================
rem  Helpers
rem ============================================================
:check_prereqs
where py >nul 2>&1
if errorlevel 1 (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python was not found on PATH.
        echo         Install Python 3.10+ and try again.
        pause
        exit /b 1
    )
)
where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm was not found on PATH.
    echo         Install Node.js and try again.
    pause
    exit /b 1
)
exit /b 0

:require_backend
if exist "%BACKEND_PY%" exit /b 0
echo [ERROR] backend\venv not found.
echo         Run option 1 first to create the environment.
pause
exit /b 1

:load_env
if not exist "%ROOT%\backend\.env" exit /b 0
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ROOT%\backend\.env") do (
    if /i "%%A"=="DATABASE_URL" set "DATABASE_URL=%%B"
)
exit /b 0

:create_env
echo       Creating backend\.env ...
set "DB_URL="
set /p "DB_URL=      DATABASE_URL [postgresql://postgres:postgres@localhost:5432/curasense_db]: "
if not defined DB_URL set "DB_URL=postgresql://postgres:postgres@localhost:5432/curasense_db"
set "JWT_SECRET="
"%BACKEND_PY%" -c "import secrets; print(secrets.token_urlsafe(48))" > "%TEMP%\curasense_jwt.txt" 2>nul
if exist "%TEMP%\curasense_jwt.txt" set /p "JWT_SECRET=" < "%TEMP%\curasense_jwt.txt"
del "%TEMP%\curasense_jwt.txt" >nul 2>&1
if not defined JWT_SECRET set "JWT_SECRET=change-me-to-a-long-random-string"
powershell -NoProfile -Command "$lines = @('DATABASE_URL=' + $env:DB_URL, 'MODEL_STORAGE_PATH=ML/artifacts/models', 'MODEL_VERSION=latest', 'JWT_SECRET=' + $env:JWT_SECRET, 'ACCESS_TOKEN_MINUTES=480'); Set-Content -LiteralPath (Join-Path $env:ROOT 'backend\.env') -Value $lines -Encoding ASCII"
if errorlevel 1 (
    echo [ERROR] Could not write backend\.env.
    echo         Create it manually with the variables listed in README.md.
) else (
    echo       Created backend\.env. Edit it if your database details differ.
)
exit /b 0

:finish
echo.
echo Goodbye.
endlocal
exit /b 0
