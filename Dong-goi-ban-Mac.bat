@echo off
title Dong goi ban cai BAMBOO Voice cho Mac
set "PY=%USERPROFILE%\OmniVoice\app\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0build_mac.py" "%~dp0."
echo.
pause
