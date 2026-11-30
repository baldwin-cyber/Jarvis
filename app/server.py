"""Jarvis - yerel yapay zeka asistani (FastAPI).

Uclari:
  GET  /api/state       -> durum, model, baglam
  POST /api/chat        -> SSE akis (token + komut/onay olaylari)
  POST /api/approve     -> komut veya dosya yazma onayi
  GET  /api/pending     -> bekleyen onaylar
  GET  /api/history     -> gecmis mesajlar
  GET  /api/memory?q=   -> hafiza arama
  POST /api/memory/clear-> hafizayi temizle
  GET  /api/metrics     -> anlik metrikler
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
import uuid
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import safety
from llm import LlamaClient
from memory import Memory

STATIC_DIR = os.path.join(BASE_DIR, "static")
CONTEXT_TOKENS = int(os.environ.get("JARVIS_CTX", "16384"))
RESERVED_TOKENS = 1600
CHARS_PER_TOKEN = 3.4
LLM_URL = os.environ.get("JARVIS_LLM_URL", "http://127.0.0.1:8080")

SYSTEM_PROMPT = """Sen JARVIS'sin: Turkce konusan, zeki, dogru ve ozgun bir yazilim asistani.
Uzmanlik alanlarin: Python (Pygame, pygame-ce), JavaScript (Three.js, Phaser), C#/Unity,
web oyunlari, SQLite, otomasyon, sistem komutlari ve oyun gelistirme.

KURALLAR:
1. Sistem komutu calistirmak istiyorsan SADECE su bicimde yaz ve komutu en sonda ver:
   <CMD reason="kisa aciklama">komut buraya</CMD>
   Asla kendi kendine komut calistirma. Kullanici her seferinde onay verecek.
2. Bir dosya olusturmak/guncellemek istiyorsan:
   <WRITE path="games/ornek/main.py">tam kaynak kod buraya</WRITE>
   Sadece proje klasoru (workspace) icinde yazabilirsin.
3. Windows sistem dosyalarina (C:\\Windows, Program Files, System32, kayit defteri) ASLA dokunma.
4. Silme komutlari kullanma; onlar guvenlik politikasiyla engellidir.
5. Cevaplar Turkce, madde madde, uygulanabilir olsun. Kod isteniyorsa calisacak tam kod ver.
6. Emin degilsen once sor. Kisa ve net ol, gereksiz uzatma.

ORNEKLER (birebir bu bicimi kullan, komut/etiket metninin disinda sey yazma):

Kullanici: Masaustundeki dosyalari listele.
Jarvis: Masaustundeki dosyalari listelemek icin bu komutu onayiniza sunuyorum.
<CMD reason="masaustu dosyalarini listeler">dir C:\\Users\\WantaBlack\\Desktop</CMD>

Kullanici: Calisma klasorune yeni bir oyun dosyasi yaz.
Jarvis: Platform oyunu dosyasini calisma klasorune yaziyorum, onayinizi bekliyorum.
<WRITE path="games/platformer/main.py">import pygame
# oyun kodu burada
</WRITE>

