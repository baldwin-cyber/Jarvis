# JARVIS - Sistem Raporu (son hali)

**Tarih:** 30.11.2026 | **Operator:** MiniMax Code (MCode) | **Kullanici:** WantaBlack

---

## Ozet

1. Sistem temizligi: arka plan servisleri durduruldu, onbellek/RAM optimize edildi
2. AlestaMT2 oyununa hic dokunulmadi
3. Masaustunde Jarvis projesi kuruldu (llama.cpp motoru + API + sohbet istemcisi)
4. Gemma 3 4B it Q4_K_M HuggingFace'ten indirildi, dogrulandi ve aktive edildi

---

## 1. Model secimi ve dogrulamasi

**Istedigin "Gemma 2 4B" diye bir model yoktur.** Google'in resmi depolarinda Gemma 2
yalnizca **2B / 9B / 27B** olarak yayinlandi. (HF'taki "gemma-2-4b" depolarinin 401
donmesinin sebebi de buydu: HF var olmayan/gizli depolar icin de 401 doner. Ollama'nin
gemma2 etiketleri de sadece 2b/9b/27b/latest.)

4B sinifinda gercek model **Gemma 3 4B it**'tir. HuggingFace'te public depo:
**ggml-org/gemma-3-4b-it-GGUF** -> gemma-3-4b-it-Q4_K_M.gguf

| Kontrol | Sonuc |
|---|---|
| Yerel dosya | 2.489.757.856 byte (2374.4 MB) |
| HF resmi boyutu | 2.489.757.856 byte |
| Eslesme | BAYT BAYT Ayni |
| HTTP | 200 |
| Lisans kapisi | YOK (public) |

### Olcumler (AlestaMT2 oyunu acikken)

| Metrik | Deger |
|---|---|
| Prompt islemleme | 1.73 tok/sn |
| Uretim | **1.44 tok/sn** |
| 80 tokenlik cevap | 68 sn |
| llama-server bellegi | 2.65 GB |
| Sistem bos RAM (model yuklendikten sonra) | 3.13 GB |
| Referans (Qwen2.5-0.5B, ayni makine) | 3.91 tok/sn |

Chrome (~1.3 GB) ve oyun (~2.6 GB) kapatilirsa hiz 2-3x artar.

---

## 2. Sistem temizligi

### Durdurulan arka plan uygulamalari (hepsi tamamen)

| Oge | Islem |
|---|---|
| PenguageServer / Generator / Tunnel gorevleri (2 dk'da bir tekrar) | devre disi |
| M2Chill-Servis.cmd (Startup klasoru) | tools\backup\ altina yedeklendi |
| M2Chill-KeyServer / M2Chill-Site | surecler sonlandirildi |
| python uvicorn 8765 / server.py / watchdog.py | sonlandirildi |
| cloudflared (zombie MCode oturumu) | sonlandirildi |
| adb (eski oturumdan) | sonlandirildi |
| SSD-Kurulum gorevi (acilisda disk bicimlendiren betik) | betigi nötrlestirildi |
| M2ChillSite24 gorevi | hedef dosyasi yok, zaten etkisiz |

Kontrol sonrasi: **Penguage/M2Chill kalan surec = 0**

### RAM / onbellek

- Guc plani: YUKSEK PERFORMANS -> DENGELI
- Standby list (onbellek) bosaltildi
- ~8071 eski gecici dosya silindi
- Startup: Edge AutoLaunch + OneDrive kapatildi
- GameDVR kapatildi
- Oncelik: AlestaMT2 -> Yuksek Normal, arka plan uygulamalari -> Dusuk Normal
- Baglam 4096 -> 2048 + parallel 1 (bu sayede bos RAM 0.46 GB -> 3.13 GB)

### AlestaMT2 KORUNDU
6 surucu kontrol edildi, hepsi ayakta, hicbiri kapatilmadi.

### Yonetici gerektirenler (tools\run-admin-cleanup.cmd)
DSAService, DSAUpdateService, ESRV_SVC_QUEENCREEK, SystemUsageReportSvc_QUEENCREEK,
GameLoopService, spacedeskService, sayfa dosyasi otomatik yonetim (~650 MB).

---

## 3. Nasil kullanilir

```bat
cd C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\scripts
start-server.cmd
:: 2. terminal
python chat.py -s "Sen Jarvis'sin, Turkce konus."
powershell -ExecutionPolicy Bypass -File health-check.ps1
stop-server.cmd
```

Tam otomatik: tools\activate-model.ps1 (dogrular, baslatir, test eder).
Geri alma: tools\restore-settings.ps1