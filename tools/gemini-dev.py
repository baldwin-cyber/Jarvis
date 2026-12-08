#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Gemini gelistirme hizlandirici: kod uret -> incele -> istege bagli uygula.

    python tools\gemini-dev.py --task "<is metni>" [--files a,b,c]
                               [--out data\gemini-out] [--apply]
                               [--model <gemini-model>] [--max-files 6]
                               [--dry-run] [--self-test]

Akis:
  1) Proje baglamini topla (--files ile verilen dosyalar + app/ ve tools/ ozeti).
  2) app/gemini.py istemcisi ile kod uret (API anahtarlarina dokunulmaz).
  3) Yaniti "# FILE: <yol>" isaretli kod blogularina ayir.
  4) <out>/dosyalar altina yaz; her .py dosyasini py_compile ile denetle,
     mevcut dosyalar icin unified diff hesapla.
  5) <out>/rapor.md (insan icin) ve <out>/rapor.json (makine icin) uret.
  6) --apply verilirse derlemesi gecen dosyalari proje kokune kopyala;
     eski surumler <out>/backup altina yazilir.

Guvenlik: proje kokunden kacan yollar reddedilir, API anahtarlari asla yazdirilmaz.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "app")

DOSYA_ISARETI = "# FILE:"
BT = chr(96)               # backtick (kod blogu isareti)
MAX_DOSYA_BOYUT = 12000      # tek baglam dosyasi icin karakter siniri
MAX_BAGLAM = 45000           # toplam baglam karakter siniri
MAX_OZET = 6000              # proje ozeti karakter siniri
DERLEME_ZAMANI = 30          # py_compile zaman asimi (sn)

ISARET_DESENI = re.compile(r"^#\s*FILE:\s*(\S.*)$", re.IGNORECASE)


# ---------------------------------------------------------------------
# Yardimcilar
# ---------------------------------------------------------------------
class GeminiHatasi(Exception):
    """Gemini cagrisindan gelen hata (cikis kodu 2)."""

    def __init__(self, mesaj: str, status: int = 0, code: str = ""):
        super().__init__(mesaj)
        self.status = status
        self.code = code


def _yol_temizle(yol: str) -> str:
    """Modelden gelen yolu normalize eder (tirnak, backslash, noktalama)."""
    y = (yol or "").strip()
    y = y.strip(BT).strip()
    y = y.strip("\"'").strip()
    y = y.rstrip(".,;:")
    return y.replace("\\", "/")


def _guvenli_hedef(kok: str, yol: str) -> Optional[str]:
    """Yolu proje kokune gore guvenli hale getirir; kacis varsa None doner."""
    if not yol:
        return None
    p = yol.replace("\\", "/").strip()
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        return None
    if "\x00" in p:
        return None
    parcalar = [s for s in p.split("/") if s not in ("", ".")]
    if not parcalar:
        return None
    if any(s == ".." for s in parcalar):
        return None
    kok_n = os.path.normpath(kok)
    hedef = os.path.normpath(os.path.join(kok_n, *parcalar))
    if hedef != kok_n and not hedef.startswith(kok_n + os.sep):
        return None
    return hedef


def _isaret_oku(satir: str) -> str:
    """Satir "# FILE: yol" bicimindeyse yolu doner, degilse bos string."""
    m = ISARET_DESENI.match((satir or "").strip())
    if not m:
        return ""
    return _yol_temizle(m.group(1))


def _tek_satir(metin: str, limit: int = 160) -> str:
    m = " ".join((metin or "").split())
    if len(m) > limit:
        m = m[:limit] + "..."
    return m


