"""Jarvis yanit hizi olcumu (ilk token / toplam sure / tok/sn)."""
import json, time, urllib.request

BASE = "http://127.0.0.1:8000"


def timed_chat(message, timeout=900):
    data = json.dumps({"message": message}).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/chat", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    first = None
    n = 0
    evs = []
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
            if o.get("type") == "token":
                n += 1
                if first is None:
                    first = time.time() - t0
            if o.get("type") == "done":
                print("   done: tokens=%s tps=%s ms=%s" % (o.get("tokens"), o.get("tps"), o.get("ms")), flush=True)
    total = time.time() - t0
    txt = "".join(o.get("text", "") for o in evs if o.get("type") == "token")
    cmds = [o for o in evs if o.get("type") == "command"]
    errs = [o for o in evs if o.get("type") == "error"]
    print("   ilk_token=%.1fs  toplam=%.1fs  token_sayisi=%d  hiz=%.2f tok/sn" % (first or -1, total, n, n / max(total, 0.001)), flush=True)
    print("   komut=%d  hata=%d" % (len(cmds), len(errs)), flush=True)
    for e in errs:
        print("   HATA:", str(e.get("message"))[:180], flush=True)
    for c in cmds:
        print("   KOMUT risk=%s cmd=%s" % (c.get("risk"), c.get("command")), flush=True)
    print("   metin:", " ".join(txt.split())[:400], flush=True)
    return evs


print("=== Olcum 1: kisa komut istegi ===", flush=True)
timed_chat("Calisma klasorundeki dosyalari listele, komut oner.")
print("=== Olcum 2: tek ciftlik soru (cache testi) ===", flush=True)
timed_chat("2+2 kac eder?")
print("=== BITTI ===", flush=True)
