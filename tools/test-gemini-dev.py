#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gemini gelistirme hizlandirici (tools/gemini-dev.py) cevrimdisi test betigi.

Kapsam:
  1) Yanit ayristirma - "# FILE: <yol>" isaretli iki dosya blogu cikariliyor mu?
  2) Derleme denetimi - gecerli dosya derleniyor, bozuk dosya derlenmiyor mu?
  3) Rapor - rapor.md + rapor.json beklenen durum alanlariyla uretiliyor mu?
  4) Yol guvenligi - proje kokunden kacan yol (../) reddediliyor mu?

Bu test HICBIR API CAGRISI YAPMAZ (tamamen cevrimdisi).

Calistirma:
    python tools/test-gemini-dev.py
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARAC_YOLU = os.path.join(ROOT, "tools", "gemini-dev.py")

# ASCII kalmasi icin Turkce diyakritikler kacis dizisiyle yazilir.
KACIS_YOL = "../ka\u00e7\u0131\u015f.py"

GECTI = 0
KALDI = 0
HATALAR = []
BILGILER = []

# Sahte Gemini yaniti: bir gecerli, bir bozuk Python dosyasi.
SAHTE_YANIT = (
    "# FILE: app/demo_mod.py\n"
    "```python\n"
    "# -*- coding: utf-8 -*-\n"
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


def ok(islem, kosul, not_=""):
    global GECTI, KALDI
    if kosul:
        GECTI += 1
        print("  [GECTI] " + islem)
    else:
        KALDI += 1
        HATALAR.append(islem + ((" :: " + not_) if not_ else ""))
        print("  [KALDI] " + islem + ((" :: " + not_) if not_ else ""))


def bilgi(ad, metin):
    BILGILER.append(ad + ": " + metin)
    print("  [BILGI] " + ad + ": " + metin)


def baslik(ad):
    print("")
    print("=== " + ad + " ===")


def araci_yukle():
    """tools/gemini-dev.py dosyasini modul olarak yukler (adi tirnak iceriyor)."""
    spec = importlib.util.spec_from_file_location("gemini_dev", ARAC_YOLU)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------
# 1) Yanit ayristirma
# ---------------------------------------------------------------------
def test_ayristirma(mod):
    baslik("1) Yanit ayristirma")
    dosyalar, reddedilen = mod.yaniti_ayir(SAHTE_YANIT, ROOT)
    ok("iki dosya blogu cikarildi", len(dosyalar) == 2,
       "bulunan: %d" % len(dosyalar))
    yollar = [d["yol"] for d in dosyalar]
    ok("app/demo_mod.py yolu dogru", "app/demo_mod.py" in yollar, str(yollar))
    ok("app/kirli_mod.py yolu dogru", "app/kirli_mod.py" in yollar, str(yollar))
    ok("dosya icerigi bos degil",
       all(d.get("icerik", "").strip() for d in dosyalar),
       str([(d["yol"], len(d.get("icerik", ""))) for d in dosyalar]))
    ok("gecerli dosya icerigi dogru",
       "def topla(a, b):" in (dosyalar[0].get("icerik", "") if dosyalar else ""),
       "ilk dosya: %s" % (yollar[0] if yollar else "-"))
    ok("reddedilen yol sayisi 0", len(reddedilen) == 0, str(reddedilen))
    return dosyalar


# ---------------------------------------------------------------------
# 2) Derleme denetimi
# ---------------------------------------------------------------------
def test_derleme(mod, dosyalar):
    baslik("2) Derleme denetimi")
    gecici = tempfile.mkdtemp(prefix="gemini-dev-test-")
    try:
        mod.dosyalari_yaz(gecici, dosyalar)
        kayitlar, uyarilar = mod.incele(ROOT, gecici, dosyalar)
        durumlar = {k["yol"]: k["derleme"] for k in kayitlar}
        ok("gecerli dosya derlendi", durumlar.get("app/demo_mod.py") == "OK",
           "durum: %s" % durumlar.get("app/demo_mod.py"))
        ok("bozuk dosya derlenmedi", durumlar.get("app/kirli_mod.py") == "HATA",
           "durum: %s" % durumlar.get("app/kirli_mod.py"))
        hatali = [k for k in kayitlar if k["yol"] == "app/kirli_mod.py"]
        ok("bozuk dosya icin hata metni var",
           bool(hatali and hatali[0].get("derleme_hata")),
           "hata metni bos")
        ok("derleme hatasi uyarilari uretildi", len(uyarilar) >= 1, str(uyarilar))
        bilgi("derleme", str(durumlar))
        return gecici, kayitlar
    except Exception:
        shutil.rmtree(gecici, ignore_errors=True)
        raise


# ---------------------------------------------------------------------
# 3) Rapor
# ---------------------------------------------------------------------
def test_rapor(mod, gecici, kayitlar):
    baslik("3) Rapor dosyalari")
    rapor = mod.rapor_uret("test gorevi", "gemini-test", {"totalTokenCount": 42},
                           10, gecici, kayitlar, [], [], ["ornek uyari"])
    mod.rapor_yaz(gecici, rapor)
    json_yol = os.path.join(gecici, "rapor.json")
    md_yol = os.path.join(gecici, "rapor.md")
    ok("rapor.json olustu", os.path.isfile(json_yol), json_yol)
    ok("rapor.md olustu", os.path.isfile(md_yol), md_yol)
    try:
        with open(json_yol, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
    except Exception as exc:
        ok("rapor.json okunabilir", False, str(exc))
        return
    ok("rapor.json okunabilir", isinstance(veri, dict))
    ok("gorev alani dogru", veri.get("gorev") == "test gorevi", str(veri.get("gorev")))
    ok("model alani var", bool(veri.get("model")), str(veri.get("model")))
    ok("anahtar sayisi alani var", veri.get("anahtar_sayisi") == 10,
       str(veri.get("anahtar_sayisi")))
    ok("kullanim alani var", isinstance(veri.get("kullanim"), dict),
       str(veri.get("kullanim")))
    ok("dosya listesi 2 kayit", len(veri.get("dosyalar") or []) == 2,
       str(len(veri.get("dosyalar") or [])))
    ok("derleme hatasi nedeniyle basarisiz", veri.get("basarili") is False,
       str(veri.get("basarili")))
    ok("cikis kodu 1", veri.get("cikis_kodu") == 1, str(veri.get("cikis_kodu")))
    ok("ozet alani dogru",
       (veri.get("ozet") or {}).get("dosya_sayisi") == 2 and
       (veri.get("ozet") or {}).get("derleme_hata") == 1,
       str(veri.get("ozet")))
    alanlar = ("yol", "durum", "derleme", "derleme_hata", "mevcut",
               "eklenen_satir", "silinen_satir", "boyut", "uygulandi")
    for k in veri.get("dosyalar") or []:
        eksik = [a for a in alanlar if a not in k]
        ok("dosya alanlari tam: " + k.get("yol", "?"), not eksik,
           "eksik: %s" % eksik)
    with open(md_yol, "r", encoding="utf-8") as fh:
        md = fh.read()
    ok("rapor.md dosya tablosu iceriyor", "| Yol |" in md, md[:120])


# ---------------------------------------------------------------------
# 4) Yol guvenligi
# ---------------------------------------------------------------------
def test_yol_guvenligi(mod):
    baslik("4) Yol guvenligi")
    kotu = "# FILE: %s\n```python\nx = 1\n```\n" % KACIS_YOL
    dosyalar, reddedilen = mod.yaniti_ayir(kotu, ROOT)
    ok("kacis yolu dosya olarak alinmadi", len(dosyalar) == 0, str(dosyalar))
    ok("kacis yolu reddedilen listesinde",
       any(r.get("yol") == KACIS_YOL for r in reddedilen), str(reddedilen))
    mutlak = "# FILE: C:/Windows/sistem/evil.py\n```python\nx = 1\n```\n"
    dosyalar2, reddedilen2 = mod.yaniti_ayir(mutlak, ROOT)
    ok("mutlak yol reddedildi", len(dosyalar2) == 0 and len(reddedilen2) == 1,
       str((dosyalar2, reddedilen2)))
    ic = "# FILE: app/ic.py\n```python\nx = 1\n```\n"
    dosyalar3, reddedilen3 = mod.yaniti_ayir(ic, ROOT)
    ok("normal proje yolu kabul edildi",
       len(dosyalar3) == 1 and dosyalar3[0]["yol"] == "app/ic.py",
       str((dosyalar3, reddedilen3)))
    ok("isaret blogun icindeyken de tanindi",
       len(mod.yaniti_ayir("```python\n# FILE: app/ic2.py\nx = 1\n```\n", ROOT)[0]) == 1,
       "ic isaret taninmadi")


# ---------------------------------------------------------------------
def main():
    print("Jarvis gemini-dev test betigi")
    print("Kok dizin: " + ROOT)
    if not os.path.isfile(ARAC_YOLU):
        print("  [KALDI] arac dosyasi bulunamadi :: " + ARAC_YOLU)
        print("")
        print("=" * 54)
        print("SONUC: 0 gecti, 1 kaldi")
        return 1
    mod = araci_yukle()
    gecici = None
    try:
        dosyalar = test_ayristirma(mod)
        gecici, kayitlar = test_derleme(mod, dosyalar)
        test_rapor(mod, gecici, kayitlar)
        test_yol_guvenligi(mod)
    finally:
        if gecici:
            shutil.rmtree(gecici, ignore_errors=True)
    print("")
    print("=" * 54)
    for h in HATALAR:
        print("  hata   " + h)
    for b in BILGILER:
        print("  bilgi  " + b)
    print("SONUC: %d gecti, %d kaldi" % (GECTI, KALDI))
    return 1 if KALDI else 0


if __name__ == "__main__":
    sys.exit(main())
