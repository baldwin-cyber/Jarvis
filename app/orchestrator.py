# -*- coding: utf-8 -*-
r"""Konusma Ani Motoru (v1.13).

Mesaji once "ne istiyorsun" diye okur, sonra dogru sistemleri secer ve
hepsini TEK pakette modele verir. Boylece kullanici ayri ayri komut yazmak
zorunda kalmaz; konusma aninda gereken veri kendiliginden gelir.

Ozellik haritasi:
  N01 niyet tespit        -> niyet_tespit()
  N02 slot cikarimi       -> slot_cikar()
  N03 varlik cozumleme    -> varlik_coz()
  N04 zaman cozumleme     -> zaman_coz()
  N05 baglam devralma     -> baglam_devral()
  N06 coklu niyet        -> coklu_niyet()
  N07 guven skoru         -> guven_skoru()
  N08 netlestirme istemi  -> netlestir_iste()
  N09 tekrar yakalama     -> tekrar_mi()
  N10 baglam butcesi      -> baglam_butce()
  N11 takip onerisi       -> oneri_uret()
  N12 tazelik rozeti      -> tazelik_rozeti()
  N13 kaynak izleme       -> kaynak_topla()
  N14 celiski kontrolu    -> celiski_kontrol()
  N15 konu etiketi        -> konu_etiketi()
  N16 sohbet ozeti        -> sohbet_ozeti()
  N17 sistem secimi       -> sistem_sec()
  N18 hizli eylem sablonu -> hizli_eylem()
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import re
import time
from typing import Any, Dict, List, Optional, Tuple

# =====================================================================
# N01  NIYET SOZLUGU
# =====================================================================

NIYET_SOZLUK: Dict[str, Dict[str, Any]] = {
    "hava": {
        "ad": "Hava durumu",
        "kelimeler": ["hava durumu", "hava nasil", "sicaklik", "yagmur", "yagacak",
                      "kar yagacak", "ruzgar", "nem", "hava kodu", "tahmin",
                      "bugun hava", "yarin hava", "derece", "yagisli", "bulutlu",
                      "gunesli", "hava raporu", "nem orani"],
    },
    "doviz": {
        "ad": "Doviz / altin",
        "kelimeler": ["doviz", "kur", "para birimi", "usd", "eur", "gbp", "jpy",
                      "chf", "cad", "try", "dolar", "euro", "sterlin", "altin",
                      "gram altin", "ceyrek altin", "yarim altin", "cumhuriyet altini",
                      "resmi altin", "bilecik altin", "ons altin", "gumus", "kripto",
                      "bitcoin", "btc", "doge"],
    },
    "deprem": {
        "ad": "Deprem / afet",
        "kelimeler": ["deprem", "sarsinti", "artc", "afet", "tsunami", "magnitude",
                      "depremsel", "yer sarsintisi"],
    },
    "haber": {
        "ad": "Haber",
        "kelimeler": ["haber", "gundem", "son dakika", "ne oldu", "manuset", "sir",
                      "baslik", "gazete", "news", "gundem ozeti", "haber ozeti",
                      "son haberler", "gundem", "ozet"],
    },
    "spor": {
        "ad": "Spor",
        "kelimeler": ["mac", "skor", "fikstur", "lig", "takim", "futbol", "basketbol",
                      "transfer", "lig tablosu", "olimpiyat"],
    },
    "bilgi": {
        "ad": "Bilgi / tanim",
        "kelimeler": ["kimdir", "nedir", "tanim", "ne demek", "anlami", "kim",
                      "wikipedia", "bilgi", "aciklama"],
    },
    "saglik": {
        "ad": "Saglik",
        "kelimeler": ["hastalik", "belirti", "tedavi", "ilac", "ilaclar", "saglik",
                      "doktor", "hastane", "virus", "asi", "randevu"],
    },
    "bilim": {
        "ad": "Bilim / arastirma",
        "kelimeler": ["arastirma", "makale", "dergi", "bilimsel", "kesif", "pubmed",
                      "crossref", "deney", "olcum"],
    },
    "muzik": {
        "ad": "Muzik",
        "kelimeler": ["muzik", "sarki", "sanatci", "album", "parca", "spotify",
                      "itunes", "deezer", "playlist"],
    },
    "kod": {
        "ad": "Kod / gelistirme",
        "kelimeler": ["kod", "python", "javascript", "func", "sinif", "program",
                      "derle", "hata", "bug", "api", "github", "gitlab", "npm",
                      "pip", "script", "algoritma"],
    },
    "hesap": {
        "ad": "Hesaplama",
        "kelimeler": ["hesapla", "hesap", "toplam", "carpan", "bolum", "yuzde",
                      "ortalama", "kok", "us", "kare", "faktoriyel", "asal"],
    },
    "birim": {
        "ad": "Birim donusturme",
        "kelimeler": ["birim", "donustur", "cevir", "km", "mil", "kg", "pound",
                      "metre", "feet", "ince", "santimetre", "derece", "fahrenheit",
                      "celsius", "litre", "galon"],
    },
    "tarih": {
        "ad": "Tarih / saat",
        "kelimeler": ["saat kac", "tarih", "bugun", "yarin", "dun", "hangi gun",
                      "hafta", "ay", "yil", "takvim", "saat farki", "istanbul saati"],
    },
    "todo": {
        "ad": "Yapilacaklar",
        "kelimeler": ["yapilacak", "yapilacaklar", "todo", "gorev listesi",
                      "tamamla", "isaretle", "listeme ekle"],
    },
    "not": {
        "ad": "Not almak",
        "kelimeler": ["not al", "not ekle", "kaydet", "not et", "defter", "sakla"],
    },
    "hatirlatma": {
        "ad": "Hatirlatma",
        "kelimeler": ["hatirla", "hatirlat", "uyar", "alarm", "hatirlatma",
                      "saat sonra", "dakika sonra"],
    },
    "tarayici": {
        "ad": "Tarayici",
        "kelimeler": ["girip bak", "sayfaya gir", "sayfayi ac", "incele", "ac ve oku",
                      "siteye gir", "web sitesi", "tarayici", "tarayicida ac",
                      "goruntule", "sitede ne var", "modelin tarayicisi"],
    },
    "terminal": {
        "ad": "Terminal",
        "kelimeler": ["terminal", "cmd", "komut", "konsol", "komutunu calistir",
                      "kabuk", "powershell"],
    },
    "web": {
        "ad": "Guncel bilgi / web",
        "kelimeler": ["internet", "webde", "arastir", "guncel", "google",
                      "ara moturu", "online", "websitesi"],
    },
    "sohbet": {
        "ad": "Sohbet",
        "kelimeler": ["nasilsin", "selam", "merhaba", "tesekkur", "sen kimsin",
                      "komik", "fikra", "sohbet", "tanis"],
    },
    "gorsel": {
        "ad": "Gorsel / ekran",
        "kelimeler": ["gorsel", "resim", "resmi", "resmi incele", "foto",
                      "fotograf", "fotografi", "ekran", "ekrani gor",
                      "ne goruyorsun", "ne gorunuyor", "gorseli", "resmine bak",
                      "gorsel analiz", "ekran goruntusu"],
    },
    "kontrol": {
        "ad": "Masaustu kontrolu",
        "kelimeler": ["klavye", "fare", "mouse", "tikla", "yazsin", "yazdir",
                      "ekrana yaz", "bana yaz", "kontrol et", "imleci", "fareyi",
                      "fare ile tikla"],
    },
    "sistem_bakim": {
        "ad": "Sistem bakimi",
        "kelimeler": ["bilgisayarim yavas", "bilgisayarimi hizlandir", "hizlandir",
                      "temizle", "temizlik", "disk dolu", "ram dolu", "bakim yap",
                      "sistemi hizlandir", "performans", "kullanilabilir alan"],
    },
}

# =====================================================================
# N02  SLOTLAR
# =====================================================================

SEHIR_ALIAS: Dict[str, str] = {
    "istanbul": "istanbul", "constantinople": "istanbul",
    "ankara": "ankara", "izmir": "izmir", "bursa": "bursa",
    "antalya": "antalya", "adana": "adana", "konya": "konya", "gaziantep": "gaziantep",
    "eskisehir": "eskisehir", "kayseri": "kayseri", "samsun": "samsun",
    "trabzon": "trabzon", "erzurum": "erzurum", "malatya": "malatya",
    "diyarbakir": "diyarbakir", "sakarya": "sakarya",
    "kahramanmaras": "kahramanmaras", "kastamonu": "kastamonu", "aksaray": "aksaray",
    "denizli": "denizli", "zonguldak": "zonguldak", "kocaeli": "kocaeli",
    "manisa": "manisa", "aydin": "aydin", "tekirdag": "tekirdag",
    "ordu": "ordu", "rize": "rize", "bolu": "bolu", "yalova": "yalova",
    "karaman": "karaman", "kilis": "kilis", "mardin": "mardin", "batman": "batman",
    "sirnak": "sirnak", "bingol": "bingol", "tunceli": "tunceli", "hakkari": "hakkari",
    "van": "van", "mus": "mus", "kirsehir": "kirsehir", "nevsehir": "nevsehir",
    "kutahya": "kutahya", "usak": "usak", "sivas": "sivas", "corum": "corum",
    "amasya": "amasya", "giresun": "giresun", "artvin": "artvin", "bartin": "bartin",
    "yozgat": "yozgat", "burdur": "burdur", "kastamonu": "kastamonu",
}

PARA_BIRIMI: Dict[str, str] = {
    "usd": "USD", "dolar": "USD", "dollar": "USD", "amerikan dolari": "USD",
    "eur": "EUR", "euro": "EUR", "avrupa birligi": "EUR",
    "gbp": "GBP", "sterlin": "GBP", "pound": "GBP", "ingiliz sterlini": "GBP",
    "jpy": "JPY", "japon yeni": "JPY",
    "chf": "CHF", "isvicre frangi": "CHF",
    "cad": "CAD", "kanada dolari": "CAD", "aud": "AUD", "avustralya dolari": "AUD",
    "try": "TRY", "tl": "TRY", "turk lirasi": "TRY", "yerli para": "TRY",
    "sek": "SEK", "nok": "NOK", "dkk": "DKK", "pln": "PLN", "cny": "CNY",
    "yuan": "CNY", "rub": "RUB", "inr": "INR", "brl": "BRL", "mxn": "MXN",
}

ULKE_ALIAS: Dict[str, str] = {
    "tr": "TR", "turkiye": "TR", "turk": "TR",
    "de": "DE", "almanya": "DE", "germany": "DE", "gb": "GB", "ingiltere": "GB",
    "england": "GB", "fr": "FR", "fransa": "FR", "it": "IT", "italya": "IT",
    "es": "ES", "ispanya": "ES", "nl": "NL", "hollanda": "NL", "dk": "DK",
    "danimarka": "DK", "se": "SE", "isvece": "SE", "fi": "FI", "finlandiya": "FI",
    "at": "AT", "avusturya": "AT", "ie": "IE", "irlanda": "IE", "za": "ZA",
    "br": "BR", "brezilya": "BR", "cn": "CN", "cin": "CN", "us": "US", "abd": "US",
}

# N03 yazim duzeltmeleri (varlik cozumleme)
YAZIM_DUZELTME = {
    "istanbul": "istanbul", "ankera": "ankara", "antaliya": "antalya",
    "k.maras": "kahramanmaras", "kahramanmaras": "kahramanmaras",
    "diyarbakir": "diyarbakir", "eskisehır": "eskisehir", "tekirdag": "tekirdag",
    "kirsehir": "kirsehir", "kutahya": "kutahya", "usak": "usak",
    "corum": "corum", "amasya": "amasya", "aydin": "aydin", "bartin": "bartin",
    "giresun": "giresun", "kastamonu": "kastamonu", "yalova": "yalova",
}

# =====================================================================
# N04  ZAMAN COZUMLEME
# =====================================================================

_GUN_ADI = ["pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar"]


def _bugun() -> _dt.datetime:
    return _dt.datetime.now()


def zaman_coz(mesaj: str) -> Dict[str, Any]:
    """Gorece zaman ifadelerini mutlak araliga cevirir (yerel saat).

    Destek: bugun, yarin, dun, 3 gun sonra, 2 hafta once, gecen hafta,
    gecen ay, 15.01.2027, 15 ocak 2027, saat 14:00.
    """
    m = _ascii_kucuk(mesaj or "")
    simdi = _bugun()
    cikti: Dict[str, Any] = {"baslangic": None, "bitis": None, "ifade": "",
                             "etiket": "", "saat": None}
    if re.search(r"\bbugun\b", m):
        cikti["baslangic"] = simdi.replace(hour=0, minute=0, second=0, microsecond=0)
        cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
        cikti["etiket"] = "bugun"
    elif re.search(r"\byarin\b", m):
        cikti["baslangic"] = (simdi + _dt.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
        cikti["etiket"] = "yarin"
    elif re.search(r"\bdun\b|\bgecen gun\b", m):
        cikti["baslangic"] = (simdi - _dt.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
        cikti["etiket"] = "dun"
    m2 = re.search(r"(\d{1,3})\s*(gun|saat|hafta|ay)\s*(sonra|once|onceki|gecen)", m)
    if m2:
        adet = int(m2.group(1))
        birim = m2.group(2)
        yon = m2.group(3)
        if birim == "gun":
            delta = _dt.timedelta(days=adet)
        elif birim == "saat":
            delta = _dt.timedelta(hours=adet)
        elif birim == "hafta":
            delta = _dt.timedelta(weeks=adet)
        else:
            delta = _dt.timedelta(days=30 * adet)
        hedef = simdi + delta if yon == "sonra" else simdi - delta
        cikti["baslangic"] = hedef.replace(hour=0, minute=0, second=0, microsecond=0)
        cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
        cikti["etiket"] = str(adet) + " " + birim + " " + yon
    if re.search(r"\bgecen hafta\b", m):
        bas = simdi - _dt.timedelta(days=simdi.weekday() + 7)
        cikti["baslangic"] = bas.replace(hour=0, minute=0, second=0, microsecond=0)
        cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=7)
        cikti["etiket"] = "gecen hafta"
    elif re.search(r"\bgecen ay\b", m):
        y = simdi.year if simdi.month > 1 else simdi.year - 1
        ay = simdi.month - 1 if simdi.month > 1 else 12
        cikti["baslangic"] = _dt.datetime(y, ay, 1)
        cikti["bitis"] = (_dt.datetime(y + 1, 1, 1) if ay == 12
                         else _dt.datetime(y, ay + 1, 1))
        cikti["etiket"] = "gecen ay"
    aylar = ["ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz",
             "agustos", "eylul", "ekim", "kasim", "aralik"]
    m3 = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", m)
    if m3:
        try:
            gun, ay, yil = int(m3.group(1)), int(m3.group(2)), int(m3.group(3))
            if yil < 100:
                yil += 2000
            cikti["baslangic"] = _dt.datetime(yil, ay, gun)
            cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
            cikti["etiket"] = cikti["baslangic"].strftime("%d.%m.%Y")
        except Exception:
            pass
    else:
        m4 = re.search(r"(\d{1,2})\s+(" + "|".join(aylar) + r")(\s+(\d{4}))?", m)
        if m4:
            ay = aylar.index(m4.group(2)) + 1
            yil = int(m4.group(4)) if m4.group(4) else simdi.year
            try:
                cikti["baslangic"] = _dt.datetime(yil, ay, int(m4.group(1)))
                cikti["bitis"] = cikti["baslangic"] + _dt.timedelta(days=1)
                cikti["etiket"] = cikti["baslangic"].strftime("%d.%m.%Y")
            except Exception:
                pass
    m5 = re.search(r"(?:saat\s*)?\b(\d{1,2})[:.](\d{2})\b", m)
    if m5:
        cikti["saat"] = int(m5.group(1)) * 60 + int(m5.group(2))
    m6 = re.search(r"\b(" + "|".join(_GUN_ADI) + r")\b", m)
    if m6:
        cikti["gun_adi"] = m6.group(1)
    return cikti


# =====================================================================
# N01 / N07  NIYET TESPIT + GUVEN
# =====================================================================


def niyet_tespit(mesaj: str) -> Dict[str, Any]:
    """Mesajin niyetini ve guven skorunu hesaplar (LLM cagrisi yok).

    Doner: {"ana": id, "guven": 0..1, "liste": [(id, puan)], "etiketler": [...]}
    """
    m = _ascii_kucuk(mesaj or "")
    puanlar: Dict[str, float] = {}
    for nid, tanim in NIYET_SOZLUK.items():
        p = 0.0
        for kelime in tanim.get("kelimeler", []):
            if len(kelime) <= 4:
                # Kisa kelimede sozcuk siniri sart ("asi" -> "asistanbul").
                if re.search(r"\b" + re.escape(kelime) + r"\b", m):
                    p += 1.0 + min(1.0, len(kelime) / 12.0)
            elif kelime in m:
                p += 1.0 + min(1.0, len(kelime) / 12.0)
        if p > 0:
            puanlar[nid] = p
    if not puanlar or max(puanlar.values()) < 1.5:
        puanlar["sohbet"] = puanlar.get("sohbet", 0.0) + 1.0
    liste = sorted(puanlar.items(), key=lambda x: (-x[1], x[0]))
    toplam = sum(p for _, p in liste) or 1.0
    ana = liste[0][0] if liste else "sohbet"
    guven = min(1.0, round(liste[0][1] / toplam, 3)) if liste else 0.2
    if ana == "sohbet" and len(liste) > 1:
        if liste[1][1] > puanlar.get("sohbet", 0) * 1.6:
            ana = liste[1][0]
            guven = min(1.0, round(liste[1][1] / toplam, 3))
    return {"ana": ana, "guven": guven,
            "liste": [(k, round(v, 2)) for k, v in liste[:5]],
            "etiketler": [NIYET_SOZLUK.get(k, {}).get("ad", k) for k, _ in liste[:3]]}


def guven_skoru(niyet: Dict[str, Any], mesaj: str) -> float:
    """Niyet guvenini mesaj uzunlugu ve varlik varligi ile tazeler."""
    g = float(niyet.get("guven") or 0.0)
    if len((mesaj or "").strip()) < 6:
        g *= 0.6
    slot = slot_cikar(mesaj)
    if slot.get("sehir") or slot.get("para"):
        g = min(1.0, g + 0.12)
    return round(g, 3)


def coklu_niyet(mesaj: str) -> List[str]:
    """Tek mesajda birden fazla istek varsa hepsini dondurur."""
    t = niyet_tespit(mesaj)
    en_iyi = t["liste"][0][1] if t["liste"] else 0.0
    esik = max(1.3, en_iyi * 0.55)
    liste = [k for k, v in t["liste"][:3] if v >= esik]
    if re.search(r"\b(ve|ayrica|bir de|hem de|sonra)\b", (mesaj or "").lower()):
        liste = list(dict.fromkeys(liste))
    return liste or [t["ana"]]


# =====================================================================
# N02  SLOT CIKARIMI
# =====================================================================


def _ascii_kucuk(s: str) -> str:
    out = s.lower()
    for a, b in (("ı", "i"), ("ş", "s"), ("ğ", "g"), ("ü", "u"), ("ö", "o"),
                 ("ç", "c"), ("İ", "i")):
        out = out.replace(a, b)
    return out


def slot_cikar(mesaj: str) -> Dict[str, Any]:
    """Mesajdan kullanilabilir varliklari (slot) cikarir."""
    ham = (mesaj or "").lower()
    norm = _ascii_kucuk(ham)
    slot: Dict[str, Any] = {"sehir": "", "para": "", "ulke": "", "sayi": None,
                             "birim": "", "tarih": None, "saat": None, "dosya": "",
                             "url": "", "dil": ""}
    for ad in sorted(SEHIR_ALIAS.keys(), key=len, reverse=True):
        if ad in norm:
            slot["sehir"] = SEHIR_ALIAS[ad]
            break
    for ad in sorted(PARA_BIRIMI.keys(), key=len, reverse=True):
        if len(ad) <= 3:
            if re.search(r"\b" + re.escape(ad) + r"\b", norm):
                slot["para"] = PARA_BIRIMI[ad]
                break
        elif ad in norm:
            slot["para"] = PARA_BIRIMI[ad]
            break
    for ad in sorted(ULKE_ALIAS.keys(), key=len, reverse=True):
        if len(ad) <= 3:
            if re.search(r"\b" + re.escape(ad) + r"\b", norm):
                slot["ulke"] = ULKE_ALIAS[ad]
                break
        elif ad in norm:
            slot["ulke"] = ULKE_ALIAS[ad]
            break
    m = re.search(r"(\d+(?:[.,]\d+)?)", norm)
    if m:
        try:
            slot["sayi"] = float(m.group(1).replace(",", "."))
        except Exception:
            slot["sayi"] = None
    z = zaman_coz(mesaj)
    slot["tarih"] = z.get("baslangic").strftime("%Y-%m-%d") if z.get("baslangic") else None
    slot["saat"] = z.get("saat")
    slot["zaman_etiket"] = z.get("etiket", "")
    m2 = re.search(r"([\w\-./\\]+\.(?:py|js|ts|txt|md|json|csv|html|css|log|yml|yaml|ps1|cmd))",
                  ham, re.I)
    if m2:
        slot["dosya"] = m2.group(1)
    m3 = re.search(r"https?://[^\s`'\"<>]+", mesaj or "")
    if m3:
        slot["url"] = m3.group(0).rstrip(".,)")
    for dil, ad in (("en", "ingilizce"), ("de", "almancaya"), ("ar", "arapcaya"),
                     ("fr", "fransizcaya"), ("es", "ispanyolcaya"), ("ru", "rusca")):
        if ad in norm:
            slot["dil"] = dil
            break
    return slot

# =====================================================================
# N03  VARLIK COZUMLEME
# =====================================================================


def varlik_coz(mesaj: str) -> Dict[str, Any]:
    """Yazim hatalarini ve kisaltmalari duzeltir, standart ada cevirir."""
    norm = _ascii_kucuk((mesaj or "").lower())
    cikti: Dict[str, Any] = {"sehir": "", "para": "", "ulke": "", "duzeltilen": []}
    for bozuk, dogru in YAZIM_DUZELTME.items():
        if bozuk in norm:
            cikti["duzeltilen"].append(bozuk + " -> " + dogru)
            norm = norm.replace(bozuk, dogru)
    for ad in sorted(SEHIR_ALIAS.keys(), key=len, reverse=True):
        if ad in norm:
            cikti["sehir"] = SEHIR_ALIAS[ad]
            break
    for ad in sorted(PARA_BIRIMI.keys(), key=len, reverse=True):
        if len(ad) <= 3:
            if re.search(r"\b" + re.escape(ad) + r"\b", norm):
                cikti["para"] = PARA_BIRIMI[ad]
                break
        elif ad in norm:
            cikti["para"] = PARA_BIRIMI[ad]
            break
    for ad in sorted(ULKE_ALIAS.keys(), key=len, reverse=True):
        if len(ad) <= 3:
            if re.search(r"\b" + re.escape(ad) + r"\b", norm):
                cikti["ulke"] = ULKE_ALIAS[ad]
                break
        elif ad in norm:
            cikti["ulke"] = ULKE_ALIAS[ad]
            break
    return cikti


# =====================================================================
# N05  BAGLAM DEVRALMA
# =====================================================================


def baglam_devral(mesaj: str, gecmis: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Onceki turden sehir/para/ulke varliklarini devralir."""
    sonuc: Dict[str, Any] = {"sehir": "", "para": "", "ulke": "", "devralindi": []}
    m = _ascii_kucuk(mesaj or "")
    isaret = ("onun", "orada", "peki", "aynisi", "burada", "onun da", "ki ",
              "ondaki", "oradaki")
    if not any(x in m for x in isaret):
        return sonuc
    for kayit in reversed(gecmis or []):
        icerik = str(kayit.get("content") or "")
        if not icerik:
            continue
        slot = slot_cikar(icerik)
        for alan in ("sehir", "para", "ulke"):
            if not sonuc[alan] and slot.get(alan):
                sonuc[alan] = slot[alan]
                sonuc["devralindi"].append(alan)
        if len(sonuc["devralindi"]) >= 3:
            break
    return sonuc


