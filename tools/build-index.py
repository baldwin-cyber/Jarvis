# -*- coding: utf-8 -*-
r"""Yerel veri korpusu indeksini komut satirindan kurar.

Kullanim:
  python tools/build-index.py                 # tum bolumler
  python tools/build-index.py --bolum hava_durumu
  python tools/build-index.py --json

Indeks data/corpus.db icinde tutulur; ham veri data/datasets altindadir.
Arsivlerde indeksleme dakikalar surebilir (Wikipedia dokumleri en agir olani).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "app"))

import corpus  # noqa: E402


def main() -> int:
    ay = argparse.ArgumentParser(description="Yerel veri korpusu indeksini kur")
    ay.add_argument("--bolum", default="",
                    help="Yalnizca bu bolum indekslensin (bos ise tum bolumler)")
    ay.add_argument("--json", action="store_true", help="Sonucu JSON olarak yaz")
    args = ay.parse_args()

    baslangic = time.time()
    sayac = [0]

    def ilerleme(mesaj: str) -> None:
        sayac[0] += 1
        if not args.json and sayac[0] % 5 == 0:
            print(mesaj, flush=True)

    print("Indeksleniyor... (buyuk arsivlerde dakikalar surebilir)", flush=True)
    sonuc = corpus.indeksle(args.bolum or None, ilerleme=ilerleme)
    sure = round(time.time() - baslangic, 1)
    if args.json:
        print(json.dumps(sonuc, ensure_ascii=False))
    else:
        durum = corpus.durum()
        print("SONUC:", sonuc)
        print("sure:", sure, "sn")
        print("DURUM: belge=%s bolumler=%s"
              % (durum.get("belge"), durum.get("bolumler")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
