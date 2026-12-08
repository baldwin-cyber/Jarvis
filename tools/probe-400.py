
import json, sys, urllib.request
sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

msgs = S.prepare_messages("Merhaba, tek cumleyle kendini tanit.")
print("=== MESSAGES ===")
for m in msgs:
    print("--", m["role"], ":", repr(m["content"][:300]))
payload = {"model":"local","messages":msgs,"temperature":0.6,"max_tokens":64,"stream":False}
req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    headers={"Content-Type":"application/json"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=300) as r:
        print("STATUS", r.status)
        print(r.read().decode("utf-8")[:600])
except urllib.error.HTTPError as e:
    print("HTTP", e.code)
    print(e.read().decode("utf-8")[:1500])
