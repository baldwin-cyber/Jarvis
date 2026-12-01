"""Faz 1 ozelliklerinin motoru: kod arama, renkli diff, gunluk analiz,
Windows bildirimi, disa aktarma ve sistem metrikleri.

KURALLAR:
  * tamamen yerel - ag yok, API anahtari yok
  * dis yazma yalnizca masaustune rapor yazimi icin (kullanici istegi)
  * sistem dosyalarina erisim yok (safety.PROTECTED_ROOTS)
"""
from __future__ import annotations

import csv
import ctypes
import difflib
import io
import json
import os
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

import safety

JARVIS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(JARVIS_ROOT, "logs")
DATA_DIR = os.path.join(JARVIS_ROOT, "data")

# ---------------------------------------------------------------- kod arama

SKIP_DIRS = {
    "node_modules", ".git", ".svn", "__pycache__", "venv", ".venv", "env",
    ".idea", ".vscode", "dist", "build", ".mypy_cache", ".pytest_cache",
    "site-packages", ".cache", ".gradle", "obj", "bin", "target",
}

CODE_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".htm",
    ".css", ".scss", ".json", ".md", ".txt", ".ps1", ".cmd", ".bat", ".sh",
    ".cfg", ".conf", ".ini", ".toml", ".yml", ".yaml", ".xml", ".csv",
    ".cpp", ".c", ".h", ".java", ".cs", ".go", ".rs", ".lua", ".sql",
}

MAX_SEARCH_FILES = 6000
MAX_SEARCH_BYTES = 1_500_000
MAX_MATCHES = 80
SEARCH_TIME_BUDGET = 4.0      # saniye - zayif CPU'da arayuzu kilitlememek icin


