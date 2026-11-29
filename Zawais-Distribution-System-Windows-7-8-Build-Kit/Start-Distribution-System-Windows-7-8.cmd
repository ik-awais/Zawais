@echo off
setlocal
cd /d "%~dp0"
py -3.8 run.py
if errorlevel 1 (
  echo.
  echo Python 3.8 with Tcl/Tk is required for this source launcher.
  echo For an end-user executable, use the Windows 7-8 build kit to create DistributionSystem.exe and Setup.exe.
  pause
)
endlocal
