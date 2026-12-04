"""1-KAMERA: eshikda turadi, xodimni yuzidan taniydi va "keldi" / "ketdi" ni yozadi.

Ekran o'rtasida skaner ramkasi bor: xodimning yuzi ramka ichiga tushsa — tekshiriladi.
Tanilsa ramka yashil bo'ladi va "Xush kelibsiz!" chiqadi. Ramkadan tashqaridagi odamlar hisobga olinmaydi.

Ishga tushirish:   python kirish_kamera.py
To'liq ekran:      python kirish_kamera.py --toliq
Boshqa kamera:     python kirish_kamera.py --kamera 1
Ikki kamera:       python kirish_kamera.py --rejim kirish --kamera 0   va   ... --rejim chiqish --kamera 1
Oynasiz (server):  python kirish_kamera.py --oynasiz
To'xtatish: oynada Q tugmasi yoki Ctrl+C.
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta

import cv2

import baza
import sozlamalar as S
import xabar
from ekran import Ekran
from kamera import kamerani_och
from yuz import YuzTanish, solishtir

TASDIQ_SEKUND = 0.6      # bir odam shuncha vaqt uzluksiz tanilsa — yoziladi (tasodifiy xatoni kamaytiradi)
TANILMADI_SEKUND = 1.5   # shuncha vaqt tanilmasa — "Tanilmadi" chiqadi
NATIJA_SEKUND = 3.5      # natija ekranda qancha turadi
OYNA = "SmartWork - eshik kamerasi"


def kechikish_daqiqasi(vaqt: datetime) -> int:
    q = baza.qoidalar()
    boshi = datetime.combine(vaqt.date(), datetime.strptime(q["ISH_BOSHLANISHI"], "%H:%M").time())
    if vaqt > boshi + timedelta(minutes=q["KECHIKISH_IMTIYOZI"]):
        return int((vaqt - boshi).total_seconds() // 60)
    return 0


def yozib_qoy(xodim_id: int, ism: str, ball: float, rejim: str) -> tuple[str, str, str]:
    """Tanilgan xodimni bazaga yozadi. Qaytaradi: (holat, sarlavha, izoh) — ekranda ko'rsatish uchun."""
    hozir = datetime.now()
    soat, qisqa = hozir.strftime("%H:%M"), ism.split()[0]
    q = baza.qoidalar()
    otishlar = baza.bugungi_otishlar(xodim_id)
    keldi = next((o["vaqt"][11:16] for o in otishlar if o["yonalish"] == "kirish"), None)
    oxirgi = otishlar[-1] if otishlar else None
    yonalish = ("chiqish" if oxirgi and oxirgi["yonalish"] == "kirish" else "kirish") if rejim == "aralash" else rejim

    # 1) Yaqinda qayd etilgan yoki allaqachon shu holatda — qayta yozmaymiz
    if oxirgi:
        oraliq = (hozir - datetime.strptime(oxirgi["vaqt"], baza.VAQT)).total_seconds()
        if oraliq < S.QAYTA_YOZMASLIK or (rejim != "aralash" and oxirgi["yonalish"] == yonalish):
            if oxirgi["yonalish"] == "kirish":
                return "allaqachon", f"Siz tasdiqlangansiz, {qisqa}", f"Bugun {keldi} da kelgansiz"
            return "allaqachon", f"Siz tasdiqlangansiz, {qisqa}", f"Chiqish {oxirgi['vaqt'][11:16]} da qayd etilgan"

    # 2) Chiqish
    if yonalish == "chiqish":
        baza.otish_yoz(xodim_id, "chiqish", ball, hozir)
        print(f"{soat}  CHIQDI  {ism}")
        return "chiqdi", f"Xayr, {qisqa}!", f"Chiqish {soat} da qayd etildi"

    # 3) Ish vaqti tugagandan keyin kelish hisobga olinmaydi
    tugash = datetime.combine(hozir.date(), datetime.strptime(q["ISH_TUGASHI"], "%H:%M").time())
    if hozir >= tugash:
        print(f"{soat}  ISH VAQTI TUGAGAN  {ism} — kirish yozilmadi")
        return "tugagan", f"Ish vaqti {q['ISH_TUGASHI']} da tugagan", "Bugungi kelish hisobga olinmadi"

    # 4) Kirish
    baza.otish_yoz(xodim_id, "kirish", ball, hozir)
    if keldi:  # bugun oldin kelgan, tashqariga chiqib qaytdi
        print(f"{soat}  QAYTDI  {ism}")
        return "keldi", f"Siz tasdiqlangansiz, {qisqa}", f"Qaytib kirdingiz {soat} · bugun {keldi} da kelgansiz"
    kech = kechikish_daqiqasi(hozir)
    if kech:
        print(f"{soat}  KELDI   {ism}  (kechikish {baza.vaqt_matni(kech)})")
        matn = f"{ism} {soat} da keldi — {baza.vaqt_matni(kech)} kechikdi."
        baza.ogoh_boshla(xodim_id, "kechikdi", matn, hozir)
        xabar.yubor(matn)
        return "kechikdi", f"Xush kelibsiz, {qisqa}!", f"Kirish {soat} · {baza.vaqt_matni(kech)} kechikdingiz"
    print(f"{soat}  KELDI   {ism}")
    return "keldi", f"Xush kelibsiz, {qisqa}!", f"Kirish {soat} · o‘z vaqtida"


