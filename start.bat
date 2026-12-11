@echo off
setlocal
if not "%~1"=="" set "ISSUEDESK_LOG_FILE=%~f1"
cd /d "%~dp0"
if exist "%USERPROFILE%\anaconda3\python.exe" (
    "%USERPROFILE%\anaconda3\python.exe" server.py --open
) else (
    where py >nul 2>nul
    if errorlevel 1 (
        python server.py --open
    ) else (
        py -3 server.py --open
    )
)
if errorlevel 1 (
    echo Install Python 3.10 or newer, or check the error above.
    pause
)