# ---------------------------------------------------------------------
# Yanit ayristirma
# ---------------------------------------------------------------------
def yaniti_ayir(metin: str, kok: str = ROOT) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Gemini yanitini dosya bloklarina ayirir.

    Doner: (dosyalar, reddedilen_yollar)
      dosyalar -> [{"yol": str, "dil": str, "icerik": str}, ...]
      reddedilen -> [{"yol": str, "neden": str}, ...]
    """
    dosyalar: List[Dict[str, Any]] = []
    reddedilen: List[Dict[str, str]] = []
    satirlar = (metin or "").split("\n")
    i = 0
    n = len(satirlar)
    bekleyen = ""          # blogun hemen onundeki "# FILE:" isareti
    while i < n:
        sat = satirlar[i]
        if sat.strip().startswith("```"):
            dil = sat.strip()[3:].strip()
            i += 1
            govde: List[str] = []
            while i < n and not satirlar[i].strip().startswith("```"):
                govde.append(satirlar[i])
                i += 1
            i += 1                                  # kapanis satiri
            yol = ""
            if govde and _isaret_oku(govde[0]):     # isaret blogun icindeyse
                yol = _isaret_oku(govde[0])
                govde = govde[1:]
            if not yol:
                yol = bekleyen
            bekleyen = ""
            if not yol:
                continue                           # isaretsiz blogu - atlanir
            hedef = _guvenli_hedef(kok, yol)
            if hedef is None:
                reddedilen.append({"yol": yol, "neden": "proje kokunden kacan yol"})
                continue
            icerik = "\n".join(govde).rstrip("\n")
            dosyalar.append({"yol": yol.replace("\\", "/"), "dil": dil, "icerik": icerik})
            continue
        isaret = _isaret_oku(sat)
        if isaret:
            bekleyen = isaret
        elif sat.strip():
            bekleyen = ""                           # isaret hemen onunde olmali
        i += 1
    return dosyalar, reddedilen


def _temizle_pycache(dizin: str) -> None:
    """Derleme sirasinda olusan __pycache__ klasorlerini temizler."""
    for kok, klasorler, _ in os.walk(dizin):
        for ad in list(klasorler):
            if ad == "__pycache__":
                shutil.rmtree(os.path.join(kok, ad), ignore_errors=True)
                klasorler.remove(ad)


# ---------------------------------------------------------------------
# Proje baglami
# ---------------------------------------------------------------------
def proje_ozeti(kok: str) -> str:
    """app/ ve tools/ dosya listesini boyutlariyla ozetler."""
    satirlar: List[str] = []
    for klasor in ("app", "tools"):
        base = os.path.join(kok, klasor)
        if not os.path.isdir(base):
            continue
        for kok_yol, klasorler, dosyalar in os.walk(base):
            klasorler[:] = sorted([k for k in klasorler if k != "__pycache__"])
            for ad in sorted(dosyalar):
                if ad.endswith((".pyc", ".pyo")):
                    continue
                yol = os.path.join(kok_yol, ad)
                try:
                    boyut = os.path.getsize(yol)
                except OSError:
                    continue
                goreli = os.path.relpath(yol, kok).replace("\\", "/")
                satirlar.append("%s (%d bayt)" % (goreli, boyut))
    metin = "\n".join(satirlar)
    if len(metin) > MAX_OZET:
        metin = metin[:MAX_OZET] + "\n...(ozet kisaltildi)"
    return metin


def baglam_olustur(kok: str, dosya_listesi: List[str]) -> Tuple[str, List[str]]:
    """Baglam metnini ve uyarilari dondurur.

    Kurallar: dosya basina 12000 karakter, toplam 45000 karakter.
    Toplam sinir asildiginda en eski dosyalar once kisiplandir/atlanir.
    """
    uyarilar: List[str] = []
    icerikler: List[Dict[str, Any]] = []
    for ham in dosya_listesi:
        temiz = (ham or "").strip().replace("\\", "/")
        if not temiz:
            continue
        hedef = _guvenli_hedef(kok, temiz)
        if hedef is None or not os.path.isfile(hedef):
            uyarilar.append("baglam dosyasi okunamadi: %s" % temiz)
            continue
        try:
            with open(hedef, "r", encoding="utf-8", errors="replace") as fh:
                icerik = fh.read()
        except OSError as exc:
            uyarilar.append("baglam dosyasi okunamadi: %s (%s)" % (temiz, exc))
            continue
        kisaltildi = False
        if len(icerik) > MAX_DOSYA_BOYUT:
            icerik = icerik[:MAX_DOSYA_BOYUT]
            kisaltildi = True
        icerikler.append({"yol": temiz, "icerik": icerik, "kisaltildi": kisaltildi,
                          "atlandi": False})
    toplam = sum(len(x["icerik"]) for x in icerikler)
    if toplam > MAX_BAGLAM:
        kalan = MAX_BAGLAM
        for x in reversed(icerikler):               # en eski once kirpilir
            if kalan <= 0:
                x["icerik"] = ""
                x["atlandi"] = True
                continue
            if len(x["icerik"]) > kalan:
                x["icerik"] = x["icerik"][:kalan]
                x["kisaltildi"] = True
            kalan -= len(x["icerik"])
    parcalar: List[str] = []
    for x in icerikler:
        if x["atlandi"]:
            uyarilar.append("baglam siniri (%d karakter): en eski dosya once "
                            "atlandi: %s" % (MAX_BAGLAM, x["yol"]))
            continue
        if x["kisaltildi"]:
            uyarilar.append("baglam kisaltildi: %s" % x["yol"])
        parcalar.append("### %s\n```\n%s\n```" % (x["yol"], x["icerik"]))
    parcalar.append("### PROJE OZETI (app/ ve tools/)")
    parcalar.append("```\n%s\n```" % proje_ozeti(kok))
    return "\n\n".join(parcalar), uyarilar


# ---------------------------------------------------------------------
# Gemini cagrisi
# ---------------------------------------------------------------------
SISTEM_TALIMATI = """Sen Jarvis projesi icin calisan kidemli bir yazilim gelistiricisisin.

