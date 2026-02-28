@echo off
title Lecture LLM — EXE Builder
echo.
echo  Building LectureLLM.exe with PyInstaller...
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found. Run scripts\install.bat first.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller --quiet
)

pyinstaller LectureLLM.spec --noconfirm

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. Check the output above.
    pause
    exit /b 1
)

echo.
echo  ========================================
echo   Build successful!
echo   Output: dist\LectureLLM\LectureLLM.exe
echo  ========================================
echo.
pause
