@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title CuraSense - Automatic Local Setup
cd /d "%~dp0"
set "ROOT=%CD%"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "BACKEND_DIR=%ROOT%\backend"
set "BACKEND_PY=%BACKEND_DIR%\venv\Scripts\python.exe"
set "FRONTEND_DIR=%ROOT%\frontend"
set "PG_PORT=5432"

rem ------------------------------------------------------------
rem  Internal: elevated helper, used to install missing tools.
rem ------------------------------------------------------------
if /i "%~1"=="ensure-deps" (
    call :detect_tools
    call :install_missing_tools
    exit /b 0
)

rem ------------------------------------------------------------
rem  Internal: check-only mode, no changes made.
rem ------------------------------------------------------------
if /i "%~1"=="check" (
    call :detect_tools
    call :report_checks
    exit /b 0
)

if /i "%~1"=="stop" (
    call :stop_servers
    exit /b 0
)

echo ============================================================
echo    CuraSense - Automatic Local Setup
echo    Repo: %ROOT%
echo ============================================================
echo.

call :detect_tools
call :report_checks

set "NEED_INSTALL="
if not defined PY_EXE set "NEED_INSTALL=1"
if not defined NODE_EXE set "NEED_INSTALL=1"
if not defined PG_BIN if not defined PG_SERVICE set "NEED_INSTALL=1"

if defined NEED_INSTALL (
    echo.
    echo The following are missing and will be installed:
    if not defined PY_EXE echo    - Python 3.12
    if not defined NODE_EXE echo    - Node.js LTS
    if not defined PG_BIN if not defined PG_SERVICE echo    - PostgreSQL 18
    echo.
    call :ensure_dependencies
    call :refresh_path
    call :detect_tools
)

if not defined PY_EXE (
    echo.
    echo [ERROR] Python is still not available. Install Python 3.10+ from
    echo         https://www.python.org/downloads/ and run this file again.
    pause
    exit /b 1
)
if not defined NODE_EXE (
    echo.
    echo [ERROR] Node.js is still not available. Install Node.js LTS from
    echo         https://nodejs.org/ and run this file again.
    pause
    exit /b 1
)
if not defined PG_BIN if not defined PG_SERVICE (
    echo.
    echo [ERROR] PostgreSQL is still not available. Install PostgreSQL 18 from
    echo         https://www.postgresql.org/download/windows/ and run again.
    pause
    exit /b 1
)

call :ensure_postgres_running
call :setup_backend || (pause & exit /b 1)
call :setup_frontend || (pause & exit /b 1)
call :setup_env
call :migrate
call :launch
exit /b 0

rem ============================================================
rem  Tool detection
rem ============================================================
:detect_tools
set "PY_EXE="
set "PY_VERSION="
set "NODE_EXE="
set "PG_BIN="
set "PG_SERVICE="
call :detect_python
call :detect_node
call :detect_postgres
exit /b 0

:detect_python
rem Python 3.12 is the supported interpreter: the pinned requirements ship
rem cp312 wheels and 3.15 is too new for them.  Detection avoids `py -c`
rem inside for/f (its nested quotes break cmd) and checks fixed install
rem locations first, so a 3.15 on PATH cannot win.
set "PY_EXE="
set "PY_VERSION="
set "PY_MM="
if defined CURASENSE_PYTHON if exist "%CURASENSE_PYTHON%" set "PY_EXE=%CURASENSE_PYTHON%"
if not defined PY_EXE if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY_EXE if exist "%ProgramFiles%\Python312\python.exe" set "PY_EXE=%ProgramFiles%\Python312\python.exe"
if not defined PY_EXE if exist "%ProgramFiles(x86)%\Python312\python.exe" set "PY_EXE=%ProgramFiles(x86)%\Python312\python.exe"
if not defined PY_EXE if exist "C:\Python312\python.exe" set "PY_EXE=C:\Python312\python.exe"
if not defined PY_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        if not defined PY_EXE (
            "%%P" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
            if not errorlevel 1 set "PY_EXE=%%P"
        )
    )
)
if not defined PY_EXE (
    for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
        if not defined PY_EXE if exist "%%D\python.exe" (
            "%%D\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
            if not errorlevel 1 set "PY_EXE=%%D\python.exe"
        )
    )
)
if not defined PY_EXE (
    for /d %%D in ("C:\Python3*") do (
        if not defined PY_EXE if exist "%%D\python.exe" (
            "%%D\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
            if not errorlevel 1 set "PY_EXE=%%D\python.exe"
        )
    )
)
if defined PY_EXE (
    for /f "tokens=2" %%V in ('"%PY_EXE%" --version 2^>^&1') do set "PY_VERSION=%%V"
    for /f "tokens=1,2 delims=." %%A in ("!PY_VERSION!") do set "PY_MM=%%A.%%B"
)
exit /b 0

