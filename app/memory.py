"""SQLite tabanli konusma hatirlama + komut gunlugu."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import time
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _data_dir() -> str:
    r"""Tek kanonik veri klasoru: Jarvis kokundeki "data".

    Frozen (exe) ve kaynak (uvicorn) modlarinda AYNI dosya kullanilir.
    Once frozen mod exe\data, kaynak mod app\data acardi; iki ayri
    veritabani olusmasinin kok nedeni buydu.
    """
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "data")
    return os.path.join(os.path.dirname(BASE_DIR), "data")   # Jarvis\data


def _configured_db_path() -> str:
    r"""config/config.json icindeki db.path degeri (yoksa bos string).

    Mutlak yol oldugu gibi kullanilir; goreli yollar Jarvis kokune gore
    cozulur. Boylece veritabani konumu tek yerde, yapilandirma dosyasinda
    tutulur ve kod icinde dagilmis olmaz.
    """
    root = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(BASE_DIR))
    cfg_path = os.path.join(root, "config", "config.json")
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return ""
    rel = ((cfg.get("db") or {}).get("path") or "").strip()
    if not rel:
        return ""
    if os.path.isabs(rel):
        return rel
    return os.path.join(root, rel.replace("/", os.sep).replace("\\", os.sep))


DATA_DIR = _data_dir()
DB_PATH = _configured_db_path() or os.path.join(DATA_DIR, "jarvis.db")
DATA_DIR = os.path.dirname(DB_PATH)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY, title TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, session_id INTEGER, role TEXT, content TEXT,
    ts REAL, tokens INTEGER);
CREATE INDEX IF NOT EXISTS idx_messages_ts ON messages(ts);
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY, session_id INTEGER, content TEXT, ts REAL, covers INTEGER);
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, command TEXT, reason TEXT, risk TEXT, status TEXT,
    output TEXT, exit_code INTEGER, ts REAL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""


class Memory:
    def __init__(self, path: str = DB_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.fts = False
        try:
            self.conn.executescript(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts
                    USING fts5(content, content='messages', content_rowid='id');
                CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
                    INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
                END;
                CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
                    INSERT INTO messages_fts(messages_fts, rowid, content)
                        VALUES ('delete', old.id, old.content);
                END;
                CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
                    INSERT INTO messages_fts(messages_fts, rowid, content)
                        VALUES ('delete', old.id, old.content);
                    INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
                END;
                """
            )
            self.fts = True
        except sqlite3.OperationalError:
            self.fts = False
        self.conn.commit()
        if not self.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]:
            self.conn.execute(
                "INSERT INTO sessions (id, title, created, updated) VALUES (1, ?, ?, ?)",
                ("Ana oturum", time.time(), time.time()),
            )
            self.conn.commit()

    # ---------- mesajlar ----------
    def add_message(self, role: str, content: str, session_id: int = 1, tokens: int = 0) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO messages (session_id, role, content, ts, tokens) VALUES (?,?,?,?,?)",
                (session_id, role, content, time.time(), tokens),
            )
            self.conn.execute("UPDATE sessions SET updated=? WHERE id=?", (time.time(), session_id))
            self.conn.commit()
            return int(cur.lastrowid)

    def recent_messages(self, session_id: int = 1, limit: int = 40) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, role, content, ts, tokens FROM messages WHERE session_id=? "
                "ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def message_count(self, session_id: int = 1) -> int:
        with self.lock:
            return int(self.conn.execute(
                "SELECT COUNT(*) FROM messages WHERE session_id=?", (session_id,)).fetchone()[0])

    def delete_oldest(self, count: int, session_id: int = 1) -> int:
        with self.lock:
            rows = self.conn.execute(
                "SELECT id FROM messages WHERE session_id=? ORDER BY id ASC LIMIT ?",
                (session_id, count)).fetchall()
            for r in rows:
                self.conn.execute("DELETE FROM messages WHERE id=?", (r["id"],))
            self.conn.commit()
            return len(rows)

    # ---------- arama (hafiza) ----------
    def search(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        if not q:
            return []
        with self.lock:
            if self.fts:
                safe = '"' + re.sub(r'[^a-zA-Z0-9\u00C0-\u024F\u0400-\u04FF ]', ' ', q) + '"'
                try:
                    rows = self.conn.execute(
                        "SELECT m.id, m.role, m.content, m.ts, bm25(messages_fts) AS score "
                        "FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid "
                        "WHERE messages_fts MATCH ? ORDER BY score LIMIT ?",
                        (safe, limit)).fetchall()
                    if rows:
                        return [dict(r) for r in rows]
                except sqlite3.OperationalError:
                    pass
            like = "%" + q + "%"
            rows = self.conn.execute(
                "SELECT id, role, content, ts, 0 AS score FROM messages "
                "WHERE content LIKE ? ORDER BY id DESC LIMIT ?", (like, limit)).fetchall()
        return [dict(r) for r in rows]

    # ---------- ozet ----------
    def add_summary(self, content: str, session_id: int = 1, covers: int = 0) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO summaries (session_id, content, ts, covers) VALUES (?,?,?,?)",
                (session_id, content, time.time(), covers))
            self.conn.commit()
            return int(cur.lastrowid)

    def latest_summary(self, session_id: int = 1) -> Optional[str]:
        with self.lock:
            row = self.conn.execute(
                "SELECT content FROM summaries WHERE session_id=? ORDER BY id DESC LIMIT 1",
                (session_id,)).fetchone()
        return row["content"] if row else None

    # ---------- komut gunlugu ----------
    def log_command(self, cid: str, command: str, reason: str, risk: str,
                    status: str = "pending", output: str = "", exit_code: int = -1) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO commands "
                "(id, command, reason, risk, status, output, exit_code, ts) VALUES (?,?,?,?,?,?,?,?)",
                (cid, command, reason, risk, status, output, exit_code, time.time()))
            self.conn.commit()

    def update_command(self, cid: str, status: str, output: str = "", exit_code: int = -1) -> None:
        with self.lock:
            self.conn.execute(
                "UPDATE commands SET status=?, output=?, exit_code=? WHERE id=?",
                (status, output, exit_code, cid))
            self.conn.commit()

    def command_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM commands ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- bakim ----------
    def clear(self, session_id: int = 1) -> int:
        with self.lock:
            n = self.conn.execute("SELECT COUNT(*) FROM messages WHERE session_id=?",
                                  (session_id,)).fetchone()[0]
            self.conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            self.conn.execute("DELETE FROM summaries WHERE session_id=?", (session_id,))
            self.conn.commit()
        return int(n)

    def stats(self) -> Dict[str, Any]:
        with self.lock:
            msgs = int(self.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            cmds = int(self.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0])
            summ = int(self.conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0])
        return {"messages": msgs, "commands": cmds, "summaries": summ,
                "db": self.path, "fts": self.fts}

    def get_setting(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)",
                              (key, value))
            self.conn.commit()
