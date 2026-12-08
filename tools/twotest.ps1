# Two-player test on one PC: copy A hosts (left window), copy B joins 127.0.0.1
# (right window). Host gives slot 2 to Player2, both get a Nameless One, both ready,
# host starts. Screenshots both windows at the end.
# Usage: twotest.ps1 <screenshot dir> [-Load] [-SaveSlot N]
#   -Load: host loads a multiplayer save (characters already exist; no chargen).
param([string]$Out, [switch]$Load, [int]$SaveSlot = 2)
$t = Join-Path $PSScriptRoot 'screen.ps1'
$ini = "$env:USERPROFILE\Documents\Planescape Torment - Enhanced Edition\Baldur.lua"
function S([int]$p, [string[]]$a) { powershell -ExecutionPolicy Bypass -File $t @a -GamePid $p }
function U([int]$p, $x, $y, $n = 1) {
  for ($i = 0; $i -lt $n; $i++) {
    $r = S $p @('uiclick', "$x", "$y")
    if ($LASTEXITCODE -ne 0) { "STOPPED (pid $p uiclick $x,$y): $r"; exit 1 }
  }
}
function SetName($n) { (Get-Content $ini) -replace "'Multiplayer','Player Name','[^']*'", "'Multiplayer','Player Name','$n'" | Set-Content $ini -Encoding ascii }
function Stats([int]$p) { U $p 704 60 9; U $p 431 543 9; U $p 911 416 3; U $p 913 641; Start-Sleep 6 }  # 18/18/12, Accept

# host
SetName 'Host'
$hostArgs = @((Join-Path $Out 'host-lobby.png'))
if ($Load) { $hostArgs += @('-Load', '-SaveSlot', "$SaveSlot") }
$r = powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'hosttest.ps1') @hostArgs
$A = [int](($r | Select-Object -First 1) -replace '\D', ''); "host pid $A"
if ($r -match 'STOPPED|EXITED') { $r; exit 1 }
# joiner
SetName 'Player2'
$B = [int]((powershell -ExecutionPolicy Bypass -File $t launch) -replace '\D', ''); "joiner pid $B"
S $A @('place', '0', '0', '960', '760') | Out-Null
S $B @('place', '960', '0', '960', '760') | Out-Null
Start-Sleep 12
1..3 | ForEach-Object { U $B 512 200; Start-Sleep 3 }
U $B 160 718; Start-Sleep 8                     # MULTIPLAYER (IP box opens)
S $B @('type', '127.0.0.1') | Out-Null; Start-Sleep 1
U $B 657 453; Start-Sleep 12                    # Done -> join
U $A 596 275; Start-Sleep 3                     # host: Change Player on slot 2
U $A 401 274; Start-Sleep 1; U $A 507 587; Start-Sleep 4   # pick Player2, Done
if (-not $Load) {
  U $B 828 274; Start-Sleep 8; Stats $B         # joiner creates TNO in slot 2
}
U $B 957 225; Start-Sleep 2                     # joiner ready
if (-not $Load) {
  U $A 837 177; Start-Sleep 8; Stats $A         # host creates TNO in slot 1
}
U $A 961 130; Start-Sleep 3                     # host ready
if ($Load) { U $A 961 320; Start-Sleep 3 }      # saved party: host also readies slot 3 (Morte)
S $A @('shot', (Join-Path $Out 'ready.png'), '640') | Out-Null
S $B @('shot', (Join-Path $Out 'ready-joiner.png'), '640') | Out-Null
U $A 640 735; Start-Sleep 35                    # START GAME
foreach ($p in $A, $B) {
  $proc = Get-Process -Id $p -ErrorAction SilentlyContinue
  if (-not $proc) { "pid ${p}: EXITED"; continue }
  "pid ${p}: title '$($proc.MainWindowTitle)' responding=$($proc.Responding)"
  if ($proc.MainWindowTitle -ne 'Error') { S $p @('shot', (Join-Path $Out "game-$p.png"), '800') }
}
