@echo off
rem Starts Planescape: Torment EE with the co-op engine fixes (TormentCoop.exe),
rem or plain Torment.exe if TormentCoop.exe was not created.
cd /d "%~dp0.."
if exist "TormentCoop.exe" (
    start "" "TormentCoop.exe"
) else (
    start "" "Torment.exe"
)
