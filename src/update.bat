@echo off
title Cap nhat / sua loi OmniVoice Studio
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -AppDir "%~dp0."
echo.
pause
