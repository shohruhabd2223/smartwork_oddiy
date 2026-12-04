@echo off
chcp 65001 >nul
title SmartWork - admin panel
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Avval 0_ornatish.bat ni ishga tushiring.
  pause
  exit /b 1
)
start "" http://localhost:8000
.venv\Scripts\python panel.py
pause
