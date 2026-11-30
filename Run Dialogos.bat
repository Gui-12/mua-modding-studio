@echo off
rem Abre só o editor de Diálogos (módulo dialogos\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m dialogos & exit /b)
where pyw >nul 2>nul && (start "" pyw -m dialogos & exit /b)
python -m dialogos
if errorlevel 1 pause
