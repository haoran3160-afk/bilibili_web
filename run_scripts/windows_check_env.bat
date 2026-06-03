@echo off
setlocal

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
if not defined BILIBILI_DB_NAME set "BILIBILI_DB_NAME=bilibili_dbms"

call :find_python
call :find_mysql

echo == BiliAnalytics environment check ==
echo Project root : %ROOT%

if not defined PYTHON_EXE (
  echo [FAIL] Python not found. Install Python 3.10 or 3.11 and tick "Add python.exe to PATH".
  exit /b 1
)
"%PYTHON_EXE%" --version

if not defined MYSQL_BIN (
  echo [FAIL] mysql.exe not found. Install MySQL Server or add MySQL bin folder to PATH.
  exit /b 1
)
"%MYSQL_BIN%" --version

if not exist "%ENV_FILE%" (
  echo [WARN] .env not found. Copy .env.example to .env and fill BILIBILI_DB_PASSWORD.
) else (
  echo [OK] .env      : found
)

echo Database target: %BILIBILI_DB_USER%@%BILIBILI_DB_HOST%:%BILIBILI_DB_PORT%/%BILIBILI_DB_NAME%
exit /b 0

:find_python
if exist "%ROOT%\.venv\Scripts\python.exe" set "PYTHON_EXE=%ROOT%\.venv\Scripts\python.exe"
if not defined PYTHON_EXE (
  for /f "delims=" %%P in ('py -3.11 -c "import sys; print(sys.executable)" 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
)
if not defined PYTHON_EXE (
  for /f "delims=" %%P in ('py -3.10 -c "import sys; print(sys.executable)" 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
)
if not defined PYTHON_EXE (
  for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
)
if not defined PYTHON_EXE (
  for /f "delims=" %%P in ('where python 2^>nul') do if not defined PYTHON_EXE echo %%P | findstr /I /V "\\WindowsApps\\" >nul && set "PYTHON_EXE=%%P"
)
exit /b 0

:find_mysql
if defined MYSQL_BIN if exist "%MYSQL_BIN%" exit /b 0
for /f "delims=" %%M in ('where mysql 2^>nul') do if not defined MYSQL_BIN set "MYSQL_BIN=%%M"
if not defined MYSQL_BIN if exist "C:\Program Files\MySQL\MySQL Server 9.7\bin\mysql.exe" set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 9.7\bin\mysql.exe"
if not defined MYSQL_BIN if exist "C:\Program Files\MySQL\MySQL Server 9.0\bin\mysql.exe" set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 9.0\bin\mysql.exe"
if not defined MYSQL_BIN if exist "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe"
if not defined MYSQL_BIN if exist "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"
exit /b 0
