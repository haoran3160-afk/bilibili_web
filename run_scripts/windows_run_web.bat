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
  echo [WARN] .env not found. Using environment variables/defaults.
  echo For teammates: copy .env.example to .env and fill BILIBILI_DB_PASSWORD.
)

call :find_python
if not defined PYTHON_EXE (
  echo [FAIL] Python not found. Install Python 3.10 or 3.11 and tick "Add python.exe to PATH".
  exit /b 1
)

call "%SCRIPT_DIR%windows_start_mysql.bat"
if errorlevel 1 exit /b 1

if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo [INFO] Creating Python virtual environment...
  "%PYTHON_EXE%" -m venv "%ROOT%\.venv"
  if errorlevel 1 exit /b 1
)
set "PYTHON_EXE=%ROOT%\.venv\Scripts\python.exe"

"%PYTHON_EXE%" -c "import flask, flask_cors, pymysql, cryptography" >nul 2>nul
if errorlevel 1 (
  echo [INFO] Installing Python dependencies...
  "%PYTHON_EXE%" -m pip install -r "%ROOT%\requirements-web.txt"
  if errorlevel 1 exit /b 1
)

echo == Starting BiliAnalytics web app ==
echo URL: http://127.0.0.1:5001
cd /d "%ROOT%\10_web_app"
"%PYTHON_EXE%" app.py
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
