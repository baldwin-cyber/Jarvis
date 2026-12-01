
"""Faz 1 ozellikleri icin uctan uca test (8 ozellik / 10 kriter).

    python tools\test-phase1.py

Uygulama ayakta olmali (http://127.0.0.1:8000).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

BASE = os.environ.get("JARVIS_URL", "http://127.0.0.1:8000")
results = []


def get(path):
    req = urllib.request.Request(BASE + path)
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def post(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("  GECTI  " if ok else "  KALDI  ") + name + ((" :: " + detail) if detail else ""))
    return bool(ok)


def main() -> int:
    print("=" * 70)
    print("JARVIS FAZ 1 TESTI")
    print("=" * 70)

    # 1) Konu seridi
    try:
        d = get("/api/topics?limit=20")
        items = d.get("items") or []
        ok = len(items) > 0 and all(
            it.get("title") and it.get("count") and it.get("date") for it in items)
        check("1) /api/topics konu seridi dolu", ok,
              "%d konu, ilk: %s" % (len(items),
                                    items[0].get("title", "")[:40] if items else "-"))
    except Exception as exc:
        check("1) /api/topics konu seridi dolu", False, str(exc)[:70])

    # 2) Oturum yonetimi
    try:
        before = get("/api/sessions").get("items") or []
        new = post("/api/sessions", {"action": "create", "title": "Faz1 testi"})
        sid = new.get("id")
        act = post("/api/sessions", {"action": "activate", "id": sid})
        after = get("/api/sessions").get("items") or []
        renamed = post("/api/sessions", {"action": "rename", "id": sid, "title": "Faz1 yeniden adlandirildi"})
        dele = post("/api/sessions", {"action": "delete", "id": sid})
        post("/api/sessions", {"action": "activate", "id": 1})
        ok = (bool(sid) and act.get("active") == sid and len(after) == len(before) + 1
              and renamed.get("ok") and dele.get("ok"))
        check("2) /api/sessions olustur / adlandir / etkinlestir / sil", ok,
              "id=%s aktif=%s silinen=%s" % (sid, act.get("active"), dele.get("deleted")))
    except Exception as exc:
        check("2) /api/sessions yonetimi", False, str(exc)[:70])

    # 3) Oturum mesajlari
    try:
        d = get("/api/sessions/1/messages?limit=10")
        items = d.get("items") or []
        check("3) /api/sessions/{id}/messages", isinstance(items, list),
              "%d mesaj dondu" % len(items))
    except Exception as exc:
        check("3) /api/sessions/{id}/messages", False, str(exc)[:70])

    # 4) Yerel kod arama
    try:
        d = get("/api/code-search?q=def&limit=20")
        hits = d.get("hits") or []
        ok = d.get("ok") and isinstance(hits, list)
        check("4) /api/code-search yerel arama", ok,
              "%d dosya, %d eslesme, %s ms" % (d.get("files", 0), len(hits), d.get("ms")))
    except Exception as exc:
        check("4) /api/code-search yerel arama", False, str(exc)[:70])

    # 5) Renkli diff
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        a = os.path.join(root, "app", "safety.py")
        b = os.path.join(root, "app", "features.py")
        d = get("/api/diff?path=" + urllib.parse.quote(a) + "&other=" + urllib.parse.quote(b))
        rows = d.get("rows") or []
        st = d.get("stats") or {}
        ok = d.get("ok") and len(rows) > 0 and "added" in st
        check("5) /api/diff iki dosya karsilastirma", ok,
              "%d satir, +%s/-%s/~%s" % (len(rows), st.get("added"),
                                        st.get("removed"), st.get("changed")))
    except Exception as exc:
        check("5) /api/diff iki dosya karsilastirma", False, str(exc)[:70])

    # 6) Performans olcumleri
    try:
        d = get("/api/metrics")
        ok = d.get("cpu_pct") is not None and d.get("ram_total_mb") and d.get("disk_total_gb")
        check("6) /api/metrics cpu/ram/disk", ok,
              "cpu=%s ram=%s/%s MB disk=%s GB" % (d.get("cpu_pct"), d.get("ram_used_mb"),
                                                 d.get("ram_total_mb"), d.get("disk_used_gb")))
    except Exception as exc:
        check("6) /api/metrics cpu/ram/disk", False, str(exc)[:70])

    # 7) Gunluk analiz
    try:
        d = get("/api/daily-report")
        ok = bool(d.get("date")) and "errors" in d and "requests" in d
        check("7) /api/daily-report gunluk ozet", ok,
              "%s satir, %s istek, %s hata" % (d.get("total_lines"),
                                              (d.get("requests") or {}).get("total"),
                                              d.get("error_total")))
    except Exception as exc:
        check("7) /api/daily-report gunluk ozet", False, str(exc)[:70])

    # 8) Disa aktarma
    try:
        d = get("/api/export?format=md")
        p = d.get("path")
        ok = d.get("ok") and p and os.path.isfile(p)
        check("8) /api/export rapor disa aktarma", ok,
              "%s (%s bayt)" % (d.get("name", "-"), d.get("bytes", 0)))
    except Exception as exc:
        check("8) /api/export rapor disa aktarma", False, str(exc)[:70])

    # 9) Bildirim anahtari
    try:
        a = get("/api/notifications")
        b = post("/api/notifications", {"enabled": not a.get("enabled")})
        c = post("/api/notifications", {"enabled": a.get("enabled")})
        ok = "enabled" in a and b.get("ok") and c.get("ok")
        check("9) /api/notifications ac/kapa", ok, "varsayilan=%s" % a.get("enabled"))
    except Exception as exc:
        check("9) /api/notifications ac/kapa", False, str(exc)[:70])

    # 10) Gecmis ucu (oturum filtresi)
    try:
        d = get("/api/history?limit=20&session=1")
        d2 = get("/api/history?limit=20")
        ok = isinstance(d.get("items"), list) and isinstance(d2.get("items"), list)
        check("10) /api/history oturum filtresi", ok,
              "oturum1=%d tum=%d" % (len(d.get("items") or []), len(d2.get("items") or [])))
    except Exception as exc:
        check("10) /api/history oturum filtresi", False, str(exc)[:70])

    passed = sum(1 for _n, ok in results if ok)
    print()
    print("=" * 70)
    print("SONUC: %d/%d kriter gecti" % (passed, len(results)))
    print("=" * 70)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    import urllib.parse
    raise SystemExit(main())
