"""Yuzni topish va tanish — OpenCV ning o'z modellari bilan (YuNet + SFace, Apache-2.0 — tijoratda ham bepul).

Qanday ishlaydi:
  1. YuNet kadrda yuzni topadi (to'rtburchak + ko'z, burun, og'iz nuqtalari).
  2. SFace yuzni 128 ta sondan iborat "iz"ga aylantiradi. Bir odamning izlari bir-biriga yaqin bo'ladi.
  3. Kameradagi iz bazadagi har bir xodim izi bilan solishtiriladi (0..1). Eng o'xshashi chegaradan yuqori
     bo'lsa — tanildi.
"""
from __future__ import annotations

import cv2
import numpy as np

import sozlamalar as S

YUNET = S.MODELLAR / "face_detection_yunet_2023mar.onnx"
SFACE = S.MODELLAR / "face_recognition_sface_2021dec.onnx"
MIN_YUZ = 60  # piksel: bundan kichik yuz tanish uchun yaroqsiz


def _norm(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32).ravel()
    return v / (np.linalg.norm(v) + 1e-9)


class YuzTanish:
    def __init__(self) -> None:
        for fayl in (YUNET, SFACE):
            if not fayl.exists():
                raise FileNotFoundError(f"Model topilmadi: {fayl}. models/ papkasini tekshiring (README).")
        self._topuvchi = cv2.FaceDetectorYN.create(str(YUNET), "", (320, 320), 0.75, 0.3, 50)
        self._taniydigan = cv2.FaceRecognizerSF.create(str(SFACE), "")
        self._olcham = (0, 0)

    def yuzlar(self, kadr: np.ndarray) -> list[np.ndarray]:
        """Kadrdagi yuzlar, kattasi birinchi. Har biri: [x, y, w, h, 10 ta nuqta, ishonch]."""
        h, w = kadr.shape[:2]
        if (w, h) != self._olcham:
            self._topuvchi.setInputSize((w, h))
            self._olcham = (w, h)
        _, topilgan = self._topuvchi.detect(kadr)
        if topilgan is None:
            return []
        return sorted(topilgan, key=lambda q: q[2] * q[3], reverse=True)

    def iz(self, kadr: np.ndarray, yuz: np.ndarray) -> np.ndarray:
        """Yuzni 128 ta songa aylantiradi."""
        tekislangan = self._taniydigan.alignCrop(kadr, yuz)
        return _norm(self._taniydigan.feature(tekislangan))

    def rasmdan_iz(self, rasm: np.ndarray) -> tuple[np.ndarray | None, str]:
        """Ro'yxatga olish rasmi: aynan bitta, yetarlicha katta yuz bo'lishi kerak."""
        rasm = kichrayt(rasm, 1280)
        yuzlar = self.yuzlar(rasm)
        if not yuzlar:
            return None, "rasmda yuz topilmadi"
        if len(yuzlar) > 1 and yuzlar[1][2] * yuzlar[1][3] > 0.3 * yuzlar[0][2] * yuzlar[0][3]:
            return None, "rasmda bir nechta odam bor — faqat bitta xodim tushsin"
        if min(yuzlar[0][2], yuzlar[0][3]) < MIN_YUZ:
            return None, "yuz juda kichik — yaqinroqdan suratga oling"
        return self.iz(rasm, yuzlar[0]), ""

    def xiralashtir(self, kadr: np.ndarray) -> np.ndarray:
        """Kadrdagi barcha yuzlarni xiralashtiradi (ogohlantirish rasmlari uchun)."""
        natija = kadr.copy()
        h, w = kadr.shape[:2]
        for y in self.yuzlar(kadr):
            x, yy, fw, fh = (int(v) for v in y[:4])
            q = int(0.25 * max(fw, fh))  # yuz atrofini ham qamraymiz
            x1, y1, x2, y2 = max(0, x - q), max(0, yy - q), min(w, x + fw + q), min(h, yy + fh + q)
            if x2 > x1 and y2 > y1:
                natija[y1:y2, x1:x2] = cv2.GaussianBlur(natija[y1:y2, x1:x2], (0, 0), 25)
        return natija


def solishtir(iz: np.ndarray, galereya: list[tuple[int, str, np.ndarray]]) -> tuple[int | None, str, float]:
    """Eng o'xshash xodim: (id, ism, ball 0..1). Galereya bo'sh bo'lsa — (None, "", 0)."""
    if not galereya:
        return None, "", 0.0
    ballar = [float(np.dot(iz, g)) for _, _, g in galereya]
    i = int(np.argmax(ballar))
    return galereya[i][0], galereya[i][1], ballar[i]


def ortacha_iz(izlar: list[np.ndarray]) -> np.ndarray:
    """Bir necha rasmdan bitta umumiy iz (aniqroq tanish uchun)."""
    return _norm(np.mean(np.stack(izlar), axis=0))


def kichrayt(rasm: np.ndarray, eng_katta: int) -> np.ndarray:
    h, w = rasm.shape[:2]
    k = eng_katta / max(h, w)
    return cv2.resize(rasm, (int(w * k), int(h * k))) if k < 1 else rasm
