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
| **Alt ajanlar** | Iki gomulu alt ajan mesaji once "sohbet mi, gorev mi" diye siniflandirir. Sohbetse komut uretilmez; gorevse eylem + hedef cikarilip isciye gider. |
| **Dil katmani (157 dil)** | Mesaj modele Ingilizce gider, cevap kullanici diline geri cevrilir. Kod bloklari ceviride korunur. |
| **Canli hava durumu** | Open-Meteo ucretsiz API: anlik durum, **16 gunluk tahmin**, 30 TR sehrinin iklim normalleri (yerel arsivden, cevrimdisi). |
| **Ucretsiz web aramasi** | 8 saglayici (DuckDuckGo, Wikipedia, StackExchange, Hacker News, arXiv, GitHub, OpenLibrary, Crossref) - API anahtari gerekmez. |
| **Sistem kayit defteri** | Yuzlerce ucretsiz HTTP sistemi (doviz, haber, bilim, spor, saglik, cografi...) tek JSON katalogda; sohbet icinden veya **Sistemler** sekmesinden calistirilir. |
| **Arac cagirma** | Model metin icinde `<SYS id="...">sorgu</SYS>` yazar; sunucu sistemi calistirip sonucu modele geri besler. Ayrica mesaj metniyle otomatik eslestirme yapilir. |
| **Gemini eskalasyonu** | Yerel model emin degilse veya kisa/bos cevap verirse ayni soru Gemini'ye sorulur; ekrandaki baloncuk **guncellenir** (cift cevap olmaz). |
| **Anlik ceviri + duzenleme** | Cevap ekrana ciktiktan sonra cümle cümle Türkçeye cevrilir; baloncuk tiklanip duzenlenebilir (`/api/history/edit`). |
| **Yerel veri deposu** | SQLite FTS5 indeksi: deprem, hava durumu, saglik, cografi, ekonomi, dil bilgisi. Turkce es anlamli destegi. |
| **Tarayici araci** | Sayfayi acar, okunabilir metne cevirir, indirir. Sohbet icinden "girip bak" deyince sunucu kendisi acar. Terminal + tarayici + indirme **ayni mesajda** birlikte calisir. |
| **Terminal araci** | Cmd komutlari (derleme, arama, indirme). 44 komutlu izin listesi; silme/registry/shutdown engelli. Arac sonucu alindiginda mesaj Gemini iscine gitmez; yerel model sonucu kullanarak cevaplar. |
| **Canli saat** | Ust cubukta gercek sistem saati; modele "SISTEM SAATI" baglami girer. |
| **Uslup ayari** | Kapali / Samimi / Kafali. Tiklanabilir, kalici; kafali modda yaratici kufur kullanilir ama abartilmaz. |
| **Konusma Ani Motoru** | Mesaj once okunur: niyet, varlik (sehir/para/tarih), onceki turden devralma ve guven hesaplanir; dogru sistemler **kendiliginden** calisir, hepsi tek pakette modele gider. |
| **Komut paleti (Ctrl+K)** | Butun araclar, sistemler ve sablonlar tek arama kutusunda; ok tuslari + Enter. |
| **Takip onerileri** | Her cevaptan sonra 3 tiklanabilir devam sorusu. |
| **Yapilacaklar + notlar** | Sohbetten veya Araclar > Gorevler sekmesinden; kalici. |
| **Saglik paneli** | Model, korpus, Gemini, sistemler, tarayici, terminal ve kaynak durumu + aksiyon onerileri. |
| **Dogal dil hesap** | "yuz on bes arti otuz" = 145, "2 gun kac saat" = 48, "5 km kac mil" = 3,11. |
| **Akicilik** | Hava/web/sistem/tarayici verileri ayni anda toplanir; sistem sonuclari 60 sn onbelleklenir. |
| **Donanim taramasi** | Ilk acilista CPU, RAM, GPU ve disk olculur; cihazini **zorlamadan** en mantikli model (1.5B-4B) ve baglam (4K/8K/16K) secilir. |
| **Otomatik model indirme** | Secilen model Hugging Face'ten akisli indirilir (devam ettirilebilir), ilerleme yuzde olarak gosterilir. |
| **Model tarayicisi** | Edge/Chrome ozel profil ile **gorunur** acilir; model gezdigi siteler panelde sekme + adres olarak listelenir, pencere canli onizlenir. |
| **Gorsel gorme** | Resim (dosya/adres/base64) ve anlik ekran Gemini vision ile analiz edilir; gemma-3 + mmproj ile **yerel** gorsel de mumkun. |
| **Klavy / fare kontrolu** | Model klavyeyle yazar, fareyle tiklar; her eylem gunluge yazilir ve **canli ekran** panelden izlenir. Acil guvenlik anahtari var. |
| **Guvenli bakim** | 10 guvenli sistem klasoru taranir/temizlenir; Belgeler, Masaustu, Indirilenler ve uygulamalara **dokunulmaz**. |
| **Masaustu .exe** | Tek tikla acilan yerel pencere (pywebview), gerekirse tarayiciya duser. psutil + Pillow gomuludur. |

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

# Varsayilan model: Qwen2.5-1.5B-Instruct Q4_K_M (~940 MB) -> HIZ modu
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -Repo bartowski/Qwen2.5-1.5B-Instruct-GGUF -File Qwen2.5-1.5B-Instruct-Q4_K_M.gguf

