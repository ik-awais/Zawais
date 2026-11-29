@echo off
setlocal
cd /d "%~dp0"
py -3.13 run.py
if errorlevel 1 (
  echo.
  echo Python 3.13 with Tcl/Tk is required for this source launcher.
  echo For an end-user executable, use the Windows 10-11 build kit to create DistributionSystem.exe and Setup.exe.
  pause
)
endlocal
