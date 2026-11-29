@echo off
rem Wolform launcher. First run creates the Python environment (.venv), then it just starts the app.
cd /d "%~dp0"
if not exist .venv\Lib\site-packages\PySide6 (
    echo Pierwsze uruchomienie - instaluje biblioteki, to potrwa chwile...
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
)
start "" .venv\Scripts\pythonw.exe main.py
