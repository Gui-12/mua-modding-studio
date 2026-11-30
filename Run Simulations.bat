@echo off
rem Abre só o módulo Simulations (pasta simulador\), sem o MUA Studio.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m simulador & exit /b)
where pyw >nul 2>nul && (start "" pyw -m simulador & exit /b)
python -m simulador
if errorlevel 1 pause
