# -*- coding: utf-8 -*-
"""Geriye donuk uyum dosyasi: asil arac tools/build-index.py

Bu dosya, indeksleme icin kullanilan gecici betigin yerine gecmistir.
Eski yolu ("python tools/_build-index.py") calistirmaya devam eder;
artik kullanilmiyorsa bu dosya calisma agacindan silinebilir.
"""
import os
import runpy

ARAC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build-index.py")

if __name__ == "__main__":
    runpy.run_path(ARAC, run_name="__main__")