:detect_node
for /f "delims=" %%N in ('where node 2^>nul') do (
    if not defined NODE_EXE set "NODE_EXE=%%N"
)
if not defined NODE_EXE if exist "%ProgramFiles%\nodejs\node.exe" set "NODE_EXE=%ProgramFiles%\nodejs\node.exe"
if not defined NODE_EXE if exist "%ProgramFiles(x86)%\nodejs\node.exe" set "NODE_EXE=%ProgramFiles(x86)%\nodejs\node.exe"
exit /b 0

:detect_postgres
for /f "delims=" %%P in ('where psql 2^>nul') do (
    if not defined PG_BIN set "PG_BIN=%%~dpP"
)
if not defined PG_BIN (
    for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "Get-ChildItem -LiteralPath '%ProgramFiles%\PostgreSQL' -Directory -ErrorAction SilentlyContinue | Sort-Object { [int]($_.Name -replace '[^0-9]','') } -Descending | Select-Object -First 1 -ExpandProperty Name"`) do (
        if exist "%ProgramFiles%\PostgreSQL\%%D\bin\psql.exe" set "PG_BIN=%ProgramFiles%\PostgreSQL\%%D\bin\"
    )
)
for /f "delims=" %%S in ('powershell -NoProfile -Command "Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Name"') do (
    set "PG_SERVICE=%%S"
)
exit /b 0

:report_checks
echo Checks:
if defined PY_EXE (
    echo    [OK]   Python !PY_VERSION!
    if not "!PY_MM!"=="3.12" echo    [WARN] Python 3.12 is recommended; !PY_VERSION! may lack matching cp312 wheels
) else (
    echo    [MISS] Python 3.12
)
if defined NODE_EXE (
    for /f "usebackq delims=" %%V in (`"%NODE_EXE%" --version 2^>^&1`) do echo    [OK]   Node %%V
) else (
    echo    [MISS] Node.js
)
if defined PG_BIN (
    echo    [OK]   PostgreSQL client: %PG_BIN%
) else (
    if defined PG_SERVICE (
        echo    [OK]   PostgreSQL service: %PG_SERVICE%
    ) else (
        echo    [MISS] PostgreSQL
    )
)
if exist "%ROOT%\backend\.env" (
    echo    [OK]   backend\.env
) else (
    echo    [INFO] backend\.env will be created
)
if exist "%BACKEND_PY%" (
    set "VENV_VERSION="
    set "VENV_MM="
    for /f "tokens=2" %%V in ('"%BACKEND_PY%" --version 2^>^&1') do set "VENV_VERSION=%%V"
    for /f "tokens=1,2 delims=." %%A in ("!VENV_VERSION!") do set "VENV_MM=%%A.%%B"
    if /i "!VENV_MM!"=="!PY_MM!" (
        echo    [OK]   backend\venv -- Python !VENV_VERSION!
    ) else (
        echo    [WARN] backend\venv has Python !VENV_VERSION!; it will be rebuilt with !PY_VERSION!
    )
) else (
    echo    [INFO] backend\venv will be created
)
if exist "%FRONTEND_DIR%\node_modules" (
    echo    [OK]   frontend\node_modules
) else (
    echo    [INFO] frontend dependencies will be installed
)
echo.
exit /b 0

rem ============================================================
rem  Installation (elevated when required)
rem ============================================================
:ensure_dependencies
net session >nul 2>&1
if errorlevel 1 (
    echo Administrator rights are required to install missing tools.
    echo A Windows UAC prompt will appear. Approve it to continue.
    start "" /wait powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -ArgumentList 'ensure-deps' -Verb RunAs -Wait"
    exit /b 0
)
call :install_missing_tools
exit /b 0

:install_missing_tools
call :install_python
call :install_node
call :install_postgresql
call :refresh_path
exit /b 0

:install_python
if defined PY_EXE exit /b 0
echo Installing Python 3.12 ...
where winget >nul 2>&1
if errorlevel 1 (
    echo [ERROR] winget is not available; install Python manually.
    exit /b 0
)
winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements
call :refresh_path
call :detect_python
exit /b 0

:install_node
if defined NODE_EXE exit /b 0
echo Installing Node.js LTS ...
where winget >nul 2>&1
if errorlevel 1 (
    echo [ERROR] winget is not available; install Node.js manually.
    exit /b 0
)
winget install --id OpenJS.NodeJS.LTS -e --silent --accept-package-agreements --accept-source-agreements
call :refresh_path
call :detect_node
exit /b 0

:install_postgresql
if defined PG_BIN exit /b 0
if defined PG_SERVICE exit /b 0
echo Installing PostgreSQL 18 ...
where choco >nul 2>&1
if not errorlevel 1 (
    choco install postgresql18 -y --no-progress --params "/Password:postgres /Port:5432"
    call :refresh_path
    call :detect_postgres
    if defined PG_BIN exit /b 0
)
echo Falling back to the official PostgreSQL installer ...
powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://get.enterprisedb.com/postgresql/postgresql-18.7-3-windows-x64.exe' -OutFile '%TEMP%\curasense_pg_setup.exe'"
if exist "%TEMP%\curasense_pg_setup.exe" (
    "%TEMP%\curasense_pg_setup.exe" --mode unattended --unattendedmodeui none --superpassword postgres --serverport 5432 --enable-components server,commandlinetools
    del "%TEMP%\curasense_pg_setup.exe" >nul 2>&1
    call :refresh_path
    call :detect_postgres
)
exit /b 0

:refresh_path
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"`) do set "PATH=%%P"
exit /b 0

