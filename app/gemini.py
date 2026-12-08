"""Gemini istemcisi: 10 anahtar havuzu + model zinciri + is hata toleransi.

Tasarim:
  * KeyPool  -> 10 anahtari round-robin kullanir; 429 alan anahtar gecici
                olarak dislanir (cooldown), 503/404'te model zincirinde
                siradaki modele gecilir.
  * GeminiClient.generate() -> tek bir generateContent cagrisi yapar,
                gerekirse anahtar/model degistirerek tekrar dener.
  * Streaming desteklenir (SSE), tool (function) cagrilari desteklenir.

Gizli anahtarlar SADECE diskten okunur; repoya girmez.
"""
from __future__ import annotations

import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"

# Sirayla denenir: en iyi model once, yedekler arkasinda.
MODEL_CHAIN = [
    # Siralama onemli: en saglam modeller onde. 10 anahtar uzerinde test
    # edildi - hepsi 10/10 calisiyordu, ama yogun saatlerde 503 verirler.
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

REQUEST_TIMEOUT = 45   # asili model 45 sn sonra birakilir (2 dk beklemek yok)

# Anahtar dosyasi adaylari (sira onemli). Proje klasoru tasindiginda
# (orn. masaustu arsivlemesi) anahtar dosyasi yeni kokte kalir; bu yuzden
# uygulama klasoru, bir ust klasor (arsiv koku) ve masaustu denenir.
_UYGULAMA_KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_UST_KOK = os.path.dirname(_UYGULAMA_KOK)
DEFAULT_KEY_FILES = [
    os.path.join(os.path.expanduser("~"), "Desktop", "gemini.txt"),
    os.path.join(_UYGULAMA_KOK, "gemini.txt"),
    os.path.join(_UST_KOK, "gemini.txt"),
    os.path.join(_UYGULAMA_KOK, "gemini_keys.txt"),
    os.path.join(_UST_KOK, "gemini_keys.txt"),
]

SAFETY_SETTINGS = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_ONLY_HIGH"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_ONLY_HIGH"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_ONLY_HIGH"},
]


def _find_key_file() -> Optional[str]:
    env = os.environ.get("JARVIS_GEMINI_KEYS")
    cands = ([env] if env else []) + DEFAULT_KEY_FILES
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return None


