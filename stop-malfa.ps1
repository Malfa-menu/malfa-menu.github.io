# Stops Malfa HR (the server and the phone link).
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -like '*run.py*--port 8000*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Add-Type -AssemblyName PresentationFramework
[System.Windows.MessageBox]::Show('تم إيقاف نظام ملفى. تقدر تشغله مرة ثانية من أيقونة ملفى HR.', 'ملفى HR') | Out-Null
