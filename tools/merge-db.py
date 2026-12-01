r"""Iki ayri Jarvis veritabanini TEK kanonik DB ile birlestirir.

Kullanim:
    python tools\merge-db.py --dry-run   # sadece rapor (varsayilan)
    python tools\merge-db.py --apply     # yedekle, birlestir, dogrula, degistir

Kanonik hedef : Jarvis\data\jarvis.db   (exe ve uvicorn ortak kullanir)
Kaynak         : Jarvis\app\data\jarvis.db (eski gelistirme DB, arsivlenir)

Guvenlik:
  * Hedef DB yeni dosyaya yazilir, dogrulanir, sonra os.replace ile degistirilir.
    Hata olursa hedef DB hic degismez.
  * Her iki DB de data\backup\ altina zaman damgali yedek olarak kopyalanir.
  * Kaynak DB islem sonunda silinmez, arsive tasinir (geri alinabilir).
"""
from __future__ import annotations

import argparse
import datetime
import os
import shutil
import sqlite3
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "app")
sys.path.insert(0, APP_DIR)

import memory as M  # noqa: E402  sema ve FTS triggerlari tek kaynaktan alinir

TARGET = os.path.join(ROOT, "data", "jarvis.db")          # kanonik
SOURCE = os.path.join(APP_DIR, "data", "jarvis.db")        # birlestirilecek
BACKUP_DIR = os.path.join(ROOT, "data", "backup")
TABLES = ("sessions", "messages", "summaries", "commands", "settings")


def stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def ro(path: str) -> sqlite3.Connection:
    """Salt-okunur baglanti (mode=ro: hicbir sey yazilmaz)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    uri = "file:" + path.replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def read_all(path: str) -> dict:
    out = {}
    con = ro(path)
    try:
        for t in TABLES:
            try:
                out[t] = [dict(r) for r in con.execute("SELECT * FROM " + t).fetchall()]
            except sqlite3.OperationalError:
                out[t] = []
    finally:
        con.close()
    return out


def build_merged(dest: str, data: dict, session_id: int = 1) -> dict:
    """Yeni DB dosyasini olusturur.

    Mesaj id sirasi kronolojiktir: recent_messages (ORDER BY id DESC) ve
    delete_oldest (ORDER BY id ASC) id sirasini zaman sirasi olarak kullanir.
    """
    if os.path.exists(dest):
        os.remove(dest)
    mem = M.Memory(dest)          # sema + FTS5 + triggerlar
    con = mem.conn
    try:
        sess = data["sessions"]
        if sess:
            created = min([s["created"] for s in sess if s["created"] is not None])
            updated = max([s["updated"] for s in sess if s["updated"] is not None] or [created])
            title = next((s["title"] for s in sess if s.get("title")), "Ana oturum")
            con.execute("DELETE FROM sessions")
            con.execute("INSERT INTO sessions (id,title,created,updated) VALUES (?,?,?,?)",
                        (session_id, title, created, updated))

        con.execute("DELETE FROM messages")
        for i, m in enumerate(data["messages"], start=1):
            con.execute("INSERT INTO messages (id,session_id,role,content,ts,tokens) VALUES (?,?,?,?,?,?)",
                        (i, session_id, m.get("role"), m.get("content"),
                         m.get("ts"), m.get("tokens")))

        con.execute("DELETE FROM summaries")
        for i, s in enumerate(data["summaries"], start=1):
            con.execute("INSERT INTO summaries (id,session_id,content,ts,covers) VALUES (?,?,?,?,?)",
                        (i, session_id, s.get("content"), s.get("ts"), s.get("covers")))

        con.execute("DELETE FROM commands")
        for c in data["commands"]:
            con.execute("INSERT INTO commands (id,command,reason,risk,status,output,exit_code,ts) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (c.get("id"), c.get("command"), c.get("reason"), c.get("risk"),
                         c.get("status"), c.get("output"), c.get("exit_code"), c.get("ts")))

        for s in data["settings"]:
            con.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)",
                        (s.get("key"), s.get("value")))

        con.commit()
        # FTS5 external content tablosu: rowid = messages.id -> rebuild zorunlu
        con.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
        con.commit()
        con.execute("VACUUM")
        con.commit()
        ic = con.execute("PRAGMA integrity_check").fetchone()[0]
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        stats = {
            "sessions": con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            "messages": con.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
            "summaries": con.execute("SELECT COUNT(*) FROM summaries").fetchone()[0],
            "commands": con.execute("SELECT COUNT(*) FROM commands").fetchone()[0],
            "settings": con.execute("SELECT COUNT(*) FROM settings").fetchone()[0],
            "fts": con.execute("SELECT COUNT(*) FROM messages_fts").fetchone()[0],
        }
    finally:
        con.close()
    return {"integrity": ic, "fk_errors": len(fk), "stats": stats}


def stop_app() -> None:
    """DB kilidi birakmamak icin Jarvis sureclerini durdurur.

    DIKKAT: tum python.exe'ler oldurulemez - bu scriptin kendisi de
    python.exe'dir. Sadece 8000 portunu dinleyen surec hedeflenir.
    """
    subprocess.run(["taskkill", "/IM", "Jarvis.exe", "/F"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    me = os.getpid()
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True,
                             text=True, errors="replace").stdout
    except Exception:
        out = ""
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and ":8000" in parts[1] and parts[3] == "LISTENING":
            try:
                pid = int(parts[-1])
            except ValueError:
                continue
            if pid != me:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print("  durduruldu: 8000 portundaki surec PID", pid)
    time.sleep(3)


def main() -> int:
    ap = argparse.ArgumentParser(description="Jarvis veritabanlarini birlestir")
    ap.add_argument("--dry-run", action="store_true",
                    help="sadece rapor (varsayilan davranis)")
    ap.add_argument("--apply", action="store_true", help="degisikligi uygula")
    ap.add_argument("--no-restart", action="store_true", help="uygulamayi yeniden baslatma")
    args = ap.parse_args()

    print("=" * 66)
    print("JARVIS VERITABANI BIRLESTIRME")
    print("=" * 66)
    print("  hedef (kanonik):", TARGET)
    print("  kaynak          :", SOURCE)

    if not os.path.isfile(TARGET):
        print("HATA: hedef DB bulunamadi:", TARGET)
        return 2
    if not os.path.isfile(SOURCE):
        print("HATA: kaynak DB bulunamadi:", SOURCE)
        return 2

    tgt = read_all(TARGET)
    src = read_all(SOURCE)

    print("\n-- mevcut durum --")
    for label, d in (("hedef", tgt), ("kaynak", src)):
        print("  %-7s sessions=%d messages=%d commands=%d summaries=%d" % (
            label, len(d["sessions"]), len(d["messages"]), len(d["commands"]), len(d["summaries"])))

    ka = {(m["ts"], m.get("role"), (m.get("content") or "").strip()) for m in tgt["messages"]}
    kb = {(m["ts"], m.get("role"), (m.get("content") or "").strip()) for m in src["messages"]}
    dup = ka & kb
    cid_t = {c["id"] for c in tgt["commands"]}
    cid_s = {c["id"] for c in src["commands"]}
    print("\n-- cakisma analizi --")
    print("  ayni mesaj (ts+role+content):", len(dup))
    print("  cakisan commands.id         :", len(cid_t & cid_s))

    msgs = []
    for m in tgt["messages"]:
        msgs.append((m["ts"], 0, m["id"], m))
    for m in src["messages"]:
        msgs.append((m["ts"], 1, m["id"], m))
    msgs.sort(key=lambda x: (x[0], x[1], x[2]))
    data = {
        "sessions": tgt["sessions"] + src["sessions"],
        "messages": [x[3] for x in msgs],
        "summaries": sorted(tgt["summaries"] + src["summaries"], key=lambda s: s.get("ts") or 0),
        "commands": tgt["commands"] + src["commands"],
        "settings": tgt["settings"],
    }

    print("\n-- birlestirme sonrasi beklenti --")
    print("  sessions=%d messages=%d commands=%d" % (
        1 if data["sessions"] else 0, len(data["messages"]), len(data["commands"])))

    if not args.apply:
        print("\nDRY-RUN: hicbir sey degistirilmedi. Uygulamak icin --apply kullanin.")
        return 0

    print("\n-- uygulama --")
    stop_app()
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = stamp()
    b_target = os.path.join(BACKUP_DIR, "jarvis.db.bak-" + ts)
    b_source = os.path.join(BACKUP_DIR, "jarvis.app-data.bak-" + ts)
    shutil.copy2(TARGET, b_target)
    shutil.copy2(SOURCE, b_source)
    print("  yedeklendi:", os.path.basename(b_target))
    print("  yedeklendi:", os.path.basename(b_source))

    merged = TARGET + ".merged"
    try:
        res = build_merged(merged, data)
    except Exception as exc:
        print("  HATA: birlestirme basarisiz:", exc)
        if os.path.exists(merged):
            os.remove(merged)
        return 3

    print("  integrity_check  :", res["integrity"])
    print("  foreign_key_hata :", res["fk_errors"])
    print("  istatistik       :", res["stats"])

    exp = res["stats"]
    if res["integrity"] != "ok" or res["fk_errors"] != 0:
        print("  HATA: dogrulama basarisiz, hedef DB degistirilmedi.")
        os.remove(merged)
        return 4
    if exp["messages"] != len(data["messages"]) or exp["commands"] != len(data["commands"]):
        print("  HATA: satir sayilari beklenenden farkli, hedef DB degistirilmedi.")
        os.remove(merged)
        return 5
    if exp["fts"] != exp["messages"]:
        print("  HATA: FTS indeksi mesaj sayisiyla uyusmuyor, hedef DB degistirilmedi.")
        os.remove(merged)
        return 6

    os.replace(merged, TARGET)
    print("  hedef DB degistirildi (atomik)")

    if os.path.isfile(SOURCE):
        os.remove(SOURCE)
    leftover = os.path.join(APP_DIR, "data", "test_mem.db")
    if os.path.isfile(leftover):
        os.remove(leftover)
        print("  silindi: app/data/test_mem.db (test artigi)")
    print("  kaynak DB arsivlendi:", os.path.basename(b_source))

    if not args.no_restart:
        subprocess.Popen([os.path.join(ROOT, "Jarvis.exe")], cwd=ROOT)
        print("  Jarvis.exe yeniden baslatildi")

    print("\nBIRLESTIRME TAMAM.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
