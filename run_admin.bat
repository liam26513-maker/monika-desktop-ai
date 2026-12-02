@echo off
rem Avvia Monika come AMMINISTRATORE (Windows chiede conferma). Serve solo se vuoi che agisca su programmi eseguiti come amministratore.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (echo Esegui prima install.bat & pause & exit /b 1)
echo Chiudi prima Monika se e' gia' aperta (icona vicino all'orologio, tasto destro, Esci).
powershell -NoProfile -Command "Start-Process -FilePath '%~dp0.venv\Scripts\pythonw.exe' -ArgumentList '-m','monika' -WorkingDirectory '%~dp0' -Verb RunAs"
