"""llama.cpp (llama-server) istemcisi - OpenAI uyumlu API, SSE akis destekli.

ONEMLI: Gemma 3 jinja sablonu konusma rollerinin KATI SIRA ile
user/assistant/user/assistant... olmasini zorunlu kilar. Aksi halde
HTTP 400 "Conversation roles must alternate" hatasi doner.
Bu yuzden gonderimden once mesajlar normalize edilir.
"""
from __future__ import annotations

import json
from typing import AsyncGenerator, Dict, List, Optional

import httpx

DEFAULT_BASE = "http://127.0.0.1:8080"


def normalize_messages(messages: List[Dict]) -> List[Dict]:
    """Mesaj listesini Gemma 3 sablonuna uygun hale getirir.

    - Tum 'system' mesajlari ilk sira birlestirilir.
    - Art arda gelen ayni roller birlestirilir (user+user -> user).
    - Son mesaj her zaman 'user' olur (sablonda zorunlu).
    - Metin icerigi DEGISTIRILMEZ; <CMD> gibi etiketler model icin
      faydalidir ve sablonu bozmaz (canli test ile dogrulandi).
    """
    system_parts: List[str] = []
    rest: List[tuple] = []

    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role", "user")).strip().lower()
        content = m.get("content") or ""
        if not isinstance(content, str):
            content = str(content)
        content = content.strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        elif role in ("user", "assistant"):
            rest.append((role, content))

    out: List[Dict[str, str]] = []
    if system_parts:
        out.append({"role": "system", "content": "\n\n".join(system_parts)})

    for role, content in rest:
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})

    # Sablon son mesajin 'user' olmasini istiyor.
    while out and out[-1]["role"] != "user":
        out.pop()

    if not out:
        out = [{"role": "user", "content": "Merhaba."}]
    return out


def simplify_messages(messages: List[Dict]) -> List[Dict]:
    """400 alindiginda en minimal GECERLI mesaj dizisine duser.

    Sadece sistem promptu + son kullanici mesaji. Bu dizi her zaman
    Gemma 3 sablonunun kabul ettigi sekildedir.
    """
    cleaned = normalize_messages(messages)
    system_msg = cleaned[0] if cleaned and cleaned[0]["role"] == "system" else None
    last_user = None
    for m in reversed(cleaned):
        if m["role"] == "user":
            last_user = m
            break
    out: List[Dict[str, str]] = []
    if system_msg:
        out.append(system_msg)
    out.append(last_user or {"role": "user", "content": "Merhaba."})
    return out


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

        Once normalize edilir. 400 gelirse (sablon/ayar hatasi) gecmisi
        sadelestirip bir kez daha denenir.
        """
        payload = {
            "model": self.model,
            "messages": normalize_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as c:
                    async with c.stream("POST", f"{self.base_url}/v1/chat/completions",
                                        json=payload) as resp:
                        if resp.status_code >= 400:
                            body = (await resp.aread()).decode("utf-8", "ignore")[:600]
                            raise httpx.HTTPStatusError(
                                f"LLM HTTP {resp.status_code}: {body}",
                                request=resp.request, response=resp)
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
                if attempt == 0:
                    payload["messages"] = simplify_messages(payload["messages"])
                    continue
                raise
        raise last_error if last_error else RuntimeError("LLM akisi basarisiz")

    async def complete(self, messages: List[Dict], temperature: float = 0.2,
                       max_tokens: int = 600, repeat_penalty: float = 1.0,
                       frequency_penalty: float = 0.0) -> str:
        payload = {
            "model": self.model,
            "messages": normalize_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        # Tekrar cezasi: kucuk modeller bazi cevirilerde donguye giriyor
        # ("Oto plik, ktory pisal: ..." gibi). Varsayilan 1.0 = kapali.
        if repeat_penalty and float(repeat_penalty) != 1.0:
            payload["repeat_penalty"] = float(repeat_penalty)
        if frequency_penalty:
            payload["frequency_penalty"] = float(frequency_penalty)
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(f"{self.base_url}/v1/chat/completions", json=payload)
            if r.status_code >= 400:
                raise RuntimeError(f"LLM HTTP {r.status_code}: {r.text[:600]}")
            return r.json()["choices"][0]["message"]["content"]
