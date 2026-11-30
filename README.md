# JARVIS - Yerel Yapay Zeka Asistani

Tamamen **yerel** calisan, oyun gelistirmeye odakli Turkce yazilim asistani.
Internet'e cikmaz, API anahtari istemez, veritabani kendi makinende kalir.

![Jarvis](assets/jarvis-icon-256.png)

---

## Ozellikler

| Ozellik | Detay |
|---|---|
| **3B cekirdek** | three.js + ozel GLSL shader (simplex fbm, fresnel, iridescent). Dinleme / konusma / dusunme modlarinda **farkli renkler**. WebGL yoksa otomatik **Canvas2D yedegi**. |
| **Guvenlik onayi** | Sistem komutu **asla otomatik calistirilmaz**. Her komut once sana sunulur, onayin gelmeden hicbir sey calismaz. |
| **Windows korumasi** | `C:\Windows`, Program Files, System32, kayit defteri ve silme komutlari kalici olarak engellidir. Onaylansa bile calistirilmaz. |
| **Dosya kontrol paneli** | Arayuzden klasor gezme, dosya onizleme, varsayilan programda acma (salt okunur). |
| **SQLite hafiza** | Tum konusmalar FTS5 ile aranabilir; 16K baglam penceresi, eski mesajlar ozetlenerek karsilastirilir. |
| **Sesli kullanim** | Mikrofon (Web Speech API) + cevaplari sesli okuma, Turkce ses secimi. |
| **Masaustu .exe** | Tek tikla acilan yerel pencere (pywebview), gerekirse tarayiciya duser. |

---

## Gereksinimler

- Windows 10/11, Python 3.10+
- ~3 GB bos disk (model), ~4 GB RAM (onerilir)
- **GPU gerekmez** - saf CPU calisir (llama.cpp)

```powershell
pip install fastapi uvicorn httpx pydantic pywebview pyinstaller
```

---

## Kurulum

### 1) Motor ve model indir

```powershell
# llama.cpp CPU surumu (runtime klasorune ac)
# https://github.com/ggml-org/llama.cpp/releases  -> llama-*-bin-win-cpu-x64.zip

# Model (varsayilan: Gemma 3 4B it, Q4_K_M, ~2.37 GB)
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -Repo ggml-org/gemma-3-4b-it-GGUF -File gemma-3-4b-it-Q4_K_M.gguf
```

> **Not:** "Gemma 2 4B" diye bir model **yoktur** - Google Gemma 2'de sadece
> 2B / 9B / 27B yayinladi. 4B sinifinda gercek ve daha yeni model
> **Gemma 3 4B it**'tir. Q5_K_M daha iyi kalite verir ama ~%28 yavas.

### 2) Calistir

```bat
:: tek tik: LLM motoru + API + arayuz
run-jarvis.cmd

:: sonra tarayicida ac
:: http://127.0.0.1:8000
```

Elle calistirmak istersen:

```powershell
# 1) LLM motoru
powershell -NoProfile -ExecutionPolicy Bypass -File tools\start-llm.ps1 -Model "gemma-3-4b-it-Q4_K_M.gguf" -Ctx 16384

# 2) API + arayuz
python -m uvicorn server:app --host 127.0.0.1 --port 8000 --app-dir app
```

---

## Masaustu .exe uretimi

```powershell
python -m PyInstaller --noconfirm --clean --distpath . --workpath build Jarvis.spec
```

Cikti: `Jarvis.exe` (ikon gomulu). Model ve runtime ayni klasorde
kalmali; exe yanindaki `app/` klasorunu **silme**.

---

## Guvenlik modeli

```
1. Model komut onerir        -> <CMD reason="...">komut</CMD>
2. Sunucu risk siniflandirir -> safe | warn | blocked
3. Arayuz onay kutusu gosterir
4. Sadece SEN onaylarsan      -> komut calisir (sandbox: calisma klasoru)
5. blocked olan komut         -> onaylansa bile CALISMAZ
```

- Dosya yazma yalnizca `workspace/` icinde yapilabilir.
- Sistem komutlari calisma klasorunde (sandbox) calisir.
- Tum komut gecmisi `app/data/jarvis.db` icinde kayitlidir (`/api/command-log`).

---

## API

| Metot | Yol | Aciklama |
|---|---|---|
| POST | `/api/chat` | SSE akis (token + komut/onay olaylari) |
| POST | `/api/approve` | Komut/dosya onayi |
| GET | `/api/pending` | Bekleyen onaylar |
| GET | `/api/history` | Konusma gecmisi |
| GET | `/api/memory?q=` | FTS5 ile hafiza arama |
| GET | `/api/state` | Model, baglam, durum |
| GET | `/api/metrics` | Anlik TPS / surec |
| GET | `/api/fs/roots` | Dosya paneli hizli erisim |
| GET | `/api/fs/list?path=` | Klasor listesi (salt okunur) |
| GET | `/api/fs/read?path=` | Dosya onizleme |
| POST | `/api/fs/open` | Varsayilan programda ac |

LLM motoru ayrica OpenAI uyumlu API sunar: `http://127.0.0.1:8080/v1/chat/completions`.

---

## Klasor yapisi

```
Jarvis/
  app/
    server.py      FastAPI + SSE + komut ayristirma
    llm.py         llama-server istemcisi, rol normalizasyonu
    memory.py      SQLite (WAL + FTS5)
    safety.py      risk siniflandirma, yol korumasi, sandbox
    static/        arayuz (index.html, app.js, orb.js, orb2d.js, styles.css)
  assets/          logo + ikon
  config/          config.json
  models/          *.gguf  (git'e girmez)
  runtime/         llama.cpp binary (git'e girmez)
  scripts/         start/stop, sohbet, model indirme
  tools/           testler, optimizasyon, GitHub yayini
  workspace/       Jarvis'in yazabildigi tek yer
  desktop_main.py  .exe giris noktasi
  Jarvis.spec      PyInstaller ayarlari
```

---

## Testler

```powershell
python tools\test-core.py      # guvenlik kurallari (silme/kayit/registry engelleri)
python tools\test-parser.py    # komut etiketi ayristirma birim testi
python tools\test-api.py       # API uc noktalari
python tools\test-command.py   # uctan uca komut -> onay -> calistirma
```

---

## Lisans / Tesekkur

- Model: [Gemma 3 4B it](https://huggingface.co/ggml-org/gemma-3-4b-it-GGUF) (Google Gemma lisansi)
- Motor: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT)
- 3B: [three.js](https://threejs.org/) (MIT) - `app/static/vendor` icinde gomulu, CDN yok
