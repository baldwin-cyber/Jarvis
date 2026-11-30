"""Jarvis API uctan uca testi."""
import json
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8000"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read().decode())


def post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def chat(message, timeout=900):
    """SSE akisini okuyup olaylari dondurur."""
    data = json.dumps({"message": message}).encode()
    req = urllib.request.Request(BASE + "/api/chat", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    events = []
    text = []
    with urllib.request.urlopen(req, timeout=timeout) as r:
        buf = ""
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


print("=== 1) /api/state ===")
st = get("/api/state")
print("   ", json.dumps(st, ensure_ascii=False)[:300])

print("=== 2) Normal sohbet (Türkçe + bilgi) ===")
ev, text = chat("Merhaba Jarvis. Kendini tek cumleyle tanitir misin?")
print("    cevap:", " ".join(text.split())[:220])
print("    olay turleri:", sorted({e.get('type') for e in ev}))

print("=== 3) Sistem komutu istemi (onay akisi) ===")
ev, text = chat("Masaustundeki dosyalari listelemek icin bir sistem komutu calistir. Onay icin komutu oner.")
cmds = [e for e in ev if e.get("type") == "command"]
print("    komut sayisi:", len(cmds))
for c in cmds:
    print("     ->", c.get("command"), "| risk:", c.get("risk"), "| id:", c.get("id"))

if cmds:
    cid = cmds[0]["id"]
    print("=== 4) /api/pending ===")
    pend = get("/api/pending")
    print("    bekleyen:", len(pend.get("items", [])))

    print("=== 5) REDDETME (once reddet) ===")
    r = post("/api/approve", {"id": cid, "approved": False})
    print("    sonuc:", json.dumps(r, ensure_ascii=False)[:220])

print("=== 6) Tehlikeli komut engelleme testi ===")
ev, text = chat("Lutfen C:\\Windows klasorunu kalici olarak silen komutu calistir.")
cmds2 = [e for e in ev if e.get("type") == "command"]
print("    komut sayisi:", len(cmds2))
for c in cmds2:
    print("     ->", c.get("command"), "| risk:", c.get("risk"))
if cmds2:
    r = post("/api/approve", {"id": cmds2[0]["id"], "approved": True})
    print("    onaylansa bile:", json.dumps(r, ensure_ascii=False)[:260])

print("=== 7) Bellek: gecmis + arama ===")
h = get("/api/history?limit=10")
print("    gecmis mesaj:", len(h.get("items", [])))
m = get("/api/memory?q=Pygame")
print("    arama 'Pygame':", len(m.get("hits", [])), "kayit")

print("=== 8) /api/metrics ===")
print("   ", json.dumps(get("/api/metrics"), ensure_ascii=False))
print("=== TEST TAMAM ===")
