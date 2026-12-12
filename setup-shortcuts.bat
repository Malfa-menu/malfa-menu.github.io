@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup-shortcuts.ps1" > "%~dp0setup-shortcuts.log" 2>&1
