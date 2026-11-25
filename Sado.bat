@echo off
rem Sado ilovasini ishga tushirish (konsol oynasisiz). Hamma narsa shu papka ichida.
cd /d "%~dp0"
set SADO_OFFLINE=1
start "" "%~dp0.venv\Scripts\pythonw.exe" -m sado app
