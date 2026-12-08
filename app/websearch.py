# -*- coding: utf-8 -*-
r"""Ucretsiz HTTP tabanli web aramasi.

API anahtari gerektirmeyen saglayicilar kullanilir; biri calismazsa
diğerine gecilir. Tum istekler kisa zaman asimiyla yapilir ve hata
asla sohbet akisini bozmaz.

Saglayicilar:
  1) DuckDuckGo lite  (genel web)
  2) Wikipedia API    (tr/en ansiklopedi)
  3) Stack Exchange   (yazilim / programlama)
  4) Hacker News      (teknoloji gundemi)
  5) arXiv            (akademik makale)
  6) Open Library     (kitap)
  7) Crossref         (bilimsel kaynak)
  8) GitHub API       (depo / kod)
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JarvisWebSearch/1.1"
ZAMAN_ASIMI = 10


def _url_get(url: str, timeout: int = ZAMAN_ASIMI,
             veri: bytes = None) -> str:
    """Ham metin GET/POST; hata durumunda bos metin."""
    try:
        basliklar = {"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"}
        istek = urllib.request.Request(url, data=veri, headers=basliklar)
        with urllib.request.urlopen(istek, timeout=timeout) as cev:
            return cev.read().decode("utf-8", "replace")
    except Exception:
        return ""


def _url_json(url: str, timeout: int = ZAMAN_ASIMI) -> Any:
    try:
        basliklar = {"User-Agent": UA, "Accept": "application/json"}
        istek = urllib.request.Request(url, headers=basliklar)
        with urllib.request.urlopen(istek, timeout=timeout) as cev:
            return json.loads(cev.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _temizle(metin: str, uzunluk: int = 300) -> str:
    s = re.sub(r"<[^>]+>", " ", metin or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:uzunluk]


# ---------------------------------------------------------------------
# Saglayicilar
# ---------------------------------------------------------------------

def _duckduckgo(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    veri = urllib.parse.urlencode({"q": sorgu}).encode("utf-8")
    html = _url_get("https://lite.duckduckgo.com/lite/", veri=veri)
    if not html:
        return []
    sonuclar: List[Dict[str, Any]] = []
    # DDG lite tek tirnakli nitelikler kullanir ve href class'tan once gelir.
    linkler = re.findall(
        r"<a[^>]*href=[\"']([^\"']+)[\"'][^>]*class=[\"']result-link[\"'][^>]*>(.*?)</a>",
        html, re.S)
    if not linkler:
        linkler = re.findall(
            r"<a[^>]*class=[\"']result-link[\"'][^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
            html, re.S)
    ozetler = re.findall(
        r"<td[^>]*class=[\"']result-snippet[\"'][^>]*>(.*?)</td>", html, re.S)
    for i, (baglanti, baslik) in enumerate(linkler[:limit]):
        ozet = _temizle(ozetler[i]) if i < len(ozetler) else ""
        sonuclar.append({"baslik": _temizle(baslik, 140),
                         "baglanti": baglanti,
                         "ozet": ozet,
                         "kaynak": "DuckDuckGo"})
    return sonuclar


def _wikipedia(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    cikti: List[Dict[str, Any]] = []
    for dil in ("tr", "en"):
        url = ("https://" + dil + ".wikipedia.org/w/api.php?action=query"
               "&list=search&srsearch=" + urllib.parse.quote(sorgu)
               + "&srlimit=" + str(min(limit, 5)) + "&format=json")
        veri = _url_json(url)
        try:
            for r in ((veri or {}).get("query", {}).get("search") or []):
                ad = r.get("title") or ""
                ozet = re.sub(r"<[^>]+>", "", r.get("snippet") or "")
                cikti.append({
                    "baslik": ad,
                    "baglanti": "https://" + dil + ".wikipedia.org/wiki/"
                                + urllib.parse.quote(ad.replace(" ", "_")),
                    "ozet": _temizle(ozet),
                    "kaynak": "Wikipedia/" + dil})
        except Exception:
            continue
        if len(cikti) >= limit:
            break
    return cikti[:limit]


def _stackexchange(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    url = ("https://api.stackexchange.com/2.3/search/advanced?order=desc"
           "&sort=relevance&q=" + urllib.parse.quote(sorgu)
           + "&site=stackoverflow&pagesize=" + str(min(limit, 5)) + "&filter=default")
    veri = _url_json(url)
    cikti = []
    try:
        for r in ((veri or {}).get("items") or []):
            cikti.append({
                "baslik": r.get("title") or "",
                "baglanti": r.get("link") or "",
                "ozet": ("Skor " + str(r.get("score")) + " | " + str(r.get("answer_count"))
                         + " cevap | " + (r.get("tags") or []).__str__()),
                "kaynak": "Stack Overflow"})
    except Exception:
        pass
    return cikti[:limit]


def _hackernews(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    veri = _url_json("https://hn.algolia.com/api/v1/search?query="
                     + urllib.parse.quote(sorgu) + "&hitsPerPage=" + str(min(limit, 5)))
    cikti = []
    try:
        for h in ((veri or {}).get("hits") or []):
            cikti.append({
                "baslik": h.get("title") or h.get("story_title") or "",
                "baglanti": h.get("url") or ("https://news.ycombinator.com/item?id="
                                            + str(h.get("objectID"))),
                "ozet": ("HN | " + str(h.get("points")) + " puan | "
                         + str(h.get("num_comments")) + " yorum"),
                "kaynak": "Hacker News"})
    except Exception:
        pass
    return cikti[:limit]


def _arxiv(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    url = ("http://export.arxiv.org/api/query?search_query=all:"
           + urllib.parse.quote(sorgu) + "&max_results=" + str(min(limit, 5)))
    xml = _url_get(url)
    cikti = []
    if not xml:
        return cikti
    for blok in re.findall(r"<entry>(.*?)</entry>", xml, re.S)[:limit]:
        baslik = _temizle(re.sub(r"<[^>]+>", " ",
                                  (re.search(r"<title>(.*?)</title>", blok, re.S) or
                                   [None, ""])[1]), 160)
        ozet = _temizle(re.sub(r"<[^>]+>", " ",
                                (re.search(r"<summary>(.*?)</summary>", blok, re.S) or
                                 [None, ""])[1]), 280)
        baglanti = (re.search(r'<id>(.*?)</id>', blok, re.S) or [None, ""])[1]
        cikti.append({"baslik": baslik, "baglanti": baglanti.strip(),
                      "ozet": ozet, "kaynak": "arXiv"})
    return cikti


def _openlibrary(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    veri = _url_json("https://openlibrary.org/search.json?q="
                     + urllib.parse.quote(sorgu) + "&limit=" + str(min(limit, 5)))
    cikti = []
    try:
        for d in ((veri or {}).get("docs") or []):
            cikti.append({
                "baslik": d.get("title") or "",
                "baglanti": ("https://openlibrary.org" + (d.get("key") or "")),
                "ozet": ("Yazar: " + ", ".join((d.get("author_name") or [])[:2])
                         + " | " + str(d.get("first_publish_year") or "")),
                "kaynak": "Open Library"})
    except Exception:
        pass
    return cikti[:limit]


def _crossref(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    veri = _url_json("https://api.crossref.org/works?rows=" + str(min(limit, 5))
                     + "&query=" + urllib.parse.quote(sorgu))
    cikti = []
    try:
        for it in (((veri or {}).get("message") or {}).get("items") or []):
            cikti.append({
                "baslik": " ".join((it.get("title") or [""])[0].split()),
                "baglanti": it.get("URL") or "",
                "ozet": ((it.get("container-title") or [""])[0] + " | "
                         + str(it.get("published-print") or it.get("issued") or ""))[:200],
                "kaynak": "Crossref"})
    except Exception:
        pass
    return cikti[:limit]


def _github(sorgu: str, limit: int) -> List[Dict[str, Any]]:
    veri = _url_json("https://api.github.com/search/repositories?q="
                     + urllib.parse.quote(sorgu) + "&per_page=" + str(min(limit, 5)))
    cikti = []
    try:
        for it in ((veri or {}).get("items") or []):
            cikti.append({
                "baslik": str(it.get("full_name") or ""),
                "baglanti": it.get("html_url") or "",
                "ozet": (str(it.get("description") or "") + " | "
                         + str(it.get("stargazers_count")) + " yildiz | "
                         + str(it.get("language") or ""))[:220],
                "kaynak": "GitHub"})
    except Exception:
        pass
    return cikti[:limit]


SAGLAYICILAR = [
    ("duckduckgo", _duckduckgo),
    ("wikipedia", _wikipedia),
    ("stackexchange", _stackexchange),
    ("hackernews", _hackernews),
    ("arxiv", _arxiv),
    ("github", _github),
    ("openlibrary", _openlibrary),
    ("crossref", _crossref),
]


def ara(sorgu: str, limit: int = 8, saglayici: str = "") -> Dict[str, Any]:
    """Web aramasi yapar.

    Doner:
      {"ok": bool, "sorgu": str, "sonuclar": [...], "saglayici": [...],
       "hata": str}
    """
    s = str(sorgu or "").strip()
    if len(s) < 2:
        return {"ok": False, "sorgu": s, "sonuclar": [], "saglayici": [],
                "hata": "Arama metni cok kisa."}
    try:
        limit = max(1, min(25, int(limit)))
    except Exception:
        limit = 8
    sonuclar: List[Dict[str, Any]] = []
    kullanilan: List[str] = []
    sirali = SAGLAYICILAR
    if saglayici:
        sirali = [x for x in SAGLAYICILAR if x[0] == saglayici] or SAGLAYICILAR
    for ad, fonk in sirali:
        try:
            bulunan = fonk(s, limit) or []
        except Exception:
            bulunan = []
        if bulunan:
            kullanilan.append(ad)
            for b in bulunan:
                if len(sonuclar) >= limit:
                    break
                b["sorgu"] = s
                sonuclar.append(b)
        if len(sonuclar) >= limit:
            break
    return {"ok": bool(sonuclar), "sorgu": s, "sonuclar": sonuclar,
            "saglayici": kullanilan,
            "hata": "" if sonuclar else "Web aramasinda sonuc bulunamadi."}


def blokla(r: Dict[str, Any]) -> str:
    """ara() sonucunu model icin kisa metne cevirir."""
    if not r.get("ok"):
        return ""
    sat = ["WEB ARAMASI (" + str(r.get("sorgu") or "") + "; kaynak: "
           + ", ".join(r.get("saglayici") or []) + "):"]
    for i, b in enumerate((r.get("sonuclar") or [])[:5]):
        sat.append((str(i + 1) + ". " + str(b.get("baslik") or "")[:110]
                    + " | " + str(b.get("kaynak") or "")
                    + " | " + str(b.get("baglanti") or "")[:110]
                    + " | " + str(b.get("ozet") or "")[:200]))
    return "\n".join(sat)


def ozet(sorgu: str, limit: int = 5) -> str:
    """Modele verilecek kisa web arama blogu."""
    return blokla(ara(sorgu, limit))
