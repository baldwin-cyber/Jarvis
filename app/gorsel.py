# -*- coding: utf-8 -*-
"""Gorsel gorme: modelin resimleri, ekrani ve sayfalari gormesi.

OZELLIKLER
  1) gorsel_acikla()   : dosya / URL / base64 -> Gemini ile aciklama (Turkce)
  2) ekran_acikla()    : anlik ekran goruntusunu analiz eder
  3) yerel_acikla()    : yerel model ile gorsel (mmproj varsa, cevrimdisi)
  4) gorunum()        : otomatik secici (once Gemini, sonra yerel)
  5) gorsel_durum()   : hangi gorsel yollari aktif
  6) kisalt()         : boyut/format normalizasyonu (buyuk resimler kucultulur)

Tasarim: gorsel analizi Gemini tarafinda yapilir (hizli, ucuz, 10 anahtar).
Yerel gorsel ancak mmproj kuruluysa kullanilir (cagirmada, cevrimdisi).
"""
from __future__ import annotations

import base64
import io
import json
import mimetypes
import os
import time
import urllib.request
from typing import Any, Dict, Optional, Tuple

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VARSAYILAN_SORU = ("Bu gorselde ne goruyorsun? Ayrintili ama ozet bir sekilde "
                   "Turkce anlat. Metin varsa yaz.")

try:
    from PIL import Image
except Exception:
    Image = None


def _mime_tur(kaynak: str) -> str:
    tur, _ = mimetypes.guess_type(kaynak)
    if tur and tur.startswith("image/"):
        return tur
    return "image/jpeg"


def kisalt(veri: bytes, en_boy: int = 1600, kalite: int = 82) -> Tuple[bytes, str]:
    """Resmi JPEG'e cevirir ve gerekiyorsa kucultur."""
    if Image is None:
        return veri, "image/jpeg"
    try:
        resim = Image.open(io.BytesIO(veri))
        if resim.mode not in ("RGB", "L"):
            resim = resim.convert("RGB")
        if max(resim.size) > en_boy:
            oran = en_boy / float(max(resim.size))
            resim = resim.resize((int(resim.width * oran), int(resim.height * oran)))
        tampon = io.BytesIO()
        resim.save(tampon, format="JPEG", quality=kalite)
        return tampon.getvalue(), "image/jpeg"
    except Exception:
        return veri, "image/jpeg"


def _dosya_verisi(yol: str) -> bytes:
    with open(yol, "rb") as fh:
        return fh.read()


def _url_verisi(url: str, timeout: int = 25) -> bytes:
    istek = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.14"})
    with urllib.request.urlopen(istek, timeout=timeout) as cev:
        return cev.read()


def kaynak_verisi(kaynak: str) -> Tuple[bytes, str]:
    """kaynak: dosya yolu | http adresi | base64 veri. (bayt, mime) doner."""
    if kaynak.startswith("data:"):
        parca = kaynak.split(",", 1)
        veri = base64.b64decode(parca[1]) if len(parca) > 1 else b""
        mime = kaynak[5:].split(";")[0] or "image/jpeg"
        return veri, mime
    if kaynak.startswith("http://") or kaynak.startswith("https://"):
        return _url_verisi(kaynak), _mime_tur(kaynak)
    if os.path.exists(kaynak):
        return _dosya_verisi(kaynak), _mime_tur(kaynak)
    # Dogrudan base64 kabul et
    try:
        return base64.b64decode(kaynak, validate=False), "image/jpeg"
    except Exception:
        return b"", "image/jpeg"


def gorsel_acikla(kaynak: str, soru: str = VARSAYILAN_SORU) -> Dict[str, Any]:
    """Gemini ile gorseli anlatir."""
    veri, mime = kaynak_verisi(kaynak)
    if not veri:
        return {"ok": False, "not": "gorsel okunamadi"}
    veri, mime = kisalt(veri)
    kod = base64.b64encode(veri).decode("ascii")
    try:
        import gemini
        mesajlar = [{"role": "user", "parts": [
            {"text": soru},
            {"inline_data": {"mime_type": mime, "data": kod}}]}]
        sonuc = gemini.CLIENT.generate(mesajlar, temperature=0.2,
                                       max_output_tokens=900)
        metin = (sonuc or {}).get("text", "")
        if not metin:
            return {"ok": False, "not": "bos cevap"}
        return {"ok": True, "metin": metin, "kaynak": "gemini",
                "model": (sonuc or {}).get("model", ""),
                "bayt": len(veri)}
    except Exception as exc:
        return {"ok": False, "not": "gemini hatasi: " + str(exc)}