rem ============================================================
rem  PostgreSQL service / database
rem ============================================================
:ensure_postgres_running
if not defined PG_SERVICE exit /b 0
sc query "%PG_SERVICE%" 2>nul | find "RUNNING" >nul
if not errorlevel 1 exit /b 0
echo Starting PostgreSQL service %PG_SERVICE% ...
net start "%PG_SERVICE%" >nul 2>&1
if errorlevel 1 powershell -NoProfile -Command "Start-Service -Name '%PG_SERVICE%'" >nul 2>&1
powershell -NoProfile -Command "1..10 | ForEach-Object { try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', %PG_PORT%); $c.Close(); exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1" >nul 2>&1
if errorlevel 1 (
    echo [WARN] PostgreSQL is not accepting connections on port %PG_PORT%.
    echo        Run this file as administrator so the service can be started.
)
exit /b 0

rem ============================================================
rem  Backend environment and dependencies
rem ============================================================
:setup_backend
echo.
if exist "%BACKEND_PY%" (
    set "VENV_VERSION="
    set "VENV_MM="
    for /f "tokens=2" %%V in ('"%BACKEND_PY%" --version 2^>^&1') do set "VENV_VERSION=%%V"
    for /f "tokens=1,2 delims=." %%A in ("!VENV_VERSION!") do set "VENV_MM=%%A.%%B"
    if /i not "!VENV_MM!"=="!PY_MM!" (
        set "BLOCK_PID="
        for /f "delims=" %%P in ('powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess"') do set "BLOCK_PID=%%P"
        if defined BLOCK_PID (
            echo [ERROR] backend\venv must be rebuilt for Python !PY_VERSION!,
            echo         but port 8000 is in use by PID !BLOCK_PID!.
            echo         Stop it first, then run this file again:
            echo             curaSense.bat stop
            exit /b 1
        )
        echo [WARN] backend\venv was built with Python !VENV_VERSION!.
        echo        Rebuilding it with Python !PY_VERSION! ...
        attrib -R -S -H "%BACKEND_DIR%\venv\*" /S /D >nul 2>&1
        rmdir /s /q "%BACKEND_DIR%\venv"
        if exist "%BACKEND_PY%" (
            echo [ERROR] Windows still has files open inside backend\venv.
            echo         Close any terminal, editor or antivirus scan using it,
            echo         then run this file again.
            exit /b 1
        )
    )
)
if not exist "%BACKEND_PY%" (
    echo Creating backend\venv with Python !PY_VERSION! ...
    "%PY_EXE%" -m venv "%BACKEND_DIR%\venv"
    if errorlevel 1 (
        echo [ERROR] Could not create backend\venv.
        exit /b 1
    )
)
"%BACKEND_PY%" -c "import fastapi, uvicorn, psycopg2" >nul 2>&1
if errorlevel 1 (
    echo Installing backend dependencies ...
    rem Do not upgrade pip here: a partially-written pip breaks the venv and the
    rem bundled pip already installs these pinned wheels correctly.
    "%BACKEND_PY%" -m pip install --disable-pip-version-check -r "%BACKEND_DIR%\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Backend dependency installation failed.
        echo         If pip itself is broken, delete backend\venv and run again.
        exit /b 1
    )
)

