@echo off
rem One-click launcher: double-click this file.
rem ASCII only on purpose (cmd reads batch files with the console code page).
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch.ps1" %*
if errorlevel 1 pause
endlocal