def code_search(query: str, root: str = "", regex: bool = False,
                limit: int = 40) -> Dict[str, Any]:
    """Dosya adi ve icerigi icinde yerel arama (ozellik 2).

    Sonuc: {ok, hits:[{path, rel, line_no, line}], files, truncated, ms}
    """
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Arama metni bos.", "hits": [],
                "files": 0, "truncated": False, "ms": 0}

    if root:
        base = os.path.abspath(root)
        blocked = safety.protected_reason(base)
        if blocked:
            return {"ok": False, "error": blocked, "hits": [],
                    "files": 0, "truncated": False, "ms": 0}
        if not os.path.isdir(base):
            return {"ok": False, "error": "Klasor bulunamadi: " + base, "hits": [],
                    "files": 0, "truncated": False, "ms": 0}
    else:
        base = safety.WORKSPACE

    pat = None
    if regex:
        try:
            pat = re.compile(q, re.I)
        except re.error as exc:
            return {"ok": False, "error": "Gecersiz regex: " + str(exc), "hits": [],
                    "files": 0, "truncated": False, "ms": 0}

    needle = q.lower()
    t0 = time.time()
    hits: List[Dict[str, Any]] = []
    scanned = 0
    truncated = False

    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames
                       if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if len(hits) >= limit or (time.time() - t0) > SEARCH_TIME_BUDGET:
                truncated = True
                break
            ext = os.path.splitext(name)[1].lower()
            if ext and ext not in CODE_EXTS:
                continue
            full = os.path.join(dirpath, name)
            try:
                if os.path.getsize(full) > MAX_SEARCH_BYTES:
                    continue
                with open(full, "rb") as fh:
                    raw = fh.read(4096)
                if b"\x00" in raw:
                    continue
                with open(full, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except Exception:
                continue
            scanned += 1
            for i, line in enumerate(text.splitlines(), 1):
                if len(hits) >= limit:
                    truncated = True
                    break
                if pat is not None:
                    if not pat.search(line):
                        continue
                else:
                    if needle not in line.lower():
                        continue
                hits.append({
                    "path": full,
                    "rel": os.path.relpath(full, base).replace("\\", "/"),
                    "name": name,
                    "line_no": i,
                    "line": line.strip()[:240],
                })
        if truncated:
            break

    ms = int((time.time() - t0) * 1000)
    return {"ok": True, "hits": hits, "files": scanned, "truncated": truncated,
            "ms": ms, "root": base, "regex": bool(regex), "query": q}


# ------------------------------------------------------------------- diff

def diff_lines(a_text: str, b_text: str, a_name: str = "Once",
               b_name: str = "Sonra") -> Dict[str, Any]:
    """Iki metni satir bazinda karsilastirir (ozellik 6).

    Donus: {rows:[{type, a_no, b_no, a, b}], stats:{added,removed,changed}}
    type: equal | add | del | replace
    """
    a = (a_text or "").splitlines()
    b = (b_text or "").splitlines()
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    rows: List[Dict[str, Any]] = []
    added = removed = changed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                rows.append({"type": "equal", "a_no": i1 + k + 1,
                             "b_no": j1 + k + 1, "a": a[i1 + k], "b": b[j1 + k]})
        elif tag == "delete":
            for k in range(i2 - i1):
                rows.append({"type": "del", "a_no": i1 + k + 1, "b_no": None,
                             "a": a[i1 + k], "b": ""})
            removed += i2 - i1
        elif tag == "insert":
            for k in range(j2 - j1):
                rows.append({"type": "add", "a_no": None, "b_no": j1 + k + 1,
                             "a": "", "b": b[j1 + k]})
            added += j2 - j1
        else:
            n = max(i2 - i1, j2 - j1)
            for k in range(n):
                al = a[i1 + k] if k < (i2 - i1) else ""
                bl = b[j1 + k] if k < (j2 - j1) else ""
                rows.append({"type": "replace", "a_no": (i1 + k + 1) if al else None,
                             "b_no": (j1 + k + 1) if bl else None, "a": al, "b": bl})
            changed += n
    return {"rows": rows, "stats": {"added": added, "removed": removed,
                                     "changed": changed,
                                     "a_lines": len(a), "b_lines": len(b)},
            "a_name": a_name, "b_name": b_name}


def diff_files(path_a: str, path_b: str) -> Dict[str, Any]:
    """Iki dosyayi okuyup diff uretir."""
    out: Dict[str, Any] = {"ok": True, "a": path_a, "b": path_b}
    texts: Dict[str, str] = {}
    for key, p in (("a", path_a), ("b", path_b)):
        if not p:
            out["ok"] = False
            out["error"] = "Iki dosya yolu da verilmeli."
            return out
        blocked = safety.protected_reason(p)
        if blocked:
            out["ok"] = False
            out["error"] = blocked
            return out
        full = os.path.abspath(p)
        if not os.path.isfile(full):
            out["ok"] = False
            out["error"] = "Dosya bulunamadi: " + full
            return out
        try:
            if os.path.getsize(full) > 2_000_000:
                out["ok"] = False
                out["error"] = "Dosya cok buyuk (2 MB ust limiti)."
                return out
            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                texts[key] = fh.read()
        except Exception as exc:
            out["ok"] = False
            out["error"] = "Okuma hatasi: " + str(exc)
            return out
    res = diff_lines(texts["a"], texts["b"],
                     os.path.basename(path_a), os.path.basename(path_b))
    out.update(res)
    return out


# ------------------------------------------------------- gunluk analiz (13)

ERROR_CLASSES = [
    ("traceback", r"Traceback \(most recent call last\)"),
    ("http400", r"(?<![\d.])400(?![\d.])|Bad Request"),
    ("http404", r"(?<![\d.])404(?![\d.])|Not Found"),
    ("http429", r"(?<![\d.])429(?![\d.])|Too Many Requests|quota|rate.?limit|ResourceExhausted"),
    ("http503", r"(?<![\d.])503(?![\d.])|Service Unavailable|high demand|UNAVAILABLE"),
    ("timeout", r"timeout|timed out|Zaman asimi|asili kaldi"),
    ("stream", r"IncompleteRead|ChunkedEncodingError|RemoteProtocolError"),
    ("llm", r"llama-server|LLM error|model yuklenemedi|Could not"),
    ("db", r"sqlite|database is locked|OperationalError|disk I/O"),
    ("permission", r"Access is denied|Erisim reddedildi|PermissionError"),
]

REQ_RE = re.compile(r'"(GET|POST|PUT|DELETE)\s+([^"\s]+)\s+HTTP[^"]*"\s+(\d{3})')
DUR_RE = re.compile(r'(\d+(?:\.\d+)?)\s*ms')


def _log_files() -> List[str]:
    out: List[str] = []
    if not os.path.isdir(LOG_DIR):
        return out
    for name in sorted(os.listdir(LOG_DIR)):
        if name.endswith(".log") or name.endswith(".err.log"):
            out.append(os.path.join(LOG_DIR, name))
    return out


def daily_report(save: bool = True) -> Dict[str, Any]:
    """Log dosyalarini ozetler (ozellik 13)."""
    t0 = time.time()
    classes: Dict[str, int] = {}
    samples: Dict[str, str] = {}
    requests: Dict[str, int] = {}
    status: Dict[str, int] = {}
    durations: List[float] = []
    files: List[Dict[str, Any]] = []
    total_lines = 0

    for path in _log_files():
        try:
            size = os.path.getsize(path)
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except Exception:
            continue
        files.append({"name": os.path.basename(path), "size": size,
                      "lines": len(lines)})
        total_lines += len(lines)
        for line in lines:
            m = REQ_RE.search(line)
            if m:
                key = m.group(1) + " " + m.group(2)
                requests[key] = requests.get(key, 0) + 1
                status[m.group(3)] = status.get(m.group(3), 0) + 1
                dm = DUR_RE.search(line)
                if dm:
                    try:
                        durations.append(float(dm.group(1)))
                    except ValueError:
                        pass
                continue
            for name, pat in ERROR_CLASSES:
                if re.search(pat, line, re.I):
                    classes[name] = classes.get(name, 0) + 1
                    if name not in samples:
                        samples[name] = line.strip()[:180]
                    break

    total_req = sum(requests.values())
    durations.sort()
    med = durations[len(durations) // 2] if durations else 0.0
    p95 = durations[int(len(durations) * 0.95)] if durations else 0.0
    worst = durations[-1] if durations else 0.0

    rep: Dict[str, Any] = {
        "generated_at": time.time(),
        "date": time.strftime("%Y-%m-%d"),
        "files": files,
        "total_lines": total_lines,
        "errors": [{"cls": k, "count": v, "sample": samples.get(k, "")}
                   for k, v in sorted(classes.items(), key=lambda x: -x[1])],
        "error_total": sum(classes.values()),
        "requests": {"total": total_req,
                     "by_path": sorted(requests.items(), key=lambda x: -x[1])[:12],
                     "status": status},
        "timing": {"median_ms": med, "p95_ms": p95, "max_ms": worst,
                   "samples": len(durations)},
        "ms": int((time.time() - t0) * 1000),
    }

    if save:
        try:
            out_dir = os.path.join(DATA_DIR, "logs")
            os.makedirs(out_dir, exist_ok=True)
            target = os.path.join(out_dir, "ozet-" + time.strftime("%Y%m%d") + ".json")
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(rep, fh, ensure_ascii=False, indent=2)
            rep["saved_to"] = target
        except Exception as exc:
            rep["save_error"] = str(exc)
    return rep


# ------------------------------------------------- Windows bildirimi (10)

TOAST_WINRT = (
    "$ErrorActionPreference='Stop'\n"
    "$t=$env:JARVIS_TOAST_TITLE; $b=$env:JARVIS_TOAST_BODY\n"
    "[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,"
    "ContentType=WindowsRuntime] | Out-Null\n"
    "[Windows.UI.Notifications.ToastNotification,Windows.UI.Notifications,"
    "ContentType=WindowsRuntime] | Out-Null\n"
    "$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
    "[Windows.UI.Notifications.ToastTemplateType]::ToastText02)\n"
    "$n=$x.GetElementsByTagName('text')\n"
    "$n.Item(0).AppendChild($x.CreateTextNode($t)) | Out-Null\n"
    "$n.Item(1).AppendChild($x.CreateTextNode($b)) | Out-Null\n"
    "$to=[Windows.UI.Notifications.ToastNotification]::new($x)\n"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\\\WindowsPowerShell').Show($to)\n"
)

TOAST_BALLOON = (
    "$ErrorActionPreference='Stop'\n"
    "$t=$env:JARVIS_TOAST_TITLE; $b=$env:JARVIS_TOAST_BODY\n"
    "Add-Type -AssemblyName System.Windows.Forms\n"
    "Add-Type -AssemblyName System.Drawing\n"
    "$n=New-Object System.Windows.Forms.NotifyIcon\n"
    "$n.Icon=[System.Drawing.SystemIcons]::Information\n"
    "$n.BalloonTipTitle=$t\n"
    "$n.BalloonTipText=$b\n"
    "$n.Visible=$true\n"
    "$n.ShowBalloonTip(5000)\n"
    "Start-Sleep -Seconds 5\n"
    "$n.Dispose()\n"
)


def notify(title: str, body: str, timeout: int = 12) -> Dict[str, Any]:
    """Windows toast bildirimi (ozellik 10).

    Once WinRT toast denenir; olmezse balon tipi NotifyIcon'e duser.
    """
    env = dict(os.environ)
    env["JARVIS_TOAST_TITLE"] = (title or "")[:120]
    env["JARVIS_TOAST_BODY"] = (body or "")[:240]
    last = ""
    for script in (TOAST_WINRT, TOAST_BALLOON):
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-WindowStyle", "Hidden", "-Command", script],
                env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout)
            if proc.returncode == 0:
                return {"ok": True, "method": "toast",
                        "output": (proc.stdout or "").strip()[:200]}
            last = (proc.stderr or proc.stdout or "").strip()[:200]
        except Exception as exc:
            last = str(exc)[:200]
    return {"ok": False, "error": last or "Bildirim gonderilemedi."}


# --------------------------------------------------- sistem metrikleri (11)

_CPU_LAST = {"idle": None, "kernel": None, "user": None}

# Uygulama baslangicindaki CPU tabani: ilk olcum anlamli olsun.
_CPU_BASE = None


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_ulong),
                 ("dwHighDateTime", ctypes.c_ulong)]

    def as_int(self) -> int:
        return (self.dwHighDateTime << 32) | self.dwLowDateTime