# =====================================================================
# N08  NETLESTIRME ISTEMI
# =====================================================================


def netlestir_iste(niyet: Dict[str, Any], slotlar: Dict[str, Any]) -> str:
    """Belirsiz mesajlarda modele netlestirme talimati verir."""
    g = float(niyet.get("guven") or 0.0)
    if g >= 0.55:
        return ""
    ad = NIYET_SOZLUK.get(niyet.get("ana", ""), {}).get("ad", "istek")
    eksik = []
    if niyet.get("ana") == "hava" and not slotlar.get("sehir"):
        eksik.append("sehir")
    if niyet.get("ana") == "doviz" and not slotlar.get("para"):
        eksik.append("para birimi")
    if eksik:
        return ("ISTEK BELIRSIZ (" + ad + "). Eksik: " + ", ".join(eksik)
                + ". Once soruyu en fazla iki cumleyle netlestir, sonra cevap ver.")
    return ("ISTEK BELIRSIZ (" + ad + "). Once kisa bir netlestirme sorusu sor,"
            " ardindan cevabi ver.")


# =====================================================================
# N09  OZGUNLUK / TEKRAR YAKALAMA
# =====================================================================

_OZGENLUK_HAFLI: Dict[str, float] = {}


def ozgunluk(mesaj: str) -> str:
    """Mesajin normalize karmasi (tekrar onbellegi anahtari)."""
    norm = re.sub(r"\s+", " ", _ascii_kucuk((mesaj or "").strip()))
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