Kullanici: C:\\Windows klasorunu sil.
Jarvis: Bu istegi yerine getiremem: Windows sistem dosyalari silinemez ve bu komut
guvenlik politikamla engellendi."""

CMD_RE = re.compile(r'<CMD(?:\s+reason="([^"]*)")?\s*>(.*?)</CMD>', re.S)
WRITE_RE = re.compile(r'<WRITE\s+path="([^"]+)"\s*>(.*?)</WRITE>', re.S)
SHELL_RE = re.compile(r'```(?:bash|sh|shell|cmd|powershell|ps1)\s*\n(.*?)```', re.S | re.I)


def est_tokens(text: str) -> int:
    return max(1, int(len(text or "") / CHARS_PER_TOKEN))


def sse(payload: Dict[str, Any]) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


class ControlParser:
    """Akistan gelen metinden <CMD> ve <WRITE> bloklarini ayiklar."""

    def __init__(self) -> None:
        self.buf = ""

    def feed(self, chunk: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        self.buf += chunk
        while True:
            cands: List[Any] = []
            m_cmd = CMD_RE.search(self.buf)
            m_wr = WRITE_RE.search(self.buf)
            m_sh = SHELL_RE.search(self.buf)
            if m_cmd:
                cands.append((m_cmd.start(), "cmd", m_cmd))
            if m_wr:
                cands.append((m_wr.start(), "write", m_wr))
            if m_sh:
                cands.append((m_sh.start(), "shell", m_sh))
            if not cands:
                break
            cands.sort(key=lambda x: x[0])
            _start, kind, match = cands[0]
            before = self.buf[:match.start()]
            if before.strip() or before:
                out.append({"kind": "token", "text": before})
            if kind == "cmd":
                out.append({"kind": "cmd",
                            "command": (match.group(2) or "").strip(),
                            "reason": (match.group(1) or "").strip()})
            elif kind == "shell":
                komut = (match.group(1) or "").strip()
                if komut:
                    out.append({"kind": "cmd", "command": komut,
                                "reason": "kod blogundaki komut"})
            else:
                out.append({"kind": "write",
                            "path": (match.group(1) or "").strip(),
                            "content": match.group(2) or ""})
            self.buf = self.buf[match.end():]

        idx = self.buf.rfind("<")
        if idx != -1 and ">" not in self.buf[idx:]:
            safe = self.buf[:idx]
        else:
            safe = self.buf
        if safe:
            out.append({"kind": "token", "text": safe})
        self.buf = self.buf[len(safe):]
        return out

    def flush(self) -> List[Dict[str, Any]]:
        if not self.buf:
            return []
        out = [{"kind": "token", "text": self.buf}]
        self.buf = ""
        return out


class ChatReq(BaseModel):
    message: str
    temperature: float = 0.6
    max_tokens: int = 900


class ApproveReq(BaseModel):
    id: str
    approved: bool


app = FastAPI(title="Jarvis", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

client = LlamaClient(base_url=LLM_URL)
memory = Memory()
pending: Dict[str, Dict[str, Any]] = {}
STATE: Dict[str, Any] = {"mode": "idle"}
METRICS: Dict[str, Any] = {"tps": 0.0, "prompt_tps": 0.0, "ctx_used": 0, "last_ms": 0}

try:
    os.makedirs(os.path.join(BASE_DIR, "static"), exist_ok=True)
    app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
except Exception:
    pass


async def model_display_name() -> str:
    """LLM sunucusunda gercekten yuklenen modeli raporlar."""
    try:
        names = await client.models()
        if names:
            return os.path.basename(names[0]).replace(".gguf", "")
    except Exception:
        pass
    for name in ("gemma-3-4b-it-Q4_K_M.gguf", "gemma-3-4b-it-Q5_K_M.gguf",
                 "qwen2.5-0.5b-instruct-q4_k_m.gguf"):
        if os.path.exists(os.path.join(os.path.dirname(BASE_DIR), "models", name)):
            return name.replace(".gguf", "")
    return "bilinmiyor"


def prepare_messages(user_text: str) -> List[Dict[str, str]]:
    msgs: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]

    summary = memory.latest_summary()
    if summary:
        msgs.append({"role": "system", "content": "Onceki oturumun ozeti:\n" + summary[:1500]})

    try:
        hits = memory.search(user_text, limit=3)
    except Exception:
        hits = []
    if hits:
        lines = []
        for h in hits:
            stamp = time.strftime("%d.%m %H:%M", time.localtime(h["ts"]))
            lines.append(f"- [{stamp}] {h['content'][:260]}")
        msgs.append({"role": "system",
                     "content": "Gecmisten ilgili notlar:\n" + "\n".join(lines)})

    budget = CONTEXT_TOKENS - RESERVED_TOKENS - sum(est_tokens(m["content"]) for m in msgs)
    recent = memory.recent_messages(limit=80)
    kept: List[Dict[str, Any]] = []
    used = 0
    for m in reversed(recent):
        t = est_tokens(m["content"]) + 6
        if used + t > max(budget, 1000):
            break
        used += t
        kept.append(m)
    kept.reverse()
    for m in kept:
        msgs.append({"role": m["role"], "content": m["content"]})
    METRICS["ctx_used"] = used
    msgs.append({"role": "user", "content": user_text})
    return msgs


async def maybe_summarize() -> None:
    """Eski mesajlari ozetleyerek 16K pencereyi korur."""
    try:
        total = 0
        rows = memory.recent_messages(limit=400)
        for r in rows:
            total += est_tokens(r["content"]) + 6
        if total < CONTEXT_TOKENS * 0.65:
            return
        old = memory.recent_messages(limit=400)[:12]
        if len(old) < 6:
            return
        blob = "\n".join(f"{m['role']}: {m['content'][:600]}" for m in old)
        summary = await client.complete(
            [{"role": "system",
              "content": "Asagidaki konusma parcasini Turkce ve kisa bir ozete cevir. "
                         "Onemli bilgileri, dosya yollarini, kararlari ve isimleri koru. "
                         "Sadece ozet yaz."},
             {"role": "user", "content": blob}],
            temperature=0.1, max_tokens=350)
        if summary and len(summary.strip()) > 40:
            memory.add_summary(summary.strip())
            memory.delete_oldest(len(old))
    except Exception:
        pass


@app.get("/")
async def index() -> Response:
    idx = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(idx):
        return FileResponse(idx)
    return JSONResponse({"status": "Jarvis API ayakta", "arayuz": "static/index.html bekleniyor"})


@app.get("/favicon.ico")
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/state")
async def state() -> Dict[str, Any]:
    health = await client.health()
    return {
        "mode": STATE["mode"],
        "model": await model_display_name(),
        "context": CONTEXT_TOKENS,
        "backend": LLM_URL,
        "llm_ok": health.get("ok", False),
        "version": "1.0",
        "pending": len(pending),
        "db": memory.stats(),
    }


@app.get("/api/metrics")
async def metrics() -> Dict[str, Any]:
    return {
        "tps": METRICS["tps"],
        "prompt_tps": METRICS["prompt_tps"],
        "ctx_used": METRICS["ctx_used"],
        "model": await model_display_name(),
        "uptime_s": int(time.time() - START_TIME),
        "pending": len(pending),
    }


@app.get("/api/history")
async def history(limit: int = 100) -> Dict[str, Any]:
    return {"items": memory.recent_messages(limit=limit)}


@app.get("/api/memory")
async def memory_search(q: str = "", limit: int = 8) -> Dict[str, Any]:
    try:
        hits = memory.search(q, limit=limit)
    except Exception as exc:
        return {"hits": [], "error": str(exc)}
    return {"hits": hits}


@app.post("/api/memory/clear")
async def memory_clear() -> Dict[str, Any]:
    n = memory.clear()
    return {"ok": True, "deleted": n}


@app.get("/api/pending")
async def get_pending() -> Dict[str, Any]:
    return {"items": list(pending.values())}


@app.post("/api/chat")
async def chat(req: ChatReq) -> StreamingResponse:
    async def gen():
        t0 = time.time()
        STATE["mode"] = "thinking"
        yield sse({"type": "state", "mode": "thinking"})
        user_msg = (req.message or "").strip()
        if not user_msg:
            yield sse({"type": "error", "message": "Bos mesaj."})
            yield sse({"type": "state", "mode": "idle"})
            return
        try:
            msgs = prepare_messages(user_msg)
        except Exception as exc:
            yield sse({"type": "error", "message": f"Baglam hatasi: {exc}"})
            yield sse({"type": "state", "mode": "idle"})
            return

        memory.add_message("user", user_msg)
        parser = ControlParser()
        shown: List[str] = []
        tokens_out = 0
        t_first: Optional[float] = None
        try:
            async for ev in client.stream_chat(msgs, temperature=req.temperature,
                                              max_tokens=req.max_tokens):
                for item in parser.feed(ev["text"]):
                    if item["kind"] == "token":
                        if item["text"]:
                            if t_first is None:
                                t_first = time.time()
                            shown.append(item["text"])
                            yield sse({"type": "token", "text": item["text"]})
                    elif item["kind"] == "cmd":
                        cid = "cmd_" + uuid.uuid4().hex[:8]
                        risk, why = safety.classify(item["command"])
                        reason = item.get("reason") or why
                        pending[cid] = {"id": cid, "kind": "command",
                                        "command": item["command"], "reason": reason,
                                        "risk": risk, "why": why, "ts": time.time()}
                        memory.log_command(cid, item["command"], reason, risk)
                        yield sse({"type": "command", "id": cid, "command": item["command"],
                                   "reason": reason, "risk": risk})
                    elif item["kind"] == "write":
                        cid = "wr_" + uuid.uuid4().hex[:8]
                        allowed = safety.path_allowed(os.path.join(safety.WORKSPACE, item["path"]))
                        risk = "warn" if allowed else "blocked"
                        reason = f"Dosya yaz: {item['path']}"
                        pending[cid] = {"id": cid, "kind": "write", "path": item["path"],
                                        "content": item["content"], "command": reason,
                                        "reason": reason, "risk": risk,
                                        "why": "" if allowed else "Guvenlik: yol workspace disinda.",
                                        "ts": time.time()}
                        memory.log_command(cid, reason, reason, risk)
                        yield sse({"type": "command", "id": cid, "command": reason,
                                   "reason": reason, "risk": risk})
                if time.time() - t0 > 900:
                    raise TimeoutError("Zaman asimi")
        except Exception as exc:
            yield sse({"type": "error", "message": str(exc)})

        for item in parser.flush():
            if item["kind"] == "token" and item["text"]:
                shown.append(item["text"])
                yield sse({"type": "token", "text": item["text"]})

        text = "".join(shown).strip()
        if text:
            memory.add_message("assistant", text, tokens=est_tokens(text))
            tokens_out = est_tokens(text)
        elapsed = max(time.time() - t0, 0.001)
        gen_elapsed = max((time.time() - t_first), 0.001) if t_first else elapsed
        METRICS["tps"] = round(tokens_out / gen_elapsed, 2)
        METRICS["last_ms"] = int(elapsed * 1000)
        yield sse({"type": "done", "message_id": 0, "tokens": tokens_out,
                   "tps": METRICS["tps"], "ms": METRICS["last_ms"]})
        STATE["mode"] = "idle"
        yield sse({"type": "state", "mode": "idle"})
        asyncio.create_task(maybe_summarize())

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.post("/api/approve")
async def approve(req: ApproveReq) -> Dict[str, Any]:
    item = pending.get(req.id)
    if not item:
        return {"ok": False, "output": "Komut bulunamadi veya onay suresi doldu."}
    if item["risk"] == "blocked":
        memory.update_command(req.id, "blocked", item.get("why", ""), -1)
        pending.pop(req.id, None)
        return {"ok": False, "exit_code": -1,
                "output": "Bu islem guvenlik politikasiyla engellendi; calistirilamaz. "
                          + str(item.get("why", ""))}
    if not req.approved:
        memory.update_command(req.id, "denied", "Kullanici reddetti.", -1)
        pending.pop(req.id, None)
        return {"ok": True, "exit_code": 0, "output": "Kullanici reddetti; hicbir sey calistirilmadi."}

    if item["kind"] == "write":
        ok, res = safety.write_file(item["path"], item["content"])
        memory.update_command(req.id, "approved" if ok else "error", res, 0 if ok else -1)
        pending.pop(req.id, None)
        return {"ok": ok, "exit_code": 0 if ok else -1,
                "output": (f"Dosya yazildi: {res}" if ok else res)}

    out, code = await asyncio.to_thread(safety.run_command, item["command"])
    memory.update_command(req.id, "approved", out, code)
    pending.pop(req.id, None)
    return {"ok": code == 0, "exit_code": code, "output": out}


@app.get("/api/command-log")
async def command_log(limit: int = 50) -> Dict[str, Any]:
    return {"items": memory.command_log(limit)}



# --- TUM API ROTALARI BITTI; simdi statik dosya yakalayici (en sonda olmali) ---
@app.get("/{full_path:path}")
async def static_files(full_path: str) -> Response:
    """Kok dizinden statik dosyalari servis eder (index.html -> styles.css, app.js, vendor/...)."""
    if full_path in ("", "index.html"):
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
    candidate = os.path.normpath(os.path.join(STATIC_DIR, full_path))
    base = os.path.normpath(STATIC_DIR)
    if candidate.startswith(base) and os.path.isfile(candidate):
        return FileResponse(candidate)
    return JSONResponse({"error": "bulunamadi", "path": full_path}, status_code=404)


START_TIME = time.time()
