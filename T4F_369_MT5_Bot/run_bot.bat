@echo off
title T4F x 369 MT5 Bot
echo.
echo ============================================
echo   T4F x 369 MT5 Bot - Signal Mode
echo ============================================
echo.

:: Check .env exists
if not exist ".env" (
    echo [ERROR] .env file not found.
    echo Please run setup.bat first.
    pause
    exit /b 1
)

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Run setup.bat first.
    pause
    exit /b 1
)

echo [*] Starting bot in signal-only mode...
echo [*] Press Ctrl+C to stop.
echo.

python main.py --mode signal_only

echo.
echo Bot stopped.
pause
