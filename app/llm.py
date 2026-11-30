"""llama.cpp (llama-server) istemcisi - OpenAI uyumlu API, SSE akis destekli."""
from __future__ import annotations

import json
import re
from typing import AsyncGenerator, Dict, Iterable, List, Optional

import httpx

DEFAULT_BASE = "http://127.0.0.1:8080"


CONTROL_BLOCK_RE = re.compile(r"<(?:CMD|WRITE)\b[^>]*>.*?</(?:CMD|WRITE)>", re.S | re.I)
CONTROL_OPEN_RE = re.compile(r"<(?:CMD|WRITE)\b[^>]*>.*$", re.S | re.I)


def sanitize_content(text: str) -> str:
    """Gecmiste kalmis komut/dosya etiketlerini temizler (jinja sablonunu bozarlar)."""
    if not text:
        return ""
    out = CONTROL_BLOCK_RE.sub(" [onay bekleyen komut] ", text)
    out = CONTROL_OPEN_RE.sub(" ", out)
    return out.strip()


def sanitize_messages(messages: List[Dict]) -> List[Dict]:
    """Mesaj listesini sunucuya gondermeden once guvenli hale getirir."""
    out = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role", "user")
        content = sanitize_content(m.get("content", ""))
        out.append({"role": role, "content": content})
    return out


def simplify_messages(messages: List[Dict]) -> List[Dict]:
    """400 alindiginda gecmisi kisaltip son kullanici mesajini korur."""
    cleaned = sanitize_messages(messages)
    if len(cleaned) <= 3:
        return cleaned
    return cleaned[:1] + cleaned[-2:]


class LlamaClient:
    def __init__(self, base_url: str = DEFAULT_BASE, model: str = "local", timeout: float = 1800.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def health(self) -> Dict:
        try:
            async with httpx.AsyncClient(timeout=6) as c:
                r = await c.get(f"{self.base_url}/health")
                return {"ok": r.status_code == 200, "status": r.json().get("status", "?")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def models(self) -> List[str]:
        try:
            async with httpx.AsyncClient(timeout=8) as c:
                r = await c.get(f"{self.base_url}/v1/models")
                r.raise_for_status()
                return [m.get("id", "") for m in r.json().get("data", [])]
        except Exception:
            return []

    async def stream_chat(self, messages: List[Dict], temperature: float = 0.6,
                          max_tokens: int = 1200) -> AsyncGenerator[Dict, None]:
        """Token akisi: her biri {"type":"token","text":...}.

        llama.cpp'in jinja sablonu gecmiste kalan <CMD>/<WRITE> etiketlerini
        cozumleyemiyor (HTTP 400). Bu yuzden mesajlar temizlenir ve 400 alinirsa
        sadelestirilmis bir sekilde bir kez daha denenir.
        """
        payload = {
            "model": self.model,
            "messages": sanitize_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        try:
            import json as _json, os as _os
            _dbg = r"C:\Users\WantaBlack\Desktop\Jarvis\logs\llm-payload.json"
            with open(_dbg, "w", encoding="utf-8") as _fh:
                _fh.write(_json.dumps(payload, ensure_ascii=False, default=str)[:2000])
        except Exception:
            pass
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as c:
                    async with c.stream("POST", f"{self.base_url}/v1/chat/completions", json=payload) as resp:
                        resp.raise_for_status()
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data:"):
                                continue
                            chunk = line[5:].strip()
                            if chunk == "[DONE]":
                                break
                            try:
                                obj = json.loads(chunk)
                            except json.JSONDecodeError:
                                continue
                            for choice in obj.get("choices", []):
                                piece = (choice.get("delta") or {}).get("content")
                                if piece:
                                    yield {"type": "token", "text": piece}
                return
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code == 400 and attempt == 0:
                    # gecmisi sadelestirip tekrar dene
                    payload["messages"] = simplify_messages(payload["messages"])
                    continue
                raise
        raise last_error if last_error else RuntimeError("LLM akisi basarisiz")

    async def complete(self, messages: List[Dict], temperature: float = 0.2,
                       max_tokens: int = 600) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(f"{self.base_url}/v1/chat/completions", json=payload)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
