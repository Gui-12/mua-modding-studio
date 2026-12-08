@echo off
rem Abre só o módulo Músicas (pasta musicas\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m musicas & exit /b)
where pyw >nul 2>nul && (start "" pyw -m musicas & exit /b)
python -m musicas
if errorlevel 1 pause
