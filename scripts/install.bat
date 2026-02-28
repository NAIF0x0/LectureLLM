@echo off
setlocal EnableDelayedExpansion
title Lecture LLM — Installer

echo.
echo  ========================================
echo   Lecture LLM — One-Click Installer
echo  ========================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Download from https://python.org/downloads/
    echo         Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] Python %PYVER% found

:: Check pip
pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip not found. Run: python -m ensurepip --upgrade
    pause
    exit /b 1
)

:: Create virtual environment
if not exist ".venv" (
    echo.
    echo [1/3] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo [OK] Virtual environment created.
) else (
    echo [OK] Virtual environment already exists.
)

:: Activate and install
echo.
echo [2/3] Installing dependencies (this may take a few minutes)...
call .venv\Scripts\activate.bat
pip install -e . --quiet --no-warn-script-location
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies. Check your internet connection.
    pause
    exit /b 1
)
echo [OK] Dependencies installed.

:: Check FFmpeg
echo.
echo [3/3] Checking FFmpeg...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo [WARNING] FFmpeg not found on PATH.
    echo           Install it with: winget install --id Gyan.FFmpeg -e
    echo           Or download from: https://ffmpeg.org/download.html
) else (
    echo [OK] FFmpeg found.
)

echo.
echo  ========================================
echo   Installation complete!
echo  ========================================
echo.
echo  Next steps:
echo    1. Install Ollama: https://ollama.com/download
echo    2. Run: ollama pull gpt-oss:20b
echo    3. Run: ollama pull nomic-embed-text
echo    4. Launch: scripts\run.bat
echo.
pause