def _cpu_times() -> Optional[Tuple[int, int, int]]:
    try:
        idle = _FILETIME()
        kernel = _FILETIME()
        user = _FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        return idle.as_int(), kernel.as_int(), user.as_int()
    except Exception:
        return None


def _cpu_percent() -> Optional[float]:
    cur = _cpu_times()
    if not cur:
        return None
    last = _CPU_LAST
    if last["idle"] is None:
        # Ilk ornek: baslangic tabaniyla karsilastir (anlamli deger).
        if _CPU_BASE is None:
            last["idle"], last["kernel"], last["user"] = cur
            return None
        prev_idle, prev_k, prev_u = _CPU_BASE
    else:
        prev_idle, prev_k, prev_u = last["idle"], last["kernel"], last["user"]
    last["idle"], last["kernel"], last["user"] = cur
    idle_d = cur[0] - prev_idle
    k_d = cur[1] - prev_k
    u_d = cur[2] - prev_u
    total = k_d + u_d
    if total <= 0:
        return None
    return round(max(0.0, min(100.0, (total - idle_d) * 100.0 / total)), 1)


class _MEMORYSTATUS(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _ram_info() -> Optional[Dict[str, float]]:
    try:
        stat = _MEMORYSTATUS()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUS)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return None
        total = stat.ullTotalPhys / (1024 * 1024)
        used = (stat.ullTotalPhys - stat.ullAvailPhys) / (1024 * 1024)
        return {"ram_total_mb": round(total, 1), "ram_used_mb": round(used, 1),
                "ram_pct": round(stat.dwMemoryLoad, 1)}
    except Exception:
        return None


