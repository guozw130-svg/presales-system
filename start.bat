@echo off
title PreSales System

cd /d "%~dp0"

echo ============================================
echo   Presales System - Starting...
echo ============================================
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found!
    echo Please install Python 3.9+ from https://www.python.org
    echo.
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('python --version 2^>^&1') do set PY_VER=%%i
echo [OK] %PY_VER% detected

:: Create dirs
if not exist "uploads" mkdir uploads
if not exist "instance" mkdir instance

:: Copy .env if missing
if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul
        echo [INFO] .env created from .env.example
        echo [INFO] Please edit .env and set SECRET_KEY and FERNET_KEY
        echo.
    )
)

:: Check requirements
echo [..] Checking dependencies...
pip show flask >nul 2>&1
if %errorlevel% neq 0 (
    echo [..] Installing dependencies...
    pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] pip install failed!
        pause
        exit /b 1
    )
)
echo [OK] Dependencies ready

:: Check app.py
if not exist "app.py" (
    echo [ERROR] app.py not found!
    echo Make sure start.bat is in the presales_system folder.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   http://localhost:5000
echo   Username: admin  Password: admin123
echo   Press Ctrl+C to stop
echo ============================================
echo.

:: Open browser after 2 seconds
start /b cmd /c "timeout /t 2 >nul && start http://localhost:5000"

python app.py

echo.
echo Server stopped.
pause