class KeyPool:
    """Anahtar havuzu: round-robin + hata bazli gecici devre kesme."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or _find_key_file()
        self.keys: List[str] = []
        self.cooldown: Dict[str, float] = {}
        self._idx = 0
        self._lock = threading.Lock()
        self.stats: Dict[str, int] = {}
        self.load()

    def load(self) -> int:
        self.keys = []
        if self.path and os.path.isfile(self.path):
            with open(self.path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        self.keys.append(line)
        return len(self.keys)

    def count(self) -> int:
        return len(self.keys)

    def mark(self, key: str, status: str) -> None:
        self.stats[status] = self.stats.get(status, 0) + 1
        if status == "429":
            self.cooldown[key] = time.time() + 25.0

    def pick(self, avoid: Optional[str] = None) -> Optional[str]:
        if not self.keys:
            return None
        now = time.time()
        with self._lock:
            n = len(self.keys)
            order = [(self._idx + i) % n for i in range(n)]
            self._idx = (self._idx + 1) % n
            for i in order:
                k = self.keys[i]
                if k == avoid:
                    continue
                if self.cooldown.get(k, 0) > now:
                    continue
                return k
            # Hepsi cooldown'da: en eski gecerlilik suresi olani sec.
            return min(self.keys, key=lambda k: self.cooldown.get(k, 0))

    def snapshot(self) -> Dict[str, Any]:
        return {
            "total": len(self.keys),
            "source": self.path or "",
            "stats": dict(self.stats),
            "cooldown": sum(1 for v in self.cooldown.values() if v > time.time()),
        }


POOL = KeyPool()


class GeminiError(Exception):
    def __init__(self, message: str, status: int = 0, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


def _post(url: str, body: Dict[str, Any], timeout: int = 120) -> Tuple[int, str]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")
    except Exception as exc:
        return 0, "NET:" + str(exc)


def _parse_error(body: str) -> Tuple[str, str]:
    try:
        err = json.loads(body)["error"]
        return str(err.get("status", "")), str(err.get("message", body))[:300]
    except Exception:
        return "", body[:300]


class GeminiClient:
    """Anahtar havuzu + model zinciri ile uretim."""

    def __init__(self, pool: Optional[KeyPool] = None,
                 models: Optional[List[str]] = None,
                 max_attempts: int = 10,
                 timeout: int = REQUEST_TIMEOUT):
        self.pool = pool or POOL
        self.models = list(models or MODEL_CHAIN)
        self.max_attempts = max_attempts
        self.timeout = timeout
        # Bir kez calisan model oncelikli olur (asili modela tekrar dusenme).
        self._preferred: Optional[str] = None

    # -- yardimcilar -------------------------------------------------
    @staticmethod
    def _contents(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Mesaj listesini Gemini 'contents' bicimine cevirir."""
        out: List[Dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            if role == "system":
                continue
            grole = "model" if role == "assistant" else "user"
            parts = m.get("parts")
            if parts is None:
                parts = [{"text": m.get("content", "")}]
            out.append({"role": grole, "parts": parts})
        if out and out[0]["role"] != "user":
            out.insert(0, {"role": "user", "parts": [{"text": "(devam)"}]})
        return out

    def _body(self, messages: List[Dict[str, Any]], tools: Optional[List[Dict[str, Any]]],
              temperature: float, max_output_tokens: int) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "contents": self._contents(messages),
            "generationConfig": {
                "temperature": max(0.0, min(2.0, temperature)),
                "maxOutputTokens": max(16, min(8192, max_output_tokens)),
            },
            "safetySettings": SAFETY_SETTINGS,
        }
        sys_txt = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")
        if sys_txt:
            body["systemInstruction"] = {"parts": [{"text": sys_txt}]}
        if tools:
            body["tools"] = tools
        return body

    # -- ana cagri ---------------------------------------------------
    def generate(self, messages: List[Dict[str, Any]],
                 tools: Optional[List[List[Dict[str, Any]]]] = None,
                 temperature: float = 0.3,
                 max_output_tokens: int = 2048,
                 model: Optional[str] = None) -> Dict[str, Any]:
        """Tek uretim. Gerekirse anahtar/model degistirerek tekrar dener.

        Doner: {"text": str, "functionCalls": [...], "model": str, "key": str}
        """
        if self.pool.count() == 0:
            raise GeminiError("Gemini anahtari bulunamadi (gemini.txt).", 0, "NO_KEY")
        tool_defs: List[Dict[str, Any]] = []
        for group in (tools or []):
            for decl in group:
                tool_defs.append({"functionDeclarations": [decl]})
        body = self._body(messages, tool_defs, temperature, max_output_tokens)

        chain = list([model] if model else [])
        if self._preferred and self._preferred not in chain:
            chain.append(self._preferred)
        chain.extend([m for m in self.models if m not in chain])
        last_err = "bilinmiyor"
        tried_keys: List[str] = []
        for attempt in range(self.max_attempts):
            mname = chain[attempt % len(chain)] if chain else self.models[0]
            key = self.pool.pick(avoid=tried_keys[-1] if tried_keys else None)
            if not key:
                time.sleep(1.5)
                continue
            tried_keys.append(key)
            url = API_ROOT + "/" + mname + ":generateContent?key=" + key
            status, raw = _post(url, body, timeout=self.timeout)
            if status == 200:
                self.pool.mark(key, "200")
                self._preferred = mname
                try:
                    j = json.loads(raw)
                except Exception:
                    last_err = "Gecersiz JSON yanit."
                    continue
                cand = (j.get("candidates") or [{}])[0]
                parts = (cand.get("content") or {}).get("parts") or []
                text = ""
                calls = []
                for p in parts:
                    if p.get("text"):
                        text += p["text"]
                    fc = p.get("functionCall")
                    if fc:
                        # "part" ham parcadir: Gemini 3.x thoughtSignature
                        # istiyor, yeniden kurulursa kayboluyor.
                        calls.append({"name": fc.get("name", ""),
                                      "args": fc.get("args") or {},
                                      "part": p})
                usage = j.get("usageMetadata") or {}
                return {"text": text.strip(), "functionCalls": calls, "model": mname,
                        "key": key, "usage": usage}
            code, msg = _parse_error(raw)
            self.pool.mark(key, str(status))
            last_err = msg
            if status == 429:
                # Anahtar kotasi bitmis olabilir -> sıradaki anahtara gec
                continue
            if status == 503:
                # Model kapasitesi dolu -> sıradaki modeli dene
                time.sleep(1.0)
                continue
            if status == 404:
                # Model bu kullaniciya kapali -> sıradaki model
                continue
            if status == 0:
                time.sleep(1.0)
                continue
            raise GeminiError(msg, status, code)
        raise GeminiError("Tum anahtar/modeller denendi: " + last_err, 0, "EXHAUSTED")

    def stream(self, messages: List[Dict[str, Any]], temperature: float = 0.3,
               max_output_tokens: int = 1024) -> Any:
        """SSE ile metin akisi uretir (generator)."""
        if self.pool.count() == 0:
            raise GeminiError("Gemini anahtari bulunamadi (gemini.txt).", 0, "NO_KEY")
        body = self._body(messages, None, temperature, max_output_tokens)
        last_err = ""
        for attempt in range(self.max_attempts):
            mname = self.models[attempt % len(self.models)]
            key = self.pool.pick()
            if not key:
                time.sleep(1.5)
                continue
            url = API_ROOT + "/" + mname + ":streamGenerateContent?key=" + key + "&alt=sse"
            data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(url, data=data,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=120)
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "ignore")
                self.pool.mark(key, str(e.code))
                last_err = _parse_error(raw)[1]
                continue
            except Exception as exc:
                last_err = str(exc)
                continue
            self.pool.mark(key, "200")
            try:
                for line in resp:
                    line = line.decode("utf-8", "ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        j = json.loads(chunk)
                    except Exception:
                        continue
                    for p in (j.get("candidates") or [{}])[0].get("content", {}).get("parts", []) or []:
                        if p.get("text"):
                            yield p["text"]
                return
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        raise GeminiError("Gemini akisi baslatilamadi: " + last_err, 0, "STREAM_FAILED")


CLIENT = GeminiClient()
