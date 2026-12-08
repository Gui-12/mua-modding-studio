@echo off
rem Abre só o módulo Vídeos (pasta videos\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m videos & exit /b)
where pyw >nul 2>nul && (start "" pyw -m videos & exit /b)
python -m videos
if errorlevel 1 pause
