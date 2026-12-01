# -*- coding: utf-8 -*-
"""Alt ajan siniflandiricisini egitir (saf Python, saniyeler).

    python tools\\train-agents.py

Egitilen model:
  Sohbet Muhafizi -> mesaj "sohbet" mi "yazilim gorevi" mi?
  (Karakter n-gram + IDF agirlikli lojistik regresyon)

Veri kaynaklari:
  1) data/agents/seed_dataset.jsonl  (elle etiketlenmis)
  2) data/jarvis.db icindeki GECMIS mesajlar (kural motoru ile yuksek
     guvenle etiketlenip otomatik eklenir - self-training)

Hicbir paket gerekmez (numpy/sklearn yok). Model: data/agents/model.json
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

SEED_DOSYA = os.path.join(ROOT, "data", "agents", "seed_dataset.jsonl")
MODEL_DOSYA = os.path.join(ROOT, "data", "agents", "model.json")

OZELLIK_SAYISI = 4096
NGRAM = (3, 4, 5)
EPOCH = 40
OGRENME = 0.35
AGIRLIK_DECAY = 0.00002


def katla(metin: str) -> str:
    """Aksan katlama (agents.py ile ayni davranis)."""
    try:
        from translator import katla as _k
        return _k(metin)
    except Exception:
        return (metin or "").lower()


def ozellikler(metin: str) -> list:
    """Karakter n-gram -> hash indeksi listesi."""
    temiz = katla(metin)
    sonuc = []
    for n in NGRAM:
        for i in range(max(0, len(temiz) - n + 1)):
            parca = temiz[i:i + n]
            h = int(hashlib.md5(parca.encode("utf-8")).hexdigest()[:8], 16)
            sonuc.append(h % OZELLIK_SAYISI)
    return sonuc


def io_open(yol):
    return open(yol, "r", encoding="utf-8")


def veri_yukle() -> list:
    """Etiketli ornekleri yukler: seed + otomatik etiketlenmis gecmis."""
    ornekler = []
    if os.path.isfile(SEED_DOSYA):
        with io_open(SEED_DOSYA) as fh:
            for satir in fh:
                satir = satir.strip()
                if not satir:
                    continue
                try:
                    d = json.loads(satir)
                except Exception:
                    continue
                metin = (d.get("text") or "").strip()
                etiket = (d.get("label") or "").strip()
                if metin and etiket in ("chat", "task"):
                    ornekler.append({"text": metin, "label": etiket,
                                    "kaynak": "seed", "action": d.get("action", "")})
    print("Seed ornek: %d" % len(ornekler))

    otomatik = gecmisi_etiketle()
    print("Otomatik etiketli gecmis ornek: %d" % len(otomatik))
    ornekler.extend(otomatik)
    return ornekler


def gecmisi_etiketle() -> list:
    """Veritabanindaki kullanici mesajlarini kural motoru ile etiketler."""
    sonuc = []
    try:
        import agents
        from memory import Memory
        db_yol = os.path.join(ROOT, "data", "jarvis.db")
        if not os.path.isfile(db_yol):
            return sonuc
        mem = Memory(db_yol)
        satirlar = mem.recent_messages(session_id=1, limit=300)
    except Exception as exc:
        print("Gecmis okunamadi: %s" % str(exc)[:80])
        return sonuc
    for satir in satirlar:
        if satir.get("role") != "user":
            continue
        metin = (satir.get("content") or "").strip()
        if len(metin) < 12 or len(metin) > 300:
            continue
        try:
            a = agents.analiz_et(metin)
        except Exception:
            continue
        if a["sohbet"]["guven"] >= 0.85:
            sonuc.append({"text": metin, "label": a["sohbet"]["tur"],
                          "kaynak": "gecmis", "action": a["komut"]["eylem"]})
    return sonuc


def sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def egit(ornekler: list) -> dict:
    """Lojistik regresyon (SGD). Doner agirliklar + bias + metrikler."""
    agirliklar = [0.0] * OZELLIK_SAYISI
    bias = 0.0
    veri = []
    for o in ornekler:
        y = 1.0 if o["label"] == "task" else 0.0
        veri.append((ozellikler(o["text"]), y))
    rastgele = random.Random(20261201)
    rastgele.shuffle(veri)
    bol = int(len(veri) * 0.8)
    egitim, dogrulama = veri[:bol], veri[bol:] or veri[:1]

    for _ep in range(EPOCH):
        rastgele.shuffle(egitim)
        for idxler, y in egitim:
            z = bias
            for i in idxler:
                z += agirliklar[i]
            p = sigmoid(z)
            hata = p - y
            lr = OGRENME / (1.0 + _ep * 0.05)
            bias -= lr * hata
            for i in idxler:
                agirliklar[i] -= lr * (hata + AGIRLIK_DECAY * agirliklar[i])

    def dogrula(kume):
        dogru = 0
        yanlis = []
        for idxler, y in kume:
            z = bias + sum(agirliklar[i] for i in idxler)
            p = sigmoid(z)
            tahmin = 1.0 if p >= 0.5 else 0.0
            if tahmin == y:
                dogru += 1
            else:
                yanlis.append((round(p, 2), y))
        oran = dogru / float(len(kume)) if kume else 0.0
        return dogru, len(kume), oran, yanlis

    d1 = dogrula(egitim)
    d2 = dogrula(dogrulama)
    print("Egitim dogrulugu : %d/%d (%.1f%%)" % (d1[0], d1[1], d1[2] * 100))
    print("Test dogrulugu   : %d/%d (%.1f%%)" % (d2[0], d2[1], d2[2] * 100))
    if d2[3]:
        print("Yanlis ornekler  : %s" % str(d2[3][:10]))
    return {"agirliklar": agirliklar, "bias": bias,
            "dogrulama": {"egitim": round(d1[2], 4), "test": round(d2[2], 4),
                          "egitim_sayi": d1[1], "test_sayi": d2[1]}}


def main() -> int:
    baslangic = time.time()
    os.makedirs(os.path.dirname(MODEL_DOSYA), exist_ok=True)
    ornekler = veri_yukle()
    if len(ornekler) < 30:
        print("YETERLI VERI YOK (minimum 30 ornek).")
        return 1
    print("Toplam ornek: %d" % len(ornekler))
    sonuc = egit(ornekler)
    model = {"versiyon": 1, "ozellik_sayisi": OZELLIK_SAYISI,
             "ngram": list(NGRAM), "agirliklar": sonuc["agirliklar"],
             "bias": sonuc["bias"], "etiketler": ["chat", "task"],
             "egitim": {"ornek": len(ornekler), "sure_sn": round(time.time() - baslangic, 2),
                        "dogrulama": sonuc["dogrulama"],
                        "tarih": time.strftime("%d.%m.%Y %H:%M")},
             "not": "Karakter n-gram + lojistik regresyon. tools/train-agents.py ile yeniden egitilir."}
    with open(MODEL_DOSYA, "w", encoding="utf-8") as fh:
        json.dump(model, fh, ensure_ascii=False)
    print("Model yazildi: %s (%.1f KB, %.2f sn)" % (MODEL_DOSYA,
          os.path.getsize(MODEL_DOSYA) / 1024.0, time.time() - baslangic))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())