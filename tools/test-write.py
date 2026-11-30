import json, time, urllib.request
BASE = "http://127.0.0.1:8000"

def chat(msg, timeout=300):
    data = json.dumps({"message": msg}).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/chat", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time(); evs = []
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                o = json.loads(line[5:].strip())
            except Exception:
                continue
            evs.append(o)
            if o.get("type") == "done":
                break
    return time.time() - t0, evs

for q in ["workspace klasorune selam.py dosyasi yaz, icine print('merhaba') yaz",
          "Hangi modeller diskte var? komut oner."]:
    dt, evs = chat(q)
    print("SORU:", q)
    print("  sure=%.1fs  komut=%d  yazma=%d  hata=%d" % (
        dt,
        len([e for e in evs if e.get("type") == "command"]),
        len([e for e in evs if e.get("type") == "write"]),
        len([e for e in evs if e.get("type") == "error"])))
    for e in evs:
        if e.get("type") in ("command", "write"):
            print("   ->", {k: v for k, v in e.items() if k in ("kind","risk","command","path","reason")})
        if e.get("type") == "error":
            print("   HATA:", str(e.get("message"))[:200])
    txt = " ".join("".join(e.get("text","") for e in evs if e.get("type")=="token").split())
    print("   metin:", txt[:260])
