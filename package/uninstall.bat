@echo off
rem PST:EE co-op mod uninstaller. Removes the mod and restores any backed-up files.

cd /d "%~dp0"
set "MODDIR=%CD%"
cd ..
set "GAME=%CD%"

for %%P in (Torment.exe TormentCoop.exe) do (
    tasklist /FI "IMAGENAME eq %%P" 2>nul | find /I "%%P" >nul
    if not errorlevel 1 (
        echo  ERROR: The game is running. Close it and run uninstall.bat again.
        pause
        exit /b 1
    )
)

if exist "%GAME%\TormentCoop.exe" del /Q "%GAME%\TormentCoop.exe"

for %%F in ("%MODDIR%\files\*") do (
    if exist "%GAME%\override\%%~nxF" del /Q "%GAME%\override\%%~nxF"
    if exist "%MODDIR%\backup\%%~nxF" (
        copy /Y "%MODDIR%\backup\%%~nxF" "%GAME%\override\%%~nxF" >nul
        echo  Restored original override\%%~nxF
    )
)

echo.
echo  Co-op mod removed. The game is back to how it was before install.
echo.
pause
