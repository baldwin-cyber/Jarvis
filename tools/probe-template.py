"""Sistem promptundaki hangi parca sablonu bozuyor? Adim adim."""
import asyncio
import json
import sys

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import httpx
from llm import sanitize_messages, sanitize_content
from server import SYSTEM_PROMPT


async def post(msgs, label):
    async with httpx.AsyncClient(timeout=90) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions",
                         json={"model": "local", "messages": msgs,
                               "max_tokens": 8, "stream": False})
        body = r.text[:200].replace("\n", " ")
        print(f"{label:38} -> HTTP {r.status_code}  {body[:150]}")


async def main():
    await post([{"role": "user", "content": "merhaba"}], "1) sadece user")
    await post([{"role": "system", "content": "Sen yazilim asistani'sin."},
                {"role": "user", "content": "merhaba"}], "2) basit sistem")
    await post([{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "merhaba"}], "3) TAM sistem promptu (etiketli)")
    await post([{"role": "system", "content": sanitize_content(SYSTEM_PROMPT)},
                {"role": "user", "content": "merhaba"}], "4) sistem (sanitize edilmis)")

    # sistem promptunu parcala
    parcalar = SYSTEM_PROMPT.split("\n")
    for i, line in enumerate(parcalar):
        if "<" in line or ">" in line:
            await post([{"role": "system", "content": line},
                        {"role": "user", "content": "merhaba"}],
                       f"5.{i}) satir {i}: {line[:34]}")


asyncio.run(main())
