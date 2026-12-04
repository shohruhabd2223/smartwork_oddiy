# SmartWork (sodda versiya)

Ofis uchun yuz orqali davomat va ish joyi nazorati. Uch qismdan iborat:

```
 ┌──────────────────┐      ┌──────────────────┐      ┌──────────────────┐
 │  1-KAMERA        │      │  2-KAMERA        │      │  ADMIN PANEL     │
 │  eshikda         │      │  ofisda          │      │  (sayt, login)   │
 │                  │      │                  │      │                  │
 │  Yuzni taniydi → │      │  Stolda odam     │      │  Kim, nechida    │
 │  "keldi"/"ketdi" │      │  bormi, telefon- │      │  keldi, kechik-  │
 │  ni yozadi       │      │  dami → ogohlan- │      │  dimi, ketdimi — │
 │                  │      │  tirish          │      │  hammasi shu yer-│
 └────────┬─────────┘      └────────┬─────────┘      │  da ko‘rinadi    │
          │                         │                └────────┬─────────┘
          └──────────── data/smartwork.db (bitta baza) ───────┘
```

## Ishga tushirish (Windows)

| Qadam | Fayl | Nima qiladi |
|---|---|---|
| 1 | `0_ornatish.bat` | Bir marta: Python kutubxonalarini o‘rnatadi (5–15 daqiqa, internet kerak) |
| 2 | `1_panel.bat` | Saytni ochadi: http://localhost:8000. Birinchi marta admin login va parol yaratasiz |
| 3 | Panelda **Xodimlar → Yangi xodim** | Ism va 1–5 ta yuz rasmini yuklang |
| 4 | `2_kirish_kamera.bat` | Eshik kamerasi: xodim qaraydi → “Xush kelibsiz, Dilshod! 08:57” |
| 5 | `4_ish_joyi_kamera.bat` | Ish joyi kamerasi: xodimlarni yuzidan tanib, kuzatib boradi |
| — | `5_ish_joyi_sinov.bat` | Sinov: ish vaqtidan tashqarida ham ogohlantirishlar ishlaydi |

Har bir `.bat` alohida oynada ishlaydi — ularni yopmang. Kamera oynasini yopish: **Q** tugmasi.

## Qanday ishlaydi

**1-kamera — eshik (`kirish_kamera.py`).** Ekran o‘rtasida skaner ramkasi bor: xodim yuzini ramka ichiga olib keladi,
ramka tekshirish paytida ko‘k rangda bo‘ladi, so‘ng yashil bo‘lib “Xush kelibsiz!” chiqadi. Ramkadan tashqaridagi odamlar hisobga
olinmaydi. To‘liq ekran (terminal uchun): `python kirish_kamera.py --toliq`. OpenCV ning yuz modellari (YuNet + SFace) kadrda yuzni topadi
va uni 128 ta sondan iborat “iz”ga aylantiradi. Bu iz bazadagi xodimlar izlari bilan solishtiriladi:
o‘xshashlik `TANISH_CHEGARASI` (0,40) dan yuqori bo‘lsa — xodim tanildi. Xato bo‘lmasligi uchun odam ketma-ket
0,6 soniya tanilib turishi kerak, 2 daqiqa ichida qayta yozilmaydi.
- Kunning birinchi ko‘rinishi — **keldi** (kechiksa: “1 soat 19 daqiqa kechikdingiz”).
- 30 daqiqa ichida yana qarasa — “Siz tasdiqlangansiz”, hech narsa yozilmaydi.
- Bitta kamera bo‘lsa (`aralash` rejim): keyingi ko‘rinish — **chiqdi**, undan keyingisi — qaytib kirdi.
- Ish vaqti tugagandan keyin (masalan 17:00 dan keyin) kelish hisobga olinmaydi: “Ish vaqti tugagan”.
- Kirish va chiqishga alohida kamera bo‘lsa: `sozlamalar.py` da `KIRISH_REJIMI` ni o‘zgartiring yoki
  `python kirish_kamera.py --rejim kirish --kamera 0` va `--rejim chiqish --kamera 1` bilan ikki oyna oching.

**2-kamera — ish joyi (`ish_joyi_kamera.py`).** Bitta kamera butun xonani ko‘radi. YOLO har bir odamni topadi va
ramka odamning izidan yuradi. Yuzi ko‘ringan zahoti bazadagi xodimlar bilan solishtiriladi:

| Ramka | Ma’nosi |
|---|---|
| Yashil — “Shohruh · Ishlayapti” | Xodim tanildi. Keyin yuzi ko‘rinmasa ham tanasi kuzatiladi, ism yo‘qolmaydi |
| Sariq — “Aniqlanmoqda” | Yangi odam, yuzi hali ko‘rinmadi (3 soniya) |
| Qizil — “Begona” | Yuzi bazada yo‘q |
| To‘q sariq — “Telefonda” | Qo‘lida telefon; 60 soniyadan oshsa — ogohlantirish |

