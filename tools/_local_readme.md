# JARVIS - Yerel Yapay Zeka Sistemi

Kurulum: 30.11.2026 | Olusturan: MiniMax Code (MCode)
Konum: C:\Users\WantaBlack\Desktop\Jarvis

---

## 1. Durum

| Bilesen | Durum |
|---|---|
| Model | gemma-3-4b-it-Q4_K_M.gguf (2,37 GB, HuggingFace) |
| Yedek model | gemma-3-4b-it-Q5_K_M.gguf (2,70 GB, diskte hazir) |
| Motor | llama.cpp b12856 (CPU, AVX) |
| LLM API | http://127.0.0.1:8080 (OpenAI uyumlu) |
| Uygulama API | http://127.0.0.1:8000 (FastAPI + SSE) |
| Masaustu uygulama | \Desktop\Jarvis.lnk -> Jarvis.exe (ikonlu) |
| Baglam | 16K (16384 token) |
| Arayuz | 3B cekirdek (three.js + GLSL), WebGL yoksa Canvas2D yedegi |
| Hafiza | SQLite (WAL + FTS5 arama) |

---

## 2. Tek tikla calistirma

Masaustundeki **Jarvis** simgesine cift tikla. Sirasiyla:
1. llama-server.exe ayaga kalkar (model otomatik secilir)
2. FastAPI sunucusu 8000 portunda acilir
3. Yerel pencere acilir (pywebview). WebView2 yoksa varsayilan tarayiciya duser.

Elle:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\start-llm.ps1 -Model "gemma-3-4b-it-Q4_K_M.gguf" -Ctx 16384
python -m uvicorn server:app --host 127.0.0.1 --port 8000 --app-dir app
```

---

## 3. Guvenlik modeli

- Sistem komutu **asla otomatik calistirilmaz**; once onay kutusu cikar.
- **blocked** komutlar onaylansa bile calismaz.
- Windows sistem yollari (C:\Windows, Program Files, System32, kayit defteri) korumali.
- Silme komutlari kalici olarak engelli (13/13 test gecti).
- Dosya yazma yalnizca `workspace\` icinde.
- Komutlar calisma klasorunde (sandbox) calisir, yonetici yetkisi yok.

---

## 4. Dosya kontrol paneli

Ust bardaki klasor simgesi: hizli erisim (Masaustu, Belgeler, Indirilenler,
Resimler, Muzik, Videolar, Jarvis klasoru, Calisma klasoru), klasor gezme,
dosya onizleme, varsayilan programda acma. **Salt okunur** - silme/yazma yok,
sistem klasorleri engelli.

---

## 5. Performans (Intel i5-2520M, 2 cekirdek / 4 is parcacigi, 12 GB RAM)

| Olcut | Deger |
|---|---|
| Uretim hizi | ~2,1-2,9 tok/sn |
| Prompt hizi | ~4,7-5,5 tok/sn |
| Ilk mesaj | 1-3 dk (sistem promptu degerlendirilir) |
| Sonraki mesajlar | hizli (KV onbellegi devrede) |

Ilk mesaji hizlandirmak icin sunucu acilirken sistem promptu bir kez
isitilir (KV onbellegi). Model uretimi sirasinda arayuzun tepki vermesi
yavaslayabilir - bu normaldir.

---

## 6. Testler

```powershell
python tools\test-core.py      # guvenlik kurallari
python tools\test-parser.py    # komut etiketi ayristirma (9/9)
python tools\test-api.py       # API uc noktalari
python tools\test-command.py   # uctan uca komut -> onay -> calistirma
```

---

## 7. Kaynak kod ve GitHub

- Kaynak: C:\Users\WantaBlack\Desktop\Jarvis-Kaynak
- GitHub: https://github.com/baldwin-cyber/Jarvis (herkese acik)
- Modeller ve runtime binary'leri .gitignore ile disarida birakildi.
- Yayin: `tools\publish-github-3.ps1`

---

## 8. Sistem temizligi (30.11.2026)

- **Guc plani**: Yuksek Performans -> Dengeli (Balanced)
- **Penguage** / **M2Chill** arka plan servisleri devre disi
- **SSD-Kurulum** gorevi nötrlestirildi (acilisda disk bicimlendirmesin)
- **Onbellek**: standby list bosaltildi, ~8071 gecici dosya silindi
- **Startup**: Edge AutoLaunch + OneDrive kapatildi | **GameDVR** kapatildi
- Tum arka plan uygulamalari (AlestaMT2 dahil) kapatildi -> bos RAM 3,0 -> 5,5 GB

Yonetici gerektirenler (Intel DSA, Energy Server, GameLoop, sayfa dosyasi, ~650 MB):
`tools\run-admin-cleanup.cmd` -> cift tikla, UAC'a evet de.
Geri alma: `tools\restore-settings.ps1`