# Kalite modu (yavas ama daha isabetli): Gemma 3 4B it Q4_K_M (~2.37 GB)
powershell -ExecutionPolicy Bypass -File scripts\download-model.ps1 -Repo ggml-org/gemma-3-4b-it-GGUF -File gemma-3-4b-it-Q4_K_M.gguf
```

> **Not:** "Gemma 2 4B" diye bir model **yoktur** - Google Gemma 2'de sadece
> 2B / 9B / 27B yayinladi. 4B sinifinda gercek ve daha yeni model
> **Gemma 3 4B it**'tir. Q5_K_M daha iyi kalite verir ama ~%28 yavas.

### Model secimi (hiz / kalite)

| Model | Boyut | Ilk token | Uretim | Not |
|---|---|---|---|---|
| **Qwen2.5-1.5B-Instruct Q4_K_M** | 940 MB | **~4.6 sn** | ~7 tok/sn | **Varsayilan (hiz).** Zayif CPU icin ideal. |
| Gemma 3 4B it Q5_K_M | 2.70 GB | ~30 sn | ~1 tok/sn | Dengeli mod. Kaliteli cevap, orta hiz. |
| Gemma 3 4B it Q8_0 | 3.94 GB | ~60 sn | ~0.6 tok/sn | Kalite modu: en isabetli, **cok yavas**. |
| Qwen2.5-0.5B-Instruct Q4_K_M | 469 MB | ~2 sn | ~18 tok/sn | Hafif mod (pil). En dusuk kalite. |

> **Donanim gercegi:** Bu makine i5-2520M / 2 cekirdek / 11,8 GB RAM. 4B
> model Q8'de ~0.1-0.6 tok/sn ile pratikte kullanilamaz. Bu yuzden varsayilan
> **hiz** modunda kalir; Q5 ve Q8 **model yoneticisi** ile tek tikla secilir
> (`/api/models/activate`). Guclu modelin yerini alan cozum yazilimsaldir:
> kisa prompt, arac kullanimi ve bilinmeyende Gemini'ye eskalasyon.
>
> Baglam **16K (16384)**, KV onbellegi `q8_0` ile bellek tasarrufu saglar.
> Profil degisimi de baglami degistirir (pil 4K / balanced 16K / max 16K).
> Model secimi `data/model-ayar.json` dosyasinda saklanir.
>
> **Olculen hiz (temiz ortam, `mmap+mlock` ile RAM'e kilitli):**
> Qwen2.5-1.5B Q4_K_M = **3,49 tok/sn** (16K pencere) |
> Qwen2.5-1.5B Q8_0 = **1,96 tok/sn** (16K pencere) |
> Gemma 3 4B Q5_K_M = **0,76 tok/sn**
> (Q4 bu makinede Q8'den 1,8 kat daha hizli). Guclu modelin yerini alan cozum
> yazilimsaldir: kisa prompt, arac kullanimi, bilinmeyende Gemini'ye eskalasyon.
>
> **Otomatik secim:** donanim taramasi cihaza gore model + baglam onerir
> (`GET /api/donanim`, `GET /api/ilk-acilis`).

### Model secim ekrani (v1.15.0 - 1B-4B, Q4/Q5/Q8)

Ilk acilis ekraninda **11 model** listelenir; her modelin Q4_K_M, Q5_K_M ve
Q8_0 varyantlari tek tabloda. Satira tiklaninca model indirilir, indirme
bitince **otomatik aktiflestirilir** ve baglam ayarlanir.

| Kimlik | Model | Quant | Boyut | min RAM |
|---|---|---|---|---|
| qwen-0.5b-q4 | Qwen2.5 0.5B | Q4_K_M | 469 MB | 2 GB |
| gemma-1b-q4 | Gemma-3 1B | Q4_K_M | 769 MB | 3 GB |
| gemma-1b-q5 | Gemma-3 1B | Q5_K_M | 934 MB | 3 GB |
| qwen-1.5b-q4 | Qwen2.5 1.5B | Q4_K_M | 1067 MB | 4 GB |
| qwen-1.5b-q5 | Qwen2.5 1.5B | Q5_K_M | 1226 MB | 4 GB |
| qwen-1.5b-q8 | Qwen2.5 1.5B | Q8_0 | 1807 MB | 5 GB |
| qwen-3b-q4 | Qwen2.5 3B | Q4_K_M | 2007 MB | 6 GB |
| qwen-3b-q5 | Qwen2.5 3B | Q5_K_M | 2326 MB | 7 GB |
| gemma-4b-q4 | Gemma-3 4B | Q4_K_M | 2374 MB | 8 GB |
| gemma-4b-q5 | Gemma-3 4B | Q5_K_M | 2699 MB | 8 GB |
| gemma-4b-q8 | Gemma-3 4B | Q8_0 | 3939 MB | 10 GB |

Katalog `app/donanim.py` icinde `KATALOG` sabitidir ve **tek kaynaktir**;
`modelmgr.MODELLER` buradan turetilir.

**Otomatik baglam merdiveni** (RAM + islemciye gore):

```
3072 / 4096 / 6144 / 8192 / 10240 / 12288 / 14336 / 16384
```

2 mantiksal cekirdek -> bir kademe dusuk, 8+ cekirdek -> bir kademe yuksek,
NVIDIA VRAM varsa RAM'in yarisi eklenir. Bu makinede 11,8 GB RAM + 4
cekirdek -> **16384**.

**API:**

| Uc | Metot | Aciklama |
|---|---|---|
| `/api/model-secim` | GET | Katalog + disk durumu + oneri + merdiven |
| `/api/model-kur` | POST | Bos = otomatik kur; dolu = secilen model |
| `/api/model-sec` | POST | Secilen modeli indir + aktiflestir |

```bat
REM Otomatik kurulum (en mantikli modeli indirir, aktiflestirir, baglam ayarlar)
curl -X POST http://127.0.0.1:8000/api/model-kur -H "Content-Type: application/json" -d "{\"model\": \"\"}"

