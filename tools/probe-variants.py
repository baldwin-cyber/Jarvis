import json, urllib.request

A = """Sen JARVIS'sin: Turkce kisa yazilim asistani.
Once en fazla 2 cumle yaz.
Komut calistirmak icin <CMD reason="aciklama">komut</CMD> biciminde yaz.
Dosya yazmak icin <WRITE path="dosya.py">kod</WRITE> biciminde yaz.
Sadece proje klasorune yaz. Sistem klasorlerine dokunma. Silme yok."""

H = """Sen JARVIS'sin: Turkce kisa yazilim asistani.
Once en fazla 2 cumle yaz. Kod blogu kullanma.
Komut calistirmak icin <CMD reason="aciklama">komut</CMD> biciminde yaz.
Dosya yazmak icin <WRITE path="dosya.py">kod</WRITE> biciminde yaz.
Sadece proje klasorune yaz. Sistem klasorlerine dokunma. Silme yok."""

QS = ["workspace klasorune selam.py dosyasi yaz, icine print('merhaba') yaz",
      "Masaustundeki dosyalari listele",
      "2+2 kac eder?",
      "Selam, neler yapabiliyorsun?"]

def raw(sysp, user, temp=0.6):
    body = {"model": "qwen", "temperature": temp, "max_tokens": 140,
            "messages": [{"role": "system", "content": sysp},
                         {"role": "user", "content": user}]}
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
    return r["choices"][0]["message"]["content"]

for name, sysp in (("A", A), ("H", H)):
    print("######## " + name)
    for q in QS:
        print("   ", repr(raw(sysp, q))[:230])
