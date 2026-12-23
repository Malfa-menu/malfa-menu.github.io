@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

rem Already running? Just open the dashboard.
curl.exe -s -o nul --max-time 2 http://127.0.0.1:8000/admin && goto :open

echo %date% %time% starting > "%~dp0setup.log"
call :findpy
if not defined PYEXE (
  call :log Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements >> "%~dp0setup.log" 2>&1
  call :findpy
)
if not defined PYEXE (
  call :log ERROR: Python was not found. Install Python from python.org, then try again.
  start "" notepad "%~dp0setup.log"
  exit /b 1
)
call :log Python: %PYEXE%

if not exist "data\malfa_hr.sqlite3" (
  call :log Loading sample data...
  "%PYEXE%" run.py demo >> "%~dp0setup.log" 2>&1
)

rem Fresh phone link for this run.
taskkill /f /im cloudflared.exe >nul 2>&1
if exist "%~dp0tunnel.log" del /q "%~dp0tunnel.log"
start "" /b cmd /c "%~dp0share-link.bat"
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 6; Start-Process 'http://localhost:8000/admin'"
call :log Server running. Dashboard: http://localhost:8000/admin
"%PYEXE%" run.py --host 127.0.0.1 --port 8000 --adms-port 8081 > "%~dp0server.log" 2>&1
call :log Server stopped.
exit /b

:open
start "" http://localhost:8000/admin
exit /b

:findpy
set "PYEXE="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" "%ProgramFiles%\Python313\python.exe" "%ProgramFiles%\Python312\python.exe" "%ProgramFiles%\Python311\python.exe") do (
  if not defined PYEXE if exist %%P set "PYEXE=%%~P"
)
if not defined PYEXE (
  for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%P"
)
if defined PYEXE (
  "%PYEXE%" -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 || set "PYEXE="
)
goto :eof

:log
echo %* >> "%~dp0setup.log"
goto :eof
