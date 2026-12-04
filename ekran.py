"""Eshik kamerasining ekrani: o'rtada skaner ramkasi, tepada soat, pastda holat kartasi.

Bu fayl faqat chizish bilan shug'ullanadi — yuz tanish mantig'i kirish_kamera.py da.
Matnlar Pillow orqali Plus Jakarta Sans shriftida (static/fonts) yoziladi.
"""
from __future__ import annotations

import math
from datetime import datetime

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import sozlamalar as S

BOY = 720                               # ekran balandligi; eni kameraning o'z nisbatidan olinadi (qirqilmaydi)
SHRIFTLAR = S.PAPKA / "static" / "fonts"
OYLAR = ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr",
         "dekabr"]
HAFTA = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]


def _bgr(hex_rang: str) -> tuple[int, int, int]:
    h = hex_rang.lstrip("#")
    return int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)


def _rgb(hex_rang: str) -> tuple[int, int, int]:
    b, g, r = _bgr(hex_rang)
    return r, g, b


# Har bir holatning rangi: (asosiy rang, sarlavha, izoh)
HOLATLAR = {
    "kutish":     "#E2E8F0",   # oq — kutyapmiz
    "markaz":     "#E2E8F0",
    "uzoq":       "#FBBF24",   # sariq — yaqinroq keling
    "tekshirish": "#818CF8",   # indigo — tekshirilmoqda
    "keldi":      "#34D399",   # yashil — xush kelibsiz
    "kechikdi":   "#FBBF24",   # sariq — kechikdi
    "chiqdi":     "#818CF8",   # indigo — xayr
    "allaqachon": "#7DD3FC",   # moviy
    "tanilmadi":  "#F87171",   # qizil — tanilmadi
    "tugagan":    "#F87171",   # qizil — ish vaqti tugagan
}


def _shrift(nomi: str, olcham: int, qalinlik: int | None = None) -> ImageFont.FreeTypeFont:
    try:
        f = ImageFont.truetype(str(SHRIFTLAR / nomi), olcham)
        if qalinlik is not None:
            try:
                f.set_variation_by_axes([qalinlik] + [100] * (len(f.get_variation_axes()) - 1))
            except Exception:
                pass
        return f
    except OSError:
        return ImageFont.load_default(olcham)