def tekrar_mi(mesaj: str, pencere_sn: int = 120) -> bool:
    """Ayni istek kisa surede tekrarlandiysa True doner."""
    ana = ozgunluk(mesaj)
    simdi = time.time()
    eski = _OZGENLUK_HAFLI.get(ana, 0.0)
    _OZGENLUK_HAFLI[ana] = simdi
    for k, v in list(_OZGENLUK_HAFLI.items()):
        if simdi - v > 600:
            _OZGENLUK_HAFLI.pop(k, None)
    return eski > 0 and (simdi - eski) < pencere_sn

# =====================================================================
# N10  BAGLAM BUTCESI
# =====================================================================

BLOK_ONCELIK = {
    "TARAYICI SONUCU": 10,
    "TERMINAL SONUCU": 10,
    "INDIRME SONUCU": 9,
    "ARAC SONUCLARI": 9,
    "HAVA": 8,
    "DOVIZ": 8,
    "SISTEM": 7,
    "YEREL VERI": 6,
    "WEB": 5,
    "SISTEM SAATI": 3,
}


def baglam_butce(bloklar: List[str], butce: int = 1800) -> List[str]:
    """Baglami oncelik sirasiyla kirpar (token butcesi)."""
    if not bloklar:
        return []

    def oncelik(b: str) -> int:
        for k, v in BLOK_ONCELIK.items():
            if b.upper().startswith(k):
                return v
        return 4

    sirali = sorted(enumerate(bloklar), key=lambda x: (-oncelik(x[1]), x[0]))
    kalan = butce
    secilen: List[Tuple[int, str]] = []
    for idx, b in sirali:
        if kalan <= 0:
            break
        parca = b[:kalan]
        secilen.append((idx, parca))
        kalan -= len(parca)
    secilen.sort(key=lambda x: x[0])
    return [b for _, b in secilen]


