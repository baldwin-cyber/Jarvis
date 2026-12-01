"""Gemini isci ajani: gercek araclarla dosya yazar, duzenler, derleme komutu calistirir.

Akis:
  gorev -> Gemini (tool tanimlariyla) -> arac cagrisi -> guvenlik kapisi
  * salt okunur araclar (list_files, read_file) otomatik calisir
  * yazma / duzenleme / derleme -> kullanici onayi ister, onay gelince devam eder
  * blocked olan hicbir zaman calismaz

Butce: azami MAX_STEPS tur, her turda birden fazla arac cagrisi olabilir.
"""
from __future__ import annotations

import asyncio
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional

import gemini as G
import safety

MAX_STEPS = 7
MAX_READ_BYTES = 120_000

WORKER_SYSTEM_PROMPT = """Sen JARVIS'in yazilim iscinisin. Turkce konus.

Gorevin: istegi HEMEN uygula, sadece anlatma.
- Dosya yazacaksan write_file aracini kullan.
- Var olan bir dosyada degisiklik yapacaksan once read_file ile oku, sonra edit_file kullan.
- Derleme/calistirma gerekiyorsa run_build aracini kullan.
- Calisma klasoru (workspace) disina ASLA yazma. Sistem klasorlerine dokunma.
- Silme komutu uretme.
- Isi bitince Turkce ve kisa bir ozet ver: ne yaptin, hangi dosyalar degisti.

Kurallar:
- Her adimda arac kullan; sadece aciklama yapma.
- Bir dosyanin icerigini bilmiyorsan once read_file ile oku.
- Path degerlerini workspace'e gore ver (ornek: oyun.py, games/oyun.py)."""


TOOLS = [
    {"name": "list_files",
     "description": "Calisma klasorundeki dosya ve klasorleri listeler.",
     "parameters": {"type": "OBJECT",
                    "properties": {"path": {"type": "STRING",
                                            "description": "Klasor yolu. Bos ise kok."}},
                    "required": []}},
    {"name": "read_file",
     "description": "Bir dosyanin icerigini okur.",
     "parameters": {"type": "OBJECT",
                    "properties": {"path": {"type": "STRING"}},
                    "required": ["path"]}},
    {"name": "write_file",
     "description": "Calisma klasorune yeni dosya yazar (var olanin uzerine yazar).",
     "parameters": {"type": "OBJECT",
                    "properties": {"path": {"type": "STRING"},
                                   "content": {"type": "STRING"}},
                    "required": ["path", "content"]}},
    {"name": "edit_file",
     "description": "Dosyadaki bir metni baska bir metinle degistirir (tam metin degil, parca).",
     "parameters": {"type": "OBJECT",
                    "properties": {"path": {"type": "STRING"},
                                   "old_string": {"type": "STRING"},
                                   "new_string": {"type": "STRING"}},
                    "required": ["path", "old_string", "new_string"]}},
    {"name": "run_build",
     "description": "Derleme veya calistirma komutu calistirir (workspace icinde).",
     "parameters": {"type": "OBJECT",
                    "properties": {"command": {"type": "STRING"}},
                    "required": ["command"]}},
]

READ_ONLY_TOOLS = ("list_files", "read_file")


def _rel(path: str) -> str:
    """Modelin verdigi yolu workspace gorecel yola cevirir."""
    p = (path or "").strip().replace("\\", "/")
    if p.lower().startswith("workspace/"):
        p = p[len("workspace/"):]
    return p.lstrip("/")


def _abs(rel: str) -> str:
    return os.path.join(safety.WORKSPACE, _rel(rel))