def system_metrics() -> Dict[str, Any]:
    global _CPU_BASE
    if _CPU_BASE is None:
        _CPU_BASE = _cpu_times()
    """CPU / RAM / disk olcumleri (ozellik 11)."""
    out: Dict[str, Any] = {"cpu_pct": None, "ram_used_mb": None,
                           "ram_total_mb": None, "ram_pct": None,
                           "disk_used_gb": None, "disk_total_gb": None,
                           "disk_pct": None}

    cpu = None
    ram = None
    try:
        import psutil  # type: ignore
        cpu = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        ram = {"ram_total_mb": round(vm.total / 1048576, 1),
               "ram_used_mb": round(vm.used / 1048576, 1),
               "ram_pct": round(vm.percent, 1)}
    except Exception:
        cpu = _cpu_percent()
        ram = _ram_info()
    if cpu is not None:
        out["cpu_pct"] = cpu
    if ram:
        out.update(ram)

    try:
        usage = shutil.disk_usage(JARVIS_ROOT)
        out["disk_total_gb"] = round(usage.total / 1073741824, 2)
        out["disk_used_gb"] = round(usage.used / 1073741824, 2)
        out["disk_pct"] = round(usage.used * 100.0 / usage.total, 1)
    except Exception:
        pass
    return out


# ------------------------------------------------ disa aktarma (21)

