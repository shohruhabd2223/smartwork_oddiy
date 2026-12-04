"""2-KAMERA: ish joyini kuzatadi — odamni ramka bilan kuzatib boradi va yuzidan taniydi.

Qanday ishlaydi:
  • YOLO kadrdagi har bir odamni (tanasini) topadi, dastur uni ramka bilan kuzatib boradi.
  • Odamning yuzi ko'ringan zahoti bazadagi xodimlar bilan solishtiriladi:
        tanildi  → yashil ramka: "Shohruh · ishlayapti";
        tanilmadi → qizil ramka: "Begona".
  • Tanilgandan keyin yuz ko'rinmasa ham (orqasi o'girilgan bo'lsa ham) tana kuzatiladi, ism yo'qolmaydi.
  • Xodim kameradan chiqib ketsa — darhol "ish joyida emas" bo'ladi va taymer boshlanadi.
    YOQ_DAQIQA (standart 10) ichida qaytmasa — adminga ogohlantirish (panel + Telegram).
  • Qo'lida telefon uzoq tursa yoki uzoq qimirlamasa — ham ogohlantirish.
Ish vaqtidan tashqarida va tushlikda ogohlantirish yuborilmaydi (holat ekranda baribir ko'rinadi).

Ishga tushirish:  python ish_joyi_kamera.py           (sinov uchun: --sinov — ish vaqtiga qaramaydi)
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field
from datetime import datetime

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import baza
import sozlamalar as S
import xabar
from kamera import kamerani_och
from yuz import YuzTanish, solishtir

ODAM, TELEFON = 0, 67           # YOLO (COCO) sinf raqamlari
KADR_OLCHAMI = 960               # kadrning katta tomoni shunga keltiriladi
YOLO_OLCHAM = 640                # YOLO kirish o'lchami (tepadagi uzoq kamera uchun 960 qiling — sekinroq, aniqroq)
ODAM_ISHONCH = 0.35              # odam shuncha ishonch bilan topilsa — hisobga olinadi
ANIQLANISH_SEKUND = 3            # yangi odamning yuzi shuncha vaqt ichida ko'rinmasa — "Begona"
YOQOTISH_SEKUND = 1.0            # odam shuncha vaqt topilmasa — kameradan chiqdi deb hisoblanadi
QAYTA_BOGLASH_SEKUND = 6         # yo'qolgan xodim joyida shu vaqt ichida yangi odam paydo bo'lsa — o'sha xodim
YUZ_QAYTA_TEKSHIRISH = 3         # tanilgan odamning yuzi har necha soniyada qayta tekshiriladi
TELEFON_UZILISH = 5              # telefon 5 s ko'rinmasa — telefonni qo'ydi deb hisoblanadi
HARAKAT_CHEGARASI = 0.004        # odam qutisidagi piksellarning 0,4% i o'zgarsa — "qimirladi"
OYNA = "SmartWork - ish joyi kamerasi (chiqish: Q)"


# ================================================================ Telefon qoidalari (Hamidulla prototipidan)
def telefon_haqiqiymi(telefon, odam) -> bool:
    """YOLO har "telefon"ni ham to'g'ri topmaydi. Telefon odam ichida, mos o'lcham va shaklda bo'lishi kerak."""
    tx1, ty1, tx2, ty2 = telefon
    ox1, oy1, ox2, oy2 = odam
    cx, cy = (tx1 + tx2) / 2, (ty1 + ty2) / 2
    if not (ox1 <= cx <= ox2 and oy1 <= cy <= oy2):
        return False
    tw, th, ow, oh = tx2 - tx1, ty2 - ty1, ox2 - ox1, oy2 - oy1
    if tw < 10 or th < 10:
        return False
    maydon = (tw * th) / max(1.0, ow * oh)
    shakl = max(tw, th) / max(1.0, min(tw, th))
    pastda = (cy - oy1) / max(1.0, oh) > 0.88   # oyoq qismida — telefon emas
    return 0.0015 <= maydon <= 0.14 and 1.1 <= shakl <= 5.5 and not pastda


def _iou(a, b) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    kesishma = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    birlashma = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - kesishma
    return kesishma / birlashma if birlashma > 0 else 0.0


def _markaz(q):
    return (q[0] + q[2]) / 2, (q[1] + q[3]) / 2


def _yaqinmi(a, b) -> bool:
    """Ikki quti bir joydami (markazlar orasi qutining yarim diagonalidan kichik)."""
    (ax, ay), (bx, by) = _markaz(a), _markaz(b)
    diag = ((b[2] - b[0]) ** 2 + (b[3] - b[1]) ** 2) ** 0.5
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5 < 0.5 * diag


# ================================================================ Kuzatilayotgan odam va xodim holati
@dataclass
class Trek:
    """Kadrda kuzatilayotgan bitta odam (tanasi)."""
    id: int
    quti: tuple
    birinchi: float
    oxirgi: float
    xodim_id: int | None = None
    yuz_tekshirildi: float = 0.0
    begona: bool = False          # yuzi ko'rindi, lekin bazada yo'q
    telefon_boshi: float | None = None
    oxirgi_telefon: float = 0.0
    oxirgi_harakat: float = 0.0
    oldingi_kulrang: np.ndarray | None = None

    def holati(self, t: float) -> str:
        if self.xodim_id is not None:
            return "tanildi"
        if self.begona or t - self.birinchi > ANIQLANISH_SEKUND:
            return "begona"
        return "aniqlanmoqda"


@dataclass
class Xodim:
    id: int
    ism: str
    trek: Trek | None = None
    korilgan: bool = False                    # bugun shu kamerada ko'ringanmi
    yoqolgan: float | None = None             # qachondan beri ko'rinmayapti
    oxirgi_quti: tuple | None = None
    holat: str = "ko'rinmadi"
    davom: float = 0.0                        # hozirgi holat necha soniyadan beri
    ochiq: dict = field(default_factory=dict)  # ochiq ogohlantirishlar: turi → id


class Kuzatuvchi:
    """Odamlarni kadrdan kadrga kuzatadi, yuzidan taniydi va har bir xodim holatini hisoblaydi."""

    def __init__(self, tanish: YuzTanish) -> None:
        self.tanish = tanish
        self.treklar: dict[int, Trek] = {}
        self.xodimlar: dict[int, Xodim] = {}
        self.galereya: list = []
        self._keyingi_id = 1
        self._oxirgi_t: float | None = None
        self.boshlandi = time.time()
        self.xodimlarni_yangila()

    def xodimlarni_yangila(self) -> None:
        self.galereya = baza.galereya()
        faol = {x["id"]: x["ism"] for x in baza.xodimlar()}
        for xid, ism in faol.items():
            self.xodimlar.setdefault(xid, Xodim(xid, ism)).ism = ism
        for xid in list(self.xodimlar):
            if xid not in faol:
                self.xodimlar.pop(xid)
        for tr in self.treklar.values():
            if tr.xodim_id is not None and tr.xodim_id not in self.xodimlar:
                tr.xodim_id = None

    # ------------------------------------------------------------ 1) treklarni yangilash
    def _treklash(self, t: float, odamlar: list) -> None:
        bosh = set(self.treklar)
        juftlar = sorted(((_iou(tr.quti, q), tid, i) for tid, tr in self.treklar.items() for i, q in enumerate(odamlar)),
                         reverse=True)
        band_q = set()
        for iou, tid, i in juftlar:
            if iou < 0.25 or tid not in bosh or i in band_q:
                continue
            self.treklar[tid].quti, self.treklar[tid].oxirgi = odamlar[i], t
            bosh.discard(tid)
            band_q.add(i)
        for i, q in enumerate(odamlar):
            if i not in band_q:
                tr = Trek(self._keyingi_id, q, t, t, oxirgi_harakat=t)
                self.treklar[tr.id] = tr
                self._keyingi_id += 1
                self._qayta_bogla(tr, t)
        for tid in list(self.treklar):  # uzoq ko'rinmagan treklar — kameradan chiqdi
            tr = self.treklar[tid]
            if t - tr.oxirgi > YOQOTISH_SEKUND:
                if tr.xodim_id in self.xodimlar:
                    x = self.xodimlar[tr.xodim_id]
                    x.trek, x.yoqolgan, x.oxirgi_quti = None, tr.oxirgi, tr.quti
                del self.treklar[tid]

    def _qayta_bogla(self, tr: Trek, t: float) -> None:
        """Xodim bir lahzaga to'silib qolgan bo'lsa — o'sha joyda paydo bo'lgan odam o'sha xodim."""
        for x in self.xodimlar.values():
            if (x.trek is None and x.yoqolgan is not None and x.oxirgi_quti is not None
                    and t - x.yoqolgan < QAYTA_BOGLASH_SEKUND and _yaqinmi(tr.quti, x.oxirgi_quti)):
                self._bogla(tr, x)
                return

    def _bogla(self, tr: Trek, x: Xodim) -> None:
        if x.trek is not None and x.trek is not tr:
            x.trek.xodim_id = None  # bir xodim — bitta odam
        if tr.xodim_id is not None and tr.xodim_id != x.id and tr.xodim_id in self.xodimlar:
            avvalgi = self.xodimlar[tr.xodim_id]  # avval boshqa xodim deb o'ylangan edi
            avvalgi.trek, avvalgi.yoqolgan, avvalgi.oxirgi_quti = None, tr.oxirgi, tr.quti
        tr.xodim_id, tr.begona = x.id, False
        x.trek, x.korilgan, x.yoqolgan = tr, True, None

    # ------------------------------------------------------------ 2) yuzni tanish
    def _yuzlarni_tanish(self, t: float, kadr) -> None:
        kerak = [tr for tr in self.treklar.values()
                 if tr.oxirgi == t and (tr.xodim_id is None or t - tr.yuz_tekshirildi > YUZ_QAYTA_TEKSHIRISH)]
        if not kerak or not self.galereya:
            return
        for yuz in self.tanish.yuzlar(kadr):
            if min(yuz[2], yuz[3]) < 36:
                continue
            cx, cy = yuz[0] + yuz[2] / 2, yuz[1] + yuz[3] / 2
            ichida = [tr for tr in kerak if tr.quti[0] <= cx <= tr.quti[2] and tr.quti[1] <= cy <= tr.quti[3]]
            if not ichida:
                continue
            tr = min(ichida, key=lambda r: (r.quti[2] - r.quti[0]) * (r.quti[3] - r.quti[1]))
            xid, _, ball = solishtir(self.tanish.iz(kadr, yuz), self.galereya)
            tr.yuz_tekshirildi = t
            if xid is not None and ball >= S.TANISH_CHEGARASI and xid in self.xodimlar:
                self._bogla(tr, self.xodimlar[xid])
            elif tr.xodim_id is None:
                tr.begona = True
            elif ball < S.TANISH_CHEGARASI - 0.1:  # yuz aniq boshqa odamniki — xodim bu yerda emas
                x = self.xodimlar.get(tr.xodim_id)
                if x is not None:
                    x.trek, x.yoqolgan, x.oxirgi_quti = None, t, tr.quti
                tr.xodim_id, tr.begona = None, True

    # ------------------------------------------------------------ 3) telefon va harakat
    @staticmethod
    def _telefon_va_harakat(tr: Trek, t: float, kadr, telefonlar: list) -> None:
        if any(telefon_haqiqiymi(f, tr.quti) for f in telefonlar):
            if tr.telefon_boshi is None or t - tr.oxirgi_telefon > TELEFON_UZILISH:
                tr.telefon_boshi = t
            tr.oxirgi_telefon = t
        elif tr.telefon_boshi is not None and t - tr.oxirgi_telefon > TELEFON_UZILISH:
            tr.telefon_boshi = None
        x1, y1, x2, y2 = (int(v) for v in tr.quti)
        bolak = kadr[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if bolak.size == 0:
            return
        kulrang = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(bolak, (64, 128)), cv2.COLOR_BGR2GRAY), (5, 5), 0)
        if tr.oldingi_kulrang is not None and float(np.mean(cv2.absdiff(kulrang, tr.oldingi_kulrang) > 18)) >= HARAKAT_CHEGARASI:
            tr.oxirgi_harakat = t
        tr.oldingi_kulrang = kulrang

    # ------------------------------------------------------------ asosiy qadam
    def yangila(self, t: float, kadr, odamlar: list, telefonlar: list, ish_vaqti: bool, ofisda: dict):
        """Qaytaradi: (voqealar, vaqtlar). voqealar: [(amal, xodim, turi, boshlangan)], vaqtlar: {id: (joyida, yo'q, tel)}."""
        dt = 0.0 if self._oxirgi_t is None else min(t - self._oxirgi_t, 5.0)
        self._oxirgi_t = t
        self._treklash(t, odamlar)
        self._yuzlarni_tanish(t, kadr)
        for tr in self.treklar.values():
            if tr.oxirgi == t:
                self._telefon_va_harakat(tr, t, kadr, telefonlar)

        q = baza.qoidalar()
        voqealar, vaqtlar = [], {}
        for x in self.xodimlar.values():
            of = ofisda.get(x.id)
            tel = har = 0.0
            if x.trek is not None:
                tr = x.trek
                tel = t - tr.telefon_boshi if tr.telefon_boshi is not None else 0.0
                har = t - tr.oxirgi_harakat
                if tel > 0:
                    x.holat, x.davom = "telefonda", tel
                elif q["HARAKATSIZ_DAQIQA"] > 0 and har >= q["HARAKATSIZ_DAQIQA"] * 60:
                    x.holat, x.davom = "harakatsiz", har
                else:
                    x.holat, x.davom = "ishlayapti", 0.0
            elif of is False:
                x.holat, x.davom = "ofisda emas", 0.0
            elif x.korilgan or of is True:
                boshi = x.yoqolgan if x.yoqolgan is not None else self.boshlandi
                x.holat, x.davom = "ish joyida emas", t - boshi
            else:
                x.holat, x.davom = "ko'rinmadi", 0.0

            nazorat = ish_vaqti
            shartlar = {
                "yoq": nazorat and x.holat == "ish joyida emas" and x.davom >= q["YOQ_DAQIQA"] * 60,
                "telefon": nazorat and tel >= q["TELEFON_SEKUND"],
                "harakatsiz": nazorat and x.trek is not None and q["HARAKATSIZ_DAQIQA"] > 0
                              and har >= q["HARAKATSIZ_DAQIQA"] * 60,
            }
            boshlar = {"yoq": t - x.davom, "telefon": t - tel, "harakatsiz": t - har}
            for turi, bor in shartlar.items():
                if bor and turi not in x.ochiq:
                    voqealar.append(("boshla", x, turi, boshlar[turi]))
                elif not bor and turi in x.ochiq:
                    voqealar.append(("tugat", x, turi, None))
            if ish_vaqti:
                vaqtlar[x.id] = (dt if x.trek is not None else 0.0,
                                 dt if x.holat == "ish joyida emas" else 0.0,
                                 dt if tel > 0 else 0.0)
        return voqealar, vaqtlar


