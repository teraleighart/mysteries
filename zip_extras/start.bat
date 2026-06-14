@echo off
REM ============================================================
REM  AI Receptionist — Start Script (Windows)
REM  Double-click this file to start.
REM ============================================================

cd /d "%~dp0"
echo.
echo =====================================
echo    AI Receptionist ^— Starting Up
echo =====================================
echo.

REM Check Python
where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Python is not installed.
    echo.
    echo Download it from:  https://python.org/downloads
    echo ^(check "Add Python to PATH" during install^)
    echo.
    pause
    exit /b 1
)

REM First-time setup
if not exist ".venv" (
    echo First-time setup ^— installing packages ^(about 60 seconds^)...
    echo.
    python -m venv .venv
    call .venv\Scripts\activate.bat
    pip install --quiet --upgrade pip
    pip install --quiet -r requirements.txt
    echo.
    echo All packages installed.
) else (
    call .venv\Scripts\activate.bat
)

echo.
echo Receptionist is starting...
echo.
echo -----------------------------------------------
echo  NEXT: Open a new Command Prompt window and run:
echo.
echo    ssh -R 80:localhost:5000 nokey@localhost.run
echo.
echo  Copy the https://... URL it shows you.
echo  Paste it into Twilio ^> your phone ^> Voice webhook:
echo    Incoming calls:   https://YOUR-URL/call   ^(POST^)
echo    Status callback:  https://YOUR-URL/status ^(POST^)
echo -----------------------------------------------
echo.
echo  View your leads:  http://localhost:5000/leads
echo  Press Ctrl+C to stop.
echo -----------------------------------------------
echo.

python app.py
pause
