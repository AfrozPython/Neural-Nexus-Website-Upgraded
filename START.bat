@echo off
title Neural Nexus AI Institute Server
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv .venv
)

echo Checking dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created .env from .env.example. Remember to update SECRET_KEY for production.
)

echo Starting Neural Nexus AI Institute on http://127.0.0.1:8000 ...
start "NeuralNexusServer" /min ".venv\Scripts\python.exe" run.py
timeout /t 2 >nul
start "" http://127.0.0.1:8000
echo Server launched. Run STOP.bat to stop it.
