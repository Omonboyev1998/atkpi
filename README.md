# Kafedra faoliyati tizimi

Kafedra professor-o'qituvchilarining shaxsiy ma'lumotlari hamda bajargan **o'quv-uslubiy, ilmiy va
ma'naviy-ma'rifiy** ishlarini yig'ib boruvchi veb-tizim. Har bir ish tasdiqlovchi hujjat bilan yuklanadi,
kafedra mudiri uni tasdiqlaydi va tizim o'qituvchining **SHIR rejasi** (lavozim bo'yicha yillik normalar)
qanchalik bajarilganini avtomatik hisoblaydi.

Texnologiyalar: Python 3.12+, Django 5.2, SQLite (lokal) / PostgreSQL (server), [FlyonUI](https://flyonui.com) 2 + Tailwind CSS 4 (Tabler ikonkalari), openpyxl.
Interfeysda yorug' va qorong'i rejim bor, telefonda yon menyu ochiluvchi panelga aylanadi.

## Rollar

| Rol | Imkoniyatlar |
|---|---|
| **Administrator** | Foydalanuvchilarni qo'shish, rol va lavozim berish, parol o'rnatish; o'quv yillari; SHIR rejasini tahrirlash yoki Excel'dan import qilish; hamma ishlarni ko'rish va tasdiqlash; Django boshqaruv paneli |
| **Kafedra mudiri** | Professor-o'qituvchilar ro'yxati va profillari; yuklangan ishlarni tasdiqlash / rad etish (izoh bilan); kafedra hisoboti va SHIR shaklidagi Excel eksport; o'z ishlarini ham yuklaydi (ularni administrator tasdiqlaydi) |
| **Professor-o'qituvchi (PO)** | Shaxsiy ma'lumotlarini to'ldirish; ish yuklash (fayl bilan); o'z rejasi bajarilishini kuzatish; rad etilgan ishni tuzatib qayta yuborish; Excel hisobot |

## Faoliyat turlari (SHIR reja 2026-2027)

`data/SHIR_reja_2026-2027.xlsx` faylidagi 25 ta ustun tizimga faoliyat turi sifatida yuklanadi:

* **O'quv-uslubiy (2):** darslik, o'quv qo'llanma
* **Ilmiy (13):** impakt-faktorli jurnal, OAK jurnallari, xalqaro konferensiya, ixtiro, DGU, xo'jalik shartnoma, ilmiy daraja/unvon, ustoz-shogird, to'garak, Scopus maqola, iqtiboslar, h-indeks, akademik mobillik
* **Ma'naviy-ma'rifiy (10):** ma'rifat soati, tadbirlar, ijod/sport, TTJ, ijara, jamoat tashkilotlari, OAV, ekstremizmga qarshi maqola, bitiruvchilar bilan ishlash, tarbiyaviy soatlar

Har bir tur uchun "qanday hujjat yuklanadi" ko'rsatmasi bor (masalan, xo'jalik shartnomasi uchun — imzolangan
shartnoma, dalolatnoma va to'lov hujjati). Reja normalari 5 ta lavozim bo'yicha saqlanadi: Professor, Dotsent,
Katta o'qituvchi, Assistent, Stajor-o'qituvchi.

**Hisoblash qoidasi:** faqat *tasdiqlangan* ishlarning miqdori qo'shiladi; har bir tur bo'yicha foiz
`min(100, bajarildi / reja × 100)`; yo'nalish va umumiy foiz — reja belgilangan turlar foizlarining o'rtachasi.

## Lokal ishga tushirish

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_shir         # 25 ta faoliyat turi + 2026-2027 reja normalari
python manage.py createsuperuser   # birinchi administrator
python manage.py runserver
```

Brauzerda: http://127.0.0.1:8000

Sinov ma'lumotlari kerak bo'lsa (faqat lokal uchun):

```bash
python manage.py seed_demo --password "O'zingiz-tanlagan-parol"
```

Bu `admin`, `mudir`, `po1`, `po2`, `po3` foydalanuvchilarini va namunaviy ishlarni yaratadi.

Testlar: `python manage.py test`

## Telegram bildirishnomalari (ixtiyoriy)

1. Telegram'da [@BotFather](https://t.me/BotFather) → `/newbot` → bot nomi va username (masalan `kafedra_atkpi_bot`).
2. Render → **kafedra → Environment**: `TELEGRAM_BOT_TOKEN` (BotFather bergan token) va
   `TELEGRAM_BOT_USERNAME` (`@`siz) qo'shing → **Save, rebuild, and deploy**.
   Build vaqtida webhook avtomatik o'rnatiladi (logda `Telegram webhook o'rnatildi`).
3. Har bir foydalanuvchi: **Profil → Telegram'ni ulash** → Telegram'da **Start**.

Xabarlar: mudirga — yangi yoki qayta yuborilgan ish; o'qituvchi va hammualliflarga — ish tasdiqlandi/rad etildi (izoh bilan).
Bot `/stop` buyrug'i bilan o'chiriladi.

## Hujjatdan ma'lumot ajratish (AI)

Ish yuklash formasida fayl tanlangach **Hujjatdan to'ldirish** tugmasi bo'sh maydonlarni to'ldiradi
(nomi, nashr joyi, sana, DOI havolasi, hammualliflar, faoliyat turi). Natijani foydalanuvchi tekshirib yuboradi.

* `ANTHROPIC_API_KEY` berilgan bo'lsa — PDF yoki rasm (skan ham) Claude modeliga yuboriladi
  (`ANTHROPIC_MODEL`, standart `claude-haiku-5-5`). Kalit: https://console.anthropic.com
* Kalit bo'lmasa — PDF matni ajratiladi, DOI topilsa ma'lumot Crossref (api.crossref.org) bazasidan olinadi,
  faoliyat turi kalit so'zlar bo'yicha taxmin qilinadi.

> AI yoqilganda hujjat nusxasi tahlil uchun Anthropic serverlariga yuboriladi. Faqat ish hujjatlari (maqola,
> sertifikat) uchun ishlatiladi; shaxsiy hujjatlar (ID karta) hech qachon yuborilmaydi.

## ORCID va Scopus

* **ORCID** (kalit kerak emas): profilda ORCID ID kiritilgach, **ORCID ishlarim** sahifasida ORCID'dagi barcha
  ishlar ko'rinadi; tizimga hali yuklanmaganlari **Ish sifatida qo'shish** tugmasi bilan formaga o'tadi
  (nom, nashr, sana, DOI to'ldirilgan holda) — hujjatni biriktirib yuborish kifoya.
* **Scopus** (ixtiyoriy): `SCOPUS_API_KEY` (https://dev.elsevier.com) berilsa, profildagi
  **Scopus'dan yangilash** tugmasi h-indeks va iqtiboslar sonini Scopus Author ID bo'yicha yangilaydi.
  Ba'zi ko'rsatkichlar Elsevier kaliti uchun institut obunasini talab qilishi mumkin.

## Dizayn (FlyonUI) ni o'zgartirish

Tayyor CSS `static/css/app.css` faylida, shuning uchun loyihani ishga tushirish uchun Node.js **kerak emas**.
Shablonlarga yangi Tailwind/FlyonUI klasslari qo'shsangiz, CSS'ni qayta yig'ing:

```bash
cd theme
npm install
npm run build      # yoki ishlab chiqishda: npm run watch
```

Manba fayl — `theme/src/app.css` (FlyonUI mavzulari: `light`, `dark`, `corporate`).
FlyonUI JavaScript fayli (`static/vendor/flyonui/flyonui.js`) yon menyu va tablar uchun ishlatiladi.

## Yangi o'quv yili rejasi

1. *Boshqaruv paneli → O'quv yillari* bo'limida yangi yil yarating va "Joriy" belgilang.
2. *SHIR reja normalari → Excel'dan import* — yangi yil uchun SHIR faylini yuklang
   (yoki `python manage.py seed_shir --year 2027-2028 --xlsx yangi_reja.xlsx`).

## Serverga joylash (Render)

`render.yaml` bepul tarifga moslangan: bepul web-xizmat va bepul PostgreSQL.

1. https://dashboard.render.com → **New → Blueprint** → GitHub'dagi `atkpi` repozitoriyasini tanlang.
2. Render uchta qiymatni so'raydi — birinchi administrator uchun:
   `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD` (kamida 8 belgi, oddiy bo'lmasin),
   `DJANGO_SUPERUSER_EMAIL`.
3. **Apply** — yig'ish 3–5 daqiqa davom etadi. Tayyor bo'lgach `https://kafedra-xxxx.onrender.com`
   manzilida shu login bilan kiring.

Bepul tarif xususiyatlari:

* **Disk yo'q**, shuning uchun `FILE_STORAGE=db`: yuklangan hujjatlar va rasmlar PostgreSQL bazasida saqlanadi
  (`activities.storage.DatabaseStorage`). Fayl hajmi chegarasi `MAX_UPLOAD_MB=10`.
* **Bepul PostgreSQL 30 kundan keyin to'xtaydi** (1 GB). Uzoq muddat ishlatish uchun bazani pullik tarifga
  o'tkazing yoki `DATABASE_URL` ni boshqa PostgreSQL xizmatiga yo'naltiring.
* Xizmat 15 daqiqa so'rovsiz qolsa uxlaydi; keyingi ochilishda ~1 daqiqa kutiladi.

O'z serveringizda (VPS) diskda saqlash uchun `FILE_STORAGE` ni bermang yoki `local` qiling.

> Yuklangan hujjatlar ochiq havola orqali berilmaydi — faqat egasi, kafedra mudiri va administrator ko'ra oladi.

## Loyiha tuzilishi

```
config/            sozlamalar, URL'lar
accounts/          foydalanuvchi modeli (rollar, lavozim, shaxsiy va ilmiy ma'lumotlar)
activities/        o'quv yili, faoliyat turi, reja normasi, bajarilgan ish
  catalog.py       25 ta faoliyat turi va hujjat ko'rsatmalari
  shir_import.py   SHIR Excel faylini o'qish
  services.py      reja bajarilishini hisoblash
  exports.py       Excel hisobotlar
templates/         HTML sahifalar (o'zbek tilida)
static/            tayyor CSS (FlyonUI) va flyonui.js
theme/             Tailwind/FlyonUI manba fayli va npm sozlamalari
data/              SHIR reja 2026-2027 (Excel)
```

## Kafedra mudiri vakolatlari (qo'shimcha)

- **Reyting (KPI)** — har bir faoliyat turining bali bor (admin panelida o'zgartiriladi). Ball = tasdiqlangan miqdor × bal. 1/2-semestr va o'tgan yil bilan solishtiriladi.
- **Davriy hisobot** — tanlangan davr (oy, semestr, yil) uchun dekanatga PDF: umumiy ko'rsatkichlar, o'qituvchilar kesimi, ishlar ro'yxati, mudir xulosasi, imzo.
- **Mudir izohlari** — o'qituvchi profilida tavsiya, ogohlantirish yoki minnatdorchilik. O'qituvchiga ko'rinadigan izoh bildirishnoma bilan yuboriladi; yashirin izoh ichki qayd bo'lib qoladi.
- **Vakolatlar** — yo'nalish mas'uli faqat o'z yo'nalishidagi ishlarni ko'rib chiqadi. O'rinbosar belgilangan davrda mudir huquqlari bilan ishlaydi, lekin vakolat bera olmaydi. Hech kim o'z ishini tasdiqlay olmaydi.

## Ma'lumotnoma (obyektivka)

"Ma'lumotnoma" sahifasida (Hujjatlarim yonida) 3.5-shakl uchun ma'lumotlar kiritiladi: tug'ilgan joyi, millati, partiyaviyligi, mukofotlar, deputatlik, mehnat faoliyati va yaqin qarindoshlar. Ism, sana, rasm, diplom, ilmiy daraja/unvon va tillar profil va hujjatlardan olinadi. Word fayli (A5, Times New Roman) kirill yoki lotin alifbosida yuklab olinadi; kirill matni avtomatik o'giriladi, topshirishdan oldin tekshiring. Qarindoshlar ma'lumotini faqat egasi va administrator ko'radi.

## Shaxsiy ish reja va yillik hisobot

- **Shaxsiy ish reja (Word)** institut namunasi (`activities/docx_templates/shir.docx`) asosida har bir o'qituvchi uchun avtomatik tuziladi: lavozim normasi (stavka va individual reja hisobga olinadi) yillarga bo'linib «Reja» ustunlariga yoziladi. «Hisobot» varianti «Amalda» ustunlari (tasdiqlangan ishlar sanasi va soni) va reyting ballari jadvali bilan chiqadi. O'quv yuklamasi jadvali qo'lda to'ldiriladi.
- **Yillik hisobot (ZIP)**: o'qituvchi bo'yicha — ish reja, hisobot, PDF, ishlar ro'yxati (Excel) va `Asoslar/` papkasida bo'limlarga ajratilgan tasdiqlovchi hujjatlar. Mudir butun kafedra ZIP'ini «Hisobot» sahifasidan oladi.
- **Reyting** barcha o'qituvchilarga ochiq: o'rin, yillik reja foizi, KPI ball (to'plangan / reja bo'yicha mumkin).
- Shablonni yangilash: `python scripts/make_shir_template.py namuna.docx activities/docx_templates/shir.docx`.

## O'qituvchining o'zi ro'yxatdan o'tishi

Kirish sahifasida «Ro'yxatdan o'tish» tugmasi bor. O'qituvchi F.I.Sh., telefon, e-pochta, login va parolni kiritadi. Hisob «tasdiq kutilmoqda» holatida yaratiladi va tizimga kira olmaydi; administratorlarga bildirishnoma boradi. Administrator «Foydalanuvchilar» sahifasida lavozim, ish staji va stavkani belgilab tasdiqlaydi yoki sabab yozib rad etadi. Lavozim, stavka va stajni o'qituvchi o'zi o'zgartira olmaydi. O'chirish uchun: `ALLOW_REGISTRATION=0`.

## Qolgan ishlar, o'rindoshlik, ta'lim bandlari

- **Qolgan ishlar**: bosh sahifada o'qituvchiga rejasidan nima qolgani, o'quv yili tugashiga qancha vaqt qolgani va nazorat nuqtalari bo'yicha qaysilari kechikayotgani ko'rsatiladi. Har kirishda bir marta ogohlantirish oynasi chiqadi («Yuklash» tugmalari bilan).
- **Ichki o'rindoshlik**: admin faqat o'rindoshlik stavkasini kiritadi (standart chegara `MAX_EXTRA_RATE`=0,5, jami `MAX_TOTAL_RATE`=1,5); lavozim avtomatik asosiydan bir pog'ona past bo'ladi (professor → dotsent → katta o'qituvchi → assistent → stajor; stajor uchun — stajor). Har bir shtatga alohida reja (norma × stavka) va alohida shaxsiy ish reja (Word) tuziladi. Tasdiqlangan ishlar faoliyat turi bo'yicha sana tartibida avval asosiy rejaga, u to'lgach o'rindoshlik rejasiga taqsimlanadi. Bitta lavozimda 1,25 stavka — asosiy «Stavka» maydonida.
- **Ta'lim**: har bir diplom alohida yozuv (bakalavr, magistr, 5 yillik mutaxassis, PhD, DSc). «Kafedra tarkibi (Excel)» ularni alohida bandlarda chiqaradi.
