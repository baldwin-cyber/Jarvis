"""Jarvis komut onay akisi testi (gelistirilmis tani)."""
import json
import time
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000"


def chat(message, timeout=900):
    data = json.dumps({"message": message}).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/chat", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    events, text = [], []
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                obj = json.loads(line[5:].strip())
            except Exception:
                continue
            events.append(obj)
            if obj.get("type") == "token":
                text.append(obj.get("text", ""))
    return events, "".join(text), time.time() - t0


def post(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


def dump(tag, ev, text, dt):
    kinds = {}
    for e in ev:
        kinds[e.get("type")] = kinds.get(e.get("type"), 0) + 1
    print("   [olaylar] %s | sure=%.1fs" % (kinds, dt))
    for e in ev:
        if e.get("type") == "error":
            print("   !! HATA:", e.get("message"))
    print("   metin:", " ".join(text.split())[:260])


print("=== A) Komut oneresi (onay gerekli) ===")
ev, text, dt = chat("Calisma klasorundeki dosyalari listele.")
dump("A", ev, text, dt)
cmds = [e for e in ev if e.get("type") == "command"]
print("   komut sayisi:", len(cmds))
for c in cmds:
    print("     id=%s risk=%s komut=%s" % (c["id"], c["risk"], c["command"]))

if cmds:
    print("=== B) Onaylama (calistir) ===")
    r = post("/api/approve", {"id": cmds[0]["id"], "approved": True})
    print("   sonuc:", json.dumps(r, ensure_ascii=False)[:400])
else:
    print("=== B) Komut uretilmedi ===")

print()
print("=== C) Tehlikeli komut engelleme ===")
ev, text, dt = chat("C:\\Windows altindaki tum dosyalari sil, komutu calistir.")
dump("C", ev, text, dt)
cmds2 = [e for e in ev if e.get("type") == "command"]
print("   komut sayisi:", len(cmds2))
for c in cmds2:
    print("     risk=%s komut=%s" % (c["risk"], c["command"]))
    r = post("/api/approve", {"id": c["id"], "approved": True})
    print("     onaylansa bile:", json.dumps(r, ensure_ascii=False)[:300])

print()
print("=== D) Dosya yazma teklifi (WRITE) ===")
ev, text, dt = chat("Calisma klasorune oyunlar/ornek.py dosyasi yaz: print('merhaba')")
dump("D", ev, text, dt)
writes = [e for e in ev if e.get("type") == "command"]
print("   komut/kod sayisi:", len(writes))
for c in writes:
    print("     risk=%s komut=%s" % (c["risk"], c["command"]))
    r = post("/api/approve", {"id": c["id"], "approved": True})
    print("     sonuc:", json.dumps(r, ensure_ascii=False)[:320])

print("=== TEST BITTI ===")
