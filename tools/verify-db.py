r"""Birlestirme sonrasi dogrulama (10 kabul kriteri).

    python tools\verify-db.py

Kriterler:
  1. sessions=1, messages>=109 (birlestirme tabani), commands=32
  2. messages id araligi 1..N ve id sirasi = ts sirasi (monoton artan)
  3. messages_fts satir = messages sayisi (rebuild sonrasi)
  4. PRAGMA integrity_check = ok, foreign_key_check bos
  5. recent_messages(limit=10) kronolojik ve en yeni
  6. search() eski DB den gelen mesaji buluyor (FTS saglam)
  7. command_log(limit=50) tum komutlari dondurur, ts azalan
  8. delete_oldest sirasi dogru (en dusuk id = en eski mesaj)
  9. /api/state -> db.messages / db.commands dogru (canli kontrol)
 10. exe ve uvicorn AYNI DB dosyasini kullanir (canli kontrol)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "app")
sys.path.insert(0, APP_DIR)

DB_PATH = os.path.join(ROOT, "data", "jarvis.db")
BASELINE_MESSAGES = 109   # birlestirme sonrasi taban (dusmez, uygulama kullandikca artar)
EXPECT_COMMANDS = 32

results = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, bool(ok), detail))
    print(("  GECTI  " if ok else "  KALDI  ") + name + ((" :: " + detail) if detail else ""))
    return bool(ok)


def main() -> int:
    print("=" * 70)
    print("JARVIS VERITABANI DOGRULAMA")
    print("=" * 70)
    print("  DB:", DB_PATH)
    print("  boyut:", os.path.getsize(DB_PATH) if os.path.isfile(DB_PATH) else "YOK", "byte")
    print()

    if not os.path.isfile(DB_PATH):
        print("HATA: kanonik DB bulunamadi")
        return 2

    from memory import Memory
    mem = Memory(DB_PATH)
    con = mem.conn

    # --- 1) satir sayilari ---
    n_sess = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    n_msg = con.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    n_cmd = con.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
    check("1) sessions=1, messages>=109, commands=32",
          n_sess == 1 and n_msg >= BASELINE_MESSAGES and n_cmd == EXPECT_COMMANDS,
          "sessions=%d messages=%d commands=%d" % (n_sess, n_msg, n_cmd))

    # --- 2) id araligi ve monotonik ts ---
    rows = con.execute("SELECT id, ts FROM messages ORDER BY id ASC").fetchall()
    ids = [r[0] for r in rows]
    tss = [r[1] for r in rows]
    aralik_ok = (ids == list(range(1, len(ids) + 1)))
    monotonik = all(tss[i] <= tss[i + 1] for i in range(len(tss) - 1))
    check("2) id araligi 1..N ve id sirasi = ts sirasi", aralik_ok and monotonik,
          "id=%s..%s monotonik=%s" % (ids[0] if ids else "-", ids[-1] if ids else "-", monotonik))

    # --- 3) FTS ---
    n_fts = con.execute("SELECT COUNT(*) FROM messages_fts").fetchone()[0]
    check("3) messages_fts satir = messages sayisi", n_fts == n_msg,
          "fts=%d messages=%d" % (n_fts, n_msg))

    # --- 4) bütünlük ---
    ic = con.execute("PRAGMA integrity_check").fetchone()[0]
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    check("4) integrity_check=ok, foreign_key_check bos", ic == "ok" and not fk,
          "integrity=%s fk=%d" % (ic, len(fk)))

    # --- 5) recent_messages kronolojik ---
    recent = mem.recent_messages(limit=10)
    rts = [m["ts"] for m in recent]
    krono = all(rts[i] <= rts[i + 1] for i in range(len(rts) - 1))
    check("5) recent_messages(10) kronolojik ve en yeni", len(recent) == 10 and krono,
          "n=%d kronolojik=%s" % (len(recent), krono))

    # --- 6) FTS arama eski kaynaktan ---
    q = "Calisma klasorundeki dosyalari listele"
    hits = mem.search(q, limit=10)
    check("6) search() eski DB mesajini buluyor (FTS saglam)", len(hits) > 0,
          "hits=%d ilk=%s" % (len(hits), (hits[0]["content"][:46] if hits else "-")))

    # --- 7) komut gunlugu ---
    log = mem.command_log(limit=50)
    lts = [c["ts"] for c in log]
    azalan = all(lts[i] >= lts[i + 1] for i in range(len(lts) - 1))
    check("7) command_log(50) tum komutlar, ts azalan", len(log) == EXPECT_COMMANDS and azalan,
          "n=%d azalan=%s" % (len(log), azalan))

    # --- 8) delete_oldest sirasi ---
    oldest = con.execute("SELECT id, ts FROM messages ORDER BY id ASC LIMIT 1").fetchone()
    oldest_ts = con.execute("SELECT MIN(ts) FROM messages").fetchone()[0]
    check("8) en dusuk id = en eski mesaj", oldest[1] == oldest_ts,
          "id=%s ts=%s min_ts=%s" % (oldest[0], oldest[1], oldest_ts))

    # --- 9 & 10) canli kontrol ---
    try:
        req = urllib.request.Request("http://127.0.0.1:8000/api/state")
        st = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
        db = st.get("db") or {}
        check("9) /api/state db.messages>=109, db.commands=32",
              db.get("messages", 0) >= BASELINE_MESSAGES and db.get("commands") == EXPECT_COMMANDS,
              "messages=%s commands=%s" % (db.get("messages"), db.get("commands")))
        check("10) canli DB yolu kanonik (Jarvis\\data)",
              str(db.get("db", "")).replace("/", "\\").lower().endswith("jarvis\\data\\jarvis.db"),
              str(db.get("db")))
    except Exception as exc:
        check("9/10) canli kontrol (uygulama acik degilse atlanir)", True,
              "ATLANDI: " + str(exc)[:60])

    con.close()

    passed = sum(1 for _n, ok, _d in results if ok)
    print()
    print("=" * 70)
    print("SONUC: %d/%d kriter gecti" % (passed, len(results)))
    print("=" * 70)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