echo Checking that the backend application imports ...
pushd "%BACKEND_DIR%"
"%BACKEND_PY%" -c "import app.main" >nul 2>&1
set "IMPORT_RESULT=!ERRORLEVEL!"
popd
if not "%IMPORT_RESULT%"=="0" (
    echo [ERROR] The backend failed to start: it cannot import app.main.
    echo         Error details:
    pushd "%BACKEND_DIR%"
    "%BACKEND_PY%" -c "import app.main"
    popd
    echo.
    echo         Fix the error above, then run this file again.
    exit /b 1
)
exit /b 0

:setup_frontend
echo.
if exist "%FRONTEND_DIR%\node_modules" exit /b 0
echo Installing frontend dependencies ...
pushd "%FRONTEND_DIR%"
call npm install
set "NPM_RESULT=!ERRORLEVEL!"
popd
if not "%NPM_RESULT%"=="0" (
    echo [ERROR] npm install failed.
    exit /b 1
)
exit /b 0

:setup_env
if exist "%BACKEND_DIR%\.env" exit /b 0
echo.
echo Creating backend\.env with development defaults ...
set "JWT_SECRET="
"%BACKEND_PY%" -c "import secrets; print(secrets.token_urlsafe(48))" > "%TEMP%\curasense_jwt.txt" 2>nul
if exist "%TEMP%\curasense_jwt.txt" set /p "JWT_SECRET=" < "%TEMP%\curasense_jwt.txt"
del "%TEMP%\curasense_jwt.txt" >nul 2>&1
if not defined JWT_SECRET set "JWT_SECRET=change-me-to-a-long-random-string"
powershell -NoProfile -Command "$lines = @('DATABASE_URL=postgresql://postgres:postgres@localhost:5432/curasense_db', 'MODEL_STORAGE_PATH=ML/artifacts/models', 'MODEL_VERSION=latest', 'JWT_SECRET=' + $env:JWT_SECRET, 'ACCESS_TOKEN_MINUTES=480'); Set-Content -LiteralPath (Join-Path $env:ROOT 'backend\.env') -Value $lines -Encoding ASCII"
if errorlevel 1 (
    echo [ERROR] Could not write backend\.env.
    exit /b 1
)
echo Created backend\.env. Edit it if your PostgreSQL password is not "postgres".
exit /b 0

