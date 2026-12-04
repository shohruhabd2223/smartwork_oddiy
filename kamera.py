"""Kamerani ochish, uzilsa qayta ulash va kamera topilmasa — boshqasini tanlashga yordam berish."""
from __future__ import annotations

import os
import time

import cv2


def manba(qiymat):
    """"0" → 0 (USB/noutbuk kamera), "rtsp://..." → o'zicha."""
    return int(qiymat) if str(qiymat).strip().isdigit() else str(qiymat).strip()


def _capture(m):
    # Windows'da DirectShow kamerani tezroq va ishonchliroq ochadi
    if isinstance(m, int) and os.name == "nt":
        return cv2.VideoCapture(m, cv2.CAP_DSHOW)
    return cv2.VideoCapture(m)


class Kamera:
    """Kamera (0, 1 ...), IP kamera (rtsp://...) yoki video fayl (sinov uchun: C:\\video\\ofis.mp4)."""

    def __init__(self, qiymat) -> None:
        self.manba = manba(qiymat)
        self._cap = _capture(self.manba)
        self.fayl = isinstance(self.manba, str) and os.path.isfile(self.manba)
        if self.fayl:  # video faylni haqiqiy tezlikda, aylantirib ko'rsatamiz
            self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 25
            self._boshi, self._n = time.time(), 0

    @property
    def ochiqmi(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def isit(self, kadrlar: int = 10) -> None:
        """Noutbuk kamerasining birinchi kadrlari qorong'i bo'ladi — ularni tashlab yuboramiz."""
        for _ in range(kadrlar):
            self._cap.read()

    def oqi(self):
        """Keyingi kadr. Kamera uzilsa — kutib, qayta ulanadi (dastur to'xtamaydi)."""
        if self.fayl:
            return self._fayldan()
        ok, kadr = self._cap.read()
        aytildi = False
        while not ok:
            if not aytildi:
                print(f"Kameradan kadr kelmayapti ({self.manba}). Qayta ulanmoqda... (to'xtatish: Ctrl+C)")
                aytildi = True
            time.sleep(3)
            self._cap.release()
            self._cap = _capture(self.manba)
            ok, kadr = self._cap.read()
        if aytildi:
            print("Kamera qayta ulandi.")
        return kadr

    def _fayldan(self):
        kerak = (time.time() - self._boshi) * self._fps      # hozir nechanchi kadr bo'lishi kerak
        while self._n < kerak - 1 and self._cap.grab():     # orqada qolsak — kadrlarni tashlab yuboramiz
            self._n += 1
        if self._n > kerak:                                  # oldinda bo'lsak — kutamiz
            time.sleep((self._n - kerak) / self._fps)
        ok, kadr = self._cap.read()
        if not ok:  # video tugadi — boshidan
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._boshi, self._n = time.time(), 0
            ok, kadr = self._cap.read()
        self._n += 1
        return kadr

    def yop(self) -> None:
        if self._cap is not None:
            self._cap.release()


def mavjud_kameralar(nechta: int = 5) -> list[int]:
    """Kompyuterdagi bo'sh (ishlatilmayotgan) kameralar raqamlari: 0, 1, 2 ..."""
    topildi = []
    for i in range(nechta):
        cap = _capture(i)
        if cap.isOpened() and cap.read()[0]:
            topildi.append(i)
        cap.release()
    return topildi


def kamerani_och(qiymat, nomi: str, kalit: str) -> Kamera:
    """Kamerani ochadi. Ochilmasa — sababini tushuntiradi va mavjud kameralardan birini tanlashni taklif qiladi.
    Tanlangan raqam paneldagi sozlamalarga saqlanadi (kalit: "KIRISH_KAMERA" yoki "ISH_JOYI_KAMERA")."""
    kamera = Kamera(qiymat)
    if kamera.ochiqmi:
        kamera.isit()
        return kamera
    print(f"\n{nomi} ochilmadi (sozlamada: {qiymat}).")
    if isinstance(kamera.manba, str):
        if not kamera.fayl and ("\\" in kamera.manba or kamera.manba.lower().endswith((".mp4", ".avi", ".mov", ".mkv"))):
            print("Video fayl topilmadi — yo'lini tekshiring.")
            raise SystemExit(1)
        print("IP kamera manzilini, login/parolni va tarmoqni tekshiring. Qayta ulanishga urinilmoqda...")
        return kamera
    kamera.yop()
    print("Kompyuterdagi kameralar qidirilmoqda...")
    topildi = mavjud_kameralar()
    if not topildi:
        print("Bo'sh kamera topilmadi. Tekshiring:\n"
              "  • kamera ulanganmi;\n"
              "  • boshqa dastur (eshik kamerasi oynasi, Zoom, Telegram, brauzer) kamerani band qilmaganmi —\n"
              "    noutbukda bitta kamera bo'lsa, bir vaqtda faqat bitta kamera dasturini oching.")
        raise SystemExit(1)
    print("Topilgan kameralar: " + ", ".join(str(i) for i in topildi))
    javob = input(f"Qaysi birini ishlatamiz? Raqamini yozing [{topildi[0]}]: ").strip() or str(topildi[0])
    import baza  # aylana importdan qochish uchun shu yerda

    baza.qoidalarni_saqla({kalit: javob})
    print(f"Saqlandi: {nomi} = {javob}. Keyin panelda (Sozlamalar) o'zgartirish mumkin.\n")
    kamera = Kamera(javob)
    kamera.isit()
    return kamera
