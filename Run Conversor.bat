@echo off
rem Abre só o módulo Conversor (pasta conversor\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m conversor & exit /b)
where pyw >nul 2>nul && (start "" pyw -m conversor & exit /b)
python -m conversor
if errorlevel 1 pause
