# Creates TormentCoop.exe from Torment.exe using exepatch.txt.
# Torment.exe itself is never modified. Every original byte is checked first, so a
# different game build (other patch level, other store) is refused, not corrupted.
# Usage: apply_exe_patch.ps1 <game dir> <exepatch.txt>
param([string]$Game, [string]$PatchFile)
$ErrorActionPreference = 'Stop'
$src = Join-Path $Game 'Torment.exe'
$dst = Join-Path $Game 'TormentCoop.exe'
$bytes = [IO.File]::ReadAllBytes($src)

function HexToBytes([string]$h) {
  $b = New-Object byte[] ($h.Length / 2)
  for ($i = 0; $i -lt $b.Length; $i++) { $b[$i] = [Convert]::ToByte($h.Substring($i * 2, 2), 16) }
  return , $b
}

foreach ($line in Get-Content $PatchFile) {
  if ($line -match '^\s*(#|$)') { continue }
  if ($line -match '^size (\d+)$') {
    if ($bytes.Length -ne [int64]$Matches[1]) {
      Write-Output "MISMATCH: Torment.exe is $($bytes.Length) bytes, expected $($Matches[1])."
      exit 2
    }
    continue
  }
  $off, $old, $new = $line -split '\s+'
  $o = [Convert]::ToInt64($off, 16); $ob = HexToBytes $old; $nb = HexToBytes $new
  for ($i = 0; $i -lt $ob.Length; $i++) {
    if ($bytes[$o + $i] -ne $ob[$i]) {
      Write-Output ("MISMATCH at file offset 0x{0:x}: this Torment.exe is not the expected version." -f ($o + $i))
      exit 2
    }
  }
  [Array]::Copy($nb, 0, $bytes, $o, $nb.Length)
}
[IO.File]::WriteAllBytes($dst, $bytes)
Write-Output "Created TormentCoop.exe"
