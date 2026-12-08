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
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

# =====================================================================
# KONSOL PENCERESI KAPATMA
# ---------------------------------------------------------------------
# Alt yordamlar (PowerShell, cmd, taskkill, nvidia-smi) cagrildiginda
# masaustunde siyah pencere acilip kapaniyordu. Tum alt yordam cagrilari
# CREATE_NO_WINDOW ile baslatilir: arka planda calisir, pencere gorunmez.
# =====================================================================
import subprocess as _subprocess  # noqa: E402

_NO_WINDOW = getattr(_subprocess, "CREATE_NO_WINDOW", 0x08000000)

if os.name == "nt" and not getattr(_subprocess, "_jarvis_no_window", False):
    _g_run = _subprocess.run
    _g_popen = _subprocess.Popen

    def _run_gizli(*args, **kwargs):
        if kwargs.get("creationflags") is None:
            kwargs["creationflags"] = _NO_WINDOW
        return _g_run(*args, **kwargs)

    def _popen_gizli(*args, **kwargs):
        if kwargs.get("creationflags") is None:
            kwargs["creationflags"] = _NO_WINDOW
        return _g_popen(*args, **kwargs)

    _subprocess.run = _run_gizli
    _subprocess.Popen = _popen_gizli
    _subprocess._jarvis_no_window = True

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import safety
import gemini
import worker
import features
import features2
import agents
import translator
try:
    import corpus
except Exception:
    corpus = None
try:
    import weather
except Exception:
    weather = None
try:
    import websearch
except Exception:
    websearch = None
try:
    import modelmgr
except Exception:
    modelmgr = None
try:
    import systems
except Exception:
    systems = None
try:
    import browser as browsermod
except Exception:
    browsermod = None
try:
    import orchestrator
except Exception:
    orchestrator = None
try:
    import uretim
except Exception:
    uretim = None
try:
    import saglik as saglikmod
except Exception:
    saglikmod = None
try:
    import donanim as donanimmod
except Exception:
    donanimmod = None
try:
    import tarayici_kopru as tarayicipenk
except Exception:
    tarayicipenk = None
try:
    import gorsel as gorselmod
except Exception:
    gorselmod = None
try:
    import kontrol as kontrolmod
except Exception:
    kontrolmod = None
try:
    import temizlik as temizlikmod
except Exception:
    temizlikmod = None
from llm import LlamaClient
from memory import Memory

STATIC_DIR = os.path.join(BASE_DIR, "static")
CONTEXT_TOKENS = int(os.environ.get("JARVIS_CTX", "16384"))
RESERVED_TOKENS = 1600
MAX_PROMPT_TOKENS = int(os.environ.get("JARVIS_MAX_PROMPT", "6000"))  # degisken baglam butcesi (16K pencere icinde genis)
CHARS_PER_TOKEN = 2.8
LLM_URL = os.environ.get("JARVIS_LLM_URL", "http://127.0.0.1:8080")

SYSTEM_PROMPT = """Sen JARVIS'sin. Kurallar:
- SADECE kullanici mesajindaki istegi yap; kafasina gore ek is yapma.
- Bildiginden baska bir sey uydurma. Emin degilsen "bilmiyorum" de.
- Is komutu: <CMD reason="aciklama">komut</CMD>
- Dosya yazma: <WRITE path="dosya.py">kod</WRITE>
- Sadece proje klasorune yaz. Sistem klasorlerine dokunma. Silme yok.
- En fazla 3 cumle, Turkce."""

CMD_RE = re.compile(r'<CMD(?:\s+reason="([^"]*)")?\s*>(.*?)</CMD>', re.S)
WRITE_RE = re.compile(r'<WRITE\s+path="([^"]+)"\s*>(.*?)</WRITE>', re.S)
# Metne dayali arac cagrisi: model <SYS id="sistem-id">sorgu</SYS> yazar.
# Sunucu bu etiketi ayiklar, sistemi calistirir ve sonucu modele geri besler.
SYS_RE = re.compile(r'<SYS\s+id="([^"]*)"\s*>(.*?)</SYS>', re.S | re.I)
SHELL_RE = re.compile(r'```(?:bash|sh|shell|cmd|powershell|ps1)\s*\n(.*?)```', re.S | re.I)
# Kucuk modeller bazen etiket yerine "Komut: `dir`" gibi satir ici bicim yazar.
INLINE_CMD_RE = re.compile(r'(?:Komut|Command)\s*:\s*`([^`\n]{1,200})`', re.I)
INLINE_CMD_OPEN_RE = re.compile(
    r'(?:K|Ko|Kom|Komm|Komu|Komut|C|Ca|Com|Comm|Comman|Comman|Command)'
    r'\s*:?\s*(?:`[^`\n]*)?$', re.I)
# Tek/ikili tirnak isareti ile baslamis yarim kod blogu ("`" veya "``")
TICK_RE = re.compile(r"(?<!`)`{1,2}(?!`)$")

# YariM gelen etiketleri (ornegin "<CMD reason=\"x\">" sonra "dir</CMD>")
# yakalayabilmek icin: acilis etiketi goruldu ama kapanis etiketi henuz yoksa
# metni tamponda tutuyoruz.
CMD_OPEN_RE = re.compile(r'<CMD\b', re.I)
CMD_CLOSE_RE = re.compile(r'</CMD>', re.I)
WRITE_OPEN_RE = re.compile(r'<WRITE\b', re.I)
WRITE_CLOSE_RE = re.compile(r'</WRITE>', re.I)
SYS_OPEN_RE = re.compile(r'<SYS\b', re.I)
SYS_CLOSE_RE = re.compile(r'</SYS>', re.I)
# Etiket adinin yarisi: model "<CMD" etiketini "<", "CMD", " reason=..." gibi
# parcalara bolup gonderebiliyor. Yarim etiket adi de tamponda tutulmali.
PARTIAL_TAG_RE = re.compile(r'<(?:C(?:M(?:D)?)?|W(?:R(?:I(?:T(?:E)?)?)?)?|S(?:Y(?:S)?)?)?$', re.I)
FENCE_RE = re.compile(r'```')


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
            m_sys = SYS_RE.search(self.buf)
            if m_cmd:
                cands.append((m_cmd.start(), "cmd", m_cmd))
            if m_wr:
                cands.append((m_wr.start(), "write", m_wr))
            if m_sys:
                cands.append((m_sys.start(), "sys", m_sys))
            if m_sh and not (CMD_RE.search(m_sh.group(1)) or WRITE_RE.search(m_sh.group(1))):
                # Kod blogunun ICINDE CMD/WRITE etiketi varsa etiketi tercih et
                # (kucuk modeller etiketi kod blogunun icine koyabiliyor).
                cands.append((m_sh.start(), "shell", m_sh))
            m_inl = INLINE_CMD_RE.search(self.buf)
            if m_inl:
                cands.append((m_inl.start(), "inline", m_inl))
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
            elif kind == "inline":
                komut = (match.group(1) or "").strip()
                if komut:
                    out.append({"kind": "cmd", "command": komut,
                                "reason": "satir ici komut"})
            elif kind == "sys":
                out.append({"kind": "sys",
                            "sys_id": (match.group(1) or "").strip(),
                            "sorgu": (match.group(2) or "").strip()})
            else:
                out.append({"kind": "write",
                            "path": (match.group(1) or "").strip(),
                            "content": match.group(2) or ""})
            self.buf = self.buf[match.end():]

        hold = self._hold_index()
        if hold is None:
            safe = self.buf
            self.buf = ""
        else:
            safe = self.buf[:hold]
            self.buf = self.buf[hold:]
        if safe:
            out.append({"kind": "token", "text": safe})
        return out

    def _hold_index(self) -> Optional[int]:
        """Tamamlanmamis etiket/code blogun basladigi indeks (yoksa None).

        Model cikisi parca parca gelir. Acilis etiketi ("<CMD reason=\"x\">")
        ile kapanis etiketi ("</CMD>") ayri parcalar halinde gelirse tam
        etiket hicbir zaman tek tamponda durmaz ve metin olarak sizar.
        Bu yuzden kapanis gelene kadar metin tamponda tutulur.
        """
        # ONCE tamamlanmamis ACIK etiket ara (en sagdan sola), SONRA
        # yarim etiket adi. Aksi halde metin "<CMD ...>dir<" gibi yarim
        # kaldiginda sondaki "<" yarim etiket adi sanilip metin erkenden
        # akisa verilir ve etiket kirilir.
        idx = self.buf.rfind("<")
        while idx != -1:
            tail = self.buf[idx:]
            if CMD_OPEN_RE.match(tail):
                if not CMD_CLOSE_RE.search(tail):
                    return idx
                break
            if WRITE_OPEN_RE.match(tail):
                if not WRITE_CLOSE_RE.search(tail):
                    return idx
                break
            if SYS_OPEN_RE.match(tail):
                if not SYS_CLOSE_RE.search(tail):
                    return idx
                break
            idx = self.buf.rfind("<", 0, idx)

        # Yarim etiket adi ("<", "<C", "<CM", "<W" ...)
        idx = self.buf.rfind("<")
        while idx != -1:
            tail = self.buf[idx:]
            if PARTIAL_TAG_RE.match(tail):
                return idx
            idx = self.buf.rfind("<", 0, idx)
        # Markdown kod blogu yarim kalmis olabilir
        if len(FENCE_RE.findall(self.buf)) % 2 == 1:
            f = self.buf.rfind("```")
            if f != -1:
                return f
        # Satir ici komut yarim kalmis olabilir: "Komut: `dir"
        # ONCE bakilir: tirnak kontrolu bunun oncesinde olursa "Komut: "
        # oneki metin olarak akip gider ve satir ici komut kaybolur.
        m_open = INLINE_CMD_OPEN_RE.search(self.buf)
        if m_open:
            return m_open.start()
        # Tirnak isareti ile baslayan yarim kod blogu ("`" veya "``")
        m_tick = TICK_RE.search(self.buf)
        if m_tick:
            return m_tick.start()
        return None

    def flush(self) -> List[Dict[str, Any]]:
        if not self.buf:
            return []
        out = [{"kind": "token", "text": self.buf}]
        self.buf = ""
        return out


class ChatReq(BaseModel):
    message: str
    temperature: float = 0.6
    max_tokens: int = 400
    mode: str = "auto"   # auto | local | worker (Gemini isci)
    escalate: bool = True   # yerel model bilmezse Gemini'ye sor
    canli_ceviri: bool = False   # arayuz canli ceviriyi kendi yonetir