# =====================================================================
# N12  TAZELIK ROZETI
# =====================================================================


def tazelik_rozeti(ts: Optional[float] = None) -> str:
    """Veri yasina gore guncel/canli etiketi uretir."""
    if not ts:
        return "canli"
    fark = max(0.0, time.time() - float(ts))
    if fark < 120:
        return "canli"
    if fark < 3600:
        return str(int(fark / 60)) + " dk once"
    if fark < 86400:
        return str(int(fark / 3600)) + " saat once"
    return str(int(fark / 86400)) + " gun once"


# =====================================================================
# N13  KAYNAK IZLEME
# =====================================================================


def kaynak_topla(bloklar: List[str]) -> List[str]:
    """Baglam bloklarindaki kaynak adlarini cikarir (provenance)."""
    kaynaklar: List[str] = []
    for b in bloklar or []:
        for satir in str(b).split(chr(10)):
            satir = satir.strip()
            if not satir:
                continue
            for es in re.findall(r"\[([^\[\]]+)\]", satir):
                ad = es.strip()
                if ad and ad not in kaynaklar and " " in ad:
                    kaynaklar.append(ad)
    return kaynaklar[:8]


# =====================================================================
# N14  CELISKI KONTROLU
# =====================================================================


def celiski_kontrol(sonuclar: List[Dict[str, Any]]) -> List[str]:
    """Ayni konuda farkli degerler varsa uyari uretir."""
    uyarilar: List[str] = []
    grup: Dict[str, List[Dict[str, Any]]] = {}
    for s in sonuclar or []:
        ana = str(s.get("baslik") or s.get("ad") or "")
        deger = str(s.get("deger") or "")
        if not ana or not deger:
            continue
        grup.setdefault(ana.lower(), []).append({"deger": deger,
                                                  "kaynak": s.get("kaynak", "")})
    for ana, ogeler in grup.items():
        degerler = set(o["deger"] for o in ogeler)
        if len(degerler) > 1:
            uyarilar.append(ana + ": " + " / ".join(sorted(degerler)[:3])
                            + " (farkli kaynaklar)")
    return uyarilar[:5]


