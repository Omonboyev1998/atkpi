"""SHIR rejasidagi 25 ta faoliyat turi (2026-2027 o'quv yili, Excel ustunlari C..AA tartibida).

Har bir yozuv: (kod, yo'nalish, qisqa nomi, o'lchov birligi, qanday hujjat yuklanadi, to'liq nomi)
To'liq nom Excel sarlavhasidan olinadi; Excel bo'lmasa shu yerdagi nom ishlatiladi.
"""

CATEGORY_DEFS = [
    # O'quv-uslubiy
    ("OQ01", "oquv", "Darslik chop etish", "dona",
     "Darslik muqovasi, titul varag'i, ISBN va nashrga ruxsat (guvohnoma/buyruq) — PDF",
     "Darslik chop etish"),
    ("OQ02", "oquv", "O'quv qo'llanma nashr etish", "dona",
     "O'quv qo'llanma muqovasi, titul varag'i, ISBN va nashrga ruxsat — PDF",
     "O'quv qo'llanma nashr etish"),
    # Ilmiy
    ("IL01", "ilmiy", "Impakt-faktorli xorijiy jurnalda maqola", "dona",
     "Maqolaning PDF nusxasi yoki jurnal sahifasi; DOI havolasini kiriting",
     "Yuqori impakt-faktorli xorijiy jurnallarda maqola chop etish"),
    ("IL02", "ilmiy", "OAK jurnallarida ilmiy maqola", "dona",
     "Jurnal muqovasi, mundarija va maqola sahifalari — PDF",
     "Respublika OAK jurnallarida ilmiy maqolalar nashr etish"),
    ("IL03", "ilmiy", "Xalqaro konferensiyada tezis", "dona",
     "To'plam muqovasi, mundarija, tezis sahifalari va ishtirok sertifikati",
     "Xorijiy xalqaro konferensiyalarda ilmiy tezislar bilan ishtirok etish"),
    ("IL04", "ilmiy", "Ixtiro (patent, foydali model)", "dona",
     "Patent yoki foydali model guvohnomasi nusxasi",
     "Ixtiro (patent, foydali model) olish"),
    ("IL05", "ilmiy", "Dasturiy guvohnoma / mualliflik huquqi", "dona",
     "EHM uchun dastur guvohnomasi (DGU) yoki mualliflik huquqi guvohnomasi",
     "Dasturiy guvohnomalar yaratish yoki mualliflik huquqi olish"),
    ("IL06", "ilmiy", "Xo'jalik shartnomasi asosida ITI", "MHT",
     "Imzolangan shartnoma, bajarilgan ishlar dalolatnomasi va to'lov hujjati. Miqdor — shartnoma hajmi (MHT)",
     "Xo'jalik shartnoma asosida ilmiy-tadqiqot ishlarini bajarish"),
    ("IL07", "ilmiy", "Ilmiy daraja yoki unvon olish", "dona",
     "Diplom yoki attestat nusxasi (OAK qarori)",
     "Ilmiy daraja (PhD, DSc) yoki ilmiy unvon (dotsent, professor) olish"),
    ("IL08", "ilmiy", "Ustoz-shogird: talaba bilan maqola", "dona",
     "Talaba (magistr) bilan hammualliflikdagi maqola — PDF; hammualliflarni ko'rsating",
     "\"Ustoz-shogird\" asosida talaba(magistr)lar ishtirokida maqolalar chop etish (4 kurs)"),
    ("IL09", "ilmiy", "Fan va ilmiy to'garakka rahbarlik", "to'garak",
     "To'garak tashkil etish buyrug'i, ish rejasi va a'zolar ro'yxati",
     "Talabalarning fan va ilmiy to'garaklariga rahbarlik qilish (to'garaklar soni)"),
    ("IL10", "ilmiy", "Scopus jurnallarida maqola", "dona",
     "Scopus'dagi maqola sahifasi (skrinshot yoki PDF); DOI havolasini kiriting",
     "«Scopus» bazasidagi xorijiy jurnallarda ilmiy maqolalar (dona maqolada ishtiroki)"),
    ("IL11", "ilmiy", "Scopus iqtiboslarini oshirish", "iqtibos",
     "Scopus profilidan skrinshot (yil boshidagi va hozirgi holat). Miqdor — qo'shilgan iqtiboslar soni",
     "E'lon qilingan ilmiy ishlari bo'yicha «Scopus» bazasida iqtiboslik sonini oshirish "
     "(mavjud holatga nisbatan qo'shilishi kerak bo'lgan miqdor)"),
    ("IL12", "ilmiy", "h-indeksni oshirish (Scopus)", "birlik",
     "Scopus profilidan skrinshot. Miqdor — h-indeksning o'sishi",
     "h-indeksi (Scopus) (mavjud holatga nisbatan qo'shilishi kerak bo'lgan miqdor)"),
    ("IL13", "ilmiy", "Akademik mobillik va stajirovka", "marta",
     "Buyruq, taklifnoma, stajirovka sertifikati yoki hisoboti",
     "Professor-o'qituvchilarning akademik mobilligi va stajirovka o'tashlari (xalqaro)"),
    # Ma'naviy-ma'rifiy
    ("MM01", "manaviy", "Ma'rifat soati", "marta",
     "Ma'rifat soati mavzusi, qatnashchilar ro'yxati va fotosuratlar",
     "Ma'rifat soatini yuqori saviyada olib borish"),
    ("MM02", "manaviy", "Ma'naviy-ma'rifiy tadbir (shaxsiy tashabbus)", "tadbir",
     "Tadbir hisoboti, fotosuratlar; ijtimoiy tarmoqdagi post havolasi",
     "Yoshlarga oid ma'naviy-ma'rifiy tadbirlarni tashkil etish shaxsiy tashabbus asosida"),
    ("MM03", "manaviy", "Ijod, sport va madaniyat tadbirlarida ishtirok", "tadbir",
     "Sertifikat, diplom yoki tadbirdan fotosuratlar",
     "Professor-o'qituvchilarning ijod, sport va madaniyat tadbirlarida ishtiroki"),
    ("MM04", "manaviy", "TTJdagi ma'naviy-ma'rifiy faoliyat", "tadbir",
     "TTJ (talabalar turar joyi)dagi tadbir hisoboti va fotosuratlar",
     "Tasdiqlangan reja asosida TTJda yoshlarga oid va ma'naviy-ma'rifiy yo'nalishdagi faoliyati"),
    ("MM05", "manaviy", "Ijara va yaqin qarindoshlar bilan ishlash", "marta",
     "Uchrashuv dalolatnomasi yoki qisqa hisobot",
     "Ijara va yaqin qarindoshlar bilan ishlash faolligi"),
    ("MM06", "manaviy", "Jamoat va davlat tashkilotlarida ishlar", "dona",
     "Tashkilotdan ma'lumotnoma, xat yoki buyruq",
     "Jamoat va davlat tashkilotlarida amalga oshirilgan ishlar"),
    ("MM07", "manaviy", "Tadbirlarni OAV va ijtimoiy tarmoqda yoritish", "dona",
     "Post yoki maqola havolasi va skrinshot",
     "O'z tashabbusi bilan tadbirlar o'tkazish va (rasmiy ijtimoiy tarmoq) OAVda yoritib borish"),
    ("MM08", "manaviy", "Ekstremizm va giyohvandlikka qarshi maqola/tezis", "dona",
     "Maqola yoki tezis — PDF",
     "Terrorizm, diniy ekstremizm, separatizm, zo'ravonlik g'oyalari va giyohvandlikka qarshi kurashish "
     "mavzularida maqola hamda tezis chop etish"),
    ("MM09", "manaviy", "Bitiruvchilarni ish beruvchilar bilan tanishtirish", "marta",
     "Uchrashuv hisoboti yoki buyruq",
     "Bitiruvchilarni ish beruvchi tashkilotlar bilan muntazam tanishtirib borish (natija bitiruvchilarni "
     "ishga joylashtirish ko'rsatkichi orqali baholanadi)"),
    ("MM10", "manaviy", "Tarbiyaviy soat va uchrashuvlar (muhim sanalar)", "tadbir",
     "Tadbir hisoboti va fotosuratlar",
     "Muhim sanalar arafasida vatanparvarlik, bag'rikenglik va milliy-umuminsoniy qadriyatlarga hurmat ruhida "
     "tarbiyaviy soat hamda uchrashuvlar tashkil etish"),
]

