# -*- coding: utf-8 -*-
r"""Sistem kayit defteri: ucretsiz HTTP uzerinden calisan birebir yapilabilir
sistemler.

Tasarim: Her sistem bir tanimdir. Tanim JSON katalogunda (app/systems_catalog.json)
tutulur; boylece yeni bir sistem eklemek icin tek satirlik JSON yeterlidir.
Yerel (Python) sistemler de ayni kayit defterine eklenir.

Tanim alanlari:
  id        : benzersiz kimlik
  ad        : gorunen ad
  kategori  : gruplama (hava, ekonomi, bilgi, arac, yasam, ...)
  not       : kisa aciklama
  url       : URL sablonu ({q} sorgu, {p1} {p2} ek parametreler)
  method    : GET (varsayilan) / POST
  headers   : ek HTTP basliklari
  body      : POST govdesi
  extract   : JSON icinde nokta ile yol ("rates.USD")
  fields    : [["etiket", "yol"], ...] -> satirlar
  template  : tek satirlik bicim ("USD = {rates.USD} TL")
  type      : json (varsayilan) / text / rss
  limit     : en fazla oge
  timeout   : HTTP zaman asimi (sn, varsayilan 12; yavas servisler icin artirilabilir)
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KATALOG_YOLU = os.path.join(KOK, "app", "systems_catalog.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JarvisSystems/1.0"
ZAMAN_ASIMI = 12

# Yerel (Python) sistemler: id -> {"ad", "kategori", "not", "fn"}
YEREL: Dict[str, Dict[str, Any]] = {}


def yerel_sistem(kimlik: str, ad: str, kategori: str, notu: str):
    """Yerel sistem kaydeder (dekorator gibi kullanilir)."""
    def sarmal(fn):
        YEREL[kimlik] = {"id": kimlik, "ad": ad, "kategori": kategori,
                         "not": notu, "fn": fn}
        return fn
    return sarmal


# ---------------------------------------------------------------------
# HTTP yardimcilari
# ---------------------------------------------------------------------

def _istek(url: str, method: str = "GET", headers: dict = None,
           body: str = "", timeout: int = ZAMAN_ASIMI) -> str:
    try:
        bas = {"User-Agent": UA, "Accept": "application/json, text/plain, */*",
               "Accept-Language": "tr,en;q=0.8"}
        bas.update(headers or {})
        veri = body.encode("utf-8") if body else None
        if veri:
            bas.setdefault("Content-Type", "application/json")
        istek = urllib.request.Request(url, data=veri, headers=bas, method=method)
        with urllib.request.urlopen(istek, timeout=timeout) as cev:
            return cev.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return "__HTTP_" + str(exc.code) + "__"
    except Exception:
        return ""


def _yol(veri: Any, yol: str) -> Any:
    """Nokta ile yol: "a.b.0.c" -> deger."""
    if not yol:
        return veri
    cur = veri
    for parca in str(yol).split("."):
        if cur is None:
            return None
        if isinstance(cur, list):
            try:
                cur = cur[int(parca)]
                continue
            except Exception:
                return None
        if isinstance(cur, dict):
            cur = cur.get(parca)
            continue
        return None
    return cur


def _bicim(sablon: str, veri: Any) -> str:
    """{yol} ifadelerini JSON veriden doldurur."""
    def degistir(m):
        deger = _yol(veri, m.group(1))
        if deger is None:
            return ""
        if isinstance(deger, (dict, list)):
            return json.dumps(deger, ensure_ascii=False)[:300]
        return str(deger)
    return re.sub(r"\{([^{}]+)\}", degistir, sablon or "")


def _kisalt(deger: Any, uzunluk: int = 300) -> str:
    if deger is None:
        return ""
    if isinstance(deger, (dict, list)):
        deger = json.dumps(deger, ensure_ascii=False)
    s = re.sub(r"\s+", " ", str(deger)).strip()
    return s[:uzunluk]


# ---------------------------------------------------------------------
# Katalog
# ---------------------------------------------------------------------

def katalog_yukle() -> List[Dict[str, Any]]:
    try:
        with open(KATALOG_YOLU, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
        liste = veri.get("sistemler") if isinstance(veri, dict) else veri
        if isinstance(liste, list):
            return [x for x in liste if isinstance(x, dict) and x.get("id")]
    except Exception:
        pass
    return []


def listele() -> List[Dict[str, Any]]:
    """Tum sistemleri (katalog + yerel) listeler."""
    cikti = []
    for s in katalog_yukle():
        cikti.append({
            "id": s.get("id", ""),
            "ad": s.get("ad", s.get("id", "")),
            "kategori": s.get("kategori", "diger"),
            "not": s.get("not", ""),
            "tip": "http",
            "ornek": s.get("ornek", ""),
        })
    for s in YEREL.values():
        cikti.append({
            "id": s["id"], "ad": s["ad"], "kategori": s["kategori"],
            "not": s["not"], "tip": "yerel", "ornek": "",
        })
    cikti.sort(key=lambda x: (x["kategori"], x["ad"]))
    return cikti


def kategoriler() -> List[str]:
    return sorted(set(x["kategori"] for x in listele()))


def bul(kimlik: str) -> Optional[Dict[str, Any]]:
    for s in listele():
        if s["id"] == str(kimlik or "").strip().lower():
            return s
    return None


# ---------------------------------------------------------------------
# Calistirma
# ---------------------------------------------------------------------

def _rss_oge(metin: str, limit: int = 5) -> List[str]:
    cikti = []
    for blok in re.findall(r"<item[^>]*>(.*?)</item>", metin, re.S)[:limit]:
        baslik = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>",
                           blok, re.S)
        link = re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>",
                         blok, re.S)
        if baslik:
            cikti.append("- " + _kisalt(baslik.group(1), 160)
                         + (" | " + _kisalt(link.group(1), 120) if link else ""))
    return cikti


def calistir_http(tanim: Dict[str, Any], sorgu: str) -> Dict[str, Any]:
    q = urllib.parse.quote(str(sorgu or ""))
    url = str(tanim.get("url") or "")
    if not url:
        return {"ok": False, "hata": "URL tanimi yok."}
    url = url.replace("{q}", q)
    for i in range(1, 6):
        url = url.replace("{p" + str(i) + "}", urllib.parse.quote(str(tanim.get("p" + str(i)) or "")))
    metin = _istek(url, str(tanim.get("method") or "GET"),
                   tanim.get("headers"), str(tanim.get("body") or ""),
                   int(tanim.get("timeout") or ZAMAN_ASIMI))
    if not metin:
        return {"ok": False, "hata": "Servis yanit vermedi (" + url[:90] + ")"}
    if metin.startswith("__HTTP_"):
        kod = metin.replace("__HTTP_", "").replace("__", "")
        return {"ok": False, "hata": "HTTP " + kod + " (" + url[:70] + ")"}
    tip = str(tanim.get("type") or "json")
    if tip == "rss":
        satirlar = _rss_oge(metin, int(tanim.get("limit") or 5))
        return {"ok": bool(satirlar), "cikti": chr(10).join(satirlar) or "Sonuc yok.",
                "kaynak": url}
    if tip == "text":
        return {"ok": True, "cikti": _kisalt(metin, 2000), "kaynak": url}
    try:
        veri = json.loads(metin)
    except Exception:
        return {"ok": True, "cikti": _kisalt(metin, 2000), "kaynak": url}
    if tanim.get("template"):
        return {"ok": True, "cikti": _bicim(str(tanim["template"]), veri),
                "kaynak": url}
    if tanim.get("fields"):
        satirlar = []
        for alan in tanim["fields"]:
            if isinstance(alan, (list, tuple)) and len(alan) >= 2:
                etiket, yol = str(alan[0]), str(alan[1])
            else:
                etiket, yol = "", str(alan)
            deger = _yol(veri, yol)
            if deger is None:
                continue
            satirlar.append((etiket + ": " if etiket else "") + _kisalt(deger, 260))
        return {"ok": bool(satirlar), "cikti": chr(10).join(satirlar) or "Sonuc yok.",
                "kaynak": url}
    if tanim.get("extract"):
        deger = _yol(veri, str(tanim["extract"]))
        return {"ok": deger is not None, "cikti": _kisalt(deger, 1200),
                "kaynak": url}
    return {"ok": True, "cikti": _kisalt(veri, 1500), "kaynak": url}


def _calistir_ham(kimlik: str, sorgu: str = "") -> Dict[str, Any]:
    """Sistemi calistirir (onbelleksiz). Doner: {ok, ad, cikti, hata, kategori}"""
    s = bul(kimlik)
    if not s:
        return {"ok": False, "ad": str(kimlik), "cikti": "",
                "hata": "Sistem bulunamadi: " + str(kimlik),
                "kategori": "diger"}
    if s["tip"] == "yerel":
        kayit = YEREL.get(s["id"])
        if not kayit:
            return {"ok": False, "ad": s["ad"], "cikti": "",
                    "hata": "Yerel sistem tanimi kayip.", "kategori": s["kategori"]}
        try:
            cikti = kayit["fn"](sorgu)
            return {"ok": True, "ad": s["ad"], "cikti": str(cikti),
                    "hata": "", "kategori": s["kategori"]}
        except Exception as exc:
            return {"ok": False, "ad": s["ad"], "cikti": "",
                    "hata": str(exc)[:200], "kategori": s["kategori"]}
    tanim = None
    for t in katalog_yukle():
        if t.get("id") == s["id"]:
            tanim = t
            break
    if tanim is None:
        return {"ok": False, "ad": s["ad"], "cikti": "",
                "hata": "Tanim bulunamadi.", "kategori": s["kategori"]}
    sonuc = calistir_http(tanim, sorgu)
    sonuc["ad"] = s["ad"]
    sonuc["kategori"] = s["kategori"]
    sonuc.setdefault("hata", "")
    sonuc.setdefault("cikti", "")
    return sonuc


# ---------------------------------------------------------------------
# Onbellek, toplu calistirma, bulanik arama ve saglik (v1.13)
# ---------------------------------------------------------------------

ONBELLEK_SN = 60
_ONBELLEK: Dict[str, Dict[str, Any]] = {}


def onbellek_temizle() -> int:
    """Onbellegi bosaltir."""
    adet = len(_ONBELLEK)
    _ONBELLEK.clear()
    return adet


def calistir(kimlik: str, sorgu: str = "", onbellek: bool = True) -> Dict[str, Any]:
    """Sistemi calistirir; basarili sonuc 60 sn onbelleklenir (akisilik)."""
    anahtar = (str(kimlik or "").strip().lower() + "|"
                + str(sorgu or "").strip()[:120])
    if onbellek:
        kayit = _ONBELLEK.get(anahtar)
        if kayit and (time.time() - float(kayit.get("ts") or 0)) < ONBELLEK_SN:
            sonuc = dict(kayit.get("sonuc") or {})
            sonuc["onbellek"] = True
            return sonuc
    sonuc = _calistir_ham(kimlik, sorgu)
    sonuc["onbellek"] = False
    if sonuc.get("ok"):
        _ONBELLEK[anahtar] = {"ts": time.time(), "sonuc": dict(sonuc)}
        if len(_ONBELLEK) > 400:
            eskiler = sorted(_ONBELLEK.items(), key=lambda x: x[1]["ts"])[:100]
            for k, _v in eskiler:
                _ONBELLEK.pop(k, None)
    return sonuc


def calistir_toplu(kimlikler: List[str], sorgu: str = "") -> List[Dict[str, Any]]:
    """Birden fazla sistemi sirayla calistirir (en fazla 6)."""
    cikti: List[Dict[str, Any]] = []
    for kimlik in (kimlikler or [])[:6]:
        sonuc = calistir(kimlik, sorgu)
        sonuc["id"] = kimlik
        cikti.append(sonuc)
    return cikti


def ara_sistem(sorgu: str, en_fazla: int = 30) -> List[Dict[str, Any]]:
    """Bulanik sistem aramasi (kimlik, ad, not, kategori)."""
    q = (sorgu or "").strip().lower()
    if not q:
        return listele()[:en_fazla]
    kelimeler = [w for w in re.split(r"\s+", q) if len(w) > 1]
    puanli = []
    for s in listele():
        havuz = (" ".join([str(s.get("id") or ""), str(s.get("ad") or ""),
                           str(s.get("not") or ""), str(s.get("kategori") or "")])).lower()
        puan = 0.0
        for k in kelimeler:
            if k in havuz:
                puan += 3.0 if k in str(s.get("id") or "").lower() else 1.5
        if puan > 0:
            puanli.append((puan, s))
    puanli.sort(key=lambda x: -x[0])
    return [s for _, s in puanli[:en_fazla]]


def saglik() -> Dict[str, Any]:
    """Katalog saglik kontrolu."""
    tanimlar = katalog_yukle()
    kimlikler = [t.get("id") for t in tanimlar]
    tekrar = sorted(set([k for k in kimlikler if k and kimlikler.count(k) > 1]))
    eksik = [t.get("id") for t in tanimlar if not t.get("url")]
    kategoriler_ = {}
    for t in tanimlar:
        ad = t.get("kategori") or "diger"
        kategoriler_[ad] = kategoriler_.get(ad, 0) + 1
    return {"ok": bool(tanimlar), "katalog": len(tanimlar), "yerel": len(YEREL),
            "kategori": len(kategoriler_), "tekrar_id": tekrar[:10],
            "url_eksik": eksik[:10], "onbellek": len(_ONBELLEK),
            "detay": str(len(tanimlar)) + " HTTP + " + str(len(YEREL)) + " yerel sistem"}

# ---------------------------------------------------------------------
# Yerel sistemler
# ---------------------------------------------------------------------

@yerel_sistem("tarih-saat", "Tarih ve Saat", "zaman", "Anlik tarih/saat ve hafta gunu")
def _tarih(sorgu: str) -> str:
    import datetime
    now = datetime.datetime.now()
    gunler = ["Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma", "Cumartesi", "Pazar"]
    return (now.strftime("%Y-%m-%d %H:%M:%S") + " (" + gunler[now.weekday()] + ")"
            + chr(10) + "ISO: " + now.isoformat(timespec="seconds")
            + chr(10) + "Unix: " + str(int(now.timestamp())))


@yerel_sistem("hesap-makinesi", "Hesap Makinesi", "arac", "Matematik ifadesi hesaplar")
def _hesap(sorgu: str) -> str:
    if not sorgu.strip():
        return "Ornek: (12+8)*3 / 2"
    if re.search(r"[^0-9+\-*/().,%\s]", sorgu):
        return "Sadece sayi ve +-*/() kullanilabilir."
    sonuc = eval(sorgu.strip(), {"__builtins__": {}}, {})  # noqa: S307
    return str(sorgu.strip()) + " = " + str(sonuc)


@yerel_sistem("birim-cevirici", "Birim Cevirici", "arac", "Uzunluk, agirlik, sicaklik, veri")
def _birim(sorgu: str) -> str:
    s = (sorgu or "").strip().lower()
    tablolar = [
        ("km", "mil", 0.621371, ["km", "kilometre", "kilometre", "kilometer"]),
        ("kg", "pound", 2.20462, ["kg", "kilogram"]),
        ("c", "f", None, ["c", "celsius", "sicaklik", "derece"]),
        ("f", "c", None, ["f", "fahrenheit"]),
        ("m", "ft", 3.28084, ["m", "metre", "meter"]),
        ("gb", "mb", 1024, ["gb", "gigabayt"]),
        ("mb", "kb", 1024, ["mb", "megabayt"]),
        ("kb", "mb", 1 / 1024, ["kb", "kilobayt"]),
        ("l", "gal", 0.264172, ["l", "litre"]),
    ]
    sayi = re.search(r"(-?[0-9]+(?:[.,][0-9]+)?)", s)
    if not sayi:
        return "Ornek: 100 km -> mil"
    deger = float(sayi.group(1).replace(",", "."))
    hedef = None
    for birim, hedef_ad, carpan, anahtar in tablolar:
        if any(a in s for a in anahtar):
            hedef = (birim, hedef_ad, carpan)
            break
    if not hedef:
        return "Bilinmeyen birim. Secenekler: " + ", ".join(x[0] for x in tablolar)
    birim, hedef_ad, carpan = hedef
    if carpan is None:
        if birim == "c":
            sonuc = deger * 9 / 5 + 32
        else:
            sonuc = (deger - 32) * 5 / 9
        return str(deger) + " " + birim.upper() + " = " + (str(round(sonuc, 2)) + " " + hedef_ad.upper())
    return (str(deger) + " " + birim.upper() + " = "
            + str(round(deger * carpan, 4)) + " " + hedef_ad.upper())


@yerel_sistem("metin-istatistik", "Metin Istatistigi", "arac", "Kelime, karakter, satir sayisi")
def _istatistik(sorgu: str) -> str:
    if not sorgu:
        return "Metni yapistirip gonderin."
    kelimeler = sorgu.split()
    return (chr(10).join([
        "Karakter: " + str(len(sorgu)),
        "Kelime: " + str(len(kelimeler)),
        "Satir: " + str(len(sorgu.splitlines())),
        "Paragraf: " + str(len(sorgu.split(chr(10) + chr(10)))),
        "En uzun kelime: " + (max(kelimeler, key=len) if kelimeler else "-"),
    ]))


@yerel_sistem("base64", "Base64", "arac", "Base64 kodlama / cozme")
def _base64(sorgu: str) -> str:
    import base64
    s = sorgu or ""
    if not s.strip():
        return "Metin girin."
    try:
        coz = base64.b64decode(s + "=" * (-len(s) % 4), validate=False).decode("utf-8", "replace")
        return "Cozuldu: " + coz[:600]
    except Exception:
        return "Kodlandi: " + base64.b64encode(s.encode("utf-8")).decode("ascii")[:600]


@yerel_sistem("url-kodlama", "URL Kodlama", "arac", "URL encode / decode")
def _urlkod(sorgu: str) -> str:
    s = sorgu or ""
    if not s.strip():
        return "Metin girin."
    if "%" in s:
        return "Cozuldu: " + urllib.parse.unquote(s)[:600]
    return "Kodlandi: " + urllib.parse.quote(s)[:600]


@yerel_sistem("sha256", "SHA-256", "arac", "Metin ozeti (SHA-256)")
def _sha(sorgu: str) -> str:
    import hashlib
    if not sorgu:
        return "Metin girin."
    return hashlib.sha256(sorgu.encode("utf-8")).hexdigest()


@yerel_sistem("uuid", "UUID Uret", "arac", "Rastgele UUID (v4)")
def _uuid(sorgu: str) -> str:
    import uuid
    return str(uuid.uuid4())


@yerel_sistem("parola-uret", "Parola Uret", "guvenlik", "Guclu rastgele parola")
def _parola(sorgu: str) -> str:
    import secrets
    import string
    n = 16
    m = re.search(r"([0-9]{1,3})", sorgu or "")
    if m:
        n = max(8, min(64, int(m.group(1))))
    alfabe = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    return "".join(secrets.choice(alfabe) for _ in range(n))


@yerel_sistem("regex-test", "Regex Test", "arac", "Desen ve metin ile eslesme")
def _regex(sorgu: str) -> str:
    parca = (sorgu or "").split("|||")
    if len(parca) < 2:
        return "Format: desen|||metin"
    desen, metin = parca[0].strip(), parca[1]
    try:
        es = re.findall(desen, metin, re.S)
    except Exception as exc:
        return "Desen hatasi: " + str(exc)[:120]
    if not es:
        return "Eslesme yok."
    return (str(len(es)) + " eslesme:" + chr(10)
            + chr(10).join("- " + _kisalt(x if isinstance(x, str) else str(x), 200)
                          for x in es[:20]))


@yerel_sistem("json-formatter", "JSON Formatter", "arac", "JSON duzenler")
def _jsonfmt(sorgu: str) -> str:
    try:
        return json.dumps(json.loads(sorgu or ""), ensure_ascii=False, indent=2)[:2000]
    except Exception as exc:
        return "JSON hatasi: " + str(exc)[:150]


@yerel_sistem("renk-kodu", "Renk Kodu", "tasarim", "Renk kodu -> RGB/HSL")
def _renk(sorgu: str) -> str:
    s = (sorgu or "").strip()
    if not s.startswith("#"):
        return "Format: #RRGGBB"
    try:
        r = int(s[1:3], 16)
        g = int(s[3:5], 16)
        b = int(s[5:7], 16)
    except Exception:
        return "Gecersiz renk."
    import colorsys
    h, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return (s.upper() + chr(10) + "RGB: " + str(r) + ", " + str(g) + ", " + str(b)
            + chr(10) + "HSL: " + str(int(h * 360)) + ", "
            + str(int(sat * 100)) + "%, " + str(int(l * 100)) + "%")


@yerel_sistem("yazi-donusum", "Yazi Donusum", "arac", "Buyuk/kucuk harf, kirpma")
def _yazi(sorgu: str) -> str:
    s = sorgu or ""
    return (chr(10).join([
        "Buyuk: " + s.upper(),
        "Kucuk: " + s.lower(),
        "Baslik: " + s.title(),
        "Kelime: " + str(len(s.split())),
    ]))


@yerel_sistem("yildiz", "Yildiz Matrisi", "eglence", "N x N yildiz")
def _yildiz(sorgu: str) -> str:
    m = re.search(r"([0-9]{1,2})", sorgu or "")
    n = max(1, min(30, int(m.group(1)) if m else 5))
    return chr(10).join(" ".join("*" if i == j or i + j == n - 1 else " "
                                 for j in range(n)) for i in range(n))


@yerel_sistem("fibonacci", "Fibonacci", "matematik", "Fibonacci sayilari")
def _fib(sorgu: str) -> str:
    m = re.search(r"([0-9]{1,4})", sorgu or "")
    n = min(200, int(m.group(1)) if m else 20)
    a, b = 0, 1
    out = []
    for _ in range(n):
        out.append(str(a))
        a, b = b, a + b
    return ", ".join(out)


@yerel_sistem("asal-sayi", "Asal Sayi", "matematik", "Asal sayi kontrolu")
def _asal(sorgu: str) -> str:
    m = re.search(r"([0-9]{1,12})", sorgu or "")
    if not m:
        return "Sayi girin."
    n = int(m.group(1))
    if n < 2:
        return str(n) + " asal degil."
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return str(n) + " asal degil (" + str(i) + " bolunur)."
    return str(n) + " asal sayi."


@yerel_sistem("qr-metin", "QR Metin", "arac", "Metni QR icerik olarak hazirlar")
def _qr(sorgu: str) -> str:
    import urllib.parse
    s = (sorgu or "").strip()
    if not s:
        return "Metin girin."
    return ("QR icerik (api.qrserver.com): " + chr(10)
            + "https://api.qrserver.com/v1/create-qr-code/?size=220x220&data="
            + urllib.parse.quote(s))


@yerel_sistem("hava-kodu", "Hava Kodu", "hava", "WMO hava kodunun aciklamasi")
def _havakod(sorgu: str) -> str:
    try:
        import weather as _w
    except Exception:
        return "Hava modulu yuklu degil."
    kod = int(re.search(r"([0-9]{1,3})", sorgu or "0").group(1))
    return "WMO " + str(kod) + ": " + _w.kod_aciklama(kod)


@yerel_sistem("sehir-hava", "Sehir Hava Durumu", "hava", "30 TR sehrinin canli hava durumu")
def _sehirhava(sorgu: str) -> str:
    try:
        import weather as _w
    except Exception:
        return "Hava modulu yuklu degil."
    g = _w.guncel((sorgu or "istanbul").strip() or "istanbul")
    if not g.get("ok"):
        return "Hava durumu alinamadi: " + str(g.get("hata"))
    c = g.get("canli") or {}
    return _w.blokla(g)


@yerel_sistem("web-arama", "Web Arama", "bilgi", "Ucretsiz HTTP web aramasi")
def _webarama(sorgu: str) -> str:
    try:
        import websearch as _ws
    except Exception:
        return "Web arama modulu yuklu degil."
    return _ws.blokla(_ws.ara(sorgu, 6)) or "Sonuc yok."


@yerel_sistem("wikipedia-ozet", "Wikipedia Ozet", "bilgi", "Wikipedia maddesi ozeti")
def _wiki(sorgu: str) -> str:
    q = urllib.parse.quote((sorgu or "").strip())
    if not q:
        return "Konu girin."
    for dil in ("tr", "en"):
        veri = _istek("https://" + dil + ".wikipedia.org/api/rest_v1/page/summary/"
                      + q, timeout=10)
        try:
            j = json.loads(veri)
            if j.get("title"):
                return (str(j.get("title")) + " (" + dil + ")" + chr(10)
                        + str(j.get("extract") or "")[:700]
                        + chr(10) + str(j.get("content_urls", {}).get("desktop", {})
                                        .get("page") or ""))
        except Exception:
            continue
    return "Wikipedia maddesi bulunamadi."


@yerel_sistem("yerel-korpus", "Yerel Korpus", "bilgi", "Indirilmis yerel veride arama")
def _korpus(sorgu: str) -> str:
    try:
        import corpus as _c
    except Exception:
        return "Korpus modulu yuklu degil."
    r = _c.ara(sorgu, 6)
    if not r:
        return "Yerel veride sonuc yok."
    return chr(10).join("- [" + x.get("bolum", "") + "] " + str(x.get("baslik"))[:90]
                        + " | " + str(x.get("alinti"))[:160] for x in r)
