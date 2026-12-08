#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jarvis offline arama motoru testi (app/corpus.py).

Kapsam:
  1) Modul API'si ve metin yardimcilari (_katla, _metin_oku, _parcala)
  2) Gecici manifest ile indeksleme (Turkce, Ingilizce, CSV, .gz dosyalari)
  3) Arama: Turkce katlama, Ingilizce, bolum filtresi, bos sorgu, limit
  4) durum() ve bolum_listesi() raporlari
  5) Hata durumlari: eksik dosya, ikili dosya, bozuk manifest, eksik manifest

Gercek veri kumesine baglanmaz; gecici dizinde sahte veri seti kurulur ve
modulun yollari (VERI_KLASORU, MANIFEST_YOLU, DB_YOLU) gecici dizine yonlendirilir.

Calistirma:
    python -u tools/test-corpus.py
"""
import gzip
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import corpus  # noqa: E402

GECTI = 0
KALDI = 0
HATALAR = []
BILGILER = []

# Modulun sunmasi gereken herkese acik API.
API = ["indeksle", "ara", "durum", "bolum_listesi",
       "_katla", "_metin_oku", "_parcala"]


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


# ---------------------------------------------------------------------
# Ornek veri seti
# ---------------------------------------------------------------------

TR_METIN = (
    "Hava Durumu Raporu\n"
    "Istanbul'da sıcaklık 25 derece ölçülüyor.\n"
    "Şehir içi rüzgâr hızı 15 km/sa olarak verildi.\n"
    "Bugün güneşli bir gün olacak.\n"
)

EN_METIN = (
    "Economic Report\n"
    "Weather forecast for London is cold and rainy.\n"
    "Economic growth rate is three percent this quarter.\n"
    "Unemployment statistics show a slight decrease.\n"
)

CSV_METIN = (
    "sehir,gun,en_dusuk,en_yuksek\n"
    "Istanbul,2026-12-02,8,17\n"
    "Ankara,2026-12-02,2,11\n"
)

GZ_METIN = (
    "Emergency Response Guide\n"
    "Acil durum yonergesi: yangin, deprem ve sel durumlarinda alinacak adimlar.\n"
    "Tahliye planlari her ilde guncellenmektedir.\n"
)

NOTLAR_METIN = (
    "Diger Bolum Notlari\n"
    "notlarbelgesi bu kaynak bilinmeyen bir bolume ait test metnidir.\n"
)

IKILI_VERI = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
               + b"binarytoken ikili dosya icerigi " + b"\x00" * 64)


def _yaz(yol, metin, kodlama="utf-8"):
    klasor = os.path.dirname(yol)
    if klasor and not os.path.isdir(klasor):
        os.makedirs(klasor, exist_ok=True)
    with open(yol, "wb") as fh:
        fh.write(metin.encode(kodlama) if isinstance(metin, str) else metin)
    return yol


def _yol_bul(sonuclar, yol):
    """Sonuc listesinde verilen yola ait kayit var mi?"""
    return any((r.get("yol") or "") == yol for r in sonuclar)


# ---------------------------------------------------------------------
# 1) Modul API'si ve metin yardimcilari
# ---------------------------------------------------------------------
def test_api():
    baslik("1) Modul API'si ve metin yardimcilari")
    eksik = [ad for ad in API if not callable(getattr(corpus, ad, None))]
    ok("herkese acik API mevcut", not eksik, "eksik: " + ", ".join(eksik))
    ok("sabitler tanimli",
       bool(corpus.KOK) and bool(corpus.VERI_KLASORU)
       and bool(corpus.MANIFEST_YOLU) and bool(corpus.DB_YOLU)
       and isinstance(corpus.BOLUMLER, list),
       str(corpus.BOLUMLER))
    ok("BOLUMLER 8 bolum", len(corpus.BOLUMLER) == 8, str(len(corpus.BOLUMLER)))

    k = corpus._katla("İstanbul ışık şükür ÇĞÖÜ")
    ok("_katla turkce karakterleri katlar", k == "istanbul isik sukur cgou", k)

    parcalar = corpus._parcala("birinci satir\n" + ("x" * 4000) + "\nson satir",
                                1000)
    ok("_parcala yeniden satir sinirinda boler",
       len(parcalar) >= 2 and all(len(p) <= 1200 for p in parcalar),
       "adet=%d" % len(parcalar))


# ---------------------------------------------------------------------
# 2) Gecici veri seti + indeksleme
# ---------------------------------------------------------------------
def test_indeksleme(gecici):
    baslik("2) Gecici veri seti ile indeksleme")
    veri = os.path.join(gecici, "data", "datasets")
    tr_yol = _yaz(os.path.join(veri, "hava_durumu", "meteoroloji", "rapor.txt"),
                  TR_METIN)
    en_yol = _yaz(os.path.join(veri, "ekonomi", "ekonomi-rapor", "rapor.txt"),
                  EN_METIN)
    csv_yol = _yaz(os.path.join(veri, "ekonomi", "ekonomi-rapor", "veri.csv"),
                   CSV_METIN)
    gz_yol = os.path.join(veri, "acil_durum", "acil-rehber", "rehber.txt.gz")
    klasor = os.path.dirname(gz_yol)
    if not os.path.isdir(klasor):
        os.makedirs(klasor, exist_ok=True)
    with gzip.open(gz_yol, "wb") as fh:
        fh.write(GZ_METIN.encode("utf-8"))
    notlar_yol = _yaz(os.path.join(veri, "diger", "bilinmeyen", "notlar.txt"),
                      NOTLAR_METIN)
    ikili_yol = os.path.join(veri, "diger", "bilinmeyen", "gorsel.png")
    _yaz(ikili_yol, IKILI_VERI)
    eksik_yol = os.path.join(veri, "diger", "bilinmeyen", "olmayan.txt")

    manifest = {
        "surum": 1,
        "guncelleme": "2026-12-01T12:00:00",
        "kaynaklar": [
            {"id": "meteoroloji", "bolum": "hava_durumu",
             "ad": "Meteoroloji raporu", "url": "https://example.org/meteo",
             "lisans": "public domain",
             "dosyalar": [{"yol": tr_yol, "bayt": 120, "sha256": "aa",
                           "tarih": "2026-12-01"}]},
            {"id": "ekonomi-rapor", "bolum": "ekonomi",
             "ad": "Ekonomi raporu", "url": "https://example.org/eko",
             "dosyalar": [
                 {"yol": en_yol, "bayt": 130, "sha256": "bb",
                  "tarih": "2026-12-03"},
                 {"yol": csv_yol, "bayt": 60, "sha256": "cc",
                  "tarih": "2026-12-02"}]},
            {"id": "acil-rehber", "bolum": "acil_durum",
             "ad": "Acil durum rehberi", "url": "",
             "dosyalar": [{"yol": gz_yol, "bayt": 90, "sha256": "dd",
                           "tarih": "2026-12-04"}]},
            {"id": "bilinmeyen", "bolum": "bilinmeyen_bolum",
             "ad": "Bilinmeyen bolum", "url": "https://example.org/diger",
             "dosyalar": [
                 {"yol": notlar_yol, "bayt": 70, "sha256": "ee",
                  "tarih": "2026-12-05"},
                 {"yol": ikili_yol, "bayt": 80, "sha256": "ff",
                  "tarih": "2026-12-05"},
                 {"yol": eksik_yol, "bayt": 10, "sha256": "00",
                  "tarih": "2026-12-05"}]},
        ],
    }
    manifest_yolu = os.path.join(veri, "manifest.json")
    with open(manifest_yolu, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    # Modulun yollarini gecici dizine yonlendir.
    corpus.VERI_KLASORU = veri
    corpus.MANIFEST_YOLU = manifest_yolu
    corpus.DB_YOLU = os.path.join(gecici, "data", "corpus.db")

    ilerlemeler = []
    sonuc = corpus.indeksle(ilerleme=lambda m: ilerlemeler.append(m))

    ok("indeksleme sonucu sozluk donuyor", isinstance(sonuc, dict), str(type(sonuc)))
    ok("belge sayisi sifirdan buyuk", sonuc.get("belge", 0) > 0,
       str(sonuc.get("belge")))
    ok("dosya sayisi manifestle uyumlu", sonuc.get("dosya") == 7,
       str(sonuc.get("dosya")))
    ok("hata sayaci eksik+ikili dosyalari sayiyor", sonuc.get("hata", 0) >= 2,
       str(sonuc.get("hata")))
    ok("sure_sn olculdu", isinstance(sonuc.get("sure_sn"), float)
       and sonuc["sure_sn"] >= 0, str(sonuc.get("sure_sn")))
    bolumler = sonuc.get("bolumler") or {}
    ok("bolum sayaclari dolu",
       all(b in bolumler for b in ("hava_durumu", "ekonomi", "acil_durum", "diger")),
       str(bolumler))
    ok("ilerleme geri cagrilmasi calisti", len(ilerlemeler) >= 7,
       str(len(ilerlemeler)))
    ok("veritabani dosyasi olusturuldu", os.path.isfile(corpus.DB_YOLU),
       corpus.DB_YOLU)
    bilgi("indeks", "belge=%d dosya=%d hata=%d sure=%.3fs"
          % (sonuc.get("belge", 0), sonuc.get("dosya", 0), sonuc.get("hata", 0),
             sonuc.get("sure_sn", 0.0)))

    return {"tr": tr_yol, "en": en_yol, "csv": csv_yol, "gz": gz_yol,
            "notlar": notlar_yol, "ikili": ikili_yol, "eksik": eksik_yol,
            "manifest": manifest_yolu, "manifest_icerik": manifest}


# ---------------------------------------------------------------------
# 3) Arama
# ---------------------------------------------------------------------
def test_arama(dosyalar):
    baslik("3) Arama")
    ok("bos sorgu hata vermiyor", isinstance(corpus.ara(""), list))
    ok("bos sorgu son donen belgeleri veriyor",
       len(corpus.ara("   ")) > 0, str(len(corpus.ara("   "))))
    son = corpus.ara("")
    ok("bos sorgu en yeni belgeyi one cikariyor",
       bool(son) and son[0]["yol"] == dosyalar["notlar"],
       son[0]["yol"] if son else "sonuc yok")

    r = corpus.ara("hava durumu")
    ok("turkce arama turkce belgeyi buluyor", _yol_bul(r, dosyalar["tr"]),
       str(len(r)))
    ok("turkce arama sonuclari dogru anahtarlari iceriyor",
       bool(r) and set(["baslik", "bolum", "url", "yol", "alinti", "alaka",
                        "tarih"]) <= set(r[0].keys()),
       str(sorted(r[0].keys())) if r else "sonuc yok")
    ok("turkce arama alinti dolu", bool(r) and r[0]["alinti"].strip() != "",
       r[0]["alinti"] if r else "")
    ok("turkce arama bolum dogru", bool(r) and r[0]["bolum"] == "hava_durumu",
       r[0]["bolum"] if r else "")

    r2 = corpus.ara("HAVA DURUMU")
    ok("buyuk harf varyanti ayni sonucu veriyor", _yol_bul(r2, dosyalar["tr"]),
       str(len(r2)))
    r3 = corpus.ara("sıcaklık")
    ok("diakritikli turkce sorgu katlanmis metni buluyor",
       _yol_bul(r3, dosyalar["tr"]), str(len(r3)))
    r4 = corpus.ara("sicaklik")
    ok("ascii turkce sorgu diakritikli metni buluyor",
       _yol_bul(r4, dosyalar["tr"]), str(len(r4)))

    r5 = corpus.ara("weather forecast")
    ok("ingilizce arama calisiyor", _yol_bul(r5, dosyalar["en"]), str(len(r5)))
    r6 = corpus.ara("Ankara")
    ok("csv icerigi indekslendi ve bulundu", _yol_bul(r6, dosyalar["csv"]),
       str(len(r6)))
    r7 = corpus.ara("tahliye")
    ok("gzip dosya icerigi indekslendi ve bulundu",
       _yol_bul(r7, dosyalar["gz"]), str(len(r7)))
    r8 = corpus.ara("notlarbelgesi")
    ok("bilinmeyen bolum 'diger' olur",
       _yol_bul(r8, dosyalar["notlar"])
       and any(x["bolum"] == "diger" for x in r8), str(len(r8)))

    ok("ikili dosya indekslenmedi", not _yol_bul(corpus.ara("binarytoken"),
                                                  dosyalar["ikili"]))
    ok("ikili dosya hicbir sorguda cikmiyor", len(corpus.ara("binarytoken")) == 0,
       str(len(corpus.ara("binarytoken"))))
    ok("eksik dosya indekslenmedi", not _yol_bul(corpus.ara("olmayan"),
                                                  dosyalar["eksik"]))

    # "hava" kelimesi "weather" es anlamlisini da getirir; bu yuzden yanlis
    # bolum filtresi denemesinde genislemeyen bir kelime kullanilir.
    r9 = corpus.ara("durumu", bolum="ekonomi")
    ok("bolum filtresi yalnis bolumu getiriyor", len(r9) == 0, str(len(r9)))
    r10 = corpus.ara("hava durumu", bolum="hava_durumu")
    ok("dogru bolum filtresi sonuc getiriyor",
       _yol_bul(r10, dosyalar["tr"]), str(len(r10)))

    # Turkce <-> Ingilizce es anlamli genisletme
    r11 = corpus.ara("hava", bolum="ekonomi")
    ok("turkce kelime ingilizce es anlamlisini buluyor",
       _yol_bul(r11, dosyalar["en"]), str(len(r11)))
    r12 = corpus.ara("earthquake")
    ok("ingilizce kelime turkce es anlamlisini buluyor",
       _yol_bul(r12, dosyalar["gz"]), str(len(r12)))

    ok("limit ust sinirla kirpiliyor", len(corpus.ara("hava", limit=999)) <= 50,
       str(len(corpus.ara("hava", limit=999))))
    ok("limit alt sinirla kirpiliyor", len(corpus.ara("hava", limit=0)) >= 1,
       str(len(corpus.ara("hava", limit=0))))
    ok("gecersiz limit hatasi vermiyor",
       isinstance(corpus.ara("hava", limit="abc"), list))


# ---------------------------------------------------------------------
# 4) Durum ve bolum listesi
# ---------------------------------------------------------------------
def test_durum():
    baslik("4) durum() ve bolum_listesi()")
    d = corpus.durum()
    ok("durum() sozluk donuyor", isinstance(d, dict), str(type(d)))
    ok("durum() belge sayisi dogru", d.get("belge", 0) > 0, str(d.get("belge")))
    ok("durum() kaynak sayisi dogru", d.get("kaynak", 0) >= 4,
       str(d.get("kaynak")))
    ok("durum() metin bayt sayisi dolu", d.get("bayt", 0) > 0,
       str(d.get("bayt")))
    ok("durum() bolum sayaclari dolu", bool(d.get("bolumler")),
       str(d.get("bolumler")))
    ok("durum() manifest bayragi dogru", d.get("manifest") is True,
       str(d.get("manifest")))
    ok("durum() db yolu dogru", d.get("db") == corpus.DB_YOLU, str(d.get("db")))
    ok("durum() veri klasoru yolu dogru",
       d.get("veri_klasoru") == corpus.VERI_KLASORU, str(d.get("veri_klasoru")))
    ok("durum() disk bayt olculuyor", d.get("disk_bayt", 0) > 0,
       str(d.get("disk_bayt")))
    ok("durum() son indeks zamani dolu", bool(d.get("son_indeks")),
       str(d.get("son_indeks")))

    liste = corpus.bolum_listesi()
    ok("bolum_listesi() liste donuyor", isinstance(liste, list)
       and len(liste) > 0, str(len(liste)))
    ok("bolum_listesi() anahtarlar dogru",
       all(set(["bolum", "ad"]) <= set(x.keys()) for x in liste))
    ok("bolum_listesi() hava_durumu iceriyor",
       any(x["bolum"] == "hava_durumu" for x in liste), str(liste))
    bilgi("durum", "belge=%d kaynak=%d bayt=%d disk=%d"
          % (d.get("belge", 0), d.get("kaynak", 0), d.get("bayt", 0),
             d.get("disk_bayt", 0)))


# ---------------------------------------------------------------------
# 5) Hata durumlari
# ---------------------------------------------------------------------
def test_hatalar(gecici, dosyalar):
    baslik("5) Hata durumlari")
    manifest_yolu = dosyalar["manifest"]

    # Bozuk manifest
    with open(manifest_yolu, "w", encoding="utf-8") as fh:
        fh.write("{ bu bir bozuk json")
    try:
        sonuc = corpus.indeksle()
        ok("bozuk manifest cokmez", isinstance(sonuc, dict), str(type(sonuc)))
        ok("bozuk manifest sifir sayac doner", sonuc.get("belge") == 0,
           str(sonuc.get("belge")))
    except Exception as exc:
        ok("bozuk manifest cokmez", False, str(exc))

    # Manifest yok (gecerli icerik daha once saklandi)
    os.remove(manifest_yolu)
    try:
        sonuc = corpus.indeksle()
        ok("manifest yoksa indeksleme cokmez", isinstance(sonuc, dict))
        ok("manifest yoksa sifir sayac doner",
           sonuc.get("belge") == 0 and sonuc.get("dosya") == 0,
           str(sonuc))
        ok("manifest yoksa arama bos doner", len(corpus.ara("hava durumu")) == 0,
           str(len(corpus.ara("hava durumu"))))
    except Exception as exc:
        ok("manifest yoksa indeksleme cokmez", False, str(exc))

    # Bozuk manifest + eksik manifest sonrasi toparlanma
    with open(manifest_yolu, "w", encoding="utf-8") as fh:
        fh.write("{ bu bir bozuk json")
    sonuc = corpus.indeksle()
    ok("bozuk manifest sonrasi da sifir", sonuc.get("belge") == 0,
       str(sonuc.get("belge")))

    # Geri yukle: gecerli manifest ile yeniden indeksle
    with open(manifest_yolu, "w", encoding="utf-8") as fh:
        json.dump(dosyalar["manifest_icerik"], fh, ensure_ascii=False,
                  indent=2)
    sonuc = corpus.indeksle()
    ok("gecerli manifestla yeniden indeksleniyor", sonuc.get("belge", 0) > 0,
       str(sonuc.get("belge")))
    ok("yeniden indekslemeden sonra arama calisiyor",
       _yol_bul(corpus.ara("hava durumu"), dosyalar["tr"]))


def main():
    print("Jarvis offline arama motoru testi")
    print("Kok dizin: " + ROOT)
    gecici = tempfile.mkdtemp(prefix="jarvis_corpus_test_")
    yedekler = (corpus.VERI_KLASORU, corpus.MANIFEST_YOLU, corpus.DB_YOLU)
    try:
        test_api()
        dosyalar = test_indeksleme(gecici)
        test_arama(dosyalar)
        test_durum()
        test_hatalar(gecici, dosyalar)
    finally:
        (corpus.VERI_KLASORU, corpus.MANIFEST_YOLU,
         corpus.DB_YOLU) = yedekler
        shutil.rmtree(gecici, ignore_errors=True)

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
