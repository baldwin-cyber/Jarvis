import json, urllib.request

SYS = """Sen JARVIS'sin: Turkce, kisa yazilim asistani.
Once 1 cumle aciklama yaz, sonra gerekiyorsa etiket kullan.
Komut: <CMD reason="aciklama">komut</CMD>
Dosya: <WRITE path="games/a.py">kod</WRITE>
Sadece proje klasorune yaz, sistem klasorlerine dokunma, silme komutu kullanma.
ORNEK: "dosyalari listele" -> <CMD reason="listele">dir</CMD>"""

def ntok(t):
    req = urllib.request.Request("http://127.0.0.1:8080/tokenize",
        data=json.dumps({"content": t}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    return len(r["tokens"])

print("SYSTEM_PROMPT :", ntok(SYS), "token /", len(SYS), "karakter")

ctx = "Onceki oturumun ozeti:\n" + ("ozet " * 50) + "\n\nGecmisten ilgili notlar:\n- [01.12 00:12] " + ("not " * 40) + "\n- [01.12 00:13] " + ("not " * 40)
print("CTX blogu     :", ntok(ctx), "token /", len(ctx), "karakter")
print("GECMIS 2 mesaj:", ntok("Kullanici: onceki soru\nJarvis: onceki cevap"), "token")
print("SORU          :", ntok("Calisma klasorundeki dosyalari listele, komut oner."), "token")
