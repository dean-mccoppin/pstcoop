# Test driver for PST:EE. Only acts on the game: screenshots and clicks are refused
# unless the target game window is in the foreground.
# Target a specific copy of the game with -GamePid (default: first Torment process).
#   screen.ps1 launch                         start a new copy, prints its pid
#   screen.ps1 quit                           close all copies (graceful, then force)
#   screen.ps1 place <x> <y> <w> <h>          move/resize the target window
#   screen.ps1 shot  <out.png> [maxWidth]     screenshot of the target window
#   screen.ps1 click <x> <y>                  click at screen pixel x,y
#   screen.ps1 uiclick <x> <y>                click at UI coords (1024x768 menu space)
#   screen.ps1 type <text>                    type text into the target window
param([string]$cmd, [string]$a1, [string]$a2, [string]$a3, [string]$a4, [int]$GamePid = 0)

# COOP_GAME_DIR picks another install (e.g. the Steam copy); default: this one
$Game = if ($env:COOP_GAME_DIR) { $env:COOP_GAME_DIR } else { Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)) }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public struct RECT { public int L, T, R, B; }
public struct PT { public int X, Y; }
public static class W {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(int f, int x, int y, int d, int e);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hh, bool r);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref PT p);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, int f, int e);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool attach);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
}
"@
[W]::SetProcessDPIAware() | Out-Null

function Get-Game {
  if ($GamePid) { Get-Process -Id $GamePid -ErrorAction SilentlyContinue }
  else { Get-Process -Name Torment, TormentCoop -ErrorAction SilentlyContinue | Select-Object -First 1 }
}
function Assert-GameInFront {
  $p = Get-Game
  if (-not $p) { Write-Output "REFUSED: game not running"; exit 2 }
  $fg = 0; [W]::GetWindowThreadProcessId([W]::GetForegroundWindow(), [ref]$fg) | Out-Null
  if ($fg -ne $p.Id) {
    # only switch between our own game copies, never away from another app
    $fgProc = Get-Process -Id $fg -ErrorAction SilentlyContinue
    $cls = New-Object System.Text.StringBuilder 64
    [W]::GetClassName([W]::GetForegroundWindow(), $cls, 64) | Out-Null
    $isDesktop = $fgProc -and $fgProc.ProcessName -eq 'explorer' -and ($cls.ToString() -in 'Progman', 'WorkerW')
    # an invisible helper window (e.g. a sync client's listener) is not something the user is using
    $isDesktop = $isDesktop -or -not [W]::IsWindowVisible([W]::GetForegroundWindow())
    # Windows blocks SetForegroundWindow from a background script (and another app -
    # e.g. a browser - may hold the foreground lock). Two escapes, in order:
    #  1) tap Alt (releases the foreground lock), then AttachThreadInput to the
    #     foreground and target threads and SetForegroundWindow;
    #  2) click the target's title bar (never used when another app covers it,
    #     because the click would land on that app instead).
    for ($t = 0; $t -lt 3 -and $fg -ne $p.Id; $t++) {
      $fgTh = 0; [W]::GetWindowThreadProcessId([W]::GetForegroundWindow(), [ref]$fgTh) | Out-Null
      $tgtTh = 0; [W]::GetWindowThreadProcessId($p.MainWindowHandle, [ref]$tgtTh) | Out-Null
      $myTh = [W]::GetCurrentThreadId()
      [W]::keybd_event(0x12, 0, 0, 0); [W]::keybd_event(0x12, 0, 2, 0)
      Start-Sleep -Milliseconds 100
      [W]::AttachThreadInput($myTh, $fgTh, $true) | Out-Null
      if ($tgtTh -ne $fgTh) { [W]::AttachThreadInput($myTh, $tgtTh, $true) | Out-Null }
      [W]::SetForegroundWindow($p.MainWindowHandle) | Out-Null
      [W]::AttachThreadInput($myTh, $fgTh, $false) | Out-Null
      if ($tgtTh -ne $fgTh) { [W]::AttachThreadInput($myTh, $tgtTh, $false) | Out-Null }
      Start-Sleep -Milliseconds 300
      [W]::GetWindowThreadProcessId([W]::GetForegroundWindow(), [ref]$fg) | Out-Null
      if ($fg -eq $p.Id) { break }
      # title-bar click only when the target is actually on top somewhere clickable
      $r = New-Object RECT; [W]::GetWindowRect($p.MainWindowHandle, [ref]$r) | Out-Null
      if ($r.R - $r.L -ge 10) {
        Do-Click ($r.L + 200) ($r.T + 12); Start-Sleep -Milliseconds 400
        [W]::GetWindowThreadProcessId([W]::GetForegroundWindow(), [ref]$fg) | Out-Null
      }
    }
    if ($fg -ne $p.Id) { Write-Output "REFUSED: target game is not the foreground window"; exit 3 }
  }
  return $p
}
function Client($p) {
  $r = New-Object RECT; [W]::GetClientRect($p.MainWindowHandle, [ref]$r) | Out-Null
  $o = New-Object PT; [W]::ClientToScreen($p.MainWindowHandle, [ref]$o) | Out-Null
  @{ X = $o.X; Y = $o.Y; W = $r.R; H = $r.B }
}
function Do-Click($x, $y) {
  [W]::SetCursorPos([int]$x, [int]$y) | Out-Null; Start-Sleep -Milliseconds 200
  [W]::mouse_event(0x2, 0, 0, 0, 0); Start-Sleep -Milliseconds 80; [W]::mouse_event(0x4, 0, 0, 0, 0)
}

