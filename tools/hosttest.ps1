# Automated host-path test: launch PST:EE, skip intro, Multiplayer -> Create New Game ->
# Create Game -> New Game -> Normal -> Done (lobby). Clicks use UI coords (1024x768
# menu space), so any window size works. Prints the game pid for follow-up commands.
# Usage: hosttest.ps1 <screenshot.png> [-Load] [-SaveSlot N]
#   -Load: host a saved game (mpsave) instead of a new one; SaveSlot is the row on the
#          load screen (1 = top). Stops on the load screen screenshot if unsure.
param([string]$Shot, [switch]$Load, [int]$SaveSlot = 2)
$t = Join-Path $PSScriptRoot 'screen.ps1'
$ini = "$env:USERPROFILE\Documents\Planescape Torment - Enhanced Edition\Baldur.lua"
function Dump { Select-String -Path $ini -Pattern "'Coop Debug'" | ForEach-Object { $_.Line -replace "SetPrivateProfileString\('Coop Debug',", '  ' } }
function U($x, $y, $wait) {
  $r = powershell -ExecutionPolicy Bypass -File $t uiclick $x $y -GamePid $script:GamePid
  if ($LASTEXITCODE -ne 0) { "STOPPED at uiclick ${x},${y}: $r"; Dump; exit 1 }
  Start-Sleep $wait
}

powershell -ExecutionPolicy Bypass -File $t quit | Out-Null
(Get-Content $ini) | Where-Object { $_ -notmatch "'Coop Debug'" } | Set-Content $ini -Encoding ascii
$out = powershell -ExecutionPolicy Bypass -File $t launch
$script:GamePid = [int]($out -replace '\D', '')
"pid $GamePid"
Start-Sleep 15
1..3 | ForEach-Object { U 512 200 3 }   # skip intro movies (clicks on the logo area)
U 160 718 8     # MULTIPLAYER
U 376 453 3     # Cancel the auto-opened IP box
U 162 135 3     # Create New Game
U 509 611 6     # CREATE GAME
if ($Load) {
  U 804 451 6   # LOAD (CONNECTION_NEWORSAVED: menu 900x234 centered, button at 640,164)
  powershell -ExecutionPolicy Bypass -File $t shot ($Shot -replace '\.png$', '-loadscreen.png') 800 -GamePid $GamePid | Out-Null
  U 563 (125 + 115 * ($SaveSlot - 1)) 2   # save row
  U 883 710 15  # Load -> hosting starts, lobby opens
} else {
  U 509 451 6   # NEW GAME
  U 364 219 2   # Normal difficulty
  U 780 682 10  # Done -> hosting starts, lobby opens
}
if (Get-Process -Id $GamePid -ErrorAction SilentlyContinue) {
  powershell -ExecutionPolicy Bypass -File $t shot $Shot 800 -GamePid $GamePid; "RESULT: game running"
} else { "RESULT: GAME EXITED (crash)" }
Dump
