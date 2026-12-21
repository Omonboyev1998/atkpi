"""ORCID va Scopus integratsiyasi.

* ORCID — ochiq API (kalit kerak emas): o'qituvchining ORCID'dagi ishlari ro'yxati olinadi va har birini
  bir bosishda "Ish yuklash" formasiga o'tkazish mumkin.
* Scopus — Elsevier API kaliti kerak (SCOPUS_API_KEY, https://dev.elsevier.com). Profil bo'yicha h-indeks,
  iqtiboslar va hujjatlar soni yangilanadi.
"""
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

log = logging.getLogger(__name__)

ORCID_RE = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", re.I)
# ORCID ish turi -> faoliyat turi kodi (taxmin; foydalanuvchi formada o'zgartirishi mumkin)
ORCID_TYPE_CATEGORY = {
    "conference-paper": "IL03", "conference-abstract": "IL03", "conference-poster": "IL03",
    "patent": "IL04", "book": "OQ01", "software": "IL05",
}


class ScholarError(Exception):
    pass


def _get_json(url, headers, timeout=15):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise ScholarError(f"server {e.code} javob qaytardi") from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise ScholarError("server bilan bog'lanib bo'lmadi") from e


def normalize_orcid(value):
    m = ORCID_RE.search(value or "")
    return m.group(1).upper() if m else ""


def _val(d, *path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def orcid_works(orcid):
    data = _get_json(f"https://pub.orcid.org/v3.0/{orcid}/works", {"Accept": "application/json"})
    works = []
    for group in data.get("group") or []:
        summary = (group.get("work-summary") or [{}])[0]
        title = _val(summary, "title", "title", "value") or ""
        if not title:
            continue
        year = _val(summary, "publication-date", "year", "value")
        month = _val(summary, "publication-date", "month", "value") or "01"
        day = _val(summary, "publication-date", "day", "value") or "01"
        doi = ""
        for ext in _val(summary, "external-ids", "external-id") or []:
            if (ext.get("external-id-type") or "").lower() == "doi":
                doi = ext.get("external-id-value") or ""
                break
        works.append({
            "title": title.strip(),
            "journal": (_val(summary, "journal-title", "value") or "").strip(),
            "year": year or "",
            "date": f"{year}-{month}-{day}" if year else "",
            "doi": doi,
            "url": f"https://doi.org/{doi}" if doi else (_val(summary, "url", "value") or ""),
            "type": summary.get("type") or "",
        })
    works.sort(key=lambda w: w["date"] or "0", reverse=True)
    return works


def scopus_metrics(author_id):
    if not settings.SCOPUS_API_KEY:
        raise ScholarError("SCOPUS_API_KEY sozlanmagan")
    data = _get_json(
        f"https://api.elsevier.com/content/author/author_id/{urllib.parse.quote(author_id)}?view=METRICS",
        {"Accept": "application/json", "X-ELS-APIKey": settings.SCOPUS_API_KEY})
    resp = (data.get("author-retrieval-response") or [{}])[0]
    core = resp.get("coredata") or {}

    def as_int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    return {
        "h_index": as_int(resp.get("h-index")),
        "citations": as_int(core.get("citation-count")) or as_int(core.get("cited-by-count")),
        "documents": as_int(core.get("document-count")),
    }


# --------------------------------------------------------------------------- view'lar

@login_required
def orcid_view(request):
    from activities.services import activities_for

    user = request.user
    orcid = normalize_orcid(user.orcid)
    works, error = [], ""
    if not orcid:
        error = "Profilingizda ORCID ko'rsatilmagan. Avval profilga ORCID ID ni kiriting (masalan 0000-0002-1825-0097)."
    else:
        try:
            works = orcid_works(orcid)
        except ScholarError as e:
            error = f"ORCID ma'lumotini olib bo'lmadi: {e}."
    existing = list(activities_for(user).values_list("title", "link"))
    titles = {(t or "").strip().lower() for t, _ in existing}
    links = {(l or "").strip().lower() for _, l in existing if l}
    for w in works:
        w["added"] = w["title"].lower() in titles or (w["url"] and w["url"].lower() in links)
        params = {"title": w["title"][:500], "source": w["journal"][:300], "link": w["url"]}
        if w["date"]:
            params["date"] = w["date"]
        code = ORCID_TYPE_CATEGORY.get(w["type"])
        if code:
            params["category_code"] = code
        w["create_url"] = reverse("activity_create") + "?" + urllib.parse.urlencode(params)
    return render(request, "accounts/orcid.html", {"orcid": orcid, "works": works, "error": error})


@login_required
@require_POST
def scopus_refresh(request):
    user = request.user
    if not user.scopus_id:
        messages.error(request, "Profilingizda Scopus Author ID ko'rsatilmagan.")
        return redirect("profile_edit")
    try:
        m = scopus_metrics(user.scopus_id.strip())
    except ScholarError as e:
        messages.error(request, f"Scopus ma'lumotini olib bo'lmadi: {e}.")
        return redirect("profile_edit")
    changed = []
    if m["h_index"] is not None:
        user.h_index = m["h_index"]
        changed.append("h_index")
    if m["citations"] is not None:
        user.scopus_citations = m["citations"]
        changed.append("scopus_citations")
    if changed:
        user.save(update_fields=changed)
        messages.success(request, f"Scopus: h-indeks {user.h_index}, iqtiboslar {user.scopus_citations}"
                                  + (f", hujjatlar {m['documents']}" if m["documents"] is not None else "") + ".")
    else:
        messages.warning(request, "Scopus javobida ko'rsatkichlar topilmadi.")
    return redirect("profile_edit")