REM Belirli modeli sec (diskte yoksa indirir)
curl -X POST http://127.0.0.1:8000/api/model-kur -H "Content-Type: application/json" -d "{\"model\": \"gemma-1b-q5\"}"
```>
> **Hiz icin yapilanlar:** model `--load-mode mmap+mlock` ile RAM'e kilitlenir
> (isletim sistemi modeli diske yazmaz), guc plani "Yuksek performans",
> islemci taban hizi %100, arka plan surecleri kapatilir.

Model degistirmek icin `run-jarvis.cmd` cift tiklamadan once:

```bat
set JARVIS_MODEL=Qwen2.5-1.5B-Instruct-Q4_K_M.gguf
run-jarvis.cmd
```

> 4B model seildiginde kalite artar ama ilk token sureyi ~20 katina cikar.
> Zayif islemcilerde (AVX2'siz) 1.5B her zaman daha iyi bir tercihtir.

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
powershell -NoProfile -ExecutionPolicy Bypass -File tools\start-llm.ps1 -Model "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf" -Ctx 16384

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
- Tum komut gecmisi `data/jarvis.db` icinde kayitlidir (`/api/command-log`).

---

---

## Veritabani

Tek **kanonik** SQLite dosyasi kullanilir: `data/jarvis.db`.
Konum `config/config.json` icindeki `db.path` ile belirlenir
(`memory.py` orayi okur); exe ve uvicorn modu **ayni** dosyayi kullanir.

| Tablo | Icerik |
|---|---|
| `sessions` | Oturumlar (baslik, olusturma/guncelleme zamani) |
| `messages` | Tum mesajlar (rol, icerik, zaman damgasi, token) |
| `summaries` | Eski mesajlarin ozetleri (baglam penceresi icin) |
| `commands` | Komut gecmisi (komut, gerekce, risk sinifi, durum, cikti) |
| `settings` | Anahtar/deger ayarlari |
| `messages_fts` | FTS5 tam metin indeksi (arama, `bm25` siralamasi) |

> **Tek veritabani notu:** Once iki ayri dosya vardi (`Jarvis/data/jarvis.db`
> ve `Jarvis/app/data/jarvis.db`). Ikisi `tools/merge-db.py` ile
> birlestirildi: mesajlar kronolojik olarak 1..N yeniden numaralandirildi, FTS
> indeksi `rebuild` edildi, `integrity_check` +
> `foreign_key_check` dogrulandi ve dosya `os.replace` ile atomik
> olarak degistirildi. Eski dosya **silinmedi**, `data/backup/` altinda
> arsivlendi.

### Bakim araclari

| Komut | Islev |
|---|---|
| `python tools\verify-db.py` | 10 kabul kriterini dogrular (satirlar, FTS, butunluk, API sayaclari) |
| `python tools\merge-db.py --dry-run` | Birlestirmeyi onizler, hicbir seye dokunmaz |
| `python tools\merge-db.py --apply` | Birlestirir (yedek alir, dogrular, atomik degistirir) |

### Yedekleme

Veritabani `data/backup/` altinda zaman damgali yedekler tutar.
Manuel yedek icin Jarvis kapaliyken `data/jarvis.db` dosyasini
`data/backup/jarvis.db.bak-<tarih>` adiyla kopyalayin.

## Gemini İşçi (yapay zeka işçi)

Jarvis iki katmanlı çalışır:

| Katman | Ne yapar | Hız |
|---|---|---|
| **Yerel 1.5B** (Qwen2.5-1.5B) | Sohbet, soru-cevap, basit komut onerisi | ~4 sn ilk token |
| **Gemini işçi** (10 anahtar) | Dosya yazma, duzenleme, derleme komutu, cok adimli kod isleri | ~5 sn tam gorev |

Yerel model "bu bir iş görevi" derse (yaz / oluştur / düzenle / derle / çalıştır ...)
istek otomatik olarak Gemini işçisine devredilir. Arayüzdeki **mod düğmesi**
ile "Otomatik / Yerel / İşçi" arasında geçiş yapabilirsin.

### Anahtar havuzu (10 anahtar, ~/Desktop/gemini.txt)

Anahtarlar **repoya girmez**, masaüstündeki gemini.txt dosyasından okunur.
AQ.Ab... formatında olup standart Gemini API endpoint'i ile çalışır.

### Model uyumluluğu (10 anahtar üzerinde test edildi)

| Model | Durum | Not |
|---|---|---|
| **gemini-3.6-flash** | 10/10 | Varsayilan, en guvenilir (~1 sn) |
| gemini-3.5-flash | 10/10 | Yedek |
| gemini-3.1-flash-lite | 10/10 | Yedek (en yavas) |
| gemini-3-flash-preview | 10/10 | Yedek |
| gemini-3.7-flash | arada 503 | Kapasite dolu; bekleme sonrasi calisiyor |
| gemini-3.8-flash | surekli 503 | Yogun talep, kullanilamiyor |
| gemini-4-hydrogen | 7/10 | Yavas (~10 sn) |
| gemini-3.1-pro / 4-argon / 4-carbon / 4-neon / pro-latest | 429 | Kota yok (ucretsiz plan) |
| gemini-2.5-flash / pro / flash-lite | 404 | Yeni kullaniciya kapali |

### İşçi araçları

| Araç | Onay | Açıklama |
|---|---|---|
| list_files | otomatik | Klasoru listeler |
| read_file | otomatik | Dosya okur |
| write_file | **kullanıcı** | Yeni dosya yazar |
| edit_file | **kullanıcı** | Dosyada metin degistirir |
| run_build | **kullanıcı** | Derleme/calistirma komutu |

Her arac cagrisi **güvenlik kapisindan** gecer: risk siniflandirma -> onay kutusu
-> sandbox. blocked olan hicbir sey calismaz. Isci, onay gelene kadar bekler
ve sonucu alip adima devam eder.

### Dayaniklilik

* **429** (kota) -> sıradaki anahtara gec (25 sn cooldown)
* **503 / 404** -> sıradaki modele gec (asili model 45 sn sonra birakilir)
* Calisan model hatirlanir, tekrar asili modela dusulmez
* 10 anahtar toplamda ~70 es zamanli istek kapasitesi verir

> **Not:** Google'un ucretsiz kotası yogun saatlerde 503 ("high demand") donduruyor.
> Bu durumda isci otomatik olarak sıradaki modele ve anahtara geçer; toplam sure
> 5 sn ile ~80 sn arasında değişebilir. Isler yine de tamamlanir.

### Gemini gelistirme hatti (bu projeyi gelistirmek icin)

`tools\gemini-dev.py`, Gemini'ye **bu projeyi gelistirmek** icin kod urettirir:
brief verilir, Gemini `# FILE:` bloklariyla dosya onerir, betik her dosyayi
`py_compile` / sozdizimi kontrolunden gecirir ve `--apply` ile projeye yazar.