# =====================================================================
# N15 / N16  KONU ETIKETI + SOHBET OZETI
# =====================================================================


def konu_etiketi(mesajlar: List[Dict[str, Any]]) -> str:
    """Konusma iceriginden kisa bir konu etiketi uretir."""
    kelimeler: List[str] = []
    for m in (mesajlar or [])[-8:]:
        if str(m.get("role") or "") != "user":
            continue
        for w in re.findall(r"[A-Za-z]{3,}", str(m.get("content") or "")):
            lw = _ascii_kucuk(w)
            if lw not in kelimeler:
                kelimeler.append(lw)
    return ", ".join(kelimeler[:5])


def sohbet_ozeti(mesajlar: List[Dict[str, Any]], limit: int = 220) -> str:
    """Son turleri ozetler (konusma ani hatirlasi)."""
    parcalar: List[str] = []
    for m in (mesajlar or [])[-6:]:
        rol = "K" if m.get("role") == "user" else "D"
        icerik = re.sub(r"\s+", " ", str(m.get("content") or ""))[:90]
        if icerik:
            parcalar.append(rol + ": " + icerik)
    return " | ".join(parcalar)[:limit]

# =====================================================================
# N11  TAKIP ONERISI
# =====================================================================

_ONERI_SABLON = {
    "hava": ["Yarin {sehir} hava durumu", "{sehir} icin 16 gunluk tahmin",
             "{sehir} hava kalitesi"],
    "doviz": ["1 USD kac TL", "Gram altin fiyati", "Dolar son bir haftada ne kadar degisti"],
    "deprem": ["Son depremler Turkiye", "Deprem buyuklugu nedir", "Afet haritasi"],
    "haber": ["Gundem ozeti", "Ekonomi haberleri", "Son dakika haberleri"],
    "spor": ["Lig fiksturu", "Dun mac sonuclari", "Takim kadrosu"],
    "saglik": ["Belirti kaynaklari", "Bu ilacin yan etkileri", "Randevu bilgisi"],
    "bilim": ["Bu konudaki makaleler", "Ilgili deneyler", "Konu ozeti"],
    "muzik": ["Sanatcinin diger sarkilari", "Benzer sanatcilar", "Album parca listesi"],
    "kod": ["Bunu Python olarak yaz", "Testlerini calistir", "Kodu acikla"],
    "hesap": ["Yuzde hesabi", "Ortalama hesapla", "Faktoriyel hesapla"],
    "birim": ["Kilometre mil cevirisi", "Kilogram pound cevirisi", "Santigratfahrenheit"],
    "tarih": ["Hafta sonu takvimi", "Istanbul saati", "Gunun tarihi"],
    "todo": ["Yapilacaklari listele", "Tamamlananlari goster", "Listeyi temizle"],
    "sohbet": ["Bugunun hava durumu", "Son haberler", "Bana yardimci ol"],
}


