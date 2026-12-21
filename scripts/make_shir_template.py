"""Namuna SHIR docx'dan shaxsiy ma'lumotlarsiz shablon yasaydi (bir marta ishlatiladi)."""
import copy, sys
import docx
from docx.oxml.ns import qn

src, dst = sys.argv[1], sys.argv[2]
d = docx.Document(src)
P = d.paragraphs

def set_runs(p, texts):
    runs = p.runs
    for i, r in enumerate(runs):
        r.text = texts[i] if i < len(texts) else ""

def find(prefix):
    for p in P:
        if p.text.strip().startswith(prefix):
            return p
    raise SystemExit("topilmadi: " + prefix)

set_runs(find("ANDIJON  DAVLAT"), ["{TASHKILOT}"])
set_runs(find("“AXBOROT"), ["“{KAFEDRA}", "”"])
set_runs(find("2026-2027 oʻquv"), ["{YIL}", "", "", " oʻquv yili uchun"])
set_runs(find("MIRZAYEVA"), ["{FISH}"])
p = find("assistent")
set_runs(p, [p.runs[0].text.replace("assistent ", "{LAVOZIM} "), "({STAVKA} meʼyor)"])
set_runs(find("2026-yil"), ["{Y1}", "-y", "il  _____ _____№____-sonli"])

# Kelishildi/Tasdiqlayman jadvalidagi yillar
for t in d.tables[:1]:
    for r in t._tbl.iter(qn("w:t")):
        if r.text and "2026" in r.text:
            r.text = r.text.replace("2026", "{Y1}")

def clear_tc(tc):
    for t in tc.iter(qn("w:t")):
        t.text = ""

# O'quv yuklamasi jadvali: raqam va fanlarni tozalash
load = d.tables[2]
for tr in load._tbl.tr_lst[2:]:
    tcs = tr.tc_lst
    texts = ["".join(x.text or "" for x in tc.iter(qn("w:t"))).strip() for tc in tcs]
    first = texts[0]
    if first in ("Jami", "Oʻquv yili boʻyicha jami") or (len(texts) > 1 and texts[1] in ("Reja", "Amalda")):
        for tc in tcs[2:]:
            clear_tc(tc)
    elif len(set(texts)) == 1 and first:      # bo'lim sarlavhasi (Kuzgi semestr, ...)
        continue
    else:
        for tc in tcs:
            clear_tc(tc)

# Faoliyat jadvallari: bitta namunaviy qator (yoki juftlik) qoldirib, qolganini o'chirish
def keep_proto(table, header, size):
    trs = table._tbl.tr_lst
    for tr in trs[header + size:]:
        table._tbl.remove(tr)
    for tr in table._tbl.tr_lst[header:]:
        for tc in tr.tc_lst:
            clear_tc(tc)

keep_proto(d.tables[1], 3, 1)   # I. O'quv-uslubiy
keep_proto(d.tables[3], 3, 2)   # II. Ilmiy (juft qator: 1-yil, 2-yil)
keep_proto(d.tables[4], 2, 1)   # III. Ustoz-shogird
keep_proto(d.tables[5], 3, 2)   # IV. Ma'naviy

# Hujjat xususiyatlaridagi muallif
d.core_properties.author = ""
d.core_properties.last_modified_by = ""
d.core_properties.title = "Oʻqituvchining shaxsiy ish rejasi"
d.save(dst)
print("ok")
