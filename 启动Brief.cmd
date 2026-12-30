@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python brief.py
) else (
  py -3 brief.py
)
if errorlevel 1 pause
