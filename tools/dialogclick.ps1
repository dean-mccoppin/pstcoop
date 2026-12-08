# Click through a conversation in the target game window: finds the first red
# (selectable) reply line in the dialogue panel and clicks it, repeatedly.
# Stops when no red reply text is visible (conversation over) or after -Max steps.
# Usage: dialogclick.ps1 -GamePid <pid> [-Max 40]
param([int]$GamePid, [int]$Max = 40)
$t = Join-Path $PSScriptRoot 'screen.ps1'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public struct RC { public int L, T, R, B; } public struct PP { public int X, Y; }
public static class DW {
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RC r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref PP p);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[DW]::SetProcessDPIAware() | Out-Null
for ($step = 0; $step -lt $Max; $step++) {
  $p = Get-Process -Id $GamePid -ErrorAction SilentlyContinue
  if (-not $p) { "game exited"; exit 1 }
  $r = New-Object RC; [DW]::GetClientRect($p.MainWindowHandle, [ref]$r) | Out-Null
  $o = New-Object PP; [DW]::ClientToScreen($p.MainWindowHandle, [ref]$o) | Out-Null
  # dialogue reply area: lower part of the panel
  $x0 = [int]($r.R * 0.22); $x1 = [int]($r.R * 0.75); $y0 = [int]($r.B * 0.64); $y1 = [int]($r.B * 0.93)
  $bmp = New-Object System.Drawing.Bitmap ($x1 - $x0), ($y1 - $y0)
  [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($o.X + $x0, $o.Y + $y0, 0, 0, $bmp.Size)
  $hit = $null
  for ($y = 0; $y -lt $bmp.Height -and -not $hit; $y += 2) {
    for ($x = 0; $x -lt $bmp.Width; $x += 2) {
      $c = $bmp.GetPixel($x, $y)
      if ($c.R -gt 170 -and $c.G -lt 80 -and $c.B -lt 70) { $hit = @($x, $y); break }
    }
  }
  if (-not $hit) { "no selectable reply visible after $step steps"; exit 0 }
  $sx = $o.X + $x0 + $hit[0] + 20; $sy = $o.Y + $y0 + $hit[1] + 3
  $res = powershell -ExecutionPolicy Bypass -File $t click $sx $sy -GamePid $GamePid
  if ($LASTEXITCODE -ne 0) { "STOPPED: $res"; exit 1 }
  Start-Sleep -Milliseconds 1500
}
"reached max steps ($Max)"
