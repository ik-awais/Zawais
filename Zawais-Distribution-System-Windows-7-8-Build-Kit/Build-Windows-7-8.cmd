@echo off
setlocal
cd /d "%~dp0"
echo Building the Windows 7/8 32-bit distribution.
echo Build this on Windows with 32-bit Python 3.8.10 and Tcl/Tk installed.
py -3.8-32 -c "import sys,tkinter,sqlite3; print(sys.version)" >nul 2>nul
if errorlevel 1 (
  echo ERROR: 32-bit Python 3.8 with Tcl/Tk is not available.
  echo Install the Python 3.8.10 32-bit runtime on this build computer first.
  pause
  exit /b 1
)
py -3.8-32 -m pip install --upgrade pyinstaller==6.22.3
if errorlevel 1 goto :failed
py -3.8-32 -m PyInstaller --clean --noconfirm DistributionSystem.spec
if errorlevel 1 goto :failed
set "ISCC="
where ISCC.exe >nul 2>nul
if not errorlevel 1 set "ISCC=ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Executable folder created in dist\AwaisZainDistributionSystem.
  echo Install Inno Setup 6 on this build computer, then compile installer-windows.iss.
  pause
  exit /b 0
)
"%ISCC%" installer-windows.iss
if errorlevel 1 goto :failed
echo Installer created in Output.
pause
exit /b 0
:failed
echo Windows build failed. Review the output above.
pause
exit /b 1
