
"""Faz 2 ozellikleri icin uctan uca test (8 ozellik / 14 kriter).

    python tools\test-phase2.py

Uygulama ayakta olmali (http://127.0.0.1:8000).
Onay gerektiren islemler (geri alma, test kosucusu) API uzerinden
onaylanir; boylece tam guvenlik akisi test edilir.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

BASE = os.environ.get("JARVIS_URL", "http://127.0.0.1:8000")
results = []


def get(path):
    req = urllib.request.Request(BASE + path)
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def post(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def approve(cid, ok=True):
    return post("/api/approve", {"id": cid, "approved": bool(ok)})


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("  GECTI  " if ok else "  KALDI  ") + name + ((" :: " + detail) if detail else ""))
    return bool(ok)


def _temizle_test_klasorleri():
    """Test klasorlerini onceki kosudan kalanlari siler.

    Boylece test arka arkaya tekrar calistirilabilir olur
    (sablon olusturma dolu klasor uzerine yazmaz).
    """
    import shutil
    for ad in ("faz2-test-projesi", "faz2-testi"):
        for yol in (os.path.join(ROOT, "workspace", ad),
                    os.path.join(ROOT, "workspace", ".versions", ad)):
            if os.path.isdir(yol):
                shutil.rmtree(yol, ignore_errors=True)


def main() -> int:
    print("=" * 70)
    print("JARVIS FAZ 2 TESTI")
    print("=" * 70)
    _temizle_test_klasorleri()

    # 1) Enerji profilleri
    try:
        d = get("/api/profile")
        ok = d.get("profile") in ("pil", "balanced", "max") and len(d.get("options", [])) == 3
        p2 = post("/api/profile", {"profile": "pil"})
        p3 = post("/api/profile", {"profile": "balanced"})
        ok = ok and p2.get("profile") == "pil" and p2.get("ctx") == 4096
        ok = ok and p3.get("profile") == "balanced" and p3.get("ctx") == 16384
        check("1) /api profil ucu (pil/dengeli/maksimum)", ok,
              "aktif=%s secenek=%d" % (d.get("profile"), len(d.get("options", []))))
    except Exception as exc:
        check("1) /api profil ucu", False, str(exc)[:70])

    # 2) Proje sablonlari
    try:
        d = get("/api/templates")
        items = d.get("items") or []
        ok = len(items) >= 4 and all(i.get("files") for i in items)
        check("2) /api/templates sablon listesi", ok,
              "%d sablon: %s" % (len(items), ", ".join(i.get("id", "") for i in items)))
    except Exception as exc:
        check("2) /api/templates sablon listesi", False, str(exc)[:70])

    # 3) Sablon ile proje olusturma
    try:
        folder = "faz2-test-projesi"
        d = post("/api/templates/scaffold",
                 {"template": "cli-tool", "name": "Deneme Projesi", "folder": folder})
        made = os.path.join(ROOT, "workspace", folder, "main.py")
        content = ""
        if os.path.isfile(made):
            with open(made, "r", encoding="utf-8") as fh:
                content = fh.read()
        ok = d.get("ok") and "{{proje_adi}}" not in content and "Deneme Projesi" in content
        check("3) /api/templates/scaffold proje olusturma", ok,
              "%s -> %s" % (d.get("path", "-"), "degisken degisti" if ok else "hata"))
    except Exception as exc:
        check("3) /api/templates/scaffold proje olusturma", False, str(exc)[:70])

    # 4) Yazma once surum alma (safety seviyesi)
    try:
        import safety
        rel = "faz2-test-projesi/surum-test.py"
        safety.write_file(rel, "def a():\n    return 1\n")
        safety.edit_file(rel, "return 1", "return 2")
        vers = get("/api/versions?path=" + urllib.parse.quote(rel))
        check("4) yazma once otomatik surum alma", (vers.get("count") or 0) >= 1,
              "%d surum" % (vers.get("count") or 0))
    except Exception as exc:
        check("4) yazma once otomatik surum alma", False, str(exc)[:70])

    # 5) Surum listesi + diff
    try:
        rel = "faz2-test-projesi/surum-test.py"
        vers = get("/api/versions?path=" + urllib.parse.quote(rel))
        items = vers.get("items") or []
        ok = len(items) >= 1 and "id" in items[0] and "ts" in items[0]
        detail = "%d surum" % len(items)
        if items:
            df = get("/api/versions/diff?path=" + urllib.parse.quote(rel) +
                     "&version=" + urllib.parse.quote(items[0]["id"]))
            ok = ok and df.get("ok") and len(df.get("rows") or []) > 0
            detail += ", diff %d satir" % len(df.get("rows") or [])
        check("5) /api/versions listesi ve surum diff", ok, detail)
    except Exception as exc:
        check("5) /api/versions listesi ve surum diff", False, str(exc)[:70])

    # 6) Geri alma (onay gerekli)
    try:
        rel = "faz2-test-projesi/surum-test.py"
        vers = get("/api/versions?path=" + urllib.parse.quote(rel))
        items = vers.get("items") or []
        made = os.path.join(ROOT, "workspace", rel.replace("/", os.sep))
        with open(made, "r", encoding="utf-8") as fh:
            before = fh.read()
        rq = post("/api/versions/restore",
                  {"path": os.path.join(ROOT, "workspace", rel.replace("/", os.sep)),
                   "version": items[0]["id"]})
        card = rq.get("approval_card") or {}
        appr = approve(rq.get("approval_id", ""), True)
        time.sleep(0.4)
        with open(made, "r", encoding="utf-8") as fh:
            after = fh.read()
        ok = bool(rq.get("approval_id")) and appr.get("ok") and after != before
        check("6) geri alma onay akisi (surum geri yuklendi)", ok,
              "onay=%s icerik degisti=%s" % (rq.get("approval_id", "-"), after != before))
    except Exception as exc:
        check("6) geri alma onay akisi", False, str(exc)[:70])

    # 7) Workspace yedegi
    try:
        d = post("/api/backup/workspace", {"keep": 14})
        lst = get("/api/backup/list")
        names = [i.get("name", "") for i in (lst.get("items") or [])]
        ok = d.get("ok") and os.path.isfile(d.get("path", "")) and any(
            n.startswith("workspace-") for n in names)
        check("7) /api/backup/workspace otomatik yedek", ok,
              "%s (%s dosya, %s bayt)" % (d.get("name", "-"), d.get("files"), d.get("bytes")))
    except Exception as exc:
        check("7) /api/backup/workspace otomatik yedek", False, str(exc)[:70])

    # 8) Bagimlilik / kullanilmayan import denetleyici
    try:
        d = get("/api/lint?path=.")
        s = d.get("summary") or {}
        kinds = set(i.get("kind") for i in (d.get("issues") or []))
        ok = d.get("ok") and "files" in s and isinstance(kinds, set)
        check("8) /api/lint bagimlilik denetleyici", ok,
              "%s dosya, unused=%s missing=%s circular=%s"
              % (s.get("files"), s.get("unused"), s.get("missing"), s.get("circular")))
    except Exception as exc:
        check("8) /api/lint bagimlilik denetleyici", False, str(exc)[:70])

    # 9) Turkce yazim denetimi
    try:
        d = post("/api/spellcheck", {"text": "bu duzgun yazilmis degil soyle"})
        issues = d.get("issues") or []
        ok = d.get("ok") and d.get("count", 0) >= 2 and all(
            i.get("suggestion") for i in issues if i.get("kind") == "typo")
        check("9) /api/spellcheck turkce yazim denetimi", ok,
              "%d bulgu: %s" % (d.get("count", 0),
                                ", ".join("%s->%s" % (i.get("word"), i.get("suggestion"))
                                          for i in issues[:4])))
    except Exception as exc:
        check("9) /api/spellcheck turkce yazim denetimi", False, str(exc)[:70])

    # 10) Gorev zamanlayici
    try:
        d = post("/api/scheduler/add",
                 {"name": "Test yedek", "interval_min": 120, "action": "backup_workspace"})
        lst = get("/api/scheduler")
        items = lst.get("items") or []
        ok = d.get("ok") and any(i.get("id") == d.get("id") for i in items)
        rm = post("/api/scheduler/remove", {"id": d.get("id", "")})
        after = get("/api/scheduler")
        ok = ok and rm.get("ok") and not any(
            i.get("id") == d.get("id") for i in (after.get("items") or []))
        check("10) /api/scheduler ekle / listele / sil", ok,
              "id=%s kalan=%d" % (d.get("id", "-"), len(after.get("items") or [])))
    except Exception as exc:
        check("10) /api/scheduler ekle / listele / sil", False, str(exc)[:70])

    # 11) Test kosucusu (onay gerekli)
    try:
        rq = post("/api/tests/run", {"path": "."})
        jid = rq.get("job", "")
        appr = approve(rq.get("approval_id", ""), True)
        result = {}
        for _ in range(40):
            time.sleep(0.5)
            result = get("/api/tests/result?job=" + urllib.parse.quote(jid))
            if result.get("done"):
                break
        ok = bool(jid) and appr.get("ok") and result.get("done") is True
        check("11) test kosucusu onay akisi", ok,
              "ozet=%s gecti=%s kaldi=%s" % (result.get("summary", "-"),
                                              result.get("passed", "-"),
                                              result.get("failed", "-")))
    except Exception as exc:
        check("11) test kosucusu onay akisi", False, str(exc)[:70])

    # 12) Profil isciyi durdurur
    try:
        post("/api/profile", {"profile": "pil"})
        st = get("/api/state")
        post("/api/profile", {"profile": "balanced"})
        ok = st.get("profile") == "pil"
        check("12) profil /api/state icinde gorunur", ok,
              "profil=%s ctx=%s" % (st.get("profile"), st.get("ctx_limit")))
    except Exception as exc:
        check("12) profil /api/state icinde gorunur", False, str(exc)[:70])

    # 13) Guvenlik: workspace disi yol reddi
    try:
        d = post("/api/templates/scaffold",
                 {"template": "cli-tool", "name": "X", "folder": "../kacis"})
        ok = not d.get("ok")
        check("13) workspace disi hedef reddedilir", ok, d.get("error", "")[:60])
    except Exception as exc:
        check("13) workspace disi hedef reddedilir", False, str(exc)[:70])

    # 14) Ozellik 4+5 birlikte: surumlu yedekleme
    try:
        vers = get("/api/versions?path=faz2-test-projesi/surum-test.py")
        baks = get("/api/backup/list")
        ok = (vers.get("count") or 0) >= 1 and len(baks.get("items") or []) >= 1
        check("14) surum gecmisi + yedek birlikte calisiyor", ok,
              "%d surum, %d yedek" % (vers.get("count", 0),
                                     len(baks.get("items") or [])))
    except Exception as exc:
        check("14) surum gecmisi + yedek birlikte calisiyor", False, str(exc)[:70])

    # test profili degistirmis olabilir; varsayilana don
    try:
        post("/api/profile", {"profile": "balanced"})
    except Exception:
        pass

    passed = sum(1 for _n, ok in results if ok)
    print()
    print("=" * 70)
    print("SONUC: %d/%d kriter gecti" % (passed, len(results)))
    print("=" * 70)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
