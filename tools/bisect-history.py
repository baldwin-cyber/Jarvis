"""Bellekteki hangi mesaj llama.cpp sozdizim bozucusunu tetikliyor?"""
import asyncio
import json
import sys

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import httpx
from memory import Memory


async def dene(msgs):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions",
                         json={"model": "local", "messages": msgs, "max_tokens": 4, "stream": False})
        return r.status_code, r.text


async def main():
    mem = Memory()
    rows = mem.recent_messages(limit=80)
    msgs = [{"role": m["role"], "content": m["content"]} for m in rows]
    code, text = await dene(msgs)
    print("Tum mesajlar ->", code)

    # her mesaji tek tek test et
    for i, m in enumerate(msgs):
        c1, t1 = await dene([m])
        if c1 != 200:
            print(f"  SUMSUZ BOZAN mesaj #{i} rol={m['role']}")
            print("   ilk 200 karakter:", repr(m["content"][:200]))
            print("   hata:", t1[:160])
    print("--- bitti ---")


asyncio.run(main())
