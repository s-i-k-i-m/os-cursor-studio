@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0run_app.py"
) else (
    python "%~dp0run_app.py"
)
