# -*- coding: utf-8 -*-
r"""Yerel veri deposundaki gereksiz dosyalari bulur ve (onayla) siler.

Kullanim:
  python tools/prune-datasets.py            # sadece onizleme (guvenli)
  python tools/prune-datasets.py --onay     # onaylandi, siler

Kural: yalnizca data/datasets altindaki, gecerli katalogda (tools/datasets.json)
artik referans verilmeyen dosyalar silinir. Yeni katalogda olmayan kaynaklar
(ornegin 28 GB'lik OpenStreetMap dump'lari ve tam Wikipedia dump'lari)
otomatik olarak isaretlenir.

Gereksiz dosyalar once COP KUTUSUNA (geri alinabilir) tasinir; onay
verilmezse hicbir sey silinmez.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERI_KOK = os.path.join(KOK, "data", "datasets")
KATALOG = os.path.join(KOK, "tools", "datasets.json")
MANIFEST = os.path.join(VERI_KOK, "manifest.json")
COP_KUTUSU = os.path.join(KOK, "data", "cop-kutusu")

GB = 1024.0 * 1024.0 * 1024.0
MB = 1024.0 * 1024.0


def katalog_yukle() -> list:
    try:
        with open(KATALOG, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
        kaynaklar = veri.get("kaynaklar") or []
        return kaynaklar if isinstance(kaynaklar, list) else []
    except Exception:
        return []


def tutulan_dosyalar() -> set:
    """Katalogda (tools/datasets.json) geçen kaynak ve dosya adlari.

    Tek kaynak katalogdur; manifest indirme durumunu tutar, bu yuzden
    budama kararinda referans olarak kullanilmaz.
    """
    tutulan = set()
    for kaynak in katalog_yukle():
        k_id = str(kaynak.get("id") or "")
        if k_id:
            tutulan.add(k_id)
        for d in (kaynak.get("dosyalar") or []):
            ad = str(d.get("dosya") or "")
            if ad:
                tutulan.add(ad)
        # "sabit" tipindeki kaynaklarda dosya adi kaynagin kendisindedir.
        sabit_ad = str(kaynak.get("dosya") or "")
        if sabit_ad:
            tutulan.add(sabit_ad)
        # "api" tipindeki kaynaklarda dosya adlari kayitlardan uretilir.
        for k in (kaynak.get("kayitlar") or []):
            ad = str(k.get("ad") or "")
            if ad:
                tutulan.add(ad + ".json")
    return tutulan


def db_temizle(yollar: list) -> int:
    """Silinen dosyalarin kayitlarini manifest DB'den siler."""
    silinen = 0
    try:
        import sqlite3
        db = os.path.join(KOK, "data", "dataset-manifest.db")
        if not os.path.isfile(db):
            return 0
        con = sqlite3.connect(db, timeout=30)
        for yol in yollar:
            ad = os.path.basename(yol)
            cur = con.execute("DELETE FROM dosyalar WHERE yol = ? OR dosya = ?",
                              (yol, ad))
            silinen += cur.rowcount or 0
        con.commit()
        con.close()
    except Exception:
        pass
    return silinen


def tara() -> list:
    """Silinecek dosyalari bulur: [(yol, bayt, sebep)]"""
    tutulan = tutulan_dosyalar()
    silinecek = []
    if not os.path.isdir(VERI_KOK):
        return silinecek
    for kok, _dirler, dosyalar in os.walk(VERI_KOK):
        for ad in dosyalar:
            yol = os.path.join(kok, ad)
            if ad == "manifest.json":
                continue
            if ad.endswith(".part"):
                silinecek.append((yol, os.path.getsize(yol), "yarim indirme (.part)"))
                continue
            if ad in tutulan:
                continue
            # Yol yapisi: <bolum>/<kaynak_id>/<dosya>
            parca = os.path.relpath(yol, VERI_KOK).split(os.sep)
            kaynak_id = parca[1] if len(parca) > 2 else ""
            if kaynak_id and kaynak_id not in tutulan:
                silinecek.append((yol, os.path.getsize(yol),
                                  "katalogdan cikarilan kaynak: " + kaynak_id))
            elif ad not in tutulan:
                silinecek.append((yol, os.path.getsize(yol),
                                  "katalogda referans yok: " + ad))
    return silinecek


def main() -> int:
    ay = argparse.ArgumentParser(description="Gereksiz veri dosyalarini bul (ve onayla sil)")
    ay.add_argument("--onay", action="store_true",
                    help="Gercekten tasima/silme islemini uygula")
    ay.add_argument("--temizle", action="store_true",
                    help="Cop kutusundaki eski kopyalari kalici olarak sil")
    args = ay.parse_args()

    print("Yerel veri deposu budama araci")
    print("Veri klasoru: " + VERI_KOK)
    print("")

    if args.temizle:
        if not os.path.isdir(COP_KUTUSU):
            print("Cop kutusu yok.")
            return 0
        toplam = 0
        for kok, _d, dosyalar in os.walk(COP_KUTUSU):
            for ad in dosyalar:
                yol = os.path.join(kok, ad)
                try:
                    os.remove(yol)
                    toplam += 1
                except OSError:
                    pass
        print("Cop kutusundan " + str(toplam) + " dosya kalici olarak silindi.")
        return 0

    silinecek = tara()
    if not silinecek:
        print("Gereksiz dosya bulunamadi - depo temiz.")
        return 0

    toplam = sum(x[1] for x in silinecek)
    print("Gereksiz dosya sayisi: " + str(len(silinecek)))
    print("Toplam boyut: " + str(round(toplam / GB, 2)) + " GB")
    print("")
    for yol, bayt, sebep in sorted(silinecek, key=lambda x: -x[1])[:40]:
        print("  " + str(round(bayt / MB, 1)).rjust(9) + " MB  "
              + os.path.relpath(yol, VERI_KOK) + "  (" + sebep + ")")
    if len(silinecek) > 40:
        print("  ... ve " + str(len(silinecek) - 40) + " dosya daha")
    print("")

    if not args.onay:
        print("ONIZLEME. Silmek icin: python tools/prune-datasets.py --onay")
        return 0

    os.makedirs(COP_KUTUSU, exist_ok=True)
    etiket = time.strftime("%Y%m%d-%H%M%S")
    tasinan = 0
    for yol, bayt, _sebep in silinecek:
        try:
            hedef = os.path.join(COP_KUTUSU, etiket,
                                 os.path.relpath(yol, VERI_KOK))
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.move(yol, hedef)
            tasinan += 1
        except Exception as exc:
            print("  tasinamadi: " + yol + " (" + str(exc)[:60] + ")")
    print("Cop kutusuna tasindi: " + str(tasinan) + " dosya ("
          + str(round(toplam / GB, 2)) + " GB) -> " + COP_KUTUSU + "/" + etiket)
    print("Kalici silmek icin: python tools/prune-datasets.py --temizle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
