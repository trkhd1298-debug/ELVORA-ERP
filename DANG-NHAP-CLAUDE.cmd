@echo off
cd /d "%~dp0"
if not exist "node_modules\.bin\claude.cmd" (
 echo Hay chay KHOI-PHUC.cmd truoc.
 pause
 exit /b 1
)
call node_modules\.bin\claude.cmd auth login --claudeai
set "rc=%errorlevel%"
pause
exit /b %rc%
