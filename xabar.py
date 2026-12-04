"""Telegramga xabar yuborish (ixtiyoriy). .env da TELEGRAM_TOKEN va TELEGRAM_CHAT_ID bo'lmasa — hech narsa qilmaydi.

Xabar alohida oqimda yuboriladi, shuning uchun internet sekin bo'lsa ham kamera to'xtab qolmaydi.
"""
from __future__ import annotations

import threading

import sozlamalar as S


def yubor(matn: str, rasm_fayl: str | None = None) -> None:
    if not (S.TELEGRAM_TOKEN and S.TELEGRAM_CHAT_ID):
        return
    threading.Thread(target=_yubor, args=(matn, rasm_fayl), daemon=True).start()


def _yubor(matn: str, rasm_fayl: str | None) -> None:
    import requests

    url = f"https://api.telegram.org/bot{S.TELEGRAM_TOKEN}"
    try:
        if rasm_fayl:
            with open(rasm_fayl, "rb") as f:
                requests.post(f"{url}/sendPhoto", data={"chat_id": S.TELEGRAM_CHAT_ID, "caption": matn},
                              files={"photo": f}, timeout=15)
        else:
            requests.post(f"{url}/sendMessage", data={"chat_id": S.TELEGRAM_CHAT_ID, "text": matn}, timeout=10)
    except Exception as xato:  # internet yo'q — kamera ishlashda davom etadi
        print(f"[Telegram] yuborilmadi: {xato}")