# ================================================================ Ekran
def olchamla(kadr):
    """Kadrni katta tomoni KADR_OLCHAMI bo'ladigan qilib kattalashtiradi yoki kichraytiradi."""
    h, w = kadr.shape[:2]
    k = KADR_OLCHAMI / max(h, w)
    return kadr if abs(k - 1) < 0.01 else cv2.resize(kadr, (round(w * k), round(h * k)))


def _mmss(sek: float) -> str:
    sek = int(sek)
    return f"{sek // 3600}:{sek // 60 % 60:02d}:{sek % 60:02d}" if sek >= 3600 else f"{sek // 60:02d}:{sek % 60:02d}"


def _shrift(olcham: int, qalinlik: int):
    try:
        sh = ImageFont.truetype(str(S.PAPKA / "static" / "fonts" / "PlusJakartaSans.ttf"), olcham)
        try:
            sh.set_variation_by_axes([qalinlik])
        except Exception:
            pass
        return sh
    except OSError:
        return ImageFont.load_default(olcham)


class KuzatuvEkrani:
    RANG = {"ishlayapti": (34, 197, 94), "telefonda": (245, 158, 11), "harakatsiz": (168, 85, 247),
            "begona": (239, 68, 68), "aniqlanmoqda": (234, 179, 8), "ish joyida emas": (239, 68, 68),
            "ofisda emas": (148, 163, 184), "ko'rinmadi": (148, 163, 184)}
    NOMI = {"ishlayapti": "Ishlayapti", "telefonda": "Telefonda", "harakatsiz": "Harakatsiz",
            "ish joyida emas": "Ish joyida emas", "ofisda emas": "Ofisda emas", "ko'rinmadi": "Bugun ko‘rinmadi"}

    def __init__(self) -> None:
        self.ism = _shrift(19, 800)
        self.holat = _shrift(16, 600)
        self.sarlavha = _shrift(20, 800)
        self.kichik = _shrift(15, 700)

    def _yorliq(self, d, x, y, rang, qator1, qator2, en_chegara):
        w = max(d.textlength(qator1, font=self.ism), d.textlength(qator2, font=self.holat)) + 22
        x = max(0, min(x, en_chegara - w))
        y = max(46, y - 52)
        d.rounded_rectangle([x, y, x + w, y + 50], 9, fill=rang + (245,))
        d.text((x + 11, y + 5), qator1, font=self.ism, fill=(255, 255, 255))
        d.text((x + 11, y + 28), qator2, font=self.holat, fill=(255, 255, 255))

    def chiz(self, kadr, k: Kuzatuvchi, t: float, ish_vaqti: bool, sinov: bool):
        q = baza.qoidalar()
        rasm = Image.fromarray(cv2.cvtColor(kadr, cv2.COLOR_BGR2RGB)).convert("RGBA")
        qatlam = Image.new("RGBA", rasm.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(qatlam)
        en, boy = rasm.size

        # 1) Kadrdagi odamlar — ramka odamning izidan yuradi
        for tr in k.treklar.values():
            if t - tr.oxirgi > 0.6:   # hozir ko'rinmayapti (bir lahza to'silgan)
                continue
            x1, y1, x2, y2 = tr.quti
            hol = tr.holati(t)
            if hol == "tanildi":
                x = k.xodimlar[tr.xodim_id]
                rang = self.RANG.get(x.holat, self.RANG["ishlayapti"])
                qator1 = x.ism
                qator2 = self.NOMI.get(x.holat, x.holat)
                if x.holat in ("telefonda", "harakatsiz"):
                    qator2 += f" · {_mmss(x.davom)}"
            elif hol == "begona":
                rang, qator1, qator2 = self.RANG["begona"], "Begona", "Bazada yo‘q"
            else:
                rang, qator1, qator2 = self.RANG["aniqlanmoqda"], "Aniqlanmoqda…", "Yuzingizni ko‘rsating"
            d.rounded_rectangle([x1, y1, x2, y2], 12, fill=rang + (22,), outline=rang + (255,), width=4)
            self._yorliq(d, x1, y1, rang, qator1, qator2, en)

        # 2) Tepa panel: sarlavha, sonlar, soat
        d.rectangle([0, 0, en, 44], fill=(11, 18, 32, 215))
        d.text((16, 22), "SmartWork · ish joyi", font=self.sarlavha, fill=(255, 255, 255), anchor="lm")
        ishda = sum(1 for x in k.xodimlar.values() if x.trek is not None)
        yoq = sum(1 for x in k.xodimlar.values() if x.holat == "ish joyida emas")
        begona = sum(1 for tr in k.treklar.values() if t - tr.oxirgi <= 0.6 and tr.holati(t) == "begona")
        xx = 16 + d.textlength("SmartWork · ish joyi", font=self.sarlavha) + 18
        for matn, rang, son in (("Ishlayapti", self.RANG["ishlayapti"], ishda), ("Ish joyida emas", self.RANG["ish joyida emas"], yoq),
                                ("Begona", self.RANG["begona"], begona)):
            if not son:
                continue
            m = f"{matn}: {son}"
            tw = d.textlength(m, font=self.kichik) + 18
            if xx + tw > en - 100:
                break
            d.rounded_rectangle([xx, 10, xx + tw, 34], 12, fill=rang + (240,))
            d.text((xx + 9, 22), m, font=self.kichik, fill=(255, 255, 255), anchor="lm")
            xx += tw + 6
        d.text((en - 14, 22), datetime.now().strftime("%H:%M:%S"), font=self.sarlavha, fill=(255, 255, 255), anchor="rm")

        # 3) Pastda: kadrda ko'rinmayotgan xodimlar ro'yxati
        royxat = [x for x in k.xodimlar.values() if x.trek is None and x.holat in ("ish joyida emas", "ofisda emas")]
        y = boy - 14 - (40 if (sinov or not ish_vaqti) else 0)
        for x in sorted(royxat, key=lambda r: -r.davom)[:6]:
            matn = f"{x.ism} — {self.NOMI[x.holat]}"
            if x.holat == "ish joyida emas":
                matn += f" · {_mmss(x.davom)}"
                qoldi = q["YOQ_DAQIQA"] * 60 - x.davom
                matn += " · adminga xabar berildi" if "yoq" in x.ochiq else (
                    f" · xabargacha {_mmss(qoldi)}" if ish_vaqti else "")
            rang = self.RANG[x.holat]
            tw = d.textlength(matn, font=self.holat) + 26
            d.rounded_rectangle([12, y - 32, 12 + tw, y], 10, fill=(11, 18, 32, 220))
            d.ellipse([22, y - 21, 32, y - 11], fill=rang + (255,))
            d.text((40, y - 16), matn, font=self.holat, fill=(255, 255, 255), anchor="lm")
            y -= 38

        if sinov or not ish_vaqti:
            izoh = "SINOV REJIMI — ish vaqti hisobga olinmaydi" if sinov else "Ish vaqtidan tashqari — ogohlantirish yuborilmaydi"
            tw = d.textlength(izoh, font=self.kichik) + 24
            d.rounded_rectangle([(en - tw) / 2, boy - 40, (en + tw) / 2, boy - 10], 14, fill=(11, 18, 32, 225))
            d.text((en / 2, boy - 25), izoh, font=self.kichik, fill=(255, 255, 255), anchor="mm")

        rasm = Image.alpha_composite(rasm, qatlam).convert("RGB")
        return cv2.cvtColor(np.asarray(rasm), cv2.COLOR_RGB2BGR)


# ================================================================ Yordamchilar
def ish_vaqtimi(hozir: datetime) -> bool:
    soat = hozir.strftime("%H:%M")
    q = baza.qoidalar()
    return (hozir.weekday() in q["ISH_KUNLARI"] and q["ISH_BOSHLANISHI"] <= soat < q["ISH_TUGASHI"]
            and not (q["TUSHLIK_BOSHI"] <= soat < q["TUSHLIK_OXIRI"]))


def ogoh_matni(x: Xodim, turi: str, boshi: float) -> str:
    davom = time.time() - boshi
    return {
        "yoq": f"{x.ism} {baza.vaqt_matni(max(1, int(davom // 60)))} dan beri ish joyida emas (kamerada ko‘rinmayapti).",
        "telefon": f"{x.ism} {int(davom)} soniyadan beri telefonda.",
        "harakatsiz": f"{x.ism} {baza.vaqt_matni(max(1, int(davom // 60)))} dan beri qimirlamayapti "
                      f"(charchagan yoki tobi yo‘q bo‘lishi mumkin).",
    }[turi]


# ================================================================ Kuzatish
def kuzatish(kamera, oynasiz: bool, sinov: bool = False) -> None:
    if not baza.galereya():
        print("Bazada yuz rasmi bor xodim yo'q. Avval panelda xodim qo'shing (Xodimlar → Yangi xodim).")
        return
    print("YOLO modeli yuklanmoqda (birinchi marta internetdan yuklab olinadi)...")
    from ultralytics import YOLO
    model = YOLO(S.YOLO_MODEL)
    tanish = YuzTanish()
    k = Kuzatuvchi(tanish)
    korinish = KuzatuvEkrani()
    print(f"Kuzatilmoqda: {', '.join(x.ism for x in k.xodimlar.values())}. Oynada Q — chiqish.")
    if not oynasiz:
        cv2.namedWindow(OYNA, cv2.WINDOW_AUTOSIZE)   # 1:1 — matnlar tiniq ko'rinadi

    oxirgi_saqlash = oxirgi_ofis = oxirgi_baza = 0.0
    ofisda: dict = {}
    yigilgan: dict[int, list] = {}

    while True:
        kadr = olchamla(kamera.oqi())
        t = time.time()
        hozir = datetime.now()
        ish_vaqti = sinov or ish_vaqtimi(hozir)

        if t - oxirgi_baza > 15:   # panelda xodim qo'shilgan/o'chirilgan bo'lsa
            oxirgi_baza = t
            k.xodimlarni_yangila()
        if t - oxirgi_ofis > 30:   # eshik kamerasidan: kim bugun ofisda
            oxirgi_ofis = t
            ofisda = {} if sinov else {xid: baza.ofisdami(xid) for xid in k.xodimlar}

        natija = model(kadr, classes=[ODAM, TELEFON], conf=ODAM_ISHONCH, imgsz=YOLO_OLCHAM, verbose=False)[0]
        odamlar, telefonlar = [], []
        for quti, sinf, ishonch in zip(natija.boxes.xyxy.tolist(), natija.boxes.cls.tolist(), natija.boxes.conf.tolist()):
            if int(sinf) == ODAM:
                odamlar.append(tuple(quti))
            elif ishonch >= 0.45:
                telefonlar.append(quti)

        voqealar, vaqtlar = k.yangila(t, kadr, odamlar, telefonlar, ish_vaqti, ofisda)
        for xid, v in vaqtlar.items():
            yig = yigilgan.setdefault(xid, [0.0, 0.0, 0.0])
            for i in range(3):
                yig[i] += v[i]
        for amal, x, turi, boshi in voqealar:
            if amal == "boshla":
                matn = ogoh_matni(x, turi, boshi)
                ogoh_id = baza.ogoh_boshla(x.id, turi, matn, datetime.fromtimestamp(boshi))
                x.ochiq[turi] = ogoh_id
                rasm = tanish.xiralashtir(kadr)
                fayl = S.DALILLAR / f"{ogoh_id}.jpg"
                cv2.imwrite(str(fayl), rasm)
                baza.ogoh_rasm(ogoh_id, fayl.name)
                print(f"{hozir:%H:%M}  OGOHLANTIRISH  {matn}")
                xabar.yubor(matn, str(fayl))
            else:
                baza.ogoh_tugat(x.ochiq.pop(turi))

        if t - oxirgi_saqlash >= 5:  # bazaga har 5 soniyada yozamiz
            oxirgi_saqlash = t
            for x in k.xodimlar.values():
                joyida, yoq, tel = yigilgan.pop(x.id, (0.0, 0.0, 0.0))
                baza.ish_joyi_yangila(x.id, x.holat, joyida, yoq, tel)

        if oynasiz:
            continue
        cv2.imshow(OYNA, korinish.chiz(kadr, k, t, ish_vaqti, sinov))
        if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27) or cv2.getWindowProperty(OYNA, cv2.WND_PROP_VISIBLE) < 1:
            break
    cv2.destroyAllWindows()


def main() -> None:
    ap = argparse.ArgumentParser(description="Ish joyi kamerasi")
    ap.add_argument("--kamera", default=None, help="0, 1 ... yoki rtsp://... (berilmasa — paneldagi sozlama)")
    ap.add_argument("--oynasiz", action="store_true")
    ap.add_argument("--sinov", action="store_true", help="sinov: ish vaqtiga qaramay ogohlantirishlar ishlaydi")
    a = ap.parse_args()
    baza.tayyorla()
    kamera = kamerani_och(a.kamera if a.kamera is not None else baza.qoida("ISH_JOYI_KAMERA"),
                          "Ish joyi kamerasi", "ISH_JOYI_KAMERA")
    try:
        kuzatish(kamera, a.oynasiz, a.sinov)
    finally:
        kamera.yop()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("To'xtatildi.")
