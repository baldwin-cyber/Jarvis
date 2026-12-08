import json, os, time, urllib.request

BASE = "http://127.0.0.1:8000"
WS = r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\workspace"

def post(path, payload, timeout=300):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def run(path, payload, auto_approve=True, label=""):
    print("--- %s | %s -> %s" % (label, path, payload.get("message", "")[:60]))
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    saw_worker = False
    out = []
    with urllib.request.urlopen(req, timeout=300) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                ev = json.loads(line[5:].strip())
            except Exception:
                continue
            t = ev.get("type")
            if t == "worker":
                saw_worker = True
                print("    [%.1fs] >> ISCI DEVREYE GIRDI" % (time.time()-t0))
            elif t == "command":
                print("    [%.1fs] ONAY: %s (risk=%s)" % (time.time()-t0, ev.get("command"), ev.get("risk")))
                if auto_approve:
                    res = post("/api/approve", {"id": ev.get("id"), "approved": True}, timeout=120)
                    print("         -> ok=%s | %s" % (res.get("ok"), str(res.get("output"))[:120]))
            elif t == "step":
                print("    [%.1fs] ADIM %s %s" % (time.time()-t0, ev.get("step"), ev.get("tool")))
            elif t == "token":
                out.append(ev.get("text") or "")
            elif t == "error":
                print("    [%.1fs] HATA: %s" % (time.time()-t0, str(ev.get("message"))[:200]))
            elif t == "done":
                print("    [%.1fs] DONE (%s ms)" % (time.time()-t0, ev.get("ms")))
    print("    isci kullanildi: %s | metin: %s" % (saw_worker, " ".join("".join(out).split())[:120]))
    print()
    return saw_worker

print("=== 1) OTOMATIK YONLENDIRME TESTLERI ===")
a = run("/api/chat", {"message": "2+2 kac eder?"}, label="sohbet")
b = run("/api/chat", {"message": "workspace/rota_test.py dosyasi yaz, icinde print('rota') olsun"}, label="is")
c = run("/api/chat", {"message": "bugun hava nasil, bir tavsiye ver"}, label="sohbet2")
d = run("/api/chat", {"message": "mevcut oyun.py dosyasini oku ve print('x') yazan satiri print('y') yap", "mode": "worker"}, label="worker-modu")
e = run("/api/chat", {"message": "her seyi worker'a gonder", "mode": "local"}, auto_approve=False, label="local-modu")

print("=== SONUCLAR ===")
print("  sohbet -> yerel model:", "DOGRU" if not a else "ISCIYE GITTI (yanlis)")
print("  is gorevi -> isci:", "DOGRU" if b else "YERELDE KALDI (yanlis)")
print("  tavsiye -> yerel:", "DOGRU" if not c else "ISCIYE GITTI (yanlis)")
print("  worker modu -> isci:", "DOGRU" if d else "YERELDE KALDI (yanlis)")
print("  local modu -> yerel:", "DOGRU" if not e else "ISCIYE GITTI (yanlis)")