Xodim kameradan chiqib ketsa — darhol “ish joyida emas” bo‘ladi va pastda taymer chiqadi. 10 daqiqa ichida
qaytmasa — adminga ogohlantirish (panel va Telegram). Eshik kamerasi bo‘yicha ishdan ketgan xodim uchun ogohlantirish
bo‘lmaydi. Tushlikda va ish vaqtidan tashqarida ogohlantirish yuborilmaydi.

**Admin panel (`panel.py`).** Login bilan kiriladi. Bo‘limlar:
- **Bugun** — kim keldi, kim kechikdi (necha daqiqa), kim kelmadi, kim erta ketdi, ish joyidagi holat. Har 30 soniyada yangilanadi. Istalgan kunni tanlash mumkin.
- **Ogohlantirishlar** — kechikish, joyida yo‘qlik, telefon, harakatsizlik (rasm bilan).
- **Xodimlar** — qo‘shish, rasm almashtirish, o‘chirish; xodimning 30 kunlik tarixi.
- **Oylik hisobot** — har xodim bo‘yicha kelgan, kechikkan, kelmagan kunlar. Excel ga yuklab olish.

## Sozlamalar

Panelda **Sozlamalar** bo‘limi: ish vaqti (standart 09:00–17:00), tushlik, kechikish imtiyozi, ish kunlari,
ish joyi ogohlantirishlari chegaralari va kamera raqamlari. Kameralar o‘zgarishni bir necha soniyada o‘zi oladi.
`sozlamalar.py` da faqat standart qiymatlar va tanish chegarasi (`TANISH_CHEGARASI`) qoldi.

## Ish joyi kamerasini ishga tushirish

1. Kamerani xonani ko‘radigan joyga qo‘ying (tepadagi kuzatuv kamerasi yoki sinov uchun noutbuk kamerasi).
   Kamera manzili panelda: Sozlamalar → Ish joyi kamerasi (`0`, `1` yoki `rtsp://login:parol@192.168.1.10:554/stream1`).
   Sinash uchun video fayl yo‘lini ham yozish mumkin — video aylanib qayta-qayta o‘ynaydi.
2. Noutbukda bitta kamera bo‘lsa — eshik kamerasi oynasini yoping: bitta kamerani ikki dastur bir vaqtda ishlata olmaydi.
3. `4_ish_joyi_kamera.bat` ni oching (kechqurun sinash uchun — `5_ish_joyi_sinov.bat`). Kamera topilmasa,
   dastur bor kameralarni qidirib, qaysi birini ishlatishni so‘raydi.
4. Birinchi ishga tushishda YOLO modeli internetdan yuklanadi (~22 MB). Hech narsa belgilash shart emas.

## Fayllar

| Fayl | Vazifasi |
|---|---|
| `sozlamalar.py` | Barcha sozlamalar |
| `baza.py` | Baza (SQLite) va davomat hisobi: kechikish, erta ketish, ishlagan vaqt |
| `yuz.py` | Yuzni topish, tanish, xiralashtirish |
| `ekran.py` | Eshik kamerasi ekrani: skaner ramkasi, soat, holat kartasi |
| `kamera.py` | Kamerani ochish, uzilsa qayta ulash |
| `kirish_kamera.py` | 1-kamera |
| `ish_joyi_kamera.py` | 2-kamera |
| `xabar.py` | Telegram (ixtiyoriy) |
| `panel.py`, `templates/`, `static/` | Admin panel |
| `models/` | Yuz modellari (YuNet, SFace) |
| `static/fonts/` | Shrift: Plus Jakarta Sans (OFL — bepul) |
| `data/` | Baza, xodim rasmlari, ogohlantirish rasmlari — **maxfiy, hech kimga bermang** |

## Bilish kerak bo‘lgan cheklovlar

- **Tiriklik tekshiruvi yo‘q:** telefondagi rasmni ko‘rsatib aldash mumkin. Haqiqiy turniket uchun IR kamerali yuz terminali kerak.
- **YOLO litsenziyasi AGPL-3.0:** ichki foydalanishda muammo yo‘q, lekin dasturni sotmoqchi bo‘lsangiz — Ultralytics litsenziyasi kerak. YuNet va SFace — bepul (Apache-2.0).
- **Rozilik:** xodimlar kamera va yuz ma’lumoti haqida yozma ogohlantirilishi va rozilik berishi kerak (yurist bilan tekshiring).
- Ogohlantirish — jazo emas: xodimning uzrli sababi bo‘lishi mumkin (majlis, mijoz, ish qo‘ng‘irog‘i).