class Ekran:
    def __init__(self, kamera_eni: int, kamera_boyi: int) -> None:
        self.boy = BOY
        self.en = round(BOY * kamera_eni / kamera_boyi)  # kamera kadri butunligicha ko'rinadi
        f = "PlusJakartaSans.ttf"
        self.logo = _shrift(f, 26, 800)
        self.soat = _shrift(f, 40, 700)
        self.sana = _shrift(f, 18, 500)
        self.sarlavha = _shrift(f, 34, 800)
        self.izoh = _shrift(f, 20, 500)
        self.kichik = _shrift(f, 15, 600)

        # Skaner ramkasi — ekran markazida, bosh shakliga mos (eni < bo'yi)
        rh = int(BOY * 0.50)
        rw = int(rh * 0.78)
        cx, cy = self.en // 2, int(BOY * 0.45)
        self.ramka = (cx - rw // 2, cy - rh // 2, cx + rw // 2, cy + rh // 2)

        # Ramka tashqarisini xiralashtirish uchun yumshoq niqob (bir marta hisoblanadi)
        x1, y1, x2, y2 = self.ramka
        niqob = np.zeros((self.boy, self.en), np.uint8)
        _yumaloq_tola(niqob, x1, y1, x2, y2, 34, 255)
        self._niqob = (cv2.GaussianBlur(niqob, (0, 0), 6).astype(np.float32) / 255.0)[..., None]
        self._tus = np.full((self.boy, self.en, 3), _bgr("#0B1220"), np.float32)

    # ------------------------------------------------------------ kadrni ekranga moslash
    def moslash(self, kadr: np.ndarray) -> np.ndarray:
        """Kamera kadrini ekran o'lchamiga keltiradi (nisbat saqlanadi, hech narsa qirqilmaydi)."""
        if kadr.shape[1] != self.en or kadr.shape[0] != self.boy:
            kadr = cv2.resize(kadr, (self.en, self.boy))
        return kadr

    def tekshir(self, yuz) -> str:
        """Yuz ramka ichidami: "ok" yoki "tashqarida". Juda uzoqdagi mayda yuzlar hisobga olinmaydi."""
        x1, y1, x2, y2 = self.ramka
        x, y, w, h = (float(v) for v in yuz[:4])
        cx, cy = x + w / 2, y + h / 2
        if x1 < cx < x2 and y1 < cy < y2 and w >= 0.22 * (x2 - x1):
            return "ok"
        return "tashqarida"

    # ------------------------------------------------------------ chizish
    def chiz(self, rasm: np.ndarray, holat: str, sarlavha: str, izoh: str = "", jarayon: float = 0.0,
             nuqtalar=None, t: float = 0.0) -> np.ndarray:
        """rasm — ko'zgu ko'rinishidagi kadr (1280x720). Tayyor ekran tasvirini qaytaradi."""
        rang = _bgr(HOLATLAR.get(holat, "#E2E8F0"))
        x1, y1, x2, y2 = self.ramka
        natija_holati = holat in ("keldi", "kechikdi", "chiqdi", "allaqachon", "tanilmadi", "tugagan")

        # 1) Ramka tashqarisi xira va binafsha tusda, ichi — tiniq
        asl = rasm.astype(np.float32)
        xira = asl * 0.32 + self._tus * 0.45
        ekran = (asl * self._niqob + xira * (1 - self._niqob)).astype(np.uint8)

        # 2) Natija bo'lsa — ramka ichiga rangli yengil parda
        if natija_holati:
            ich = ekran[y1:y2, x1:x2]
            parda = np.full_like(ich, rang)
            cv2.addWeighted(parda, 0.16, ich, 0.84, 0, ich)

        # 3) Skanerlovchi chiziq (tepa-past yuradi)
        if not natija_holati:
            self._skaner_chizigi(ekran, rang, t)

        # 4) Yuz nuqtalari (tekshirish paytida)
        if nuqtalar is not None and holat == "tekshirish":
            for px, py in nuqtalar:
                cv2.circle(ekran, (int(px), int(py)), 5, rang, -1, cv2.LINE_AA)
                cv2.circle(ekran, (int(px), int(py)), 9, rang, 1, cv2.LINE_AA)

        # 5) Ramka burchaklari (porlovchi)
        puls = 1.0 + (0.35 * math.sin(t * 8) if natija_holati else 0.15 * math.sin(t * 3))
        self._burchaklar(ekran, rang, puls)

        # 6) Tekshirish jarayoni — ramka ostida chiziq
        if holat == "tekshirish":
            ox1, ox2, oy = x1 + 30, x2 - 30, y2 + 18
            cv2.line(ekran, (ox1, oy), (ox2, oy), (90, 80, 75), 6, cv2.LINE_AA)
            cv2.line(ekran, (ox1, oy), (int(ox1 + (ox2 - ox1) * min(1.0, jarayon)), oy), rang, 6, cv2.LINE_AA)

        # 7) Natija nishoni — ramka tepasida doira (✓ yoki ✕)
        if natija_holati:
            self._nishon(ekran, holat, rang, ((x1 + x2) // 2, y1))

        # 8) Tepa panel va pastki karta (yumaloq, yarim shaffof)
        _yumaloq_shaffof(ekran, 0, 0, self.en, 84, 0, _bgr("#0B1220"), 0.55)
        yarim = min(330, int(self.en * 0.42))
        kx1, kx2 = self.en // 2 - yarim, self.en // 2 + yarim
        ky1, ky2 = y2 + 40, y2 + 40 + (112 if izoh else 80)
        _yumaloq_shaffof(ekran, kx1, ky1, kx2, ky2, 20, _bgr("#FFFFFF"), 0.95)
        cv2.rectangle(ekran, (kx1 + 22, ky1 + 22), (kx1 + 27, ky2 - 22), _bgr(HOLATLAR["tekshirish"]) if holat in ("kutish", "markaz") else rang, -1, cv2.LINE_AA)

        # 9) Matnlar (Pillow)
        hozir = datetime.now()
        pil = Image.fromarray(cv2.cvtColor(ekran, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil)
        d.text((36, 42), "SmartWork", font=self.logo, fill=(255, 255, 255), anchor="lm")
        d.text((self.en - 36, 30), hozir.strftime("%H:%M:%S"), font=self.soat, fill=(255, 255, 255), anchor="rm")
        d.text((self.en - 36, 66), f"{hozir.day}-{OYLAR[hozir.month]}, {HAFTA[hozir.weekday()]}",
               font=self.sana, fill=(180, 190, 210), anchor="rm")
        matn_x = kx1 + 50
        if izoh:
            d.text((matn_x, ky1 + 40), sarlavha, font=self.sarlavha, fill=_rgb("#111827"), anchor="lm")
            d.text((matn_x, ky1 + 82), izoh, font=self.izoh, fill=_rgb("#6B7280"), anchor="lm")
        else:
            d.text((matn_x, (ky1 + ky2) // 2), sarlavha, font=self.sarlavha, fill=_rgb("#111827"), anchor="lm")
        d.text((self.en - 24, self.boy - 18), "Chiqish: Q", font=self.kichik, fill=(150, 160, 180), anchor="rm")
        return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)

    def _skaner_chizigi(self, ekran, rang, t) -> None:
        x1, y1, x2, y2 = self.ramka
        h = y2 - y1
        y = int(y1 + 14 + (0.5 + 0.5 * math.sin(t * 2.4)) * (h - 28))
        a, b = max(y1, y - 26), min(y2, y + 26)
        bolak = ekran[a:b, x1 + 10:x2 - 10].astype(np.float32)
        masofa = np.abs(np.arange(a, b) - y)[:, None, None]
        alfa = np.exp(-(masofa / 9.0) ** 2) * 0.55
        bolak = bolak * (1 - alfa) + np.array(rang, np.float32) * alfa
        ekran[a:b, x1 + 10:x2 - 10] = bolak.astype(np.uint8)
        cv2.line(ekran, (x1 + 16, y), (x2 - 16, y), (255, 255, 255), 1, cv2.LINE_AA)

    def _burchaklar(self, ekran, rang, puls) -> None:
        x1, y1, x2, y2 = self.ramka
        # porlash: kichik qatlamda chizib, xiralashtirib, qo'shamiz (tez ishlaydi)
        k = 4
        nur = np.zeros((self.boy // k, self.en // k, 3), np.uint8)
        _burchak_chiz(nur, x1 // k, y1 // k, x2 // k, y2 // k, 64 // k, 34 // k, rang, max(2, int(4 * puls)))
        nur = cv2.resize(cv2.GaussianBlur(nur, (0, 0), 4 * puls), (self.en, self.boy))
        cv2.add(ekran, nur, ekran)
        # yupqa ramka chizig'i va tiniq burchaklar
        _yumaloq_chiziq(ekran, x1, y1, x2, y2, 34, (255, 255, 255), 1)
        _burchak_chiz(ekran, x1, y1, x2, y2, 64, 34, rang, 6)

    @staticmethod
    def _nishon(ekran, holat, rang, markaz) -> None:
        cx, cy = markaz
        cv2.circle(ekran, (cx, cy), 36, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(ekran, (cx, cy), 31, rang, -1, cv2.LINE_AA)
        oq = (255, 255, 255)
        if holat in ("tanilmadi", "tugagan"):
            cv2.line(ekran, (cx - 11, cy - 11), (cx + 11, cy + 11), oq, 6, cv2.LINE_AA)
            cv2.line(ekran, (cx + 11, cy - 11), (cx - 11, cy + 11), oq, 6, cv2.LINE_AA)
        else:
            cv2.polylines(ekran, [np.array([(cx - 14, cy + 1), (cx - 4, cy + 11), (cx + 15, cy - 10)])], False, oq, 6,
                          cv2.LINE_AA)


# ================================================================ Yordamchi chizish funksiyalari
def _yumaloq_tola(img, x1, y1, x2, y2, r, rang) -> None:
    """To'ldirilgan yumaloq burchakli to'rtburchak."""
    cv2.rectangle(img, (x1 + r, y1), (x2 - r, y2), rang, -1)
    cv2.rectangle(img, (x1, y1 + r), (x2, y2 - r), rang, -1)
    for cx, cy in ((x1 + r, y1 + r), (x2 - r, y1 + r), (x1 + r, y2 - r), (x2 - r, y2 - r)):
        cv2.circle(img, (cx, cy), r, rang, -1, cv2.LINE_AA)


def _yumaloq_shaffof(img, x1, y1, x2, y2, r, rang, alfa) -> None:
    """Yarim shaffof yumaloq to'rtburchak (faqat o'sha joyni o'zgartiradi)."""
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(img.shape[1], x2), min(img.shape[0], y2)
    bolak = img[y1:y2, x1:x2]
    niqob = np.zeros(bolak.shape[:2], np.uint8)
    if r:
        _yumaloq_tola(niqob, 0, 0, x2 - x1 - 1, y2 - y1 - 1, r, 255)
    else:
        niqob[:] = 255
    a = (niqob.astype(np.float32) / 255.0 * alfa)[..., None]
    img[y1:y2, x1:x2] = (bolak * (1 - a) + np.array(rang, np.float32) * a).astype(np.uint8)


def _yumaloq_chiziq(img, x1, y1, x2, y2, r, rang, qalinlik) -> None:
    cv2.line(img, (x1 + r, y1), (x2 - r, y1), rang, qalinlik, cv2.LINE_AA)
    cv2.line(img, (x1 + r, y2), (x2 - r, y2), rang, qalinlik, cv2.LINE_AA)
    cv2.line(img, (x1, y1 + r), (x1, y2 - r), rang, qalinlik, cv2.LINE_AA)
    cv2.line(img, (x2, y1 + r), (x2, y2 - r), rang, qalinlik, cv2.LINE_AA)
    for (cx, cy), burchak in (((x1 + r, y1 + r), 180), ((x2 - r, y1 + r), 270), ((x2 - r, y2 - r), 0),
                              ((x1 + r, y2 - r), 90)):
        cv2.ellipse(img, (cx, cy), (r, r), burchak, 0, 90, rang, qalinlik, cv2.LINE_AA)


def _burchak_chiz(img, x1, y1, x2, y2, uzunlik, r, rang, qalinlik) -> None:
    """Skaner burchaklari: har burchakda yoy + ikki qisqa chiziq."""
    for (cx, cy), burchak, (dx, dy) in (((x1 + r, y1 + r), 180, (1, 1)), ((x2 - r, y1 + r), 270, (-1, 1)),
                                        ((x2 - r, y2 - r), 0, (-1, -1)), ((x1 + r, y2 - r), 90, (1, -1))):
        cv2.ellipse(img, (cx, cy), (r, r), burchak, 0, 90, rang, qalinlik, cv2.LINE_AA)
        bx = cx - dx * r   # vertikal chiziq x
        by = cy - dy * r   # gorizontal chiziq y
        cv2.line(img, (cx, by), (cx + dx * uzunlik, by), rang, qalinlik, cv2.LINE_AA)
        cv2.line(img, (bx, cy), (bx, cy + dy * uzunlik), rang, qalinlik, cv2.LINE_AA)