```powershell
python tools\gemini-dev.py --brief "README'ye arama motoru bolumu ekle" --dry-run
python tools\gemini-dev.py --brief "..." --apply
python tools\test-gemini-dev.py    # 29 kriter (sahte Gemini yaniti, tamamen cevrimdisi)
```

Anahtarlar ayni dosyadan (`gemini.txt`) okunur; repoya girmez. Uretilen kod
once **kontrol** edilir; derlenmeyen dosya projeye yazilmaz.

---

## Yerel Veri Deposu (internetsiz arastirma)

Internet kesintisinde ya da Gemini kotasi bittiginde Jarvis'in **guncel veriyle**
calismasini saglayan yerel veri deposu. Indirilen veri SQLite FTS5 indeksine
yazilir; hem kelime hem bolum bazli arama yapilabilir ve bulunan kaynaklar
modele baglam olarak otomatik eklenir.

### Akis

```
tools\fetch-datasets.py  ->  data\datasets\<bolum>\<kaynak>\...   (43+ GB, 74 dosya)
        |
        v
app\corpus.py  ->  data\corpus.db  (belgeler + FTS5 indeksi)
        |
        v
/api/corpus/search  ->  arayuz "Arastirma" sekmesi  +  sohbet icinde model baglami
```

### Veri katalogu ve indirici

| Kaynak | Bolum | Boyut |
|---|---|---|
| Wikipedia (11 dil, tam metin) | dil_bilgi | 15,4 GB |
| OpenStreetMap kitalar (Geofabrik) | cografi | 28 GB |
| GeoNames | cografi | 606 MB |
| NOAA IBTrACS (tropikal siklon izleri) | hava_durumu | 457 MB |
| Open-Meteo arsivi (30 TR sehri, 1990-2025) | hava_durumu | ~15 MB |
| USGS deprem akisi (canli) | acil_durum | 8 MB |
| GDACS kuresel afet akisi | acil_durum | ~2 MB |
| WHO Global Health Observatory | saglik | ~40 MB |
| Our World in Data | saglik | ~10 MB |
| World Bank Turkiye gostergeleri | ekonomi | ~10 MB |

```powershell
python tools\fetch-datasets.py list                   # katalogu listele
python tools\fetch-datasets.py status                 # indirme durumu (SQLite manifest)
python tools\fetch-datasets.py fetch --target-gb 55   # arka planda indir
python tools\fetch-datasets.py fetch --section hava_durumu,saglik
python tools\build-index.py          # arama indeksini yeniden kur
python tools\build-index.py --bolum hava_durumu
```

Indirici **kesilebilir** ve kaldigi yerden devam eder: `.part` dosyasi + HTTP
Range, SHA-256 dogrulama, SQLite manifest (`data\dataset-manifest.db`) ve
`data\datasets\manifest.json` ozeti. Ayni sunucuya cok hizli istek atmaz
(1,2 sn aralik); 429 alirsa kademeli bekler.

### Arama motoru

`app\corpus.py` SQLite **FTS5** indeksini kullanir
(`tokenize="unicode61 remove_diacritics 2"`). Turkce karakterler arama icin
ASCII'ye katlanir. Metin ~3000 karakterlik parcalara bolunur; her parca bir
belgedir ve `snippet()` ile alinti uretilir.

**Turkce <-> Ingilizce es anlamli genisletme:** veri kaynaklarinin cogu
(OGM, USGS, World Bank, WHO) Ingilizce oldugu icin Turkce bir sorgu
("deprem", "nüfus", "sicaklik") es anlamlariyla birlikte sorgulanir:
`deprem -> deprem, earthquake, quake, seismic`. Turkce Wikipedia dokumleri
icin ters yon da calisir (`earthquake -> deprem`).

### API

| Metot | Yol | Aciklama |
|---|---|---|
| GET | `/api/corpus/status` | Indeks durumu: belge sayisi, bolum dagilimi, disk kullanimi |
| GET | `/api/corpus/search?q=&section=&limit=` | Kelime + bolum bazli arama |
| POST | `/api/corpus/index` | Indeksi yeniden kurar (arka planda) |

### Arayuz

**Arastirma** sekmesi: arama kutusu, bolum filtresi (hava durumu, saglik, acil
durum, cografi, dil bilgi, ekonomi), indeks durumu ve sonuc listesi. Sonuclar
bolum rozeti + baslik + alinti seklinde gosterilir.

### Model entegrasyonu

