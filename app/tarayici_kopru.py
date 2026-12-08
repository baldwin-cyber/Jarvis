# -*- coding: utf-8 -*-
"""Model tarayicisi: Edge/Chrome uzerinde canli gezinme + canli onizleme.

OZELLIKLER
  1) tarayici_yolu()   : Edge / Chrome exe yolunu bulur
  2) baslat(url)       : ayri profil ile tarayiciyi acar (uzaktan denetim portu)
  3) sekme_listesi()   : acik sekmeler (baslik + adres) -> kullanici neye girdi gorur
  4) ac(url)           : yeni sekme acar (model her adimda yeni sekme acar)
  5) kapat()           : model tarayicisini kapatir
  6) durum()           : acik mi, port, son eylem
  7) ekran_goruntusu() : tarayici penceresinin canli goruntusu (JPEG)
  8) pencere_bul()     : model tarayici penceresini Windows API ile bulur

Guvenlik: yalnizca modelin OZEL profil klasorunu (data/tarayici-profil)
kullanir; kullanicinin normal Edge/Chrome oturumuna dokunmaz.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from typing import Any, Dict, List, Optional

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFIL_KLASORU = os.path.join(KOK, "data", "tarayici-profil")
PORT = 9222
ADRES = "http://127.0.0.1:" + str(PORT)
DURUM: Dict[str, Any] = {"acik": False, "pid": 0, "son_eylem": "",
                         "baslatma": 0.0, "gezilen": []}

TARAYICI_YOLLARI = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def tarayici_yolu() -> str:
    """Edge/Chrome calistirilabilir dosyasi."""
    for yol in TARAYICI_YOLLARI:
        if os.path.exists(yol):
            return yol
    for ad in ("msedge", "chrome"):
        try:
            from shutil import which
            bulunan = which(ad)
            if bulunan:
                return bulunan
        except Exception:
            pass
    return ""


def _http(url: str, method: str = "GET", timeout: int = 8) -> Any:
    istek = urllib.request.Request(url, method=method,
                                   headers={"User-Agent": "JarvisBrowser"})
    with urllib.request.urlopen(istek, timeout=timeout) as cev:
        veri = cev.read().decode("utf-8", "replace")
    try:
        return json.loads(veri)
    except Exception:
        return veri


def baslat(url: str = "about:blank") -> Dict[str, Any]:
    """Model tarayicisini baslatir (ozel profil ile)."""
    if DURUM["acik"] and _ayakta():
        if url and url != "about:blank":
            ac(url)
        return {"ok": True, "not": "tarayici zaten acik"}
    exe = tarayici_yolu()
    if not exe:
        return {"ok": False, "not": "Edge/Chrome bulunamadi"}
    os.makedirs(PROFIL_KLASORU, exist_ok=True)
    args = [exe, "--remote-debugging-port=" + str(PORT),
            "--user-data-dir=" + PROFIL_KLASORU,
            "--no-first-run", "--no-default-browser-check",
            "--disable-features=msEdgeSidebarV2",
            "--new-window", url or "about:blank"]
    try:
        proc = subprocess.Popen(args, cwd=KOK,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        return {"ok": False, "not": "tarayici baslatilamadi: " + str(exc)}
    DURUM["pid"] = proc.pid
    DURUM["baslatma"] = time.time()
    for _ in range(40):
        time.sleep(0.5)
        if _ayakta():
            DURUM["acik"] = True
            return {"ok": True, "pid": proc.pid, "not": "tarayici acildi"}
    return {"ok": False, "not": "tarayici yanit vermedi"}


def _ayakta() -> bool:
    try:
        _http(ADRES + "/json/version", timeout=3)
        return True
    except Exception:
        return False


def sekme_listesi() -> List[Dict[str, Any]]:
    """Acik sekmeler: baslik, adres, tip."""
    try:
        ham = _http(ADRES + "/json/list", timeout=6)
    except Exception:
        return []
    liste = []
    for t in (ham if isinstance(ham, list) else []):
        if t.get("type") not in ("page", "webview"):
            continue
        liste.append({"id": t.get("id", ""), "baslik": t.get("title", ""),
                      "url": t.get("url", ""), "tip": t.get("type", "")})
    return liste


def ac(url: str) -> Dict[str, Any]:
    """Yeni sekmede adres acar; modelin gezintisi sekme listesine yansir."""
    if not url:
        return {"ok": False, "not": "adres yok"}
    if not _ayakta():
        sonuc = baslat(url)
        if not sonuc.get("ok"):
            return sonuc
    hedef = ADRES + "/json/new?" + urllib.request.quote(url, safe="")
    try:
        _http(hedef, method="PUT", timeout=10)
    except Exception:
        try:
            _http(hedef, method="GET", timeout=10)
        except Exception as exc:
            return {"ok": False, "not": "sekme acilamadi: " + str(exc)}
    DURUM["son_eylem"] = "ac: " + url
    DURUM["gezilen"].append(url)
    del DURUM["gezilen"][:-40]
    return {"ok": True, "url": url, "sekme": len(sekme_listesi())}


def kapat() -> Dict[str, Any]:
    """Model tarayicisini kapatir."""
    pid = DURUM.get("pid", 0)
    DURUM["acik"] = False
    DURUM["son_eylem"] = "kapatildi"
    if pid:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, timeout=25)
        except Exception:
            pass
    return {"ok": True, "not": "tarayici kapatildi"}


def durum() -> Dict[str, Any]:
    """Anlik durum + acik sekmeler."""
    ayakta = _ayakta()
    DURUM["acik"] = ayakta
    return {"acik": ayakta, "pid": DURUM.get("pid", 0),
            "port": PORT, "son_eylem": DURUM.get("son_eylem", ""),
            "gezilen": list(DURUM.get("gezilen", []))[-20:],
            "sekme": sekme_listesi() if ayakta else [],
            "yol": tarayici_yolu()}


# =====================================================================
# CANLI ONIZLEME (Windows API)
# =====================================================================
def _tum_pencereler() -> List[Dict[str, Any]]:
    """Gorunur tum pencereler: pid, baslik, dikdortgen."""
    try:
        user32 = ctypes.windll.user32
    except Exception:
        return []
    sonuc: List[Dict[str, Any]] = []
    proc_tip = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def geri_ara(hwnd, lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            uzunluk = user32.GetWindowTextLengthW(hwnd)
            tampon = ctypes.create_unicode_buffer(uzunluk + 1)
            user32.GetWindowTextW(hwnd, tampon, uzunluk + 1)
            dik = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(dik))
            sonuc.append({"hwnd": int(hwnd), "pid": int(pid.value),
                          "baslik": tampon.value, "x": int(dik.left),
                          "y": int(dik.top), "w": int(dik.right - dik.left),
                          "h": int(dik.bottom - dik.top)})
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(proc_tip(geri_ara), 0)
    except Exception:
        pass
    return sonuc


def model_penceresi() -> Optional[Dict[str, Any]]:
    """Model tarayici penceresini bulur."""
    hedef_pid = int(DURUM.get("pid", 0) or 0)
    pencereler = _tum_pencereler()
    for pence in pencereler:
        if pence["w"] < 300 or pence["h"] < 200:
            continue
        if hedef_pid and pence["pid"] == hedef_pid:
            return pence
    for pence in pencereler:
        if pence["w"] < 300 or pence["h"] < 200:
            continue
        baslik = (pence["baslik"] or "").lower()
        if "microsoft edge" in baslik or baslik.strip() in ("edge", "chrome"):
            return pence
    return None


def ekran_goruntusu() -> Dict[str, Any]:
    """Model tarayici penceresinin canli goruntusu (base64 JPEG)."""
    pencere = model_penceresi()
    if not pencere:
        return {"ok": False, "not": "tarayici penceresi bulunamadi"}
    try:
        import io
        from PIL import ImageGrab
        bolge = (pencere["x"], pencere["y"],
                 pencere["x"] + pencere["w"], pencere["y"] + pencere["h"])
        resim = ImageGrab.grab(bbox=bolge, all_screens=True)
        resim.thumbnail((900, 900))
        tampon = io.BytesIO()
        resim.save(tampon, format="JPEG", quality=70)
        veri = base64.b64encode(tampon.getvalue()).decode("ascii")
        return {"ok": True, "baslik": pencere["baslik"],
                "genislik": resim.width, "yukseklik": resim.height,
                "resim": veri, "ts": int(time.time())}
    except Exception as exc:
        return {"ok": False, "not": "ekran goruntusu alinamadi: " + str(exc)}


def gezinti_gunlugu() -> Dict[str, Any]:
    """Modelin tarayici hareketleri: acilan adresler + sekmeler."""
    return {"gezilen": list(DURUM.get("gezilen", []))[-20:],
            "sekme": sekme_listesi(), "son_eylem": DURUM.get("son_eylem", "")}
