@echo off
rem Abre só o módulo Loadscreens (pasta loadscreens\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m loadscreens & exit /b)
where pyw >nul 2>nul && (start "" pyw -m loadscreens & exit /b)
python -m loadscreens
if errorlevel 1 pause
