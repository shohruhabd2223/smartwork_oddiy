"""ADMIN PANEL (veb-sayt): login, bugungi davomat, ogohlantirishlar, xodimlar, oylik hisobot.

Ishga tushirish: python panel.py   →  brauzerda http://localhost:8000
Birinchi ochilishda admin login va parolini o'zingiz yaratasiz.
"""
from __future__ import annotations

import csv
import io
import secrets
import time
from datetime import date, datetime, timedelta
from functools import lru_cache

import cv2
import numpy as np
from flask import (Flask, Response, abort, flash, redirect, render_template, request, send_from_directory, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import baza
import sozlamalar as S

app = Flask(__name__)
OCHIQ_SAHIFALAR = {"login", "birinchi", "static"}
OYLAR = ["", "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr",
         "Dekabr"]
HAFTA = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]


def _maxfiy_kalit() -> str:
    """Sessiya uchun tasodifiy kalit — birinchi ishga tushishda yaratiladi va data/ da saqlanadi."""
    fayl = S.DATA / "maxfiy.key"
    if not fayl.exists():
        S.DATA.mkdir(exist_ok=True)
        fayl.write_text(secrets.token_hex(32))
    return fayl.read_text().strip()


baza.tayyorla()
app.secret_key = _maxfiy_kalit()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=25 * 1024 * 1024,
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=12))


@lru_cache(maxsize=1)
def yuz_tanish():
    from yuz import YuzTanish  # faqat xodim qo'shilganda yuklanadi
    return YuzTanish()


# ================================================================ Himoya: login, CSRF, urinishlar cheklovi
_xato_urinishlar: dict[str, list[float]] = {}


@app.before_request
def himoya():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400, "Sahifa eskirgan — qayta yuklang.")
    if request.endpoint == "static":
        return None
    if not baza.admin_bormi():
        return None if request.endpoint == "birinchi" else redirect(url_for("birinchi"))
    if request.endpoint not in OCHIQ_SAHIFALAR and not session.get("admin"):
        return redirect(url_for("login", keyin=request.path))
    return None


@app.context_processor
def umumiy():
    return {"csrf": session.get("csrf", ""), "admin": session.get("admin"),
            "yangi_ogoh": baza.korilmagan_soni() if session.get("admin") else 0, "bugun": date.today()}


# ================================================================ Shablon filtrlari
@app.template_filter("soat")
def f_soat(t):
    return t.strftime("%H:%M") if t else "—"


