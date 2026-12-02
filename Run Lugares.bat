@echo off
rem Abre só o módulo Lugares (pasta lugares\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m lugares & exit /b)
where pyw >nul 2>nul && (start "" pyw -m lugares & exit /b)
python -m lugares
if errorlevel 1 pause