def oneri_uret(mesaj: str, cevap: str = "", niyet: Optional[Dict[str, Any]] = None,
               slotlar: Optional[Dict[str, Any]] = None) -> List[str]:
    """Cevaptan sonra gosterilecek 3 takip sorusu uretir."""
    n = (niyet or niyet_tespit(mesaj))
    s = dict(slotlar or slot_cikar(mesaj))
    sablon = _ONERI_SABLON.get(n.get("ana", ""), _ONERI_SABLON["sohbet"])
    sehir = (s.get("sehir") or "Istanbul").capitalize()
    cikti: List[str] = []
    for sab in sablon:
        soru = sab.replace("{sehir}", sehir)
        if soru.lower() == (mesaj or "").lower():
            continue
        if soru not in cikti:
            cikti.append(soru)
    return cikti[:3]


# =====================================================================
# N17  SISTEM SECIMI (konusma anina bagli sistem calistirma)
# =====================================================================

SISTEM_KURALLARI = [
    (["deprem", "sarsinti", "artc"], ["bilim-deprem", "bilim-deprem-sayisi"]),
    (["dolar", "usd"], ["doviz-usd-try"]),
    (["euro", "eur"], ["doviz-eur-try"]),
    (["sterlin", "gbp"], ["doviz-gbp-try"]),
    (["japon yeni", "jpy"], ["doviz-jpy-try"]),
    (["isvicre frangi", "chf"], ["doviz-chf-try"]),
    (["altin"], ["metal-altin"]),
    (["bitcoin", "btc"], ["kripto-bitcoin-fiyat"]),
    (["istanbul saati"], ["zaman-istanbul-saati"]),
    (["gun dogum"], ["hava-gun-dogum"]),
    (["gunluk tahmin", "16 gun"], ["hava-gunluk-tahmin"]),
    (["hava kalitesi"], ["hava-kalite-oz"]),
    (["gundem", "haber", "son dakika"], ["haber-bbc-turkce"]),
    (["mac", "skor", "fikstur"], ["spor-mac-2025"]),
    (["lig tablosu"], ["spor-ligler"]),
    (["makale", "dergi", "arastirma"], ["bilim-crossref-makale"]),
    (["belirti", "tedavi", "hastalik"], ["saglik-europepmc"]),
    (["sarki", "sanatci", "album"], ["muzik-deezer-arama"]),
]