Sohbet akisinda kullanici mesaji once yerel korpusta aranir; bulunan kaynaklar
`YEREL VERI` blogu olarak sistem istemine eklenir. Boylece model "internet
kesildi" durumunda bile elindeki veriye dayanarak cevap verir.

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
| POST | `/api/worker` | SSE akis — dogrudan Gemini iscine gorev |
| GET | `/api/gemini-status` | Anahtar havuzu durumu, model zinciri |
| GET | `/api/topics` | Konu seridi (sessizlik araligina gore bloklar) |
| GET | `/api/sessions` | Oturum listesi + aktif oturum |
| POST | `/api/sessions` | Oturum olustur / adlandir / etkinlestir / sil |
| GET | `/api/sessions/{id}/messages` | Oturuma ait mesajlar |
| GET | `/api/code-search` | Yerel kod arama (dosya + icerik, regex) |
| GET | `/api/diff` | Iki dosya arasinda satir bazli renkli diff |
| GET | `/api/daily-report` | Gunluk log analizi (hata siniflari) |
| GET | `/api/export` | Gecmis raporunu md/html/csv olarak disa aktarir |
| GET/POST | `/api/notifications` | Windows bildirimleri ac/kapa |
| GET | `/api/profile` | Aktif enerji profili (pil / balanced / max) |
| POST | `/api/profile` | Profil degistirir (baglam, orb, isci durumu) |
| GET | `/api/versions` | Dosya surum gecmisi listesi |
| GET | `/api/versions/diff` | Iki surum arasinda satirl bazli diff |
| POST | `/api/versions/restore` | Surum geri alma (onay kapisi) |
| GET | `/api/backup/list` | Workspace yedekleri |
| POST | `/api/backup/workspace` | Workspace zip yedegi alir |
| GET | `/api/templates` | Hazir proje sablonlari |
| POST | `/api/templates/scaffold` | Sablondan proje iskeleti uretir |
| POST | `/api/tests/run` | Test kosucusu baslatir (onay kapisi) |
| GET | `/api/tests/result` | Son test kosusu sonucu |
| GET | `/api/lint` | AST denetleyici (import / dongu / sozdizimi) |
| GET | `/api/spellcheck` | Turkce yazim denetimi |
| GET | `/api/scheduler` | Zamanlanmis gorevler |
| POST | `/api/scheduler` | Zamanlanmis gorev ekler / kaldirir |
| GET | `/api/agents/status` | Alt ajanlarin durumu (Sohbet Muhafizi + Komut Avcisi) |
| POST | `/api/agents/analyze` | Mesaji analiz eder: sohbet mi, gorev mi? (yan etkisiz) |
| GET | `/api/detect-language?q=` | Dil tespiti (157 dil kapsami) |
| POST | `/api/translate` | Metni cevirir (kod bloklari korunur) |
| GET | `/api/translator/status` | Ceviri katmaninin durumu |
| POST | `/api/translator/settings` | Ceviri ayarlari (aktif / saglayici / yanit dili) |
| GET | `/api/corpus/status` | Yerel veri deposu ve arama indeksi durumu |
| GET | `/api/corpus/search?q=&section=&limit=` | Kelime + bolum bazli yerel arama |
| POST | `/api/corpus/index` | Yerel arama indeksini yeniden kurar (arka planda) |
| GET | `/api/weather?city=&forecast=` | Canli hava durumu + 16 gunluk tahmin + iklim normalleri |
| GET | `/api/web-search?q=&limit=` | Ucretsiz HTTP saglayicilarla web aramasi |
| GET | `/api/models` | Yerel model listesi + aktif model bilgisi |
| POST | `/api/models/activate` | Model degistirir (llama-server yeniden baslatilir) |
| GET | `/api/systems` | Sistem kayit defteri (katalog + yerel sistemler) |
| POST | `/api/systems/run` | Secili sistemi calistirir (ucretsiz HTTP veya yerel Python) |
| POST | `/api/history/edit` | Ekrandaki mesaji duzenler (baloncuk duzenleme) |
| GET | `/api/saat` | Gercek saat/tarih (saat, tarih, gun, ISO, unix) |
| GET | `/api/browser?q=` | Sayfayi acar, okunabilir metin + ozet doner |
| POST | `/api/browser/download` | URL'den dosya indirir (`data/indirmeler/`) |
| POST | `/api/terminal` | Cmd komutu calistirir (izin listesi + guvenlik sinifi) |
| GET/POST | `/api/ustup` | Konusma ustupu: kapali / samimi / kafali |
| GET | `/api/niyet` | Mesaj analizi: niyet, guven, varliklar, secilecek sistemler, oneriler |
| GET | `/api/komut-paleti` | Komut paleti: araclar + sistemler + sablonlar |
| GET/POST | `/api/todos` | Yapilacaklar: listele / ekle |
| POST | `/api/todos/tamamla` | Yapilacak maddesini tamamla / geri al |
| POST | `/api/todos/sil` | Yapilacak maddesini sil |
| GET/POST | `/api/notlar` | Notlar: listele / ekle |
| GET | `/api/hesap` | Dogal dil hesabi, tarih hesabi, birim donusturme |
| GET | `/api/plan` | Metinden eylem adimlari |
| GET | `/api/kontrol` | Kontrol listesi durumu |
| GET | `/api/saglik` | Alt sistem saglik raporu + aksiyon onerileri |
| POST | `/api/systems/run-batch` | Birden fazla sistemi tek turda calistirir |
| GET | `/api/systems/health` | Sistem katalogunun saglik durumu |
| GET | `/api/systems/search` | Bulanik sistem aramasi |
| GET | `/api/donanim` | CPU/RAM/GPU/disk taramasi + model ve baglam onerisi |
| GET | `/api/model-katalog` | Indirilebilir model listesi + disk durumu |
| GET | `/api/ilk-acilis` | Ilk kurulum akisi (4 adim) |
| POST | `/api/model-indir` | Model indirmesini baslatir |
| GET | `/api/model-indir/durum` | Indirme ilerlemesi |
| GET | `/api/tarayici/durum` | Model tarayicisi durumu + acik sekmeler |
| POST | `/api/tarayici/ac` | Model tarayicisini acar / gorunur sekme acar |
| POST | `/api/tarayici/kapat` | Model tarayicisini kapatir |
| GET | `/api/tarayici/ekran` | Model tarayici penceresinin canli onizlemesi |
| GET | `/api/gorsel/durum` | Gorsel yetenek durumu (Gemini / yerel mmproj) |
| POST | `/api/gorsel/acikla` | Gorseli analiz eder (dosya / adres / base64) |
| POST | `/api/gorsel/ekran` | Anlik ekrani analiz eder |
| GET | `/api/kontrol/durum` | Masaustu kontrolu durumu |
| POST | `/api/kontrol/aktif` | Kontrolu ac / kapat (acil guvenlik anahtari) |
| POST | `/api/kontrol/yaz` | Klavyeyle metin yazar |
| POST | `/api/kontrol/tik` | Ekranda fare tiklamasi |
| POST | `/api/kontrol/tus` | Ozel tusa basar (enter, ctrl+s, f5...) |
| POST | `/api/kontrol/kaydir` | Tekerlegi kaydirir |
| GET | `/api/kontrol/ekran` | Canli ekran goruntusu |
| GET | `/api/kontrol/akis` | Yapilan islemlerin canli gunlugu |
| GET | `/api/temizlik/tara` | Guvenli temizlik hedeflerinin boyut raporu |
| POST | `/api/temizlik/temizle` | Secili guvenli hedefleri temizler (onay zorunlu) |
| GET | `/api/temizlik/rapor` | Son temizlik raporu |
| GET | `/api/hizlilik` | Bilgisayar yavaslik analizi + hizlandirma onerileri |