KURALLAR:
1) Aciklamalari (prose) Turkce yaz, ancak KOD icinde Turkce diyakritik KULLANMA.
   Yorumlar, tanimlayicilar ve metinler ASCII olmali (ornek: "gunluk", "hata",
   "kisi", "calistir", "sifrela", "ozet").
2) Mevcut kod stilini ve duzeni birebir takip et. Ayni yardimci fonksiyonlari
   yeniden yazma; projede var olanlari kullan.
3) Gerektirmedikce YENI DOSYA OLUSTURMA. Degisiklik gerekiyorsa ilgili dosyanin
   TAMAMINI dondur.
4) Her dosya icin eksiksiz (tam) dosya icerigini dondur; parca veya "..." kullanma.
5) Her dosyadan hemen once tam olarak su satiri yaz:
   # FILE: <proje-relative/yol>
   Bu satir kod blogunun ilk satiri olarak da olabilir.
6) Her dosyayi kendi programlama diliyle etiketlenmis bir kod blogu icinde ver
   (ornegin ```python ... ```).
7) Kod bloglarinin DISINDA hicbir sey yazma: ne aciklama, ne yorum, ne teshis.
8) Cevap odakli ve eksiksiz olsun; gereksiz dosya uretme."""


def model_uret(gorev: str, baglam: str, model: Optional[str] = None) -> Dict[str, Any]:
    """app/gemini.py istemcisi ile kod uretir. Hatalar GeminiHatasi olarak cikar."""
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)
    try:
        import gemini as gemini_mod
    except Exception as exc:                       # noqa: BLE001
        raise GeminiHatasi("app/gemini.py yuklenemedi: %s" % exc)
    mesajlar = [
        {"role": "system", "content": SISTEM_TALIMATI},
        {"role": "user", "content": "GOREV:\n%s\n\nPROJE BAGLAMI:\n%s" % (gorev, baglam)},
    ]
    try:
        yanit = gemini_mod.CLIENT.generate(
            mesajlar, temperature=0.2, max_output_tokens=8192, model=model or None)
    except gemini_mod.GeminiError as exc:
        raise GeminiHatasi(str(exc), exc.status, exc.code)
    yanit = dict(yanit or {})
    yanit["anahtar_sayisi"] = gemini_mod.POOL.count()
    return yanit


# ---------------------------------------------------------------------
# Dosya yazma ve inceleme
# ---------------------------------------------------------------------
def dosyalari_yaz(cikti: str, dosyalar: List[Dict[str, Any]]) -> List[str]:
    """Uretilen dosyalari <out>/dosyalar altina yazar."""
    yazilan: List[str] = []
    for d in dosyalar:
        hedef = os.path.join(cikti, "dosyalar", *d["yol"].split("/"))
        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        with open(hedef, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(d.get("icerik", ""))
        yazilan.append(hedef)
    return yazilan


def derleme_kontrol(dosya_yolu: str, zaman_asimi: int = DERLEME_ZAMANI) -> Tuple[str, str]:
    """py_compile ile derleme denetimi. Doner: (durum, hata_metni)."""
    try:
        sonuc = subprocess.run(
            [sys.executable, "-m", "py_compile", dosya_yolu],
            capture_output=True, text=True, timeout=zaman_asimi)
    except subprocess.TimeoutExpired:
        return "HATA", "derleme zaman asimi (%d sn)" % zaman_asimi
    except Exception as exc:                       # noqa: BLE001
        return "HATA", str(exc)
    if sonuc.returncode == 0:
        return "OK", ""
    hata = ((sonuc.stderr or "") + "\n" + (sonuc.stdout or "")).strip()
    return "HATA", hata[:2000]


def fark_ozeti(kok: str, yol: str, yeni: str) -> Tuple[bool, int, int]:
    """Mevcut dosyayla unified diff. Doner: (mevcut_mu, eklenen, silinen)."""
    hedef = _guvenli_hedef(kok, yol)
    if hedef is None or not os.path.isfile(hedef):
        return False, 0, 0
    try:
        with open(hedef, "r", encoding="utf-8", errors="replace") as fh:
            eski = fh.read()
    except OSError:
        return False, 0, 0
    eklenen = silinen = 0
    for satir in difflib.unified_diff(eski.splitlines(True), yeni.splitlines(True),
                                     fromfile="mevcut", tofile="yeni"):
        if satir.startswith("+++") or satir.startswith("---"):
            continue
        if satir.startswith("+"):
            eklenen += 1
        elif satir.startswith("-"):
            silinen += 1
    return True, eklenen, silinen


def incele(kok: str, cikti: str, dosyalar: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Uretilen dosyalari denetler. Doner: (kayitlar, uyarilar)."""
    kayitlar: List[Dict[str, Any]] = []
    uyarilar: List[str] = []
    for d in dosyalar:
        yol = d["yol"]
        kaynak = os.path.join(cikti, "dosyalar", *yol.split("/"))
        kayit: Dict[str, Any] = {
            "yol": yol,
            "dil": d.get("dil", ""),
            "durum": "YENI",
            "derleme": "ATLANDI",
            "derleme_hata": "",
            "mevcut": False,
            "eklenen_satir": 0,
            "silinen_satir": 0,
            "boyut": len(d.get("icerik", "")),
            "uygulandi": False,
        }
        mevcut, ek, sil = fark_ozeti(kok, yol, d.get("icerik", ""))
        kayit["mevcut"] = mevcut
        kayit["eklenen_satir"] = ek
        kayit["silinen_satir"] = sil
        if mevcut:
            kayit["durum"] = "GUNCELLENIYOR"
        if yol.lower().endswith(".py"):
            durum, hata = derleme_kontrol(kaynak)
            kayit["derleme"] = durum
            kayit["derleme_hata"] = hata
            if durum == "HATA":
                uyarilar.append("%s derlenmedi" % yol)
        kayitlar.append(kayit)
    _temizle_pycache(os.path.join(cikti, "dosyalar"))
    return kayitlar, uyarilar


