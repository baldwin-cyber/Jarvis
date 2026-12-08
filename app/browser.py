# -*- coding: utf-8 -*-
r"""Tarayici ve terminal araclari: ucretsiz HTTP ile sayfa okuma, komut calistirma.

Kullanici istekleri:
  1) tarayiciya girip bak -> sayfayi ac, metni oku, ozet cikar
  2) indir -> dogru kaynaktan dosya indir
  3) derleme / arama / komut -> cmd komutunu calistir

Guvenlik: komutlar safety.classify uzerinden degerlendirilir; izin
listesi disindaki komutlar ve silme/registry komutlari engellidir.
"""
from __future__ import annotations

import html
import os
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDIRME_KLASORU = os.path.join(KOK, "data", "indirmeler")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JarvisBrowser/1.0"
ZAMAN_ASIMI = 20
MAKS_BAYT = 5 * 1024 * 1024


def _istek(url: str, timeout: int = ZAMAN_ASIMI) -> str:
    try:
        bas = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,"
               "application/json;q=0.9,*/*;q=0.8",
               "Accept-Language": "tr,en;q=0.8"}
        istek = urllib.request.Request(url, headers=bas)
        with urllib.request.urlopen(istek, timeout=timeout) as cev:
            veri = cev.read(MAKS_BAYT)
            kod = cev.headers.get("Content-Type", "")
            if "charset" in kod:
                kod = kod.split("charset")[1].strip(" ;\"")
            try:
                return veri.decode(kod or "utf-8", "replace")
            except Exception:
                return veri.decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return "__HTTP_" + str(exc.code) + "__"
    except Exception as exc:
        return "__ERR_" + str(exc)[:80] + "__"


_ETIKET_AT = re.compile(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", re.S | re.I)
_KOMUT_AT = re.compile(r"<!--.*?-->", re.S)
_BASLIK_AT = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.S | re.I)
_PARA_AT = re.compile(r"<p[^>]*>(.*?)</p>", re.S | re.I)
_BOSLUK_AT = re.compile(r"<[^>]+>")


def _dTemizle(parca: str) -> str:
    t = _BOSLUK_AT.sub(" ", parca)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def _html_metni(ham: str) -> str:
    """HTML'den okunabilir metin cikarir."""
    s = _KOMUT_AT.sub(" ", ham)
    s = _ETIKET_AT.sub(" ", s)
    s = _BASLIK_AT.sub(lambda m: chr(10) + "## " + _dTemizle(m.group(2)) + chr(10), s)
    s = _PARA_AT.sub(lambda m: chr(10) + _dTemizle(m.group(1)) + chr(10), s)
    s = _BOSLUK_AT.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", chr(10) + chr(10), s)
    return s.strip()


def _ozet(metin: str, limit: int = 400) -> str:
    m = re.sub(r"\s+", " ", metin or "").strip()
    if len(m) <= limit:
        return m
    return m[:limit].rsplit(" ", 1)[0] + "..."


def sayfa_oku(url: str, max_karakter: int = 4000) -> Dict[str, Any]:
    """Sayfayi acar ve okunabilir metni dondurur."""
    if not url:
        return {"ok": False, "hata": "URL bos."}
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    ham = _istek(url)
    if ham.startswith("__HTTP_"):
        kod = ham.replace("__HTTP_", "").replace("__", "")
        return {"ok": False, "hata": "HTTP " + kod, "url": url}
    if ham.startswith("__ERR_"):
        return {"ok": False, "hata": ham.replace("__ERR_", "").replace("__", ""),
                "url": url}
    metin = _html_metni(ham)
    return {"ok": bool(metin), "url": url, "metin": metin[:max_karakter],
            "karakter": len(metin), "ozet": _ozet(metin, 400)}


def indir(url: str, dosya_adi: str = "") -> Dict[str, Any]:
    """URL'den dosyayi indirir (guvenli klasore)."""
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "hata": "Sadece http/https indirilebilir."}
    try:
        os.makedirs(INDIRME_KLASORU, exist_ok=True)
    except Exception as exc:
        return {"ok": False, "hata": "Klasor olusturulamadi: " + str(exc)[:80]}
    ad = dosya_adi or os.path.basename(urllib.parse.urlparse(url).path) or "indirme.bin"
    ad = re.sub(r"[^A-Za-z0-9._\- ]", "_", ad)[:120]
    hedef = os.path.join(INDIRME_KLASORU, ad)
    try:
        bas = {"User-Agent": UA}
        istek = urllib.request.Request(url, headers=bas)
        with urllib.request.urlopen(istek, timeout=180) as cev:
            veri = cev.read(MAKS_BAYT * 4)
            tip = cev.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return {"ok": False, "hata": "HTTP " + str(exc.code), "url": url}
    except Exception as exc:
        return {"ok": False, "hata": str(exc)[:120], "url": url}
    try:
        with open(hedef, "wb") as fh:
            fh.write(veri)
    except Exception as exc:
        return {"ok": False, "hata": "Yazilamadi: " + str(exc)[:100]}
    return {"ok": True, "dosya": hedef, "bayt": len(veri),
            "tip": tip, "url": url}


IZINLI_KOMUTLAR = [
    "dir", "ls", "cd", "echo", "type", "find", "where", "whoami",
    "systeminfo", "ipconfig", "ping", "tracert", "nslookup", "python",
    "py", "pip", "node", "npm", "git", "curl", "tar", "unzip", "attrib",
    "tasklist", "ver", "hostname", "date", "time", "cls", "mkdir",
    "copy", "xcopy", "robocopy", "java", "javac", "gcc", "g++", "make",
    "dotnet", "cargo", "go", "rustc", "certutil", "bitsadmin"
]

YASAKLI = ["del ", "erase ", "rmdir ", "format ", "reg ", "regedit",
           "shutdown", "stop-computer", "cipher ", "vssadmin", "bcdedit",
           "diskpart", "takeown", "icacls", "remove-item", "rm -",
           "mkfs", "dd if=", "netsh advfirewall set all", "sfc /scannow"]


def komut_calistir(komut: str, timeout: int = 120) -> Dict[str, Any]:
    """Cmd komutunu calistirir (guvenlik sinifina gore)."""
    try:
        import safety
    except Exception:
        safety = None
    komut = (komut or "").strip()
    if not komut:
        return {"ok": False, "hata": "Komut bos."}
    dusuk = komut.lower()
    for yasak in YASAKLI:
        if yasak in dusuk:
            return {"ok": False, "hata": "Yasakli komut: " + yasak.strip(),
                    "guvenlik": "blocked"}
    ad = dusuk.split()[0] if dusuk else ""
    if ad not in IZINLI_KOMUTLAR:
        return {"ok": False, "hata": "Komut izin listesinde degil: " + ad,
                "guvenlik": "blocked"}
    if safety is not None:
        risk, neden = safety.classify(komut)
        if risk == "blocked":
            return {"ok": False, "hata": "Guvenlik engeli: " + str(neden)[:120],
                    "guvenlik": "blocked"}
    try:
        bit = subprocess.run(komut, shell=True, capture_output=True, text=True,
                            timeout=timeout, cwd=KOK,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return {"ok": False, "hata": "Zaman asimi (" + str(timeout) + " sn)"}
    except Exception as exc:
        return {"ok": False, "hata": str(exc)[:150]}
    cikti = (bit.stdout or "") + (bit.stderr or "")
    return {"ok": bit.returncode == 0, "cikti": cikti.strip()[:4000],
            "kod": bit.returncode, "komut": komut}