LLM motoru ayrica OpenAI uyumlu API sunar: `http://127.0.0.1:8080/v1/chat/completions`.

> **Kod degistirdikten sonra:** Uygulama `app/` klasorunu diskten yukler. Yeni eklenen
> uc veya arac gorunmezse Jarvis'i **yeniden baslat** - eski `server.py` bellekte kalir.

---

## Sistem Kayit Defteri (ucretsiz HTTP sistemleri)

`app/systems_catalog.json` dosyasi, ucretsiz HTTP uzerinden calisan sistemlerin
JSON tanimlarini icerir. Her tanim su alanlari kullanir:

| Alan | Aciklama |
|---|---|
| `id` | Benzersiz kimlik (kebab-case, ASCII) |
| `ad` | Gorunen ad |
| `kategori` | Gruplama (hava, ekonomi, haber, bilgi, ...) |
| `url` | URL sablonu; `{q}` sorgu, `{p1}`..`{p5}` ek parametre |
| `type` | `json` (varsayilan) / `text` / `rss` |
| `extract` / `fields` / `template` | JSON icinden alinacak deger (en fazla biri) |
| `ornek` | Ornek sorgu metni |

Yeni bir sistem eklemek icin tek bir JSON blogu yeterlidir.

```powershell
# Sistemi calistir
curl.exe -X POST -H "Content-Type: application/json" `
  -d '{"id":"doviz-usd-try","sorgu":"USD"}' http://127.0.0.1:8000/api/systems/run