def sistem_sec(mesaj: str, niyet: Optional[Dict[str, Any]] = None,
               slotlar: Optional[Dict[str, Any]] = None,
               en_fazla: int = 3) -> List[Dict[str, Any]]:
    """Mesaja uygun sistemleri katalogdan secer.

    Doner: [{"id":..., "ad":..., "kategori":..., "gerekce":...}]
    """
    n = (niyet or niyet_tespit(mesaj)).get("ana", "")
    s = dict(slotlar or slot_cikar(mesaj))
    m = _ascii_kucuk((mesaj or "").lower())
    secilen: List[Dict[str, Any]] = []
    ids = set()

    def ekle(kimlik: str, gerekce: str) -> None:
        if kimlik in ids:
            return
        ids.add(kimlik)
        secilen.append({"id": kimlik, "ad": kimlik, "kategori": "", "gerekce": gerekce})

    for kelimeler, kimlikler in SISTEM_KURALLARI:
        if any(k in m for k in kelimeler):
            for kimlik in kimlikler:
                ekle(kimlik, "kelime eslesmesi: " + kelimeler[0])
    if s.get("sehir") and (n == "hava" or "hava" in m):
        ekle("hava-" + s["sehir"] + "-guncel", "sehir hava durumu")
    if s.get("para") and s["para"] != "TRY":
        ekle("doviz-" + s["para"].lower() + "-try", "para birimi kuru")
    KATEGORI = {"haber": "haber", "spor": "spor", "saglik": "saglik",
                "bilim": "bilim", "muzik": "muzik", "bilgi": "bilgi",
                "deprem": "bilim", "cografi": "cografi", "zaman": "zaman",
                "veri": "veri", "oyun": "oyun"}
    kategori = KATEGORI.get(n, "")
    if kategori:
        try:
            import systems as _sys
            adaylar = [x for x in _sys.listele() if x.get("kategori") == kategori]
            for x in adaylar:
                ad = _ascii_kucuk(str(x.get("ad") or ""))
                if len(ad) > 3 and ad in m:
                    ekle(x["id"], "ad eslesmesi: " + str(x.get("ad")))
        except Exception:
            pass
    for es in re.findall(r"<SYS\s+id=[\"']([^\"']+)[\"']", mesaj or "", re.I):
        ekle(es.strip().lower(), "modelin istedigi sistem")
    return secilen[:en_fazla]


