#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jarvis sistem katalogu testi (app/systems_catalog.json + app/systems.py).

Kapsam:
  1) Katalog JSON sema dogrulamasi (yapi, id, zorunlu alanlar, cikti alani)
  2) app/systems.py ice aktarilir; listele() ile katalog + yerel sistem raporu
  3) Motor sozlesmesi kontrolleri (cevrimdisi)
  4) Canli ornek calistirma: rastgele sistemler gercek HTTP ile calistirilir

Cikti bicimi tools/test-corpus.py ile ayni: "SONUC: N gecti, M kaldi".
Cikis kodu 0 = hepsi gecti, 1 = hata var.

Calistirma:
    python -u tools/test-systems.py
    python -u tools/test-systems.py --ornek 40
"""
import argparse
import json
import os
import random
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import systems as S  # noqa: E402

KATALOG_YOLU = os.path.join(ROOT, "app", "systems_catalog.json")
ID_KURALLARI = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
GECERLI_TIPLER = ("json", "text", "rss")
ZORUNLU_ALANLAR = ("id", "ad", "kategori", "not", "url")
CIKTI_ALANLARI = ("extract", "fields", "template")
MINSIMUM_SISTEM = 300

GECTI = 0
KALDI = 0
HATALAR = []
BILGILER = []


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


def ascii_mi(metin):
    """Turkce karakter kullanmadan yazilmis mi?"""
    try:
        metin.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def cikti_alani(tanim):
    """Sistemin cikti tanimini dondurur (motor davranisina gore).

    Motor sirasi: template -> fields -> extract.
    tip rss  : cikti RSS ogelerinden gelir (limit belirler).
    tip text : cikti ham metnin tamamidir.
    """
    tip = str(tanim.get("type") or "json")
    if tip == "rss":
        return "rss:limit" if tanim.get("limit") else ""
    if tip == "text":
        return "text:ham"
    for alan in ("template", "fields", "extract"):
        if tanim.get(alan):
            return alan
    return ""


# ---------------------------------------------------------------------
# 1) Katalog sema dogrulamasi
# ---------------------------------------------------------------------
def test_sema():
    baslik("1) Katalog sema dogrulamasi")
    ok("katalog dosyasi var", os.path.isfile(KATALOG_YOLU), KATALOG_YOLU)
    if not os.path.isfile(KATALOG_YOLU):
        return []

    with open(KATALOG_YOLU, "r", encoding="utf-8") as fh:
        ham = fh.read()
    try:
        veri = json.loads(ham)
    except Exception as exc:
        ok("katalog JSON olarak okunuyor", False, str(exc))
        return []

    ok("katalog JSON olarak okunuyor", True)
    ok("katalog kok yapisi sozluk", isinstance(veri, dict), str(type(veri)))
    if not isinstance(veri, dict):
        return []
    ok("surum alani 1", veri.get("surum") == 1, str(veri.get("surum")))
    sistemler = veri.get("sistemler")
    ok("sistemler alani liste", isinstance(sistemler, list), str(type(sistemler)))
    if not isinstance(sistemler, list):
        return []
    ok("en az %d sistem var" % MINSIMUM_SISTEM, len(sistemler) >= MINSIMUM_SISTEM,
       str(len(sistemler)))

    gorulen = set()
    hatali_id = []
    hatali_alan = []
    hatali_cikti = []
    hatali_tip = []
    hatali_ascii = []
    hatali_kategori = []
    hatali_url = []
    kategori_sayac = {}
    tip_sayac = {}

    for i, tanim in enumerate(sistemler):
        if not isinstance(tanim, dict):
            hatali_alan.append("#%d sozluk degil" % i)
            continue
        kimlik = tanim.get("id")
        if not isinstance(kimlik, str) or not kimlik:
            hatali_id.append("#%d id eksik" % i)
            continue
        if kimlik in gorulen:
            hatali_id.append(kimlik + " (tekrar)")
        gorulen.add(kimlik)
        if not ID_KURALLARI.match(kimlik):
            hatali_id.append(kimlik + " (kebab-case degil)")
        if not ascii_mi(kimlik):
            hatali_ascii.append(kimlik + " (id)")

        eksik = [a for a in ZORUNLU_ALANLAR
                 if not isinstance(tanim.get(a), str) or not tanim.get(a)]
        if eksik:
            hatali_alan.append(kimlik + " eksik: " + ",".join(eksik))

        for alan in ("ad", "not"):
            deger = tanim.get(alan)
            if isinstance(deger, str) and deger and not ascii_mi(deger):
                hatali_ascii.append(kimlik + " (" + alan + ")")

        kategori = tanim.get("kategori")
        if not isinstance(kategori, str) or not kategori:
            hatali_kategori.append(kimlik + " kategori yok")
        else:
            if kategori != kategori.lower() or " " in kategori:
                hatali_kategori.append(kimlik + " kategori bicimi: " + kategori)
            kategori_sayac[kategori] = kategori_sayac.get(kategori, 0) + 1

        url = tanim.get("url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            hatali_url.append(kimlik + " url gecersiz")

        tip = tanim.get("type", "json")
        if tip not in GECERLI_TIPLER:
            hatali_tip.append(kimlik + " tip: " + str(tip))
        else:
            tip_sayac[tip] = tip_sayac.get(tip, 0) + 1

        adet = len([a for a in CIKTI_ALANLARI if tanim.get(a)])
        if adet > 1:
            hatali_cikti.append(kimlik + " birden fazla cikti alani: " + str(adet))
        if not cikti_alani(tanim):
            hatali_cikti.append(kimlik + " cikti alani yok")

        if tanim.get("fields") is not None:
            alanlar = tanim.get("fields")
            if not isinstance(alanlar, list) or not alanlar:
                hatali_cikti.append(kimlik + " fields listesi degil")
            else:
                for alan in alanlar:
                    if (not isinstance(alan, (list, tuple)) or len(alan) < 2
                            or not isinstance(alan[1], str) or not alan[1]):
                        hatali_cikti.append(kimlik + " fields girdisi hatali")
                        break
        if tanim.get("extract") is not None:
            if not isinstance(tanim["extract"], str) or not tanim["extract"]:
                hatali_cikti.append(kimlik + " extract yolu bos")
        if tanim.get("template") is not None:
            if not isinstance(tanim["template"], str) or not tanim["template"]:
                hatali_cikti.append(kimlik + " template bos")

    ok("id'ler benzersiz ve kebab-case", not hatali_id,
       "; ".join(hatali_id[:8]))
    ok("zorunlu alanlar dolu", not hatali_alan, "; ".join(hatali_alan[:8]))
    ok("kategoriler Turkce kucuk harf", not hatali_kategori,
       "; ".join(hatali_kategori[:8]))
    ok("url'ler http(s) ile basliyor", not hatali_url, "; ".join(hatali_url[:8]))
    ok("tipler gecerli", not hatali_tip, "; ".join(hatali_tip[:8]))
    ok("ad/not/id ASCII Turkce", not hatali_ascii, "; ".join(hatali_ascii[:8]))
    ok("her sistemde en az 1 cikti alani", not hatali_cikti,
       "; ".join(hatali_cikti[:8]))

    bilgi("katalog", "sistem=%d kategori=%d tip=%s"
          % (len(sistemler), len(kategori_sayac),
             ",".join("%s:%d" % (k, v) for k, v in sorted(tip_sayac.items()))))
    bilgi("kategoriler", " ".join("%s=%d" % (k, v)
                                 for k, v in sorted(kategori_sayac.items())))
    return sistemler


# ---------------------------------------------------------------------
# 2) Motor (app/systems.py) entegrasyonu
# ---------------------------------------------------------------------
def test_motor(sistemler):
    baslik("2) app/systems.py entegrasyonu")
    ok("katalog_yukle() liste donuyor", isinstance(S.katalog_yukle(), list))
    yuklenen = S.katalog_yukle()
    ok("motor katalogu okuyor", len(yuklenen) == len(sistemler),
       "motor=%d dosya=%d" % (len(yuklenen), len(sistemler)))

    liste = S.listele()
    ok("listele() liste donuyor", isinstance(liste, list) and len(liste) > 0)
    http_tane = [x for x in liste if x.get("tip") == "http"]
    yerel_tane = [x for x in liste if x.get("tip") == "yerel"]
    ok("katalog + yerel toplami dosya ile tutarli",
       len(http_tane) == len(sistemler),
       "http=%d yerel=%d" % (len(http_tane), len(yerel_tane)))

    katalog_id = set(x["id"] for x in sistemler if isinstance(x, dict))
    liste_id = set(x["id"] for x in liste)
    ok("her katalog sistemi listede", katalog_id.issubset(liste_id),
       str(sorted(katalog_id - liste_id)[:5]))
    ok("YEREL kayitlari dolu", len(S.YEREL) > 0, str(len(S.YEREL)))
    ok("kategoriler() bos degil", bool(S.kategoriler()))

    ornek = sistemler[0]["id"] if sistemler else ""
    bulunan = S.bul(ornek)
    ok("bul() katalog sistemini buluyor", bool(bulunan), ornek)
    yok = S.calistir("boyle-bir-sistem-yok")
    ok("calistir() bilinmeyen kimlikte hata veriyor",
       yok.get("ok") is False, str(yok.get("hata")))
    bos = S.calistir_http({"url": ""}, "test")
    ok("calistir_http() url yoksa hata veriyor", bos.get("ok") is False)
    bos2 = S.calistir_http({"url": "https://example.invalid/x"}, "")
    ok("calistir_http() erisilemeyen adreste hata veriyor", bos2.get("ok") is False)

    bilgi("motor", "katalog=%d yerel=%d toplam=%d"
          % (len(http_tane), len(yerel_tane), len(liste)))
    bilgi("yerel sistemler", " ".join(sorted(S.YEREL.keys())))


# ---------------------------------------------------------------------
# 3) Canli ornek calistirma
# ---------------------------------------------------------------------
def test_canli(sistemler, adet):
    baslik("3) Canli ornek calistirma (rastgele " + str(adet) + " sistem)")
    if not sistemler:
        ok("ornek icin sistem var", False, "katalog bos")
        return
    adet = min(adet, len(sistemler))
    rastgele = random.Random(20261208)
    secilen = rastgele.sample(sistemler, adet)
    basarili = 0
    hatalar = []
    for tanim in secilen:
        kimlik = tanim.get("id")
        ornek = tanim.get("ornek", "")
        sonuc = S.calistir(kimlik, ornek)
        if not (sonuc.get("ok") and str(sonuc.get("cikti", "")).strip()):
            # Hiz siniri (429) ve zaman asimi gecici olabilir: bir kez daha dene.
            hata = str(sonuc.get("hata") or "")
            if "429" in hata or "yanit vermedi" in hata:
                time.sleep(2.5)
                sonuc = S.calistir(kimlik, ornek)
        if not (sonuc.get("ok") and str(sonuc.get("cikti", "")).strip()):
            # Hiz siniri (429) ve zaman asimi gecici olabilir: bir kez daha dene.
            hata = str(sonuc.get("hata") or "")
            if "429" in hata or "yanit vermedi" in hata:
                time.sleep(2.5)
                sonuc = S.calistir(kimlik, ornek)
        if sonuc.get("ok") and str(sonuc.get("cikti", "")).strip()):
            basarili += 1
        else:
            hatalar.append(kimlik + " :: " + str(sonuc.get("hata") or "bos cikti"))
    ok("canli orneklerin tamami basarili", basarili == adet,
       "%d/%d basarili; " % (basarili, adet) + "; ".join(hatalar[:6]))
    bilgi("canli", "%d/%d sistem gercek HTTP ile calisti" % (basarili, adet))
    for h in hatalar:
        print("  [HATA] " + h)


def main():
    ap = argparse.ArgumentParser(description="Jarvis sistem katalogu testi")
    ap.add_argument("--ornek", type=int, default=25,
                    help="Canli test edilecek rastgele sistem sayisi")
    args = ap.parse_args()

    print("Jarvis sistem katalogu testi")
    print("Kok dizin: " + ROOT)
    print("Katalog: " + KATALOG_YOLU)

    sistemler = test_sema()
    test_motor(sistemler)
    test_canli(sistemler, args.ornek)

    print("")
    print("=" * 54)
    print("SONUC: %d gecti, %d kaldi" % (GECTI, KALDI))
    for b in BILGILER:
        print("  bilgi  " + b)
    for h in HATALAR:
        print("  hata   " + h)
    print("=" * 54)
    return 1 if KALDI else 0


if __name__ == "__main__":
    sys.exit(main())
