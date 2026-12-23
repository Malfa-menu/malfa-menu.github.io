# Stops the copy of Malfa HR running on this PC (the online system is not affected),
# and removes the stop icon, which is no longer needed now that the system runs online.
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -like '*run.py*--port 8000*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'إيقاف ملفى HR.lnk'
if (Test-Path -LiteralPath $lnk) { Remove-Item -LiteralPath $lnk -Force }
Add-Type -AssemblyName PresentationFramework
[System.Windows.MessageBox]::Show('تم. نظام ملفى صار أونلاين على malfa.pythonanywhere.com، وأيقونة ملفى HR تفتحه مباشرة.', 'ملفى HR') | Out-Null
