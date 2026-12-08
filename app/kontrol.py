# -*- coding: utf-8 -*-
"""Klavye ve fare kontrolu + canli ekran izleme (v1.14.0).

OZELLIKLER
  1) yaz(metin)        : klavyeyle metin yazar (unicode destekli)
  2) tik(x, y)         : fare ile tiklar
  3) tus(adi)          : ozel tus (enter, tab, esc, ctrl+s, f5...)
  4) kaydir(n)         : tekerlek kaydirma
  5) hareket(x, y)     : fareyi hareket ettirir
  6) ekran_goruntusu() : canli ekran onizlemesi (JPEG base64)
  7) akis()            : yapilan islemlerin canli gunlugu
  8) aktif / durdur    : guvenlik anahtari - kapaliyken hicbir eylem calismaz
  9) sifirla()         : gunlugu temizler

Guvenlik: eylemler sadece kullanici acikca "kontrolu ac" dediginde calisir;
her eylem zaman damgasiyla gunluge yazilir, panelde canli izlenir.
"""
from __future__ import annotations

import base64
import io
import os
import time
from typing import Any, Dict, List, Optional

try:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
except Exception:
    user32 = None

try:
    from PIL import ImageGrab
except Exception:
    ImageGrab = None

AKTIF = False
GUNLUK: List[Dict[str, Any]] = []
SON_EYLEM = ""
MAX_GUNLUK = 60

# Fare olay sabitleri
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

TUSLAR = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "backspace": 0x08, "delete": 0x2E, "space": 0x20, "home": 0x24,
    "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "ctrl": 0x11, "control": 0x11, "shift": 0x10,
    "alt": 0x12, "win": 0x5B, "capslock": 0x14, "f1": 0x70, "f2": 0x71,
    "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


def _log(eylem: str, detay: str = "") -> Dict[str, Any]:
    global SON_EYLEM
    kayit = {"ts": int(time.time() * 1000), "zaman": time.strftime("%H:%M:%S"),
             "eylem": eylem, "detay": detay}
    GUNLUK.append(kayit)
    del GUNLUK[:-MAX_GUNLUK]
    SON_EYLEM = eylem + (" - " + detay if detay else "")
    return kayit


def _hazir() -> Optional[str]:
    if user32 is None:
        return "Windows API erisimi yok"
    if not AKTIF:
        return "kontrol kapali (once kontrolu ac)"
    return None


def aktif_ac() -> Dict[str, Any]:
    """Kontrolu acar (kullanicinin acikca onayi ile)."""
    global AKTIF
    AKTIF = True
    _log("kontrol acildi", "klavye ve fare kullanilabilir")
    return {"ok": True, "aktif": AKTIF, "not": "kontrol aktif"}


def durdur() -> Dict[str, Any]:
    """Kontrolu kapatir (acil durdurma)."""
    global AKTIF
    AKTIF = False
    _log("kontrol kapatildi", "")
    return {"ok": True, "aktif": AKTIF, "not": "kontrol kapatildi"}


def yaz(metin: str, bekleme: float = 0.012) -> Dict[str, Any]:
    """Klavyeyle metin yazar."""
    hata = _hazir()
    if hata:
        return {"ok": False, "not": hata}
    if not metin:
        return {"ok": False, "not": "metin yok"}
    try:
        for karakter in metin:
            kod = ord(karakter)
            user32.keybd_event(0, kod, KEYEVENTF_UNICODE, 0)
            user32.keybd_event(0, kod, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)
            time.sleep(bekleme)
    except Exception as exc:
        return {"ok": False, "not": "yazma hatasi: " + str(exc)}
    _log("yazdi", metin[:80])
    return {"ok": True, "karakter": len(metin)}


def tik(x: int, y: int, tus: str = "sol", tiksayisi: int = 1) -> Dict[str, Any]:
    """Ekranda bir noktaya tiklar."""
    hata = _hazir()
    if hata:
        return {"ok": False, "not": hata}
    try:
        user32.SetCursorPos(int(x), int(y))
        time.sleep(0.08)
        if tus == "sag":
            down, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        elif tus == "orta":
            down, up = 0x0020, 0x0040
        else:
            down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        for _ in range(max(1, int(tiksayisi))):
            user32.mouse_event(down, 0, 0, 0, 0)
            time.sleep(0.05)
            user32.mouse_event(up, 0, 0, 0, 0)
            time.sleep(0.05)
    except Exception as exc:
        return {"ok": False, "not": "tiklama hatasi: " + str(exc)}
    _log("tik", str(x) + "," + str(y) + " (" + tus + ")")
    return {"ok": True, "x": x, "y": y}


