# -*- coding: utf-8 -*-
"""Donanim taramasi, model katalogu ve otomatik model indirme (v1.14.0).

OZELLIKLER
  1) cpu_bilgi()      : cekirdek, fiziksel/mantik, frekans, kullanim
  2) ram_bilgi()      : toplam / bos / kullanilan RAM
  3) gpu_bilgi()      : NVIDIA (nvidia-smi) + WMI genel GPU, VRAM
  4) donanim_tara()   : hepsini birlestiren donanim raporu
  5) model_katalog()  : indirilebilir model listesi (1.5B - 4B, Q4/Q5/Q8 + mmproj)
  6) model_indir()    : akisli indirme, ilerleme, devam ettirme (Range)
  7) model_onerisi()  : donanime gore model secimi
  8) baglam_onerisi() : 16K / 8K / 4K (RAM ve VRAM'e gore)
  9) ilk_acilis()     : ilk kurulum akisi (tarama -> oneri -> indirme -> baslat)
 10) model_durumu()   : diskte hangi modeller var, aktif model

Tasarim: hicbir ag istegi kullanici onayi olmadan yapilmaz; indirme
sadece "model_indir" cagrisi ile baslar ve her adimda ilerleme bildirilir.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

try:
    import psutil
except Exception:
    psutil = None

try:
    import requests
except Exception:
    requests = None

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_KLASORU = os.path.join(KOK, "models")
AYAR_DOSYASI = os.path.join(KOK, "data", "model-ayar.json")
HF = "https://huggingface.co"

# Baglam penceresi merdiveni (RAM + islemciye gore otomatik secim)
BAGLAM_MERDIVENI = [3072, 4096, 6144, 8192, 10240, 12288, 14336, 16384]

# --- MODEL KATALOGU -------------------------------------------------
# id: benzersiz kod, dosya: GGUF adi, url: indirme adresi,
# mmproj: gorsel projeksiyon dosyasi (yoksa None)
KATALOG: List[Dict[str, Any]] = [
    {"id": "qwen-0.5b-q4", "ad": "Qwen2.5 0.5B", "quant": "Q4_K_M", "b": 0.5,
     "dosya": "qwen2.5-0.5b-instruct-q4_k_m.gguf",
     "url": HF + "/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf",
     "boyut_mb": 469, "kalite": "en hafif", "gorsel": False, "mmproj": None,
     "min_ram": 2, "mg": "hafif", "not": "En hizli; pil modu icin."},
    {"id": "gemma-1b-q4", "ad": "Gemma-3 1B", "quant": "Q4_K_M", "b": 1.0,
     "dosya": "gemma-3-1b-it-Q4_K_M.gguf",
     "url": HF + "/ggml-org/gemma-3-1b-it-GGUF/resolve/main/gemma-3-1b-it-Q4_K_M.gguf",
     "boyut_mb": 769, "kalite": "hafif", "gorsel": False, "mmproj": None,
     "min_ram": 3, "mg": "gemma1-q4", "not": "Kucuk ve hizli; 4B modellerden ucuz."},
    {"id": "gemma-1b-q5", "ad": "Gemma-3 1B", "quant": "Q5_K_M", "b": 1.0,
     "dosya": "gemma-3-1b-it-Q5_K_M.gguf",
     "url": HF + "/unsloth/gemma-3-1b-it-GGUF/resolve/main/gemma-3-1b-it-Q5_K_M.gguf",
     "boyut_mb": 934, "kalite": "hafif+", "gorsel": False, "mmproj": None,
     "min_ram": 3, "mg": "gemma1-q5", "not": "Q4'ten kaliteli, hala hafif."},
    {"id": "qwen-1.5b-q4", "ad": "Qwen2.5 1.5B", "quant": "Q4_K_M", "b": 1.5,
     "dosya": "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
     "url": HF + "/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
     "boyut_mb": 1067, "kalite": "hizli", "gorsel": False, "mmproj": None,
     "min_ram": 4, "mg": "hiz", "not": "Varsayilan; olculen 3,49 tok/sn."},
    {"id": "qwen-1.5b-q5", "ad": "Qwen2.5 1.5B", "quant": "Q5_K_M", "b": 1.5,
     "dosya": "Qwen2.5-1.5B-Instruct-Q5_K_M.gguf",
     "url": HF + "/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q5_k_m.gguf",
     "boyut_mb": 1226, "kalite": "hizli+", "gorsel": False, "mmproj": None,
     "min_ram": 4, "mg": "hiz-q5", "not": "Q4'ten kaliteli; olculen 1,96 tok/sn."},
    {"id": "qwen-1.5b-q8", "ad": "Qwen2.5 1.5B", "quant": "Q8_0", "b": 1.5,
     "dosya": "Qwen2.5-1.5B-Instruct-Q8_0.gguf",
     "url": HF + "/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q8_0.gguf",
     "boyut_mb": 1807, "kalite": "yogun", "gorsel": False, "mmproj": None,
     "min_ram": 5, "mg": "hiz-q8", "not": "En kaliteli 1.5B; en yavas."},
    {"id": "qwen-3b-q4", "ad": "Qwen2.5 3B", "quant": "Q4_K_M", "b": 3.0,
     "dosya": "Qwen2.5-3b-instruct-q4_k_m.gguf",
     "url": HF + "/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf",
     "boyut_mb": 2007, "kalite": "iyi", "gorsel": False, "mmproj": None,
     "min_ram": 6, "mg": "orta", "not": "1.5B'den belirgin daha zeki."},
    {"id": "qwen-3b-q5", "ad": "Qwen2.5 3B", "quant": "Q5_K_M", "b": 3.0,
     "dosya": "Qwen2.5-3b-instruct-q5_k_m.gguf",
     "url": HF + "/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q5_k_m.gguf",
     "boyut_mb": 2326, "kalite": "iyi+", "gorsel": False, "mmproj": None,
     "min_ram": 7, "mg": "orta-q5", "not": "3B kalite; biraz yavas."},
    {"id": "gemma-4b-q4", "ad": "Gemma-3 4B", "quant": "Q4_K_M", "b": 4.0,
     "dosya": "gemma-3-4b-it-Q4_K_M.gguf",
     "url": HF + "/ggml-org/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf",
     "boyut_mb": 2374, "kalite": "iyi", "gorsel": True,
     "mmproj": "mmproj-model-f16.gguf", "min_ram": 8, "mg": "gorsel",
     "not": "mmproj ile yerel gorsel gorme yapar."},
    {"id": "gemma-4b-q5", "ad": "Gemma-3 4B", "quant": "Q5_K_M", "b": 4.0,
     "dosya": "gemma-3-4b-it-Q5_K_M.gguf",
     "url": HF + "/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q5_K_M.gguf",
     "boyut_mb": 2699, "kalite": "dengeli", "gorsel": True,
     "mmproj": "mmproj-model-f16.gguf", "min_ram": 8, "mg": "dengeli",
     "not": "4B dengeli; yerel gorsel gorme yapar."},
    {"id": "gemma-4b-q8", "ad": "Gemma-3 4B", "quant": "Q8_0", "b": 4.0,
     "dosya": "gemma-3-4b-it-Q8_0.gguf",
     "url": HF + "/ggml-org/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q8_0.gguf",
     "boyut_mb": 3939, "kalite": "en iyi", "gorsel": True,
     "mmproj": "mmproj-model-f16.gguf", "min_ram": 10, "mg": "kalite",
     "not": "En kaliteli; en yavas ve en buyuk."},
]

MMPROJ_KAYIT = {
    "id": "gemma3-mmproj", "ad": "Gemma-3 Gorsel Projeksiyon (mmproj F16)",
    "dosya": "mmproj-model-f16.gguf",
    "url": HF + "/ggml-org/gemma-3-4b-it-GGUF/resolve/main/mmproj-model-f16.gguf",
    "boyut_mb": 812, "b": 0, "kalite": "gorsel", "gorsel": True,
    "mmproj": None, "min_ram": 2}


# =====================================================================
# DONANIM TARAMASI
# =====================================================================
_PS_ONBELLEK: Dict[str, Any] = {"ts": 0.0, "veri": {}}


def _ps_cpu_ram() -> Dict[str, Any]:
    """PowerShell ile CPU/RAM bilgisi (psutil olmayan ortamlar icin).

    Sonuc 60 sn onbelleklenir: her istekte PowerShell yeniden baslatmak
    agir yukte 30 sn'yi asabiliyordu.
    """
    if (time.time() - _PS_ONBELLEK["ts"]) < 60 and _PS_ONBELLEK["veri"]:
        return _PS_ONBELLEK["veri"]
    out: Dict[str, Any] = {"cpu_ad": "", "fiziksel": 0, "mantik": 0,
                           "ram_toplam_mb": 0, "ram_bos_mb": 0}
    try:
        betik = ("$c=Get-CimInstance Win32_Processor;"
                 "$o=Get-CimInstance Win32_OperatingSystem;"
                 "Write-Output ($c.Name + '|' + $c.NumberOfCores + '|' + "
                 "$c.NumberOfLogicalProcessors + '|' + "
                 "[math]::Round($o.TotalVisibleMemorySize/1024) + '|' + "
                 "[math]::Round($o.FreePhysicalMemory/1024))")
        raw = subprocess.run(["powershell", "-NoProfile", "-Command", betik],
                             capture_output=True, text=True, timeout=30).stdout
        satirlar = [x for x in raw.strip().splitlines() if x.strip()]
        if not satirlar:
            return out
        parca = satirlar[0].split("|")
        out["cpu_ad"] = parca[0].strip() if len(parca) > 0 else ""
        out["fiziksel"] = int(parca[1]) if len(parca) > 1 else 0
        out["mantik"] = int(parca[2]) if len(parca) > 2 else 0
        out["ram_toplam_mb"] = int(parca[3]) if len(parca) > 3 else 0
        out["ram_bos_mb"] = int(parca[4]) if len(parca) > 4 else 0
    except Exception:
        pass
    _PS_ONBELLEK["ts"] = time.time()
    _PS_ONBELLEK["veri"] = out
    return out


def cpu_bilgi() -> Dict[str, Any]:
    """Islemci bilgisi: cekirdek, frekans, anlik kullanim."""
    out = {"ad": "", "fiziksel": 0, "mantik": 0, "frekans_mhz": 0.0,
           "kullanim_yuzde": 0.0, "islemci_sayi": 1}
    yedek = _ps_cpu_ram()
    out["ad"] = yedek["cpu_ad"]
    out["fiziksel"] = yedek["fiziksel"]
    out["mantik"] = yedek["mantik"]
    out["islemci_sayi"] = out["mantik"] or 1
    if psutil is None:
        return out
    try:
        out["fiziksel"] = psutil.cpu_count(logical=False) or 0
        out["mantik"] = psutil.cpu_count(logical=True) or 0
        out["islemci_sayi"] = out["mantik"] or 1
    except Exception:
        pass
    try:
        out["frekans_mhz"] = round(psutil.cpu_freq().max or 0.0, 1)
    except Exception:
        pass
    try:
        out["kullanim_yuzde"] = round(psutil.cpu_percent(interval=0.25), 1)
    except Exception:
        pass
    try:
        raw = subprocess.run(["wmic", "cpu", "get", "name"], capture_output=True,
                             text=True, timeout=12).stdout
        satirlar = [x.strip() for x in raw.splitlines() if x.strip()]
        if len(satirlar) > 1:
            out["ad"] = satirlar[1]
    except Exception:
        pass
    return out


def ram_bilgi() -> Dict[str, Any]:
    """RAM toplam / bos / kullanilan (MB)."""
    out = {"toplam_mb": 0, "bos_mb": 0, "kullanilan_mb": 0, "yuzde": 0.0}
    yedek = _ps_cpu_ram()
    out["toplam_mb"] = yedek["ram_toplam_mb"]
    out["bos_mb"] = yedek["ram_bos_mb"]
    out["kullanilan_mb"] = max(0, out["toplam_mb"] - out["bos_mb"])
    if out["toplam_mb"]:
        out["yuzde"] = round(out["kullanilan_mb"] * 100.0 / out["toplam_mb"], 1)
    if psutil is None:
        return out
    try:
        vm = psutil.virtual_memory()
        out["toplam_mb"] = int(vm.total / 1048576)
        out["bos_mb"] = int(vm.available / 1048576)
        out["kullanilan_mb"] = int(vm.used / 1048576)
        out["yuzde"] = round(vm.percent, 1)
    except Exception:
        pass
    return out


_GPU_ONBELLEK: Dict[str, Any] = {"ts": 0.0, "veri": {}}


def gpu_bilgi() -> Dict[str, Any]:
    """GPU + VRAM. Once nvidia-smi, sonra WMI genel video denetleyici."""
    if (time.time() - _GPU_ONBELLEK["ts"]) < 60 and _GPU_ONBELLEK["veri"]:
        return dict(_GPU_ONBELLEK["veri"])
    out = {"var": False, "ad": "", "vram_mb": 0, "vram_bos_mb": 0,
           "surucu": "", "tip": "", "cuda": ""}
    exe = shutil.which("nvidia-smi")
    if not exe:
        for yol in (r"C:\Windows\System32\nvidia-smi.exe",
                    r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
            if os.path.exists(yol):
                exe = yol
                break
    if exe:
        try:
            raw = subprocess.run(
                [exe, "--query-gpu=name,memory.total,memory.free,driver_version",
                 "--format=csv,noheader,nounits"], capture_output=True,
                text=True, timeout=15).stdout
            satirlar = [x.strip() for x in raw.strip().splitlines() if x.strip()]
            if satirlar:
                parca = [x.strip() for x in satirlar[0].split(",")]
                out["var"] = True
                out["ad"] = parca[0]
                out["vram_mb"] = int(float(parca[1]))
                out["vram_bos_mb"] = int(float(parca[2]))
                out["surucu"] = parca[3] if len(parca) > 3 else ""
                out["tip"] = "nvidia"
                _GPU_ONBELLEK["ts"] = time.time()
                _GPU_ONBELLEK["veri"] = dict(out)
                return out
        except Exception:
            pass
    try:
        raw = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_VideoController | ForEach-Object "
             "{ $_.Name + '|' + $_.AdapterRAM }"],
            capture_output=True, text=True, timeout=25).stdout
        for satir in raw.strip().splitlines():
            if "|" not in satir:
                continue
            ad, ram = satir.split("|", 1)
            if not ad.strip():
                continue
            if not out["ad"]:
                out["ad"] = ad.strip()
            try:
                vram = int(float(ram.strip() or 0)) // (1024 * 1024)
            except Exception:
                vram = 0
            out["vram_mb"] = max(out["vram_mb"], vram)
            out["var"] = True
    except Exception:
        pass
    out["tip"] = "genel"
    _GPU_ONBELLEK["ts"] = time.time()
    _GPU_ONBELLEK["veri"] = dict(out)
    return out


def disk_bilgi() -> Dict[str, Any]:
    """Disk alani (GB)."""
    out = {"toplam_gb": 0.0, "bos_gb": 0.0, "kullanilan_gb": 0.0, "yuzde": 0.0}
    try:
        kull = shutil.disk_usage(KOK)
        out["toplam_gb"] = round(kull.total / 1073741824, 1)
        out["bos_gb"] = round(kull.free / 1073741824, 1)
        out["kullanilan_gb"] = round(kull.used / 1073741824, 1)
        out["yuzde"] = round(kull.used * 100.0 / max(kull.total, 1), 1)
    except Exception:
        pass
    return out


def donanim_tara() -> Dict[str, Any]:
    """Tam donanim raporu: CPU + RAM + GPU + disk, ozet ile."""
    cpu = cpu_bilgi()
    ram = ram_bilgi()
    gpu = gpu_bilgi()
    disk = disk_bilgi()
    ram_gb = round(ram["toplam_mb"] / 1024.0, 1)
    vram_gb = round(gpu["vram_mb"] / 1024.0, 1)
    if gpu["var"] and gpu["tip"] == "nvidia" and vram_gb >= 6:
        sinif = "yuksek"
    elif ram_gb >= 16:
        sinif = "yuksek"
    elif ram_gb >= 8:
        sinif = "orta"
    else:
        sinif = "dusuk"
    return {"cpu": cpu, "ram": ram, "gpu": gpu, "disk": disk,
            "ram_gb": ram_gb, "vram_gb": vram_gb, "sinif": sinif,
            "platform": "windows", "ts": int(time.time())}


# =====================================================================
# MODEL KATALOGU + INDIRME
# =====================================================================
def _kayit_bul(model_id: str) -> Optional[Dict[str, Any]]:
    for k in KATALOG + [MMPROJ_KAYIT]:
        if k["id"] == model_id:
            return k
    return None


def model_katalog(donanim: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Katalog + disk durumu + uygunluk isareti."""
    if donanim is None:
        donanim = donanim_tara()
    ram_gb = donanim.get("ram_gb", 0)
    vram_gb = donanim.get("vram_gb", 0)
    liste = []
    for k in KATALOG + [MMPROJ_KAYIT]:
        yol = os.path.join(MODEL_KLASORU, k["dosya"])
        var = os.path.exists(yol)
        boyut = os.path.getsize(yol) if var else 0
        oge = dict(k)
        oge["yol"] = yol
        oge["diskte"] = var
        oge["disk_mb"] = int(boyut / 1048576)
        oge["indirilebilir"] = not var
        oge["uygun"] = bool(ram_gb >= k.get("min_ram", 4))
        if k["id"] == MMPROJ_KAYIT["id"]:
            oge["not"] = "Gemma-3 modeline baglaninca yerel gorsel gorme acar"
        else:
            oge["not"] = ""
        liste.append(oge)
    return liste