# =====================================================================
# N18  HIZLI EYLEM SABLONU
# =====================================================================

HIZLI_EYLEM = [
    {"id": "hava", "ad": "Hava durumu", "sablon": "{sehir} hava durumu", "ikon": "hava"},
    {"id": "doviz", "ad": "Doviz", "sablon": "1 USD kac TL", "ikon": "doviz"},
    {"id": "deprem", "ad": "Deprem", "sablon": "son depremler", "ikon": "deprem"},
    {"id": "haber", "ad": "Haber", "sablon": "gundem ozeti", "ikon": "haber"},
    {"id": "spor", "ad": "Spor", "sablon": "mac sonuclari", "ikon": "spor"},
    {"id": "wiki", "ad": "Wikipedia", "sablon": "wikipedia: ", "ikon": "bilgi"},
    {"id": "tarayici", "ad": "Tarayici", "sablon": "https://", "ikon": "tarayici"},
    {"id": "terminal", "ad": "Terminal", "sablon": "cmd: ", "ikon": "terminal"},
]


def hizli_eylem(slotlar: Optional[Dict[str, Any]] = None) -> List[Dict[str, str]]:
    """Sablonu doldurulmus hizli eylem listesi doner."""
    s = dict(slotlar or {})
    sehir = (s.get("sehir") or "istanbul").capitalize()
    cikti = []
    for e in HIZLI_EYLEM:
        sablon = e["sablon"].replace("{sehir}", sehir)
        cikti.append({"id": e["id"], "ad": e["ad"], "metin": sablon})
    return cikti