rem ============================================================
rem  Database migrations
rem ============================================================
:migrate
echo.
echo Applying database migrations ...
"%BACKEND_PY%" "%BACKEND_DIR%\db\migrate.py"
if errorlevel 1 (
    echo.
    echo [WARN] Migration failed. Check that:
    echo        - PostgreSQL is running on port %PG_PORT%;
    echo        - DATABASE_URL in backend\.env matches your password.
    echo        The app will still start so you can inspect the error.
)
exit /b 0

rem ============================================================
rem  Launch
rem ============================================================
:launch
echo.
set "RUN_DIR=%TEMP%\CuraSense"
if not exist "%RUN_DIR%" mkdir "%RUN_DIR%"

call :port_open 8000
if "!PORT_OPEN!"=="1" (
    echo Backend is already listening on port 8000 - reusing it.
) else (
    echo Starting backend  ^(log: %RUN_DIR%\api.log^)
    rem backend/app/main.py reads ALLOWED_ORIGINS when it is imported, which is
    rem before backend\.env is loaded. Pass the local dev origins in the
    rem environment so a Vite port shift (5174, 5175 ...) cannot cause CORS 400s.
    set "ALLOWED_ORIGINS=http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:5176,http://127.0.0.1:5173,http://127.0.0.1:5174,http://127.0.0.1:5175,http://127.0.0.1:5176"
    start "" /b /d "%BACKEND_DIR%" cmd /c "venv\Scripts\python.exe -m uvicorn app.main:app --port 8000" > "%RUN_DIR%\api.log" 2>&1
)
call :port_open 5173
if "!PORT_OPEN!"=="1" (
    echo Frontend is already listening on port 5173 - reusing it.
) else (
    echo Starting frontend ^(log: %RUN_DIR%\web.log^)
    start "" /b /d "%FRONTEND_DIR%" cmd /c "npm run dev" > "%RUN_DIR%\web.log" 2>&1
)

echo.
echo Waiting for the backend to answer ...
call :wait_url "http://127.0.0.1:8000/health" 60 "%BACKEND_PY%"
if errorlevel 1 (
    echo.
    echo [ERROR] Backend did not answer on http://localhost:8000/health
    echo         Last lines of %RUN_DIR%\api.log:
    powershell -NoProfile -Command "Get-Content -LiteralPath '%RUN_DIR%\api.log' -Tail 25 -ErrorAction SilentlyContinue"
    call :stop_servers
    pause
    exit /b 1
)
echo [OK] Backend is running.

echo Waiting for the frontend to answer ...
call :wait_url "http://localhost:5173" 60 "%BACKEND_PY%"
if errorlevel 1 (
    echo [WARN] Frontend did not answer. Last lines of %RUN_DIR%\web.log:
    powershell -NoProfile -Command "Get-Content -LiteralPath '%RUN_DIR%\web.log' -Tail 25 -ErrorAction SilentlyContinue"
) else (
    echo [OK] Frontend is running.
    start "" "http://localhost:5173"
)

echo.
echo   Frontend: http://localhost:5173
echo   API:      http://localhost:8000
echo   Health:   http://localhost:8000/health
echo   Docs:     http://localhost:8000/docs
echo.
echo The app runs inside this window.
echo Press any key, or close this window, to stop it.
pause >nul
call :stop_servers
exit /b 0

rem ============================================================
rem  Launch helpers
rem ============================================================
:stop_servers
echo.
echo Stopping CuraSense servers ...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }" >nul 2>&1
exit /b 0
:port_open
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort %~1 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >nul 2>&1
if errorlevel 1 (
    set "PORT_OPEN=0"
) else (
    set "PORT_OPEN=1"
)
exit /b 0

:wait_url
rem  %~1 = URL, %~2 = attempts, %~3 = python executable.
rem  Python is used because Windows PowerShell 5.1 can hang on localhost HTTP.
for /l %%I in (1,1,%~2) do (
    "%~3" -c "import sys, urllib.request; o = urllib.request.build_opener(urllib.request.ProxyHandler({})); sys.exit(0 if o.open('%~1', timeout=2).status < 500 else 1)" >nul 2>&1
    if not errorlevel 1 exit /b 0
    ping -n 2 127.0.0.1 >nul
)
exit /b 1
