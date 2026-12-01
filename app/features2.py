"""Faz 2 ozelliklerinin motoru: surum gecmisi + geri alma, otomatik workspace
yedekleme, enerji profilleri, proje sablonlari, test kosucusu, bagimlilik /
kullanilmayan import denetleyici, turkce yazim denetimi, hafif gorev
zamanlayici.

KURALLAR:
  * tamamen yerel - ag yok, API anahtari yok
  * yazma sadece workspace/ (kullanici eserleri) ve data/ (jarvis verisi)
  * sistem dosyalarina erisim yok (safety.PROTECTED_ROOTS)
  * komut calistirmak her zaman onay kapisindan gecer
"""
from __future__ import annotations

import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import safety

JARVIS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(JARVIS_ROOT, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
TEMPLATES_DIR = os.path.join(JARVIS_ROOT, "templates")
VERSIONS_ROOT = os.path.join(safety.WORKSPACE, ".versions")

MAX_VERSIONS = 20          # dosya basina surum siniri
MAX_BACKUPS = 14           # workspace yedegi siniri
TEST_TIMEOUT = 120


# =====================================================================
# OZELLIK 4 - Dosya surum gecmisi + geri alma
# =====================================================================

def _norm_rel(rel_path: str) -> str:
    rel = (rel_path or "").strip().replace("\\", "/")
    rel = os.path.normpath(rel).replace("\\", "/")
    if not rel or rel == ".":
        rel = "."
    if rel.startswith("/") or rel.startswith("../") or ":\\" in rel:
        raise ValueError("Gecersiz yol: " + str(rel_path))
    return rel


def versions_dir(rel_path: str) -> str:
    """workspace/.versions/<yon>/ klasoru."""
    rel = _norm_rel(rel_path)
    return os.path.join(VERSIONS_ROOT, rel.replace("/", os.sep))


def version_file(rel_path: str, version_id: str) -> str:
    d = versions_dir(rel_path)
    target = os.path.abspath(os.path.join(d, version_id))
    base = os.path.abspath(d)
    if not target.startswith(base + os.sep):
        raise ValueError("Gecersiz surum yolu.")
    return target


def snapshot_file(rel_path: str, keep: int = MAX_VERSIONS) -> Dict[str, Any]:
    """Dosyanin mevcut halini surum klasorune kopyalar."""
    try:
        rel = _norm_rel(rel_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    target = os.path.join(safety.WORKSPACE, rel.replace("/", os.sep))
    if not safety.path_allowed(target):
        return {"ok": False, "error": "Guvenlik: dosya workspace disinda."}
    if not os.path.isfile(target):
        return {"ok": False, "error": "Dosya bulunamadi: " + rel}
    try:
        os.makedirs(versions_dir(rel), exist_ok=True)
        vid = time.strftime("%Y%m%d-%H%M%S") + "-" + "%06d" % (int(time.time() * 1000) % 1000000)
        dst = os.path.join(versions_dir(rel), vid)
        shutil.copy2(target, dst)
        _prune_versions(rel, keep)
        return {"ok": True, "version": vid, "path": dst,
                "size": os.path.getsize(dst)}
    except Exception as exc:
        return {"ok": False, "error": "Surum alinamadi: " + str(exc)}


def _prune_versions(rel_path: str, keep: int = MAX_VERSIONS) -> int:
    """En eski surumleri siler; en fazla "keep" tane birakir."""
    d = versions_dir(rel_path)
    if not os.path.isdir(d):
        return 0
    items = []
    for name in os.listdir(d):
        p = os.path.join(d, name)
        try:
            items.append((os.path.getmtime(p), p))
        except OSError:
            continue
    items.sort(reverse=True)
    removed = 0
    for _ts, p in items[max(1, keep):]:
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def list_versions(rel_path: str) -> List[Dict[str, Any]]:
    """Dosyanin surum gecmisi (yeni once)."""
    try:
        d = versions_dir(rel_path)
    except ValueError:
        return []
    if not os.path.isdir(d):
        return []
    out: List[Dict[str, Any]] = []
    try:
        names = os.listdir(d)
    except OSError:
        return []
    for name in names:
        p = os.path.join(d, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"id": name, "ts": st.st_mtime, "size": st.st_size,
                    "file": os.path.basename(rel_path)})
    out.sort(key=lambda x: -x["ts"])
    return out


def version_diff(rel_path: str, version_id: str) -> Dict[str, Any]:
    """Surum ile mevcut dosya arasindaki satir bazli fark."""
    import features
    try:
        cur = os.path.join(safety.WORKSPACE, _norm_rel(rel_path).replace("/", os.sep))
        vp = version_file(rel_path, version_id)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not os.path.isfile(cur) or not os.path.isfile(vp):
        return {"ok": False, "error": "Dosya veya surum bulunamadi."}
    try:
        with open(vp, "r", encoding="utf-8", errors="replace") as fh:
            old = fh.read()
        with open(cur, "r", encoding="utf-8", errors="replace") as fh:
            new = fh.read()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    res = features.diff_lines(old, new, "surum " + version_id, "mevcut")
    res["ok"] = True
    return res


def restore_version(rel_path: str, version_id: str) -> Tuple[bool, str]:
    """Surumu hedef dosyaya geri yazar (geri alma da yeni surum olusturur)."""
    try:
        cur = os.path.join(safety.WORKSPACE, _norm_rel(rel_path).replace("/", os.sep))
        vp = version_file(rel_path, version_id)
    except ValueError as exc:
        return False, str(exc)
    if not safety.path_allowed(cur):
        return False, "Guvenlik: dosya workspace disinda."
    if not os.path.isfile(vp):
        return False, "Surum bulunamadi: " + str(version_id)
    try:
        with open(vp, "r", encoding="utf-8", errors="replace") as fh:
            data = fh.read()
        snapshot_file(rel_path)          # geri almadan once mevcut hali sakla
        os.makedirs(os.path.dirname(cur), exist_ok=True)
        with open(cur, "w", encoding="utf-8") as fh:
            fh.write(data)
        return True, cur
    except Exception as exc:
        return False, "Geri alinamadi: " + str(exc)


# =====================================================================
# OZELLIK 5 - Otomatik workspace yedekleme
# =====================================================================

def backup_workspace(keep: int = MAX_BACKUPS) -> Dict[str, Any]:
    """workspace/ klasorunu zip olarak data/backups/ altina yazar."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = "workspace-" + time.strftime("%Y%m%d-%H%M%S") + ".zip"
    target = os.path.join(BACKUP_DIR, name)
    files = 0
    try:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for dirpath, dirnames, filenames in os.walk(safety.WORKSPACE):
                dirnames[:] = [d for d in dirnames
                               if d not in ("__pycache__", ".versions", ".git")]
                for fn in filenames:
                    if fn.endswith(".pyc"):
                        continue
                    full = os.path.join(dirpath, fn)
                    try:
                        zf.write(full, os.path.relpath(full, safety.WORKSPACE))
                        files += 1
                    except OSError:
                        continue
        _prune_backups(keep)
    except Exception as exc:
        return {"ok": False, "error": "Yedek alinamadi: " + str(exc)}
    return {"ok": True, "path": target, "name": name,
            "files": files, "bytes": os.path.getsize(target)}


def _prune_backups(keep: int = MAX_BACKUPS) -> int:
    items = []
    if not os.path.isdir(BACKUP_DIR):
        return 0
    for name in os.listdir(BACKUP_DIR):
        if not name.startswith("workspace-"):
            continue
        p = os.path.join(BACKUP_DIR, name)
        try:
            items.append((os.path.getmtime(p), p))
        except OSError:
            continue
    items.sort(reverse=True)
    removed = 0
    for _ts, p in items[max(1, keep):]:
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def list_backups() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not os.path.isdir(BACKUP_DIR):
        return out
    for name in sorted(os.listdir(BACKUP_DIR), reverse=True):
        if not name.startswith("workspace-"):
            continue
        p = os.path.join(BACKUP_DIR, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"name": name, "path": p, "ts": st.st_mtime,
                    "bytes": st.st_size})
    return out


# =====================================================================
# OZELLIK 12 - Enerji tasarrufu profilleri
# =====================================================================

PROFILES: Dict[str, Dict[str, Any]] = {
    "pil": {
        "label": "Pil",
        "ctx": 4096,
        "orb": "off",
        "worker": "paused",
        "desc": "Cekirdek kapali, isci bekletilir, baglam 4K. Pil omrune onem verir.",
    },
    "balanced": {
        "label": "Dengeli",
        "ctx": 16384,
        "orb": "off",
        "worker": "active",
        "desc": "Varsayilan. Sohbet hizli, isci aktif, 16K baglam.",
    },
    "max": {
        "label": "Maksimum",
        "ctx": 16384,
        "orb": "3d",
        "worker": "active",
        "desc": "3B cekirdek acilir, isci hizli. CPU yuku artar.",
    },
}

PROFILE_ORDER = ["pil", "balanced", "max"]


def profile_options() -> List[Dict[str, Any]]:
    out = []
    for key in PROFILE_ORDER:
        p = dict(PROFILES[key])
        p["id"] = key
        out.append(p)
    return out


def profile_info(key: str) -> Dict[str, Any]:
    key = (key or "").strip().lower()
    if key not in PROFILES:
        key = "balanced"
    p = dict(PROFILES[key])
    p["id"] = key
    return p


def next_profile(key: str) -> str:
    key = (key or "balanced").strip().lower()
    if key not in PROFILE_ORDER:
        return "balanced"
    i = PROFILE_ORDER.index(key)
    return PROFILE_ORDER[(i + 1) % len(PROFILE_ORDER)]


# =====================================================================
# OZELLIK 14 - Proje sablonlari (scaffold)
# =====================================================================

def list_templates() -> List[Dict[str, Any]]:
    """Kullanilabilir sablonlari listeler."""
    out: List[Dict[str, Any]] = []
    if not os.path.isdir(TEMPLATES_DIR):
        return out
    for name in sorted(os.listdir(TEMPLATES_DIR)):
        d = os.path.join(TEMPLATES_DIR, name)
        if not os.path.isdir(d):
            continue
        files: List[str] = []
        for dirpath, dirnames, filenames in os.walk(d):
            dirnames[:] = [x for x in dirnames if x != "__pycache__"]
            for fn in filenames:
                if fn.endswith(".pyc"):
                    continue
                rel = os.path.relpath(os.path.join(dirpath, fn), d)
                files.append(rel.replace("\\", "/"))
        desc = ""
        readme = os.path.join(d, "README.md")
        if os.path.isfile(readme):
            try:
                with open(readme, "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        line = line.strip()
                        if line and not line.startswith("#"):
                            desc = line
                            break
            except Exception:
                pass
        out.append({"id": name, "name": _pretty(name), "desc": desc,
                    "files": sorted(files)})
    return out


def _pretty(slug: str) -> str:
    return " ".join(w.capitalize() for w in str(slug).replace("_", "-").split("-"))


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", str(text)).strip("-").lower()
    return s or "proje"


def scaffold_template(template_id: str, proje_adi: str,
                     folder: str = "") -> Dict[str, Any]:
    """Sablonu workspace/ altina kopyalar; {{proje_adi}} degiskenini degistirir."""
    template_id = (template_id or "").strip()
    src = os.path.join(TEMPLATES_DIR, template_id)
    if not os.path.isdir(src):
        return {"ok": False, "error": "Sablon bulunamadi: " + template_id}
    name = (proje_adi or "").strip() or _pretty(template_id)
    folder = (folder or "").strip() or _slug(name)
    try:
        rel = _norm_rel(folder)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    dest = os.path.join(safety.WORKSPACE, rel.replace("/", os.sep))
    if not safety.path_allowed(dest):
        return {"ok": False, "error": "Guvenlik: hedef workspace disinda."}
    if os.path.exists(dest) and os.listdir(dest):
        return {"ok": False, "error": "Hedef klasor bos degil: " + rel}
    written: List[str] = []
    try:
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [x for x in dirnames if x != "__pycache__"]
            for fn in filenames:
                if fn.endswith(".pyc"):
                    continue
                s = os.path.join(dirpath, fn)
                rel_file = os.path.relpath(s, src)
                d = os.path.join(dest, rel_file)
                os.makedirs(os.path.dirname(d), exist_ok=True)
                try:
                    with open(s, "r", encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                except Exception:
                    shutil.copy2(s, d)
                    written.append(rel_file.replace("\\", "/"))
                    continue
                text = text.replace("{{proje_adi}}", name)
                text = text.replace("{{proje_slug}}", _slug(name))
                with open(d, "w", encoding="utf-8") as fh:
                    fh.write(text)
                written.append(rel_file.replace("\\", "/"))
    except Exception as exc:
        return {"ok": False, "error": "Sablon olusturulamadi: " + str(exc)}
    return {"ok": True, "path": dest, "name": name, "files": sorted(written)}


# =====================================================================
# OZELLIK 15 - Yerel test kosucusu
# =====================================================================

def _python_exe() -> str:
    """Calsirilabilir python yolu (frozen exe modunda sys.executable yanlis)."""
    for cand in ("python", "python3"):
        p = shutil.which(cand)
        if p:
            return p
    return sys.executable


def _has_pytest() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("pytest") is not None
    except Exception:
        return False


def run_tests(rel_path: str = ".") -> Dict[str, Any]:
    """workspace/ icinde pytest (yoksa unittest) calistirir."""
    try:
        rel = _norm_rel(rel_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if rel == ".":
        target = safety.WORKSPACE
    else:
        target = os.path.join(safety.WORKSPACE, rel.replace("/", os.sep))
    if not safety.path_allowed(target):
        return {"ok": False, "error": "Guvenlik: test klasoru workspace disinda."}
    if not os.path.isdir(target):
        return {"ok": False, "error": "Klasor bulunamadi: " + rel}

    if _has_pytest():
        cmd = [_python_exe(), "-m", "pytest", rel, "-q", "--no-header", "-p", "no:cacheprovider"]
        runner = "pytest"
    else:
        cmd = [_python_exe(), "-m", "unittest", "discover", "-v", "-s", rel]
        runner = "unittest"

    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=safety.WORKSPACE, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=TEST_TIMEOUT)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Test kosucusu zaman asimina ugradi (%d sn)." % TEST_TIMEOUT}
    except Exception as exc:
        return {"ok": False, "error": "Test kosucusu baslatilamadi: " + str(exc)}

    output = ((proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")).strip()
    if len(output) > 8000:
        output = output[:8000] + "\n... (cikti kisaltildi)"
    st = _parse_test_output(output, runner)
    st.update({"ok": True, "runner": runner, "output": output,
               "exit_code": proc.returncode,
               "ms": int((time.time() - t0) * 1000),
               "path": rel})
    return st


def _parse_test_output(output: str, runner: str) -> Dict[str, Any]:
    """Test ciktisindan gecen/kalan/hatali sayilarini cikarir."""
    passed = failed = errors = skipped = 0
    summary = ""
    if runner == "pytest":
        m = re.search(r"(\d+)\s+passed", output)
        if m:
            passed = int(m.group(1))
        m = re.search(r"(\d+)\s+failed", output)
        if m:
            failed = int(m.group(1))
        m = re.search(r"(\d+)\s+error", output)
        if m:
            errors = int(m.group(1))
        m = re.search(r"(\d+)\s+skipped", output)
        if m:
            skipped = int(m.group(1))
        line = re.search(r"^(=+ .*? =+)$", output, re.M)
        summary = line.group(1).strip("= ") if line else ""
    else:
        m = re.search(r"Ran\s+(\d+)\s+tests", output)
        if m:
            passed = int(m.group(1))
        m = re.search(r"failures=(\d+)", output)
        if m:
            failed = int(m.group(1))
        m = re.search(r"errors=(\d+)", output)
        if m:
            errors = int(m.group(1))
        m = re.search(r"skipped=(\d+)", output)
        if m:
            skipped = int(m.group(1))
        line = re.search(r"^(OK|FAILED.*)$", output, re.M)
        summary = line.group(1).strip() if line else ""
    if not summary:
        summary = "%d gecti, %d kaldi, %d hatali" % (passed, failed, errors)
    return {"passed": passed, "failed": failed, "errors": errors,
            "skipped": skipped, "summary": summary}


# =====================================================================
# OZELLIK 16 - Bagimlilik + kullanilmayan import denetleyici
# =====================================================================

# python 3.8 uyumu: match desenleri yoksa bos tuple -> isinstance her zaman False
_MATCH_AS = getattr(ast, "MatchAs", ())
_MATCH_STAR = getattr(ast, "MatchStar", ())
_MATCH_MAPPING = getattr(ast, "MatchMapping", ())


def _target_names(target: Any) -> set:
    """Bir atama / for / with hedefinden baglanan isimleri toplar."""
    out = set()
    if target is None:
        return out
    if isinstance(target, ast.Name):
        out.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for el in target.elts:
            out |= _target_names(el)
    elif isinstance(target, ast.Starred):
        out |= _target_names(target.value)
    return out


def _collect_bindings(tree: ast.AST) -> set:
    """Modul icinde baglanan tum isimler (parametre, dongu, with, except, walrus...)."""
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                bound |= _target_names(t)
        elif isinstance(node, ast.AnnAssign):
            bound |= _target_names(node.target)
        elif isinstance(node, ast.AugAssign):
            bound |= _target_names(node.target)
        elif isinstance(node, ast.NamedExpr):
            bound |= _target_names(node.target)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            bound |= _target_names(node.target)
        elif isinstance(node, ast.comprehension):
            bound |= _target_names(node.target)
        elif isinstance(node, ast.withitem):
            bound |= _target_names(node.optional_vars)
        elif isinstance(node, ast.ExceptHandler):
            if node.name:
                bound.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound |= set(node.names)
        elif isinstance(node, _MATCH_AS) and getattr(node, "name", None):
            bound.add(node.name)
        elif isinstance(node, _MATCH_STAR) and getattr(node, "name", None):
            bound.add(node.name)
        elif isinstance(node, _MATCH_MAPPING) and getattr(node, "rest", None):
            bound.add(node.rest)
    return bound


def lint_project(path: str = ".") -> Dict[str, Any]:
    """AST tabanli statik analiz: kullanilmayan/eksik/dongusel/cift import."""
    try:
        rel = _norm_rel(path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if rel == ".":
        root = safety.WORKSPACE
    else:
        root = os.path.join(safety.WORKSPACE, rel.replace("/", os.sep))
    if not safety.path_allowed(root):
        return {"ok": False, "error": "Guvenlik: klasor workspace disinda."}
    if not os.path.isdir(root):
        return {"ok": False, "error": "Klasor bulunamadi: " + rel}

    files: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in ("__pycache__", ".git", ".venv", "venv", "node_modules")]
        for fn in filenames:
            if fn.endswith(".py"):
                files.append(os.path.join(dirpath, fn))
    files.sort()

    issues: List[Dict[str, Any]] = []
    module_names = set()
    for f in files:
        module_names.add(os.path.splitext(os.path.basename(f))[0])

    graph: Dict[str, List[str]] = {}
    for f in files:
        mod = os.path.splitext(os.path.basename(f))[0]
        rel_file = os.path.relpath(f, root).replace("\\", "/")
        try:
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                src = fh.read()
            tree = ast.parse(src, filename=f)
        except SyntaxError as exc:
            issues.append({"file": rel_file, "line": exc.lineno or 0,
                           "kind": "syntax_error",
                           "msg": "Sozdizimi hatasi: " + str(exc.msg)})
            continue
        except Exception as exc:
            issues.append({"file": rel_file, "line": 0, "kind": "read_error",
                           "msg": str(exc)[:120]})
            continue

        imported: Dict[str, Dict[str, Any]] = {}
        used = set()
        used_lines: Dict[str, int] = {}
        defined = set()
        local_imports: List[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
                if isinstance(node.ctx, ast.Load) and node.id not in used_lines:
                    used_lines[node.id] = node.lineno
            elif isinstance(node, ast.Attribute):
                n = node
                while isinstance(n, ast.Attribute):
                    n = n.value
                if isinstance(n, ast.Name):
                    used.add(n.id)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defined.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        defined.add(t.id)

            if isinstance(node, ast.Import):
                for alias in node.names:
                    bound = alias.asname or alias.name.split(".")[0]
                    imported[bound] = {"module": alias.name, "line": node.lineno,
                                       "name": alias.name}
                    local_imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    bound = alias.asname or alias.name
                    imported[bound] = {"module": mod or ".", "line": node.lineno,
                                       "name": alias.name}
                    if mod:
                        local_imports.append(mod.split(".")[0])

        defined |= _collect_bindings(tree)

        # ayni modul iki kez import edilmis mi
        seen_modules: Dict[str, int] = {}
        for name, info in imported.items():
            key = info["module"]
            seen_modules[key] = seen_modules.get(key, 0) + 1
        for key, cnt in seen_modules.items():
            if cnt > 1:
                issues.append({"file": rel_file, "line": imported[
                    next(k for k, v in imported.items() if v["module"] == key)]["line"],
                    "kind": "duplicate_import",
                    "msg": "'%s' birden fazla kez import edilmis." % key})

        # kullanilmayan import
        for name, info in imported.items():
            if name == "*":
                continue
            if name not in used:
                issues.append({"file": rel_file, "line": info["line"],
                               "kind": "unused_import",
                               "msg": "'%s' import edilmis ama kullanilmiyor." % name})

        # eksik import (NameError riski)
        import builtins
        builtin_names = set(dir(builtins))
        for name in sorted(used):
            if name in imported or name in defined or name in builtin_names:
                continue
            if name.startswith("_"):
                continue
            issues.append({"file": rel_file, "line": used_lines.get(name, 0),
                           "kind": "missing_import",
                           "msg": "'%s' kullaniliyor ama import/defined degil (NameError riski)." % name})

        graph[mod] = [m for m in local_imports if m in module_names and m != mod]

    for cyc in _find_cycles(graph):
        issues.append({"file": cyc[0], "line": 0, "kind": "circular_import",
                       "msg": "Dongusel import: " + " -> ".join(cyc + [cyc[0]])})

    counts: Dict[str, int] = {}
    for i in issues:
        counts[i["kind"]] = counts.get(i["kind"], 0) + 1
    return {"ok": True, "issues": issues,
            "summary": {"files": len(files),
                        "unused": counts.get("unused_import", 0),
                        "missing": counts.get("missing_import", 0),
                        "circular": counts.get("circular_import", 0),
                        "duplicate": counts.get("duplicate_import", 0),
                        "syntax": counts.get("syntax_error", 0)},
            "path": rel}


def _find_cycles(graph: Dict[str, List[str]]) -> List[List[str]]:
    cycles: List[List[str]] = []
    seen = set()
    stack: List[str] = []

    def visit(node: str) -> None:
        if node in stack:
            i = stack.index(node)
            cyc = stack[i:]
            key = tuple(sorted(cyc))
            if key not in seen:
                seen.add(key)
                cycles.append(cyc)
            return
        if node in seen:
            return
        stack.append(node)
        for nxt in graph.get(node, []):
            visit(nxt)
        stack.pop()
        seen.add(node)

    for n in list(graph.keys()):
        visit(n)
    return cycles


# =====================================================================
# OZELLIK 18 - Turkce yazim denetimi
# =====================================================================

# Sik yapilan hatalar: yanlis yazim -> dogru yazim
COMMON_ERRORS: Dict[str, str] = {
    "soyle": "söyle", "soyler": "söyler", "yazilmis": "yazılmış",
    "yazili": "yazılı", "yazilir": "yazılır", "olculdu": "ölçüldü",
    "olculur": "ölçülür", "olcer": "ölçer", "sehir": "şehir",
    "acik": "açık", "acilan": "açılan", "aciklama": "açıklama",
    "kucuk": "küçük", "buyuk": "büyük", "guzel": "güzel",
    "guclu": "güçlü", "gucu": "gücü", "mumkun": "mümkün",
    "olustur": "oluştur", "olusturulur": "oluşturulur",
    "olusturma": "oluşturma", "sec": "seç", "secilen": "seçilen",
    "secim": "seçim", "gorunur": "görünür", "gorulur": "görülür",
    "anlasma": "anlaşma", "anlas": "anlaş", "bilesen": "bileşen",
    "bilesik": "bileşik", "tani": "tanı", "yakin": "yakın",
    "genc": "genç", "karin": "karın", "ozel": "özel",
    "ozgun": "özgün", "sifir": "sıfır", "tasi": "taşı",
    "tasin": "taşın", "tesekkur": "teşekkür", "lutfen": "lütfen",
    "hayir": "hayır", "islem": "işlem", "islemi": "işlemi",
    "islemler": "işlemler", "sekil": "şekil", "acili": "açılı",
    "baglanir": "bağlanır", "kapanir": "kapanır", "menusu": "menüsü",
    "anlik": "anlık", "iletisim": "iletişim", "siklama": "sıklama",
    "siklar": "sıklar", "sikligi": "sıklığı", "komsu": "komşu",
    "komsuluk": "komşuluk", "zamaninda": "zamanında", "zamaninda": "zamanında",
    "tamamini": "tamamını", "tamamini": "tamamını", "burda": "burada",
    "baska": "başka", "bastan": "baştan", "cogu": "çoğu", "cok": "çok",
    "hic": "hiç", "hicbir": "hiçbir", "ornegin": "örneğin",
    "sebeb": "sebep", "karsi": "karşı", "karsilastir": "karşılaştır",
    "artik": "artık", "nasil": "nasıl", "kim": "kim", "hangi": "hangi",
    "dogru": "doğru", "degil": "değil", "duzgun": "düzgün",
    "icinde": "içinde", "disinda": "dışında", "birsey": "bir şey",
    "kisi": "kişi", "iliski": "ilişki", "calis": "çalış",
    "calisiyor": "çalışıyor", "yazilim": "yazılım", "gorev": "görev",
    "gorunum": "görünüm", "goster": "göster", "acilis": "açılış",
    "baglan": "bağlan", "baglanti": "bağlantı", "siparis": "sipariş",
    "kayit": "kayıt", "sifre": "şifre", "kullanici": "kullanıcı",
    "cerez": "çerez", "giris": "giriş", "cikis": "çıkış",
    "baslangic": "başlangıç", "baslik": "başlık", "sonuc": "sonuç",
    "satir": "satır", "karsilastirma": "karşılaştırma", "asagi": "aşağı",
    "yukari": "yukarı", "iceri": "içeri", "disari": "dışarı",
    "tamamlandi": "tamamlandı", "basladi": "başladı", "gonderildi": "gönderildi",
    "alindi": "alındı", "kaldi": "kaldı", "zamanlayici": "zamanlayıcı",
    "duzgun": "düzgün", "dogrun": "doğru", "dogru": "doğru",
    "degil": "değil", "değil": "değil", "icinde": "içinde",
    "disinda": "dışında", "disinda": "dışında", "birsey": "bir şey",
    "seyler": "şeyler", "seyin": "şeyin", "kisi": "kişi", "kisiler": "kişiler",
    "iliski": "ilişki", "calisiyor": "çalışıyor", "calis": "çalış",
    "yazilim": "yazılım", "yazilimi": "yazılımı", "programlama": "programlama",
    "gorev": "görev", "gorevi": "görevi", "gorevler": "görevler",
    "ozellik": "özellik", "ozellikler": "özellikler", "ozellikleri": "özellikleri",
    "ekran": "ekran", "gorunum": "görünüm", "goster": "göster",
    "gosterir": "gösterir", "gosterme": "gösterme", "gosteriyor": "gösteriyor",
    "acilis": "açılış", "acilan": "açılan", "acilis": "açılış",
    "kapat": "kapat", "kapatma": "kapatma", "baglan": "bağlan",
    "baglanti": "bağlantı", "baglanma": "bağlanma", "baglanilan": "bağlanılan",
    "sistem": "sistem", "siparis": "sipariş", "siparisler": "siparişler",
    "kayit": "kayıt", "kayitlar": "kayıtlar", "kaydet": "kaydet",
    "silme": "silme", "temizle": "temizle", "sifrela": "şifrele",
    "sifre": "şifre", "sifresi": "şifresi", "sifreleme": "şifreleme",
    "kullanici": "kullanıcı", "kullanicilar": "kullanıcılar",
    "kullanicinin": "kullanıcının", "kullaniciya": "kullanıcıya",
    "cerez": "çerez", "oturum": "oturum", "zaman": "zaman",
    "zamanlama": "zamanlama", "zamanlayici": "zamanlayıcı",
    "rapor": "rapor", "raporu": "raporu", "ozet": "özet",
    "ozeti": "özeti", "ozetle": "özetle", "bilgi": "bilgi",
    "giris": "giriş", "cikis": "çıkış", "baslangic": "başlangıç",
    "baslik": "başlık", "basliklar": "başlıklar", "sonuc": "sonuç",
    "sonuclar": "sonuçlar", "bulgu": "bulgu", "bulgular": "bulgular",
    "sefer": "sefer", "seferler": "seferler", "numara": "numara",
    "tablo": "tablo", "sutun": "sütun", "satir": "satır",
    "satirlar": "satırlar", "metin": "metin", "metinler": "metinler",
    "nerede": "nerede", "ne": "ne", "neden": "neden", "nasil": "nasıl",
    "nasilsin": "nasılsın", "kim": "kim", "hangi": "hangi",
    "burda": "burada", "orada": "orada", "buradaki": "buradaki",
    "seye": "şeye", "seyler": "şeyler", "asagi": "aşağı",
    "yukari": "yukarı", "iceri": "içeri", "disari": "dışarı",
    "tamamlandi": "tamamlandı", "basladi": "başladı", "bitti": "bitti",
    "gonderildi": "gönderildi", "gonder": "gönder", "gonderir": "gönderir",
    "alindi": "alındı", "kaldi": "kaldı", "dogru": "doğru",
    "bastan": "baştan", "baska": "başka", "cogu": "çoğu",
    "cok": "çok", "az": "az", "fazla": "fazla", "herkes": "herkes",
    "hic": "hiç", "hicbir": "hiçbir", "sadece": "sadece",
    "ozellikle": "özellikle", "mesela": "mesela", "ornegin": "örneğin",
    "ozellik": "özellik", "sebeb": "sebep", "sebebi": "sebebi",
    "sonucu": "sonucu", "karsilastir": "karşılaştır",
    "karsilastirma": "karşılaştırma", "artik": "artık",
    "kac": "kaç", "nasil": "nasıl", "baska": "başka",
}

# Sik kullanilan dogru kelimeler (sozluk)
COMMON_WORDS = set("""
acik adim adres agar ama ancak arac arada art arda asagida aslinda
atanmis bagimli baglam bakmak basta bazen benim beri beklemek bilgi
bildirim bin bir biraz biri birkac birsey birkisi biz bize bolum
boyle buyuk cok daha dahi de defter degil diye diger dikkat dosya
dosyalar durum dusuk dusuyor edilecek eden ederek eger en eski
en fazla engel etmek fakat falan gibi hangi hatta hem henuz
her sey hic icin icinde idi ilk ise islem isteniyor istenildi
iyi kadar kendi ki kod kontrol kopyala kullanim kullanan kullanimi
kullanilir kumeler mesaj metin misal muhtemelen muhimmis nasil
ne yeni neden nerede nereye nokta oldu olmasi olsa olsun olur
onay onceden onemli ozellik ozellikler ozet parca para performans
platforma problemsiz program proje projenin proper property resim
resmi rol saniye sayfa sayiyla sefer sessiz sik siklama son sonra
suresi surumu sistem sistemi sorgu tablo takip tamam tamamen temp
test tiklanan tip topla toplam tuzuk ucuz var vardi ve veya
veri verilen versiyon web webgl widget yeni yeni yil zaman zamanda
zarif anlatim baglam baglantilar basinda belki benimki biraz calis
calisma calisti calistir canda cikan cikis cizdir coktan
degil degismek deneme diye dogrula dosyalama dusundum edilen
eklemek ekran emin en fazla gerek gorunuyor hangisi haric
herhangi ilk istek iste istenmesi isteyerek kadar kacir
kaldirildi kapatildi karsi kayit kodlar kolay kullanim
liste mesela migren misim olmamis ozetlemeye ozellikle ozgune
proje sorunu suna takil takili tara testi tespit tik tiklanan
tuzunen ucu var yana yeni yeni nesne not
""".split())

STOPWORDS = set("""
acaba alti ama ancak artki asla aslinda az bazi belki ben benden
beni benim beri bekle bir biri birkac birse biz bizden bize bu
buna bunlar bunu bunun burada cok cunku da daha de defa diye dolayı
dolayi eger en fakat gibi hem henuz hep hepsi her hic icin ile
ise kez ki kim mi mu mu nasil ne neden nerde nerede nereye niye
niçin o sanki sanki sen senden seni senin siz sizden sizi sizin
su tum ve veya ya yani yine
""".split())


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def spellcheck(text: str) -> Dict[str, Any]:
    """Yerel yazim denetimi: yaygin hatalar + sozluk + Levenshtein."""
    text = text or ""
    issues: List[Dict[str, Any]] = []
    checked = 0
    seen = set()
    for raw in re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü']+", text):
        word = raw.strip("'")
        if len(word) < 3:
            continue
        checked += 1
        low = word.lower()
        if low in seen:
            continue
        seen.add(low)
        if low in COMMON_ERRORS:
            issues.append({"word": word, "suggestion": COMMON_ERRORS[low],
                           "kind": "typo", "pos": text.find(word)})
            continue
        if low in COMMON_WORDS or low in STOPWORDS:
            continue
        # ASCII harflerle yazilmis Turkce kelime (c->c, g->g, s->s ...)
        fixed = _ascii_to_turkish(low)
        if fixed != low and (fixed in COMMON_WORDS
                              or fixed in COMMON_ERRORS.values()
                              or fixed.lower() in COMMON_ERRORS):
            issues.append({"word": word, "suggestion": fixed,
                           "kind": "typo", "pos": text.find(word)})
            continue
        cand = _nearest_turkish(low)
        if cand:
            issues.append({"word": word, "suggestion": cand,
                           "kind": "typo", "pos": text.find(word)})
            continue
        # Emin olunmayan kelimeler sessizce gecilir (yanlis pozitiv olmasin).
    return {"ok": True, "issues": issues, "count": len(issues),
            "checked": checked}


def _ascii_to_turkish(word: str) -> str:
    """ASCII harfleri Turkce harflere cevirir (c->c, g->g, s->s, u->u, o->o)."""
    m = {"c": "ç", "C": "Ç", "g": "ğ", "G": "Ğ", "s": "ş", "S": "Ş",
         "u": "ü", "U": "Ü", "o": "ö", "O": "Ö"}
    return "".join(m.get(ch, ch) for ch in word)


def _nearest_turkish(word: str) -> str:
    """Sozlukteki en yakin kelime. Sadece mesafe 1 (emin) onerileri verir."""
    if len(word) < 4:
        return ""
    best = ""
    best_d = 2
    for cand in COMMON_WORDS:
        if abs(len(cand) - len(word)) > 1:
            continue
        d = _levenshtein(word, cand)
        if d < best_d:
            best_d = d
            best = cand
    return best


# =====================================================================
# OZELLIK 22 - Hafif gorev zamanlayici
# =====================================================================

SCHED_ACTIONS: Dict[str, str] = {
    "backup_workspace": "Workspace yedegi al",
    "daily_report": "Gunluk rapor olustur",
    "log_disk": "Disk kullanimini kaydet",
    "cleanup_versions": "Eski surumleri temizle",
}


def _sched_ids(memory) -> List[str]:
    try:
        raw = memory.get_setting("schedule.ids", "[]")
        ids = json.loads(raw)
        return list(ids) if isinstance(ids, list) else []
    except Exception:
        return []


def _save_sched_ids(memory, ids: List[str]) -> None:
    memory.set_setting("schedule.ids", json.dumps(ids))


def scheduler_items(memory) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sid in _sched_ids(memory):
        raw = memory.get_setting("schedule." + sid, "")
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except Exception:
            continue
        item.setdefault("id", sid)
        item["label"] = SCHED_ACTIONS.get(item.get("action", ""),
                                        item.get("action", ""))
        out.append(item)
    out.sort(key=lambda x: (x.get("name") or "").lower())
    return out


def add_schedule(memory, name: str, interval_min: Any, action: str,
                 args: str = "") -> Dict[str, Any]:
    action = (action or "").strip()
    if action not in SCHED_ACTIONS:
        return {"ok": False,
                "error": "Bilinmeyen gorev. Secenekler: " + ", ".join(SCHED_ACTIONS)}
    try:
        interval_min = int(interval_min)
    except Exception:
        return {"ok": False, "error": "Aralik sayi olmali."}
    if interval_min < 1:
        return {"ok": False, "error": "Aralik en az 1 dakika olmali."}
    now = time.time()
    sid = "sch_" + time.strftime("%H%M%S") + "_%03d" % (int(now * 1000) % 1000)
    item = {"id": sid,
            "name": (name or "").strip() or SCHED_ACTIONS[action],
            "interval_min": interval_min,
            "action": action,
            "args": args or "",
            "last_run": 0,
            "next_run": now + interval_min * 60,
            "enabled": True}
    memory.set_setting("schedule." + sid, json.dumps(item))
    ids = _sched_ids(memory)
    ids.append(sid)
    _save_sched_ids(memory, ids)
    return {"ok": True, "id": sid, "item": item}


def remove_schedule(memory, sid: str) -> bool:
    ids = _sched_ids(memory)
    if sid not in ids:
        return False
    ids.remove(sid)
    _save_sched_ids(memory, ids)
    try:
        memory.set_setting("schedule." + str(sid), "")
    except Exception:
        pass
    return True


def due_schedules(memory, now: Optional[float] = None) -> List[Dict[str, Any]]:
    now = now if now is not None else time.time()
    out: List[Dict[str, Any]] = []
    for item in scheduler_items(memory):
        if not item.get("enabled", True):
            continue
        if float(item.get("next_run") or 0) <= now:
            out.append(item)
    return out


def run_schedule(memory, item: Dict[str, Any]) -> Dict[str, Any]:
    """Gorevi calistirir ve bir sonraki zamani ilerletir."""
    action = item.get("action", "")
    result: Dict[str, Any] = {"ok": True, "action": action}
    try:
        if action == "backup_workspace":
            result = backup_workspace()
        elif action == "daily_report":
            import features
            result = features.daily_report(True)
        elif action == "log_disk":
            usage = shutil.disk_usage(JARVIS_ROOT)
            payload = {"ts": time.time(),
                       "free_gb": round(usage.free / 1073741824, 2),
                       "used_gb": round(usage.used / 1073741824, 2),
                       "total_gb": round(usage.total / 1073741824, 2)}
            memory.set_setting("log.disk", json.dumps(payload))
            result = {"ok": True, "detail": payload}
        elif action == "cleanup_versions":
            removed = 0
            if os.path.isdir(VERSIONS_ROOT):
                for dirpath, _dirnames, _files in os.walk(VERSIONS_ROOT):
                    rel = os.path.relpath(dirpath, VERSIONS_ROOT).replace("\\", "/")
                    removed += _prune_versions(rel, 5)
            result = {"ok": True, "removed": removed}
        else:
            result = {"ok": False, "error": "Bilinmeyen gorev: " + str(action)}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    try:
        item["last_run"] = time.time()
        item["next_run"] = time.time() + int(item.get("interval_min", 60)) * 60
        memory.set_setting("schedule." + str(item.get("id", "")), json.dumps(item))
    except Exception:
        pass
    return result