def export_markdown(messages: List[Dict[str, Any]],
                    commands: List[Dict[str, Any]],
                    meta: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Jarvis Raporu")
    lines.append("")
    lines.append("**Tarih araligi:** " + str(meta.get("range", "-")))
    lines.append("**Uretim:** " + time.strftime("%Y-%m-%d %H:%M"))
    lines.append("**Mesaj:** %d | **Komut:** %d" % (len(messages), len(commands)))
    lines.append("")
    lines.append("## Konusma gecmisi")
    lines.append("")
    if not messages:
        lines.append("_Bu araliktan mesaj yok._")
    for m in messages:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(m.get("ts", 0)))
        role = "Siz" if m.get("role") == "user" else "Jarvis"
        body = str(m.get("content", "")).replace("\r", "")
        lines.append("### " + stamp + " - " + role)
        lines.append("")
        for ln in body[:4000].split("\n"):
            lines.append("    " + ln)
        lines.append("")
    lines.append("## Komut gecmisi")
    lines.append("")
    if not commands:
        lines.append("_Bu araliktan komut yok._")
    for c in commands:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(c.get("ts", 0)))
        lines.append("- " + stamp + " - " + str(c.get("risk", "?")) + " - "
                     + str(c.get("command", "")))
    lines.append("")
    return "\n".join(lines)


def export_html(messages: List[Dict[str, Any]],
                commands: List[Dict[str, Any]],
                meta: Dict[str, Any]) -> str:
    def esc(s: Any) -> str:
        return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;"))

    rows = []
    for m in messages:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(m.get("ts", 0)))
        role = "Siz" if m.get("role") == "user" else "Jarvis"
        rows.append("<tr><td>%s</td><td>%s</td><td><pre>%s</pre></td></tr>"
                    % (esc(stamp), esc(role), esc(m.get("content", ""))[:6000]))
    crows = []
    for c in commands:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(c.get("ts", 0)))
        crows.append("<tr><td>%s</td><td>%s</td><td><code>%s</code></td><td>%s</td></tr>"
                     % (esc(stamp), esc(c.get("risk", "")), esc(c.get("command", "")),
                        esc(c.get("status", ""))))
    return (
        "<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'>"
        "<title>Jarvis Raporu</title><style>"
        "body{font:14px/1.6 Segoe UI,sans-serif;margin:32px;background:#0f1115;color:#e6e8ee}"
        "h1{border-bottom:1px solid #333;padding-bottom:8px}"
        "table{border-collapse:collapse;width:100%;font-size:13px}"
        "td,th{border:1px solid #2b3040;padding:6px 8px;vertical-align:top;text-align:left}"
        "th{background:#171a21}pre{white-space:pre-wrap;margin:0;max-height:220px;overflow:auto}"
        "code{background:#1b1f28;padding:1px 5px;border-radius:4px}"
        "</style></head><body>"
        "<h1>Jarvis Raporu</h1>"
        "<p><b>Aralik:</b> " + esc(meta.get("range", "-")) +
        " &nbsp;|&nbsp; <b>Mesaj:</b> " + str(len(messages)) +
        " &nbsp;|&nbsp; <b>Komut:</b> " + str(len(commands)) + "</p>"
        "<h2>Konusma gecmisi</h2><table><tr><th>Tarih</th><th>Rol</th><th>Icerik</th></tr>"
        + "".join(rows) + "</table>"
        "<h2>Komut gecmisi</h2><table><tr><th>Tarih</th><th>Risk</th><th>Komut</th>"
        "<th>Durum</th></tr>" + "".join(crows) + "</table>"
        "</body></html>")


def export_csv(messages: List[Dict[str, Any]],
               commands: List[Dict[str, Any]],
               meta: Dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tur", "zaman", "rol", "risk", "durum", "icerik"])
    for m in messages:
        stamp = time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(m.get("ts", 0)))
        w.writerow(["mesaj", stamp, m.get("role", ""), "", "",
                    str(m.get("content", "")).replace("\n", " ")])
    for c in commands:
        stamp = time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(c.get("ts", 0)))
        w.writerow(["komut", stamp, "", c.get("risk", ""), c.get("status", ""),
                    c.get("command", "")])
    return buf.getvalue()


def save_export(fmt: str, content: str) -> Dict[str, Any]:
    """Raporu masaustune yazar."""
    ext = {"md": "md", "html": "html", "csv": "csv"}.get(fmt, "txt")
    name = "Jarvis-Rapor-" + time.strftime("%Y%m%d-%H%M%S") + "." + ext
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = JARVIS_ROOT
    target = os.path.join(desktop, name)
    with open(target, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    return {"path": target, "name": name, "bytes": len(content)}
