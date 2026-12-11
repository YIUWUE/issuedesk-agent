@echo off
setlocal
if not "%~1"=="" set "ISSUEDESK_LOG_FILE=%~f1"
cd /d "%~dp0"
if exist "%USERPROFILE%\anaconda3\python.exe" (
    "%USERPROFILE%\anaconda3\python.exe" launch_model.py
) else (
    where py >nul 2>nul
    if errorlevel 1 (
        python launch_model.py
    ) else (
        py -3 launch_model.py
    )
)
if errorlevel 1 pause