switch ($cmd) {
  'launch' {
    $before = @(Get-Process -Name Torment, TormentCoop -ErrorAction SilentlyContinue | ForEach-Object Id)
    $exe = if (Test-Path (Join-Path $Game 'TormentCoop.exe')) { 'TormentCoop.exe' } else { 'Torment.exe' }
    $np = Start-Process -FilePath (Join-Path $Game $exe) -WorkingDirectory $Game -PassThru
    for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Milliseconds 500; $np.Refresh(); if ($np.MainWindowHandle -ne 0) { break } }
    if ($np.HasExited) { "launch FAILED: process exited (code $($np.ExitCode))" } else { "launched pid $($np.Id)" }
  }
  'quit' {
    $ps = @(Get-Process -Name Torment, TormentCoop -ErrorAction SilentlyContinue); if (-not $ps) { "not running"; break }
    foreach ($p in $ps) { $p.CloseMainWindow() | Out-Null; if (-not $p.WaitForExit(8000)) { Stop-Process -Id $p.Id -Force; "force-closed $($p.Id)" } else { "closed $($p.Id)" } }
  }
  'place' {
    $p = Get-Game; if (-not $p) { "game not running"; exit 2 }
    [W]::ShowWindow($p.MainWindowHandle, 1) | Out-Null   # restore from maximized
    [W]::MoveWindow($p.MainWindowHandle, [int]$a1, [int]$a2, [int]$a3, [int]$a4, $true) | Out-Null
    "placed pid $($p.Id) at $a1,$a2 ${a3}x$a4"
  }
  'focus' {
    $p = Get-Game; if (-not $p) { "game not running"; exit 2 }
    $fg = 0; [W]::GetWindowThreadProcessId([W]::GetForegroundWindow(), [ref]$fg) | Out-Null
    $fgProc = Get-Process -Id $fg -ErrorAction SilentlyContinue
    if ($fgProc -and $fgProc.ProcessName -notin 'Torment', 'TormentCoop') { "REFUSED: another app is in front"; exit 3 }
    [W]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; "focused $($p.Id)"
  }
  'shot' {
    $p = Assert-GameInFront; $c = Client $p
    $bmp = New-Object System.Drawing.Bitmap $c.W, $c.H
    [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($c.X, $c.Y, 0, 0, (New-Object System.Drawing.Size $c.W, $c.H))
    $max = if ($a2) { [int]$a2 } else { 1280 }
    $s = [Math]::Min(1.0, $max / $c.W)
    $out = New-Object System.Drawing.Bitmap ([int]($c.W * $s)), ([int]($c.H * $s))
    $g = [System.Drawing.Graphics]::FromImage($out); $g.InterpolationMode = 'HighQualityBicubic'
    $g.DrawImage($bmp, 0, 0, $out.Width, $out.Height)
    $out.Save($a1, [System.Drawing.Imaging.ImageFormat]::Png)
    "saved $a1 (client $($c.W)x$($c.H))"
  }
  'click' { Assert-GameInFront | Out-Null; Do-Click $a1 $a2; "clicked $a1,$a2" }
  'uiclick' {
    # menus are 1024x768, scaled to fit the client area and centered
    $p = Assert-GameInFront; $c = Client $p
    $k = [Math]::Min($c.W / 1024.0, $c.H / 768.0)
    $x = $c.X + ($c.W - 1024 * $k) / 2 + [double]$a1 * $k
    $y = $c.Y + ($c.H - 768 * $k) / 2 + [double]$a2 * $k
    Do-Click $x $y; "uiclick $a1,$a2 -> $([int]$x),$([int]$y)"
  }
  'uidclick' {
    # double-click at UI coords (e.g. a portrait double-click centers the view)
    $p = Assert-GameInFront; $c = Client $p
    $k = [Math]::Min($c.W / 1024.0, $c.H / 768.0)
    $x = $c.X + ($c.W - 1024 * $k) / 2 + [double]$a1 * $k
    $y = $c.Y + ($c.H - 768 * $k) / 2 + [double]$a2 * $k
    Do-Click $x $y; Start-Sleep -Milliseconds 60
    [W]::mouse_event(0x2, 0, 0, 0, 0); Start-Sleep -Milliseconds 60; [W]::mouse_event(0x4, 0, 0, 0, 0)
    "uidclick $a1,$a2"
  }
  'cclick' {
    # click at client-area pixel (world view is unscaled client pixels)
    $p = Assert-GameInFront; $c = Client $p
    Do-Click ($c.X + [int]$a1) ($c.Y + [int]$a2); "cclick $a1,$a2"
  }
  'tabshot' {
    # hold Tab (highlights doors, containers and use spots) while taking a screenshot
    $p = Assert-GameInFront; $c = Client $p
    [W]::keybd_event(0x09, 0, 0, 0); Start-Sleep -Milliseconds 700
    $bmp = New-Object System.Drawing.Bitmap $c.W, $c.H
    [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($c.X, $c.Y, 0, 0, (New-Object System.Drawing.Size $c.W, $c.H))
    [W]::keybd_event(0x09, 0, 2, 0)
    $bmp.Save($a1, [System.Drawing.Imaging.ImageFormat]::Png)
    "saved $a1"
  }
  'crclick' {
    # right-click at client-area pixel (e.g. item description in the inventory)
    $p = Assert-GameInFront; $c = Client $p
    [W]::SetCursorPos($c.X + [int]$a1, $c.Y + [int]$a2) | Out-Null; Start-Sleep -Milliseconds 200
    [W]::mouse_event(0x8, 0, 0, 0, 0); Start-Sleep -Milliseconds 80; [W]::mouse_event(0x10, 0, 0, 0, 0)
    "crclick $a1,$a2"
  }
  'type' {
    Assert-GameInFront | Out-Null
    [System.Windows.Forms.SendKeys]::SendWait($a1); "typed"
  }
}