def hareket(x: int, y: int) -> Dict[str, Any]:
    """Fareyi hareket ettirir."""
    hata = _hazir()
    if hata:
        return {"ok": False, "not": hata}
    try:
        user32.SetCursorPos(int(x), int(y))
    except Exception as exc:
        return {"ok": False, "not": "hareket hatasi: " + str(exc)}
    _log("hareket", str(x) + "," + str(y))
    return {"ok": True, "x": x, "y": y}


def tus(bilesik: str) -> Dict[str, Any]:
    """Ozel tus: 'enter', 'ctrl+s', 'f5'."""
    hata = _hazir()
    if hata:
        return {"ok": False, "not": hata}
    parcalar = [p.strip().lower() for p in str(bilesik or "").split("+") if p.strip()]
    if not parcalar:
        return {"ok": False, "not": "tus yok"}
    kodlar = []
    for parca in parcalar:
        if parca in TUSLAR:
            kodlar.append(TUSLAR[parca])
        elif len(parca) == 1:
            kodlar.append(ord(parca.upper()))
        else:
            return {"ok": False, "not": "bilinmeyen tus: " + parca}
    try:
        for kod in kodlar:
            user32.keybd_event(kod, 0, 0, 0)
            time.sleep(0.04)
        for kod in reversed(kodlar):
            user32.keybd_event(kod, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.04)
    except Exception as exc:
        return {"ok": False, "not": "tus hatasi: " + str(exc)}
    _log("tus", bilesik)
    return {"ok": True, "tus": bilesik}


def kaydir(adet: int) -> Dict[str, Any]:
    """Tekerlek kaydirma (pozitif = asagi)."""
    hata = _hazir()
    if hata:
        return {"ok": False, "not": hata}
    try:
        user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, int(adet) * 120, 0)
    except Exception as exc:
        return {"ok": False, "not": "kaydirma hatasi: " + str(exc)}
    _log("kaydir", str(adet))
    return {"ok": True}


# =====================================================================
# CANLI EKRAN + AKI$
# =====================================================================
def ekran_bilgi() -> Dict[str, Any]:
    """Ekran cozunurlugu."""
    out = {"genislik": 0, "yukseklik": 0}
    if user32 is None:
        return out
    try:
        out["genislik"] = int(user32.GetSystemMetrics(0))
        out["yukseklik"] = int(user32.GetSystemMetrics(1))
    except Exception:
        pass
    return out


def ekran_goruntusu(en_boy: int = 1000) -> Dict[str, Any]:
    """Canli ekran onizlemesi (base64 JPEG)."""
    if ImageGrab is None:
        return {"ok": False, "not": "Pillow kurulu degil"}
    try:
        resim = ImageGrab.grab(all_screens=True)
        resim.thumbnail((en_boy, en_boy))
        tampon = io.BytesIO()
        resim.save(tampon, format="JPEG", quality=60)
        veri = base64.b64encode(tampon.getvalue()).decode("ascii")
        return {"ok": True, "resim": veri, "genislik": resim.width,
                "yukseklik": resim.height, "ts": int(time.time() * 1000)}
    except Exception as exc:
        return {"ok": False, "not": "ekran alinamadi: " + str(exc)}


def akis(son: int = 25) -> Dict[str, Any]:
    """Canli eylem gunlugu + kontrol durumu."""
    return {"aktif": AKTIF, "son_eylem": SON_EYLEM,
            "gunluk": GUNLUK[-son:], "ekran": ekran_bilgi(),
            "ts": int(time.time() * 1000)}


def sifirla() -> Dict[str, Any]:
    """Gunlugu temizler."""
    global SON_EYLEM
    del GUNLUK[:]
    SON_EYLEM = ""
    return {"ok": True, "not": "gunluk temizlendi"}


def durum() -> Dict[str, Any]:
    """Genel durum."""
    return {"aktif": AKTIF, "gunluk_sayi": len(GUNLUK),
            "son_eylem": SON_EYLEM, "ekran": ekran_bilgi(),
            "klavye": "hazir" if user32 is not None else "yok",
            "goruntu": "hazir" if ImageGrab is not None else "yok"}
