@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "ROOT=%SCRIPT_DIR%.."
set "ENV_FILE=%ROOT%\.env"

if exist "%ENV_FILE%" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
    if not "%%A"=="" set "%%A=%%B"
  )
) else (
  echo [FAIL] .env not found.
  echo Copy .env.example to .env, then fill BILIBILI_DB_PASSWORD.
  exit /b 1
)

if not defined BILIBILI_DB_HOST set "BILIBILI_DB_HOST=127.0.0.1"
if not defined BILIBILI_DB_PORT set "BILIBILI_DB_PORT=3306"
if not defined BILIBILI_DB_USER set "BILIBILI_DB_USER=root"
if not defined BILIBILI_DB_NAME set "BILIBILI_DB_NAME=bilibili_dbms"

if "%BILIBILI_DB_NAME%" NEQ "bilibili_dbms" (
  echo [FAIL] schema.sql currently expects BILIBILI_DB_NAME=bilibili_dbms.
  exit /b 1
)

if not defined BILIBILI_DB_PASSWORD (
  echo [FAIL] Please set BILIBILI_DB_PASSWORD in .env.
  exit /b 1
)

if "%BILIBILI_DB_PASSWORD%"=="your_mysql_password_here" (
  echo [FAIL] Please edit .env and set BILIBILI_DB_PASSWORD.
  exit /b 1
)

call :find_python
call :find_mysql

if not defined PYTHON_EXE (
  echo [FAIL] Python not found. Install Python 3.10 or 3.11 and tick "Add python.exe to PATH".
  exit /b 1
)

if not defined MYSQL_BIN (
  echo [FAIL] mysql.exe not found. Install MySQL Server or add MySQL bin folder to PATH.
  exit /b 1
)

call "%SCRIPT_DIR%windows_start_mysql.bat"
if errorlevel 1 exit /b 1

echo == Setting up MySQL database ==
echo Database: %BILIBILI_DB_NAME%
echo.
echo This will DROP and recreate database "%BILIBILI_DB_NAME%".
set /p CONFIRM=Continue? Type YES: 
if not "%CONFIRM%"=="YES" (
  echo Cancelled.
  exit /b 0
)

echo [1/3] Creating schema...
"%MYSQL_BIN%" --host="%BILIBILI_DB_HOST%" --port="%BILIBILI_DB_PORT%" --user="%BILIBILI_DB_USER%" --password="%BILIBILI_DB_PASSWORD%" < "%ROOT%\08_dbms\sql\schema.sql"
if errorlevel 1 exit /b 1

echo [2/3] Generating local CSV import SQL...
"%PYTHON_EXE%" "%ROOT%\scripts\generate_load_sql.py"
if errorlevel 1 exit /b 1

echo [3/3] Importing CSV files...
"%MYSQL_BIN%" --local-infile=1 --host="%BILIBILI_DB_HOST%" --port="%BILIBILI_DB_PORT%" --user="%BILIBILI_DB_USER%" --password="%BILIBILI_DB_PASSWORD%" "%BILIBILI_DB_NAME%" < "%ROOT%\08_dbms\sql\load_csv_auto.sql"
if errorlevel 1 exit /b 1

echo.
echo [OK] Database imported. Row counts:
"%MYSQL_BIN%" --host="%BILIBILI_DB_HOST%" --port="%BILIBILI_DB_PORT%" --user="%BILIBILI_DB_USER%" --password="%BILIBILI_DB_PASSWORD%" "%BILIBILI_DB_NAME%" < "%ROOT%\08_dbms\sql\verify_counts.sql"

echo.
echo Next: double-click run_scripts\windows_run_web.bat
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