def main() -> None:
    ap = argparse.ArgumentParser(description="Eshik kamerasi: yuz orqali davomat")
    ap.add_argument("--kamera", default=None, help="0, 1 ... yoki rtsp://... (berilmasa — paneldagi sozlama)")
    ap.add_argument("--rejim", default=S.KIRISH_REJIMI, choices=["aralash", "kirish", "chiqish"])
    ap.add_argument("--toliq", action="store_true", help="to'liq ekran (terminal/kiosk uchun)")
    ap.add_argument("--oynasiz", action="store_true", help="oyna ochmasdan ishlash")
    a = ap.parse_args()

    baza.tayyorla()
    a.kamera = a.kamera if a.kamera is not None else baza.qoida("KIRISH_KAMERA")
    tanish = YuzTanish()
    galereya, belgi = baza.galereya(), baza.galereya_belgisi()
    print(f"Bazada {len(galereya)} ta xodim. Rejim: {a.rejim}. Kamera: {a.kamera}")
    if not galereya:
        print("Diqqat: bazada xodim yo'q. Panelda «Xodimlar» → «Yangi xodim» orqali rasm bilan qo'shing.")

    kamera = kamerani_och(a.kamera, "Eshik kamerasi", "KIRISH_KAMERA")
    birinchi = kamera.oqi()
    ekran = Ekran(birinchi.shape[1], birinchi.shape[0])  # kamera nisbati saqlanadi (masalan 4:3 → 960x720)
    if not a.oynasiz:
        cv2.namedWindow(OYNA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(OYNA, ekran.en, ekran.boy)
        if a.toliq:
            cv2.setWindowProperty(OYNA, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    nomzod, nomzod_boshi = None, 0.0                    # hozir tanilayotgan odam va qachondan beri
    notanish_boshi = None
    natija = None                                       # (holat, sarlavha, izoh, qachongacha)
    tekshirildi = time.time()

    while True:
        kadr = ekran.moslash(kamera.oqi())
        t = time.time()

        if t - tekshirildi > 10:  # panelda xodim qo'shilgan/o'chirilgan bo'lsa — qayta yuklaymiz
            tekshirildi = t
            if baza.galereya_belgisi() != belgi:
                galereya, belgi = baza.galereya(), baza.galereya_belgisi()
                print(f"Xodimlar ro'yxati yangilandi: {len(galereya)} ta")

        holat, sarlavha, izoh, jarayon, nuqtalar = "kutish", "Boshingizni ramka ichiga olib keling", "", 0.0, None

        if natija and t < natija[3]:
            holat, sarlavha, izoh = natija[:3]
        else:
            natija = None
            yuzlar = tanish.yuzlar(kadr)
            joyi = ekran.tekshir(yuzlar[0]) if yuzlar else None
            if joyi != "ok":
                nomzod, notanish_boshi = None, None
            else:
                yuz = yuzlar[0]
                nuqtalar = [(ekran.en - 1 - yuz[4 + 2 * i], yuz[5 + 2 * i]) for i in range(5)]  # ko'zgu uchun
                xodim_id, ism, ball = solishtir(tanish.iz(kadr, yuz), galereya)
                holat, sarlavha, izoh = "tekshirish", "Tekshirilmoqda…", "Qimirlamay turing"
                if xodim_id is not None and ball >= S.TANISH_CHEGARASI:
                    notanish_boshi = None
                    if nomzod != xodim_id:
                        nomzod, nomzod_boshi = xodim_id, t
                    jarayon = (t - nomzod_boshi) / TASDIQ_SEKUND
                    if jarayon >= 1:
                        natija = (*yozib_qoy(xodim_id, ism, ball, a.rejim), t + NATIJA_SEKUND)
                        nomzod = None
                else:
                    nomzod = None
                    notanish_boshi = notanish_boshi or t
                    jarayon = (t - notanish_boshi) / TANILMADI_SEKUND
                    if jarayon >= 1:
                        natija = ("tanilmadi", "Tanilmadi", "Qaytadan qarang yoki administratorga murojaat qiling",
                                  t + 2.5)
                        notanish_boshi = None

        if a.oynasiz:
            continue
        rasm = ekran.chiz(cv2.flip(kadr, 1), holat, sarlavha, izoh, jarayon, nuqtalar, t)
        cv2.imshow(OYNA, rasm)
        tugma = cv2.waitKey(1) & 0xFF
        if tugma in (ord("q"), ord("Q"), 27) or cv2.getWindowProperty(OYNA, cv2.WND_PROP_VISIBLE) < 1:
            break

    kamera.yop()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("To'xtatildi.")