async def warmup_llm() -> None:
    """Sistem promptunu bir kez isletip KV onbellegini doldurur.

    llama.cpp ayni prefix ile gelen isteklerde onbellegi yeniden kullanir.
    Bu ısınma olmazsa ilk gercek mesajda sistem promptu (~300 token)
    sifirdan degerlendirilir ve cevap 1-3 dakika gecikir.
    """
    async def _warm() -> None:
        try:
            await client.stream_chat(
                [{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": "hazir"}],
                temperature=0.1, max_tokens=1)
            METRICS["warmup"] = True
        except Exception:
            pass

    asyncio.create_task(_warm())


class ApproveReq(BaseModel):
    id: str
    approved: bool


class AnalyzeReq(BaseModel):
    message: str = ""


class TranslateReq(BaseModel):
    text: str = ""
    target: str = "en"
    provider: Optional[str] = None


class FsOpenReq(BaseModel):
    path: str = ""


class HistoryEditReq(BaseModel):
    id: int
    content: str = ""


class SystemRunReq(BaseModel):
    id: str = ""
    sorgu: str = ""


class ModelActivateReq(BaseModel):
    model: str = ""


class BrowserReq(BaseModel):
    url: str = ""
    sorgu: str = ""
    komut: str = ""
    dosya_adi: str = ""


class StyleReq(BaseModel):
    seviye: str = ""


app = FastAPI(title="Jarvis", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# KV onbellegi isitma olayini kaydet (app nesnesi olustuktan sonra)
app.on_event("startup")(warmup_llm)

client = LlamaClient(base_url=LLM_URL)
memory = Memory()
pending: Dict[str, Dict[str, Any]] = {}
STATE: Dict[str, Any] = {"mode": "idle"}
METRICS: Dict[str, Any] = {"tps": 0.0, "prompt_tps": 0.0, "ctx_used": 0, "last_ms": 0}
# Aktif oturum (ozellik 3): sohbet, ozet ve gecmis bu oturuma bagli.
ACTIVE_SESSION: int = 1
# Performans gecmisi (ozellik 11) - sparkline icin kayan tampon.
_PERF_HIST: List[float] = []

try:
    os.makedirs(os.path.join(BASE_DIR, "static"), exist_ok=True)
    app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
except Exception:
    pass


_MODEL_CACHE: Dict[str, Any] = {"name": None, "ts": 0.0}
MODEL_CACHE_TTL = 60.0


async def model_display_name() -> str:
    """LLM sunucusunda gercekten yuklenen modeli raporlar.

    Sonuc 60 sn onbelleklenir; aksi halde her /api/metrics cagrisinda
    llama-server'a istek atilir ve model uretimi sirasinda yanitlar
    20-60 sn gecikmeye duşer (CPU darligi).
    """
    now = time.time()
    if _MODEL_CACHE["name"] and (now - _MODEL_CACHE["ts"]) < MODEL_CACHE_TTL:
        return _MODEL_CACHE["name"]

    name = ""
    try:
        names = await client.models()
        if names:
            name = os.path.basename(names[0]).replace(".gguf", "")
    except Exception:
        pass
    if not name:
        for candidate in ("gemma-3-4b-it-Q4_K_M.gguf", "gemma-3-4b-it-Q5_K_M.gguf",
                          "qwen2.5-0.5b-instruct-q4_k_m.gguf"):
            if os.path.exists(os.path.join(os.path.dirname(BASE_DIR), "models", candidate)):
                name = candidate.replace(".gguf", "")
                break
    if not name:
        name = "bilinmiyor"
    _MODEL_CACHE["name"] = name
    _MODEL_CACHE["ts"] = now
    return name


def clean_prompt_text(text: str) -> str:
    """Prompta girecek metni guvenli hale getirir.

    Bellek notlari icinde <CMD>, {{, {% gibi diziler olabilir; bunlar
    llama.cpp'nin jinja sablon cozumleyicisini bozup HTTP 400 yasatir.
    """
    if not text:
        return ""
    out = str(text)
    out = re.sub(r"<\s*(?:CMD|WRITE)\b[^>]*>.*?<\s*/\s*(?:CMD|WRITE)\s*>",
                  " [komut blogu] ", out, flags=re.S | re.I)
    out = re.sub(r"<\s*/?\s*(?:CMD|WRITE)\b[^>]*>", " ", out, flags=re.I)
    out = out.replace("{{", " ").replace("{%", " ").replace("%}", " ").replace("}}", " ")
    return out


def prepare_messages(user_text: str, model_text: Optional[str] = None,
                      sohbet: bool = False,
                      ek_baglam: str = "") -> List[Dict[str, str]]:
    """Baglami hazirlar.

    HIZ NOTU (onemli): llama.cpp'nin KV onbellegi, yeni promptun onceki
    promptun bir ONEKI olmasi durumunda calisir. Bu yuzden:
      * Sistem promptu TEK ve sabit mesaj olarak basta durur.
      * Degisken icerik (ozet + bellek notlari) EN SONDAl user mesajina
        eklenir; boylece onbellek her turda buyur ve sadece yeni mesaj
        yeniden degerlendirilir.
      * Gecmis user/assistant siralamasi korunur (Gemma 3 sablonu bunu
        zorunlu kilar).
    """
    ceviri_acik = bool(translator.AYAR.get("aktif"))
    if sohbet:
        sistem = (agents.SOHBET_SYSTEM_PROMPT_EN if ceviri_acik
                  else agents.SOHBET_SYSTEM_PROMPT)
    else:
        sistem = agents.SYSTEM_PROMPT_EN if ceviri_acik else SYSTEM_PROMPT
    # Konusma ustupu (samimi / kufurlu) sistem promptuna eklenir.
    ustup_prompt = str(_USTUP_AYAR.get("prompt") or "").strip()
    if ustup_prompt:
        sistem = sistem + chr(10) + "- Ton: " + ustup_prompt
    msgs: List[Dict[str, str]] = [{"role": "system", "content": sistem}]

    # --- Degisken baglam (ozet + bellek notlari) ONCE hesaplanir.
    # Bu blok promptun en buyuk parcasidi; kisa tutmak ilk token suresini
    # dogrudan belirler (bu makinede her token ~63 ms).
    ctx: List[str] = []
    summary = memory.latest_summary(session_id=ACTIVE_SESSION)
    if summary:
        ctx.append("Onceki ozet: " + summary[:120])
    try:
        hits = memory.search(user_text, limit=1)
    except Exception:
        hits = []
    if hits:
        lines = []
        for h in hits:
            stamp = time.strftime("%d.%m %H:%M", time.localtime(h["ts"]))
            lines.append("- [" + stamp + "] " + clean_prompt_text(h["content"])[:110])
        ctx.append("Gecmis notu: " + " ".join(lines))
    if ek_baglam:
        ctx.append(ek_baglam)

    total_budget = min(MAX_PROMPT_TOKENS, ACTIVE_CTX - RESERVED_TOKENS)
    ctx_text = "\n\n".join(ctx)
    budget = total_budget - est_tokens(sistem) - est_tokens(ctx_text)

    # Gecmis kisitli: zayif CPU'da uzun baglam her turde yeniden
    # degerlendirilir (yavas). Prompt onbellegi (LCP) sayesinde sabit
    # onek (sistem promptu) yeniden kullanilir.
    recent = memory.recent_messages(session_id=ACTIVE_SESSION, limit=6)

    kept: List[Dict[str, str]] = []
    used = 0
    for m in reversed(recent):
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if content == user_text:
            continue  # ayni mesaj iki kez gonderilmesin
        t = est_tokens(content) + 6
        if used + t > max(budget, 40):
            break
        used += t
        kept.append({"role": m.get("role", "user"), "content": content})
    kept.reverse()

    last_role = "system"
    for m in kept:
        role = m["role"] if m["role"] in ("user", "assistant") else "user"
        if role == last_role:
            # Art arda ayni rol: onceki mesaja birlestir (sablon kurali)
            msgs[-1]["content"] += "\n\n" + m["content"]
        else:
            msgs.append({"role": role, "content": m["content"]})
            last_role = role

    # Sondaki 'user' mesajini dusur: yerine kendi mesajimizi koyacagiz.
    while len(msgs) > 1 and msgs[-1]["role"] != "user":
        msgs.pop()
    if len(msgs) > 1 and msgs[-1]["role"] == "user":
        msgs.pop()

    son_mesaj = model_text if model_text else user_text
    final = ("\n\n".join(ctx) + "\n\n" + son_mesaj) if ctx else son_mesaj
    METRICS["ctx_used"] = used
    msgs.append({"role": "user", "content": final})
    return msgs


async def maybe_summarize() -> None:
    """Eski mesajlari ozetleyerek 16K pencereyi korur."""
    try:
        total = 0
        rows = memory.recent_messages(session_id=ACTIVE_SESSION, limit=400)
        for r in rows:
            total += est_tokens(r["content"]) + 6
        if total < ACTIVE_CTX * 0.65:
            return
        old = memory.recent_messages(session_id=ACTIVE_SESSION, limit=400)[:12]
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
            memory.add_summary(summary.strip(), session_id=ACTIVE_SESSION)
            memory.delete_oldest(len(old), session_id=ACTIVE_SESSION)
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


@app.get("/api/agents/status")
async def agents_status() -> Dict[str, Any]:
    """Alt ajanlarin durumu (Sohbet Muhafizi + Komut Avcisi)."""
    return agents.durum()


@app.post("/api/agents/analyze")
async def agents_analyze(req: AnalyzeReq) -> Dict[str, Any]:
    """Mesaji analiz eder: sohbet mi, yazilim gorevi mi? (yan etkisiz)"""
    return agents.analiz_et(req.message or "")


@app.get("/api/detect-language")
async def detect_language(q: str = "") -> Dict[str, Any]:
    """Dil tespiti (157 dil kapsami)."""
    return translator.dil_tespit(q or "")


@app.post("/api/translate")
async def translate(req: TranslateReq) -> Dict[str, Any]:
    """Metni cevirir (kod bloklari korunur).

    Yerel saglayici llama-server'i senkron cagirir ve kendi event loop'unu
    kurar; bu yuzden async isleyicinin icinde dogrudan cagrilmamali.
    (Dogrudan cagrildiginda yerel saglayici aninda basarisiz oluyordu.)
    """
    return await asyncio.to_thread(translator.cevir, req.text or "",
                                   req.target or "en", req.provider or None)


@app.get("/api/translator/status")
async def translator_status() -> Dict[str, Any]:
    """Ceviri katmaninin durumu."""
    return translator.durum()


class TranslatorSettingsReq(BaseModel):
    aktif: Optional[bool] = None
    saglayici: Optional[str] = None
    yanit_dili: Optional[bool] = None


@app.post("/api/translator/settings")
async def translator_settings(req: TranslatorSettingsReq) -> Dict[str, Any]:
    """Ceviri katmani ayarlarini degistirir (aktif / saglayici / yanit dili)."""
    ayar = {}
    if req.aktif is not None:
        ayar["aktif"] = bool(req.aktif)
    if req.saglayici:
        ayar["saglayici"] = str(req.saglayici).strip().lower()
    if req.yanit_dili is not None:
        ayar["yanit_dili"] = bool(req.yanit_dili)
    translator.ayarla(**ayar)
    return translator.durum()



# ---------------------------------------------------------------------
# YEREL VERI DEPOSU (internet kesintisinde guncel veri kaynagi)
# ---------------------------------------------------------------------
# Indirilen arsivler (hava durumu, saglik, acil durum, cografi, ekologi)
# FTS5 ile indekslenir; sohbet sirasinda otomatik olarak aranir ve
# bulunan kaynaklar modele baglam olarak verilir.
_CORPUS_DURUM: Dict[str, Any] = {"ts": 0.0, "belge": 0}
_INDEX_DURUM: Dict[str, Any] = {"calisiyor": False, "sonuc": None, "ts": 0.0}

# Islem komutu kaliplari: bu kelimelerden biri varsa mesaj "gorev" sayilir
# ve Gemini iscine gider; yerel veriyle arastirmaya yonlendirilmez.
_ISLEM_KALIBI = re.compile(
    r"\b(yaz|yazdir|olustur|oluştur|uret|üret|derle|calistir|çalıştır|kodla|"
    r"implement|ekle|sil|duzelt|düzelt|kur|yukle|yükle|indir|ac|aç|"
    r"guncelle|güncelle|optimize|refactor|ayikla|ayıkla)\b", re.I)


def _islem_komutu(metin: str) -> bool:
    """Mesaj acik bir yazma/derleme islemi iceriyor mu?

    Arastirma sorulari ("deprem", "hava durumu nasil") islem komutu
    sayilmaz; boylece yerel veri korpusu oncelikli devreye girer.
    """
    if not metin:
        return False
    try:
        return bool(_ISLEM_KALIBI.search(metin))
    except Exception:
        return False


def _hata_olayi_mi(olay: str) -> bool:
    """SSE olayi hata olayi mi (yerel modele dönmek icin)?"""
    try:
        return bool(re.search(r'"type"\s*:\s*"error"', str(olay or "")))
    except Exception:
        return False


# ---------------------------------------------------------------------
# HAVA DURUMU / WEB ARAMASI (guncel bilgi, ucretsiz HTTP)
# ---------------------------------------------------------------------

_HAVA_KELIMELERI = ("hava durumu", "hava nasil", "sicaklik", "sıcaklık",
                    "yagmur", "yağmur", "ruzgar", "rüzgar", "tahmin",
                    "bulutlu", "dondur", "kar yag", "nem orani", "hava kodu",
                    "weather", "temperature", "forecast")

_WEB_KELIMELERI = ("internet", "web", "arastir", "araştır", "guncel", "güncel",
                   "haber", "fiyat", "kurlar", "doviz", "döviz", "kripto",
                   "bitcoin", "news", "latest", "search", "wikipedia",
                   "istatistik", "veri kaynagi", "link ver")

_BELIRSIZ_IMARELERI = ("bilmiyorum", "bilmiyorum", "emin degilim",
                       "emin olamiyorum", "bilgim yok", "bilgimiz yok",
                       "veri yok", "dogulayamiyorum", "doğrulayamıyorum",
                       "i don't know", "not sure", "cannot verify",
                       "bilmiyorsun", "fikrim yok")


def _sehir_tespit(mesaj: str) -> str:
    """Mesajdaki sehir adini bulur (weather modulu listesi)."""
    if weather is None:
        return ""
    m = (mesaj or "").lower()
    en_iyi = ""
    for ad in weather.SEHIRLER:
        if ad in m and len(ad) > len(en_iyi):
            en_iyi = ad
    return en_iyi


def _hava_istegi(mesaj: str) -> bool:
    m = (mesaj or "").lower()
    return any(k in m for k in _HAVA_KELIMELERI)


def _hava_bloku(mesaj: str):
    """Hava durumu baglami (canli + 16 gunluk tahmin)."""
    if weather is None or not _hava_istegi(mesaj):
        return "", {}
    sehir = _sehir_tespit(mesaj) or "istanbul"
    try:
        veri = weather.guncel(sehir)
    except Exception:
        veri = {}
    if not veri.get("ok"):
        return "", {}
    try:
        blok = weather.blokla(veri)
    except Exception:
        blok = ""
    return blok, veri


def _web_istegi(mesaj: str, arama_sonuc: list) -> bool:
    m = (mesaj or "").lower()
    if _islem_komutu(mesaj):
        return False
    if any(k in m for k in _WEB_KELIMELERI):
        return True
    return False


def _web_bloku(mesaj: str, arama_sonuc: list):
    """Ucretsiz HTTP saglayicilarindan web aramasi baglami."""
    if websearch is None or not _web_istegi(mesaj, arama_sonuc):
        return "", {}
    try:
        veri = websearch.ara(mesaj, 5)
    except Exception:
        veri = {}
    if not veri.get("ok"):
        return "", {}
    try:
        blok = websearch.blokla(veri)
    except Exception:
        blok = ""
    return blok, veri


def _sistem_calistir(kimlik: str, sorgu: str) -> Dict[str, Any]:
    """Sistem kayit defterinden bir sistemi calistirir (guvenli sarmalayici)."""
    if systems is None:
        return {"ok": False, "ad": str(kimlik), "cikti": "",
                "hata": "Sistem modulu yuklu degil.", "kategori": "diger"}
    try:
        return systems.calistir(str(kimlik or "").strip().lower(), str(sorgu or ""))
    except Exception as exc:
        return {"ok": False, "ad": str(kimlik), "cikti": "",
                "hata": str(exc)[:200], "kategori": "diger"}


def _sistem_katalog_ozeti(limit: int = 40) -> str:
    """Modele verilecek kisa sistem listesi (kimlik + ad)."""
    if systems is None:
        return ""
    try:
        hepsi = systems.listele()
    except Exception:
        return ""
    satirlar = []
    for s in hepsi[:limit]:
        satirlar.append(s.get("id", "") + " = " + str(s.get("ad", "")))
    if not satirlar:
        return ""
    return ("KULLANILABILIR SISTEMLER (id = ad): "
            + "; ".join(satirlar) + ". Ihtiyac duyarsan "
            + '"<SYS id=\"kimlik\">sorgu</SYS>" yazarak arac cagir.')


_SISTEM_STOP = set(
    "bir bu ve ile icin gibi ne nasil neden hangi kim nerede ne zaman "
    "acikla anlat ver verir al verilen sonra daha cok az cok".split())


def _sistem_eslestir(mesaj: str, en_fazla: int = 2) -> List[Dict[str, Any]]:
    """Mesajdaki kelimelere gore en uygun sistemleri secer.

    Model zayif oldugu icin arac cagirmasi modele birakilmaz: sunucu
    metni kendisi okur, katalogdaki sistem adlariyla eslestirir ve uygun
    sistemi calistirir. Model sadece sonucu okur.
    """
    if systems is None:
        return []
    try:
        hepsi = systems.listele()
    except Exception:
        return []
    dusuk = (mesaj or "").lower()
    kelimeler = set(re.findall(r"[a-z0-9]+", dusuk))
    kelimeler = {k for k in kelimeler if len(k) > 2 and k not in _SISTEM_STOP}
    # Turkce ekler: "istanbulda" -> "istanbul", "ankara'da" -> "ankara".
    for k in list(kelimeler):
        for ek in ("lar", "ler", "da", "de", "ta", "te", "ya", "ye", "in", "i", "n"):
            if len(k) > len(ek) + 3 and k.endswith(ek):
                kelimeler.add(k[:-len(ek)])
                break
    if not kelimeler:
        return []
    puanli = []
    # Mesajda acikca gecen sehir varsa onun sistemi onceliklidir.
    sehirler = []
    if weather is not None:
        try:
            for ad in weather.SEHIRLER:
                if str(ad).lower() in kelimeler:
                    sehirler.append(str(ad).lower())
        except Exception:
            pass
    # Para birimi / finans kelimeleri de guclu bir gostergedir.
    finans = kelimeler & set(["usd", "eur", "gbp", "jpy", "try", "tl", "doviz",
                              "kuru", "para", "bist", "borsa", "altin", "gumus",
                              "petrol", "bitcoin", "btc", "kripto", "faiz"])
    for s in hepsi:
        havuz = set(re.findall(r"[a-z0-9]+",
                               (str(s.get("ad", "")) + " " + str(s.get("id", "")) + " "
                                + str(s.get("not", ""))).lower()))
        kesisim = kelimeler & havuz
        if not kesisim and not sehirler:
            continue
        puan = len(kesisim)
        ad = str(s.get("ad", "")).lower()
        if ad in dusuk:
            puan += 3
        # Sistem adinda mesajdaki sehir geciyorsa cok guclu eslesmedir.
        for sehir in sehirler:
            if sehir in ad:
                puan += 20
                break
        # Finans kelimesi sistem adinda da geciyorsa guclu eslesmedir.
        for kelime in finans:
            if kelime in ad or kelime in str(s.get("id", "")).lower():
                puan += 12
                break
        # Sehir belirtilmemisse sehir sistemleri yaniltici olur; atlanir.
        if not sehirler and "hava" in str(s.get("id", "")).lower():
            continue
        for kelime in kelimeler:
            if len(kelime) > 3 and kelime in ad:
                puan += 5
                break
        puanli.append((puan, s.get("id", ""), s))
    puanli.sort(key=lambda x: -x[0])
    return [x[2] for x in puanli[:en_fazla]]


def _sistem_bloku(mesaj: str):
    """Metne gore secilen sistemlerin ciktisi (baglam olarak modele gider)."""
    if systems is None:
        return "", []
    secilen = _sistem_eslestir(mesaj, 2)
    if not secilen:
        return "", []
    bloklar = []
    hepsi = []
    for s in secilen:
        try:
            sonuc = systems.calistir(s["id"], mesaj)
        except Exception as exc:
            sonuc = {"ok": False, "ad": s.get("ad", s["id"]), "cikti": "",
                     "hata": str(exc)[:160]}
        hepsi.append(sonuc)
        if not sonuc.get("ok"):
            continue
        bloklar.append("[ARAC: " + str(sonuc.get("ad", s["id"])) + "] "
                      + str(sonuc.get("cikti", ""))[:600])
    if not bloklar:
        return "", hepsi
    return ("ARAC SONUCLARI (canli veri; bu veriden cevap ver):\n"
            + "\n".join(bloklar)), hepsi


# ---------------------------------------------------------------------
# Konusma ustupu: samimi / kufurlu. Kullanici ayarlar.
# ---------------------------------------------------------------------

# BASE_DIR app/ klasorudur; veri dosyalari proje kokundeki data/ altindadir.
_USTUP_DOSYA = os.path.join(os.path.dirname(BASE_DIR), "data", "ustup.json")

_USTUP_SEVIYELER = {
    "kapali": {"ad": "kapali", "aciklama": "Resmi ve profesyonel anlatim.",
                "prompt": "", "kufur": False},
    "samimi": {"ad": "samimi", "aciklama": "Samimi, arkada gibi konus.",
                "prompt": ("Konusma tonunda ve samimi ol; teknik ve dogru kal, "
                           "ama kurumsal bir uslub kullanma."), "kufur": False},
    "kufurlu": {"ad": "kufurlu", "aciklama": "Kaba ve yaratici dil kullanabilir.",
                 "prompt": ("Kullaniciyla samimi ve kaba konusabilirsin; "
                            "kufur kullanabilirsin ama ABARTMA. Mizahi ve "
                            "yaratici ol, kullaniciyi rahatsiz etme. Dogru "
                            "bilgiyi yine ver."), "kufur": True},
}

_USTUP_AYAR = dict(_USTUP_SEVIYELER["samimi"])


def _ustup_kaydet(ayar: Dict[str, Any]) -> None:
    try:
        os.makedirs(os.path.dirname(_USTUP_DOSYA), exist_ok=True)
        with open(_USTUP_DOSYA, "w", encoding="utf-8") as fh:
            json.dump({"ad": ayar.get("ad", "samimi")}, fh,
                      ensure_ascii=False)
    except Exception:
        pass


def _ustup_yukle() -> Dict[str, Any]:
    global _USTUP_AYAR
    try:
        with open(_USTUP_DOSYA, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
        ad = str((veri or {}).get("ad") or "").lower()
        if ad in _USTUP_SEVIYELER:
            _USTUP_AYAR = dict(_USTUP_SEVIYELER[ad])
            _USTUP_AYAR["ad"] = ad
    except Exception:
        pass
    return dict(_USTUP_AYAR)


_ustup_yukle()


# ---------------------------------------------------------------------
# Konusma Ani Motoru (v1.13) yardimcilari
# ---------------------------------------------------------------------

try:
    DEVRE = saglikmod.DevreKesici(esik=3, bekleme_sn=60) if saglikmod else None
except Exception:
    DEVRE = None


def _niyet_hazirla(mesaj: str) -> Dict[str, Any]:
    """Mesaj icin niyet, varlik ve baglam devralma bilgisini hazirlar."""
    bos = {"ana": "sohbet", "guven": 0.3, "etiketler": [], "varliklar": {},
           "devral": [], "netlestir": "", "coklu": [], "sistemler": []}
    if orchestrator is None:
        return bos
    try:
        niyet = orchestrator.niyet_tespit(mesaj)
        slot = orchestrator.slot_cikar(mesaj)
        try:
            gecmis = memory.recent_messages(session_id=ACTIVE_SESSION, limit=6)
        except Exception:
            gecmis = []
        devral = orchestrator.baglam_devral(mesaj, gecmis)
        if devral.get("sehir") and not slot.get("sehir"):
            slot["sehir"] = devral["sehir"]
        if devral.get("para") and not slot.get("para"):
            slot["para"] = devral["para"]
        niyet["guven"] = orchestrator.guven_skoru(niyet, mesaj)
        return {"ana": niyet.get("ana", "sohbet"), "guven": niyet.get("guven", 0.3),
                "etiketler": niyet.get("etiketler", []), "varliklar": slot,
                "devral": devral.get("devralindi", []),
                "netlestir": orchestrator.netlestir_iste(niyet, slot),
                "coklu": orchestrator.coklu_niyet(mesaj),
                "sistemler": orchestrator.sistem_sec(mesaj, niyet, slot, en_fazla=2)}
    except Exception:
        return bos


def _url_bul(mesaj: str) -> str:
    """Mesajdan ilk http(s) adresi."""
    m = re.search(r"https?://[^\s`'\"]+", mesaj or "")
    if m:
        return m.group(0).rstrip(".,)")
    return ""


def _gorsel_kaynak(mesaj: str) -> str:
    """Mesajdan gorsel kaynagi (adres veya dosya yolu)."""
    m = re.search(r"https?://[^\s`'\"]+\.(?:png|jpe?g|webp|bmp|gif)",
                  mesaj or "", re.I)
    if m:
        return m.group(0)
    m2 = re.search(r"([A-Za-z]:\\[^\s`'\"]+\.(?:png|jpe?g|webp|bmp|gif))",
                   mesaj or "", re.I)
    if m2:
        return m2.group(1)
    return ""


def _yeni_blok(mesaj: str, ork: Dict[str, Any]) -> Any:
    """v1.14: model tarayicisi, gorsel, masaustu kontrolu ve sistem bakimi.

    Doner: (baglam_metni, veri_sozlugu)
    """
    niyet = (ork or {}).get("ana", "")
    m = (mesaj or "").lower()
    blok = ""
    veri: Dict[str, Any] = {}
    try:
        if niyet == "tarayici" and tarayicipenk is not None:
            url = _url_bul(mesaj)
            if url:
                ac = tarayicipenk.ac(url)
                icerik = ""
                try:
                    if browsermod is not None:
                        sayfa = browsermod.sayfa_oku(url, max_karakter=2500)
                        icerik = str(sayfa.get("icerik", ""))[:1200]
                except Exception:
                    icerik = ""
                blok = ("MODEL TARAYICISI ACILDI (gorunur): " + url + chr(10)
                        + "SEKME SAYISI: " + str(ac.get("sekme", 0)) + chr(10)
                        + "Sayfa icerigi asagida.") + chr(10) + icerik
                veri["tarayici"] = {"url": url, "acildi": bool(ac.get("ok")),
                                    "icerik": icerik}
        elif niyet == "gorsel" and gorselmod is not None:
            kaynak = _gorsel_kaynak(mesaj)
            soru = "Bu gorselde ne goruyorsun? Turkce, ozet ama ayrintili anlat."
            sonuc = (gorselmod.gorunum(kaynak, soru) if kaynak
                     else gorselmod.ekran_acikla(soru))
            if sonuc.get("ok"):
                blok = "GORSEL ANALIZI:" + chr(10) + str(sonuc.get("metin", ""))[:1500]
            else:
                blok = "GORSEL ANALIZI YAPILAMADI: " + str(sonuc.get("not", ""))
            veri["gorsel"] = sonuc
        elif niyet == "kontrol" and kontrolmod is not None:
            durum = kontrolmod.durum()
            if not durum.get("aktif"):
                blok = ("MASAUSTU KONTROLU KAPALI. Kullanici panelden "
                        "'Kontrolu Ac' dediginde yazma ve tiklama yapilabilir.")
            else:
                sonuc: Dict[str, Any] = {"ok": False, "not": "komut bulunamadi"}
                komut = re.search(r"`([^`]{1,200})`", mesaj or "")
                if komut:
                    sonuc = kontrolmod.yaz(komut.group(1))
                else:
                    koord = re.search(r"(\d{2,4})\s*[,x]\s*(\d{2,4})", mesaj or "")
                    if koord:
                        sonuc = kontrolmod.tik(int(koord.group(1)),
                                               int(koord.group(2)))
                    elif "enter" in m:
                        sonuc = kontrolmod.tus("enter")
                    elif "tab" in m:
                        sonuc = kontrolmod.tus("tab")
                    elif "esc" in m or "escape" in m:
                        sonuc = kontrolmod.tus("esc")
                blok = "MASAUSTU KONTROL SONUCU: " + str(sonuc)
                veri["kontrol"] = sonuc
        elif niyet == "sistem_bakim" and temizlikmod is not None:
            analiz = temizlikmod.hizlilik_analizi()
            tarama = temizlikmod.tara()
            satirlar = []
            for o in analiz.get("oneriler", []):
                satirlar.append("- " + str(o.get("ad", "")) + ": "
                                + str(o.get("eylem", "")))
            blok = ("SISTEM BAKIM RAPORU:" + chr(10) + chr(10).join(satirlar)
                    + chr(10) + "Guvenli temizlenebilecek alan: "
                    + str(tarama.get("toplam_mb", 0)) + " MB"
                    + chr(10) + "Kullanici dosyalarina, uygulamalara ve "
                      "kayit defterine dokunulmaz.")
            veri["bakim"] = analiz
    except Exception as exc:
        blok = "v1.14 blogu hatasi: " + str(exc)
    return blok, veri


def _oneriler(mesaj: str, niyet: Dict[str, Any] = None,
              slot: Dict[str, Any] = None) -> List[str]:
    """Cevaptan sonra gosterilecek takip sorulari."""
    if orchestrator is None:
        return []
    try:
        return orchestrator.oneri_uret(mesaj, "", niyet or {}, slot or {})
    except Exception:
        return []

def _tarayici_arac(mesaj: str) -> str:
    """Mesajdan tarayici/terminal ihtiyacini sez ve araclari calistir.

    Kullanici "girip bak", "indir", "derle", "terminal" gibi seylerken
    model bu araclari cagirabilsin. Terminal ve tarayici ayni mesajda
    istenirse ikisi birlikte calisir; sonuc metin modele baglam olur.
    """
    if browsermod is None:
        return ""
    m = (mesaj or "").lower()
    bloklar = []
    # --- Terminal: komut verilmisse ---
    komut = ""
    for kalip in (r"(?:cmd|terminal|komut)\s*[:\-]?\s*`([^`]{2,120})`",
                 r"`([^`]{2,120})`"):
        m2 = re.search(kalip, mesaj or "", re.I)
        if m2:
            komut = (m2.group(1) or m2.group(2) or "").strip()
            break
    if komut and any(k in m for k in ("calistir", "çalıştır", "cmd", "terminal",
                                     "komut", "derle", "build", "kompile")):
        sonuc = _sistem_calistir_browser("terminal", komut)
        cikti = str(sonuc.get("cikti") or sonuc.get("hata") or "")
        cikti = re.sub(r"\n{3,}", chr(10) + chr(10), cikti).strip()
        bloklar.append("TERMINAL SONUCU (`" + komut + "`):" + chr(10) + cikti[:900])
    # --- Tarayici / indirme: URL veya arama sorgusu ---
    url = ""
    m3 = re.search(r"https?://[^\s`'\"<>]+", mesaj or "")
    if m3:
        url = m3.group(0).rstrip(".,)")
    elif any(k in m for k in ("girip bak", "incele", "ac ve oku", "sayfayi ac",
                              "tarayicida ara", "webde ara", "internette ara")):
        sorgu = (mesaj or "").strip()
        for kalip in (r"(?:ara|arayin|ac)\s+(?:[\"'])?([^\"'?.!]{3,80})",
                     r"(?:internet|web)",):
            m5 = re.search(kalip, sorgu, re.I)
            if m5 and m5.group(1):
                sorgu = m5.group(1).strip()
                break
        if sorgu:
            url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote(sorgu)
    if url:
        if any(k in m for k in ("indir", "download", "kaydet")):
            ind = _sistem_calistir_browser("indir", url)
            if ind.get("ok"):
                bloklar.append("INDIRME SONUCU (" + url + "): dosya kaydedildi: "
                               + str(ind.get("dosya") or "") + " ("
                               + str(ind.get("bayt") or 0) + " bayt)")
            else:
                bloklar.append("INDIRME SONUCU (" + url + "): HATA - "
                               + str(ind.get("hata") or "bilinmiyor")[:200])
        else:
            sonuc = _sistem_calistir_browser("sayfa", url)
            if not sonuc.get("ok"):
                bloklar.append("TARAYICI SONUCU (" + url + "): HATA - "
                               + str(sonuc.get("hata") or sonuc.get("not") or "bilinmiyor")[:200])
            else:
                bloklar.append("TARAYICI SONUCU (" + url + "):" + chr(10)
                               + str(sonuc.get("metin") or "")[:1400])
    if not bloklar:
        return ""
    return (chr(10) + chr(10)).join(bloklar)


def _sistem_calistir_browser(tur: str, deger: str) -> Dict[str, Any]:
    """Tarayici/terminal aracini calistirir (guvenli sarmalayici)."""
    if browsermod is None:
        return {"ok": False, "hata": "Tarayici modulu yuklu degil."}
    try:
        if tur == "terminal":
            return browsermod.komut_calistir(deger)
        if tur == "indir":
            return browsermod.indir(deger)
        return browsermod.sayfa_oku(deger)
    except Exception as exc:
        return {"ok": False, "hata": str(exc)[:200]}

def _belirsiz_mi(metin: str) -> bool:
    """Yerel model cevabi yetersiz/emin degil mi?"""
    s = (metin or "").strip().lower()
    if len(s) < 25:
        return True
    return any(k in s for k in _BELIRSIZ_IMARELERI)


def _gemini_cevap(msgs: List[Dict[str, str]], user_msg: str) -> str:
    """Ayni soruyu Gemini'ye sorar (yerel model bilmiyorsa)."""
    try:
        if gemini.POOL.count() == 0:
            return ""
        istemci = getattr(gemini, "CLIENT", None)
        if istemci is None:
            istemci = gemini.GeminiClient(gemini.POOL, gemini.MODEL_CHAIN)
        sistem = msgs[0]["content"] if msgs else ""
        son = msgs[-1]["content"] if msgs else user_msg
        cevap = istemci.generate(
            [{"role": "system", "content": sistem},
             {"role": "user", "content": son}],
            temperature=0.3, max_output_tokens=700)
        return str((cevap or {}).get("text") or "").strip()
    except Exception:
        return ""


def _yerel_arama(sorgu: str, limit: int = 4):
    """Yerel veri deposunda arama yapar.

    Doner: (baglam_metni, sonuc_listesi). Modul yoksa veya indeks bos
    ise bos deger doner; sohbet akisi hicbir zaman bu yuzden kirilmaz.
    """
    if corpus is None or not sorgu or len(sorgu.strip()) < 3:
        return "", []
    try:
        now = time.time()
        if now - _CORPUS_DURUM["ts"] > 30:
            try:
                durum = corpus.durum() or {}
            except Exception:
                durum = {}
            _CORPUS_DURUM["belge"] = int(durum.get("belge") or 0)
            _CORPUS_DURUM["ts"] = now
        if not _CORPUS_DURUM.get("belge"):
            return "", []
        bulunan = corpus.ara(sorgu, limit=limit) or []
    except Exception:
        return "", []
    if not bulunan:
        return "", []
    satirlar = []
    for b in bulunan:
        alinti = str(b.get("alinti") or "").replace(chr(10), " ").strip()
        satirlar.append("- [" + str(b.get("bolum", "")) + "] "
                        + str(b.get("baslik", ""))[:80] + " | " + alinti[:220])
    blok = ("YEREL VERI (indirilmis arsivden, " + str(len(bulunan))
            + " sonuc). Sadece bu veriye dayanarak cevapla, tarihi belirt."
            + chr(10) + chr(10).join(satirlar))
    return blok, bulunan


@app.get("/api/corpus/status")
async def corpus_status() -> Dict[str, Any]:
    """Yerel veri deposu ve arama indeksinin durumu."""
    if corpus is None:
        return {"ok": False, "not": "Corpus modulu yuklu degil."}
    try:
        durum = corpus.durum() or {}
    except Exception as exc:
        return {"ok": False, "not": str(exc)}
    durum["ok"] = True
    durum["indeksleme"] = {"calisiyor": bool(_INDEX_DURUM.get("calisiyor")),
                           "sonuc": _INDEX_DURUM.get("sonuc"),
                           "ts": _INDEX_DURUM.get("ts", 0)}
    try:
        durum["bolum_listesi"] = corpus.bolum_listesi()
    except Exception:
        durum["bolum_listesi"] = []
    return durum


@app.get("/api/corpus/search")
async def corpus_search(q: str = "", section: str = "",
                        limit: int = 10) -> Dict[str, Any]:
    """Yerel veri deposunda kelime ve bolum bazli arama."""
    if corpus is None:
        return {"ok": False, "not": "Corpus modulu yuklu degil.", "sonuclar": []}
    try:
        sonuclar = corpus.ara(q, bolum=(section or None), limit=limit) or []
        return {"ok": True, "sorgu": q, "bolum": section,
                "adet": len(sonuclar), "sonuclar": sonuclar}
    except Exception as exc:
        return {"ok": False, "not": str(exc), "sonuclar": []}


@app.get("/api/models")
async def models_list() -> Dict[str, Any]:
    """Yerel modeller, aktif model ve baglam bilgisi."""
    if modelmgr is None:
        return {"ok": False, "not": "Model yoneticisi yuklu degil.", "modeller": []}
    try:
        return {"ok": True, "modeller": modelmgr.listele(),
                "aktif": modelmgr.aktif_bilgi()}
    except Exception as exc:
        return {"ok": False, "not": str(exc), "modeller": []}


@app.post("/api/models/activate")
async def models_activate(model: str = "",
                        payload: Optional[ModelActivateReq] = None) -> Dict[str, Any]:
    """Yerel modeli degistirir (llama-server yeniden baslatilir).

    Hem query (model=dengeli) hem JSON govde ({"model": "dengeli"}) kabul eder.
    """
    if modelmgr is None:
        return {"ok": False, "not": "Model yoneticisi yuklu degil."}
    kimlik = str(model or "").strip()
    if not kimlik and payload is not None:
        kimlik = str(payload.model or "").strip()
    if not kimlik:
        return {"ok": False, "not": "Model kimligi bos."}
    try:
        return await asyncio.to_thread(modelmgr.degistir, kimlik)
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.get("/api/weather")
async def weather_api(city: str = "istanbul", forecast: int = 16) -> Dict[str, Any]:
    """Canli hava durumu + 16 gunluk tahmin + iklim normalleri."""
    if weather is None:
        return {"ok": False, "not": "Hava durumu modulu yuklu degil."}
    try:
        veri = weather.guncel(city, forecast)
        try:
            veri["normaller"] = weather.normaller(city)
        except Exception:
            veri["normaller"] = {}
        return veri
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.get("/api/web-search")
async def web_search_api(q: str = "", limit: int = 8) -> Dict[str, Any]:
    """Ucretsiz HTTP saglayicilariyla web aramasi."""
    if websearch is None:
        return {"ok": False, "not": "Web arama modulu yuklu degil."}
    try:
        return websearch.ara(q, limit)
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.post("/api/corpus/index")
async def corpus_index(bolum: str = "") -> Dict[str, Any]:
    """Arama indeksini yeniden kurar (arka planda calisir)."""
    if corpus is None:
        return {"ok": False, "not": "Corpus modulu yuklu degil."}
    if _INDEX_DURUM.get("calisiyor"):
        return {"ok": True, "calisiyor": True, "not": "Indeksleme zaten calisiyor."}

    def _calistir():
        try:
            _INDEX_DURUM["sonuc"] = corpus.indeksle(bolum or None)
        except Exception as exc:
            _INDEX_DURUM["sonuc"] = {"hata": str(exc)}
        finally:
            _INDEX_DURUM["calisiyor"] = False
            _INDEX_DURUM["ts"] = time.time()

    _INDEX_DURUM["calisiyor"] = True
    threading.Thread(target=_calistir, daemon=True).start()
    return {"ok": True, "calisiyor": True, "not": "Indeksleme arka planda baslatildi."}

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
        "profile": current_profile()["id"],
        "profile_label": current_profile()["label"],
        "ctx_limit": ACTIVE_CTX,
    }


@app.get("/api/metrics")
async def metrics() -> Dict[str, Any]:
    """Model metrikleri + sistem olcumleri (ozellik 11)."""
    sysm = await asyncio.to_thread(features.system_metrics)
    cpu = sysm.get("cpu_pct")
    if cpu is not None:
        _PERF_HIST.append(float(cpu))
        if len(_PERF_HIST) > 60:
            del _PERF_HIST[:-60]
    return {
        "tps": METRICS["tps"],
        "prompt_tps": METRICS["prompt_tps"],
        "ctx_used": METRICS["ctx_used"],
        "model": await model_display_name(),
        "uptime_s": int(time.time() - START_TIME),
        "pending": len(pending),
        "cpu_pct": sysm.get("cpu_pct"),
        "ram_used_mb": sysm.get("ram_used_mb"),
        "ram_total_mb": sysm.get("ram_total_mb"),
        "ram_pct": sysm.get("ram_pct"),
        "disk_used_gb": sysm.get("disk_used_gb"),
        "disk_total_gb": sysm.get("disk_total_gb"),
        "disk_pct": sysm.get("disk_pct"),
        "history": list(_PERF_HIST),
        "session": ACTIVE_SESSION,
    }


@app.get("/api/history")
async def history(limit: int = 100, session: int = 0) -> Dict[str, Any]:
    """session=0 -> tum oturumlar; session>0 -> sadece o oturum."""
    if session and int(session) > 0:
        items = memory.session_messages(int(session), limit=limit)
    else:
        items = memory.recent_messages_all(limit=limit)
    return {"items": items, "session": ACTIVE_SESSION}


@app.post("/api/history/edit")
async def history_edit(payload: HistoryEditReq) -> Dict[str, Any]:
    """Ekran gorunen mesaji duzenler (arayuzde baloncuk duzenleme)."""
    try:
        ok = memory.update_message(int(payload.id), str(payload.content or ""))
        return {"ok": bool(ok), "id": int(payload.id)}
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.get("/api/systems")
async def systems_list(kategori: str = "", q: str = "") -> Dict[str, Any]:
    """Sistem kayit defteri: tum sistemler (katalog + yerel)."""
    if systems is None:
        return {"ok": False, "not": "Sistem modulu yuklu degil.", "sistemler": []}
    try:
        hepsi = systems.listele()
        if kategori:
            hepsi = [s for s in hepsi if s.get("kategori") == kategori]
        if q:
            ara = q.lower()
            hepsi = [s for s in hepsi
                     if ara in str(s.get("ad", "")).lower()
                     or ara in str(s.get("id", "")).lower()
                     or ara in str(s.get("not", "")).lower()]
        return {"ok": True, "adet": len(hepsi), "sistemler": hepsi,
                "kategoriler": systems.kategoriler()}
    except Exception as exc:
        return {"ok": False, "not": str(exc), "sistemler": []}


@app.post("/api/systems/run")
async def systems_run(payload: SystemRunReq) -> Dict[str, Any]:
    """Secili sistemi calistirir (ucretsiz HTTP cagrisi veya yerel Python)."""
    if systems is None:
        return {"ok": False, "not": "Sistem modulu yuklu degil."}
    kimlik = str(payload.id or "").strip().lower()
    if not kimlik:
        return {"ok": False, "not": "Sistem kimligi bos."}
    try:
        sonuc = await asyncio.to_thread(systems.calistir, kimlik, str(payload.sorgu or ""))
        return sonuc
    except Exception as exc:
        return {"ok": False, "not": str(exc)}



@app.get("/api/saat")
async def saat_api() -> Dict[str, Any]:
    """Gercek saat ve tarih (sisteme gore)."""
    import datetime
    now = datetime.datetime.now()
    gunler = ["Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma",
              "Cumartesi", "Pazar"]
    return {"ok": True, "saat": now.strftime("%H:%M:%S"),
            "tarih": now.strftime("%d.%m.%Y"),
            "tam": now.strftime("%d %B %Y %H:%M"),
            "gun": gunler[now.weekday()],
            "iso": now.isoformat(timespec="seconds"),
            "unix": int(now.timestamp()),
            "hafta": now.isocalendar()[1]}


@app.get("/api/browser")
async def browser_api(url: str = "", sorgu: str = "", q: str = "") -> Dict[str, Any]:
    """Sayfayi acar ve okunabilir metni dondurur (tarayici araci)."""
    if browsermod is None:
        return {"ok": False, "not": "Tarayici modulu yuklu degil."}
    hedef = (url or sorgu or q or "").strip()
    if not hedef and sorgu:
        hedef = "https://duckduckgo.com/html/?q=" + urllib.parse.quote(sorgu)
    if not hedef:
        return {"ok": False, "not": "URL veya sorgu bos."}
    try:
        return await asyncio.to_thread(browsermod.sayfa_oku, hedef)
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.post("/api/browser/download")
async def browser_download(payload: BrowserReq) -> Dict[str, Any]:
    """URL'den dosya indirir."""
    if browsermod is None:
        return {"ok": False, "not": "Tarayici modulu yuklu degil."}
    if not payload.url:
        return {"ok": False, "not": "URL bos."}
    try:
        return await asyncio.to_thread(browsermod.indir, payload.url,
                                       payload.dosya_adi)
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.post("/api/terminal")
async def terminal_api(payload: BrowserReq) -> Dict[str, Any]:
    """Cmd komutunu calistirir (izin listesi + guvenlik sinifi)."""
    if browsermod is None:
        return {"ok": False, "not": "Terminal modulu yuklu degil."}
    if not payload.komut:
        return {"ok": False, "not": "Komut bos."}
    try:
        return await asyncio.to_thread(browsermod.komut_calistir,
                                       payload.komut)
    except Exception as exc:
        return {"ok": False, "not": str(exc)}


@app.get("/api/ustup")
async def ustup_api() -> Dict[str, Any]:
    """Konusma ustupu (samimi / kufurlu) ayari."""
    return {"ok": True, "ustup": _USTUP_AYAR, "seviyeler": _USTUP_SEVIYELER}


@app.post("/api/ustup")
async def ustup_ayarla(payload: StyleReq) -> Dict[str, Any]:
    """Uslup seviyesini degistirir (0 kapali, 1 normal, 2 acik)."""
    global _USTUP_AYAR
    seviye = str(payload.seviye or "").strip().lower()
    if seviye not in _USTUP_SEVIYELER:
        return {"ok": False, "not": "Gecersiz seviye. Secenekler: "
                + ", ".join(_USTUP_SEVIYELER.keys())}
    _USTUP_AYAR = dict(_USTUP_SEVIYELER[seviye])
    _USTUP_AYAR["ad"] = seviye
    _ustup_kaydet(_USTUP_AYAR)
    return {"ok": True, "ustup": _USTUP_AYAR}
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


async def _worker_stream(task: str):
    """Gemini isci akisi: SSE olaylari uretir.

    Yazma/derleme adimlari guvenlik kapisindan gecer; onay gelene kadar
    akis bekler (isci adimi askida kalir).
    """
    jid = "job_" + uuid.uuid4().hex[:8]
    job = worker.WorkerJob(jid, task)
    worker.JOBS[jid] = job
    t0 = time.time()
    STATE["mode"] = "thinking"
    parts: List[str] = []
    try:
        memory.add_message("user", task, session_id=ACTIVE_SESSION)
    except Exception:
        pass
    try:
        async for ev in worker.run_worker(task, job, pending, memory):
            if ev.get("type") == "token":
                parts.append(ev.get("text") or "")
            yield sse(ev)
    except Exception as exc:
        yield sse({"type": "error", "message": "Isci hatasi: " + str(exc)})
    finally:
        worker.JOBS.pop(jid, None)
    out = "".join(parts).strip()
    asyncio.create_task(push_notify("Gorev tamamlandi",
                                    (task[:90] if task else "Isci gorevi bitti.")))
    try:
        if out:
            memory.add_message("assistant", out, session_id=ACTIVE_SESSION,
                               tokens=est_tokens(out))
    except Exception:
        pass
    elapsed = max(time.time() - t0, 0.001)
    METRICS["last_ms"] = int(elapsed * 1000)
    METRICS["tps"] = round(est_tokens(out) / elapsed, 2) if out else 0
    yield sse({"type": "done", "message_id": 0, "tokens": est_tokens(out),
               "tps": METRICS["tps"], "ms": METRICS["last_ms"], "worker": True})
    STATE["mode"] = "idle"
    yield sse({"type": "state", "mode": "idle", "worker": True})


@app.post("/api/worker")
async def worker_endpoint(req: ChatReq) -> StreamingResponse:
    """Dogrudan Gemini iscine gorev gonderir (otomatik yonlendirme bypass)."""
    async def gen():
        task = (req.message or "").strip()
        if not task:
            yield sse({"type": "error", "message": "Bos gorev."})
            yield sse({"type": "state", "mode": "idle"})
            return
        if not worker_allowed():
            yield sse({"type": "error",
                       "message": "Isci profilde bekletildi (Pil profili). Once profili degistir."})
            yield sse({"type": "state", "mode": "idle"})
            return
        async for ev in _worker_stream(task):
            yield ev

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.get("/api/gemini-status")
async def gemini_status() -> Dict[str, Any]:
    snap = gemini.POOL.snapshot()
    snap["models"] = gemini.MODEL_CHAIN
    snap["configured"] = snap["total"] > 0
    snap["active_jobs"] = len(worker.JOBS)
    return snap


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

        # --- ALT AJAN 1 + 2: bu mesaj sohbet mi, yazilim gorevi mi?
        # Eski kural "yaz/oku/listele" gibi genel kelimelere takilip
        # sohbeti de isciye gonderiyordu; artik iki alt ajan karar veriyor.
        ajan = agents.analiz_et(user_msg)
        sohbet_mi = ajan["sohbet"]["tur"] == "sohbet"
        yield sse({"type": "agents", "tur": ajan["sohbet"]["tur"],
                   "guven": ajan["sohbet"]["guven"],
                   "eylem": ajan["komut"]["eylem"],
                   "hedef": ajan["komut"]["hedef"],
                   "gerekce": ajan["sohbet"]["gerekce"]})
        # --- KONUSMA ANI MOTORU (v1.14): niyet hesabi ceviri ONCESI yapilir;
        # boylece rozet ve ilerleme aninda gorunur (ceviri beklemez).
        # --- KONUSMA ANI MOTORU (v1.13): mesaj once okunur; niyet,
        # varliklar ve onceki turden devralma hesaplanir.
        ork = _niyet_hazirla(user_msg)
        yield sse({"type": "niyet", "ana": ork["ana"], "guven": ork["guven"],
                   "etiketler": ork["etiketler"], "varliklar": ork["varliklar"],
                   "devral": ork["devral"],
                   "sistemler": [x["id"] for x in ork.get("sistemler", [])]})
        yield sse({"type": "ilerleme", "adim": "niyet", "durum": "tamam",
                   "metin": (ork["etiketler"][0] if ork["etiketler"] else "sohbet")})

        # --- GERCEK SAAT/TARIH: "saat kac" sorularinda sistem saati
        # verilir; kullanici her zaman dogru zamani gorur.
        try:
            import datetime as _dt
            _now = _dt.datetime.now()
            _saat_blok = ("SISTEM SAATI: " + _now.strftime("%d.%m.%Y %H:%M:%S")
                         + " (yerel saat)")
        except Exception:
            _saat_blok = ""

        # --- DIL KATMANI: tespit et, modele Ingilizce gonder
        dil_bilgi = translator.dil_tespit(user_msg)
        model_msg = user_msg
        ceviri_saglayici = ""
        ceviri_aktif = bool(translator.AYAR.get("aktif"))
        hedef_dil = translator.AYAR.get("model_dil", "en")
        # Istem her zaman Ingilizceye gider; bu yuzden dusuk guvenli
        # tespit bile zararsizdir (ingilizce metin aynen gecer).
        if ceviri_aktif and dil_bilgi["lang"] != hedef_dil and dil_bilgi.get("conf", 0) >= 0.12:
            try:
                # Istem cevirisi icin HIZ onceligi: yerel model sicak onbellekte
                # 1-2 sn surer, gemini kotada 20 sn+ bekleyebilir.
                cev = await asyncio.to_thread(translator.cevir, user_msg, hedef_dil,
                                             None, "hiz")
            except Exception:
                cev = {"ok": False}
            if cev.get("ok") and cev.get("text"):
                model_msg = cev["text"]
                ceviri_saglayici = cev.get("saglayici", "")
        yield sse({"type": "language", "lang": dil_bilgi["lang"],
                   "ad": dil_bilgi["ad"], "conf": dil_bilgi["conf"],
                   "cevirdi": bool(ceviri_saglayici),
                   "saglayici": ceviri_saglayici})

        # Otomatik yonlendirme: ALT AJANLAR belirler.
        mode = (getattr(req, "mode", "auto") or "auto").strip().lower()


        # --- YEREL VERI: once korpus taranir. Sonuc varsa ve mesaj acik bir
        # islem komutu degilse, yerel veriye dayali arastirma tercih edilir;
        # boylece internet kesintisinde de guncel veriye ulasilir.
        arama_baglam, arama_sonuc = await asyncio.to_thread(_yerel_arama, user_msg)

        # --- PARALEL VERI TOPLAMA (akisilik): hava, web, sistem kayit defteri
        # ve tarayici/terminal ayni anda calisir. Toplam sure en yavasina
        # esittir; eskiden sirayli calisiyordu.
        _hava, _web, _sistem, _tarayici, _yeni = await asyncio.gather(
            asyncio.to_thread(_hava_bloku, user_msg),
            asyncio.to_thread(_web_bloku, user_msg, arama_sonuc),
            asyncio.to_thread(_sistem_bloku, user_msg),
            asyncio.to_thread(_tarayici_arac, user_msg),
            asyncio.to_thread(_yeni_blok, user_msg, ork))
        hava_blok, hava_veri = _hava
        web_blok, web_veri = _web
        sistem_blok, sistem_veri = _sistem
        tarayici_blok = _tarayici
        yeni_blok, yeni_veri = _yeni
        yield sse({"type": "ilerleme", "adim": "veri", "durum": "tamam",
                   "metin": "canli veri toplandi"})
        if tarayici_blok:
            yield sse({"type": "browser", "ok": True,
                       "adet": len(tarayici_blok)})
        if yeni_veri.get("tarayici"):
            yield sse({"type": "browser_open",
                       "url": yeni_veri["tarayici"].get("url", "")})
        if yeni_veri.get("gorsel"):
            yield sse({"type": "gorsel", "ok": bool(yeni_veri["gorsel"].get("ok")),
                       "kaynak": yeni_veri["gorsel"].get("kaynak", "")})
        if yeni_veri.get("kontrol"):
            yield sse({"type": "kontrol",
                       "ok": bool(yeni_veri["kontrol"].get("ok")),
                       "detay": str(yeni_veri["kontrol"].get("not", ""))[:120]})
        if yeni_veri.get("bakim"):
            yield sse({"type": "bakim", "oneriler":
                       yeni_veri["bakim"].get("oneriler", [])[:4]})
        # Arac sonucu alindiyse mesaji Gemini iscine gonderme: sonucu
        # modele baglam olarak verip yerel modelde cevaplatmak daha hizli
        # ve dogrudur (isci tarayici aracini bilmez).
        arac_tamam = bool(tarayici_blok)

        # --- KONUSMA ANI MOTORU: eslesme 2 sistem bulamazsa motor doldurur
        # (sehir + para birimi + niyet bilgisiyle).
        if ork.get("sistemler") and len(sistem_veri) < 2 and systems is not None:
            mevcut = set(str(x.get("id") or "") for x in sistem_veri)
            ek = []
            for secim in ork["sistemler"][:2]:
                if secim.get("id") in mevcut:
                    continue
                try:
                    sonuc = systems.calistir(secim["id"], user_msg)
                except Exception:
                    continue
                if not sonuc.get("ok"):
                    continue
                mevcut.add(secim["id"])
                sistem_veri.append(sonuc)
                ek.append("[ARAC: " + str(sonuc.get("ad", secim["id"])) + "] "
                          + str(sonuc.get("cikti", ""))[:600])
            if ek:
                sistem_blok = (sistem_blok + chr(10) + chr(10)
                               + "ARAC SONUCLARI (canli veri; bu veriden cevap ver):"
                               + chr(10) + chr(10).join(ek)).strip()

        ek_bloklar = [b for b in (arama_baglam, hava_blok, web_blok, sistem_blok,
                               tarayici_blok, yeni_blok, _saat_blok) if b]
        # Baglam butcesi: en onemli bloklar once, toplam uzunluk sinirli.
        if orchestrator is not None:
            ek_bloklar = orchestrator.baglam_butce(
                ek_bloklar, max(2200, min(5000, ACTIVE_CTX // 4)))
        toplam_baglam = "\n\n".join(ek_bloklar)
        if ork.get("netlestir"):
            toplam_baglam = (toplam_baglam + "\n\n" + ork["netlestir"]).strip()

        isci_tercih = (mode == "worker" or
                       (mode == "auto" and not sohbet_mi
                        and ajan["yonlendirme"] == "isci"))
        if isci_tercih and arac_tamam and mode != "worker":
            isci_tercih = False
        arastirma_modu = False
        if isci_tercih and (arama_sonuc or hava_veri or web_veri) \
                and not _islem_komutu(user_msg):
            isci_tercih = False
            arastirma_modu = True

        if isci_tercih:
            anahtar_var = bool(getattr(gemini, "POOL", None)
                               and gemini.POOL.count() > 0)
            if not anahtar_var:
                yield sse({"type": "worker", "phase": "skip",
                           "text": "Gemini anahtari yok; yerel model ve yerel veri kullanilacak."})
            elif not worker_allowed():
                yield sse({"type": "worker", "phase": "start",
                           "text": "Isci profilde bekletildi (Pil profili). Yerel modele devam ediliyor."})
            else:
                yield sse({"type": "worker", "phase": "start",
                           "text": "Is gorevi -> Gemini isci devreye girdi."})
                isci_hata = False
                async for ev in _worker_stream(user_msg):
                    if _hata_olayi_mi(ev):
                        isci_hata = True
                    yield ev
                if not isci_hata:
                    return
                yield sse({"type": "worker", "phase": "fallback",
                           "text": "Gemini isci tamamlanamadi; yerel modele devam ediliyor."})

        if arama_sonuc:
            yield sse({"type": "research", "adet": len(arama_sonuc),
                       "bolumler": sorted(set(x.get("bolum", "") for x in arama_sonuc)),
                       "kaynak": "yerel_veri" if arastirma_modu else "baglam"})
        if hava_veri:
            canli = hava_veri.get("canli") or {}
            yield sse({"type": "weather", "sehir": hava_veri.get("sehir", ""),
                       "kaynak": hava_veri.get("kaynak", ""),
                       "sicaklik": canli.get("sicaklik"),
                       "aciklama": canli.get("aciklama", "")})
        if web_veri:
            yield sse({"type": "websearch", "adet": len(web_veri.get("sonuclar") or []),
                       "saglayici": web_veri.get("saglayici", [])})
        if sistem_veri:
            yield sse({"type": "system", "phase": "auto",
                       "adet": len(sistem_veri),
                       "adlar": [str(x.get("ad", "")) for x in sistem_veri]})

        try:
            msgs = prepare_messages(user_msg, model_text=model_msg, sohbet=sohbet_mi,
                                    ek_baglam=toplam_baglam)
        except Exception as exc:
            yield sse({"type": "error", "message": f"Baglam hatasi: {exc}"})
            yield sse({"type": "state", "mode": "idle"})
            return

        try:
            memory.add_message("user", user_msg, session_id=ACTIVE_SESSION)
        except Exception as exc:
            # Veritabani hatasi akisi BOZMASIN; sadece kayit atlanir.
            yield sse({"type": "error", "message": "Kayit hatasi: " + str(exc)})
        parser = ControlParser()
        shown: List[str] = []
        raw_parts: List[str] = []
        sistem_ciktilari: List[Dict[str, Any]] = []
        tokens_out = 0
        t_first: Optional[float] = None
        try:
            async for ev in client.stream_chat(msgs, temperature=req.temperature,
                                              max_tokens=req.max_tokens):
                raw_parts.append(ev["text"])
                for item in parser.feed(ev["text"]):
                    if sohbet_mi and item["kind"] in ("cmd", "write"):
                        # Sohbet modunda komut uretilmez (guvenlik agi).
                        not_txt = "\n[Not] Mesaj sohbet olarak yorumlandi; komut calistirilmadi."
                        shown.append(not_txt)
                        yield sse({"type": "token", "text": not_txt})
                        continue
                    if item["kind"] == "token":
                        if item["text"]:
                            if t_first is None:
                                t_first = time.time()
                            shown.append(item["text"])
                            yield sse({"type": "token", "text": item["text"]})
                    elif item["kind"] == "sys":
                        # Metne dayali arac cagrisi: model <SYS id="..">sorgu</SYS>
                        # yazdi. Sistem calistirilir, cikti modele geri beslenir.
                        cikti = await asyncio.to_thread(
                            _sistem_calistir, item["sys_id"], item["sorgu"])
                        yield sse({"type": "system", "id": item["sys_id"],
                                   "ad": cikti.get("ad", item["sys_id"]),
                                   "ok": cikti.get("ok", False),
                                   "cikti": str(cikti.get("cikti", ""))[:900],
                                   "hata": str(cikti.get("hata", ""))[:200]})
                        sistem_ciktilari.append(cikti)
                    elif item["kind"] == "cmd":
                        if not "".join(shown).strip():
                            # Model bazen sadece etiketi uretir; ekranda
                            # aciklama gorunmesi icin kisa bir on yuz metni.
                            pre = "Asagidaki komutu onaylaman gerekiyor:\n"
                            shown.append(pre)
                            yield sse({"type": "token", "text": pre})
                        cid = "cmd_" + uuid.uuid4().hex[:8]
                        risk, why = safety.classify(item["command"])
                        reason = item.get("reason") or why
                        pending[cid] = {"id": cid, "kind": "command",
                                        "command": item["command"], "reason": reason,
                                        "risk": risk, "why": why, "ts": time.time()}
                        memory.log_command(cid, item["command"], reason, risk)
                        asyncio.create_task(push_notify(
                            "Onay bekleniyor", str(item["command"])[:120]))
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
            asyncio.create_task(push_notify("Jarvis hatasi", str(exc)[:120]))
            yield sse({"type": "error", "message": str(exc)})

        for item in parser.flush():
            if item["kind"] == "token" and item["text"]:
                shown.append(item["text"])
                yield sse({"type": "token", "text": item["text"]})

        text = "".join(shown).strip()

        # --- ARAC CAGIRISI GERI BESLEME: model <SYS> ile bir sistem istediyse
        # sistem calistirilir, ciktisi modele tekrar verilir ve model bu veriyle
        # son cevabi uretir. Boylece "kafana gore" degil, "verilen metne gore"
        # arac cagirmis olur.
        if sistem_ciktilari and systems is not None:
            bloklar = []
            for c in sistem_ciktilari:
                if not c.get("ok"):
                    continue
                bloklar.append("[" + str(c.get("ad") or c.get("id") or "sistem") + "] "
                              + str(c.get("cikti", ""))[:700])
            if bloklar:
                yield sse({"type": "system", "phase": "done",
                           "adet": len(bloklar)})
                yeni = list(msgs)
                yeni.append({"role": "assistant",
                             "content": "Sistem sonuclarini aldim."})
                yeni.append({"role": "user",
                             "content": ("ARAC SONUCU:\n" + "\n".join(bloklar)
                                         + "\n\nBu verilere dayanarak Turkce ve kisa "
                                           "cevap ver. Yeni arac cagrisi gerekmiyorsa "
                                           "sadece cevabi yaz.")})
                yeni = yeni[-9:]
                shown2: List[str] = []
                raw2: List[str] = []
                try:
                    async for ev2 in client.stream_chat(
                            yeni, temperature=req.temperature,
                            max_tokens=req.max_tokens):
                        raw2.append(ev2["text"])
                        for it2 in parser.feed(ev2["text"]):
                            if it2["kind"] == "token" and it2["text"]:
                                shown2.append(it2["text"])
                    for it2 in parser.flush():
                        if it2["kind"] == "token" and it2["text"]:
                            shown2.append(it2["text"])
                except Exception as exc:
                    yield sse({"type": "error",
                               "message": "Arac sonrasi cevap hatasi: " + str(exc)[:160]})
                if shown2:
                    text = "".join(shown2).strip()
                    # Ekran guncellenir: baloncukta tek metin kalir.
                    yield sse({"type": "replace", "text": text})

        # --- GEMINI ESKALASYONU: yerel model emin degilse (veya kisa/bos
        # cevap verdiyse) ayni soru Gemini'ye sorulur; ekrandaki cevap
        # guncellenir. Boylece "bilmiyorum" yerine dogru bilgi gelir.
        if (text and req.escalate and mode != "worker"
                and gemini.POOL.count() > 0 and _belirsiz_mi(text)):
            yield sse({"type": "escalate", "phase": "start",
                       "text": "Yerel model emin degil; Gemini'ye soruluyor."})
            g_cevap = await asyncio.to_thread(_gemini_cevap, msgs, user_msg)
            if g_cevap:
                text = g_cevap
                yield sse({"type": "replace", "text": g_cevap})
                yield sse({"type": "escalate", "phase": "done",
                           "text": "Cevap Gemini ile guclendirildi."})
            else:
                yield sse({"type": "escalate", "phase": "fail",
                           "text": "Gemini cevabi alinamadi."})

        # --- Cevabi kullanici diline geri cevir (kod bloklari korunur)
        cevap_ceviri = None
        if (ceviri_aktif and translator.AYAR.get("yanit_dili") and text
                and dil_bilgi["lang"] != "en" and dil_bilgi.get("conf", 0) >= 0.12
                and not req.canli_ceviri):
            # Ceviri beklerken arayuz "ceviriliyor" bilgisi gosterir.
            yield sse({"type": "translation_pending", "lang": dil_bilgi["lang"],
                       "ad": dil_bilgi["ad"]})
            try:
                # Cevap cevirisi icin KALITE onceligi: gemini once, zaman
                # asimi olursa yerel modele dusulur.
                cevap_ceviri = await asyncio.to_thread(translator.cevir, text,
                                                       dil_bilgi["lang"],
                                                       None, "kalite")
            except Exception:
                cevap_ceviri = None
            if cevap_ceviri and cevap_ceviri.get("ok") and cevap_ceviri.get("text"):
                yield sse({"type": "translation", "text": cevap_ceviri["text"],
                           "lang": dil_bilgi["lang"], "ad": dil_bilgi["ad"],
                           "saglayici": cevap_ceviri.get("saglayici", "")})

        # Bellege ham cevabi yaziyoruz (etiketler dahil) -> model kendi
        # formatini gecmisten ogrenir. Ekrandaki metin etiketsizdir.
        raw_text = "".join(raw_parts).strip()
        store_text = raw_text or text
        if sistem_ciktilari and raw_parts:
            # Arac sonrasi ikinci tur varsa bellege SON metin yazilir.
            store_text = text or store_text
        if cevap_ceviri and cevap_ceviri.get("ok") and cevap_ceviri.get("text"):
            # Kullaniciya gosterilen metin Turkce/ozgun dilde saklanir.
            store_text = cevap_ceviri["text"]
        try:
            if store_text:
                memory.add_message("assistant", store_text, session_id=ACTIVE_SESSION,
                                   tokens=est_tokens(store_text))
        except Exception as exc:
            # ASLA akisi yarida kesme: istemci "IncompleteRead" alir.
            yield sse({"type": "error", "message": "Kayit hatasi: " + str(exc)})
        if text:
            tokens_out = est_tokens(text)
        elapsed = max(time.time() - t0, 0.001)
        gen_elapsed = max((time.time() - t_first), 0.001) if t_first else elapsed
        METRICS["tps"] = round(tokens_out / gen_elapsed, 2)
        METRICS["last_ms"] = int(elapsed * 1000)
        # --- TAKIP ONERILERI + KAYNAKLAR (v1.13)
        try:
            oner = _oneriler(user_msg, {"ana": ork["ana"], "guven": ork["guven"]},
                             ork.get("varliklar"))
        except Exception:
            oner = []
        if oner:
            yield sse({"type": "oneriler", "liste": oner})
        if orchestrator is not None:
            try:
                kaynak = orchestrator.kaynak_topla(ek_bloklar)
                if kaynak:
                    yield sse({"type": "kaynak", "liste": kaynak,
                               "tazelik": orchestrator.tazelik_rozeti()})
            except Exception:
                pass
        yield sse({"type": "done", "message_id": 0, "tokens": tokens_out,
                   "tps": METRICS["tps"], "ms": METRICS["last_ms"]})
        STATE["mode"] = "idle"
        yield sse({"type": "state", "mode": "idle"})
        asyncio.create_task(maybe_summarize())

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


def _resolve_pending(item: Dict[str, Any], ok: bool, code: int, out: str) -> Dict[str, Any]:
    """Onay sonucunu kaydeder ve bekleyen Gemini isci adimina teslim eder."""
    pending.pop(item.get("id", ""), None)
    jid = item.get("job_id")
    if jid:
        worker.resolve_job(jid, {"ok": ok, "exit_code": code, "output": out})
    return {"ok": ok, "exit_code": code, "output": out}


@app.post("/api/approve")
async def approve(req: ApproveReq) -> Dict[str, Any]:
    item = pending.get(req.id)
    if not item:
        return {"ok": False, "output": "Komut bulunamadi veya onay suresi doldu."}
    if item["risk"] == "blocked":
        memory.update_command(req.id, "blocked", item.get("why", ""), -1)
        return _resolve_pending(item, False, -1,
                                "Bu islem guvenlik politikasiyla engellendi; calistirilamaz. "
                                + str(item.get("why", "")))
    if not req.approved:
        memory.update_command(req.id, "denied", "Kullanici reddetti.", -1)
        return _resolve_pending(item, True, 0,
                                "Kullanici reddetti; hicbir sey calistirilmadi.")

    if item["kind"] == "restore":
        ok, res = await asyncio.to_thread(features2.restore_version,
                                         item["path"], item["version"])
        memory.update_command(req.id, "approved" if ok else "error", res,
                              0 if ok else -1)
        return _resolve_pending(item, ok, 0 if ok else -1,
                                ("Surum geri alindi: " + res) if ok else res)

    if item["kind"] == "test":
        jid = item.get("job", "")

        async def _run_tests() -> None:
            res = await asyncio.to_thread(features2.run_tests,
                                          item.get("path", "."))
            res["done"] = True
            TEST_JOBS[jid] = res

        asyncio.create_task(_run_tests())
        memory.update_command(req.id, "approved", "Test kosucusu baslatildi.", 0)
        return _resolve_pending(item, True, 0,
                                "Test kosucusu baslatildi; sonuc panelde.")

    if item["kind"] == "write":
        ok, res = await asyncio.to_thread(safety.write_file, item["path"], item["content"])
        memory.update_command(req.id, "approved" if ok else "error", res, 0 if ok else -1)
        return _resolve_pending(item, ok, 0 if ok else -1,
                                (f"Dosya yazildi: {res}" if ok else res))

    if item["kind"] == "edit":
        ok, res = await asyncio.to_thread(safety.edit_file, item["path"],
                                         item.get("old_string", ""),
                                         item.get("new_string", ""))
        memory.update_command(req.id, "approved" if ok else "error", res, 0 if ok else -1)
        return _resolve_pending(item, ok, 0 if ok else -1,
                                (f"Dosya duzenlendi: {res}" if ok else res))

    out, code = await asyncio.to_thread(safety.run_command, item["command"])
    memory.update_command(req.id, "approved", out, code)
    return _resolve_pending(item, code == 0, code, out)


@app.get("/api/command-log")
async def command_log(limit: int = 50) -> Dict[str, Any]:
    return {"items": memory.command_log(limit)}



# --- DOSYA KONTROL PANELI (salt-okunur, sistem yollari korumali) ---------------------

FS_MAX_BYTES = 200_000
FS_ROOTS = [
    ("Masaustu", os.path.join(os.path.expanduser("~"), "Desktop")),
    ("Belgeler", os.path.join(os.path.expanduser("~"), "Documents")),
    ("Indirilenler", os.path.join(os.path.expanduser("~"), "Downloads")),
    ("Resimler", os.path.join(os.path.expanduser("~"), "Pictures")),
    ("Muzik", os.path.join(os.path.expanduser("~"), "Music")),
    ("Videolar", os.path.join(os.path.expanduser("~"), "Videos")),
    ("Jarvis klasoru", os.path.dirname(BASE_DIR)),
    ("Calisma klasoru (workspace)", safety.WORKSPACE),
]


def fs_blocked_reason(path: str) -> str:
    """Korunan sistem yolu mu? Degilse bos string doner."""
    if not path:
        return ""
    p = os.path.normpath(os.path.abspath(path)).replace("/", "\\").lower()
    for prot in safety.PROTECTED_ROOTS:
        if re.search(prot, p):
            return "Guvenlik: bu sistem yolu korumali, erisim engellendi."
    return ""


@app.get("/api/fs/roots")
async def fs_roots() -> Dict[str, Any]:
    items = []
    for label, path in FS_ROOTS:
        if os.path.isdir(path) and not fs_blocked_reason(path):
            items.append({"label": label, "path": path})
    return {"items": items}


@app.get("/api/fs/list")
async def fs_list(path: str = "") -> Dict[str, Any]:
    target = os.path.abspath(path) if path else os.path.expanduser("~")
    blocked = fs_blocked_reason(target)
    if blocked:
        return {"ok": False, "error": blocked, "items": []}
    if not os.path.isdir(target):
        return {"ok": False, "error": "Klasor bulunamadi.", "items": []}
    items: List[Dict[str, Any]] = []
    try:
        with os.scandir(target) as it:
            for entry in it:
                try:
                    st = entry.stat(follow_symlinks=False)
                    is_dir = entry.is_dir(follow_symlinks=False)
                    items.append({
                        "name": entry.name,
                        "path": entry.path,
                        "type": "dir" if is_dir else "file",
                        "size": 0 if is_dir else st.st_size,
                        "modified": st.st_mtime,
                        "ext": os.path.splitext(entry.name)[1].lower(),
                    })
                except Exception:
                    continue
    except PermissionError:
        return {"ok": False, "error": "Erisim reddedildi.", "items": []}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": []}
    items.sort(key=lambda x: (x["type"] != "dir", x["name"].lower()))
    parent = os.path.dirname(target)
    return {"ok": True, "path": target,
            "parent": parent if parent != target else "", "items": items}


@app.get("/api/fs/read")
async def fs_read(path: str = "") -> Dict[str, Any]:
    target = os.path.abspath(path)
    blocked = fs_blocked_reason(target)
    if blocked:
        return {"ok": False, "error": blocked}
    if not os.path.isfile(target):
        return {"ok": False, "error": "Dosya bulunamadi."}
    try:
        size = os.path.getsize(target)
        if size > FS_MAX_BYTES:
            return {"ok": False, "error": "Dosya cok buyuk (%d bayt) - onizleme yok." % size}
        with open(target, "rb") as fh:
            raw = fh.read()
        if b"\x00" in raw[:2048]:
            return {"ok": False, "error": "Ikili (binary) dosya - onizleme yok."}
        return {"ok": True, "path": target, "size": size,
                "text": raw.decode("utf-8", "replace")}
    except PermissionError:
        return {"ok": False, "error": "Erisim reddedildi."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/api/fs/open")
async def fs_open(req: FsOpenReq) -> Dict[str, Any]:
    target = os.path.abspath(req.path)
    blocked = fs_blocked_reason(target)
    if blocked:
        return {"ok": False, "error": blocked}
    if not os.path.exists(target):
        return {"ok": False, "error": "Dosya/klasor bulunamadi."}
    try:
        if hasattr(os, "startfile"):
            os.startfile(target)  # type: ignore[attr-defined]
            return {"ok": True, "output": "Varsayilan program ile acildi."}
        return {"ok": False, "error": "Bu isletim sistemi desteklemiyor."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}



# --- FAZ 1 UCLARI: konu seridi, oturum, kod arama, diff, gunluk, export, bildirim ----

NOTIFY_KEY = "notify.enabled"


def notify_enabled() -> bool:
    return memory.get_setting(NOTIFY_KEY, "1") != "0"


async def push_notify(title: str, body: str) -> None:
    """Windows bildirimi (ozellik 10). Hata durumunda sessizce gec."""
    if not notify_enabled():
        return
    try:
        await asyncio.to_thread(features.notify, title, body)
    except Exception:
        pass


class NotifyReq(BaseModel):
    enabled: bool = True


class SessionReq(BaseModel):
    id: int = 0
    title: str = ""
    action: str = "create"     # create | rename | delete | activate


@app.get("/api/notifications")
async def notifications_get() -> Dict[str, Any]:
    return {"enabled": notify_enabled()}


@app.post("/api/notifications")
async def notifications_set(req: NotifyReq) -> Dict[str, Any]:
    memory.set_setting(NOTIFY_KEY, "1" if req.enabled else "0")
    return {"ok": True, "enabled": bool(req.enabled)}


@app.get("/api/topics")
async def topics(gap: int = 1800, limit: int = 40) -> Dict[str, Any]:
    """Konu seridi (ozellik 1): sessizlik araligina gore bolunmus bloklar."""
    try:
        items = memory.topic_blocks(gap_sec=max(60, int(gap)), limit=min(80, int(limit)))
    except Exception as exc:
        return {"items": [], "error": str(exc)}
    return {"items": items, "session": ACTIVE_SESSION}


@app.get("/api/sessions")
async def sessions_list() -> Dict[str, Any]:
    """Oturum listesi (ozellik 3)."""
    try:
        items = memory.list_sessions()
    except Exception as exc:
        return {"items": [], "active": ACTIVE_SESSION, "error": str(exc)}
    return {"items": items, "active": ACTIVE_SESSION}


@app.post("/api/sessions")
async def sessions_action(req: SessionReq) -> Dict[str, Any]:
    """Oturum olustur / yeniden adlandir / sil / etkinlestir."""
    global ACTIVE_SESSION
    act = (req.action or "create").strip().lower()
    try:
        if act == "create":
            sid = memory.create_session(req.title)
            return {"ok": True, "id": sid, "active": ACTIVE_SESSION}
        if act == "rename":
            ok = memory.rename_session(int(req.id), req.title)
            return {"ok": bool(ok), "id": req.id}
        if act == "delete":
            n = memory.delete_session(int(req.id))
            if int(req.id) == ACTIVE_SESSION:
                ACTIVE_SESSION = 1
            return {"ok": True, "deleted": n, "active": ACTIVE_SESSION}
        if act == "activate":
            known = {s["id"] for s in memory.list_sessions()}
            sid = int(req.id) or 1
            if sid not in known:
                return {"ok": False, "error": "Oturum bulunamadi."}
            ACTIVE_SESSION = sid
            return {"ok": True, "active": ACTIVE_SESSION}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": "Bilinmeyen islem: " + act}


@app.get("/api/sessions/{sid}/messages")
async def sessions_messages(sid: int, limit: int = 100) -> Dict[str, Any]:
    try:
        items = memory.session_messages(int(sid), limit=min(500, int(limit)))
    except Exception as exc:
        return {"items": [], "error": str(exc)}
    return {"items": items, "session": int(sid)}


@app.get("/api/code-search")
async def code_search(q: str = "", root: str = "", regex: bool = False,
                       limit: int = 40) -> Dict[str, Any]:
    """Yerel kod arama (ozellik 2)."""
    try:
        return await asyncio.to_thread(features.code_search, q, root, regex,
                                      max(1, min(120, int(limit))))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "hits": [], "files": 0}


@app.get("/api/diff")
async def diff(path: str = "", other: str = "") -> Dict[str, Any]:
    """Iki dosya arasinda renkli diff (ozellik 6)."""
    if not path or not other:
        return {"ok": False, "error": "Iki dosya yolu da verilmeli."}
    try:
        return await asyncio.to_thread(features.diff_files, path, other)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@app.get("/api/daily-report")
async def daily_report() -> Dict[str, Any]:
    """Gunluk log analizi (ozellik 13)."""
    try:
        return await asyncio.to_thread(features.daily_report, True)
    except Exception as exc:
        return {"error": str(exc)}


@app.get("/api/export")
async def export_report(format: str = "md", from_ts: float = 0.0,
                        to_ts: float = 0.0) -> Dict[str, Any]:
    """Gecmis/komut raporunu disa aktarir (ozellik 21)."""
    fmt = (format or "md").strip().lower()
    if fmt not in ("md", "html", "csv"):
        return {"ok": False, "error": "Bilinmeyen format (md | html | csv)."}
    try:
        msgs = memory.messages_between(float(from_ts),
                                       float(to_ts) if to_ts else None)
        cmds = memory.commands_between(float(from_ts),
                                       float(to_ts) if to_ts else None)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    lo = time.strftime("%d.%m.%Y", time.localtime(float(from_ts))) if from_ts else "basi"
    hi = time.strftime("%d.%m.%Y", time.localtime(float(to_ts))) if to_ts else "simdi"
    meta = {"range": lo + " - " + hi}
    try:
        if fmt == "md":
            content = features.export_markdown(msgs, cmds, meta)
        elif fmt == "html":
            content = features.export_html(msgs, cmds, meta)
        else:
            content = features.export_csv(msgs, cmds, meta)
        saved = features.save_export(fmt, content)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "path": saved["path"], "name": saved["name"],
            "bytes": saved["bytes"], "messages": len(msgs), "commands": len(cmds),
            "format": fmt}


# --- FAZ 2 UCLARI (1/2): profiller, surum gecmisi, yedekleme ---

PROFILE_KEY = "profile"
ACTIVE_PROFILE = "balanced"
ACTIVE_CTX = CONTEXT_TOKENS
TEST_JOBS: Dict[str, Dict[str, Any]] = {}
LAST_TEST_JOB: Dict[str, str] = {"id": ""}
_SCHED_STARTED = False


class RestoreReq(BaseModel):
    path: str = ""
    version: str = ""


class BackupReq(BaseModel):
    keep: int = 14


class ProfileReq(BaseModel):
    profile: str = "balanced"


class ScaffoldReq(BaseModel):
    template: str = ""
    name: str = ""
    folder: str = ""


class TestReq(BaseModel):
    path: str = "."


class SpellReq(BaseModel):
    text: str = ""


class ScheduleReq(BaseModel):
    id: str = ""
    name: str = ""
    interval_min: int = 60
    action: str = ""
    args: str = ""


def _workspace_rel(path: str) -> str:
    """Mutabol yolu workspace'e gore goreli yola cevirir."""
    path = (path or "").strip()
    if not path:
        return ""
    if not os.path.isabs(path):
        return os.path.normpath(path).replace("\\", "/")
    try:
        ws = os.path.normpath(os.path.abspath(safety.WORKSPACE)).lower()
        p = os.path.normpath(os.path.abspath(path)).lower()
    except Exception:
        return ""
    if p.startswith(ws + os.sep):
        return os.path.relpath(os.path.abspath(path), safety.WORKSPACE).replace("\\", "/")
    return ""


def current_profile() -> Dict[str, Any]:
    """Aktif enerji profilini DB'den okur ve global durumu gunceller."""
    global ACTIVE_PROFILE, ACTIVE_CTX
    info = features2.profile_info(memory.get_setting(PROFILE_KEY, "balanced"))
    ACTIVE_PROFILE = info["id"]
    ACTIVE_CTX = int(info["ctx"])
    return info


def worker_allowed() -> bool:
    return current_profile().get("worker") != "paused"


@app.get("/api/profile")
async def profile_get() -> Dict[str, Any]:
    info = current_profile()
    return {"profile": info["id"], "label": info["label"], "ctx": info["ctx"],
            "orb": info["orb"], "worker": info["worker"], "desc": info["desc"],
            "options": features2.profile_options()}


@app.post("/api/profile")
async def profile_set(req: ProfileReq) -> Dict[str, Any]:
    info = features2.profile_info(req.profile)
    memory.set_setting(PROFILE_KEY, info["id"])
    current_profile()
    return {"ok": True, "profile": info["id"], "label": info["label"],
            "ctx": info["ctx"], "orb": info["orb"], "worker": info["worker"]}


@app.get("/api/versions")
async def versions_list(path: str = "") -> Dict[str, Any]:
    rel = _workspace_rel(path)
    items = await asyncio.to_thread(features2.list_versions, rel)
    return {"items": items, "count": len(items), "path": rel}


@app.get("/api/versions/diff")
async def versions_diff(path: str = "", version: str = "") -> Dict[str, Any]:
    rel = _workspace_rel(path)
    return await asyncio.to_thread(features2.version_diff, rel, version)


@app.post("/api/versions/restore")
async def versions_restore(req: RestoreReq) -> Dict[str, Any]:
    """Geri alma onay ister (guvenlik kapisi)."""
    rel = _workspace_rel(req.path)
    if not rel:
        return {"ok": False, "error": "Dosya yolu workspace disinda."}
    items = features2.list_versions(rel)
    if not any(i["id"] == req.version for i in items):
        return {"ok": False, "error": "Surum bulunamadi."}
    cid = "res_" + uuid.uuid4().hex[:8]
    reason = "Surum geri al: " + rel + " (" + req.version + ")"
    pending[cid] = {"id": cid, "kind": "restore", "path": rel, "version": req.version,
                    "command": reason, "reason": reason, "risk": "warn",
                    "why": "Dosya secilen eski surume dondurulacak.",
                    "ts": time.time()}
    memory.log_command(cid, reason, reason, "warn")
    return {"ok": True, "approval_id": cid,
            "approval_card": {"id": cid, "kind": "restore", "command": reason,
                               "reason": reason, "risk": "warn"}}


@app.get("/api/backup/list")
async def backup_list() -> Dict[str, Any]:
    items = await asyncio.to_thread(features2.list_backups)
    return {"items": items}


@app.post("/api/backup/workspace")
async def backup_workspace(req: BackupReq) -> Dict[str, Any]:
    """Workspace'i simdi yedekler (data/backups altina zip)."""
    keep = max(1, min(30, int(req.keep or 14)))
    return await asyncio.to_thread(features2.backup_workspace, keep)


# --- FAZ 2 UCLARI (2/2): sablon, test kosucusu, denetleyici, yazim, zamanlayici ---

@app.get("/api/templates")
async def templates_list() -> Dict[str, Any]:
    return {"items": await asyncio.to_thread(features2.list_templates)}


@app.post("/api/templates/scaffold")
async def templates_scaffold(req: ScaffoldReq) -> Dict[str, Any]:
    """Sablonu workspace/ altina olusturur (yeni proje)."""
    return await asyncio.to_thread(features2.scaffold_template,
                                  req.template, req.name, req.folder)


@app.post("/api/tests/run")
async def tests_run(req: TestReq) -> Dict[str, Any]:
    """Test kosucusu onay ister; onaydan sonra calisir."""
    jid = "test_" + uuid.uuid4().hex[:8]
    cid = "tst_" + uuid.uuid4().hex[:8]
    rel = (req.path or ".").strip()
    reason = "Test kosucusu calistir: " + rel
    pending[cid] = {"id": cid, "kind": "test", "path": rel, "job": jid,
                    "command": reason, "reason": reason, "risk": "warn",
                    "why": "Test dosyalari calistirilacak (onay gerekir).",
                    "ts": time.time()}
    memory.log_command(cid, reason, reason, "warn")
    TEST_JOBS[jid] = {"done": False, "path": rel, "started": time.time()}
    LAST_TEST_JOB["id"] = jid
    return {"ok": True, "job": jid, "approval_id": cid,
            "approval_card": {"id": cid, "kind": "test", "command": reason,
                               "reason": reason, "risk": "warn"}}


@app.get("/api/tests/result")
async def tests_result(job: str = "") -> Dict[str, Any]:
    """job verilmezse son kosulan isi dondurur."""
    jid = job or LAST_TEST_JOB.get("id", "")
    if not jid:
        return {"done": False, "error": "Henuz test calistirilmadi."}
    return TEST_JOBS.get(jid, {"done": False, "error": "Is bulunamadi."})


@app.get("/api/lint")
async def lint(path: str = ".") -> Dict[str, Any]:
    """AST tabanli bagimlilik / kullanilmayan import denetimi."""
    return await asyncio.to_thread(features2.lint_project, path or ".")


@app.post("/api/spellcheck")
async def spellcheck(req: SpellReq) -> Dict[str, Any]:
    """Yerel Turkce yazim denetimi."""
    return features2.spellcheck(req.text or "")


@app.get("/api/scheduler")
async def scheduler_list() -> Dict[str, Any]:
    return {"items": features2.scheduler_items(memory),
            "actions": features2.SCHED_ACTIONS}


@app.post("/api/scheduler/add")
async def scheduler_add(req: ScheduleReq) -> Dict[str, Any]:
    return features2.add_schedule(memory, req.name, req.interval_min,
                                  req.action, req.args)


@app.post("/api/scheduler/remove")
async def scheduler_remove(req: ScheduleReq) -> Dict[str, Any]:
    return {"ok": features2.remove_schedule(memory, req.id)}


def _scheduler_loop() -> None:
    """30 saniyede bir due gorevleri calistirir (arka planda)."""
    while True:
        try:
            for item in features2.due_schedules(memory):
                res = features2.run_schedule(memory, item)
                try:
                    memory.set_setting("log.scheduler",
                                       json.dumps({"ts": time.time(),
                                                   "id": item.get("id"),
                                                   "action": item.get("action"),
                                                   "ok": res.get("ok")},
                                                  ensure_ascii=False))
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(30)


@app.on_event("startup")
def start_scheduler() -> None:
    global _SCHED_STARTED
    if _SCHED_STARTED:
        return
    _SCHED_STARTED = True
    current_profile()
    import threading
    threading.Thread(target=_scheduler_loop, daemon=True).start()


# --- TUM API ROTALARI BITTI; simdi statik dosya yakalayici (en sonda olmali) ---

# ---------------------------------------------------------------------
# Konusma Ani Motoru uclari (v1.13)
# ---------------------------------------------------------------------


class TodoReq(BaseModel):
    metin: str = ""
    kimlik: str = ""


class NotReq(BaseModel):
    baslik: str = ""
    icerik: str = ""


class BatchReq(BaseModel):
    kimlikler: List[str] = []
    sorgu: str = ""


@app.get("/api/niyet")
async def niyet_ucu(q: str = "") -> Dict[str, Any]:
    """Mesaji analiz eder: niyet, guven, varliklar, secilecek sistemler."""
    if orchestrator is None:
        return {"ok": False, "hata": "Konusma Ani Motoru yuklu degil."}
    ork = _niyet_hazirla(q or "")
    return {"ok": True, "sorgu": q, "niyet": ork["ana"], "guven": ork["guven"],
            "etiketler": ork["etiketler"], "varliklar": ork["varliklar"],
            "devral": ork["devral"], "coklu": ork["coklu"],
            "sistemler": ork.get("sistemler", []),
            "netlestir": ork["netlestir"],
            "oneriler": _oneriler(q or "", ork, ork["varliklar"]),
            "hizli_eylem": orchestrator.hizli_eylem(ork["varliklar"])}


@app.get("/api/hesap")
async def hesap_ucu(q: str = "") -> Dict[str, Any]:
    """Dogal dille hesap, tarih hesabi ve birim donusturme."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    sonuclar = []
    for islev in (uretim.tarih_hesabi, uretim.birim_degistir, uretim.hesapla):
        try:
            sonuc = islev(q or "")
        except Exception as exc:
            sonuc = {"ok": False, "hata": str(exc)[:120]}
        if sonuc.get("ok"):
            sonuclar.append(sonuc)
            break
    return {"ok": bool(sonuclar), "sorgu": q, "sonuc": (sonuclar[0] if sonuclar else None)}


@app.get("/api/plan")
async def plan_ucu(q: str = "") -> Dict[str, Any]:
    """Metinden eylem adimlarini cikarir."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.plan_cikar(q or "")


@app.get("/api/kontrol")
async def kontrol_ucu(q: str = "") -> Dict[str, Any]:
    """Kontrol listesi durumunu ozetler."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.kontrol_et(q or "")


@app.get("/api/saglik")
async def saglik_ucu() -> Dict[str, Any]:
    """Tum alt sistemlerin saglik raporu ve aksiyon onerileri."""
    if saglikmod is None:
        return {"ok": False, "hata": "Saglik modulu yuklu degil."}
    rapor = saglikmod.saglik_raporu(DEVRE)
    rapor["oneri"] = saglikmod.oneri_listesi(rapor)
    if systems is not None:
        try:
            rapor["katalog"] = systems.saglik()
        except Exception:
            pass
    return rapor

@app.get("/api/todos")
async def todos_liste(durum: str = "") -> Dict[str, Any]:
    """Yapilacaklar listesi."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    liste = uretim.todo_liste(memory, durum)
    return {"ok": True, "adet": len(liste), "liste": liste,
            "bekleyen": len([x for x in liste if x.get("durum") != "tamamlandi"])}


@app.post("/api/todos")
async def todos_ekle(req: TodoReq) -> Dict[str, Any]:
    """Yapilacaklar listesine madde ekler."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.todo_ekle(memory, req.metin)


@app.post("/api/todos/tamamla")
async def todos_tamamla(req: TodoReq) -> Dict[str, Any]:
    """Yapilacak maddesinin durumunu degistirir."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.todo_tamamla(memory, req.kimlik or req.metin)


@app.post("/api/todos/sil")
async def todos_sil(req: TodoReq) -> Dict[str, Any]:
    """Yapilacak maddesini siler."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.todo_sil(memory, req.kimlik or req.metin)


@app.get("/api/notlar")
async def notlar_liste(limit: int = 20) -> Dict[str, Any]:
    """Alinan notlari listeler."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    liste = uretim.not_liste(memory, limit)
    return {"ok": True, "adet": len(liste), "liste": liste}


@app.post("/api/notlar")
async def notlar_ekle(req: NotReq) -> Dict[str, Any]:
    """Not kaydeder."""
    if uretim is None:
        return {"ok": False, "hata": "Uretkenlik modulu yuklu degil."}
    return uretim.not_ekle(memory, req.baslik, req.icerik)


@app.get("/api/komut-paleti")
async def komut_paleti(q: str = "") -> Dict[str, Any]:
    """Komut paleti: tum araclar, sistemler ve sablonlar tek listede."""
    sablonlar = uretim.sablonlar() if uretim is not None else []
    sistemler = []
    if systems is not None:
        try:
            sistemler = systems.ara_sistem(q, 12) if q else []
        except Exception:
            sistemler = []
    statik = [
        {"id": "chat", "ad": "Sohbet", "yol": "/api/chat",
         "aciklama": "Mesaj gonder"},
        {"id": "saglik", "ad": "Saglik", "yol": "/api/saglik",
         "aciklama": "Alt sistem raporu"},
        {"id": "palet", "ad": "Komut paleti", "yol": "/api/komut-paleti",
         "aciklama": "Bu liste"},
        {"id": "tarayici", "ad": "Tarayici", "yol": "/api/browser",
         "aciklama": "Sayfa ac ve oku"},
        {"id": "terminal", "ad": "Terminal", "yol": "/api/terminal",
         "aciklama": "Cmd komutu calistir"},
        {"id": "sistemler", "ad": "Sistemler", "yol": "/api/systems",
         "aciklama": "Sistem kayit defteri"},
        {"id": "hesap", "ad": "Hesap", "yol": "/api/hesap",
         "aciklama": "Dogal dil hesabi"},
        {"id": "niyet", "ad": "Niyet", "yol": "/api/niyet",
         "aciklama": "Mesaj analizi"},
    ]
    sonuc = []
    q = (q or "").strip().lower()
    for s in sablonlar:
        if not q or q in s["ad"].lower() or q in s["metin"].lower():
            sonuc.append({"tur": "sablon", "id": s["id"], "ad": s["ad"],
                         "metin": s["metin"]})
    for s in statik:
        if not q or q in s["ad"].lower() or q in s["aciklama"].lower():
            sonuc.append({"tur": "arac", "id": s["id"], "ad": s["ad"],
                         "yol": s["yol"], "aciklama": s["aciklama"]})
    for s in sistemler:
        sonuc.append({"tur": "sistem", "id": s.get("id", ""), "ad": s.get("ad", ""),
                     "kategori": s.get("kategori", ""), "not": s.get("not", "")})
    return {"ok": True, "adet": len(sonuc), "liste": sonuc[:40]}


@app.post("/api/systems/run-batch")
async def sistem_toplu(req: BatchReq) -> Dict[str, Any]:
    """Birden fazla sistemi tek turda calistirir."""
    if systems is None:
        return {"ok": False, "hata": "Sistem modulu yuklu degil."}
    sonuclar = await asyncio.to_thread(systems.calistir_toplu, req.kimlikler, req.sorgu)
    return {"ok": True, "adet": len(sonuclar), "sonuclar": sonuclar}


@app.get("/api/systems/health")
async def sistem_saglik() -> Dict[str, Any]:
    """Sistem katalogunun saglik durumu."""
    if systems is None:
        return {"ok": False, "hata": "Sistem modulu yuklu degil."}
    return systems.saglik()


@app.get("/api/systems/search")
async def sistem_arama(q: str = "") -> Dict[str, Any]:
    """Bulanik sistem aramasi."""
    if systems is None:
        return {"ok": False, "hata": "Sistem modulu yuklu degil."}
    liste = await asyncio.to_thread(systems.ara_sistem, q, 25)
    return {"ok": True, "adet": len(liste), "liste": liste}


# =====================================================================
# v1.14  DONANIM + OTOMATIK MODEL + MODEL TARAYICISI
# =====================================================================

class IndirReq(BaseModel):
    model: str = ""


class TarayiciReq(BaseModel):
    url: str = ""


class GorselReq(BaseModel):
    kaynak: str = ""
    soru: str = ""


class KontrolYazReq(BaseModel):
    metin: str = ""


class KontrolTikReq(BaseModel):
    x: int = 0
    y: int = 0
    tus: str = "sol"


class KontrolTusReq(BaseModel):
    tus: str = ""


class TemizlikReq(BaseModel):
    secim: List[str] = []
    onay: bool = False


INDIRME: Dict[str, Any] = {"calisiyor": False, "yuzde": 0, "mb": 0,
                            "toplam_mb": 0, "model": "", "bitti": False,
                            "hata": "", "dosya": ""}


@app.get("/api/donanim")
async def donanim_tara_uc() -> Dict[str, Any]:
    """CPU / RAM / GPU / disk taramasi ve model onerisi."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    rapor = await asyncio.to_thread(donanimmod.donanim_tara)
    oneri = await asyncio.to_thread(donanimmod.model_onerisi, rapor)
    return {"ok": True, "donanim": rapor, "oneri": oneri,
            "baglam": oneri.get("baglam", 8192),
            "durum": await asyncio.to_thread(donanimmod.model_durumu)}


@app.get("/api/model-katalog")
async def model_katalog_uc() -> Dict[str, Any]:
    """Indirilebilir model listesi + disk durumu."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    katalog = await asyncio.to_thread(donanimmod.model_katalog)
    return {"ok": True, "liste": katalog,
            "durum": await asyncio.to_thread(donanimmod.model_durumu)}


@app.get("/api/ilk-acilis")
async def ilk_acilis_uc() -> Dict[str, Any]:
    """Ilk kurulum akisi: tarama, onerilen model, adimlar."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    return await asyncio.to_thread(donanimmod.ilk_acilis)


@app.post("/api/model-indir")
async def model_indir_uc(req: IndirReq) -> Dict[str, Any]:
    """Model indirmesini arka planda baslatir (ilerleme /api/model-indir/durum)."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    if INDIRME.get("calisiyor"):
        return {"ok": False, "hata": "zaten bir indirme calisiyor"}
    INDIRME.update({"calisiyor": True, "yuzde": 0, "mb": 0, "toplam_mb": 0,
                    "model": req.model, "bitti": False, "hata": "", "dosya": ""})

    def ilerleme(bilgi: Dict[str, Any]) -> None:
        INDIRME.update({"yuzde": bilgi.get("yuzde", 0),
                        "mb": bilgi.get("mb", 0),
                        "toplam_mb": bilgi.get("toplam_mb", 0),
                        "model": bilgi.get("model", req.model)})

    def is_parcacigi() -> None:
        try:
            sonuc = donanimmod.model_indir(req.model, ilerleme)
            INDIRME["bitti"] = True
            INDIRME["dosya"] = sonuc.get("dosya", "")
            if not sonuc.get("ok"):
                INDIRME["hata"] = sonuc.get("hata", "")
            else:
                INDIRME["yuzde"] = 100
        except Exception as exc:
            INDIRME["hata"] = str(exc)
        finally:
            INDIRME["calisiyor"] = False

    threading.Thread(target=is_parcacigi, daemon=True).start()
    return {"ok": True, "not": "indirme basladi"}


@app.get("/api/model-indir/durum")
async def model_indir_durum() -> Dict[str, Any]:
    """Indirme ilerlemesi."""
    return dict(INDIRME)


@app.get("/api/tarayici/durum")
async def tarayici_durum_uc() -> Dict[str, Any]:
    """Model tarayicisinin durumu + acik sekmeler."""
    if tarayicipenk is None:
        return {"ok": False, "hata": "Tarayici kopru modulu yuklu degil."}
    return await asyncio.to_thread(tarayicipenk.durum)


@app.post("/api/tarayici/ac")
async def tarayici_ac_uc(req: TarayiciReq) -> Dict[str, Any]:
    """Model tarayicisini acar / gorunur sekme acar."""
    if tarayicipenk is None:
        return {"ok": False, "hata": "Tarayici kopru modulu yuklu degil."}
    if req.url:
        return await asyncio.to_thread(tarayicipenk.ac, req.url)
    return await asyncio.to_thread(tarayicipenk.baslat, "about:blank")


@app.post("/api/tarayici/kapat")
async def tarayici_kapat_uc() -> Dict[str, Any]:
    """Model tarayicisini kapatir."""
    if tarayicipenk is None:
        return {"ok": False, "hata": "Tarayici kopru modulu yuklu degil."}
    return await asyncio.to_thread(tarayicipenk.kapat)


@app.get("/api/tarayici/ekran")
async def tarayici_ekran_uc() -> Dict[str, Any]:
    """Model tarayici penceresinin canli goruntusu."""
    if tarayicipenk is None:
        return {"ok": False, "hata": "Tarayici kopru modulu yuklu degil."}
    return await asyncio.to_thread(tarayicipenk.ekran_goruntusu)



# =====================================================================
# v1.14  GORSEL + MASAUSTU KONTROLU + GUVENLI TEMIZLIK
# =====================================================================

@app.get("/api/gorsel/durum")
async def gorsel_durum_uc() -> Dict[str, Any]:
    """Gorsel yetenek durumu (Gemini anahtari / yerel mmproj)."""
    if gorselmod is None:
        return {"ok": False, "hata": "Gorsel modulu yuklu degil."}
    return await asyncio.to_thread(gorselmod.gorsel_durum)


@app.post("/api/gorsel/acikla")
async def gorsel_acikla_uc(req: GorselReq) -> Dict[str, Any]:
    """Gorseli analiz eder (dosya yolu / adres / base64)."""
    if gorselmod is None:
        return {"ok": False, "hata": "Gorsel modulu yuklu degil."}
    soru = req.soru or gorselmod.VARSAYILAN_SORU
    if req.kaynak:
        return await asyncio.to_thread(gorselmod.gorunum, req.kaynak, soru)
    return await asyncio.to_thread(gorselmod.ekran_acikla, soru)


@app.post("/api/gorsel/ekran")
async def gorsel_ekran_uc(req: GorselReq) -> Dict[str, Any]:
    """Anlik ekrani analiz eder."""
    if gorselmod is None:
        return {"ok": False, "hata": "Gorsel modulu yuklu degil."}
    soru = req.soru or "Bu ekranda ne goruyorsun? Turkce anlat."
    return await asyncio.to_thread(gorselmod.ekran_acikla, soru)


@app.get("/api/kontrol/durum")
async def kontrol_durum_uc() -> Dict[str, Any]:
    """Masaustu kontrolu durumu."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.durum)


@app.post("/api/kontrol/aktif")
async def kontrol_aktif_uc(req: KontrolTusReq) -> Dict[str, Any]:
    """Kontrolu acar veya kapatir (acil guvenlik anahtari)."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    if str(req.tus).lower() in ("kapat", "off", "kapali", "stop"):
        return await asyncio.to_thread(kontrolmod.durdur)
    return await asyncio.to_thread(kontrolmod.aktif_ac)


@app.post("/api/kontrol/yaz")
async def kontrol_yaz_uc(req: KontrolYazReq) -> Dict[str, Any]:
    """Klavyeyle metin yazar."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.yaz, req.metin)


@app.post("/api/kontrol/tik")
async def kontrol_tik_uc(req: KontrolTikReq) -> Dict[str, Any]:
    """Ekranda tiklar."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.tik, req.x, req.y, req.tus)


@app.post("/api/kontrol/tus")
async def kontrol_tus_uc(req: KontrolTusReq) -> Dict[str, Any]:
    """Ozel tusa basar (enter, ctrl+s, f5...)."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.tus, req.tus)


@app.post("/api/kontrol/kaydir")
async def kontrol_kaydir_uc(req: KontrolTikReq) -> Dict[str, Any]:
    """Tekerlegi kaydirir."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.kaydir, req.x)


@app.get("/api/kontrol/ekran")
async def kontrol_ekran_uc() -> Dict[str, Any]:
    """Canli ekran goruntusu (base64 JPEG)."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.ekran_goruntusu)


@app.get("/api/kontrol/akis")
async def kontrol_akis_uc() -> Dict[str, Any]:
    """Canli eylem gunlugu."""
    if kontrolmod is None:
        return {"ok": False, "hata": "Kontrol modulu yuklu degil."}
    return await asyncio.to_thread(kontrolmod.akis)


@app.get("/api/temizlik/tara")
async def temizlik_tara_uc() -> Dict[str, Any]:
    """Guvenli temizlik hedeflerinin boyut raporu (silme yapmaz)."""
    if temizlikmod is None:
        return {"ok": False, "hata": "Temizlik modulu yuklu degil."}
    return await asyncio.to_thread(temizlikmod.tara)


@app.post("/api/temizlik/temizle")
async def temizlik_temizle_uc(req: TemizlikReq) -> Dict[str, Any]:
    """Secili guvenli hedefleri temizler (onay zorunlu)."""
    if temizlikmod is None:
        return {"ok": False, "hata": "Temizlik modulu yuklu degil."}
    return await asyncio.to_thread(temizlikmod.temizle,
                                  req.secim or [], req.onay)


@app.get("/api/temizlik/rapor")
async def temizlik_rapor_uc() -> Dict[str, Any]:
    """Son temizlik raporu."""
    if temizlikmod is None:
        return {"ok": False, "hata": "Temizlik modulu yuklu degil."}
    return await asyncio.to_thread(temizlikmod.rapor)


@app.get("/api/hizlilik")
async def hizlilik_uc() -> Dict[str, Any]:
    """Bilgisayar yavaslik analizi ve hizlandirma onerileri."""
    if temizlikmod is None:
        return {"ok": False, "hata": "Temizlik modulu yuklu degil."}
    return await asyncio.to_thread(temizlikmod.hizlilik_analizi)



class ModelSecReq(BaseModel):
    model: str = ""


def _model_indir_baslat(model_id: str) -> Dict[str, Any]:
    """Model indirmesini arka planda baslatir (ilerleme /api/model-indir/durum)."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    if INDIRME.get("calisiyor"):
        return {"ok": False, "hata": "zaten bir indirme calisiyor"}
    INDIRME.update({"calisiyor": True, "yuzde": 0, "mb": 0, "toplam_mb": 0,
                    "model": model_id, "bitti": False, "hata": "", "dosya": ""})

    def ilerleme(bilgi: Dict[str, Any]) -> None:
        INDIRME.update({"yuzde": bilgi.get("yuzde", 0),
                        "mb": bilgi.get("mb", 0),
                        "toplam_mb": bilgi.get("toplam_mb", 0),
                        "model": bilgi.get("model", model_id)})

    def is_parcacigi() -> None:
        try:
            sonuc = donanimmod.model_indir(model_id, ilerleme)
            INDIRME["bitti"] = True
            INDIRME["dosya"] = sonuc.get("dosya", "")
            if not sonuc.get("ok"):
                INDIRME["hata"] = sonuc.get("hata", "")
            else:
                INDIRME["yuzde"] = 100
        except Exception as exc:
            INDIRME["hata"] = str(exc)
        finally:
            INDIRME["calisiyor"] = False

    threading.Thread(target=is_parcacigi, daemon=True).start()
    return {"ok": True, "not": "indirme basladi"}


def _model_aktiflestir(model_id: str) -> Dict[str, Any]:
    """Secilen modeli indirir (gerekirse) ve aktiflestirir."""
    if donanimmod is None or modelmgr is None:
        return {"ok": False, "hata": "model modulu yuklu degil."}
    kayit = None
    for k in donanimmod.KATALOG:
        if model_id in (str(k.get("id")), str(k.get("mg"))):
            kayit = k
            break
    if kayit is None:
        return {"ok": False, "hata": "bilinmeyen model: " + str(model_id)}
    yol = os.path.join(donanimmod.MODEL_KLASORU, kayit["dosya"])
    if not os.path.exists(yol):
        baslat = _model_indir_baslat(kayit["id"])
        if not baslat.get("ok"):
            return baslat
        return {"ok": True, "adim": "indiriliyor", "model": kayit["ad"],
                "quant": kayit.get("quant", ""),
                "boyut_mb": kayit["boyut_mb"]}
    mg = str(kayit.get("mg") or kayit["id"])
    sonuc = modelmgr.degistir(mg)
    if not sonuc.get("ok"):
        return {"ok": False, "hata": sonuc.get("not", "model aktiflestirilemedi")}
    return {"ok": True, "adim": "aktif", "model": kayit["ad"], "id": mg,
            "quant": kayit.get("quant", ""),
            "baglam": sonuc.get("ctx", donanimmod.baglam_onerisi())}


@app.get("/api/model-secim")
async def model_secim_uc() -> Dict[str, Any]:
    """Model secim ekrani verisi: katalog + durum + otomatik oneri."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    katalog = await asyncio.to_thread(donanimmod.model_katalog)
    oneri = await asyncio.to_thread(donanimmod.otomatik_secim)
    durum = await asyncio.to_thread(donanimmod.model_durumu)
    aktif_id = str((durum.get("aktif") or {}).get("aktif_id") or "")
    for k in katalog:
        k["aktif"] = (str(k.get("mg") or k.get("id")) == aktif_id)
        k["uygun"] = bool(k.get("uygun"))
    return {"ok": True, "liste": katalog, "oneri": oneri, "durum": durum,
            "baglam_merdiveni": list(donanimmod.BAGLAM_MERDIVENI),
            "oto_ctx": donanimmod.baglam_onerisi()}


@app.post("/api/model-kur")
async def model_kur_uc(req: ModelSecReq) -> Dict[str, Any]:
    """Otomatik kurulum: en mantikli modeli indir + aktiflestir + baglam ayarla."""
    if donanimmod is None:
        return {"ok": False, "hata": "Donanim modulu yuklu degil."}
    if req.model:
        return await asyncio.to_thread(_model_aktiflestir, req.model)
    oneri = await asyncio.to_thread(donanimmod.otomatik_secim)
    return await asyncio.to_thread(_model_aktiflestir, str(oneri.get("model_id")))


@app.post("/api/model-sec")
async def model_sec_uc(req: ModelSecReq) -> Dict[str, Any]:
    """Secilen modeli indirir (gerekirse) ve aktiflestirir."""
    return await asyncio.to_thread(_model_aktiflestir, req.model)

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
