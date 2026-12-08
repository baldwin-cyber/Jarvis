"""Ham model ciktisini ve parser davranisini incele."""
import json
import sys
import urllib.request

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

# 1) Canli gecmisten son assistant mesajini al (HAM metin)
try:
    with urllib.request.urlopen("http://127.0.0.1:8000/api/history?limit=6", timeout=60) as r:
        d = json.loads(r.read().decode("utf-8"))
    print("=== HAM assistant mesajlari ===")
    for m in d.get("items", []):
        if m.get("role") == "assistant":
            print(repr(m.get("content"))[:700])
            print("---")
except Exception as e:
    print("history okunamadi:", e)

# 2) Parser davranisi (tam etiket, tek parca)
print("=== PARSER TESTI ===")
for s in [
    '<CMD reason="Calisma klasorundaki dosyalari listeliyor">dir</CMD>',
    '<CMD reason="x">dir</CMD>',
]:
    print("girdi:", repr(s))
    print("  CMD_RE eslesme:", bool(S.CMD_RE.search(s)))
    p = S.ControlParser()
    ev = p.feed(s) + p.flush()
    print("  olaylar:", [(e["kind"], e.get("command") or e.get("text", "")[:50]) for e in ev])
