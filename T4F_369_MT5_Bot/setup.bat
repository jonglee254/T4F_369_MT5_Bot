@echo off
title T4F x 369 Bot - Setup
echo.
echo ============================================
echo   T4F x 369 MT5 Bot - Auto Setup
echo ============================================
echo.

:: Check Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo.
    echo Please install Python 3.11 or 3.12 from:
    echo   https://www.python.org/downloads/
    echo.
    echo IMPORTANT: Tick "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)

echo [OK] Python found:
python --version
echo.

:: Install dependencies
echo [*] Installing required packages...
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo [ERROR] Package installation failed.
    echo Check your internet connection and try again.
    pause
    exit /b 1
)

echo.
echo [OK] All packages installed successfully.
echo.

:: Create .env from example if it doesn't exist
if not exist ".env" (
    echo [*] Creating .env file from template...
    copy ".env.example" ".env" >nul
    echo [OK] .env created.
    echo.
    echo ============================================
    echo   NEXT STEP: Open .env and fill in your
    echo   MT5 login, password, and server details.
    echo ============================================
) else (
    echo [OK] .env already exists - keeping your settings.
)

echo.
echo [*] Running self-tests to verify installation...
python -m pytest tests/ -v --tb=short

echo.
echo ============================================
echo   Setup complete!
echo.
echo   To run the bot:
echo     run_bot.bat
echo   Or manually:
echo     python main.py --mode signal_only
echo ============================================
echo.
pause
