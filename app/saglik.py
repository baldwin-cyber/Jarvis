# -*- coding: utf-8 -*-
r"""Saglik modulu (v1.13): alt sistem sagligi, devre kesici, yeniden deneme
ve kendi kendini onarma.

Ozellik haritasi:
  S01 alt sistem kontrolu  -> saglik_raporu()
  S02 devre kesici         -> DevreKesici
  S03 retry + backoff      -> yeniden_dene()
  S04 model sagligi        -> model_kontrol()
  S05 corpus sagligi       -> corpus_kontrol()
  S06 gemini sagligi       -> gemini_kontrol()
  S07 disk/ram sagligi     -> kaynak_kontrol()
  S08 oneri listesi        -> oneri_listesi()
"""
from __future__ import annotations

import os
import shutil
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional


# =====================================================================
# S02  DEVRE KESICI
# =====================================================================


class DevreKesici:
    """Cok hata veren servisi gecici olarak devre disi birakir."""

    def __init__(self, esik: int = 3, bekleme_sn: int = 60) -> None:
        self.esik = esik
        self.bekleme_sn = bekleme_sn
        self.durum: Dict[str, Dict[str, Any]] = {}

    def _kayit(self, anahtar: str) -> Dict[str, Any]:
        if anahtar not in self.durum:
            self.durum[anahtar] = {"hata": 0, "acik": False, "son": 0.0}
        return self.durum[anahtar]

    def izin(self, anahtar: str) -> bool:
        """Cagriya izin var mi? (acik devre otomatik kapanir)"""
        k = self._kayit(anahtar)
        if not k.get("acik"):
            return True
        if (time.time() - float(k.get("son") or 0)) > self.bekleme_sn:
            k["acik"] = False
            k["hata"] = 0
            return True
        return False

    def hata(self, anahtar: str) -> None:
        k = self._kayit(anahtar)
        k["hata"] = int(k.get("hata") or 0) + 1
        k["son"] = time.time()
        if k["hata"] >= self.esik:
            k["acik"] = True

    def basarili(self, anahtar: str) -> None:
        k = self._kayit(anahtar)
        k["hata"] = 0
        k["acik"] = False

    def rapor(self) -> Dict[str, Any]:
        acik = [a for a, k in self.durum.items() if k.get("acik")]
        return {"acik": acik,
                "durum": {a: {"hata": k.get("hata"), "acik": k.get("acik")}
                          for a, k in self.durum.items()}}


# =====================================================================
# S03  YENIDEN DENE (exponential backoff)
# =====================================================================


def yeniden_dene(islev: Callable[[], Any], deneme: int = 3,
                 bekleme_sn: float = 0.4) -> Dict[str, Any]:
    """Islevi hata olursa ustel geri cekilmeyle tekrar dener."""
    son_hata = ""
    for i in range(max(1, deneme)):
        try:
            return {"ok": True, "sonuc": islev(), "deneme": i + 1}
        except Exception as exc:
            son_hata = str(exc)[:200]
            if i + 1 < deneme:
                time.sleep(bekleme_sn * (2 ** i))
    return {"ok": False, "hata": son_hata, "deneme": deneme}

# =====================================================================
# S04 / S05 / S06 / S07  ALT SISTEM KONTROLLERI
# =====================================================================


def model_kontrol(url: str = "http://127.0.0.1:8080/v1/models",
                  zaman_asimi: int = 4) -> Dict[str, Any]:
    """Yerel model sunucusu ayakta mi?"""
    bas = time.time()
    try:
        with urllib.request.urlopen(url, timeout=zaman_asimi) as cev:
            veri = cev.read(4000).decode("utf-8", "replace")
        ad = ""
        if "model" in veri:
            import re as _re
            m = _re.search(r"\"id\"\s*:\s*\"([^\"]+)", veri)
            if m:
                ad = m.group(1)
        return {"ok": True, "ad": ad, "ms": int((time.time() - bas) * 1000),
                "detay": "model sunucusu ayakta"}
    except Exception as exc:
        return {"ok": False, "ms": int((time.time() - bas) * 1000),
                "detay": "model sunucusu yanit vermiyor: " + str(exc)[:80]}


def corpus_kontrol(db_yolu: str = "") -> Dict[str, Any]:
    """Yerel arama indeksi saglikli mi?"""
    try:
        if not db_yolu:
            kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            db_yolu = os.path.join(kok, "data", "corpus.db")
        if not os.path.exists(db_yolu):
            return {"ok": False, "detay": "corpus.db yok (yeniden indekslenmeli)"}
        boyut = os.path.getsize(db_yolu)
        belge = 0
        try:
            import sqlite3
            con = sqlite3.connect("file:" + db_yolu + "?mode=ro", uri=True, timeout=3)
            try:
                belge = int(con.execute("SELECT COUNT(*) FROM belgeler").fetchone()[0])
            except Exception:
                belge = 0
            con.close()
        except Exception:
            pass
        return {"ok": boyut > 1000, "belge": belge,
                "mb": round(boyut / 1048576.0, 1), "detay": "indeks hazir"}
    except Exception as exc:
        return {"ok": False, "detay": str(exc)[:120]}


def gemini_kontrol() -> Dict[str, Any]:
    """Gemini anahtar havuzu saglikli mi?"""
    try:
        import gemini
        sayi = int(gemini.POOL.count())
        return {"ok": sayi > 0, "anahtar": sayi,
                "model": len(getattr(gemini, "MODEL_CHAIN", [])),
                "detay": str(sayi) + " anahtar aktif"}
    except Exception as exc:
        return {"ok": False, "detay": str(exc)[:120]}


