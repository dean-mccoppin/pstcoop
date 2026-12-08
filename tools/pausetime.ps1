# Measure pause sync delay between two game copies on one PC.
# Clicks the pause control in window -From (UI coords), then samples window -To's
# center every 100 ms until its "Game Paused" text appears/disappears.
# Usage: pausetime.ps1 -From <pid> -To <pid> [-X 48 -Y 720] [-Timeout 15]
param([int]$From, [int]$To, [int]$X = 48, [int]$Y = 720, [int]$Timeout = 15)
$t = Join-Path $PSScriptRoot 'screen.ps1'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public struct RC2 { public int L, T, R, B; } public struct PP2 { public int X, Y; }
public static class PW {
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RC2 r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref PP2 p);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[PW]::SetProcessDPIAware() | Out-Null
function PausedText([int]$procId) {
  $p = Get-Process -Id $procId
  $r = New-Object RC2; [PW]::GetClientRect($p.MainWindowHandle, [ref]$r) | Out-Null
  $o = New-Object PP2; [PW]::ClientToScreen($p.MainWindowHandle, [ref]$o) | Out-Null
  $w = 200; $h = 40; $x = $o.X + [int]($r.R / 2) - 100; $y = $o.Y + [int]($r.B * 0.5) - 20
  $bmp = New-Object System.Drawing.Bitmap $w, $h
  [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($x, $y, 0, 0, $bmp.Size)
  $n = 0
  for ($i = 0; $i -lt $w; $i += 2) { for ($j = 0; $j -lt $h; $j += 2) {
    $c = $bmp.GetPixel($i, $j); if ($c.R -gt 200 -and $c.G -gt 200 -and $c.B -gt 200) { $n++ } } }
  $bmp.Dispose(); return ($n -gt 8)
}
$before = PausedText $To
$sw = [Diagnostics.Stopwatch]::StartNew()
powershell -ExecutionPolicy Bypass -File $t uiclick $X $Y -GamePid $From | Out-Null
$clickMs = $sw.ElapsedMilliseconds
while ($sw.Elapsed.TotalSeconds -lt $Timeout) {
  if ((PausedText $To) -ne $before) {
    "target 'Game Paused' text changed ($before -> $(-not $before)) after $($sw.ElapsedMilliseconds - $clickMs) ms (click took $clickMs ms)"
    exit 0
  }
  Start-Sleep -Milliseconds 100
}
"no change on target within $Timeout s (text visible: $before)"