# --- salt okunur araclar (onay gerekmez) ------------------------------------
def exec_readonly(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_files":
        target = _abs(str(args.get("path", "")))
        if not safety.path_allowed(target):
            return {"ok": False, "error": "Bu yol workspace disinda; erisim reddedildi."}
        if not os.path.isdir(target):
            return {"ok": False, "error": "Klasor bulunamadi: " + _rel(str(args.get("path", "")))}
        rows = []
        for entry in sorted(os.listdir(target))[:300]:
            full = os.path.join(target, entry)
            rows.append(entry + ("/" if os.path.isdir(full) else ""))
        return {"ok": True, "path": _rel(str(args.get("path", ""))), "entries": rows}
    if name == "read_file":
        target = _abs(str(args.get("path", "")))
        if not safety.path_allowed(target):
            return {"ok": False, "error": "Bu yol workspace disinda; erisim reddedildi."}
        if not os.path.isfile(target):
            return {"ok": False, "error": "Dosya bulunamadi: " + _rel(str(args.get("path", "")))}
        try:
            with open(target, "r", encoding="utf-8", errors="replace") as fh:
                data = fh.read(MAX_READ_BYTES)
        except Exception as exc:
            return {"ok": False, "error": "Okuma hatasi: " + str(exc)}
        return {"ok": True, "path": _rel(str(args.get("path", ""))), "content": data}
    return {"ok": False, "error": "Bilinmeyen arac: " + name}


class WorkerJob:
    """Bir isci gorevinin durumu (onay bekleyen adimlar burada tutulur)."""

    def __init__(self, job_id: str, task: str):
        self.id = job_id
        self.task = task
        self.event = asyncio.Event()
        self.result: Optional[Dict[str, Any]] = None
        self.done = False
        self.created = time.time()


JOBS: Dict[str, WorkerJob] = {}


def get_job(job_id: str) -> Optional[WorkerJob]:
    return JOBS.get(job_id)


def resolve_job(job_id: str, result: Dict[str, Any]) -> bool:
    """Onay sonucunu bekleyen isci adimina teslim eder."""
    job = JOBS.get(job_id)
    if not job:
        return False
    job.result = result
    job.event.set()
    return True


def _fc_part(fc: Dict[str, Any]) -> Dict[str, Any]:
    """Gercek functionCall parcasini korur.

    Gemini 3.x, konusma devam ederken thoughtSignature alanini istiyor;
    parca sifirdan kurulursa API "missing a thought_signature" hatasi verir.
    """
    raw = fc.get("part")
    if isinstance(raw, dict) and raw.get("functionCall"):
        return raw
    return {"functionCall": {"name": fc.get("name", ""), "args": fc.get("args") or {}}}


def _tool_response(name: str, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"role": "user",
            "parts": [{"functionResponse": {"name": name, "response": result}}]}


async def run_worker(task: str, job: WorkerJob, pending: Dict[str, Any],
                     memory, max_steps: int = MAX_STEPS):
    """Isci ajan dongusu. SSE olaylari uretir (async generator)."""
    history: List[Dict[str, Any]] = [
        {"role": "system", "content": WORKER_SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    yield {"type": "state", "mode": "thinking", "worker": True}
    step = 0
    while step < max_steps:
        step += 1
        try:
            resp = await asyncio.to_thread(
                G.CLIENT.generate, history, [TOOLS], 0.2, 4096)
        except Exception as exc:
            if step > 1:
                # Adimlar yapildi, sadece OZET alinamadi (yogun saat / kota).
                yield {"type": "token",
                       "text": "\n[Isci] Is adimlari tamamlandi; ozet alinamadi: " + str(exc)[:160]}
            else:
                yield {"type": "error", "message": "Gemini hatasi: " + str(exc)}
            break
        calls = resp.get("functionCalls") or []
        if not calls:
            text = (resp.get("text") or "").strip()
            if text:
                yield {"type": "token", "text": text}
            break

        for fc in calls:
            name = fc.get("name") or ""
            args = fc.get("args") or {}
            yield {"type": "step", "step": step, "tool": name,
                   "text": "%s: %s" % (name, args.get("path") or args.get("command") or "")}

            if name in READ_ONLY_TOOLS:
                result = await asyncio.to_thread(exec_readonly, name, args)
                yield {"type": "step_result", "tool": name, "ok": bool(result.get("ok")),
                       "text": _short_result(result)}
                history.append({"role": "assistant",
                                "parts": [_fc_part(fc)]})
                history.append(_tool_response(name, result))
                continue

            # --- onay gerektiren araclar ---
            cid = "wk_" + uuid.uuid4().hex[:8]
            if name == "write_file":
                rel = _rel(str(args.get("path", "")))
                ok_path = safety.path_allowed(os.path.join(safety.WORKSPACE, rel))
                risk = "warn" if ok_path else "blocked"
                why = "" if ok_path else "Guvenlik: yol workspace disinda."
                label = "Dosya yaz: " + rel
                pending[cid] = {"id": cid, "kind": "write", "path": rel,
                                "content": str(args.get("content", "")),
                                "command": label, "reason": label, "risk": risk,
                                "why": why, "ts": time.time(), "job_id": job.id}
            elif name == "edit_file":
                rel = _rel(str(args.get("path", "")))
                ok_path = safety.path_allowed(os.path.join(safety.WORKSPACE, rel))
                risk = "warn" if ok_path else "blocked"
                why = "" if ok_path else "Guvenlik: yol workspace disinda."
                label = "Dosya duzenle: " + rel
                pending[cid] = {"id": cid, "kind": "edit", "path": rel,
                                "old_string": str(args.get("old_string", "")),
                                "new_string": str(args.get("new_string", "")),
                                "command": label, "reason": label, "risk": risk,
                                "why": why, "ts": time.time(), "job_id": job.id}
            elif name == "run_build":
                cmd = str(args.get("command", "")).strip()
                risk, why = safety.classify(cmd)
                label = "Komut: " + cmd
                pending[cid] = {"id": cid, "kind": "command", "command": cmd,
                                "reason": label, "risk": risk, "why": why,
                                "ts": time.time(), "job_id": job.id}
            else:
                result = {"ok": False, "error": "Bilinmeyen arac: " + name}
                history.append({"role": "assistant",
                                "parts": [_fc_part(fc)]})
                history.append(_tool_response(name, result))
                continue

            try:
                memory.log_command(cid, label, label, risk)
            except Exception:
                pass
            # Event ONCEDEN olusturulur: kullanici onayi yield'dan hemen
            # sonra gonderirse set() yeni event'i yakalayip kaybetmesin.
            job.event = asyncio.Event()
            job.result = None
            yield {"type": "command", "id": cid, "command": label,
                   "reason": label, "risk": risk, "worker": True}
            try:
                await asyncio.wait_for(job.event.wait(), timeout=900)
            except asyncio.TimeoutError:
                result = {"ok": False, "error": "Onay gelmedi (zaman asimi)."}
            else:
                result = job.result or {"ok": False, "error": "Onay sonucu yok."}
            pending.pop(cid, None)
            yield {"type": "step_result", "tool": name,
                   "ok": bool(result.get("ok")), "text": _short_result(result)}
            history.append({"role": "assistant",
                            "parts": [_fc_part(fc)]})
            history.append(_tool_response(name, result))
            if not result.get("ok"):
                # Basarisiz adimda donguyu kes: model sonsuz denemesin.
                yield {"type": "token",
                       "text": "\n[Isci] Adim basarisiz oldu, devam edilmedi."}
                job.done = True
                return
    job.done = True
    yield {"type": "state", "mode": "idle", "worker": True}



# --- Is gorevi tespiti (otomatik yonlendirme) ------------------------------
WORK_PATTERNS = [
    r"\b(yaz|yazsana|yazdir|yazdır|yazar\s+misin|yazar\s+mısın|yazabilir\s+misin|yazabilir\s+mısın)\b",
    r"\b(olustur|oluştur|olusturalim|oluşturalım)\b",
    r"\b(ekle|ekleyelim|eklesene)\b",
    r"\b(duzenle|düzenle|duzenlesene|düzenlesene|degistir|değiştir)\b",
    r"\b(duzelt|düzelt|duzeltirsen|düzeltirsen)\b",
    r"\b(derle|derleme|derleyelim|build|compile|kompile)\b",
    r"\b(calistir|çalıştır|calistiralim|çalıştıralım|kostur|koştur)\b",
    r"\b(oku|okumam|read|listele|dosyalari\s+listele)\b",
    r"\b(refactor|yeniden\s+yaz|implement|implementasyon|debug|hata\s+ayikla|hata\s+ayıkla)\b",
    r"\b(create|write|edit|implement|generate|fix|debug|refactor|compile|build|deploy)\b",
]

_WORK_RE = re.compile("|".join(WORK_PATTERNS), re.I)


def is_work_task(message: str) -> bool:
    """Mesaj bir yazilim is gorevi mi? (dosya yazma, duzenleme, derleme...)

    Once ALT AJANLAR karar verir (Sohbet Muhafizi + Komut Avcisi).
    Boylece "bana bir siir yaz" gibi sohbetler isciye gitmez.
    """
    if not message:
        return False
    try:
        import agents
        return agents.analiz_et(message)["sohbet"]["tur"] == "gorev"
    except Exception:
        return bool(_WORK_RE.search(message))


def _short_result(result: Dict[str, Any]) -> str:
    if not result.get("ok"):
        return "HATA: " + str(result.get("error", ""))[:200]
    if "content" in result:
        return "okundu (" + str(len(result.get("content") or "")) + " karakter)"
    if "entries" in result:
        return ", ".join(result["entries"][:25]) or "(bos)"
    if "output" in result:
        return str(result.get("output", ""))[:300]
    return "tamam"
