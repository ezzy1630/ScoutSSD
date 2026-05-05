@echo off
REM ScoutScholar WSL Keepalive - prevents WSL2 from terminating the VM
REM Keeps a persistent WSL connection open so WSL2 never triggers idle shutdown
REM Install: copy to Windows Startup folder (shell:startup)
REM or run: start /min wsl_keepalive.bat

title ScoutScholar WSL Keepalive

:loop
wsl -d Ubuntu-24.04 -u root -e sleep infinity
timeout /t 5 /nobreak >nul
goto loop
