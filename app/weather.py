# -*- coding: utf-8 -*-
r"""Yerel hava durumu: guncel, 16 gunluk tahmin ve iklim normalleri.

Ucretsiz Open-Meteo API'lerini kullanir (anahtar gerekmez):
  * Geocoding : https://geocoding-api.open-meteo.com/v1/search
  * Tahmin    : https://api.open-meteo.com/v1/forecast
  * Arsiv     : https://archive-api.open-meteo.com/v1/archive

Onemli: Arsiv API'si gecmise donuk verir (2025 sonuna kadar). "Simdi" ve
"2027" sorularini yanitlamak icin tahmin API'si kullanilir; 2027 gibi
uzun vadeli tarihler icin ise 1991-2020 iklim normalleri referans alinir.

Cevrimdisi mod: canli API cagrisi basarisiz olursa yerel onbellek
(data/datasets/hava_durumu/tahmin/) okunur.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONBELLEK = os.path.join(KOK, "data", "datasets", "hava_durumu", "tahmin")
UA = "JarvisHavaDurumu/1.1 (local; free open-meteo API)"

# 30 Turkiye sehri (katalog ile ayni koordinatlar)
SEHIRLER: Dict[str, Dict[str, float]] = {
    "istanbul": {"lat": 41.0082, "lon": 28.9784},
    "ankara": {"lat": 39.9334, "lon": 32.8597},
    "izmir": {"lat": 38.4237, "lon": 27.1428},
    "bursa": {"lat": 40.1885, "lon": 29.0610},
    "antalya": {"lat": 36.8969, "lon": 30.7133},
    "adana": {"lat": 37.0000, "lon": 35.3213},
    "konya": {"lat": 37.8746, "lon": 32.4932},
    "gaziantep": {"lat": 37.0662, "lon": 37.3833},
    "kayseri": {"lat": 38.7312, "lon": 35.4787},
    "eskisehir": {"lat": 39.7767, "lon": 30.5206},
    "samsun": {"lat": 41.2867, "lon": 36.3300},
    "denizli": {"lat": 37.7765, "lon": 29.0866},
    "diyarbakir": {"lat": 37.9144, "lon": 40.2306},
    "trabzon": {"lat": 41.0027, "lon": 39.7168},
    "van": {"lat": 38.4891, "lon": 43.4089},
    "malatya": {"lat": 38.3552, "lon": 38.3095},
    "kahramanmaras": {"lat": 37.5840, "lon": 36.9370},
    "erzurum": {"lat": 39.9000, "lon": 41.2700},
    "usak": {"lat": 38.6823, "lon": 29.4082},
    "kutahya": {"lat": 39.4242, "lon": 29.9833},
    "bolu": {"lat": 40.7350, "lon": 31.6089},
    "sivas": {"lat": 39.7477, "lon": 37.0179},
    "adapazari": {"lat": 40.7800, "lon": 30.3500},
    "corum": {"lat": 40.5506, "lon": 34.9556},
    "amasya": {"lat": 40.6499, "lon": 35.8353},
    "kastamonu": {"lat": 41.3887, "lon": 33.7827},
    "yalova": {"lat": 40.6500, "lon": 29.2667},
    "aksaray": {"lat": 38.3687, "lon": 34.0370},
    "karaman": {"lat": 37.1759, "lon": 33.2287},
    "zonguldak": {"lat": 41.4564, "lon": 31.7987},
}

# WMO hava kodu aciklamalari (Turkce)
KOD_ACIKLAMA: Dict[int, str] = {
    0: "acik", 1: "az bulutlu", 2: "parcali bulutlu", 3: "kapali bulutlu",
    45: "sis", 48: "kar sisi",
    51: "hafif damla", 53: "damla", 55: "siddetli damla",
    56: "hafif donen damla", 57: "donen damla",
    61: "hafif yagmur", 63: "yagmur", 65: "siddetli yagmur",
    66: "hafif donen yagmur", 67: "donen yagmur",
    71: "hafif kar", 73: "kar", 75: "siddetli kar", 77: "kar taneleri",
    80: "hafif saanak", 81: "saanak", 82: "siddetli saanak",
    85: "kar saanagi", 86: "siddetli kar saanagi",
    95: "gok gurultulu yagmur", 96: "dolu ile yagmur", 99: "siddetli dolu",
}

AY_ADLARI = ["ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz",
             "agustos", "eylul", "ekim", "kasim", "aralik"]


def _normalize_sehir(adi: str) -> str:
    s = str(adi or "").strip().lower()
    for ch in " .,?!" + chr(39) + chr(34) + "()":
        s = s.replace(ch, "")
    return s.replace("ı", "i").replace("ğ", "g").replace("ü", "u")             .replace("ş", "s").replace("ö", "o").replace("ç", "c")


def _sehir_bul(adi: str) -> Optional[Dict[str, Any]]:
    """Sehri listede bulur; yoksa None doner."""
    s = _normalize_sehir(adi)
    if not s:
        return None
    if s in SEHIRLER:
        return {"ad": s, "lat": SEHIRLER[s]["lat"], "lon": SEHIRLER[s]["lon"]}
    for ad, k in SEHIRLER.items():
        if ad.startswith(s) or s.startswith(ad):
            return {"ad": ad, "lat": k["lat"], "lon": k["lon"]}
    return None


def _getir(url: str, timeout: int = 12) -> Optional[dict]:
    """JSON GET; hata durumunda None."""
    try:
        istek = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(istek, timeout=timeout) as cev:
            return json.loads(cev.read().decode("utf-8", "replace"))
    except Exception:
        return None


def kod_aciklama(kod: Any) -> str:
    try:
        return KOD_ACIKLAMA.get(int(kod), "bilinmeyen")
    except Exception:
        return "bilinmeyen"


def sehir_coz(adi: str) -> Optional[Dict[str, Any]]:
    """Sehir adini cozer (once sabit liste, sonra Open-Meteo geocoding)."""
    sabit = _sehir_bul(adi)
    if sabit:
        return sabit
    q = urllib.parse.quote(str(adi or ""))
    veri = _getir("https://geocoding-api.open-meteo.com/v1/search?name=" + q
                  + "&count=1&language=tr&format=json")
    try:
        sonuc = (veri or {}).get("results") or []
        if sonuc:
            r = sonuc[0]
            return {"ad": str(r.get("name") or adi).lower(),
                    "lat": float(r.get("latitude")),
                    "lon": float(r.get("longitude"))}
    except Exception:
        pass
    return None


def tahmin_url(lat: float, lon: float, gun: int = 16) -> str:
    return ("https://api.open-meteo.com/v1/forecast?latitude=" + str(lat)
            + "&longitude=" + str(lon)
            + "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
              "precipitation,weather_code,wind_speed_10m,wind_direction_10m,is_day"
            + "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
              "precipitation_sum,precipitation_probability_max,wind_speed_10m_max,"
              "sunrise,sunset,uv_index_max"
            + "&timezone=auto&forecast_days=" + str(max(1, min(16, gun))))


def _onbellek_yol(sehir: str) -> str:
    return os.path.join(ONBELLEK, sehir + ".json")


def _onbellek_yaz(sehir: str, veri: dict) -> None:
    try:
        os.makedirs(ONBELLEK, exist_ok=True)
        with open(_onbellek_yol(sehir), "w", encoding="utf-8") as fh:
            json.dump(veri, fh, ensure_ascii=False)
    except Exception:
        pass


def _onbellek_oku(sehir: str) -> Optional[dict]:
    try:
        with open(_onbellek_yol(sehir), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def guncel(adi: str = "istanbul", gun: int = 16) -> Dict[str, Any]:
    """Canli hava durumu + 16 gunluk tahmin.

    Doner:
      {"ok": bool, "sehir": str, "canli": {...}, "gunler": [...],
       "kaynak": "canli" | "onbellek" | "yok", "hata": str}
    """
    sehir = sehir_coz(adi)
    if not sehir:
        return {"ok": False, "sehir": str(adi or ""), "canli": {}, "gunler": [],
                "kaynak": "yok", "hata": "Sehir bulunamadi: " + str(adi)}
    veri = _getir(tahmin_url(sehir["lat"], sehir["lon"], gun))
    kaynak = "canli"
    if not veri:
        veri = _onbellek_oku(sehir["ad"])
        kaynak = "onbellek" if veri else "yok"
    if not veri:
        return {"ok": False, "sehir": sehir["ad"], "canli": {}, "gunler": [],
                "kaynak": "yok", "hata": "Hava durumu servisine ulasilamadi."}

    cur = veri.get("current") or {}
    gunler = []
    daily = veri.get("daily") or {}
    tarihler = daily.get("time") or []
    for i, t in enumerate(tarihler):
        gunler.append({
            "tarih": t,
            "kod": _gunde(daily, "weather_code", i),
            "aciklama": kod_aciklama(_gunde(daily, "weather_code", i)),
            "en_yuksek": _gunde(daily, "temperature_2m_max", i),
            "en_dusuk": _gunde(daily, "temperature_2m_min", i),
            "yagmur_mm": _gunde(daily, "precipitation_sum", i),
            "yagmur_olasilik": _gunde(daily, "precipitation_probability_max", i),
            "ruzgar_km_s": _gunde(daily, "wind_speed_10m_max", i),
            "uv": _gunde(daily, "uv_index_max", i),
            "gun_dogumu": _gunde(daily, "sunrise", i),
            "gun_batimi": _gunde(daily, "sunset", i),
        })

    sonuc = {
        "ok": True,
        "sehir": sehir["ad"],
        "lat": sehir["lat"],
        "lon": sehir["lon"],
        "zaman": veri.get("current", {}).get("time", "") or cur.get("time", ""),
        "canli": {
            "sicaklik": cur.get("temperature_2m"),
            "hissedilen": cur.get("apparent_temperature"),
            "nem": cur.get("relative_humidity_2m"),
            "yagmur_mm": cur.get("precipitation"),
            "kod": cur.get("weather_code"),
            "aciklama": kod_aciklama(cur.get("weather_code")),
            "ruzgar_km_s": cur.get("wind_speed_10m"),
            "gece_mi": (cur.get("is_day") == 0),
        },
        "gunler": gunler,
        "kaynak": kaynak,
        "hata": "",
    }
    if kaynak == "canli":
        _onbellek_yaz(sehir["ad"], veri)
    return sonuc


def _gunde(daily: dict, anahtar: str, i: int) -> Any:
    try:
        dizi = daily.get(anahtar) or []
        return dizi[i] if i < len(dizi) else None
    except Exception:
        return None


ARSIV_KLASOR = os.path.join(KOK, "data", "datasets", "hava_durumu",
                          "open-meteo-arsiv")


def _normaller_yerel(sehir: str) -> Optional[Dict[str, Any]]:
    """Yerel arsiv dosyasindan 1991-2020 aylik normalleri hesaplar.

    Cevrimdisi ve hizlidir; arsiv API'sine ihtiyac duymaz.
    """
    yol = os.path.join(ARSIV_KLASOR, sehir + ".json")
    try:
        with open(yol, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
    except Exception:
        return None
    daily = veri.get("daily") or {}
    tarihler = daily.get("time") or []
    ort = daily.get("temperature_2m_mean") or []
    yag = daily.get("precipitation_sum") or []
    aylik: Dict[int, List[float]] = {}
    aylik_yag: Dict[int, List[float]] = {}
    for i, t in enumerate(tarihler):
        s = str(t)
        if len(s) < 4:
            continue
        try:
            yil = int(s[:4])
            ay = int(s[5:7])
        except Exception:
            continue
        if yil < 1991 or yil > 2020:
            continue
        if i < len(ort) and ort[i] is not None:
            aylik.setdefault(ay, []).append(float(ort[i]))
        if i < len(yag) and yag[i] is not None:
            aylik_yag.setdefault(ay, []).append(float(yag[i]))
    if not aylik:
        return None
    aylar = []
    for ay in range(1, 13):
        d = aylik.get(ay) or []
        y = aylik_yag.get(ay) or []
        aylar.append({
            "ay": AY_ADLARI[ay - 1],
            "ort_sicaklik": round(sum(d) / len(d), 1) if d else None,
            "toplam_yagmur_mm": round(sum(y), 1) if y else None,
        })
    return {"ok": True, "sehir": sehir, "donem": "1991-2020",
            "aylar": aylar, "kaynak": "yerel-arsiv"}


def normaller(adi: str = "istanbul") -> Dict[str, Any]:
    """1991-2020 aylik iklim normalleri.

    Once yerel arsiv dosyasindan hesaplanir (cevrimdisi, hizli); dosya
    yoksa arsiv API'sine dusulur. "2027'de hava nasil olur" gibi uzun
    vadeli sorulara referans verir.
    """
    sehir = sehir_coz(adi)
    if not sehir:
        return {"ok": False, "hata": "Sehir bulunamadi"}
    yerel = _normaller_yerel(sehir["ad"])
    if yerel:
        return yerel
    url = ("https://archive-api.open-meteo.com/v1/archive?latitude="
           + str(sehir["lat"]) + "&longitude=" + str(sehir["lon"])
           + "&start_date=1991-01-01&end_date=2020-12-31"
           + "&daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min,"
             "precipitation_sum&timezone=auto")
    veri = _getir(url, timeout=25)
    if not veri:
        return {"ok": False, "hata": "Arsiv servisine ulasilamadi"}
    daily = veri.get("daily") or {}
    tarihler = daily.get("time") or []
    ort = daily.get("temperature_2m_mean") or []
    yag = daily.get("precipitation_sum") or []
    aylik: Dict[int, List[float]] = {}
    aylik_yag: Dict[int, List[float]] = {}
    for i, t in enumerate(tarihler):
        try:
            ay = int(str(t)[5:7])
        except Exception:
            continue
        if i < len(ort) and ort[i] is not None:
            aylik.setdefault(ay, []).append(float(ort[i]))
        if i < len(yag) and yag[i] is not None:
            aylik_yag.setdefault(ay, []).append(float(yag[i]))
    aylar = []
    for ay in range(1, 13):
        d = aylik.get(ay) or []
        y = aylik_yag.get(ay) or []
        aylar.append({
            "ay": AY_ADLARI[ay - 1],
            "ort_sicaklik": round(sum(d) / len(d), 1) if d else None,
            "toplam_yagmur_mm": round(sum(y), 1) if y else None,
        })
    return {"ok": True, "sehir": sehir["ad"], "donem": "1991-2020",
            "aylar": aylar, "kaynak": "arsiv"}


def blokla(g: Dict[str, Any]) -> str:
    """guncel() sonucunu model icin kisa metne cevirir."""
    if not g.get("ok"):
        return ""
    c = g.get("canli") or {}
    sat = ("HAVA DURUMU (" + str(g.get("sehir") or "") + ", "
           + str(g.get("zaman") or "") + ", kaynak: " + str(g.get("kaynak") or "")
           + "): " + str(c.get("sicaklik")) + "C, " + str(c.get("aciklama"))
           + ", nem " + str(c.get("nem")) + "%, ruzgar " + str(c.get("ruzgar_km_s"))
           + " km/sa.")
    gunler = g.get("gunler") or []
    if gunler:
        ilk = gunler[0]
        sat += (" Yarin: " + str(ilk.get("en_dusuk")) + "-" + str(ilk.get("en_yuksek"))
                + "C, " + str(ilk.get("aciklama")) + ", yagmur olasiligi "
                + str(ilk.get("yagmur_olasilik")) + "%.")
        if len(gunler) > 1:
            yarin = gunler[1]
            sat += (" 2 gun sonra: " + str(yarin.get("en_dusuk")) + "-"
                    + str(yarin.get("en_yuksek")) + "C, "
                    + str(yarin.get("aciklama")) + ".")
    return sat


def ozet(adi: str = "istanbul") -> str:
    """Modele verilecek kisa metin blogu."""
    g = guncel(adi)
    if not g.get("ok"):
        n = normaller(adi)
        if n.get("ok"):
            sat = ", ".join(a["ay"] + " " + str(a["ort_sicaklik"]) + "C"
                            for a in n["aylar"] if a["ort_sicaklik"] is not None)
            return ("HAVA DURUMU NORMALLERI (" + n["sehir"] + ", " + n["donem"]
                    + ", guncel veri yok): " + sat)
        return "Hava durumu verisi alinamadi."
    return blokla(g)