assert len(CATEGORY_DEFS) == 25


# Har bir tasdiqlashda tekshiriladigan umumiy bandlar
GENERIC_CHECKLIST = [
    "Tasdiqlovchi hujjat ilova qilingan va o'qiladi",
    "Ma'lumotlar (nom, sana, joy) hujjatga mos",
    "Ish joriy o'quv yiliga tegishli va avval yuklanmagan",
]

# Faoliyat turlariga xos bandlar (Category.checklist boshlang'ich qiymati)
CHECKLISTS = {
    "OQ01": ["ISBN va nashrga ruxsat (guvohnoma/buyruq) bor", "Muallif(lar) ro'yxatida o'qituvchi bor",
             "Nashr sanasi joriy o'quv yilida"],
    "OQ02": ["ISBN va nashrga ruxsat bor", "Muallif(lar) ro'yxatida o'qituvchi bor", "Nashr sanasi joriy o'quv yilida"],
    "IL01": ["Jurnal impakt-faktorli xorijiy jurnal", "Maqola chop etilgan (DOI yoki sahifalar bor)",
             "Mualliflar ro'yxatida o'qituvchi bor"],
    "IL02": ["Jurnal OAK ro'yxatida", "Jurnal muqovasi va mundarija ilova qilingan", "Mualliflar ro'yxatida o'qituvchi bor"],
    "IL03": ["Konferensiya xalqaro (xorijiy)", "To'plam muqovasi, mundarija va tezis ilova qilingan",
             "Mualliflar ro'yxatida o'qituvchi bor"],
    "IL04": ["Patent yoki foydali model guvohnomasi rasmiy", "Mualliflar ro'yxatida o'qituvchi bor"],
    "IL05": ["DGU yoki mualliflik huquqi guvohnomasi rasmiy", "Mualliflar ro'yxatida o'qituvchi bor"],
    "IL06": ["Shartnoma imzolangan va muhrlangan", "Bajarilgan ishlar dalolatnomasi bor",
             "To'lov hujjati bor, miqdor (MHT) to'g'ri"],
    "IL07": ["Diplom yoki attestat nusxasi bor", "OAK qarori sanasi joriy o'quv yilida"],
    "IL08": ["Hammualliflar orasida talaba (magistr) bor", "Maqola chop etilgan"],
    "IL09": ["To'garak buyrug'i bor", "Ish rejasi va a'zolar ro'yxati bor"],
    "IL10": ["Jurnal Scopus bazasida indekslangan", "Maqola Scopus'da ko'rinadi (DOI/havola tekshirildi)"],
    "IL11": ["Oldingi va hozirgi holat skrinshotlari bor", "Miqdor — qo'shilgan iqtiboslar soni"],
    "IL12": ["Oldingi va hozirgi holat skrinshotlari bor", "Miqdor — h-indeks o'sishi"],
    "IL13": ["Buyruq yoki taklifnoma bor", "Sertifikat yoki hisobot bor"],
    "MM01": ["Mavzu va sana ko'rsatilgan", "Qatnashchilar ro'yxati yoki fotosuratlar bor"],
    "MM07": ["Post yoki maqola havolasi ochiladi", "Tadbir o'qituvchi tashabbusi bilan o'tkazilgan"],
    "MM08": ["Maqola yoki tezis chop etilgan", "Mavzu talabga mos"],
}


# KPI ballari (1 birlik uchun). Kafedra o'z tartibiga qarab administrator panelida o'zgartiradi.
POINTS = {
    "OQ01": 10, "OQ02": 6,
    "IL01": 10, "IL02": 4, "IL03": 2, "IL04": 8, "IL05": 3, "IL06": 1, "IL07": 10, "IL08": 3, "IL09": 2,
    "IL10": 8, "IL11": 0.5, "IL12": 3, "IL13": 4,
    "MM01": 1, "MM02": 1, "MM03": 1, "MM04": 1, "MM05": 1, "MM06": 1, "MM07": 0.5, "MM08": 2, "MM09": 1, "MM10": 1,
}