# ---------------------------------------------------------------------
# Rapor
# ---------------------------------------------------------------------
def _kullanim_ozet(kullanim: Dict[str, Any]) -> str:
    k = kullanim or {}
    giris = k.get("promptTokenCount", 0)
    cikis = k.get("candidatesTokenCount", 0)
    toplam = k.get("totalTokenCount", 0)
    if not toplam:
        toplam = (giris or 0) + (cikis or 0)
    return "giris=%s cikis=%s toplam=%s" % (giris, cikis, toplam)


def rapor_uret(gorev: str, model: str, kullanim: Dict[str, Any], anahtar_sayisi: int,
               cikti: str, kayitlar: List[Dict[str, Any]], reddedilen: List[Dict[str, str]],
               taslanan: List[str], uyarilar: List[str]) -> Dict[str, Any]:
    """Makine tarafi rapor sozlugunu uretir."""
    derleme_hatalari = [k for k in kayitlar if k.get("derleme") == "HATA"]
    return {
        "arac": "gemini-dev",
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "gorev": gorev,
        "model": model or "(bilinmiyor)",
        "anahtar_sayisi": anahtar_sayisi,
        "kullanim": kullanim or {},
        "cikti_dizini": cikti,
        "dosyalar": kayitlar,
        "reddedilen_yollar": reddedilen,
        "taslanan_dosyalar": taslanan,
        "uyarilar": list(uyarilar),
        "ozet": {
            "dosya_sayisi": len(kayitlar),
            "derleme_hata": len(derleme_hatalari),
            "uygulanan": sum(1 for k in kayitlar if k.get("uygulandi")),
        },
        "basarili": not derleme_hatalari,
        "cikis_kodu": 1 if derleme_hatalari else 0,
    }


