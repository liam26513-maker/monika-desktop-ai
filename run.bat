@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (echo Esegui prima install.bat & pause & exit /b 1)
rem "boot" = avviata da Windows all'accesso: aspetta che desktop e rete siano pronti e lascia una traccia in data\boot.log
if /i "%~1"=="boot" (echo %date% %time% avvio automatico>> data\boot.log & ping -n 16 127.0.0.1 >nul)
start "" ".venv\Scripts\pythonw.exe" -m monika
