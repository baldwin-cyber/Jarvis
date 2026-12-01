#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cevrimdisi (yalnizca yerel model) gidis-donus ceviri testi.

Her dil icin: ornek -> Ingilizce -> ayni dil. Sonuc, ornek metin ile geri
donen metin arasindaki benzerlikle olculur (diakritik katlamali).

Kullanim:
    python tools\test-offline-translate.py
"""
import difflib
import json
import os
import re
import sys
import time
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import translator  # noqa: E402

# 10 dil: Latin, Kiril ve Kana yazi sistemleri
DILLER = {
    "tr": ["Lütfen bu dosyayı oku ve bana ne yaptığını anlat.",
           "Bugün hava çok güzel ve dışarı çıkmak istiyorum.",
           "Sabah kahve içmeden uyanmayı sevmiyorum."],
    "de": ["Bitte lies diese Datei und erkläre mir, was sie macht.",
           "Das Wetter ist heute sehr schön und ich möchte draußen gehen.",
           "Ich mag es nicht, ohne Kaffee aufzuwachen."],
    "fr": ["Lis ce fichier et explique-moi ce qu'il fait.",
           "Il fait très beau aujourd'hui et je voudrais sortir.",
           "Je n'aime pas me réveiller sans café."],
    "es": ["Lee este archivo y explícame qué hace.",
           "Hace muy buen tiempo hoy y me gustaría salir.",
           "No me gusta despertarme sin café."],
    "it": ["Leggi questo file e spiegami cosa fa.",
           "Oggi fa molto bene e vorrei uscire.",
           "Non mi piace svegliarmi senza caffè."],
    "pt": ["Leia este arquivo e explique o que ele faz.",
           "O dia está muito bom e eu gostaria de sair.",
           "Não gosto de acordar sem café."],
    "nl": ["Lees dit bestand en leg uit wat het doet.",
           "Het is vandaag mooi weer en ik wil naar buiten.",
           "Ik word niet graag wakker zonder koffie."],
    "pl": ["Przeczytaj ten plik i wyjaśnij co robi.",
           "Dzisiaj jest bardzo piękna pogoda i chciałbym wyjść.",
           "Nie lubię budzić się bez kawy."],
    "ru": ["Прочитай этот файл и объясни, что он делает.",
           "Сегодня очень хорошая погода, и я хочу выйти на улицу.",
           "Я не люблю просыпаться без кофе."],
    "ja": ["このファイルを読んで、何をしているか説明してください。",
           "今日はとても良い天気ですね、外に出たいです。",
           "コーヒーなしで起きるのは好きではありません。"],
}

CEKIR = ("ja", "zh", "ko", "th")
# Turkce'ye ozgu harfler: esit ses, farkli yazim. Karsilastirmada katlanir.
TR_KATLA = {"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c"}

ESIK = 70.0   # kabul siniri (genel ortalama)


def norm(metin, dil):
    """Karsilastirma icin normalize et: kucuk harf, diakritik katlanir."""
    m = (metin or "").lower().strip()
    if dil == "tr":
        for k, v in TR_KATLA.items():
            m = m.replace(k, v)
    m = unicodedata.normalize("NFD", m)
    m = "".join(c for c in m if not unicodedata.combining(c))
    m = re.sub(r"[^\w\s\u0100-\uFFFF]+", " ", m)
    return re.sub(r"\s+", " ", m).strip()


def benzerlik(a, b, dil):
    """0-100 arasi benzerlik.

    Iki olcu alinir: karakter benzerligi ve icerik kelimeleri kesisimi.
    Puan, ikisinden GUCLU olandir: meşru bir yeniden ifade ("bugun guzel bir
    gun" -> "bugun hava cok guzel") cezalandirilmamali, ama icerik kaybi
    ("kahve icmeden uyanmayi" -> "kahve begenmeyim") yakalanmali.
    """
    na, nb = norm(a, dil), norm(b, dil)
    if not na or not nb:
        return 0.0
    es = difflib.SequenceMatcher(None, na, nb).ratio()
    if dil in CEKIR:
        # CJK'de kelime ayrimi yok; yalnizca karakter benzerligi kullanilir.
        return round(es * 100, 1)
    wa = set(re.findall(r"[\w\u0100-\uFFFF]+", na))
    wb = set(re.findall(r"[\w\u0100-\uFFFF]+", nb))
    kp = len(wa & wb) / float(len(wa)) if wa else 0.0
    return round(max(es, kp) * 100, 1)


def main():
    print("=" * 74)
    print("CEVRIMDISI GIDIS-DONUS CEVIRI TESTI (yalnizca yerel model)")
    print("=" * 74)
    toplam = 0.0
    adet = 0
    basarisiz = 0
    detay = []
    baslangic = time.time()

    for dil, ornekler in DILLER.items():
        dil_skor = []
        for ornek in ornekler:
            ing = translator.cevir(ornek, "en", "local", "kalite")
            if not ing.get("ok") or not ing.get("text"):
                basarisiz += 1
                dil_skor.append(0.0)
                detay.append({"dil": dil, "ornek": ornek,
                               "hata": ing.get("not", "bilinmiyor")})
                continue
            geri = translator.cevir(ing["text"], dil, "local", "kalite")
            if not geri.get("ok") or not geri.get("text"):
                basarisiz += 1
                dil_skor.append(0.0)
                detay.append({"dil": dil, "ornek": ornek,
                               "hata": geri.get("not", "bilinmiyor")})
                continue
            skor = benzerlik(ornek, geri["text"], dil)
            dil_skor.append(skor)
            toplam += skor
            adet += 1
            detay.append({"dil": dil, "ornek": ornek, "ing": ing["text"],
                          "geri": geri["text"], "skor": skor})
        ort = sum(dil_skor) / float(len(dil_skor)) if dil_skor else 0.0
        print("%-4s ortalama: %5.1f   (%s)" % (dil, ort,
              " ".join("%d" % s for s in dil_skor)))

    print("-" * 74)
    ort = toplam / float(adet) if adet else 0.0
    print("GENEL ORTALAMA: %.1f / 100   (basarili: %d, basarisiz: %d, sure: %.0f sn)"
          % (ort, adet, basarisiz, time.time() - baslangic))
    print("KABUL SINIRI: %.0f -> %s" % (ESIK, "GECTI" if ort >= ESIK else "KALDI"))

    kotular = sorted([d for d in detay if d.get("skor") is not None],
                     key=lambda d: d["skor"])[:6]
    if kotular:
        print()
        print("EN DUSUK 6 SONUC:")
        for d in kotular:
            print("  [%s %.1f] %s" % (d["dil"], d["skor"], d["ornek"][:52]))
            print("      EN : %s" % (d.get("ing", "")[:92]).replace("\n", " "))
            print("      GER: %s" % (d.get("geri", "")[:92]).replace("\n", " "))

    rapor = os.path.join(ROOT, "data", "offline-roundtrip.json")
    try:
        with open(rapor, "w", encoding="utf-8") as fh:
            json.dump({"ortalama": ort, "adet": adet, "basarisiz": basarisiz,
                       "esik": ESIK, "detay": detay}, fh, ensure_ascii=False, indent=1)
        print()
        print("Rapor: " + rapor)
    except Exception as exc:
        print("Rapor yazilamadi: " + str(exc)[:60])

    return 0 if (basarisiz == 0 and ort >= ESIK) else 1


if __name__ == "__main__":
    sys.exit(main())
