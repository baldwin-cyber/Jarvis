import json, sys, urllib.request
sys.path.insert(0, r"C:\Users\WantaBlack\Desktop\Jarvis\app")
import server as S

SYS = S.SYSTEM_PROMPT
print("=== SYSTEM_PROMPT (", len(SYS), "karakter ) ===")
print(SYS)
print("=== HAM CIKTI ===")

def raw(user, temp=0.6):
    body = {
        "model": "qwen",
        "messages": [{"role": "system", "content": SYS},
                     {"role": "user", "content": user}],
        "temperature": temp,
        "max_tokens": 200,
    }
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
    return r["choices"][0]["message"]["content"]

for q in ["workspace klasorune selam.py dosyasi yaz, icine print('merhaba') yaz",
          "Masaustundeki dosyalari listele"]:
    print("-" * 60)
    print("SORU:", q)
    print("CIKTI:", repr(raw(q)))