def _md_hucre(deger: Any) -> str:
    return str(deger).replace("|", "\\|").replace("\n", " ")


def rapor_yaz(cikti: str, rapor: Dict[str, Any]) -> Tuple[str, str]:
    """rapor.md ve rapor.json dosyalarini yazar. Doner: (md_yol, json_yol)."""
    os.makedirs(cikti, exist_ok=True)
    md_yol = os.path.join(cikti, "rapor.md")
    json_yol = os.path.join(cikti, "rapor.json")
    with open(json_yol, "w", encoding="utf-8") as fh:
        json.dump(rapor, fh, ensure_ascii=False, indent=2)

    ozet = rapor.get("ozet") or {}
    sat: List[str] = []
    sat.append("# Gemini Dev Raporu")
    sat.append("")
    sat.append("- Zaman: %s" % rapor.get("zaman", ""))
    sat.append("- Gorev: %s" % _md_hucre(rapor.get("gorev", "")))
    sat.append("- Model: %s" % _md_hucre(rapor.get("model", "")))
    sat.append("- Anahtar havuzu: %d anahtar" % rapor.get("anahtar_sayisi", 0))
    sat.append("- Kullanim: %s" % _kullanim_ozet(rapor.get("kullanim") or {}))
    sat.append("- Cikti dizini: %s" % _md_hucre(rapor.get("cikti_dizini", "")))
    sat.append("- Sonuc: %s" % ("BASARILI" if rapor.get("basarili") else "BASARISIZ"))
    sat.append("- Ozet: %s dosya, %s derleme hatasi, %s uygulandi" % (
        ozet.get("dosya_sayisi", 0), ozet.get("derleme_hata", 0), ozet.get("uygulanan", 0)))
    sat.append("")
    sat.append("## Dosyalar")
    sat.append("")
    sat.append("| Yol | Durum | Derleme | Mevcut | + | - | Boyut | Uygulandi |")
    sat.append("|---|---|---|---|---|---|---|---|")
    for k in rapor.get("dosyalar", []):
        sat.append("| %s | %s | %s | %s | %d | %d | %d | %s |" % (
            _md_hucre(k.get("yol", "")), _md_hucre(k.get("durum", "")),
            _md_hucre(k.get("derleme", "")), "evet" if k.get("mevcut") else "hayir",
            k.get("eklenen_satir", 0), k.get("silinen_satir", 0),
            k.get("boyut", 0), "evet" if k.get("uygulandi") else "hayir"))
    if not rapor.get("dosyalar"):
        sat.append("| (dosya uretilmedi) | - | - | - | 0 | 0 | 0 | hayir |")

    sat.append("")
    sat.append("## Uyarilar")
    sat.append("")
    uyarilar = rapor.get("uyarilar") or []
    if uyarilar:
        for u in uyarilar:
            sat.append("- %s" % _md_hucre(u))
    else:
        sat.append("- (uyari yok)")

    sat.append("")
    sat.append("## Reddedilen yollar")
    sat.append("")
    reddedilen = rapor.get("reddedilen_yollar") or []
    if reddedilen:
        for r in reddedilen:
            sat.append("- %s : %s" % (_md_hucre(r.get("yol", "")),
                                      _md_hucre(r.get("neden", ""))))
    else:
        sat.append("- (yok)")

    taslanan = rapor.get("taslanan_dosyalar") or []
    if taslanan:
        sat.append("")
        sat.append("## Asilan dosyalar")
        sat.append("")
        for t in taslanan:
            sat.append("- %s" % _md_hucre(t))

    sat.append("")
    sat.append("## Ayriinti")
    sat.append("")
    for k in rapor.get("dosyalar", []):
        if k.get("derleme_hata"):
            sat.append("### %s" % _md_hucre(k.get("yol", "")))
            sat.append("")
            sat.append("```")
            sat.append(str(k["derleme_hata"])[:1500])
            sat.append("```")
            sat.append("")

    with open(md_yol, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sat))
    return md_yol, json_yol


