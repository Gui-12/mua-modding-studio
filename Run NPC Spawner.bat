@echo off
rem Abre só o Trocador de NPCs do mapa (módulo spawner\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m spawner & exit /b)
where pyw >nul 2>nul && (start "" pyw -m spawner & exit /b)
python -m spawner
if errorlevel 1 pause
