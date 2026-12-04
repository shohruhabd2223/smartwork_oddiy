"""Ma'lumotlar bazasi (SQLite): jadvallar va davomat hisob-kitobi.

Uchala dastur (panel, kirish kamerasi, ish joyi kamerasi) bitta `data/smartwork.db` faylidan foydalanadi.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta

import numpy as np

import sozlamalar as S

VAQT = "%Y-%m-%d %H:%M:%S"

JADVALLAR = """
CREATE TABLE IF NOT EXISTS adminlar (
    id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL, parol TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS xodimlar (
    id INTEGER PRIMARY KEY, ism TEXT NOT NULL, lavozim TEXT DEFAULT '',
    yuz BLOB,                 -- yuzning raqamli izi (128 ta son), rasmning o'zi emas
    rasm TEXT,                -- data/rasmlar ichidagi fayl nomi
    faol INTEGER DEFAULT 1, qoshilgan TEXT
);
CREATE TABLE IF NOT EXISTS otishlar (     -- eshikdan har bir o'tish: kirish yoki chiqish
    id INTEGER PRIMARY KEY, xodim_id INTEGER NOT NULL, vaqt TEXT NOT NULL,
    yonalish TEXT NOT NULL, ball REAL
);
CREATE INDEX IF NOT EXISTS otishlar_vaqt ON otishlar(vaqt);
CREATE TABLE IF NOT EXISTS ish_joyi (     -- ish joyi kamerasi: bugungi holat va jamlangan vaqtlar
    xodim_id INTEGER, sana TEXT, holat TEXT, yangilandi TEXT,
    joyida_sek REAL DEFAULT 0, yoq_sek REAL DEFAULT 0, telefon_sek REAL DEFAULT 0,
    PRIMARY KEY (xodim_id, sana)
);
CREATE TABLE IF NOT EXISTS ogohlantirishlar (
    id INTEGER PRIMARY KEY, xodim_id INTEGER, turi TEXT, matn TEXT,
    boshlandi TEXT, tugadi TEXT, rasm TEXT, korildi INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ogoh_vaqt ON ogohlantirishlar(boshlandi);
CREATE TABLE IF NOT EXISTS sozlamalar (   -- paneldan o'zgartiriladigan sozlamalar
    kalit TEXT PRIMARY KEY, qiymat TEXT
);
"""


# ================================================================ Ulanish
def ulan() -> sqlite3.Connection:
    S.DATA.mkdir(exist_ok=True)
    con = sqlite3.connect(S.BAZA_FAYLI, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")  # panel va kameralar bir vaqtda yoza olsin
    return con


def _oqi(sql: str, args=()) -> list[sqlite3.Row]:
    with closing(ulan()) as con:
        return con.execute(sql, args).fetchall()


def _bitta(sql: str, args=()):
    qatorlar = _oqi(sql, args)
    return qatorlar[0] if qatorlar else None


def _yoz(sql: str, args=()) -> int:
    with closing(ulan()) as con, con:
        return con.execute(sql, args).lastrowid


def tayyorla() -> None:
    """Papka va jadvallarni yaratadi (bor bo'lsa — tegmaydi)."""
    for p in (S.DATA, S.RASMLAR, S.DALILLAR):
        p.mkdir(parents=True, exist_ok=True)
    with closing(ulan()) as con, con:
        con.executescript(JADVALLAR)


def vaqt_matni(daqiqa: int) -> str:
    """679 → "11 soat 19 daqiqa", 45 → "45 daqiqa"."""
    soat, daq = divmod(int(daqiqa), 60)
    if not soat:
        return f"{daq} daqiqa"
    return f"{soat} soat" + (f" {daq} daqiqa" if daq else "")


def hozir_str(t: datetime | None = None) -> str:
    return (t or datetime.now()).strftime(VAQT)


# ================================================================ Sozlamalar (paneldagi "Sozlamalar" sahifasi)
STANDART = {  # bazada hali saqlanmagan bo'lsa — sozlamalar.py dagi qiymat
    "ISH_BOSHLANISHI": S.ISH_BOSHLANISHI, "ISH_TUGASHI": S.ISH_TUGASHI,
    "TUSHLIK_BOSHI": S.TUSHLIK[0], "TUSHLIK_OXIRI": S.TUSHLIK[1],
    "KECHIKISH_IMTIYOZI": S.KECHIKISH_IMTIYOZI, "KELMADI_DAQIQA": S.KELMADI_DAQIQA, "ISH_KUNLARI": S.ISH_KUNLARI,
    "YOQ_DAQIQA": S.YOQ_DAQIQA, "TELEFON_SEKUND": S.TELEFON_SEKUND, "HARAKATSIZ_DAQIQA": S.HARAKATSIZ_DAQIQA,
    "KIRISH_KAMERA": str(S.KIRISH_KAMERA), "ISH_JOYI_KAMERA": str(S.ISH_JOYI_KAMERA),
}
_kesh: tuple[float, dict] = (0.0, {})


def qoidalar() -> dict:
    """Amaldagi sozlamalar. 5 soniya keshlanadi — paneldagi o'zgarish kameralarga ham o'zi yetib boradi."""
    global _kesh
    if time.time() - _kesh[0] < 5:
        return _kesh[1]
    q = dict(STANDART)
    try:
        for r in _oqi("SELECT kalit, qiymat FROM sozlamalar"):
            if r["kalit"] in q:
                q[r["kalit"]] = json.loads(r["qiymat"])
    except sqlite3.OperationalError:  # jadval hali yaratilmagan
        pass
    _kesh = (time.time(), q)
    return q


def qoida(nomi: str):
    return qoidalar()[nomi]


def qoidalarni_saqla(yangi: dict) -> None:
    global _kesh
    with closing(ulan()) as con, con:
        for kalit, qiymat in yangi.items():
            con.execute("INSERT INTO sozlamalar (kalit, qiymat) VALUES (?, ?) "
                        "ON CONFLICT (kalit) DO UPDATE SET qiymat = excluded.qiymat", (kalit, json.dumps(qiymat)))
    _kesh = (0.0, {})


# ================================================================ Adminlar
def admin_bormi() -> bool:
    return _bitta("SELECT 1 FROM adminlar LIMIT 1") is not None


def admin_ol(login: str):
    return _bitta("SELECT * FROM adminlar WHERE login = ?", (login,))


def admin_yarat(login: str, parol_hash: str) -> int:
    return _yoz("INSERT INTO adminlar (login, parol) VALUES (?, ?)", (login, parol_hash))


def admin_parol_ozgartir(login: str, parol_hash: str) -> None:
    _yoz("UPDATE adminlar SET parol = ? WHERE login = ?", (parol_hash, login))


# ================================================================ Xodimlar
def xodimlar(faqat_faol: bool = True) -> list[sqlite3.Row]:
    sql = "SELECT * FROM xodimlar" + (" WHERE faol = 1" if faqat_faol else "") + " ORDER BY ism"
    return _oqi(sql)


def xodim(xodim_id: int):
    return _bitta("SELECT * FROM xodimlar WHERE id = ?", (xodim_id,))


def xodim_qosh(ism: str, lavozim: str, yuz: np.ndarray) -> int:
    return _yoz("INSERT INTO xodimlar (ism, lavozim, yuz, qoshilgan) VALUES (?, ?, ?, ?)",
                (ism, lavozim, yuz.astype(np.float32).tobytes(), hozir_str()))


def xodim_tahrirla(xodim_id: int, ism: str, lavozim: str) -> None:
    _yoz("UPDATE xodimlar SET ism = ?, lavozim = ? WHERE id = ?", (ism, lavozim, xodim_id))


def xodim_yuz(xodim_id: int, yuz: np.ndarray) -> None:
    _yoz("UPDATE xodimlar SET yuz = ? WHERE id = ?", (yuz.astype(np.float32).tobytes(), xodim_id))


def xodim_rasm(xodim_id: int, fayl: str) -> None:
    _yoz("UPDATE xodimlar SET rasm = ? WHERE id = ?", (fayl, xodim_id))


def xodim_ochir(xodim_id: int) -> None:
    """Xodim ishdan ketdi: yuz izi va rasm o'chiriladi, davomat tarixi qoladi."""
    qator = xodim(xodim_id)
    if qator and qator["rasm"]:
        (S.RASMLAR / qator["rasm"]).unlink(missing_ok=True)
    _yoz("UPDATE xodimlar SET faol = 0, yuz = NULL, rasm = NULL WHERE id = ?", (xodim_id,))


def galereya() -> list[tuple[int, str, np.ndarray]]:
    """Kamera tanishi uchun: (id, ism, yuz izi) ro'yxati."""
    return [(r["id"], r["ism"], np.frombuffer(r["yuz"], dtype=np.float32))
            for r in _oqi("SELECT id, ism, yuz FROM xodimlar WHERE faol = 1 AND yuz IS NOT NULL")]


def galereya_belgisi() -> str:
    """Xodimlar ro'yxati o'zgarganini bilish uchun (kamera bazani qayta yuklaydi)."""
    r = _bitta("SELECT COUNT(*) AS n, COALESCE(SUM(id * faol), 0) AS s, "
               "COALESCE(SUM(LENGTH(yuz)), 0) AS y FROM xodimlar")
    return f"{r['n']}-{r['s']}-{r['y']}"


# ================================================================ Eshikdan o'tishlar
def otish_yoz(xodim_id: int, yonalish: str, ball: float | None = None, vaqt: datetime | None = None) -> None:
    _yoz("INSERT INTO otishlar (xodim_id, vaqt, yonalish, ball) VALUES (?, ?, ?, ?)",
         (xodim_id, hozir_str(vaqt), yonalish, ball))


def _kun_otishlari(sana: date, xodim_id: int | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM otishlar WHERE vaqt >= ? AND vaqt < ?"
    args: list = [f"{sana} 00:00:00", f"{sana + timedelta(days=1)} 00:00:00"]
    if xodim_id is not None:
        sql += " AND xodim_id = ?"
        args.append(xodim_id)
    return _oqi(sql + " ORDER BY vaqt", args)


def bugungi_otishlar(xodim_id: int) -> list[sqlite3.Row]:
    return _kun_otishlari(date.today(), xodim_id)


def keyingi_yonalish(xodim_id: int) -> str:
    """Bitta kamera ("aralash") rejimi: bugun oxirgisi kirish bo'lsa — endi chiqish, aks holda kirish."""
    bugungi = _kun_otishlari(date.today(), xodim_id)
    return "chiqish" if bugungi and bugungi[-1]["yonalish"] == "kirish" else "kirish"


def bugun_kelganmi(xodim_id: int) -> bool:
    return any(o["yonalish"] == "kirish" for o in _kun_otishlari(date.today(), xodim_id))


def ofisdami(xodim_id: int) -> bool | None:
    """True — ofisda, False — kelmagan yoki chiqib ketgan, None — bugun eshik kamerasi umuman ishlamagan."""
    if not _kun_otishlari(date.today()):
        return None
    bugungi = _kun_otishlari(date.today(), xodim_id)
    return bool(bugungi) and bugungi[-1]["yonalish"] == "kirish"


# ================================================================ Ish joyi
def ish_joyi_yangila(xodim_id: int, holat: str, joyida: float = 0, yoq: float = 0, telefon: float = 0) -> None:
    _yoz("""INSERT INTO ish_joyi (xodim_id, sana, holat, yangilandi, joyida_sek, yoq_sek, telefon_sek)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (xodim_id, sana) DO UPDATE SET holat = excluded.holat, yangilandi = excluded.yangilandi,
              joyida_sek = joyida_sek + excluded.joyida_sek, yoq_sek = yoq_sek + excluded.yoq_sek,
              telefon_sek = telefon_sek + excluded.telefon_sek""",
         (xodim_id, str(date.today()), holat, hozir_str(), joyida, yoq, telefon))


# ================================================================ Ogohlantirishlar
OGOH_NOMLARI = {"yoq": "Joyida yo‘q", "telefon": "Telefonda", "harakatsiz": "Harakatsiz", "kechikdi": "Kechikdi"}


def ogoh_boshla(xodim_id: int, turi: str, matn: str, boshlandi: datetime | None = None) -> int:
    return _yoz("INSERT INTO ogohlantirishlar (xodim_id, turi, matn, boshlandi) VALUES (?, ?, ?, ?)",
                (xodim_id, turi, matn, hozir_str(boshlandi)))


def ogoh_tugat(ogoh_id: int) -> None:
    _yoz("UPDATE ogohlantirishlar SET tugadi = ? WHERE id = ? AND tugadi IS NULL", (hozir_str(), ogoh_id))


def ogoh_rasm(ogoh_id: int, fayl: str) -> None:
    _yoz("UPDATE ogohlantirishlar SET rasm = ? WHERE id = ?", (fayl, ogoh_id))


def ogoh(ogoh_id: int):
    return _bitta("SELECT * FROM ogohlantirishlar WHERE id = ?", (ogoh_id,))


def ogohlantirishlar(sana: date) -> list[dict]:
    qatorlar = _oqi("""SELECT o.*, x.ism FROM ogohlantirishlar o LEFT JOIN xodimlar x ON x.id = o.xodim_id
                       WHERE o.boshlandi >= ? AND o.boshlandi < ? ORDER BY o.boshlandi DESC""",
                    (f"{sana} 00:00:00", f"{sana + timedelta(days=1)} 00:00:00"))
    natija = []
    for r in qatorlar:
        d = dict(r)
        d["nomi"] = OGOH_NOMLARI.get(r["turi"], r["turi"])
        boshi = datetime.strptime(r["boshlandi"], VAQT)
        oxiri = datetime.strptime(r["tugadi"], VAQT) if r["tugadi"] else datetime.now()
        d["boshlandi_t"], d["tugadi_t"] = boshi, (oxiri if r["tugadi"] else None)
        d["davom_sek"] = (oxiri - boshi).total_seconds()
        natija.append(d)
    return natija


def korilmagan_soni() -> int:
    return _bitta("SELECT COUNT(*) AS n FROM ogohlantirishlar WHERE korildi = 0 AND boshlandi >= ?",
                  (f"{date.today()} 00:00:00",))["n"]


def hammasini_korildi() -> None:
    _yoz("UPDATE ogohlantirishlar SET korildi = 1 WHERE korildi = 0")


# ================================================================ Davomat hisobi
def _soat(matn: str) -> datetime:
    return datetime.strptime(matn, "%H:%M")


def ish_kunimi(sana: date) -> bool:
    return sana.weekday() in qoida("ISH_KUNLARI")


def _xodim_kuni(x, otishlar, sana: date, hozir: datetime, ish_joyi=None) -> dict:
    """Bitta xodimning bitta kuni: qachon keldi, kechikdimi, qachon ketdi, qancha ishladi."""
    q = qoidalar()
    boshi = datetime.combine(sana, _soat(q["ISH_BOSHLANISHI"]).time())
    oxiri = datetime.combine(sana, _soat(q["ISH_TUGASHI"]).time())
    vaqtlar = []
    for o in otishlar:
        t, y = datetime.strptime(o["vaqt"], VAQT), o["yonalish"]
        if y == "kirish" and t >= oxiri:
            continue            # ish vaqti tugagandan keyingi kelish hisobga olinmaydi
        if y == "chiqish" and not any(yy == "kirish" for _, yy in vaqtlar):
            continue            # kirishsiz chiqish — ma'nosiz
        vaqtlar.append((t, y))

    keldi = next((t for t, y in vaqtlar if y == "kirish"), None)
    oxirgi = vaqtlar[-1] if vaqtlar else None
    ketdi = oxirgi[0] if oxirgi and oxirgi[1] == "chiqish" else None

    # Ishlagan vaqt = har bir "kirish → chiqish" juftining yig'indisi
    ishlagan, ochiq = 0.0, None
    for t, y in vaqtlar:
        if y == "kirish" and ochiq is None:
            ochiq = t
        elif y == "chiqish" and ochiq is not None:
            ishlagan += (t - ochiq).total_seconds()
            ochiq = None
    if ochiq is not None and sana == hozir.date():  # hali ofisda — hozirgacha (ish tugashidan oshirmasdan)
        ishlagan += max(0.0, (min(hozir, oxiri) - ochiq).total_seconds())

    kech = int((keldi - boshi).total_seconds() // 60) if keldi and keldi > boshi + timedelta(
        minutes=q["KECHIKISH_IMTIYOZI"]) else 0
    erta = int((oxiri - ketdi).total_seconds() // 60) if ketdi and ketdi < oxiri else 0

    qoshilgan = x["qoshilgan"][:10] if "qoshilgan" in x.keys() and x["qoshilgan"] else None
    if keldi is None:
        if qoshilgan and str(sana) < qoshilgan:
            holat = "oldin"     # xodim hali tizimga qo'shilmagan edi — kelmadi deb hisoblanmaydi
        elif not ish_kunimi(sana):
            holat = "dam"
        elif sana > hozir.date() or (sana == hozir.date() and hozir < boshi + timedelta(minutes=q["KELMADI_DAQIQA"])):
            holat = "kutilmoqda"
        else:
            holat = "kelmadi"
    else:
        holat = "kechikdi" if kech else "vaqtida"

    ij = None
    if ish_joyi is not None:
        ij = dict(ish_joyi)
        yangilandi = datetime.strptime(ish_joyi["yangilandi"], VAQT)
        if sana == hozir.date() and hozir - yangilandi > timedelta(minutes=2):
            ij["holat"] = "kamera o‘chiq"

    return {
        "id": x["id"], "ism": x["ism"], "lavozim": x["lavozim"], "rasm": x["rasm"], "sana": sana,
        "keldi": keldi, "ketdi": ketdi, "ofisda": bool(oxirgi and oxirgi[1] == "kirish"),
        "kech_daq": kech, "erta_daq": erta, "ishlagan_sek": ishlagan,
        "chiqish_yoq": ochiq is not None and sana < hozir.date(), "holat": holat, "ish_joyi": ij,
    }


def kun_hisoboti(sana: date, hozir: datetime | None = None) -> tuple[list[dict], dict]:
    """Bosh sahifa uchun: har bir xodimning shu kungi holati va umumiy sonlar."""
    hozir = hozir or datetime.now()
    otishlar: dict[int, list] = {}
    for o in _kun_otishlari(sana):
        otishlar.setdefault(o["xodim_id"], []).append(o)
    ish_joylari = {r["xodim_id"]: r for r in _oqi("SELECT * FROM ish_joyi WHERE sana = ?", (str(sana),))}

    qatorlar = [_xodim_kuni(x, otishlar.get(x["id"], []), sana, hozir, ish_joylari.get(x["id"]))
                for x in xodimlar()]
    jami = {
        "xodimlar": len(qatorlar),
        "keldi": sum(1 for q in qatorlar if q["keldi"]),
        "kechikdi": sum(1 for q in qatorlar if q["holat"] == "kechikdi"),
        "kelmadi": sum(1 for q in qatorlar if q["holat"] == "kelmadi"),
        "ofisda": sum(1 for q in qatorlar if q["ofisda"]),
    }
    return qatorlar, jami


def xodim_tarixi(xodim_id: int, kunlar: int = 30) -> list[dict]:
    """Xodim sahifasi: oxirgi N kun, eng yangisi tepada."""
    x = xodim(xodim_id)
    hozir = datetime.now()
    bugun = hozir.date()
    boshi = bugun - timedelta(days=kunlar - 1)
    hammasi = _oqi("SELECT * FROM otishlar WHERE xodim_id = ? AND vaqt >= ? ORDER BY vaqt",
                   (xodim_id, f"{boshi} 00:00:00"))
    ij = {r["sana"]: r for r in _oqi("SELECT * FROM ish_joyi WHERE xodim_id = ? AND sana >= ?",
                                     (xodim_id, str(boshi)))}
    natija = []
    for i in range(kunlar):
        sana = bugun - timedelta(days=i)
        kungi = [o for o in hammasi if o["vaqt"].startswith(str(sana))]
        natija.append(_xodim_kuni(x, kungi, sana, hozir, ij.get(str(sana))))
    return natija


def oy_hisoboti(yil: int, oy: int) -> list[dict]:
    """Oylik jamlanma: har bir xodim uchun kelgan, kechikkan, kelmagan kunlar va ishlagan soatlar."""
    hozir = datetime.now()
    boshi = date(yil, oy, 1)
    keyingi = date(yil + (oy == 12), oy % 12 + 1, 1)
    oxiri = min(keyingi - timedelta(days=1), hozir.date())
    hammasi = _oqi("SELECT * FROM otishlar WHERE vaqt >= ? AND vaqt < ? ORDER BY vaqt",
                   (f"{boshi} 00:00:00", f"{keyingi} 00:00:00"))
    ij_hammasi = _oqi("SELECT * FROM ish_joyi WHERE sana >= ? AND sana < ?", (str(boshi), str(keyingi)))

    natija = []
    for x in xodimlar():
        q = {"id": x["id"], "ism": x["ism"], "lavozim": x["lavozim"], "keldi": 0, "kechikdi": 0, "kech_daq": 0,
             "kelmadi": 0, "erta": 0, "ishlagan_sek": 0.0, "telefon_sek": 0.0, "yoq_sek": 0.0}
        otishlar = [o for o in hammasi if o["xodim_id"] == x["id"]]
        sana = boshi
        while sana <= oxiri:
            kun = _xodim_kuni(x, [o for o in otishlar if o["vaqt"].startswith(str(sana))], sana, hozir)
            q["keldi"] += bool(kun["keldi"])
            q["kechikdi"] += kun["holat"] == "kechikdi"
            q["kech_daq"] += kun["kech_daq"]
            q["kelmadi"] += kun["holat"] == "kelmadi"
            q["erta"] += bool(kun["erta_daq"])
            q["ishlagan_sek"] += kun["ishlagan_sek"]
            sana += timedelta(days=1)
        for r in ij_hammasi:
            if r["xodim_id"] == x["id"]:
                q["telefon_sek"] += r["telefon_sek"]
                q["yoq_sek"] += r["yoq_sek"]
        natija.append(q)
    return natija


def xodim_oy_statistikasi(xodim_id: int, yil: int, oy: int) -> dict:
    """Xodim sahifasi uchun oylik statistika: foizlar, kechikishlar, o'rtacha vaqtlar va oy taqvimi."""
    x = xodim(xodim_id)
    hozir = datetime.now()
    q = qoidalar()
    boshi = date(yil, oy, 1)
    keyingi = date(yil + (oy == 12), oy % 12 + 1, 1)
    hammasi = _oqi("SELECT * FROM otishlar WHERE xodim_id = ? AND vaqt >= ? AND vaqt < ? ORDER BY vaqt",
                   (xodim_id, f"{boshi} 00:00:00", f"{keyingi} 00:00:00"))
    ij = {r["sana"]: r for r in _oqi("SELECT * FROM ish_joyi WHERE xodim_id = ? AND sana >= ? AND sana < ?",
                                     (xodim_id, str(boshi), str(keyingi)))}
    kunlar = []
    sana = boshi
    while sana < keyingi:
        if sana > hozir.date():
            kunlar.append({"sana": sana, "holat": "kelajak", "keldi": None, "ketdi": None, "kech_daq": 0,
                           "erta_daq": 0, "ishlagan_sek": 0, "ish_joyi": None})
        else:
            kungi = [o for o in hammasi if o["vaqt"].startswith(str(sana))]
            kunlar.append(_xodim_kuni(x, kungi, sana, hozir, ij.get(str(sana))))
        sana += timedelta(days=1)

    hisob = [k for k in kunlar if k["holat"] in ("vaqtida", "kechikdi", "kelmadi")]  # o'tgan ish kunlari
    keldi = [k for k in hisob if k["keldi"]]
    kechikdi = [k for k in keldi if k["kech_daq"]]
    erta = [k for k in keldi if k["erta_daq"]]
    kelmadi = [k for k in hisob if k["holat"] == "kelmadi"]

    def foiz(a, b):
        return round(100 * a / b) if b else None

    def ortacha_soat(vaqtlar):
        if not vaqtlar:
            return None
        daq = sum(v.hour * 60 + v.minute for v in vaqtlar) / len(vaqtlar)
        return f"{int(daq // 60):02d}:{int(daq % 60):02d}"

    # norma: ish boshlanishidan tugashigacha (ishda bo'lgan vaqt ham shunday — kirishdan chiqishgacha — hisoblanadi)
    ish_kuni_sek = (_soat(q["ISH_TUGASHI"]) - _soat(q["ISH_BOSHLANISHI"])).total_seconds()
    norma = ish_kuni_sek * len(hisob)
    ishlagan = sum(k["ishlagan_sek"] for k in keldi)
    joyida = sum((k["ish_joyi"] or {}).get("joyida_sek", 0) for k in kunlar)
    yoq = sum((k["ish_joyi"] or {}).get("yoq_sek", 0) for k in kunlar)
    telefon = sum((k["ish_joyi"] or {}).get("telefon_sek", 0) for k in kunlar)
    kech_jami = sum(k["kech_daq"] for k in kechikdi)
    return {
        "kunlar": kunlar,
        "ish_kunlari": len(hisob), "keldi": len(keldi), "vaqtida": len(keldi) - len(kechikdi),
        "kechikdi": len(kechikdi), "kelmadi": len(kelmadi), "erta": len(erta),
        "davomat_foiz": foiz(len(keldi), len(hisob)),
        "vaqtida_foiz": foiz(len(keldi) - len(kechikdi), len(keldi)),
        "kelmadi_foiz": foiz(len(kelmadi), len(hisob)),
        "kechikish_jami": kech_jami, "kechikish_ortacha": round(kech_jami / len(kechikdi)) if kechikdi else 0,
        "eng_kech": max((k["kech_daq"] for k in kechikdi), default=0),
        "ortacha_kelish": ortacha_soat([k["keldi"] for k in keldi]),
        "ortacha_ketish": ortacha_soat([k["ketdi"] for k in keldi if k["ketdi"]]),
        "ishlagan_sek": ishlagan, "norma_sek": norma, "ishlagan_foiz": foiz(ishlagan, norma),
        "joyida_sek": joyida, "joyida_foiz": foiz(joyida, joyida + yoq),
        "telefon_sek": telefon, "telefon_foiz": foiz(telefon, joyida),
    }
