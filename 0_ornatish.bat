@echo off
chcp 65001 >nul
title SmartWork - o'rnatish
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto ornat
echo [1/2] Python muhiti yaratilmoqda...
py -3.11 -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe goto pyxato
:ornat
echo [2/2] Kutubxonalar o'rnatilmoqda. Internet kerak, 5-15 daqiqa olishi mumkin...
.venv\Scripts\python -m pip install --upgrade pip -q --disable-pip-version-check
.venv\Scripts\python -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto pipxato
echo.
echo Tayyor! Endi 1_panel.bat ni ishga tushiring.
pause
exit /b
:pyxato
echo Python topilmadi. python.org dan Python 3.11 yoki 3.12 ni o'rnating
echo va o'rnatishda "Add python.exe to PATH" belgisini qo'ying.
pause
exit /b 1
:pipxato
echo O'rnatishda xato bo'ldi. Internetni tekshirib, qaytadan ishga tushiring.
pause
exit /b 1
