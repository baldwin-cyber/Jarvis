import json, os, sys, time, urllib.request

BASE = "http://127.0.0.1:8000"
WS = r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\workspace"

def post(path, payload, timeout=300):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def events(path, payload, timeout=300):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                yield json.loads(line[5:].strip())
            except Exception:
                pass

TASK = sys.argv[1] if len(sys.argv) > 1 else "isci_testi.py dosyasi olustur, icinde print('isci calisiyor') olsun"
AUTO_APPROVE = "--no-approve" not in sys.argv

print("GOREV:", TASK)
t0 = time.time()
steps = []
for ev in events("/api/worker", {"message": TASK}):
    t = ev.get("type")
    if t == "command":
        print("  [%.1fs] ONAY ISTEMESI: %s (risk=%s)" % (time.time()-t0, ev.get("command"), ev.get("risk")))
        if AUTO_APPROVE:
            res = post("/api/approve", {"id": ev.get("id"), "approved": True}, timeout=120)
            print("           onay sonucu: ok=%s | %s" % (res.get("ok"), str(res.get("output"))[:150]))
    elif t == "step":
        print("  [%.1fs] ADIM %s %s" % (time.time()-t0, ev.get("step"), ev.get("tool")))
    elif t == "step_result":
        print("  [%.1fs]   sonuc ok=%s | %s" % (time.time()-t0, ev.get("ok"), str(ev.get("text"))[:160]))
    elif t == "token":
        print("  [%.1fs] METIN: %s" % (time.time()-t0, str(ev.get("text"))[:200]))
    elif t == "error":
        print("  [%.1fs] HATA: %s" % (time.time()-t0, ev.get("message")))
    elif t == "done":
        print("  [%.1fs] DONE tokens=%s ms=%s" % (time.time()-t0, ev.get("tokens"), ev.get("ms")))

print()
print("=== WORKSPACE ===")
for root, dirs, files in os.walk(WS):
    for f in files:
        p = os.path.join(root, f)
        print("  " + p.replace(WS, "") + "  (" + str(os.path.getsize(p)) + " B)")
