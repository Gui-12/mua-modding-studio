@echo off
rem Abre so o Editor de Imagem (modulo imagem\), sem o MUA Studio. Arraste um .psd/.png em cima deste arquivo para abrir direto.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m imagem %1 & exit /b)
where pyw >nul 2>nul && (start "" pyw -m imagem %1 & exit /b)
python -m imagem %1
if errorlevel 1 pause
