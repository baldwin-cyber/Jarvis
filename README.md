# JARVIS - Yerel Yapay Zeka Sistemi

Tarih: 30.11.2026 | Olusturan: MiniMax Code (MCode)
Konum: C:\Users\WantaBlack\Desktop\Jarvis

---

## 1. Durum: HAZIR

| Bilesen | Durum |
|---|---|
| Model | gemma-3-4b-it-Q4_K_M.gguf (2.37 GB, HF'ten) |
| Motor | llama.cpp b12856 (CPU) |
| Sunucu | AYAKTA - http://127.0.0.1:8080 |
| API | OpenAI uyumlu (/v1/chat/completions) |
| Olculen hiz | uretim 1.44 tok/sn, prompt 1.73 tok/sn (oyun acikken) |

---

## 2. Model: neden Gemma 3 4B?

> Istedigin "Gemma 2 4B" diye bir model **yoktur**. Google Gemma 2'de sadece
> **2B / 9B / 27B** yayinladi. Gercek "Gemma 4B" modeli **Gemma 3 4B it**'tir
> (4B sinifinda, Gemma 2'den yeni ve guclu). HuggingFace'te **public** deposunda
> ve **Q4_K_M** kuantizasyonuyle indirildi.

| Ozellik | Deger |
|---|---|
| Model | gemma-3-4b-it-Q4_K_M.gguf |
| Kaynak | huggingface.co/ggml-org/gemma-3-4b-it-GGUF |
| Kuantizasyon | Q4_K_M |
| Boyut | 2.37 GB (HF ile bayt bayt ayni) |
| Lisans kapisi | YOK |

### Gercek Gemma 2 istiyorsan (public, hazir komutlar)

```powershell
# Gemma 2 9B - Q4_K_M (5.5 GB)
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -Repo bartowski/gemma-2-9b-it-GGUF -File gemma-2-9b-it-Q4_K_M.gguf

# Gemma 2 2B - Q4_K_M (1.6 GB, en hafif)
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -Repo bartowski/gemma-2-2b-it-GGUF -File gemma-2-2b-it-Q4_K_M.gguf

# Gorsel destegi (Gemma 3 multimodal, 812 MB)
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -File mmproj-model-f16.gguf
```

start-server.cmd hangi model dosyasi varsa onu otomatik secer.

---

## 3. Kullanim

```bat
cd C:\Users\WantaBlack\Desktop\Jarvis\scripts
start-server.cmd
```

Sunucu ayaga kalkinca (terminali AÇIK tut):

```bat
:: interaktif sohbet
python chat.py -s "Sen Jarvis'sin, Turkce konus."

:: tek seferlik soru
python chat.py -p "Merhaba, nasilsin?"

:: saglik kontrolu + gercek hiz testi
powershell -ExecutionPolicy Bypass -File health-check.ps1

:: sunucuyu kapat
stop-server.cmd
```

### API (OpenAI uyumlu)

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d "{\\"model\\":\\"local\\",\\"messages\\":[{\\"role\\":\\"user\\",\\"content\\":\\"Merhaba\\"}]}"
```

- Web arayuzu: http://127.0.0.1:8080/ (tarayicida acilir)
- Modeller: GET /v1/models

### Ayarlar (ortam degiskeni ile)

| Degisken | Varsayilan | Aciklama |
|---|---|---|
| JARVIS_MODEL | otomatik | model dosyasi |
| JARVIS_PORT | 8080 | API portu |
| JARVIS_THREADS | 4 | is parcacigi (oyun oynarken 2 yap) |
| JARVIS_CTX | 2048 | baglam (daha kucuk = daha az RAM) |

---

## 4. Performans ve RAM

| Olcut | Deger |
|---|---|
| Islemci | Intel i5-2520M (2 cekirdek / 4 is parcacigi, 2.5 GHz) |
| RAM | 12 GB |
| llama-server bellegi | ~2.65 GB |
| Uretim hizi (oyun acik) | 1.44 tok/sn |
| Prompt hizi (oyun acik) | 1.73 tok/sn |
| Referans (Qwen2.5-0.5B) | 3.91 tok/sn |

**Hizi 2-3x artirmak icin:** Chrome'u kapat (~1.3 GB) ve oyunu kapat (~2.6 GB).
Bu ikisi birlikte ~4 GB bosaltir ve 12 GB RAM'li bu makinede sayfa dosyasi
trafikini de keser.

---

## 5. Sistem temizligi (30.11.2026)

- **Guc plani**: Yuksek Performans -> Dengeli (Balanced)
- **Penguage** sunucu/uretici/tunel gorevleri (2 dk'da bir tekrar ediyordu) -> devre disi
- **M2Chill** servisleri ve Startup betigi -> durduruldu / yedeklendi
- **cloudflared + adb** zombie surecleri (eski MCode oturumu) -> sonlandirildi
- **SSD-Kurulum** gorevi nötrlestirildi (acilisda disk bicimlendirmesin)
- **Onbellek**: standby list bosaltildi, ~8071 gecici dosya silindi
- **Startup**: Edge AutoLaunch + OneDrive kapatildi | **GameDVR** kapatildi
- **Oncelik**: AlestaMT2 -> Yuksek Normal, arka plan uygulamalari -> Dusuk Normal
- **AlestaMT2 oyununa HIC dokunulmadi** (6 surec, hepsi ayakta)

Yonetici gerektirenler (Intel DSA / Energy Server / GameLoop / sayfa dosyasi, ~650 MB):
tools\run-admin-cleanup.cmd -> cift tikla, UAC'a evet de.
Geri alma: tools\restore-settings.ps1

---

## 6. Klasor yapisi

```
Jarvis\
  models\   -> GGUF modeller (gemma-3-4b-it-Q4_K_M.gguf, qwen2.5-0.5b-...gguf)
  runtime\  -> llama.cpp b12856 (llama-server.exe)
  scripts\  -> start-server.cmd, stop-server.cmd, chat.py, health-check.ps1, download-model.ps1
  config\   -> config.json
  logs\     -> sunucu + temizlik loglari
  tools\    -> optimize-system.ps1, stop-background.ps1, admin-cleanup.ps1, activate-model.ps1, restore-settings.ps1
```