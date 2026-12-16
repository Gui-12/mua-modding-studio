@echo off
rem Verifica o MUA Studio: roda as conferencias (selfcheck). A pasta do jogo so e lida, nunca alterada.
cd /d "%~dp0"
python -m selfcheck %*
pause
