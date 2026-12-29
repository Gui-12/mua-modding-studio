@echo off
rem Abre só o módulo Logo do menu (pasta logomenu\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m logomenu & exit /b)
where pyw >nul 2>nul && (start "" pyw -m logomenu & exit /b)
python -m logomenu
if errorlevel 1 pause
