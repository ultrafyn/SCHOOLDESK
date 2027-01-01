@echo off
setlocal
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
set "SETUP_ENV=0"
if not exist "%PYTHON%" set "SETUP_ENV=1"
if "%SETUP_ENV%"=="0" (
    "%PYTHON%" -c "import sys, importlib.metadata as m; assert sys.version_info >= (3, 10); [m.version(name) for name in ('Django', 'openpyxl', 'Pillow', 'weasyprint')]" >nul 2>nul
    if errorlevel 1 set "SETUP_ENV=1"
)
if "%SETUP_ENV%"=="0" goto environment_ready

where py >nul 2>nul
if errorlevel 1 goto check_python_command
py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 goto check_python_command
set "BASE_PYTHON=py -3"
goto create_environment

:check_python_command
where python >nul 2>nul
if errorlevel 1 goto no_python
python -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 goto no_python
set "BASE_PYTHON=python"

:create_environment
echo Preparing the SchoolDesk Python environment...
%BASE_PYTHON% -m venv --clear "%~dp0.venv"
if errorlevel 1 (
    echo Could not create the Python environment. Check the Python installation above.
    pause
    exit /b 1
)

echo Installing SchoolDesk dependencies...
"%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo Dependency installation failed. Check your internet connection and try again.
    pause
    exit /b 1
)
set "PYTHON=%~dp0.venv\Scripts\python.exe"
goto environment_ready

:no_python
echo Python 3.10 or newer was not found.
echo Install Python from https://www.python.org/downloads/ and enable the Python launcher or PATH option.
pause
exit /b 1

:environment_ready
echo Applying database migrations...
"%PYTHON%" manage.py migrate
if errorlevel 1 (
    echo Migration failed. Check the error above.
    pause
    exit /b 1
)

echo.
echo Starting SchoolDesk at http://127.0.0.1:8000/
start "" powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000/'"
echo Press Ctrl+C to stop the server.
"%PYTHON%" manage.py runserver 127.0.0.1:8000
