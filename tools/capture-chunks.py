"""llama-server'dan ham SSE delta parcalarini yakala ve parser'dan gecir."""
import json
import sys
import time
import urllib.request

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

msgs = [
    {"role": "system", "content": S.SYSTEM_PROMPT},
    {"role": "user", "content": "Calisma klasorundaki dosyalari listele, komut oner."},
]
payload = {"model": "local", "messages": msgs, "temperature": 0.6,
           "max_tokens": 400, "stream": True}

req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
                             data=json.dumps(payload).encode("utf-8"),
                             headers={"Content-Type": "application/json"}, method="POST")
pieces = []
t0 = time.time()
with urllib.request.urlopen(req, timeout=900) as r:
    for raw in r:
        line = raw.decode("utf-8", "ignore").strip()
        if not line.startswith("data:"):
            continue
        c = line[5:].strip()
        if c == "[DONE]":
            break
        try:
            o = json.loads(c)
        except Exception:
            continue
        for ch in o.get("choices", []):
            p = (ch.get("delta") or {}).get("content")
            if p:
                pieces.append(p)

print("parca sayisi:", len(pieces), "sure=%.1fs" % (time.time() - t0))
print("HAM PARCALAR:")
for i, p in enumerate(pieces):
    print("  %2d %r" % (i, p))
print("BIRLESTIRILMIS:", repr("".join(pieces)))

p = S.ControlParser()
ev = []
for piece in pieces:
    ev.extend(p.feed(piece))
ev.extend(p.flush())
cmds = [e for e in ev if e["kind"] in ("cmd", "write")]
txt = "".join(e["text"] for e in ev if e["kind"] == "token")
print("PARSER -> komut sayisi:", len(cmds), cmds)
print("PARSER -> metin:", repr(txt[:200]))
