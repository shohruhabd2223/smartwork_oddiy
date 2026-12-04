@echo off
chcp 65001 >nul
title SmartWork - ish joyi kamerasi (sinov)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Avval 0_ornatish.bat ni ishga tushiring.
  pause
  exit /b 1
)
echo SINOV REJIMI: ish vaqtidan tashqarida ham ogohlantirishlar ishlaydi. To'xtatish: oynada Q tugmasi.
.venv\Scripts\python ish_joyi_kamera.py --sinov
pause
