@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "ROOT=%SCRIPT_DIR%.."
set "MYSQLD_BIN=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe"
set "DATA_DIR=%ROOT%\.mysql_data"
set "RUNTIME_DIR=%ROOT%\.mysql_runtime"
set "LOG_FILE=%RUNTIME_DIR%\mysql.log"
set "PID_FILE=%RUNTIME_DIR%\mysql.pid"

if not exist "%MYSQLD_BIN%" (
  echo [FAIL] mysqld.exe not found at "%MYSQLD_BIN%".
  exit /b 1
)

if not exist "%DATA_DIR%\mysql" (
  echo [FAIL] MySQL data directory is not initialized: "%DATA_DIR%"
  echo Run the initialization step again before starting MySQL.
  exit /b 1
)

if not exist "%RUNTIME_DIR%" mkdir "%RUNTIME_DIR%"

netstat -ano | findstr /R /C:":3306 .*LISTENING" >nul 2>nul
if not errorlevel 1 (
  echo [OK] A MySQL-compatible server is already listening on port 3306.
  exit /b 0
)

echo [INFO] Starting project-local MySQL on 127.0.0.1:3306 ...
start "database_proj_mysql" /min "%MYSQLD_BIN%" --defaults-file="%ROOT%\my.ini"

for /L %%I in (1,1,30) do (
  ping 127.0.0.1 -n 2 >nul
  netstat -ano | findstr /R /C:":3306 .*LISTENING" >nul 2>nul
  if not errorlevel 1 (
    echo [OK] MySQL is listening on port 3306.
    exit /b 0
  )
)

echo [FAIL] MySQL did not start within 30 seconds. Check "%LOG_FILE%".
exit /b 1
