"""SmartWork — sozlamalar.

Ish vaqti, tushlik, ogohlantirish chegaralari va kamera raqamlari endi PANELDAN o'zgartiriladi
(Sozlamalar bo'limi). Bu yerdagi qiymatlar — faqat birinchi ishga tushirish uchun standart qiymatlar.
Telegram token kabi maxfiy narsalar bu yerda emas, `.env` faylida turadi (.env.example ga qarang).
"""
import os
from pathlib import Path

# ---------------------------------------------------------------- Papkalar (odatda o'zgartirilmaydi)
PAPKA = Path(__file__).resolve().parent
DATA = PAPKA / "data"                  # baza va rasmlar shu yerda (maxfiy papka — hech kimga bermang)
BAZA_FAYLI = DATA / "smartwork.db"
RASMLAR = DATA / "rasmlar"             # xodimlarning ro'yxatga olish rasmi
DALILLAR = DATA / "dalillar"           # ogohlantirish rasmlari (yuzlar xiralashtirilgan)
ZONALAR_FAYLI = DATA / "zonalar.json"  # ish joyi kamerasidagi o'rindiqlar
MODELLAR = PAPKA / "models"

# ---------------------------------------------------------------- Ish vaqti
ISH_BOSHLANISHI = "09:00"
ISH_TUGASHI = "17:00"
TUSHLIK = ("13:00", "14:00")      # tushlikda "joyida yo'q" ogohlantirishi bo'lmaydi
KECHIKISH_IMTIYOZI = 5             # daqiqa: 09:05 gacha kelsa — "o'z vaqtida"
KELMADI_DAQIQA = 15                # ish boshlanib 15 daqiqa o'tsa, kelmaganlar "kelmadi" bo'ladi
ISH_KUNLARI = [0, 1, 2, 3, 4]      # 0 = dushanba ... 5 = shanba, 6 = yakshanba

# ---------------------------------------------------------------- 1-kamera: eshikdagi yuz tanish
# 0 — noutbukning o'z kamerasi, 1 — USB kamera, IP kamera uchun: "rtsp://login:parol@192.168.1.10:554/stream1"
KIRISH_KAMERA = 0
# "aralash" — eshikda bitta kamera: birinchi ko'rinish = keldi, keyingisi = chiqdi, yana keyingisi = keldi ...
# "kirish" / "chiqish" — kirish va chiqish uchun alohida ikki kamera bo'lsa (har biri uchun alohida oyna ochiladi)
KIRISH_REJIMI = "aralash"
TANISH_CHEGARASI = 0.40            # 0..1: qanchalik o'xshash bo'lsa "tanildi" (xato tanisa — oshiring, tanimasa — kamaytiring)
QAYTA_YOZMASLIK = 1800             # sekund (30 daqiqa): shu vaqt ichida qayta qarasa — "Siz tasdiqlangansiz", yozilmaydi

# ---------------------------------------------------------------- 2-kamera: ish joyi nazorati
ISH_JOYI_KAMERA = 1
YOQ_DAQIQA = 10                    # o'rindiq shuncha daqiqa bo'sh tursa — ogohlantirish
TELEFON_SEKUND = 60                # telefon shuncha sekund qo'lda bo'lsa — ogohlantirish
HARAKATSIZ_DAQIQA = 15             # shuncha daqiqa umuman qimirlamasa — ogohlantirish (0 = o'chiq)
YOLO_MODEL = "yolov8s.pt"          # birinchi ishga tushishda internetdan o'zi yuklanadi (~22 MB).
                                   # Tepadagi kamerada mayda odamlarni yaxshiroq topadi; kompyuter sekin bo'lsa — "yolov8n.pt"

# ---------------------------------------------------------------- Veb-panel
PANEL_HOST = "127.0.0.1"           # ofisdagi boshqa kompyuterlardan ochish uchun "0.0.0.0"
PANEL_PORT = 8000


# ---------------------------------------------------------------- .env faylini o'qish (o'zgartirmang)
def _env_oqi() -> None:
    fayl = PAPKA / ".env"
    if not fayl.exists():
        return
    for qator in fayl.read_text(encoding="utf-8").splitlines():
        qator = qator.strip()
        if qator and not qator.startswith("#") and "=" in qator:
            kalit, qiymat = qator.split("=", 1)
            os.environ.setdefault(kalit.strip(), qiymat.strip().strip('"'))


_env_oqi()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")      # ixtiyoriy: ogohlantirishlar Telegramga ham boradi
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
