@echo off
rem Instalador de Control SII (alternativa a la linea de PowerShell).
rem -ExecutionPolicy Bypass vale solo para esta ejecucion: no cambia la configuracion del equipo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
echo.
pause