def model_indir(model_id: str,
                ilerleme: Optional[Callable[[Dict[str, Any]], None]] = None) -> Dict[str, Any]:
    """Model indirir. Akisli, devam ettirilebilir, ilerleme bildirir."""
    kayit = _kayit_bul(model_id)
    if kayit is None:
        return {"ok": False, "hata": "bilinmeyen model: " + str(model_id)}
    if requests is None:
        return {"ok": False, "hata": "requests kurulu degil"}
    os.makedirs(MODEL_KLASORU, exist_ok=True)
    hedef = os.path.join(MODEL_KLASORU, kayit["dosya"])
    gecici = hedef + ".part"
    if os.path.exists(hedef):
        return {"ok": True, "atlandi": True, "dosya": hedef, "ad": kayit["ad"],
                "mesaj": "model zaten diskte"}
    mevcut = os.path.getsize(gecici) if os.path.exists(gecici) else 0
    basliklar = {"User-Agent": "Jarvis/1.14"}
    if mevcut:
        basliklar["Range"] = "bytes=" + str(mevcut) + "-"
    try:
        yanit = requests.get(kayit["url"], headers=basliklar, stream=True, timeout=60)
    except Exception as exc:
        return {"ok": False, "hata": "baglanti hatasi: " + str(exc)}
    if yanit.status_code == 416:
        os.replace(gecici, hedef)
        return {"ok": True, "dosya": hedef, "ad": kayit["ad"]}
    if yanit.status_code not in (200, 206):
        return {"ok": False, "hata": "HTTP " + str(yanit.status_code)}
    toplam = int(yanit.headers.get("Content-Length", 0)) + mevcut
    yaz = open(gecici, "ab" if mevcut else "wb")
    indirilen = mevcut
    son_bildirim = 0.0
    try:
        for parca in yanit.iter_content(chunk_size=1024 * 512):
            if not parca:
                continue
            yaz.write(parca)
            indirilen += len(parca)
            simdi = time.time()
            if ilerleme is not None and simdi - son_bildirim > 0.6:
                son_bildirim = simdi
                yuzde = int(indirilen * 100 / toplam) if toplam else 0
                ilerleme({"adim": "indirme", "model": kayit["ad"],
                          "yuzde": yuzde, "mb": int(indirilen / 1048576),
                          "toplam_mb": int(toplam / 1048576)})
    except Exception as exc:
        yaz.close()
        return {"ok": False, "hata": "indirme kesildi: " + str(exc)}
    finally:
        try:
            yaz.close()
        except Exception:
            pass
    os.replace(gecici, hedef)
    if ilerleme is not None:
        ilerleme({"adim": "indirme", "model": kayit["ad"], "yuzde": 100,
                  "mb": int(indirilen / 1048576),
                  "toplam_mb": int(toplam / 1048576)})
    return {"ok": True, "dosya": hedef, "ad": kayit["ad"], "mb": int(indirilen / 1048576)}


