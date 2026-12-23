@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (python khoi_phuc.py) else (py -3 khoi_phuc.py)
set "rc=%errorlevel%"
pause
exit /b %rc%