# =====================================================================
# EKRAN + YEREL GORSEL
# =====================================================================
GORSEL_KLASORU = os.path.join(KOK, "data", "gorseller")
LLM_ADRES = "http://127.0.0.1:8080"


def ekran_acikla(soru: str = VARSAYILAN_SORU) -> Dict[str, Any]:
    """Anlik ekran goruntusunu analiz eder."""
    try:
        from PIL import ImageGrab
        os.makedirs(GORSEL_KLASORU, exist_ok=True)
        resim = ImageGrab.grab(all_screens=True)
        yol = os.path.join(GORSEL_KLASORU, "ekran-" + str(int(time.time())) + ".jpg")
        resim.save(yol, format="JPEG", quality=72)
    except Exception as exc:
        return {"ok": False, "not": "ekran alinamadi: " + str(exc)}
    sonuc = gorsel_acikla(yol, soru)
    sonuc["yol"] = yol
    sonuc["genislik"] = resim.width
    sonuc["yukseklik"] = resim.height
    return sonuc


def _mmproj_durumu() -> str:
    """Yerel modelde gorsel projeksiyon yuklu mu."""
    try:
        with urllib.request.urlopen(LLM_ADRES + "/props", timeout=6) as cev:
            props = json.loads(cev.read().decode("utf-8", "replace"))
    except Exception:
        return ""
    for anahtar in ("clip_model_path", "mmproj", "mmproj_path",
                    "clip_model", "vision_model_path"):
        deger = props.get(anahtar)
        if deger:
            return str(deger)
    return ""


def yerel_acikla(kaynak: str, soru: str = VARSAYILAN_SORU) -> Dict[str, Any]:
    """Yerel model ile gorsel analizi (mmproj yoksa calismaz)."""
    if not _mmproj_durumu():
        return {"ok": False, "not": "yerel model gorsel desteklemiyor "
                                     "(mmproj kurulu degil)"}
    veri, mime = kaynak_verisi(kaynak)
    if not veri:
        return {"ok": False, "not": "gorsel okunamadi"}
    veri, mime = kisalt(veri)
    kod = base64.b64encode(veri).decode("ascii")
    govde = {"model": "local", "temperature": 0.2, "max_tokens": 600,
             "messages": [{"role": "user", "content": [
                 {"type": "text", "text": soru},
                 {"type": "image_url", "image_url": {
                     "url": "data:" + mime + ";base64," + kod}}]}]}
    try:
        istek = urllib.request.Request(
            LLM_ADRES + "/v1/chat/completions",
            data=json.dumps(govde).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(istek, timeout=180) as cev:
            veri = json.loads(cev.read().decode("utf-8", "replace"))
        metin = ((veri.get("choices") or [{}])[0]
                 .get("message", {}).get("content", ""))
        return {"ok": bool(metin), "metin": metin, "kaynak": "yerel"}
    except Exception as exc:
        return {"ok": False, "not": "yerel gorsel hatasi: " + str(exc)}


def gorunum(kaynak: str, soru: str = VARSAYILAN_SORU) -> Dict[str, Any]:
    """Otomatik gorsel analizi: once Gemini, olmezse yerel model."""
    sonuc = gorsel_acikla(kaynak, soru)
    if sonuc.get("ok"):
        return sonuc
    yerel = yerel_acikla(kaynak, soru)
    if yerel.get("ok"):
        yerel["not"] = "Gemini calismadi, yerel model kullanildi"
        return yerel
    return {"ok": False, "not": sonuc.get("not", "") + " | " + yerel.get("not", "")}


def gorsel_durum() -> Dict[str, Any]:
    """Gorsel yeteneklerinin durumu."""
    gemini_tam = 0
    try:
        import gemini
        gemini_tam = gemini.POOL.count()
    except Exception:
        pass
    mmproj = _mmproj_durumu()
    return {"gemini_anahtar": gemini_tam, "gemini_tam": gemini_tam > 0,
            "yerel_mmproj": mmproj, "yerel_tam": bool(mmproj),
            "ekran": True, "ts": int(time.time())}