# =====================================================================
# ONERI + ILK ACILIS
# =====================================================================
def otomatik_secim(donanim: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Cihaza gore en mantikli model + baglam secimi.

    Once diskte hazir olan model tercih edilir (indirme gerekmez);
    yoksa en uygun model onerilir (indirilebilir).
    """
    if donanim is None:
        donanim = donanim_tara()
    ram_gb = float(donanim.get("ram_gb", 0))
    vram_gb = float(donanim.get("vram_gb", 0))
    gpu = donanim.get("gpu", {}) or {}
    ctx = baglam_onerisi(donanim)
    nvidia = gpu.get("tip") == "nvidia" and vram_gb >= 6
    if nvidia and vram_gb >= 10:
        tercih = ["gemma-4b-q8", "gemma-4b-q5", "gemma-4b-q4", "qwen-1.5b-q4"]
        gerekce = "GPU " + str(vram_gb) + " GB VRAM -> en kaliteli model"
    elif nvidia:
        tercih = ["gemma-4b-q5", "gemma-4b-q4", "qwen-1.5b-q4"]
        gerekce = "GPU " + str(vram_gb) + " GB VRAM -> 4B model"
    elif ram_gb >= 16:
        tercih = ["qwen-1.5b-q5", "qwen-1.5b-q4", "qwen-3b-q4"]
        gerekce = str(ram_gb) + " GB RAM -> kaliteli 1.5B, hiz korunur"
    elif ram_gb >= 8:
        tercih = ["qwen-1.5b-q4", "qwen-1.5b-q5", "gemma-1b-q4"]
        gerekce = str(ram_gb) + " GB RAM -> en hizli model"
    elif ram_gb >= 6:
        tercih = ["gemma-1b-q4", "qwen-1.5b-q4", "qwen-1.5b-q5"]
        gerekce = str(ram_gb) + " GB RAM -> hafif model"
    else:
        tercih = ["qwen-0.5b-q4", "gemma-1b-q4"]
        gerekce = str(ram_gb) + " GB RAM -> en hafif model"

    def uygun(k: Dict[str, Any]) -> bool:
        if ram_gb < k.get("min_ram", 4):
            return False
        if nvidia and vram_gb < k.get("boyut_mb", 0) / 1024.0:
            return False
        return True

    adaylar = [k for k in (_kayit_bul(m) for m in tercih)
               if k is not None and uygun(k)]
    hazir = [k for k in adaylar
             if os.path.exists(os.path.join(MODEL_KLASORU, k["dosya"]))]
    secim = hazir[0] if hazir else (adaylar[0] if adaylar else None)
    if secim is None:
        secim = _kayit_bul("qwen-0.5b-q4")
        gerekce = "Kaynaklar cok dar -> en hafif model"
    diskte_var = os.path.exists(os.path.join(MODEL_KLASORU, secim["dosya"]))
    mmproj = secim.get("mmproj")
    mmproj_yok = bool(mmproj) and not os.path.exists(
        os.path.join(MODEL_KLASORU, mmproj))
    return {"model_id": secim["id"], "ad": secim["ad"],
            "quant": secim.get("quant", ""), "dosya": secim["dosya"],
            "url": secim["url"], "boyut_mb": secim["boyut_mb"],
            "min_ram": secim.get("min_ram", 4), "not": secim.get("not", ""),
            "baglam": ctx, "gerekce": gerekce, "diskte_var": diskte_var,
            "indirilecek_mb": 0 if diskte_var else secim["boyut_mb"],
            "mmproj": mmproj or "", "mmproj_gerekli": mmproj_yok,
            "mmproj_id": MMPROJ_KAYIT["id"] if mmproj_yok else "",
            "mg": secim.get("mg", "")}


def model_onerisi(donanim: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Uyumlu arayuz: otomatik secimin tum alanlari."""
    return otomatik_secim(donanim)


def baglam_onerisi(donanim: Optional[Dict[str, Any]] = None) -> int:
    """RAM + islemciye gore baglam penceresi (3K - 16K merdiveni)."""
    if donanim is None:
        donanim = donanim_tara()
    ram_gb = float(donanim.get("ram_gb", 0))
    vram_gb = float(donanim.get("vram_gb", 0))
    gpu = donanim.get("gpu", {}) or {}
    cpu = donanim.get("cpu", {}) or {}
    mantik = int(cpu.get("mantik", 1) or 1)
    if gpu.get("tip") == "nvidia" and vram_gb >= 4:
        ram_gb += vram_gb * 0.5
    if ram_gb >= 10:
        idx = len(BAGLAM_MERDIVENI) - 1
    elif ram_gb >= 8:
        idx = 6
    elif ram_gb >= 6:
        idx = 5
    elif ram_gb >= 4.5:
        idx = 4
    elif ram_gb >= 3.5:
        idx = 3
    elif ram_gb >= 2.5:
        idx = 2
    elif ram_gb >= 1.6:
        idx = 1
    else:
        idx = 0
    if mantik <= 2 and idx > 0:
        idx -= 1
    elif mantik >= 8 and idx < len(BAGLAM_MERDIVENI) - 1:
        idx += 1
    return BAGLAM_MERDIVENI[idx]


def model_durumu() -> Dict[str, Any]:
    """Diskteki modeller + aktif model + gorsel projeksiyon durumu."""
    try:
        import modelmgr
        aktif = modelmgr.aktif_bilgi()
    except Exception:
        aktif = {}
    diskte = []
    if os.path.isdir(MODEL_KLASORU):
        for ad in sorted(os.listdir(MODEL_KLASORU)):
            if ad.lower().endswith(".gguf"):
                yol = os.path.join(MODEL_KLASORU, ad)
                diskte.append({"ad": ad, "mb": int(os.path.getsize(yol) / 1048576)})
    mmproj = os.path.join(MODEL_KLASORU, MMPROJ_KAYIT["dosya"])
    return {"aktif": aktif, "diskte": diskte,
            "gorsel_proj": os.path.exists(mmproj),
            "gorsel_proj_mb": (int(os.path.getsize(mmproj) / 1048576)
                               if os.path.exists(mmproj) else 0)}


def ilk_acilis() -> Dict[str, Any]:
    """Ilk acilis akisi: tarama, oneri, eksik var mi, adim listesi."""
    donanim = donanim_tara()
    oneri = model_onerisi(donanim)
    eksik = not os.path.exists(os.path.join(MODEL_KLASORU, oneri["dosya"]))
    adimlar = [
        {"adim": 1, "ad": "Sistem taramasi", "aciklama": "CPU, RAM, GPU ve disk okundu",
         "durum": "tamam"},
        {"adim": 2, "ad": "Model secimi", "aciklama": oneri["ad"] + " onerildi",
         "durum": "tamam"},
        {"adim": 3, "ad": "Model indirme",
         "aciklama": ("Gerekli degil, model diskte" if not eksik
                      else str(oneri["boyut_mb"]) + " MB indirilecek"),
         "durum": "bekliyor" if eksik else "tamam"},
        {"adim": 4, "ad": "Baslat",
         "aciklama": "Baglam " + str(oneri["baglam"]) + " token",
         "durum": "bekliyor"},
    ]
    return {"gerekli_mi": eksik, "donanim": donanim, "oneri": oneri,
            "adimlar": adimlar, "baglam": oneri["baglam"],
            "katalog": model_katalog(donanim)}
