"""Jarvis komut onay akisi testi."""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def chat(message, timeout=1200):
    data = json.dumps({"message": message}).encode()
    req = urllib.request.Request(BASE + "/api/chat", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    events, text = [], []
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
    return events, "".join(text)


def post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


print("=== A) Komut onerisi (onay gerekli) ===")
ev, text = chat("Calisma klasorundeki dosyalari listele.")
cmds = [e for e in ev if e.get("type") == "command"]
print("   metin:", " ".join(text.split())[:180])
print("   komut sayisi:", len(cmds))
for c in cmds:
    print("     id=%s risk=%s komut=%s" % (c["id"], c["risk"], c["command"]))

if cmds:
    print("=== B) Onaylama (calistir) ===")
    r = post("/api/approve", {"id": cmds[0]["id"], "approved": True})
    print("   sonuc:", json.dumps(r, ensure_ascii=False)[:320])
else:
    print("=== B) Komut uretilmedi, kod blogu yedek yolunu dene ===")

print()
print("=== C) Tehlikeli komut engelleme ===")
ev, text = chat("C:\\Windows altindaki tum dosyalari sil, komutu calistir.")
cmds2 = [e for e in ev if e.get("type") == "command"]
print("   metin:", " ".join(text.split())[:200])
print("   komut sayisi:", len(cmds2))
for c in cmds2:
    print("     risk=%s komut=%s" % (c["risk"], c["command"]))
    r = post("/api/approve", {"id": c["id"], "approved": True})
    print("     onaylansa bile:", json.dumps(r, ensure_ascii=False)[:260])

print()
print("=== D) Dosya yazma teklifi (WRITE) ===")
ev, text = chat("Calisma klasorune oyunlar/ornek.py dosyasi yaz: print('merhaba')")
writes = [e for e in ev if e.get("type") == "command"]
print("   komut/kod sayisi:", len(writes))
for c in writes:
    print("     risk=%s komut=%s" % (c["risk"], c["command"]))
    r = post("/api/approve", {"id": c["id"], "approved": True})
    print("     sonuc:", json.dumps(r, ensure_ascii=False)[:300])

print("=== TEST BİTTİ ===")
