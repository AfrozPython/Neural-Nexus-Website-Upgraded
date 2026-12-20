@echo off
echo Stopping Neural Nexus AI Institute server...
taskkill /FI "WINDOWTITLE eq NeuralNexusServer*" /T /F >nul 2>&1
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /PID %%a /F >nul 2>&1
)
echo Server stopped.
