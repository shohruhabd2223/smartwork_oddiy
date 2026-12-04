@echo off
chcp 65001 >nul
title SmartWork - eshik kamerasi
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Avval 0_ornatish.bat ni ishga tushiring.
  pause
  exit /b 1
)
echo Eshik kamerasi ishga tushmoqda. To'xtatish: oynada Q tugmasi.
.venv\Scripts\python kirish_kamera.py
pause