@app.template_filter("davom")
def f_davom(sek):
    daq = int((sek or 0) // 60)
    if daq < 1:
        return "—"
    return f"{daq // 60} soat {daq % 60} daq" if daq >= 60 else f"{daq} daq"


@app.template_filter("sana")
def f_sana(s):
    return f"{s.day}-{OYLAR[s.month].lower()}, {HAFTA[s.weekday()].lower()}"


HOLATLAR = {
    "vaqtida": ("O‘z vaqtida", "yashil"), "kechikdi": ("Kechikdi", "sariq"), "kelmadi": ("Kelmadi", "qizil"),
    "kutilmoqda": ("Kutilmoqda", "kulrang"), "dam": ("Dam olish", "kulrang"), "oldin": ("Qo‘shilmagan edi", "kulrang"),
    "ishlayapti": ("Ishlayapti", "yashil"), "telefonda": ("Telefonda", "sariq"), "joyida yo'q": ("Joyida yo‘q", "qizil"),
    "harakatsiz": ("Harakatsiz", "binafsha"), "ofisda emas": ("Ofisda emas", "kulrang"),
    "ish vaqti emas": ("Ish vaqti emas", "kulrang"), "kamera o‘chiq": ("Kamera o‘chiq", "kulrang"),
    "ish joyida emas": ("Ish joyida emas", "qizil"), "ko'rinmadi": ("Ko‘rinmadi", "kulrang"),
}


@app.template_filter("belgi")
def f_belgi(holat):
    nomi, rang = HOLATLAR.get(holat, (holat, "kulrang"))
    return {"nomi": nomi, "rang": rang}


def _sana_ol(nomi: str = "sana") -> date:
    try:
        return date.fromisoformat(request.args.get(nomi, ""))
    except ValueError:
        return date.today()


# ================================================================ Kirish
@app.route("/birinchi", methods=["GET", "POST"])
def birinchi():
    """Birinchi ishga tushirish: admin yaratish."""
    if baza.admin_bormi():
        return redirect(url_for("login"))
    if request.method == "POST":
        login, parol = request.form.get("login", "").strip(), request.form.get("parol", "")
        if len(login) < 3:
            flash("Login kamida 3 ta belgidan iborat bo‘lsin.", "xato")
        elif len(parol) < 6:
            flash("Parol kamida 6 ta belgidan iborat bo‘lsin.", "xato")
        elif parol != request.form.get("takror"):
            flash("Parollar bir xil emas.", "xato")
        else:
            baza.admin_yarat(login, generate_password_hash(parol))
            session.clear()
            session["admin"] = login
            flash("Admin yaratildi. Endi xodimlarni qo‘shing.", "ok")
            return redirect(url_for("xodimlar"))
    return render_template("birinchi.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin"):
        return redirect(url_for("bosh"))
    if request.method == "POST":
        ip = request.remote_addr or "?"
        urinishlar = [t for t in _xato_urinishlar.get(ip, []) if time.time() - t < 300]
        if len(urinishlar) >= 5:
            flash("5 marta xato kiritildi. 5 daqiqadan keyin urinib ko‘ring.", "xato")
            return render_template("login.html"), 429
        a = baza.admin_ol(request.form.get("login", "").strip())
        if a and check_password_hash(a["parol"], request.form.get("parol", "")):
            _xato_urinishlar.pop(ip, None)
            keyin = request.args.get("keyin", "")
            session.clear()
            session.permanent = True
            session["admin"] = a["login"]
            return redirect(keyin if keyin.startswith("/") and not keyin.startswith("//") else url_for("bosh"))
        _xato_urinishlar[ip] = urinishlar + [time.time()]
        flash("Login yoki parol noto‘g‘ri.", "xato")
    return render_template("login.html")


@app.post("/chiqish")
def chiqish():
    session.clear()
    return redirect(url_for("login"))


@app.route("/parol", methods=["GET", "POST"])
def parol():
    if request.method == "POST":
        a = baza.admin_ol(session["admin"])
        yangi = request.form.get("yangi", "")
        if not check_password_hash(a["parol"], request.form.get("eski", "")):
            flash("Hozirgi parol noto‘g‘ri.", "xato")
        elif len(yangi) < 6 or yangi != request.form.get("takror"):
            flash("Yangi parol kamida 6 belgi va ikkala maydonda bir xil bo‘lsin.", "xato")
        else:
            baza.admin_parol_ozgartir(a["login"], generate_password_hash(yangi))
            flash("Parol o‘zgartirildi.", "ok")
            return redirect(url_for("bosh"))
    return render_template("parol.html")


# ================================================================ Bosh sahifa: bugun
@app.route("/")
def bosh():
    sana = _sana_ol()
    qatorlar, jami = baza.kun_hisoboti(sana)
    tartib = {"kelmadi": 0, "kechikdi": 1, "vaqtida": 2, "kutilmoqda": 3, "dam": 4}
    qatorlar.sort(key=lambda q: (tartib.get(q["holat"], 5), q["ism"]))
    soat = datetime.now().hour
    salom = "Xayrli tong" if soat < 12 else "Xayrli kun" if soat < 18 else "Xayrli kech"
    return render_template("bosh.html", sana=sana, qatorlar=qatorlar, jami=jami, salom=salom,
                           ogohlar=baza.ogohlantirishlar(sana)[:5], ish_kunimi=baza.ish_kunimi(sana),
                           oldingi=sana - timedelta(days=1), keyingi=sana + timedelta(days=1), q=baza.qoidalar())


@app.route("/bugun.csv")
def bugun_csv():
    sana = _sana_ol()
    qatorlar, _ = baza.kun_hisoboti(sana)
    sarlavha = ["Xodim", "Lavozim", "Holat", "Keldi", "Kechikish (daq)", "Ketdi", "Erta ketish (daq)",
                "Ishda (soat)", "Ish joyida (soat)", "Telefon (daq)"]
    satrlar = []
    for q in qatorlar:
        ij = q["ish_joyi"] or {}
        satrlar.append([q["ism"], q["lavozim"], f_belgi(q["holat"])["nomi"], f_soat(q["keldi"]), q["kech_daq"],
                        f_soat(q["ketdi"]), q["erta_daq"], round(q["ishlagan_sek"] / 3600, 2),
                        round(ij.get("joyida_sek", 0) / 3600, 2), round(ij.get("telefon_sek", 0) / 60)])
    return _csv(f"davomat_{sana}.csv", sarlavha, satrlar)


def _csv(nomi: str, sarlavha: list, satrlar: list) -> Response:
    buf = io.StringIO()
    buf.write("﻿")  # Excel o'zbekcha harflarni to'g'ri ochishi uchun
    w = csv.writer(buf, delimiter=";")
    w.writerow(sarlavha)
    w.writerows(satrlar)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={nomi}"})


# ================================================================ Ogohlantirishlar
@app.route("/ogohlantirishlar")
def ogohlantirishlar():
    sana = _sana_ol()
    if sana == date.today():
        baza.hammasini_korildi()
    return render_template("ogohlantirishlar.html", sana=sana, ogohlar=baza.ogohlantirishlar(sana),
                           oldingi=sana - timedelta(days=1), keyingi=sana + timedelta(days=1))


@app.route("/dalil/<int:ogoh_id>")
def dalil(ogoh_id: int):
    o = baza.ogoh(ogoh_id)
    if not o or not o["rasm"]:
        abort(404)
    return send_from_directory(S.DALILLAR, o["rasm"])


# ================================================================ Xodimlar
@app.route("/xodimlar")
def xodimlar():
    qatorlar, _ = baza.kun_hisoboti(date.today())
    return render_template("xodimlar.html", xodimlar=qatorlar)


def _rasmlardan_iz(fayllar) -> tuple[np.ndarray | None, np.ndarray | None, list[str]]:
    """Yuklangan rasmlardan yuz izi. Qaytaradi: (iz, birinchi yaxshi rasm, xatolar)."""
    from yuz import kichrayt, ortacha_iz

    izlar, xatolar, birinchi_rasm = [], [], None
    for f in fayllar:
        if not f or not f.filename:
            continue
        rasm = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
        if rasm is None:
            xatolar.append(f"{f.filename}: rasm fayli emas")
            continue
        iz, xato = yuz_tanish().rasmdan_iz(rasm)
        if iz is None:
            xatolar.append(f"{f.filename}: {xato}")
            continue
        izlar.append(iz)
        birinchi_rasm = birinchi_rasm if birinchi_rasm is not None else kichrayt(rasm, 480)
    return (ortacha_iz(izlar) if izlar else None), birinchi_rasm, xatolar


def _rasmni_saqla(xodim_id: int, rasm: np.ndarray) -> None:
    fayl = f"{xodim_id}.jpg"
    cv2.imwrite(str(S.RASMLAR / fayl), rasm)
    baza.xodim_rasm(xodim_id, fayl)


@app.post("/xodimlar/yangi")
def xodim_yangi():
    ism = request.form.get("ism", "").strip()
    if len(ism) < 2:
        flash("Xodimning ismini yozing.", "xato")
        return redirect(url_for("xodimlar"))
    try:
        iz, rasm, xatolar = _rasmlardan_iz(request.files.getlist("rasmlar"))
    except FileNotFoundError as e:
        flash(str(e), "xato")
        return redirect(url_for("xodimlar"))
    for x in xatolar:
        flash(x, "xato")
    if iz is None:
        flash("Xodim qo‘shilmadi: kamida bitta yaroqli yuz rasmi kerak.", "xato")
        return redirect(url_for("xodimlar"))
    xodim_id = baza.xodim_qosh(ism, request.form.get("lavozim", "").strip(), iz)
    _rasmni_saqla(xodim_id, rasm)
    flash(f"{ism} qo‘shildi. Kamera uni 10 soniya ichida taniy boshlaydi.", "ok")
    return redirect(url_for("xodimlar"))


@app.route("/xodim/<int:xodim_id>")
def xodim(xodim_id: int):
    x = baza.xodim(xodim_id)
    if not x or not x["faol"]:
        abort(404)
    yil, oy = _oy_ol()
    st = baza.xodim_oy_statistikasi(xodim_id, yil, oy)
    oldingi = date(yil, oy, 1) - timedelta(days=1)
    keyingi = date(yil + (oy == 12), oy % 12 + 1, 1)
    return render_template("xodim.html", x=x, st=st, yil=yil, oy=oy, oy_nomi=OYLAR[oy],
                           bosh_bosh=date(yil, oy, 1).weekday(), hafta=HAFTA, q=baza.qoidalar(),
                           oldingi=f"{oldingi:%Y-%m}", keyingi=f"{keyingi:%Y-%m}",
                           keyingi_bor=keyingi <= date.today(),
                           tarix=[k for k in reversed(st["kunlar"]) if k["holat"] not in ("kelajak", "oldin")])


@app.post("/xodim/<int:xodim_id>/tahrir")
def xodim_tahrir(xodim_id: int):
    ism = request.form.get("ism", "").strip()
    if len(ism) >= 2:
        baza.xodim_tahrirla(xodim_id, ism, request.form.get("lavozim", "").strip())
    fayllar = [f for f in request.files.getlist("rasmlar") if f and f.filename]
    if fayllar:
        iz, rasm, xatolar = _rasmlardan_iz(fayllar)
        for x in xatolar:
            flash(x, "xato")
        if iz is not None:
            baza.xodim_yuz(xodim_id, iz)
            _rasmni_saqla(xodim_id, rasm)
            flash("Saqlandi, rasm yangilandi.", "ok")
    else:
        flash("Saqlandi.", "ok")
    return redirect(url_for("xodim", xodim_id=xodim_id))


@app.post("/xodim/<int:xodim_id>/ochir")
def xodim_ochir(xodim_id: int):
    x = baza.xodim(xodim_id)
    if x:
        baza.xodim_ochir(xodim_id)
        flash(f"{x['ism']} o‘chirildi. Yuz ma’lumoti o‘chdi, davomat tarixi saqlandi.", "ok")
    return redirect(url_for("xodimlar"))


@app.route("/rasm/<int:xodim_id>")
def rasm(xodim_id: int):
    x = baza.xodim(xodim_id)
    if not x or not x["rasm"]:
        abort(404)
    return send_from_directory(S.RASMLAR, x["rasm"])


# ================================================================ Oylik hisobot
def _oy_ol() -> tuple[int, int]:
    try:
        yil, oy = (int(v) for v in request.args.get("oy", "").split("-"))
        date(yil, oy, 1)
        return yil, oy
    except ValueError:
        return date.today().year, date.today().month


@app.route("/hisobot")
def hisobot():
    yil, oy = _oy_ol()
    oldingi = date(yil, oy, 1) - timedelta(days=1)
    keyingi = date(yil + (oy == 12), oy % 12 + 1, 1)
    return render_template("hisobot.html", qatorlar=baza.oy_hisoboti(yil, oy), yil=yil, oy=oy, oy_nomi=OYLAR[oy],
                           oldingi=f"{oldingi:%Y-%m}", keyingi=f"{keyingi:%Y-%m}")


@app.route("/hisobot.csv")
def hisobot_csv():
    yil, oy = _oy_ol()
    sarlavha = ["Xodim", "Lavozim", "Kelgan kunlar", "Kechikkan kunlar", "Jami kechikish (daq)", "Kelmagan kunlar",
                "Erta ketgan kunlar", "Ishda (soat)", "Telefon (soat)", "Joyida yo‘q (soat)"]
    satrlar = [[q["ism"], q["lavozim"], q["keldi"], q["kechikdi"], q["kech_daq"], q["kelmadi"], q["erta"],
                round(q["ishlagan_sek"] / 3600, 1), round(q["telefon_sek"] / 3600, 1), round(q["yoq_sek"] / 3600, 1)]
               for q in baza.oy_hisoboti(yil, oy)]
    return _csv(f"hisobot_{yil}-{oy:02d}.csv", sarlavha, satrlar)


# ================================================================ Sozlamalar
@app.route("/sozlamalar", methods=["GET", "POST"], endpoint="sozlamalar")
def sozlamalar_sahifa():
    q = dict(baza.qoidalar())
    if request.method == "POST":
        f, xatolar = request.form, []

        def soat(nomi: str, matn: str) -> str:
            v = f.get(nomi, "").strip()[:5]
            try:
                datetime.strptime(v, "%H:%M")
                return v
            except ValueError:
                xatolar.append(f"{matn}: vaqtni SS:DD ko‘rinishida kiriting.")
                return q[nomi]

        def son(nomi: str, matn: str, kichik: int, katta: int) -> int:
            try:
                v = int(f.get(nomi, ""))
                if kichik <= v <= katta:
                    return v
            except ValueError:
                pass
            xatolar.append(f"{matn}: {kichik} dan {katta} gacha son kiriting.")
            return q[nomi]

        yangi = {
            "ISH_BOSHLANISHI": soat("ISH_BOSHLANISHI", "Ish boshlanishi"),
            "ISH_TUGASHI": soat("ISH_TUGASHI", "Ish tugashi"),
            "TUSHLIK_BOSHI": soat("TUSHLIK_BOSHI", "Tushlik boshlanishi"),
            "TUSHLIK_OXIRI": soat("TUSHLIK_OXIRI", "Tushlik tugashi"),
            "KECHIKISH_IMTIYOZI": son("KECHIKISH_IMTIYOZI", "Kechikish imtiyozi", 0, 120),
            "KELMADI_DAQIQA": son("KELMADI_DAQIQA", "Kelmadi deb belgilash", 0, 240),
            "ISH_KUNLARI": sorted({int(k) for k in f.getlist("ISH_KUNLARI") if k in "0123456" and k}),
            "YOQ_DAQIQA": son("YOQ_DAQIQA", "Joyida yo‘qlik", 1, 240),
            "TELEFON_SEKUND": son("TELEFON_SEKUND", "Telefon", 10, 3600),
            "HARAKATSIZ_DAQIQA": son("HARAKATSIZ_DAQIQA", "Harakatsizlik", 0, 240),
            "KIRISH_KAMERA": f.get("KIRISH_KAMERA", "").strip() or "0",
            "ISH_JOYI_KAMERA": f.get("ISH_JOYI_KAMERA", "").strip() or "0",
        }
        if yangi["ISH_BOSHLANISHI"] >= yangi["ISH_TUGASHI"]:
            xatolar.append("Ish tugash vaqti boshlanishidan keyin bo‘lsin.")
        if yangi["TUSHLIK_BOSHI"] >= yangi["TUSHLIK_OXIRI"]:
            xatolar.append("Tushlik tugash vaqti boshlanishidan keyin bo‘lsin.")
        if not yangi["ISH_KUNLARI"]:
            xatolar.append("Kamida bitta ish kunini belgilang.")
        if xatolar:
            for x in xatolar:
                flash(x, "xato")
            return render_template("sozlamalar.html", q=yangi, hafta=HAFTA)
        baza.qoidalarni_saqla(yangi)
        flash("Sozlamalar saqlandi. Kameralar ularni bir necha soniyada o‘zi oladi; kamera raqami o‘zgargan bo‘lsa — "
              "kamera oynasini qayta oching.", "ok")
        return redirect(url_for("sozlamalar"))
    return render_template("sozlamalar.html", q=q, hafta=HAFTA)


@app.errorhandler(404)
def topilmadi(_):
    return render_template("xabar.html", sarlavha="Sahifa topilmadi", matn="Bunday sahifa yo‘q."), 404


if __name__ == "__main__":
    manzil = "localhost" if S.PANEL_HOST in ("127.0.0.1", "0.0.0.0") else S.PANEL_HOST
    print(f"\n  Panel ochildi:  http://{manzil}:{S.PANEL_PORT}\n  Bu oynani yopmang. To'xtatish: Ctrl+C\n")
    from waitress import serve

    serve(app, host=S.PANEL_HOST, port=S.PANEL_PORT, threads=8)