# ---------------------------------------------------------------------
# Uygulama
# ---------------------------------------------------------------------
def dosyalari_uygula(kok: str, cikti: str, kayitlar: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    """Denetlenen dosyalari proje kokune kopyalar. Doner: (yazilan, atlanan)."""
    yazilan: List[str] = []
    atlanan: List[str] = []
    for k in kayitlar:
        yol = k.get("yol", "")
        if k.get("derleme") == "HATA":
            atlanan.append("%s : derleme kontrolunden gecmedi" % yol)
            continue
        hedef = _guvenli_hedef(kok, yol)
        if hedef is None:
            atlanan.append("%s : proje kokunden kacan yol" % yol)
            continue
        kaynak = os.path.join(cikti, "dosyalar", *yol.split("/"))
        if not os.path.isfile(kaynak):
            atlanan.append("%s : asama dosyasi bulunamadi" % yol)
            continue
        if os.path.isfile(hedef):
            yedek = os.path.join(cikti, "backup", *yol.split("/"))
            os.makedirs(os.path.dirname(yedek), exist_ok=True)
            shutil.copy2(hedef, yedek)
        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        shutil.copy2(kaynak, hedef)
        k["uygulandi"] = True
        yazilan.append(yol)
    return yazilan, atlanan


# ---------------------------------------------------------------------
# Kendi kendini testi (cevrimdisi)
# ---------------------------------------------------------------------
SAHTE_YANIT = (
    "# FILE: app/demo_mod.py\n"
    "```python\n"
    "def topla(a, b):\n"
    "    return a + b\n"
    "```\n"
    "\n"
    "# FILE: app/kirli_mod.py\n"
    "```python\n"
    "def bozuk(a\n"
    "    return a\n"
    "```\n"
)


def self_test() -> int:
    """Cevrimdisi kendi kendini testi (API cagrisi yapmaz)."""
    gecti = 0
    kaldi = 0
    gecici = tempfile.mkdtemp(prefix="gemini-dev-selftest-")
    try:
        dosyalar, reddedilen = yaniti_ayir(SAHTE_YANIT, ROOT)
        if len(dosyalar) == 2:
            gecti += 1
            print("  [GECTI] iki dosya blogu cikarildi")
        else:
            kaldi += 1
            print("  [KALDI] iki dosya blogu cikarildi :: %d bulundu" % len(dosyalar))
        dosyalari_yaz(gecici, dosyalar)
        kayitlar, _ = incele(ROOT, gecici, dosyalar)
        durumlar = {k["yol"]: k["derleme"] for k in kayitlar}
        if durumlar.get("app/demo_mod.py") == "OK":
            gecti += 1
            print("  [GECTI] gecerli dosya derlendi")
        else:
            kaldi += 1
            print("  [KALDI] gecerli dosya derlendi :: %s" % durumlar.get("app/demo_mod.py"))
        if durumlar.get("app/kirli_mod.py") == "HATA":
            gecti += 1
            print("  [GECTI] bozuk dosya derlenmedi")
        else:
            kaldi += 1
            print("  [KALDI] bozuk dosya derlenmedi :: %s" % durumlar.get("app/kirli_mod.py"))
        kotu, red = yaniti_ayir("# FILE: ../kacis.py\n```python\nx = 1\n```\n", ROOT)
        if not kotu and red:
            gecti += 1
            print("  [GECTI] kacis yolu reddedildi")
        else:
            kaldi += 1
            print("  [KALDI] kacis yolu reddedildi :: %s" % (kotu, red))
        rapor = rapor_uret("self-test", "yok", {}, 0, gecici, kayitlar, reddedilen, [], [])
        rapor_yaz(gecici, rapor)
        if os.path.isfile(os.path.join(gecici, "rapor.json")):
            gecti += 1
            print("  [GECTI] rapor.json uretildi")
        else:
            kaldi += 1
            print("  [KALDI] rapor.json uretildi")
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
    print("")
    print("=" * 54)
    print("SONUC: %d gecti, %d kaldi" % (gecti, kaldi))
    return 1 if kaldi else 0


# ---------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gemini-dev.py",
        description="Gemini ile kod uret, denetle ve istege bagli projeye uygula.")
    ap.add_argument("--task", help="Yapilacak isin aciklamasi (Turkce)")
    ap.add_argument("--files", default="",
                    help="Baglam olarak verilecek proje-relative dosyalar (virgulle)")
    ap.add_argument("--out", default=os.path.join("data", "gemini-out"),
                    help="Cikti dizini (varsayilan: data\\gemini-out)")
    ap.add_argument("--apply", action="store_true",
                    help="Denetlenen dosyalari proje kokune kopyala")
    ap.add_argument("--model", default=None, help="Kullanilacak Gemini modeli")
    ap.add_argument("--max-files", type=int, default=6,
                    help="Islenecek azami uretilen dosya sayisi (varsayilan 6)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Projeye yazma; sadece incele ve raporla")
    ap.add_argument("--self-test", action="store_true",
                    help="Cevrimdisi kendi kendini testi calistir ve cik")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.task or not args.task.strip():
        print("HATA: --task zorunlu (veya --self-test kullan).")
        ap.print_usage()
        return 2

    cikti = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    try:
        os.makedirs(cikti, exist_ok=True)
    except OSError as exc:
        print("HATA: cikti dizini olusturulamadi (%s): %s" % (cikti, exc))
        return 2

    dosya_listesi = [d.strip() for d in (args.files or "").split(",") if d.strip()]
    baglam, baglam_uyarilari = baglam_olustur(ROOT, dosya_listesi)
    print("Baglam: %d karakter, %d dosya" % (len(baglam), len(dosya_listesi)))
    for u in baglam_uyarilari:
        print("  [UYARI] " + u)

    try:
        yanit = model_uret(args.task, baglam, args.model)
    except GeminiHatasi as exc:
        print("HATA: Gemini istegi basarisiz: %s" % exc)
        if exc.status or exc.code:
            print("  durum=%s kod=%s" % (exc.status, exc.code))
        return 2
    except Exception as exc:                       # noqa: BLE001
        print("HATA: beklenmeyen hata: %s" % exc)
        return 2

    metin = yanit.get("text", "") or ""
    model = yanit.get("model", "(bilinmiyor)")
    kullanim = yanit.get("usage", {}) or {}
    anahtar_sayisi = yanit.get("anahtar_sayisi", 0)
    print("Model: %s | anahtar havuzu: %d | kullanim: %s" % (
        model, anahtar_sayisi, _kullanim_ozet(kullanim)))

    dosyalar, reddedilen = yaniti_ayir(metin, ROOT)
    taslanan: List[str] = []
    if args.max_files > 0 and len(dosyalar) > args.max_files:
        for d in dosyalar[args.max_files:]:
            taslanan.append(d["yol"])
        dosyalar = dosyalar[:args.max_files]

    if not dosyalar and not reddedilen:
        # Isaret yok: tum yaniti answer.md olarak kaydet.
        os.makedirs(os.path.join(cikti, "dosyalar"), exist_ok=True)
        with open(os.path.join(cikti, "dosyalar", "answer.md"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(metin)
        dosyalar = [{"yol": "answer.md", "dil": "markdown", "icerik": metin}]
        print("Dosya isareti bulunamadi; ham yanit answer.md olarak kaydedildi.")
    else:
        dosyalari_yaz(cikti, dosyalar)
        for r in reddedilen:
            print("  [RED] %s : %s" % (r.get("yol", ""), r.get("neden", "")))
        for t in taslanan:
            print("  [ASILDI] %s : --max-files siniri (%d)" % (t, args.max_files))

    kayitlar, uyarilar = incele(ROOT, cikti, dosyalar)
    for k in kayitlar:
        print("  [DENETIM] %s : derleme=%s durum=%s (+%d/-%d)" % (
            k["yol"], k["derleme"], k["durum"], k["eklenen_satir"], k["silinen_satir"]))

    rapor = rapor_uret(args.task, model, kullanim, anahtar_sayisi, cikti,
                       kayitlar, reddedilen, taslanan,
                       uyarilar + baglam_uyarilari +
                       ["%s atlandi (--max-files)" % t for t in taslanan])
    rapor_yaz(cikti, rapor)

    if args.apply and args.dry_run:
        print("NOT: --dry-run verildi, proje icine yazilmadi (--apply etkisiz).")
    elif args.apply:
        yazilan, atlanan = dosyalari_uygula(ROOT, cikti, kayitlar)
        if yazilan:
            print("Yazilan dosyalar:")
            for y in yazilan:
                print("  + %s" % y)
        else:
            print("Hicbir dosya yazilmadi.")
        if atlanan:
            print("Atlanan dosyalar:")
            for a in atlanan:
                print("  - %s" % a)
        rapor_yaz(cikti, rapor)
    else:
        print("Uygulama yapilmadi (--apply kullanilmadi).")

    print("Rapor: %s" % os.path.join(cikti, "rapor.md"))
    print("Rapor: %s" % os.path.join(cikti, "rapor.json"))
    return 1 if not rapor["basarili"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