# Katalogu yeniden uret ve dogrula
python tools\build-systems-catalog.py
python tools\test-systems.py
```

Arayuzde **Araclar > Sistemler** sekmesinden tum sistemler gorulur, secilip
calistirilir. Sohbet icinde de metne gore otomatik eslestirme yapilir; model
`<SYS id="...">sorgu</SYS>` yazarak arac cagirir.

---

## Veri yonetimi (budama)

Veri deposu `tools/datasets.json` katalogu tarafindan yonetilir. Katalogda
referansi olmayan dosyalar gereksizdir.

```powershell
python tools\prune-datasets.py            # onizleme (guvenli, silmez)
python tools\prune-datasets.py --onay     # cop kutusuna tasir (geri alinabilir)
python tools\prune-datasets.py --temizle  # cop kutusundan kalici sil
```

---

## Faz 1 ozellikleri (Araclar paneli)

Ust cubuktaki **Araclar** dugmesi alti sekme acar; hepsi tamamen yerel calisir.

| # | Ozellik | Ne yapar | Uc |
|---|---|---|---|
| 1 | **Birlestirilmis Gecmis + Konu Seridi** | Mesajlari 30 dk sessizlik araligina gore konu bloklarina boler, anahtar kelime cikarir | `GET /api/topics` |
| 2 | **Yerel Kod Arama** | Secili klasorde dosya adi + icerik aramasi (regex destekli, 4 sn butce) | `GET /api/code-search` |
| 3 | **Konu Bazli Oturum** | Oturum olustur / adlandir / etkinlestir / sil; sohbet aktif oturuma baglanir | `GET/POST /api/sessions` |
| 6 | **Renkli Diff** | Iki dosyayi satir bazinda karsilastirir; eklenen/silinen/degen satirlar renklenir | `GET /api/diff` |
| 10 | **Windows Bildirimleri** | Onay beklenince, gorev bitince veya hata olunca Windows toast | `GET/POST /api/notifications` |
| 11 | **Canli Performans Izleyici** | Ust cubukta CPU/RAM/Disk + 60 noktalik CPU sparkline | `GET /api/metrics` |
| 13 | **Gunluk Analizi** | Loglari tarar, hata siniflarini ve en cok istenen uclari ozetler | `GET /api/daily-report` |
| 21 | **Rapor Disa Aktarma** | Gecmisi Markdown/HTML/CSV olarak masaustune yazar | `GET /api/export` |

### Faz 1 testi

```powershell
python tools\test-phase1.py   # 10 kabul kriteri
```

---

## Faz 2 ozellikleri (Uretkenlik)

Faz 2, araclar paneline bes yeni sekme daha ekler ve **yazmadan once otomatik
surum** alarak her dosya degisikligini geri alinabilir hale getirir.

| # | Ozellik | Ne yapar | Uc |
|---|---|---|---|
| 4 | **Surum Gecmisi / Geri Alma** | Yazmadan once otomatik surum (`.versions/`), 20 surum limiti, iki surum arasinda diff, onayli geri alma | `GET /api/versions`, `GET /api/versions/diff`, `POST /api/versions/restore` |
| 5 | **Otomatik Yedekleme** | `workspace/` klasorunu zip olarak `data/backups/` altina alir, 14 yedek tutar | `GET /api/backup/list`, `POST /api/backup/workspace` |
| 12 | **Enerji Profilleri** | pil / balanced / max: baglam penceresi, orb modu ve isci durumu degisir | `GET/POST /api/profile` |
| 14 | **Proje Sablonlari** | pygame-platformer, threejs-scene, fastapi-service, cli-tool sablonlari; `{{proje_adi}}` yer tutucusu ile iskelet uretir | `GET /api/templates`, `POST /api/templates/scaffold` |
| 15 | **Yerel Test Kosucusu** | Proje testlerini calistirir (pytest yoksa unittest), ciktiyi toplar; calistirma onay kapisindan gecer | `POST /api/tests/run`, `GET /api/tests/result` |
| 16 | **Bagimlilik/Import Denetleyici** | AST tabanli: kullanilmayan, eksik, dongusel ve yinelenen import + sozdizimi hatasi | `GET /api/lint` |
| 18 | **Turkce Yazim Denetimi** | Yaygin yazim hatalarini bulur, dogru yazimi onerir | `GET /api/spellcheck` |
| 22 | **Hafif Gorev Zamanlayici** | Yedekleme / gunluk rapor / disk logu / surum temizleme gibi 4 guvenli aksiyonu zamanlar (30 sn dongusu) | `GET /api/scheduler`, `POST /api/scheduler` |

### Enerji profilleri

| Profil | Baglam | Orb | Isci |
|---|---|---|---|
| `pil` | 4096 | kapali | bekletilir (yerel modele duser) |
| `balanced` | 16384 | 2D | aktif |
| `max` | 16384 | 3D | aktif |

> Profil degisikligi uygulama tarafinda aninda etkilidir. llama-server sunucu
> tarafi baglami sabit 16384 de kalir; degistirmek icin motor yeniden baslatilmalidir.
>
> Test kosucusu sekmesi **calistirmaz**, sadece son kosulan isin sonucunu gosterir.
> Calistirmak icin **Testleri Calistir** dugmesine basilir ve onay istenir.

### Faz 2 testi

```powershell
python tools\test-phase2.py   # 14 kabul kriteri
```

---

## Faz 3 ozellikleri (Alt ajanlar + Dil katmani)

Faz 3 iki dert halinde cozuluyor: **sohbeti komut sanmak** ve **bozuk / Ingilizce
cevap vermek**. Iki alt ajan, bir ceviri katmani ve egitilmis bir siniflandirici eklendi.

### Alt ajanlar (yerel, LLM cagrisi yok)

| # | Ajan | Ne yapar |
|---|---|---|
| 23 | **Sohbet Muhafizi** | Mesaj sohbet mi, yazilim gorevi mi? Kural motoru + egitilmis siniflandirici birlikte karar verir. |
| 24 | **Komut Avcisi** | Gorev mesajindan eylemi (`write`, `edit`, `run`, `read`, `list`, `build`, `fix`, `create`, `search`) ve hedefi (dosya / yol) cikarir. |

Onceden `worker.py` icindeki `is_work_task()` regex'i "yaz", "oku",
"listele" gibi genel kelimeleri yakaliyordu; **"bana bir siir yaz"** cevabi bile
Gemini iscisine gidiyordu. Artik:

- **sohbet** -> yerel model + sistem promptu ("hicbir komut uretme"), cevapta
  `<CMD>` / `<WRITE>` etiketi uretirse bastirilir (guvenlik agi).
- **gorev** -> Komut Avcisi eylem + hedefi cikarir, isciye yonlendirilir.

Ust cubukta **TUR** gostergesi her mesajda karari yazar (Sohbet / Gorev).

### Dil katmani (157 dil)

Kullanici ne yazarsa modele **Ingilizce** gider, cevap **kullanici diline geri**
cevrilir. Boylece 1.5B modelin zayif Turkcesi sorun olmaktan cikar.

| Adim | Ne olur |
|---|---|
| 1 | Mesajin dili tespit edilir (157 dil, 52 yazi sistemi, sifir paket/basim) |
| 2 | Istem Ingilizceye cevrilir, kod bloklari korunur — "hiz" onceligi: yerel model (1-3 sn) |
| 3 | Model Ingilizce cevap verir |
| 4 | Cevap kullanici diline geri cevrilir — "kalite" onceligi: Gemini, yerel yedek |

- **Kod korumasi:** kod bloklari `<<KOD0>>` isaretiyle maskelenir. Ceviri motoru
  isareti bozarsa kod parcalarina dokunmadan, yalnizca metin parcalari cevrilip
  birlestirilir — kod icerigi hicbir kosulda kaybolmaz.
- **Onbellek:** 300 kayit; ayni metin aninda doner.
- **Anahtar:** ust cubuktaki **Dil: TR→EN** cipini tiklayarak kapatilabilir.
- **Durum:** `GET /api/translator/status` — saglayici (gemini / local / auto / none),
  model dili (en), yanit dili (kullanici dili).

### Cevrimdisi mod (Gemini kotasi doldugunda)

Gemini kotasi dolunca ceviri katmani yerel modele dustugu icin **yerel kalite
olcerek yonetiliyor**. `tools\test-offline-translate.py` 10 dilde gidis-donus
testi yapar (ornek → Ingilizce → ayni dil, 0-100 puan):

```powershell
python tools\test-offline-translate.py   # 30 ornek, kabul siniri 70/100
```

| Olcutu | Deger |
|---|---|
| Baslangic (eski istem, sicaklik 0.1) | 58.8 / 100 |
| **Su an** | **83.7 / 100** |

Yerel model icin ayri bir istem kullanilir (kaynak dili yazili, "word for word"
vurgulu), tekrar cezasi uygulanir, "echo" (ceviriyi yapmayip metni aynen geri
verme) ve "reddetme metni" tespit edilerek kullaniciya hicbir zaman bozuk
cevap gosterilmez.

### Egitim

`tools\train-agents.py` saf Python lojistik regresyon ile **karakter n-gram**
(3/4/5) ozelliklerini 4096 kovaya hashler ve siniflandiriciyi egitir. LLM agirlik
guncellemesi degil — 2 cekirdekli bu makinede pratikte degil.

```powershell
python tools\train-agents.py   # 0.7 sn, 300 ornek, test dogrulugu %96.7
```

Veri seti: `data/agents/seed_dataset.jsonl` (260 elle etiketli ornek, %60 TR /
%40 EN) + veritabanindan kural motoruyla otomatik etiketlenen 40 ornek.

### Dogrulama

```powershell
python tools\test-agents.py   # 150 kabul kriteri (alt ajan + dil + ceviri + egitim + API)
```

---

## Klasor yapisi

```
Jarvis/
  app/
    server.py      FastAPI + SSE + komut ayristirma
    llm.py         llama-server istemcisi, rol normalizasyonu
    memory.py      SQLite (WAL + FTS5)
    safety.py      risk siniflandirma, yol korumasi, sandbox
    agents.py      alt ajanlar (Sohbet Muhafizi + Komut Avcisi)
    translator.py  dil tespiti + ceviri katmani (TR<->EN ve 157 dil)
    corpus.py      yerel veri korpusu (SQLite FTS5) + kelime/bolum aramasi
    langdata.py    157 dil imza tablosu + 52 yazi sistemi araligi
    orchestrator.py Konusma Ani Motoru (niyet, slot, varlik, zaman, devralma)
    uretim.py      yapilacak, not, dogal dil hesap, tarih, birim, plan
    saglik.py      alt sistem sagligi, devre kesici, retry
    donanim.py     CPU/RAM/GPU taramasi, model katalogu, otomatik indirme
    tarayici_kopru.py  model tarayicisi (Edge CDP) + canli onizleme
    gorsel.py      gorsel gorme (Gemini vision + yerel mmproj + ekran)
    kontrol.py     klavye/fare kontrolu + canli ekran + eylem gunlugu
    temizlik.py    guvenli temizlik + hizlilik analizi
    static/        arayuz (index.html, app.js, orb.js, orb2d.js, styles.css, phase1.css, phase2.css)
  templates/      proje sablonlari (pygame-platformer, threejs-scene, fastapi-service, cli-tool)
  assets/          logo + ikon
  config/          config.json
  data/            kanonik veritabani (jarvis.db) + backup/ + agents/ (egitim veri seti + model)
  data/datasets/   indirilen yerel veri arsivi (43+ GB) + corpus.db (FTS5 indeksi) (git'e girmez)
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
python tools\test-parser2.py   # genisletilmis ayristirma (satir ici komut, ic ice blok)
python tools\test-worker.py    # Gemini isci: yazma/derleme + onay akisi
python tools\test-router.py    # otomatik yonlendirme (auto/local/worker)
python tools\bench-chat.py      # hiz olcumu (ilk token / toplam sure / tok-sn)
python tools\test-api.py       # API uc noktalari
python tools\test-command.py   # uctan uca komut -> onay -> calistirma
python tools\test-phase1.py   # Faz 1 ozellikleri (10 kabul kriteri)
python tools\test-phase2.py   # Faz 2 ozellikleri (14 kabul kriteri)
python tools\test-agents.py   # Faz 3: alt ajanlar + dil katmani + egitim (150 kriter)
python tools\train-agents.py  # Alt ajan siniflandiricisini yeniden egitir (0.7 sn)
python tools\verify-db.py     # veritabani butunlugu (10 kabul kriteri)
python tools\test-corpus.py   # yerel veri korpusu + arama motoru (56 kabul kriteri)
python tools\test-gemini-dev.py # Gemini gelistirme hatti (29 kabul kriteri, cevrimdisi)
python tools\test-offline-translate.py # cevrimdisi ceviri gidis-donus (30 ornek, esik 70)
python tools\test-v13.py         # Konusma Ani Motoru (92 kabul kriteri)
python tools\test-v14.py         # donanim / tarayici / gorsel / kontrol / bakim
python tools\paket-portable.ps1 # arkadaslara gonderilebilir tasinabilir paket
```

---

## Tasinabilir paket (arkadaslara gondermek)

```powershell
powershell -ExecutionPolicy Bypass -File tools\paket-portable.ps1
```

Olusan `Jarvis-Tasinar` klasoru: exe + `app/` + `runtime/` + model +
`ILK-ACILIS.txt` + `BASLAT.cmd`. Arkadas cift tiklar; **ilk acilista sistem
taramasi** ekrani cikar, cihazina uygun model otomatik indirilir
(1.5B-4B, 1-4 GB) ve baglam otomatik ayarlanir.

> Depoda `Jarvis.exe` ve `runtime/` **gonderilir**; `models/` girmez
> (cagiran indirir). Bu sayede depo agir model dosyalarini tasimaz.

---

## Lisans / Tesekkur

- Model: [Qwen2.5-1.5B-Instruct](https://huggingface.co/bartowski/Qwen2.5-1.5B-Instruct-GGUF) (Apache-2.0) - varsayilan
- Isci modeli: [Gemini](https://ai.google.dev/gemini-api) (Google AI Studio, anahtar yerelde tutulur)
- Alternatif model: [Gemma 3 4B it](https://huggingface.co/ggml-org/gemma-3-4b-it-GGUF) (Google Gemma lisansi)
- Motor: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT)
- 3B: [three.js](https://threejs.org/) (MIT) - `app/static/vendor` icinde gomulu, CDN yok
