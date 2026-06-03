@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "ROOT=%SCRIPT_DIR%.."
set "ENV_FILE=%ROOT%\.env"

if exist "%ENV_FILE%" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
    if not "%%A"=="" set "%%A=%%B"
  )
)

if not defined BILIBILI_DB_HOST set "BILIBILI_DB_HOST=127.0.0.1"
if not defined BILIBILI_DB_PORT set "BILIBILI_DB_PORT=3306"
if not defined BILIBILI_DB_USER set "BILIBILI_DB_USER=root"

set "MYSQLADMIN_BIN=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqladmin.exe"
if not exist "%MYSQLADMIN_BIN%" (
  echo [FAIL] mysqladmin.exe not found.
  exit /b 1
)

if not defined BILIBILI_DB_PASSWORD (
  echo [FAIL] BILIBILI_DB_PASSWORD is not set in .env.
  exit /b 1
)

"%MYSQLADMIN_BIN%" --host="%BILIBILI_DB_HOST%" --port="%BILIBILI_DB_PORT%" --user="%BILIBILI_DB_USER%" --password="%BILIBILI_DB_PASSWORD%" shutdown
if errorlevel 1 exit /b 1

echo [OK] MySQL stopped.
