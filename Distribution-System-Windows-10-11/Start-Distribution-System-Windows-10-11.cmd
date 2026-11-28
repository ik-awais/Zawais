@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3.15 run.py
) else (
    python run.py
)
if errorlevel 1 (
    echo.
    echo Could not start. Check that Python 3.15 with Tcl/Tk is installed.
    pause
)
endlocal
