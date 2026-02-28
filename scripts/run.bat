@echo off
title Lecture LLM

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found. Run scripts\install.bat first.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
lecture-llm
