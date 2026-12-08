"""400 hatasini izole et: sunucunun gonderdigi payload'i birebir kurup gonder."""
import asyncio
import json
import sys

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")

import httpx


async def main():
    # 1) minimal payload
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions",
                         json={"model": "local",
                               "messages": [{"role": "user", "content": "merhaba"}],
                               "max_tokens": 8, "stream": True})
        print("1) minimal      ->", r.status_code, r.text[:120])

    # 2) sistem mesaji olan payload
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions",
                         json={"model": "local",
                               "messages": [{"role": "system", "content": "sen jarvis'sin"},
                                            {"role": "user", "content": "merhaba"}],
                               "max_tokens": 8, "stream": True})
        print("2) sistem mesaji->", r.status_code, r.text[:120])

    # 3) gercek bellek icerigi ile (mojibake dahil)
    from memory import Memory
    mem = Memory()
    rows = mem.recent_messages(limit=80)
    msgs = [{"role": m["role"], "content": m["content"]} for m in rows]
    print("   bellegi olan mesaj sayisi:", len(msgs))
    payload = {"model": "local", "messages": msgs, "max_tokens": 8, "stream": True}
    body = json.dumps(payload, ensure_ascii=False)
    print("   govde uzunlugu:", len(body))
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions", json=payload)
        print("3) bellekli      ->", r.status_code, r.text[:200])
    # 4) ayni govdeyi ham metin olarak gonder
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("http://127.0.0.1:8080/v1/chat/completions",
                         content=body.encode("utf-8"),
                         headers={"Content-Type": "application/json"})
        print("4) ham govde     ->", r.status_code, r.text[:200])


asyncio.run(main())
