# -*- coding: utf-8 -*-
r"""Uretkenlik modulu (v1.13).

Yapilacaklar, notlar, dogal dil ile hesap, tarih hesabi, birim donusturme,
karsilastirma, plan cikarimi ve kontrol listesi.

Ozellik haritasi:
  U01 yapilacak listesi  -> todo_ekle / todo_liste / todo_tamamla / todo_sil
  U02 not alma           -> not_ekle / not_liste
  U03 dogal dil hesap    -> hesapla
  U04 tarih hesabi       -> tarih_hesabi
  U05 birim donusturme   -> birim_degistir
  U06 karsilastirma      -> karsilastir
  U07 plan cikarimi       -> plan_cikar
  U08 kontrol listesi    -> kontrol_et
  U09 hizli sablon       -> sablonlar
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional

TODO_ANAHTAR = "uretim.todo"
NOT_ANAHTAR = "uretim.not"


def _norm(metin: str) -> str:
    """Turkce karakterleri ASCIIye indirger (eslesme icin)."""
    out = (metin or "").lower()
    for a, b in (("ı", "i"), ("ş", "s"), ("ğ", "g"), ("ü", "u"), ("ö", "o"),
                 ("ç", "c"), ("İ", "i")):
        out = out.replace(a, b)
    return out


def _oku(memory, anahtar: str, varsayilan: Any) -> Any:
    try:
        ham = memory.get_setting(anahtar, "")
        if ham:
            return json.loads(ham)
    except Exception:
        pass
    return varsayilan


def _yaz(memory, anahtar: str, veri: Any) -> None:
    try:
        memory.set_setting(anahtar, json.dumps(veri, ensure_ascii=False))
    except Exception:
        pass


# =====================================================================
# U01  YAPILACAKLAR
# =====================================================================


def todo_ekle(memory, metin: str, oncelik: str = "normal") -> Dict[str, Any]:
    """Listeye yeni madde ekler."""
    metin = (metin or "").strip()
    if not metin:
        return {"ok": False, "hata": "Bos madde."}
    liste = _oku(memory, TODO_ANAHTAR, [])
    if not isinstance(liste, list):
        liste = []
    madde = {"id": int(time.time() * 1000) % 100000000, "metin": metin[:300],
             "durum": "bekliyor", "oncelik": oncelik, "ts": time.time()}
    liste.append(madde)
    _yaz(memory, TODO_ANAHTAR, liste[-300:])
    return {"ok": True, "id": madde["id"], "metin": madde["metin"],
            "adet": len(liste)}


def todo_liste(memory, durum: str = "") -> List[Dict[str, Any]]:
    """Yapilacak listesini doner (bos durum = hepsi)."""
    liste = _oku(memory, TODO_ANAHTAR, [])
    if not isinstance(liste, list):
        return []
    if durum:
        liste = [x for x in liste if str(x.get("durum")) == durum]
    return list(reversed(liste))[:100]


def todo_tamamla(memory, kimlik) -> Dict[str, Any]:
    """Maddenin durumunu degistirir (bekliyor <-> tamamlandi)."""
    liste = _oku(memory, TODO_ANAHTAR, [])
    if not isinstance(liste, list):
        return {"ok": False, "hata": "Liste yok."}
    hedef = str(kimlik or "").strip()
    for x in liste:
        if (str(x.get("id")) == hedef or hedef in str(x.get("metin", "")).lower()):
            x["durum"] = "tamamlandi" if x.get("durum") != "tamamlandi" else "bekliyor"
            x["ts"] = time.time()
            _yaz(memory, TODO_ANAHTAR, liste)
            return {"ok": True, "id": x.get("id"), "metin": x.get("metin"),
                    "durum": x.get("durum")}
    return {"ok": False, "hata": "Madde bulunamadi: " + hedef}


def todo_sil(memory, kimlik) -> Dict[str, Any]:
    """Maddeleri siler (kimlik veya metin eslesmesi)."""
    liste = _oku(memory, TODO_ANAHTAR, [])
    if not isinstance(liste, list):
        return {"ok": False, "hata": "Liste yok."}
    hedef = str(kimlik or "").strip().lower()
    yeni = [x for x in liste
            if not (str(x.get("id")) == hedef or hedef in str(x.get("metin", "")).lower())]
    _yaz(memory, TODO_ANAHTAR, yeni)
    return {"ok": True, "silinen": len(liste) - len(yeni), "kalan": len(yeni)}


# =====================================================================
# U02  NOT ALMA
# =====================================================================


def not_ekle(memory, baslik: str, icerik: str = "") -> Dict[str, Any]:
    """Notu kalici olarak saklar."""
    baslik = (baslik or "").strip()[:120]
    icerik = (icerik or "").strip()[:4000]
    if not baslik and not icerik:
        return {"ok": False, "hata": "Bos not."}
    liste = _oku(memory, NOT_ANAHTAR, [])
    if not isinstance(liste, list):
        liste = []
    kayit = {"id": int(time.time() * 1000) % 100000000,
             "baslik": baslik, "icerik": icerik, "ts": time.time()}
    liste.append(kayit)
    _yaz(memory, NOT_ANAHTAR, liste[-200:])
    return {"ok": True, "id": kayit["id"], "baslik": baslik, "adet": len(liste)}


def not_liste(memory, limit: int = 20) -> List[Dict[str, Any]]:
    """Notlari listeler (yeni once)."""
    liste = _oku(memory, NOT_ANAHTAR, [])
    if not isinstance(liste, list):
        return []
    return list(reversed(liste))[:limit]


# =====================================================================
# U03  DOGAL DIL HESAP
# =====================================================================

SAYI_SOZLERI = {
    "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7,
    "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30, "kirk": 40,
    "elli": 50, "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90,
    "yuz": 100, "bin": 1000, "milyon": 1000000, "milyar": 1000000000,
}

ISLETLER = {
    "topla": "+", "toplam": "+", "ekle": "+", "arti": "+", "carp": "*",
    "carpan": "*", "carpmak": "*", "carpimi": "*", "cikar": "-", "eksi": "-",
    "bol": "/", "bolmek": "/", "bolumu": "/",
}


def _sayi(metin: str) -> Optional[float]:
    """Metindeki ilk sayiyi bulur (rakam veya yazili)."""
    m = re.search(r"-?\d+(?:[.,]\d+)?", metin or "")
    if m:
        try:
            return float(m.group(0).replace(",", "."))
        except Exception:
            return None
    kelimeler = re.findall(r"[a-z]+", (metin or "").lower())
    toplam = 0.0
    bulundu = False
    for k in kelimeler:
        if k in SAYI_SOZLERI:
            toplam += SAYI_SOZLERI[k]
            bulundu = True
    return toplam if bulundu else None


def hesapla(metin: str) -> Dict[str, Any]:
    """Dogal dille yazilan hesabi cozer (LLM yok, guvenli)."""
    s = _norm(metin).strip()
    if not s:
        return {"ok": False, "hata": "Bos ifade."}
    # 1) Yuzde: "yuzde 20 artı" / "%20"
    yuzde = re.search(r"(?:yuzde|%)\s*(\d+(?:[.,]\d+)?)", s.lower())
    if yuzde:
        oran = float(yuzde.group(1).replace(",", "."))
        sayi = _sayi(s.replace(yuzde.group(0), ""))
        if sayi is not None:
            artan = "eksi" not in s.lower() and "-" not in s
            sonuc = sayi * (1 + oran / 100.0) if artan else sayi * (1 - oran / 100.0)
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": round(sonuc, 4),
                    "tip": "yuzde"}
    # 2) Parantezli aritmetik (yaln rakam ve isaretler)
    if re.match(r"^[\d\s+\-*/().,]+$", s):
        try:
            sonuc = eval(s.replace(",", "."), {"__builtins__": {}}, {})  # noqa: S307
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": round(float(sonuc), 6),
                    "tip": "aritmetik"}
        except Exception:
            pass
    # 3) Kelimeyle yazilmis islem: "12 ile 5 carp", "yuz on bes"
    low = s.lower()
    for kelime, isaret in ISLETLER.items():
        if kelime in low:
            parcalar = re.split(r"\b" + kelime + r"\b", low)
            if len(parcalar) >= 2:
                a = _sayi(parcalar[0])
                b = _sayi(parcalar[1])
                if a is not None and b is not None:
                    if isaret == "+":
                        sonuc = a + b
                    elif isaret == "-":
                        sonuc = a - b
                    elif isaret == "*":
                        sonuc = a * b
                    else:
                        sonuc = (a / b) if b else 0
                    return {"ok": True, "ifade": (metin or "").strip(), "sonuc": round(float(sonuc), 6),
                            "tip": "kelime"}
    # 4) "3 sayisinin kare koku" gibi tek sayi ifadeleri
    sayi = _sayi(s)
    if sayi is not None:
        if "kare" in low and "kok" not in low:
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": sayi * sayi, "tip": "kare"}
        if "kok" in low:
            if sayi < 0:
                return {"ok": False, "hata": "Negatif sayinin kare koku yok."}
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": round(sayi ** 0.5, 6), "tip": "kok"}
        if "faktoriyel" in low:
            sonuc = 1
            for i in range(1, int(sayi) + 1):
                sonuc *= i
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": sonuc, "tip": "faktoriyel"}
        if "asal" in low:
            n = int(sayi)
            asal = n > 1 and all(n % i for i in range(2, int(n ** 0.5) + 1))
            return {"ok": True, "ifade": (metin or "").strip(), "sonuc": asal, "tip": "asal"}
        return {"ok": True, "ifade": (metin or "").strip(), "sonuc": sayi, "tip": "sayi"}
    return {"ok": False, "hata": "Hesaplanamadi: " + s[:80]}


# =====================================================================
# U04  TARIH HESABI
# =====================================================================


def tarih_hesabi(metin: str) -> Dict[str, Any]:
    """Zamanla ilgili sorulari hesaplar (gun/saat/hafta donusumu)."""
    import datetime as _dt
    s = _norm(metin)
    now = _dt.datetime.now()
    m = re.search(r"(\d+)\s*(dakika|saat|gun|hafta|ay|yil)", s)
    if m:
        adet = int(m.group(1))
        birim = m.group(2)
        hedef = re.search(r"ka[cç]\s*(dakika|saat|gun|hafta|ay)", s)
        if hedef:
            hedef_birim = hedef.group(1)
            tablo = {"dakika": {"dakika": 1, "saat": 60, "gun": 1440, "hafta": 10080,
                               "ay": 43200},
                     "saat": {"dakika": 60, "saat": 1, "gun": 24, "hafta": 168,
                              "ay": 720},
                     "gun": {"dakika": 1440, "saat": 24, "gun": 1, "hafta": 7,
                             "ay": 30},
                     "hafta": {"dakika": 10080, "saat": 168, "gun": 7, "hafta": 1,
                               "ay": 4},
                     "ay": {"dakika": 43200, "saat": 720, "gun": 30, "hafta": 4,
                            "ay": 1},
                     "yil": {"dakika": 525600, "saat": 8760, "gun": 365,
                             "hafta": 52, "ay": 12}}
            if birim in tablo and hedef_birim in tablo[birim]:
                sonuc = adet * tablo[birim][hedef_birim]
                return {"ok": True, "ifade": metin, "sonuc": sonuc,
                        "tip": str(adet) + " " + birim + " = " + str(sonuc) + " " +
                        hedef_birim}
    # "3 gün sonra hangi gün" / "yarin"
    m2 = re.search(r"(\d+)\s*(gun|hafta)\s*(sonra|once)", s)
    if m2:
        adet = int(m2.group(1))
        delta = _dt.timedelta(days=adet * (7 if m2.group(2) == "hafta" else 1))
        hedef = now + delta if m2.group(3) == "sonra" else now - delta
        gunler = ["Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma", "Cumartesi",
                  "Pazar"]
        return {"ok": True, "ifade": metin, "sonuc": hedef.strftime("%d.%m.%Y"),
                "gun": gunler[hedef.weekday()], "tip": "tarih"}
    # "1 hafta kaç gün"
    m3 = re.search(r"(\d+)\s*(gun|hafta|ay|yil)\s*(ka[cç])", s)
    if m3:
        adet = int(m3.group(1))
        birim = m3.group(2)
        carpan = {"gun": 24, "hafta": 7, "ay": 30, "yil": 365}.get(birim, 1)
        return {"ok": True, "ifade": metin, "sonuc": adet * carpan, "tip": "donusum"}
    return {"ok": False, "hata": "Tarih hesabi yapilamadi."}


# =====================================================================
# U05  BIRIM DONUSTURME
# =====================================================================

BIRIM_ALIAS = {
    "km": "km", "kilometre": "km", "mil": "mil", "miles": "mil",
    "m": "m", "metre": "m", "meter": "m", "ft": "ft", "feet": "ft", "ayak": "ft",
    "cm": "cm", "santimetre": "cm", "mm": "mm", "milimetre": "mm",
    "kg": "kg", "kilogram": "kg", "lb": "lb", "pound": "lb", "g": "g", "gram": "g",
    "l": "l", "litre": "l", "gal": "gal", "galon": "gal", "m3": "m3",
    "derece": "c", "santigrat": "c", "celsius": "c",
    "c": "c", "celsius": "c", "f": "f", "fahrenheit": "f",
    "dk": "dk", "dakika": "dk", "saat": "saat", "gun": "gun", "hafta": "hafta",
}

CARPAN = {
    ("km", "mil"): 0.621371, ("mil", "km"): 1.609344,
    ("m", "ft"): 3.28084, ("ft", "m"): 0.3048,
    ("cm", "ft"): 0.0328084, ("ft", "cm"): 30.48,
    ("mm", "cm"): 0.1, ("cm", "mm"): 10.0,
    ("kg", "lb"): 2.20462, ("lb", "kg"): 0.453592,
    ("kg", "g"): 1000.0, ("g", "kg"): 0.001,
    ("l", "gal"): 0.264172, ("gal", "l"): 3.78541,
    ("m3", "l"): 1000.0, ("l", "m3"): 0.001,
    ("dk", "saat"): 1 / 60.0, ("saat", "dk"): 60.0,
    ("gun", "saat"): 24.0, ("saat", "gun"): 1 / 24.0,
    ("hafta", "gun"): 7.0, ("gun", "hafta"): 1 / 7.0,
}


def birim_degistir(metin: str) -> Dict[str, Any]:
    """5 km kac mil gibi birim donusturme istegini cozer."""
    low = _norm(metin)
    sayi = _sayi(low)
    if sayi is None:
        return {"ok": False, "hata": "Sayi bulunamadi."}
    bulunan: List[str] = []
    for kelime in re.findall(r"[a-z]+", low):
        if kelime in BIRIM_ALIAS:
            birim = BIRIM_ALIAS[kelime]
            if not bulunan or bulunan[-1] != birim:
                bulunan.append(birim)
    if len(bulunan) < 2:
        return {"ok": False, "hata": "Iki birim belirtilmeli."}
    kaynak, hedef = bulunan[0], bulunan[1]
    if (kaynak, hedef) in CARPAN:
        sonuc = sayi * CARPAN[(kaynak, hedef)]
        return {"ok": True, "ifade": metin, "sonuc": round(sonuc, 6),
                "tip": str(sayi) + " " + kaynak + " = " + str(round(sonuc, 4)) +
                " " + hedef}
    if kaynak == "c" and hedef == "f":
        sonuc = sayi * 9.0 / 5.0 + 32
        return {"ok": True, "ifade": metin, "sonuc": round(sonuc, 2),
                "tip": str(sayi) + " C = " + str(round(sonuc, 2)) + " F"}
    if kaynak == "f" and hedef == "c":
        sonuc = (sayi - 32) * 5.0 / 9.0
        return {"ok": True, "ifade": metin, "sonuc": round(sonuc, 2),
                "tip": str(sayi) + " F = " + str(round(sonuc, 2)) + " C"}
    return {"ok": False, "hata": "Donusum yok: " + kaynak + " -> " + hedef}


# =====================================================================
# U06  KARSILASTIRMA
# =====================================================================


def karsilastir(birinci: str, ikinci: str) -> Dict[str, Any]:
    """Iki varligi (doviz/sehir/sistem) karsilastirir."""
    a = (birinci or "").strip()
    b = (ikinci or "").strip()
    if not a or not b:
        return {"ok": False, "hata": "Iki deger gerekli."}
    satirlar = []
    try:
        import systems as _sys
        for etiket, deger in (("A", a), ("B", b)):
            kod = deger.upper()
            kimlik = "doviz-" + kod.lower() + "-try"
            tanim = _sys.bul(kimlik)
            if tanim is None:
                kimlik = "hava-" + deger.lower() + "-guncel"
                tanim = _sys.bul(kimlik)
            if tanim is None:
                satirlar.append({"etiket": etiket, "ad": deger, "deger": "bulunamadi"})
                continue
            sonuc = _sys.calistir(kimlik, deger)
            satirlar.append({"etiket": etiket, "ad": tanim.get("ad", deger),
                             "deger": str(sonuc.get("cikti") or sonuc.get("hata") or "")[:400],
                             "kaynak": sonuc.get("kaynak", "")})
    except Exception as exc:
        return {"ok": False, "hata": str(exc)[:150]}
    return {"ok": True, "satirlar": satirlar}


# =====================================================================
# U07  PLAN CIKARIMI
# =====================================================================


def plan_cikar(metin: str) -> Dict[str, Any]:
    """Uzun metinden eylem adimlarini cikarir."""
    adimlar: List[str] = []
    for satir in (metin or "").split(chr(10)):
        s = satir.strip()
        if not s:
            continue
        if re.match(r"^([-*•]|[0-9]{1,2}[.)]|adim\b|once\b|sonra\b|ilk\b|ikinci\b)",
                    _norm(s), re.I):
            temiz = re.sub(r"^([-*•]|[0-9]{1,2}[.)])\s*", "", s).strip()
            if temiz and temiz not in adimlar:
                adimlar.append(temiz)
    if not adimlar:
        for cumle in re.split(r"(?<=[.!?])\s+", (metin or "").strip()):
            c = cumle.strip()
            if 8 < len(c) < 160:
                adimlar.append(c)
    return {"ok": bool(adimlar), "adimlar": adimlar[:20], "adet": len(adimlar)}


# =====================================================================
# U08  KONTROL LISTESI
# =====================================================================


def kontrol_et(metin: str) -> Dict[str, Any]:
    """Kontrol listesindeki maddelerin durumunu ozetler."""
    maddeler: List[Dict[str, Any]] = []
    tamam = 0
    for satir in (metin or "").split(chr(10)):
        s = satir.strip()
        if not s:
            continue
        if re.match(r"^([-*•]|[0-9]{1,2}[.)]|\[)", s):
            isaretli = bool(re.search(r"\[x\]|\[X\]|tamam|yapildi|bitti|ok",
                                         s, re.I))
            temiz = re.sub(r"^([-*•]|[0-9]{1,2}[.)])\s*", "", s)
            temiz = re.sub(r"\[[ xX]\]\s*", "", temiz)
            maddeler.append({"madde": temiz[:160], "durum":
                             "tamamlandi" if isaretli else "bekliyor"})
            if isaretli:
                tamam += 1
    return {"ok": bool(maddeler), "adet": len(maddeler), "tamamlanan": tamam,
            "kalan": len(maddeler) - tamam, "maddeler": maddeler[:30]}


# =====================================================================
# U09  HIZLI SABLONLAR
# =====================================================================


def sablonlar() -> List[Dict[str, str]]:
    """Tek tiklamaya hazir istek sablonlari."""
    return [
        {"id": "hava", "ad": "Hava", "metin": "{sehir} hava durumu"},
        {"id": "doviz", "ad": "Doviz", "metin": "1 USD kac TL"},
        {"id": "deprem", "ad": "Deprem", "metin": "son depremler ve buyuklukleri"},
        {"id": "haber", "ad": "Haber", "metin": "gundu ozeti"},
        {"id": "spor", "ad": "Spor", "metin": "mac sonuclari"},
        {"id": "wiki", "ad": "Wikipedia", "metin": "wikipedia: "},
        {"id": "tarayici", "ad": "Sayfa", "metin": "https://"},
        {"id": "terminal", "ad": "Terminal", "metin": "cmd: "},
        {"id": "todo", "ad": "Yapilacak", "metin": "yapilacaklara ekle: "},
        {"id": "not", "ad": "Not", "metin": "not al: "},
        {"id": "hesap", "ad": "Hesap", "metin": "hesapla: "},
        {"id": "plan", "ad": "Plan", "metin": "plan: "},
    ]