def kaynak_kontrol() -> Dict[str, Any]:
    """Disk ve RAM durumu."""
    cikti: Dict[str, Any] = {"ok": True, "detay": ""}
    try:
        kullanilan = shutil.disk_usage(os.path.dirname(os.path.abspath(__file__)))
        cikti["disk_bos_gb"] = round(kullanilan.free / 1073741824.0, 2)
        cikti["disk_toplam_gb"] = round(kullanilan.total / 1073741824.0, 2)
        if cikti["disk_bos_gb"] < 2.0:
            cikti["ok"] = False
            cikti["detay"] = "Disk alani azaliyor (" + str(cikti["disk_bos_gb"]) + " GB)"
    except Exception as exc:
        cikti["detay"] = str(exc)[:80]
    try:
        import ctypes

        class _M(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_uint), ("dwMemoryLoad", ctypes.c_uint),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        m = _M()
        m.dwLength = ctypes.sizeof(_M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        cikti["ram_bos_gb"] = round(m.ullAvailPhys / 1073741824.0, 2)
        cikti["ram_toplam_gb"] = round(m.ullTotalPhys / 1073741824.0, 2)
        if cikti["ram_bos_gb"] < 0.8:
            cikti["ok"] = False
            cikti["detay"] = "RAM azaliyor (" + str(cikti["ram_bos_gb"]) + " GB bos)"
    except Exception:
        pass
    if cikti["ok"] and not cikti["detay"]:
        cikti["detay"] = "kaynaklar yeterli"
    return cikti

# =====================================================================
# S01 / S08  SAGLIK RAPORU + ONERI LISTESI
# =====================================================================


def saglik_raporu(devre: Optional[DevreKesici] = None) -> Dict[str, Any]:
    """Tum alt sistemleri tek seferde kontrol eder."""
    alt: Dict[str, Any] = {}
    alt["model"] = model_kontrol()
    alt["korpus"] = corpus_kontrol()
    alt["gemini"] = gemini_kontrol()
    try:
        import systems as _sys
        adet = len(_sys.listele())
        alt["sistemler"] = {"ok": adet > 0, "adet": adet,
                            "detay": str(adet) + " sistem kayitli"}
    except Exception as exc:
        alt["sistemler"] = {"ok": False, "detay": str(exc)[:100]}
    try:
        import browser as _b
        alt["tarayici"] = {"ok": True, "detay": "tarayici modulu yuklu"}
    except Exception as exc:
        alt["tarayici"] = {"ok": False, "detay": str(exc)[:100]}
    try:
        import safety as _s
        alt["terminal"] = {"ok": hasattr(_s, "classify"),
                           "detay": "govenlik sinifi aktif"}
    except Exception as exc:
        alt["terminal"] = {"ok": False, "detay": str(exc)[:100]}
    alt["kaynak"] = kaynak_kontrol()
    bozuk = [k for k, v in alt.items() if not v.get("ok")]
    rapor = {"ok": not bozuk, "bozuk": bozuk, "alt": alt,
             "ts": time.time(),
             "ozet": ("tum sistemler saglikli" if not bozuk
                      else "soru olan: " + ", ".join(bozuk))}
    if devre is not None:
        rapor["devre"] = devre.rapor()
    return rapor


def oneri_listesi(rapor: Dict[str, Any]) -> List[Dict[str, str]]:
    """Saglik raporundan aksiyon onerileri uretir."""
    oneri: List[Dict[str, str]] = []
    alt = (rapor or {}).get("alt") or {}
    if not (alt.get("model") or {}).get("ok"):
        oneri.append({"oncelik": "yuksek", "ad": "Model sunucusu",
                      "eylem": "llama-server.exe yeniden baslat (tools/start-llm.ps1)"})
    if not (alt.get("korpus") or {}).get("ok"):
        oneri.append({"oncelik": "orta", "ad": "Yerel indeks",
                      "eylem": "POST /api/corpus/index ile yeniden kur"})
    if not (alt.get("gemini") or {}).get("ok"):
        oneri.append({"oncelik": "orta", "ad": "Gemini anahtarlari",
                      "eylem": "gemini.txt dosyasini kontrol et"})
    if not (alt.get("sistemler") or {}).get("ok"):
        oneri.append({"oncelik": "orta", "ad": "Sistem katalogu",
                      "eylem": "python tools/build-systems-catalog.py calistir"})
    kaynak = alt.get("kaynak") or {}
    if kaynak.get("disk_bos_gb") is not None and kaynak["disk_bos_gb"] < 2.0:
        oneri.append({"oncelik": "yuksek", "ad": "Disk alani",
                      "eylem": "python tools/prune-datasets.py --temizle"})
    if kaynak.get("ram_bos_gb") is not None and kaynak["ram_bos_gb"] < 0.8:
        oneri.append({"oncelik": "yuksek", "ad": "RAM",
                      "eylem": "arka plan uygulamalari kapat (tools/admin-cleanup.ps1)"})
    acik = ((rapor or {}).get("devre") or {}).get("acik") or []
    for a in acik:
        oneri.append({"oncelik": "orta", "ad": "Devre acik: " + str(a),
                      "eylem": "servis kendiliginden toparlanacak, "
                      "sikayet ediyorsa servisi yeniden baslat"})
    if not oneri:
        oneri.append({"oncelik": "dusuk", "ad": "Sistem saglikli",
                      "eylem": "ek bir islem gerekmiyor"})
    return oneri[:8]

