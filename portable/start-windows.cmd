@echo off
cd /d "%~dp0"
if "%~1"=="" (set "ACTION=run") else (set "ACTION=%~1")
where py >nul 2>nul
if errorlevel 1 (
  python scripts\native.py %ACTION%
) else (
  py -3.12 scripts\native.py %ACTION%
)
