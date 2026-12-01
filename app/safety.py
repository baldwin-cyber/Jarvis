"""Guvenlik katmani: komut siniflandirma, yol korumasi, sandboxli calistirma.

KURALLAR (sabit):
  * hicbir komut otomatik calistirilmaz; daima kullanicinin onayi gerekir
  * Windows sistem dosyalarina dokunulmaz (C:\\Windows, Program Files, System32, kayit defteri...)
  * silme/yok etme komutlari kalici olarak engellidir
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from typing import Dict, Tuple

def _workspace_dir() -> str:
    """PyInstaller paketinde workspace exe yaninda olmali."""
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "workspace")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "workspace")


WORKSPACE = _workspace_dir()
TIMEOUT_SEC = 90
MAX_OUTPUT = 4000

PROTECTED_ROOTS = [
    r"c:\\windows",
    r"c:\\program files",
    r"c:\\program files \(x86\)",
    r"c:\\programdata\\microsoft",
    r"c:\\users\\[a-z0-9._-]+\\appdata\\roaming\\microsoft\\windows",
    r"c:\\users\\[a-z0-9._-]+\\appdata\\local\\microsoft\\windows",
    r"c:\\\$recycle\.bin",
    r"c:\\system volume information",
    r"\\windows\\system32",
    r"\\windows\\syswow64",
    r"\\windows\\system32\\config",
    r"\\bootmgr",
    r"bcdedit",
]

BLOCKED_PATTERNS = [
    (r"\bdel\s+/[a-z]", "dosya silme komutu"),
    (r"\bdel\s+[a-z]:\\", "dosya silme komutu"),
    (r"\brd\s+/s", "klasor silme komutu"),
    (r"\brmdir\b", "klasor silme komutu"),
    (r"\bremove-item\b", "dosya silme komutu"),
    (r"\brm\s+-rf\b", "dosya silme komutu"),
    (r"\bunlink\b", "dosya silme komutu"),
    (r"\bformat\b", "disk bicimlendirme"),
    (r"\bdiskpart\b", "disk yonetimi"),
    (r"\bmkfs\b", "disk bicimlendirme"),
    (r"\bcipher\b", "dosya sifreleme/silme"),
    (r"\bshred\b", "dosya silme komutu"),
    (r"\bclear-disk\b", "disk temizleme"),
    (r"\breg\s+(delete|edit|import)", "kayit defteri degisikligi"),
    (r"\bregedit\b", "kayit defteri duzenleyici"),
    (r"-verb\s+runas", "yonetici yetkisi istemegi"),
    (r"\brunas\b", "yonetici yetkisi istemegi"),
    (r"\bsudo\b", "yonetici yetkisi istemegi"),
    (r"\bset-executionpolicy\b", "guc politikasi degisikligi"),
    (r"\bsc\s+(create|config|delete)", "servis degisikligi"),
    (r"\bnet\s+user\b", "kullanici hesabi degisikligi"),
    (r"\bbcdedit\b", "boot ayari degisikligi"),
    (r"\bbootrec\b", "boot kayit onarimi"),
    (r"\btakeown\b", "dosya sahipligi degisikligi"),
    (r"\bicacls\b", "izin degisikligi"),
    (r"\bvssadmin\b", "gölge kopya silme"),
    (r"\bwmic\b", "wmi komutu"),
    (r"\bshutdown\b", "sistem kapatma"),
    (r"\brestart-computer\b", "sistem yeniden baslatma"),
    (r"\bstop-computer\b", "sistem kapatma"),
    (r">\s*[a-z]:\\(windows|program files|programdata)", "sistem klasorune yazma"),
    (r"\bcurl\b.*\s(-o|--output)\s+[a-z]:\\(windows|program files)", "sistem klasorune indirme"),
    (r"\binvoke-webrequest\b.*\bfile", "internetten dosya indirme"),
]

SAFE_PATTERNS = [
    r"^\s*dir\b", r"^\s*ls\b", r"^\s*echo\b", r"^\s*type\b", r"^\s*cat\b",
    r"^\s*head\b", r"^\s*tail\b", r"^\s*where\b", r"^\s*whoami\b", r"^\s*tree\b",
    r"^\s*get-date\b", r"^\s*systeminfo\b", r"^\s*git\s+(status|log|diff|show)\b",
    r"^\s*python\s+--version", r"^\s*node\s+--version", r"^\s*pip\s+list\b",
    r"^\s*npm\s+(ls|list)\b", r"^\s*Get-ChildItem\b", r"^\s*Get-Content\b",
    r"^\s*Test-Path\b", r"^\s*Get-Process\b", r"^\s*Get-ChildItem\b",
]

WRITE_HINTS = [
    r"\bset-content\b", r"\bout-file\b", r"\bnew-item\b", r"\bmkdir\b",
    r"\bmk\b", r"\bcopy-item\b", r"\bmove-item\b", r"\brename-item\b",
    r"\bdel\b", r"\bgit\s+(add|commit|push|checkout|reset)\b",
    r"\bpip\s+install\b", r"\bnpm\s+(install|i)\b", r">\s*\S",
]


def _norm(cmd: str) -> str:
    return (cmd or "").strip().lower()


def classify(command: str) -> Tuple[str, str]:
    """Komutu siniflandirir -> (risk, aciklama). risk: safe | warn | blocked"""
    raw = (command or "").strip()
    low = _norm(raw)
    if not low:
        return "blocked", "Bos komut."

    for pat, why in BLOCKED_PATTERNS:
        if re.search(pat, low):
            return "blocked", f"Guvenlik politikasi: {why} engellendi."

    for prot in PROTECTED_ROOTS:
        if re.search(prot, low):
            return "blocked", f"Guvenlik politikasi: Windows sistem yolu ({prot}) engellendi."

    for p in SAFE_PATTERNS:
        if re.search(p, low):
            return "safe", "Salt okunur komut."

    for p in WRITE_HINTS:
        if re.search(p, low):
            return "warn", "Dosya degistiren komut - onay gerekli."

    return "warn", "Bilinmeyen komut - onay gerekli."


def path_allowed(path: str) -> bool:
    """Dosya yazma hedefi sadece Jarvis/workspace icinde olabilir."""
    if not path:
        return False
    p = os.path.normpath(os.path.abspath(path)).replace("/", "\\").lower()
    ws = os.path.normpath(os.path.abspath(WORKSPACE)).replace("/", "\\").lower()
    if not p.startswith(ws + "\\") and p != ws:
        return False
    for prot in PROTECTED_ROOTS:
        if re.search(prot, p):
            return False
    return True


def protected_reason(path: str) -> str:
    """Korunan sistem yolu mu? Degilse bos string doner.

    Sunucudaki dosya paneli ve features.py (kod arama / diff) bu ortak
    fonksiyonu kullanir; boylece "hangi yol korumali" kurali tek yerde kalir.
    """
    if not path:
        return ""
    p = os.path.normpath(os.path.abspath(path)).replace("/", "\\").lower()
    for prot in PROTECTED_ROOTS:
        if re.search(prot, p):
            return "Guvenlik: bu sistem yolu korumali, erisim engellendi."
    return ""


def run_command(command: str, timeout: int = TIMEOUT_SEC) -> Tuple[str, int]:
    """Komutu calistirir (sandbox: calisma dizini = workspace, yonetici yok)."""
    os.makedirs(WORKSPACE, exist_ok=True)
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"[Zaman asimi] komut {timeout} sn icinde bitmedi.", -1
    except Exception as exc:
        return f"[Hata] {exc}", -1
    out = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    out = out.strip()
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + f"\n... (cikti kisaltildi, {len(out)} karakter)"
    return out or "(bos cikti)", proc.returncode


def edit_file(rel_path: str, old_string: str, new_string: str) -> Tuple[bool, str]:
    """Workspace icindeki bir dosyada metni degistirir.

    Degistirilecek parca bulunamazsa hicbir sey yazilmaz (kismi yazim yok).
    """
    rel_path = (rel_path or "").strip().replace("/", os.sep)
    target = os.path.join(WORKSPACE, rel_path)
    if not path_allowed(target):
        return False, f"Guvenlik: '{rel_path}' workspace disinda veya sistem yolunda. Engellendi."
    if not old_string:
        return False, "Degistirilecek metin bos."
    _snapshot(rel_path)
    try:
        with open(target, "r", encoding="utf-8", errors="replace") as fh:
            data = fh.read()
    except Exception as exc:
        return False, f"Okuma hatasi: {exc}"
    if old_string not in data:
        return False, (f"'{old_string[:60]}' metni dosyada bulunamadi; "
                      "hicbir sey degistirilmedi.")
    count = data.count(old_string)
    data = data.replace(old_string, new_string)
    try:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(data)
    except Exception as exc:
        return False, f"Yazma hatasi: {exc}"
    return True, f"{target} ({count} degisiklik)"


VERSIONS_ROOT = os.path.join(WORKSPACE, ".versions")


def _snapshot(rel_path: str) -> str:
    """Yazmadan once mevcut hali surum klasorune kopyalar (geri alma icin)."""
    rel_path = (rel_path or "").strip().replace("/", os.sep)
    target = os.path.join(WORKSPACE, rel_path)
    if not path_allowed(target) or not os.path.isfile(target):
        return ""
    try:
        d = os.path.join(VERSIONS_ROOT, rel_path)
        os.makedirs(d, exist_ok=True)
        vid = time.strftime("%Y%m%d-%H%M%S") + "-%06d" % (int(time.time() * 1000) % 1000000)
        shutil.copy2(target, os.path.join(d, vid))
        return vid
    except Exception:
        return ""


def write_file(rel_path: str, content: str) -> Tuple[bool, str]:
    """Workspace icine dosya yazar. Disarida veya sistem yolunda engellenir."""
    rel_path = (rel_path or "").strip().replace("/", os.sep)
    target = os.path.join(WORKSPACE, rel_path)
    if not path_allowed(target):
        return False, f"Guvenlik: '{rel_path}' workspace disinda veya sistem yolunda. Engellendi."
    _snapshot(rel_path)
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(content)
        return True, target
    except Exception as exc:
        return False, f"Yazma hatasi: {exc}"
