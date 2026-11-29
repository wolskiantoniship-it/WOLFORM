@echo off
rem Wolform launcher: downloads the newest version from GitHub, checks the libraries, starts the app.
cd /d "%~dp0"
rem Everything is inside ( ) on purpose: cmd reads the whole block BEFORE running it,
rem so "git pull" may safely replace this very file while it runs.
(
    echo Sprawdzam aktualizacje...
    git pull --ff-only --quiet || echo Nie udalo sie pobrac aktualizacji - uruchamiam obecna wersje.
    if not exist .venv\Lib\site-packages\PySide6 echo Pierwsze uruchomienie - instaluje biblioteki, to potrwa chwile...
    if not exist .venv\Scripts\python.exe python -m venv .venv
    .venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
    start "" .venv\Scripts\pythonw.exe main.py
    exit /b
)
