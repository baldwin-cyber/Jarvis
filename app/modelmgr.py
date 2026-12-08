# -*- coding: utf-8 -*-
r"""Yerel model yoneticisi: modelleri listeler, degistirir, olcer.

Modeller (models klasorunde):
  hiz      : Qwen2.5-1.5B-Instruct Q4_K_M  (940 MB) - en hizli
  dengeli  : Gemma-3-4B-it Q5_K_M         (2,7 GB) - iyi denge
  kalite   : Gemma-3-4B-it Q8_0           (3,9 GB) - en kaliteli, en yavas
  hafif    : Qwen2.5-0.5B-Instruct Q4_K_M (469 MB) - en hafif

Baglam: 8192 token (8K). KV onbellegi q8_0 ile 4B modellerde bellek
tasarrufu saglar.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_KLASORU = os.path.join(KOK, "models")
RUNTIME = os.path.join(KOK, "runtime", "llama-server.exe")
AYAR_YOLU = os.path.join(KOK, "data", "model-ayar.json")
HOST = "127.0.0.1"
PORT = 8080
VARSAYILAN = "hiz"
CTX = int(os.environ.get("JARVIS_CTX", "16384"))

# Model listesi donanim.py katalogundan turetilir (TEK KAYNAK).
# Boylece yeni model eklenince hem katalogda hem model yoneticisinde gorunur.
try:
    import donanim
except Exception:
    donanim = None


def _oto_ctx() -> int:
    """Cihaza gore otomatik baglam penceresi (3K - 16K)."""
    if donanim is None:
        return CTX
    try:
        return int(donanim.baglam_onerisi())
    except Exception:
        return CTX


def _katalog_modeller() -> List[Dict[str, Any]]:
    if donanim is None:
        return []
    liste = []
    for k in donanim.KATALOG:
        liste.append({
            "id": str(k.get("mg") or k["id"]),
            "ad": str(k.get("ad", "")) + " " + str(k.get("quant", "")),
            "dosya": str(k["dosya"]),
            "not": str(k.get("not", "")),
            "katalog_id": str(k["id"]),
            "quant": str(k.get("quant", "")),
            "b": float(k.get("b", 0)),
            "boyut_mb": int(k.get("boyut_mb", 0)),
            "min_ram": int(k.get("min_ram", 4)),
            "mmproj": str(k.get("mmproj") or ""),
            "ctx": _oto_ctx(),
        })
    return liste


MODELLER: List[Dict[str, Any]] = _katalog_modeller()

def _ayar_yaz(aktif: str, ctx: int = CTX) -> None:
    try:
        os.makedirs(os.path.dirname(AYAR_YOLU), exist_ok=True)
        with open(AYAR_YOLU, "w", encoding="utf-8") as fh:
            json.dump({"aktif": aktif, "ctx": ctx}, fh, ensure_ascii=False)
    except Exception:
        pass


def ayar_oku() -> Dict[str, Any]:
    try:
        with open(AYAR_YOLU, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
        if isinstance(veri, dict):
            return veri
    except Exception:
        pass
    return {"aktif": VARSAYILAN, "ctx": CTX}


def model_bul(model_id: str) -> Optional[Dict[str, Any]]:
    for m in MODELLER:
        if m["id"] == str(model_id or "").strip().lower():
            return m
    return None


def listele() -> List[Dict[str, Any]]:
    """Modelleri + mevcut durumlarini dondurur."""
    ayar = ayar_oku()
    cikti = []
    for m in MODELLER:
        yol = os.path.join(MODEL_KLASORU, m["dosya"])
        var = os.path.isfile(yol)
        boyut = os.path.getsize(yol) if var else 0
        cikti.append({
            "id": m["id"], "ad": m["ad"], "not": m["not"],
            "dosya": m["dosya"], "mevcut": var,
            "mb": int(boyut / (1024 * 1024)) if var else 0,
            "aktif": m["id"] == str(ayar.get("aktif") or VARSAYILAN),
            "ctx": _oto_ctx(),
            "mmproj": m.get("mmproj", ""),
        })
    return cikti


def aktif_model_yolu() -> str:
    """Yuklenen modelin tam yolunu dondurur (llama-server'dan okur)."""
    try:
        istek = urllib.request.Request("http://" + HOST + ":" + str(PORT)
                                       + "/v1/models", headers={"User-Agent": "Jarvis"})
        with urllib.request.urlopen(istek, timeout=6) as cev:
            veri = json.loads(cev.read().decode("utf-8", "replace"))
            return str((veri.get("data") or [{}])[0].get("id") or "")
    except Exception:
        return ""


def sunucu_ayakta() -> bool:
    try:
        istek = urllib.request.Request("http://" + HOST + ":" + str(PORT)
                                       + "/v1/models", headers={"User-Agent": "Jarvis"})
        with urllib.request.urlopen(istek, timeout=4) as cev:
            return cev.status == 200
    except Exception:
        return False


def _sunucu_baslat(model_yol: str, ctx: int = CTX, mmproj: str = "") -> bool:
    """llama-server'i verilen modelle baslatir.

    Bellek: "--load-mode mmap+mlock" modeli tamamen RAM'e kilitler; boylece
    isletim sistemi sayfa bosaltip modeli diske yazmaz. Paging olmadigi icin
    ilk token belirgin hizlanir.

    Is parcaciklari: bu makine 2 cekirdek / 4 thread. -t (uretim) ve -tb
    (toplu islem) 4'er; 2 cekirdek icin 4 thread zaten ust sinirdir.
    """
    if not os.path.isfile(RUNTIME) or not os.path.isfile(model_yol):
        return False
    args = [RUNTIME, "-m", model_yol, "-t", "4", "-tb", "4", "-c", str(ctx),
            "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
            "--load-mode", "mmap+mlock",
            "--parallel", "1", "--host", HOST, "--port", str(PORT),
            "--flash-attn", "auto", "--cont-batching"]
    # Yerel gorsel gorme: mmproj varsa modele baglanir
    if mmproj:
        projeksiyon = os.path.join(MODEL_KLASORU, mmproj)
        if os.path.isfile(projeksiyon):
            args += ["--mmproj", projeksiyon]
    log_klasor = os.path.join(KOK, "logs")
    try:
        os.makedirs(log_klasor, exist_ok=True)
        out = open(os.path.join(log_klasor, "llama-server.log"), "a", encoding="utf-8")
        err = open(os.path.join(log_klasor, "llama-server.err.log"), "a", encoding="utf-8")
        subprocess.Popen(args, cwd=KOK, stdout=out, stderr=err,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return False
    for _ in range(90):
        time.sleep(2)
        if sunucu_ayakta():
            return True
    return False


def degistir(model_id: str) -> Dict[str, Any]:
    """Aktif modeli degistirir ve llama-server'i yeniden baslatir."""
    m = model_bul(model_id)
    if not m:
        return {"ok": False, "not": "Bilinmeyen model: " + str(model_id)}
    yol = os.path.join(MODEL_KLASORU, m["dosya"])
    if not os.path.isfile(yol):
        return {"ok": False, "not": "Model dosyasi yok: " + m["dosya"]}
    try:
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"],
                       capture_output=True, timeout=30)
    except Exception:
        pass
    time.sleep(2)
    ctx = _oto_ctx()
    if not _sunucu_baslat(yol, ctx, str(m.get("mmproj") or "")):
        return {"ok": False, "not": "llama-server baslatilamadi."}
    _ayar_yaz(m["id"], ctx)
    return {"ok": True, "aktif": m["id"], "ad": m["ad"],
            "yol": yol, "ctx": ctx}


def aktif_bilgi() -> Dict[str, Any]:
    """Yuklenen model + ayar durumu."""
    yol = aktif_model_yolu()
    ayar = ayar_oku()
    ad = ""
    for m in MODELLER:
        if yol and m["dosya"] in yol:
            ad = m["ad"]
    return {
        "aktif_id": str(ayar.get("aktif") or VARSAYILAN),
        "aktif_ad": ad or os.path.basename(yol) if yol else "",
        "yol": yol,
        "ctx": int(ayar.get("ctx") or CTX),
        "ayakta": sunucu_ayakta(),
    }
