@echo off
setlocal
rem PST:EE co-op mod installer. Put this folder inside the game folder
rem (next to Torment.exe) and double-click install.bat.

cd /d "%~dp0"
set "MODDIR=%CD%"
cd ..
set "GAME=%CD%"

echo.
echo  Planescape: Torment EE co-op mod - installer
echo  ============================================
echo.

if not exist "%GAME%\Torment.exe" (
    echo  ERROR: Torment.exe not found in "%GAME%".
    echo  Move the pstcoop folder INSIDE your Planescape: Torment EE game folder
    echo  ^(the folder that contains Torment.exe^) and run install.bat again.
    goto :fail
)

for %%P in (Torment.exe TormentCoop.exe) do (
    tasklist /FI "IMAGENAME eq %%P" 2>nul | find /I "%%P" >nul
    if not errorlevel 1 (
        echo  ERROR: The game is running. Close it and run install.bat again.
        goto :fail
    )
)

rem 1. Create TormentCoop.exe (Torment.exe is left untouched). If this copy of the
rem    game differs from v3.1.4 the engine fixes are skipped, but the rest of the
rem    mod is still installed and the game can be played with Torment.exe.
echo  Creating TormentCoop.exe ...
powershell -NoProfile -ExecutionPolicy Bypass -File "%MODDIR%\apply_exe_patch.ps1" "%GAME%" "%MODDIR%\exepatch.txt"
if errorlevel 1 (
    echo  Note: this copy of the game differs from v3.1.4, so the engine fixes
    echo  ^(TormentCoop.exe^) were skipped. The rest of the mod is installed anyway.
)

rem 2. Copy the mod files into override, backing up anything they replace (once).
if not exist "%GAME%\override" mkdir "%GAME%\override"
for %%F in ("%MODDIR%\files\*") do (
    if exist "%GAME%\override\%%~nxF" if not exist "%MODDIR%\backup\%%~nxF" (
        if not exist "%MODDIR%\backup" mkdir "%MODDIR%\backup"
        copy /Y "%GAME%\override\%%~nxF" "%MODDIR%\backup\%%~nxF" >nul
        echo  Backed up existing override\%%~nxF
    )
)
copy /Y "%MODDIR%\files\*" "%GAME%\override\" >nul || goto :copyfail

echo.
echo  Installed.
echo  To play co-op, start the game with "Play Co-op.bat" in the pstcoop folder
echo  ^(or run TormentCoop.exe in the game folder^). The MULTIPLAYER button is at
echo  the bottom-left of the main menu. To remove the mod, run uninstall.bat.
echo.
pause
exit /b 0

:copyfail
echo  ERROR: Could not copy files into "%GAME%\override".
echo  If the game is in Program Files, right-click install.bat and choose
echo  "Run as administrator".
:fail
echo.
pause
exit /b 1
