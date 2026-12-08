@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Keyboard Flip - build installer
echo ============================================
echo   Keyboard Flip - building KeyboardFlip_Setup.exe
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found.
  echo Install Python 3.10 or newer from python.org and tick "Add python.exe to PATH", then run this again.
  goto :fail
)

echo [1/5] Installing build tools...
python -m pip install --upgrade -r requirements.txt pyinstaller
if errorlevel 1 goto :fail

rem The version is written in one place only: keyboardflip\__init__.py
set "APPVER="
for /f "usebackq delims=" %%v in (`python tools\build_helpers.py version`) do set "APPVER=%%v"
if not defined APPVER goto :fail
echo Version %APPVER%

echo.
echo [2/5] Preparing the icon and the version details...
python make_icon.py
if errorlevel 1 goto :fail
python tools\build_helpers.py version-file build\version_info.txt
if errorlevel 1 goto :fail

echo.
echo [3/5] Building KeyboardFlip.exe...
python -m PyInstaller --noconfirm --clean --windowed --name KeyboardFlip --icon assets\icon.ico --version-file build\version_info.txt --add-data "assets;assets" --collect-all customtkinter --collect-submodules keyboardflip --hidden-import pystray._win32 --hidden-import PIL._tkinter_finder main.py
if errorlevel 1 goto :fail

echo.
echo [4/5] Making the portable version...
python tools\build_helpers.py portable dist\KeyboardFlip installer_output\KeyboardFlip_Portable.zip
if errorlevel 1 goto :fail

echo.
echo [5/5] Creating the installer...
call :find_iscc
if not defined ISCC (
  echo Inno Setup was not found - installing it with winget...
  winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements
  call :find_iscc
)
if not defined ISCC (
  echo.
  echo Could not find Inno Setup. Install it from https://jrsoftware.org/isdl.php and run this file again.
  echo The program itself is already built in: dist\KeyboardFlip\KeyboardFlip.exe
  echo and the portable version in: installer_output\KeyboardFlip_Portable.zip
  goto :fail
)
"%ISCC%" /DAppVersion=%APPVER% installer.iss
if errorlevel 1 goto :fail

echo.
echo ============================================
echo   DONE
echo   Your installer: installer_output\KeyboardFlip_Setup.exe
echo   Portable version: installer_output\KeyboardFlip_Portable.zip
echo ============================================
explorer installer_output
pause
exit /b 0

:find_iscc
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
exit /b 0

:fail
echo.
echo Something went wrong - see the messages above.
pause
exit /b 1
