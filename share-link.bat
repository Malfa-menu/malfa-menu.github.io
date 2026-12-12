@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist "%~dp0cloudflared.exe" (
  echo Downloading cloudflared from Cloudflare... > "%~dp0tunnel.log"
  curl.exe -s -L --fail -o "%~dp0cloudflared.exe" https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe >> "%~dp0tunnel.log" 2>&1
)
if not exist "%~dp0cloudflared.exe" (
  echo ERROR: could not download cloudflared >> "%~dp0tunnel.log"
  exit /b 1
)
"%~dp0cloudflared.exe" tunnel --no-autoupdate --url http://localhost:8000 --logfile "%~dp0tunnel.log" >nul 2>&1
