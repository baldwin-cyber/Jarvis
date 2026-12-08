# -*- coding: utf-8 -*-
"""Guvenli temizlik ve bilgisayar hizlandirma (v1.14.0).

ONEMLI: bu modul yalnizca GUVENLI sayilan sistem klasorlerini temizler.
Kullanicinin Belgeler, Masaustu, Indirilenler, Resimler klasorlerine,
kurulu uygulamalara, kayit defterine veya sifre dosyalarina DOKUNMAZ.
Her silme oncesi tarama raporu gosterilir ve onay istenir.

OZELLIKLER
  1) hedefler()        : guvenli temizlik hedefleri (korunanlar acikca listeli)
  2) tara()            : boyut raporu (silme yapmaz)
  3) temizle(secim)    : sadece secili guvenli hedefleri temizler
  4) korunanlar()      : dokunulmayacak klasorler
  5) hizlilik_analizi(): sistem yavaslik nedenleri (islemci, ram, disk, baslangic)
  6) oneriler()        : hizlandirma onerileri (otomatik uygulanmaz)
  7) rapor()           : son temizlik raporu
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional

try:
    import psutil
except Exception:
    psutil = None

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUNLUK_DOSYA = os.path.join(KOK, "data", "temizlik-gunlugu.json")
YEREL = os.environ.get("LOCALAPPDATA", "")
PROFIL = os.environ.get("USERPROFILE", "")
PROGRAMFILES = os.environ.get("ProgramFiles", r"C:\Program Files")
PROGRAMFILES_X86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

# Dokunulmayacak yerler (guvenlik duvari)
KORUNAN = [
    "Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music",
    "OneDrive", "AppData\\Roaming\\Microsoft\\Windows\\Credentials",
    "Program Files", "Program Files (x86)", "ProgramData\\Microsoft",
]


def _yol(*parcalar: str) -> str:
    return os.path.join(*[p for p in parcalar if p])


def hedefler() -> List[Dict[str, Any]]:
    """Guvenli temizlik hedefleri. admin_gerekli olanlar varsayilan secilmez."""
    win = os.environ.get("SystemRoot", r"C:\Windows")
    liste: List[Dict[str, Any]] = []
    temp = os.environ.get("TEMP", "")
    if temp:
        liste.append({"id": "kullanici-temp", "ad": "Gecici dosyalar (kullanici)",
                      "yol": temp, "admin": False, "varsayilan": True,
                      "aciklama": "Programlarin biraktigi gecici dosyalar"})
    liste.append({"id": "windows-temp", "ad": "Gecici dosyalar (Windows)",
                  "yol": os.path.join(win, "Temp"), "admin": True,
                  "varsayilan": False,
                  "aciklama": "Windows gecici klasoru (yonetici gerekir)"})
    liste.append({"id": "gunlukler", "ad": "Windows gunluk dosyalari",
                  "yol": os.path.join(win, "Logs"), "admin": True,
                  "varsayilan": False, "aciklama": "Sistem gunlukleri"})
    liste.append({"id": "update-cache",
                  "ad": "Windows guncelleme onbellegi",
                  "yol": os.path.join(win, "SoftwareDistribution", "Download"),
                  "admin": True, "varsayilan": False,
                  "aciklama": "Indirilmis guncelleme paketleri"})
    if YEREL:
        liste.append({"id": "thumb", "ad": "Kucuk resim onbellegi",
                      "yol": os.path.join(YEREL, "Microsoft", "Windows", "Explorer"),
                      "admin": False, "varsayilan": True,
                      "aciklama": "thumbcache dosyalari"})
        for tarayici, klasor in (("Edge", r"Microsoft\Edge\User Data\Default"),
                                 ("Chrome", r"Google\Chrome\User Data\Default")):
            kok = os.path.join(YEREL, klasor)
            if not os.path.isdir(kok):
                continue
            liste.append({"id": "tarayici-onbellek-" + tarayici.lower(),
                          "ad": tarayici + " onbellegi",
                          "yol": os.path.join(kok, "Cache"), "admin": False,
                          "varsayilan": True,
                          "aciklama": "Tarayici onbellegi (cerezler/gezinti silinmez)"})
        liste.append({"id": "pip-onbellek", "ad": "pip onbellegi",
                      "yol": os.path.join(YEREL, "pip", "Cache"), "admin": False,
                      "varsayilan": True, "aciklama": "Indirilen python paketleri"})
    liste.append({"id": "jarvis-gunluk", "ad": "Jarvis gunlukleri",
                  "yol": os.path.join(KOK, "logs"), "admin": False,
                  "varsayilan": True, "aciklama": "Jarvis log dosyalari"})
    liste.append({"id": "jarvis-gemini", "ad": "Jarvis gecici cikti klasoru",
                  "yol": os.path.join(KOK, "data", "gemini-out"), "admin": False,
                  "varsayilan": True, "aciklama": "Gecici Gemini ciktilari"})
    return liste


def _klasor_boyutu(yol: str, dosya_siniri: int = 6000) -> int:
    """Klasorun toplam bayt boyutu (dosya sayisi sinirli tarama)."""
    toplam = 0
    sayac = 0
    for kok, dizinler, dosyalar in os.walk(yol):
        dizinler[:] = [d for d in dizinler if d.lower() not in
                       ("node_modules", ".git", "__pycache__")]
        for ad in dosyalar:
            try:
                toplam += os.path.getsize(os.path.join(kok, ad))
                sayac += 1
                if sayac >= dosya_siniri:
                    return toplam
            except OSError:
                continue
    return toplam


_TARA_ONBELLEK: Dict[str, Any] = {"ts": 0.0, "veri": {}}


def tara() -> Dict[str, Any]:
    """Guvenli hedeflerin boyut raporu (silme yapmaz).

    Agir tarama (binlerce dosya) 120 sn onbelleklenir.
    """
    if (time.time() - _TARA_ONBELLEK["ts"]) < 120 and _TARA_ONBELLEK["veri"]:
        return dict(_TARA_ONBELLEK["veri"])
    satirlar = []
    toplam = 0
    for h in hedefler():
        yol = h["yol"]
        var = os.path.isdir(yol)
        boyut = _klasor_boyutu(yol) if var else 0
        satir = dict(h)
        satir["var"] = var
        satir["mb"] = round(boyut / 1048576.0, 1)
        satir["gb"] = round(boyut / 1073741824.0, 2)
        if var:
            toplam += boyut
        satirlar.append(satir)
    sonuc = {"hedefler": satirlar, "toplam_mb": round(toplam / 1048576.0, 1),
             "toplam_gb": round(toplam / 1073741824.0, 2),
             "korunan": KORUNAN, "ts": int(time.time())}
    _TARA_ONBELLEK["ts"] = time.time()
    _TARA_ONBELLEK["veri"] = dict(sonuc)
    return sonuc


# =====================================================================
# TEMIZLEME (sadece guvenli hedefler)
# =====================================================================
def _guvenli_mi(yol: str) -> bool:
    """Bu yol guvenli mi? Korunan klasorlere dokunulmaz."""
    k = os.path.abspath(yol).lower()
    for kor in KORUNAN:
        if kor.lower() in k:
            return False
    if PROFIL and os.path.abspath(PROFIL).lower() == k.rstrip("\\"):
        return False
    return True


def _yonetici_mi() -> bool:
    try:
        return bool(ctypes_windll_is_admin())
    except Exception:
        return False


def ctypes_windll_is_admin() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def temizle(secimler: Optional[List[str]] = None,
            onay: bool = False) -> Dict[str, Any]:
    """Secili guvenli hedefleri temizler. onay=True olmadan calismaz."""
    if not onay:
        return {"ok": False, "not": "onay gerekli (once tarama raporunu goster)"}
    admin = _yonetici_mi()
    secili = secimler or []
    sonuc = []
    kazanilan = 0
    silinen = 0
    for h in hedefler():
        if secili and h["id"] not in secili:
            continue
        if not secili and not h.get("varsayilan"):
            continue
        if h.get("admin") and not admin:
            sonuc.append({"id": h["id"], "ad": h["ad"], "durum": "atlandi",
                          "not": "yonetici yetkisi yok"})
            continue
        yol = h["yol"]
        if not os.path.isdir(yol):
            sonuc.append({"id": h["id"], "ad": h["ad"], "durum": "yok",
                          "not": "klasor bulunamadi"})
            continue
        if not _guvenli_mi(yol):
            sonuc.append({"id": h["id"], "ad": h["ad"], "durum": "korundu",
                          "not": "korunan klasor"})
            continue
        hedef_bayt = 0
        hedef_dosya = 0
        for kok, dizinler, dosyalar in os.walk(yol, topdown=False):
            for ad in dosyalar:
                tam = os.path.join(kok, ad)
                if not _guvenli_mi(tam):
                    continue
                try:
                    boyut = os.path.getsize(tam)
                    os.remove(tam)
                    hedef_bayt += boyut
                    hedef_dosya += 1
                except OSError:
                    continue
        kazanilan += hedef_bayt
        silinen += hedef_dosya
        sonuc.append({"id": h["id"], "ad": h["ad"], "durum": "temizlendi",
                      "mb": round(hedef_bayt / 1048576.0, 1),
                      "dosya": hedef_dosya})
    kayit = {"ts": int(time.time()), "kazanilan_mb": round(kazanilan / 1048576.0, 1),
             "silinen_dosya": silinen, "detay": sonuc}
    try:
        os.makedirs(os.path.dirname(GUNLUK_DOSYA), exist_ok=True)
        with open(GUNLUK_DOSYA, "w", encoding="utf-8") as fh:
            json.dump(kayit, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return {"ok": True, "kazanilan_mb": round(kazanilan / 1048576.0, 1),
            "kazanilan_gb": round(kazanilan / 1073741824.0, 2),
            "silinen_dosya": silinen, "detay": sonuc,
            "not": "yalnizca guvenli sistem klasorleri temizlendi"}


def rapor() -> Dict[str, Any]:
    """Son temizlik raporu."""
    try:
        with open(GUNLUK_DOSYA, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {"ts": 0, "kazanilan_mb": 0, "silinen_dosya": 0,
                "detay": [], "not": "henuz temizlik yapilmadi"}


# =====================================================================
# HIZLILIK ANALIZI + ONERILER
# =====================================================================
def _baslangic_ogeleri() -> List[str]:
    """Bilgisayar acilista calisan uygulamalar."""
    try:
        raw = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_StartupCommand | Select-Object -ExpandProperty Name"],
            capture_output=True, text=True, timeout=25).stdout
        return [x.strip() for x in raw.splitlines() if x.strip()]
    except Exception:
        return []


def hizlilik_analizi() -> Dict[str, Any]:
    """Sistem yavaslik nedenlerini analiz eder (hicbir sey degistirmez)."""
    out: Dict[str, Any] = {"ts": int(time.time()), "oneriler": [],
                           "islemci": [], "bellek": [], "disk": [], "disk_alan": []}
    if psutil is None:
        out["not"] = "psutil kurulu degil"
        return out
    try:
        out["cpu_yuzde"] = psutil.cpu_percent(interval=0.6)
        out["islemci_adedi"] = psutil.cpu_count(logical=True)
    except Exception:
        pass
    try:
        vm = psutil.virtual_memory()
        out["ram_toplam_gb"] = round(vm.total / 1073741824, 1)
        out["ram_kullanilan_yuzde"] = vm.percent
        out["ram_bos_gb"] = round(vm.available / 1073741824, 1)
    except Exception:
        pass
    for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
        try:
            bilgi = proc.info
            if bilgi.get("cpu_percent") and bilgi["cpu_percent"] > 1:
                out["islemci"].append({"ad": bilgi.get("name", "?"),
                                       "pid": bilgi["pid"],
                                       "cpu": round(bilgi["cpu_percent"], 1)})
            ram = bilgi.get("memory_info")
            if ram and ram.rss > 200 * 1048576:
                out["bellek"].append({"ad": bilgi.get("name", "?"),
                                      "pid": bilgi["pid"],
                                      "mb": round(ram.rss / 1048576)})
        except Exception:
            continue
    out["islemci"] = sorted(out["islemci"], key=lambda x: -x["cpu"])[:10]
    out["bellek"] = sorted(out["bellek"], key=lambda x: -x["mb"])[:10]
    try:
        for parca in psutil.disk_partitions(all=False):
            try:
                kull = psutil.disk_usage(parca.mountpoint)
                out["disk_alan"].append({"surucu": parca.mountpoint,
                                         "toplam_gb": round(kull.total / 1073741824, 1),
                                         "bos_gb": round(kull.free / 1073741824, 1),
                                         "yuzde": round(kull.percent, 1)})
            except Exception:
                continue
    except Exception:
        pass
    out["baslangic"] = _baslangic_ogeleri()
    out["baslangic_adedi"] = len(out["baslangic"])
    out["oneriler"] = oneriler(out)
    return out


def oneriler(analiz: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Hizlandirma onerileri. HICBIRINI otomatik uygulamaz."""
    if analiz is None:
        analiz = hizlilik_analizi()
    liste = []
    cpu = analiz.get("cpu_yuzde", 0)
    if cpu and cpu > 70:
        liste.append({"oncelik": "yuksek", "ad": "Islemci yogun",
                      "eylem": "En cok CPU yiyen " +
                               ", ".join(p["ad"] for p in analiz.get("islemci", [])[:3]),
                      "otomatik": False})
    ram_y = analiz.get("ram_kullanilan_yuzde", 0)
    if ram_y and ram_y > 80:
        liste.append({"oncelik": "yuksek", "ad": "Bellek dolu",
                      "eylem": "En cok RAM tutan " +
                               ", ".join(p["ad"] for p in analiz.get("bellek", [])[:3]),
                      "otomatik": False})
    for d in analiz.get("disk_alan", []):
        if d["yuzde"] > 90:
            liste.append({"oncelik": "orta", "ad": "Disk dolu (" + d["surucu"] + ")",
                          "eylem": "Guvenli temizlik ile " +
                                   str(d["yuzde"]) + "% doluluk azaltilabilir",
                          "otomatik": False})
    bas = analiz.get("baslangic_adedi", 0)
    if bas > 8:
        liste.append({"oncelik": "orta", "ad": "Cok fazla baslangic programi",
                      "eylem": str(bas) + " uygulama acilista calisiyor; "
                                         "gereksiz olanlari kapat",
                      "otomatik": False})
    try:
        tara_veri = tara()
        if tara_veri.get("toplam_mb", 0) > 500:
            liste.append({"oncelik": "orta", "ad": "Gecici dosyalar birikmis",
                          "eylem": str(tara_veri["toplam_mb"]) +
                                   " MB guvenli alan temizlenebilir",
                          "otomatik": False})
    except Exception:
        pass
    if not liste:
        liste.append({"oncelik": "dusuk", "ad": "Sistem saglikli",
                      "eylem": "belirgin bir darbozaz yok", "otomatik": False})
    return liste
