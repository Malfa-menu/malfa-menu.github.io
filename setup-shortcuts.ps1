# Puts "ملفى HR" (start) and "إيقاف ملفى HR" (stop) on the desktop.
$ErrorActionPreference = 'Stop'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell

function New-Link([string]$name, [string]$target, [string]$arguments, [string]$icon) {
  # WScript.Shell cannot save a shortcut with an Arabic name, so save it under a plain name and rename it.
  $tmp = Join-Path $desktop ('malfa-tmp-' + [guid]::NewGuid().ToString('N') + '.lnk')
  $lnk = $shell.CreateShortcut($tmp)
  $lnk.TargetPath = $target
  $lnk.Arguments = $arguments
  $lnk.WorkingDirectory = $dir
  $lnk.IconLocation = $icon
  $lnk.Save()
  $final = Join-Path $desktop ($name + '.lnk')
  if (Test-Path -LiteralPath $final) { Remove-Item -LiteralPath $final -Force }
  Move-Item -LiteralPath $tmp -Destination $final
}

New-Link 'ملفى HR' (Join-Path $env:WINDIR 'System32\wscript.exe') ('"' + (Join-Path $dir 'launch.vbs') + '"') ((Join-Path $dir 'malfa.ico') + ',0')
New-Link 'إيقاف ملفى HR' (Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe') `
  ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + (Join-Path $dir 'stop-malfa.ps1') + '"') `
  ((Join-Path $env:WINDIR 'System32\shell32.dll') + ',27')
Write-Output "ok"
