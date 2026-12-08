"""Gecerli mesaj dizisini uret ve llama-server'a gonder (hata tam metni)."""
import json
import sys
import urllib.request

sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

msgs = S.prepare_messages("2+2 kac eder?")
print("=== GONDERILEN MESAJLAR ===")
for i, m in enumerate(msgs):
    print("%2d %-9s %r" % (i, m["role"], m["content"][:110]))

payload = {"model": "local", "messages": msgs, "temperature": 0.6,
           "max_tokens": 16, "stream": False}
req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
                             data=json.dumps(payload).encode("utf-8"),
                             headers={"Content-Type": "application/json"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        print("STATUS 200")
        print(r.read().decode("utf-8")[:300])
except urllib.error.HTTPError as e:
    print("HTTP", e.code)
    print(e.read().decode("utf-8")[:2000])
