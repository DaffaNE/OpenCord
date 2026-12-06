@echo off
setlocal

REM ============================================================
REM  Script: run.bat
REM  Purpose: Launch the OpenCord gateway from this folder.
REM ============================================================

cd /d "%~dp0"
title OpenCord Gateway

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. 1>&2
    echo Expected: "%CD%\.venv\Scripts\python.exe" 1>&2
    echo Run: python -m venv .venv 1>&2
    pause
    exit /b 1
)

echo Starting OpenCord from "%CD%"
".venv\Scripts\python.exe" -m opencord
set "_OPENCORD_EXIT=%ERRORLEVEL%"

if not "%_OPENCORD_EXIT%"=="0" (
    echo [ERROR] OpenCord exited with code %_OPENCORD_EXIT%. 1>&2
    pause
) else (
    echo OpenCord stopped cleanly.
)

endlocal & exit /b %_OPENCORD_EXIT%
