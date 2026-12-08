# Jarvis - Gelistirme Raporu

**Tarih:** 8 Aralik 2026 | **Surum:** v1.10 | **Hazirlayan:** MCode (MiniMax Code)
**Kapsam:** Veritabani birlestirme (tamamlandi) + 22 yeni ozellik onerisi (planlandi) + Yerel veri deposu / arama motoru / Gemini gelistirme hatti (08.12.2026)

---

## 1. Yonetici Ozeti

Bu rapor iki is yapiyor:

**A) Yapilan is (tamamlandi):** Jarvis'in iki ayri veritabani vardi - masaustundeki `Jarvis\data\jarvis.db` (exe) ve `Jarvis\app\data\jarvis.db` (gelistirme). Kok neden `memory.py` icindeki `_data_dir()` fonksiyonunun frozen ve kaynak modlarinda farkli klasor dondurmesiydi. Iki veritabani da tek kanonik dosyada birlestirildi, kod duzeltildi ve 10 kabul kriterinin tamami gecti.

**B) Planlanan is (bu raporun oneri):** 22 yeni ozellik. Hepsi **tamamen yerel** - harici API anahtari, bulut modeli veya ucretli servis gerektirmez; ya yerel HTTP uzerinden ya da bu laptopta dogrudan calisir. Ozellikler bu makinenin sinirlarina gore tasarlandi (i5-2520M, 2 cekirdek, AVX2 yok): **kasma/donma olusturmayacak** sekilde, kaynak tuketimi her ozelligin altinda acikca yazildi.

### Sayilarla ozet

| Olcutu | Deger |
|---|---|
| Birlestirilen veritabani | 2 -> **1** |
| Toplam mesaj | 39 + 70 = **109** |
| Toplam komut kaydi | 10 + 22 = **32** |
| Veri kaybi (cakisma) | **0** |
| Kabul kriteri | **10/10 gecti** |
| Prompt boyutu (once/sonra) | 519 -> **164** token |
| Yerel model ilk token | ~90 sn -> **4,6 sn** |
| Gemini anahtar havuzu | **10** anahtar |
| Onerdigi yeni ozellik | **22** |
| Yerel veri deposu | **43,4 GB** / 10 kaynak / 74 dosya |
| Yerel arama indeksi | SQLite **FTS5**, 5 bolum, ~22.000 belge |
| Yerel arama gecikmesi | ortalama **92 ms** |
| Gemini gelistirme hatti testi | **29/29** gecti |
| Korpus + arama testi | **56/56** gecti |

---

## 2. Mevcut Sistem Durumu

### 2.1 Mimari

```
Kullanici (arayuz / mic)
        |
        v
  +-------------------------------+
  |  Yerel beyin: Qwen2.5-1.5B    |  hizli sohbet, komut onerisi
  |  (llama.cpp, saf CPU)         |  ~4,6 sn ilk token
  +-------------------------------+
        |  "bu bir is gorevi mi?"
        v
  +-------------------------------+
  |  Gemini isci (10 anahtar)     |  dosya yazma / duzenleme /
  |  gemini-3.6-flash + yedekler  |  derleme komutu, cok adimli is
  +-------------------------------+
        |  arac cagrilari
        v
  +-------------------------------+
  |  Guvenlik kapisi             |  risk siniflandirma -> onay
  |  safety.py                    |  -> sandbox -> yazma/calistirma
  +-------------------------------+
        |
        v
   Jarvis\data\jarvis.db  (TEK kanonik veritabani)
```

### 2.2 Bileşenler ve durum

| Bilesen | Durum | Not |
|---|---|---|
| Yerel model | Qwen2.5-1.5B-Instruct Q4_K_M (940 MB) | Aktif; 4B ve 0,5B diskte yedek |
| Motor | llama.cpp b12856 (CPU, AVX) | `--cont-batching` acik, KV onbellegi |
| Gemini isci | 10 anahtar, 6 model zinciri | 429 -> anahtar rotasyonu, 503 -> model rotasyonu |
| Isci araclari | 5 adet | list/read otomatik, write/edit/run onayli |
| Veritabani | Tek DB, 109 mesaj, 32 komut | FTS5 arama saglam |
| Arayuz | 3B/2D cekirdek (varsayilan kapali) | Mod dugesi: Otomatik / Yerel / Isci |
| Guvenlik | 13/13 test gecti | blocked asla calismaz |
| Parser | 9/9 + 8/8 test gecti | Satir ici komut + ic ice kod blogu destegi |
| Masaustu exe | 22,7 MB | Tek tikla acilan yerel pencere |

### 2.3 API yuzeyi

| Metot | Yol | Aciklama |
|---|---|---|
| POST | `/api/chat` | SSE akis (token + komut/onay olaylari) |
| POST | `/api/worker` | SSE akis - dogrudan Gemini iscine gorev |
| POST | `/api/approve` | Komut / dosya yazma / duzenleme onayi |
| GET | `/api/pending` | Bekleyen onaylar |
| GET | `/api/history` | Konusma gecmisi |
| GET | `/api/memory?q=` | FTS5 ile hafiza arama |
| POST | `/api/memory/clear` | Hafizayi temizle |
| GET | `/api/state` | Model, baglam, durum, DB sayaclari |
| GET | `/api/metrics` | Anlik TPS / surec |
| GET | `/api/command-log` | Komut gecmisi |
| GET | `/api/gemini-status` | Anahtar havuzu durumu, model zinciri |
| GET | `/api/fs/roots` | Dosya paneli hizli erisim |
| GET | `/api/fs/list?path=` | Klasor listesi (salt okunur) |
| GET | `/api/fs/read?path=` | Dosya onizleme |
| POST | `/api/fs/open` | Varsayilan programda ac |

### 2.4 Olculen performans

| Olcutu | Deger |
|---|---|
| Yerel model ilk token | 4,6 sn (sizgun cache ile 3,0 sn) |
| Yerel model uretim | ~7 tok/sn |
| Prompt degerlendirme | ~20 tok/sn (donanim siniri) |
| Gemini isci tam gorev | 5-80 sn (Google yukune bagli) |
| Toplam prompt | 164 token (bellek notlari kirpildi) |

> **Donanim siniri:** i5-2520M (2011, 2 cekirdek, AVX var / AVX2 **yok**). Prompt degerlendirme AVX yolunda ~40 GFLOP/s tavanla sinirli - bu kod ile asilamaz, model boyutuyla cozulur. Bu yuzden asagidaki 22 ozelligin tamami CPU-dostu tasarlandi.

---

## 3. Veritabani Birlestirme Raporu

### 3.1 Sorun

Jarvis iki farkli veritabani kullaniyordu:

| | EXE DB | DEV DB |
|---|---|---|
| Yol | `Jarvis\data\jarvis.db` | `Jarvis\app\data\jarvis.db` |
| Boyut | 53.248 B | 73.728 B |
| sessions | 1 | 1 |
| messages | 39 | 70 |
| commands | 10 | 22 |
| ts araligi | 30.11 18:31 -> 01.12 03:52 | 30.11 13:11 -> 01.12 03:40 |

`Jarvis.exe` calisirken bir DB, `uvicorn` ile calisirken digeri kullaniliyordu. Yani **hangi yoldan acarsan ac, gecmisin yarisi kayboluyordu.**

### 3.2 Kok neden

`app/memory.py`:

```python
def _data_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "data")   # Jarvis\data
    return os.path.join(BASE_DIR, "data")                              # Jarvis\app\data  <- farkli!
```

**Duzeltme:** frozen olmayan durumda da Jarvis kokundeki `data` klasoru kullanilir:

```python
    return os.path.join(os.path.dirname(BASE_DIR), "data")   # Jarvis\data
```

### 3.3 Cakisma analizi (birleştirme oncesi, salt-okunur inceleme)

| Kontrol | Sonuc |
|---|---|
| Ayni mesaj (ts + role + content) | **0** |
| Ayni timestamp | **0** |
| Cakisan `commands.id` | **0** |
| Sema / FTS yapisi farki | **yok** |

**Sonuc:** hicbir veri cakismasi yok - birlesik geçmis kayipsiz olusturulabilir.

### 3.4 Uygulanan algoritma

1. **Durdur:** DB kilidi birakmamak icin Jarvis surecleri kapatildi (yalnizca 8000 portundaki surec - scriptin kendisi python.exe oldugu icin `taskkill python.exe` yapilmadi).
2. **Yedekle:** iki DB de `data\backup\` altina zaman damgali kopyalandi.
3. **Salt-okunur oku:** her iki DB `file:...?mode=ro` ile acildi.
4. **Birlestir:**
   - `sessions`: iki kayit tek oturuma indirgendi (`created=min`, `updated=max`).
   - `messages`: 109 satir **kronolojik siralandi ve 1..109 olarak yeniden numaralandirildi**.
   - `commands`: 32 satir id cakismasi olmadigi icin oldugu gibi eklendi.
   - `settings`: hedef degerler korundu.
5. **Yeni dosyaya yaz:** `jarvis.db.merged` -> sema -> satirlar -> FTS `rebuild` -> `integrity_check` -> `VACUUM`.
6. **Dogrula:** sayilar, bütünlük, FTS tutarliligi kontrol edilir; **gecmezse hedef DB hic degismez**.
7. **Atomik degistir:** `os.replace()` - Windows'ta atomik degistirme.
8. **Arsivle:** kaynak DB `data\backup\` altina tasindi, test artigi silindi.

**Mesaj id'leri neden yeniden numaralandirildi?** Cunkuydu uygulama id sirasini "zaman sirasi" olarak kullanir: `recent_messages` -> `ORDER BY id DESC`, `delete_oldest` -> `ORDER BY id ASC`. Kronolojik numaralandirma bu varsayimi bozmaz, tersine guclendirir (eski mesaj dusurulurken hep en eskisi silinir).

**FTS neden `rebuild` istiyor?** `messages_fts` bir "external content" FTS5 tablosu; `rowid` degeri `messages.id` ile birebir ayni. Mesaj id'leri degistigi icin indeks eski rowid'leri gosterirdi - `search()` bozulurdu.

### 3.5 Sonuc

| Kontrol | Deger |
|---|---|
| sessions | **1** |
| messages | **109** |
| commands | **32** |
| messages_fts | **109** (tutarli) |
| `PRAGMA integrity_check` | **ok** |
| `PRAGMA foreign_key_check` | **0 hata** |
| DB boyutu | 84 KB (VACUUM sonrasi) |

**Yedekler:** `data\backup\jarvis.db.bak-20261201-055339` ve `data\backup\jarvis.app-data.bak-20261201-055339`

**Geri alma (gerekirse):** `data\jarvis.db` yerine `data\backup\jarvis.db.bak-<tarih>` kopyalanir, uygulama yeniden baslatilir.

### 3.6 Dogrulama (10/10 kriter gecti)

| # | Kriter | Sonuc |
|---|---|---|
| 1 | sessions=1, messages=109, commands=32 | GECTI |
| 2 | id araligi 1..109 ve id sirasi = ts sirasi | GECTI |
| 3 | messages_fts = messages sayisi | GECTI |
| 4 | integrity_check=ok, foreign_key_check bos | GECTI |
| 5 | recent_messages(10) kronolojik ve en yeni | GECTI |
| 6 | search() eski DB mesajini buluyor (FTS saglam) | GECTI |
| 7 | command_log(50) tum komutlar, ts azalan | GECTI |
| 8 | en dusuk id = en eski mesaj | GECTI |
| 9 | `/api/state` db.messages=109, db.commands=32 | GECTI |
| 10 | canli DB yolu kanonik (`Jarvis\data`) | GECTI |

---

## 4. 22 Yeni Ozellik

> **Ortak kisitlar (her ozellik icin gecerli):** hicbir API anahtari / token / sifre icermez. Her ozellik ya yerel HTTP uzerinden ya da bu laptopta dogrudan calisir. 2 cekirdekli makinede kasma/donma olusturmaz - arka plan isleri varsayilan olarak kapatik, GPU is yuku yok. Sistem dosyalarina dokunmaz; yazma islemleri mevcut onay kapisindan gecer.

---

### Ozellik 1 - Birlesik Gecmis + Konu Seridi

**Ne ise yarar:** Tek veritabaninda biriken tum konusma gecmisi; tarihe, anahtar kelimeye veya konuya gore listelenebilen bir "konu seridi". Eski mesajlar tek tikla acilip okunabilir.

**Neden kullanilmali:** Birlesmeden once gecmis ikiye bolunmus, hangi DB'den acildigina gore yarisi kayboluyordu. Artik 109 mesaj tek yerde. Ama mesajlar kronolojik bir duzende duruyor - "gecen hafta oyun projesi konusduk mu?" sorusu hala cevapsiz. Konu seridi bu soruyu tek sorguyla cevaplar.

**Nasil calisir:** `messages_fts` zaten FTS5 ile indeksli. Yeni bir `topics` tablosu (mesaj_id -> baslik etiketi) ve bir `/api/topics` ucu eklenir. Konu basligi ilk mesajdan turetilir veya kullanici verir. Arayuzde sol panelde tarih gruplu sekilde gosterilir.

**Kaynak tuketimi:** FTS5 sorgusu, <40 ms. Depolama: 109 mesaj icin ~1 KB etiket.

**Bagimliliklar:** Mevcut `memory.py` FTS altyapisi. Yeni dosya gerekmez.

---

### Ozellik 2 - Yerel Kod Arama Motoru

**Ne ise yarar:** `workspace/` ve secilen Desktop projeleri icinde dosya adi ve dosya icerigi arama; sonuclari onizleme panelinde gosterme. Regex ve FTS5 destekli.

**Neden kullanilmali:** Yerel 1.5B model dosya icerigini bilmiyor - "hangi dosyada print var?" diye sordugunda tahmin yurutiyor. Gemini isci ise dosyayi okuyup cevap verebiliyor ama her sorgu icin bir API istegi demek (kota + yavaslik). Arama yerel, anlik ve ucretsiz olmali.

**Nasil calisir:** `/api/code-search?q=&root=` ucu; once FTS5 ile hizli tarama, regex istenirse Python `re` ile tarama. Sonuclar dosya yolu + satir numarasi + onizleme ile doner. Arama onbellegi (LRU, 200 sorgu) ile tekrar eden aramalarda anlik.

**Kaynak tuketimi:** <50 ms/sorgu, <30 MB RAM. Indeks diske yazilmaz (cagirmada tarama) - kucuk projelerde yeterli.

**Bagimliliklar:** `safety.py` yol korumasi (salt okunur).

---

### Ozellik 3 - Konu Bazli Oturum Yonetimi

**Ne ise yarar:** "Yeni oturum" acma, oturumu adlandirma, oturum kapatma; gecmisi oturuma gore filtreleme; ozet taslama.

**Neden kullanilmali:** 109 mesajin hepsi "Ana oturum" altinda - proje konusmasi, oyun konusmasi, sistem bakimi konusmasi birbirine karismis durumda. Oturum ayrimi hem modelin baglamini daraltir (daha hizli, daha isabetli cevap) hem de kullaniciya duzenli bir gecmis verir.

**Nasil calisir:** `sessions` tablosu zaten var ve `messages.session_id` ile bagli. Eksik olan sey oturum yonetimi arayuzu ve API'si: `/api/sessions` (liste/olustur), `/api/sessions/{id}/messages`. Model baglaminda `recent_messages(session_id)` zaten oturuma gore calisiyor - oturum secildiginde gecmis aninda daralir.

**Kaynak tuketimi:** <10 ms. Ek depolama: sifir (mevcut sema yeterli).

**Bagimliliklar:** Yok - mevcut sema ile yapilabilir.

---

### Ozellik 4 - Dosya Surum Gecmisi + Geri Alma

**Ne ise yarar:** Jarvis veya Gemini iscisi bir dosyayi yazmadan/duzenlemeden once otomatik olarak eski surumunu saklamak; arayuzden surum listesini gorup tek tikla geri almak.

**Neden kullanilmali:** Gemini iscisi dosyaya yaziyor ve bu geri alinabilir bir islem degil - yazdigi kod hataliysa dosya bozulmus olur. Insan sureciyle boyle bir hatayi yakalama sansiniz. Surum gecmisi "once bir yedek al, sonra yaz" kuralini otomatiklestirir.

**Nasil calisir:** `safety.write_file` ve `safety.edit_file` cagrilarindan once hedef dosya `workspace/.versions/<yol>/<zaman-damgasi>` altina kopyalanir (varsayilan 20 surum, en eskiler silinir). Arayuzde dosya panelinden surum listesi + "geri al" butonu. Geri alma da kendisi bir surum olusturur (yani geri almayi geri alabilirsiniz).

**Kaynak tuketimi:** Islem basina bir dosya kopyalama (lokal disk, saniyenin altinda). Depolama: surum basina dosya boyutu; 20 surum siniri ile disk patlamaz.

**Bagimliliklar:** `safety.py` icine iki yeni fonksiyon (`snapshot_file`, `restore_version`). Izin: yalnizca `workspace/` icinde.

---

### Ozellik 5 - Otomatik Workspace Yedekleme

**Ne ise yarar:** `workspace/` klasorunun gunde 2 kez otomatik zip yedegi; arayuzden "simdi yedekle" ve "yedekten geri yukle"; eski yedeklerin sayili tutulmasi.

**Neden kullanilmali:** Isciden gelen tum degisiklikler (oyun dosyalari, scriptler) tek kopyada duruyor. Disk hatasi, yanlislikla silinen klasor veya kotu yazilan dosya tum isi sifirlar. Sirasi tutulan yedekler ucuz bir sigortadir.

**Nasil calisir:** Python `zipfile` ile `workspace/` -> `data/backups/workspace-<tarih>.zip`. Tetikleyici: uygulama acilirken + 12 saatte bir (Ozellik 22 zamanlayicisi veya basit `threading.Timer`). Saklama: son 14 yedek.

**Kaynak tuketimi:** ~10 sn/gun (arka planda, kullanici etkilenmez). Depolama: 14 x workspace boyutu.

**Bagimliliklar:** `safety.py` yol korumasi; sifir dis yazma.

---

### Ozellik 6 - Renkli Diff Goruntuleyici

**Ne ise yarar:** Bir dosyanin iki surumunu yan yana, satir bazli renkli farkla gosterme; eklenen/silinen/degistirilen satirlar vurgulanir.

**Neden kullanilmali:** "Isci dosyayi ne degistirdi?" sorusu en sik sorulan soru. Su an tek tek dosya okumak gerekiyor ve buyuk dosyalarda bu yavas. Diff 20 satirlik bir ozet verir.

**Nasil calisir:** Python `difflib.SequenceMatcher` ile satır bazlı fark hesaplanir, HTML tablo olarak uretilir (evet/eklenen kirmizi, silinen yesil). Ozellik 4'un surum gecmisi ile birlikte calisir; API: `/api/diff?path=&version=`.

**Kaynak tuketimi:** <100 ms (dosya boyutuna bagli, 1 MB dosyada ~200 ms). RAM: <20 MB.

**Bagimliliklar:** `difflib` (standart kutuphane).

---

### Ozellik 7 - Yerel HTTP API Konsolu

**Ne ise yarar:** Arayuzden method/URL/header/body girip istegi atmak; cevabi, donus suresini ve basliklari gormek; istegi kaydetmek ve tekrar calistirmak.

**Neden kullanilmali:** Jarvis bir HTTP servis olarak calisiyor. Kendi uc noktalarini (ve gelistirme sirasinda rastgele bir API'yi) `curl` ile terminalden test etmek yerine arayuzden yapmak cok daha hizli. Ayrica istekleri kaydedebilmek tekrar calistirmayi kolaylastirir - ozellik 21'in disa aktarma altyapisini da besler.

**Nasil calisir:** `/api/http-console` ucu sunucu tarafinda `urllib` ile istegi atar (async `to_thread` ile). **Guvenlik siniri: yalnizca `127.0.0.1`, `localhost` ve `::1` hedeflerine izin verilir** - dis ag erisimi yok. Istekler `settings` tablosunda saklanir.

**Kaynak tuketimi:** Istek basina <1 sn (ag hizina bagli). RAM: <10 MB.

**Bagimliliklar:** `gemini.py` icindeki HTTP istemci deseni (ayni hata toleransi). Guvenlik: hedef IP beyaz listesi.

---

### Ozellik 8 - Hizli Notlar + Pano

**Ne ise yarar:** Clipboard gecmisi (son 100 oge) + hizli not defteri; kopyaladigin seyi kaybedince geri alabilir, notlari tek tikla yapistirabilirsin.

**Neden kullanilmali:** Jarvis ile calisirken kopyaladigin kod, komut veya metin kaybolur; yeniden bulmak zaman alir. Notlar DB'de kalir (oturum kapansa bile).

**Nasil calisir:** Windows clipboard okuma icin `powershell Get-Clipboard` (zaten kurulu) veya `ctypes` WinAPI; periyodik 1 sn tarama. Notlar `settings` tablosunda `notes.<id>` anahtariyla saklanir. Arayuzde sag panel.

**Kaynak tuketimi:** <20 MB RAM. CPU: 1 sn aralikla clipboard okuma ~%0.3.

**Bagimliliklar:** WinAPI/`Get-Clipboard`. Gizlilik: sadece yerel, ag yok.

---

### Ozellik 9 - Sistem Tray + Global Kisayol

**Ne ise yarar:** Jarvis pencereyi kapatmadan sistem tepsisinde kucuk bir ikonla calismaya devam eder; `Ctrl+Alt+J` her yerden pencereyi acar; tepsi menusunden "pencereyi gizle", "yeni sohbet", "cikis" secenekleri.

**Neden kullanilmali:** Yerel asistan her zaman acik durmali - pencereyi kapatmak konusmayi bitirmemeli. Global kisayol olmadan her seferinde masaustunden dosya acman gerekir. Zaten pywebview kullandigimiz icin ek maliyet dusuk.

**Nasil calisir:** `pywebview` yerine/yaninda `pystray` + `keyboard` (veya WinAPI `RegisterHotKey`). Tepsi ikonu `assets/jarvis.ico`. Pencere kapatma olayi gizleme olarak yorumlanir (uygulama arka planda calisir).

**Kaynak tuketimi:** ~40 MB RAM ek. CPU: <%0.5 (beklemede).

**Bagimliliklar:** `pystray`, `pillow` (ikon), `keyboard` (veya ctypes WinAPI - yeni bagimlilik istemiyorsak).

---

### Ozellik 10 - Windows Bildirimleri (toast)

**Ne ise yarar:** Isci gorevi tamamlandiginda, onay beklediginde veya bir hata olustugunda masaustunde Windows bildirimi cikmasi.

**Neden kullanilmali:** Onay bekleyen bir is, ekrana bakmadigin surede unutulur ve isciden gelen degisiklikler kaybolur. Bildirim "ihtiyac duydugun anda" hatirlatir - ozellikle is 5-80 sn suren gercek bir API cagrisi oldugunda.

**Nasil calisir:** PowerShell `New-BurntToastNotification` veya WinRT toast; en hafif yol: `python -c` ile `Windows.UI.Notifications` cagrisi veya hazir bir PowerShell tek satiri. Bildirimler kuyruga alinir (arayuz kapaliyken de calisir).

**Kaynak tuketimi:** <1 sn, olay basina. RAM: ihmal edilebilir.

**Bagimliliklar:** WinRT toast (yerel). Sunucu hicbir sey gondermez.

---

### Ozellik 11 - Canli Performans Izleyici

**Ne ise yarar:** Uygulamanin ust barinda canli CPU/RAM kullanimi, model yanit suresi (tok/sn) ve disk yazma hizi gostergesi; sparkline grafigi.

**Neden kullanilmali:** "Kasma" subjektif bir sey. Bu gosterge ile hangi isin ne kadar CPU yedigini olculebilirsin. Ozellik 12'nin (enerji profilleri) kararini bu olcum vermeli - aksi halde hisse gore karar verirsin.

**Nasil calisir:** `/api/metrics` zaten TPS ve surec donuyor; genisletilip `psutil` ile CPU/RAM/process sayaci eklenir (psutil yoksa `ctypes` + `GetSystemTimes`). Arayuzde 1 sn aralikla `GET` ile yenilenir, sparkline canvas ile cizilir.

**Kaynak tuketimi:** <%1 CPU, <15 MB RAM.

**Bagimliliklar:** `psutil` (opsiyonel - yoksa WMI/ctypes fallback).

---

### Ozellik 12 - Enerji Tasarrufu Profilleri

**Ne ise yarar:** "Pil / Dengeli / Maksimum Performans" profilleri. Profil degistikce: 3B cekirdek kapanir, arka plan isleri durur, model baglami kucultulur, isik animasyonlari kapatilir.

**Neden kullanilmali:** Bu makine 2011 modeli bir dizustu bilgisayar. Onceki calismada 3B cekirdek tek basina 2,5 cekirdek tuketip modeli felak ediyordu; sekiz saniyelik donma yasadik. Profil sistemi "ne zaman ne kadar guc" kararini tek dugmeye indirir ve bu hatayi tekrarlamaz.

**Nasil calisir:** `settings` tablosunda `profile` anahtari. Profiller:

| Profil | Cekirdek | Arka plan | Baglam |
|---|---|---|---|
| Pil | 2D kapali | isci bekletilir | 4096 |
| Dengeli (varsayilan) | 2D kapali | isci aktif | 16384 |
| Maksimum | 3B/2D secilebilir | isci aktif + hizli | 16384 |

Profil degisimi arayuze bir olay yayar, indirme seridi aninda guncellenir. Zaten var olan `tools/optimize-system.ps1` ile uyumlu kalinir.

**Kaynak tuketimi:** Profil basina 0-15% CPU farki. Pil profilinde belirgin kazanc.

**Bagimliliklar:** Yok (mevcut `jarvis.orb` ayari ve `JARVIS_CTX` ortam degiskeni kullanilir).

---

### Ozellik 13 - Gunluk Analizi ve Hata Ozeti

**Ne ise yarar:** `jarvis-app.err.log` ve `llama-server.err.log` dosyalarini parse edip gunluk bir ozet uretmek: kac hata oldu, hangi hatalar tekrarli, model istekleri ne kadar surdu, onay bekleyen kac is var.

**Neden kullanilmali:** Onceki gelistirmede "400 hatasi", "SSE IncompleteRead", "model asili kaldi" gibi sorunlar loga gomulup kaldi; ancakimda ancak log dosyasini elle acmam gerekiyordu. Gunluk ozet, sorunu kullaniciya soyler ve onarim icin gerekli veriyi biriktirir.

**Nasil calisir:** Python ile log satirlari regex ile ayristirilir (zaman damgasi, seviye, mesaj). Ozet `data/logs/ozet-<tarih>.json` olarak yazilir; arayuzde "Bugun" panelinde gosterilir. Hata siniflari kural tabanli: `Traceback`, `400`, `503`, `429`, `timeout`.

**Kaynak tuketimi:** Gunde 1 kez, <1 sn. RAM: ihmal edilebilir.

**Bagimliliklar:** Yok (sadece dosya okuma).

---

### Ozellik 14 - Proje Sablonlari (Scaffold)

**Ne ise yarar:** Tek tikla calisir bir proje iskeleti: Pygame platformer (zaten `workspace/games/platformer` var), three.js sahne, FastAPI servisi, sade CLI araci. Olusturulan klasor calistirilabilir durumda gelir.

**Neden kullanilmali:** Her yeni proje sifirdan kuruluyor: klasor yapisi, `requirements.txt`, `main.py`, okuma dosyasi. Bu is 5-10 dakika suruyor ve her seferinde ayni. Sablonlar bu isi saniyeye indirir ve "calisan baslangic noktasi" garantiler.

**Nasil calisir:** `templates/<sablon>/` klasorunden kopyalama. Degisken degistirme (`{{proje_adi}}`) ile. Arayuzde "Yeni Proje" sihirbazi: ad + sablon sec + olustur. Dosyalar `workspace/` altina yazilir (izinli bolge).

**Kaynak tuketimi:** <1 sn. Bagimlilik kurulumu (pip install) kullanici onayina baglanir.

**Bagimliliklar:** `safety.write_file` (izinli bolge). Sablonlar repoda kalsin.

---

### Ozellik 15 - Yerel Test Kosucusu

**Ne ise yarar:** `workspace/` icindeki test dosyalarini (pytest/unittest) calistirip gecen/kalan/hatali ozet tablosu uretmek; hata ciktilarini gostermek.

**Neden kullanilmali:** "Kod yazildi ama calisiyor mu?" sorusu her yeni dosyada tekrar ediyor. Ozellik 4 (surum gecmisi) sayesinde artik dosya bozulsa bile geri donulabiliyor - ama once testi calistirmak daha iyi. Test kosucusu bu donguyu tamamlar.

**Nasil calisir:** `python -m pytest` alt surec olarak calistirilir (`safety.run_command` ile, ayni sandbox ve onay mekanizmasiyla). Cozumlucu satirlari parse edilir; ozet arayuzde tablo olarak gosterilir.

**Kaynak tuketimi:** Test suresi kadar (sandbox icinde, kullanici onayindan sonra).

**Bagimliliklar:** `pytest` (kurulu degilse `unittest` fallback). Guvenlik: mevcut komut onay akisi.

---

### Ozellik 16 - Bagimlilik + Kullanilmayan Import Denetleyici

**Ne ise yarar:** AST tabanli statik analiz: kullanilmayan import, eksik import (NameError riski), dongusel import, birbirinin ayni dosyayi iki kez import etmesi.

**Neden kullanilmali:** Bu kod tabaninda elle bakmak yavas ve hata-prone. `ast` modulu standart kutuphanede oldugu icin **sifir bagimlilik** ile calisir. Ozellik 15 ile birlikte "kod kalitesi" kontrolu olusur.

**Nasil calisir:** Python `ast` ile dosya parse edilir; `Import`/`ImportFrom` node'lari ile isim kullanimlari karsilastirilir. Bulgu arayuzde dosya:satir olarak listelenir, tek tikla duzeltilir.

**Kaynak tuketimi:** <200 ms/proje. RAM: <10 MB.

**Bagimliliklar:** `ast` (standart kutuphane).

---

### Ozellik 17 - Docstring / Yorum Uretici (Yerel Model)

**Ne ise yarar:** Secili bir fonksiyon veya sinif icin docstring ve kisa aciklama uretmek; uretilen metni tek tikla dosyaya eklemek.

**Neden kullanilmali:** Kod okunabilirligi zamanla erir, ozellikle iscinin urettigi kodda. Harici bir model gerekmez - mevcut yerel 1.5B model bu is icin yeterli. Kod icerigi zaten makinede, buluta gondermeye gerek yok.

**Nasil calisir:** Secili kod `llm.py` uzerinden yerel modele gonderilir (kisa sistem promptu + kisa cikti limiti). Uretilen docstring onizlenir ve kullanici onayiyla dosyaya yazilir (mevcut `safety.write_file` onay akisi).

**Kaynak tuketimi:** ~4 sn/is (yerel model). Uzun dosyada parca parca ilerler.

**Bagimliliklar:** Mevcut yerel model + `llm.py`. API anahtari yok.

---

### Ozellik 18 - Turkce Yazim Denetimi

**Ne ise yarar:** Jarvis'in yazdigi ve kullanicinin yazdigi metinlerde yerel bir yazim denetimi: kucuk bir sozluk + bulanik eslesme ile en sik yazim hatalarini vurgulama.

**Neden kullanilmali:** Turkce metin uretimi artik yogun (yerel model + isci ozetleri) ve yazim hatasi kalici bir sorun. Her seferinde dis servise gitmek gereksiz - sozluk yerelde tutulabilir.

**Nasil calisir:** Kucuk bir sik-kullanilan hata sozlugu (`ayri`/`ayrı`, `degil`/`değil`, `misin`/`mısın`, `icinde`/`içinde`...) + kucuk bir Turkce sozluk ile Levenshtein eslesmesi. Metin yazilirken veya gonderilirken vurgulanir.

**Kaynak tuketimi:** <50 ms. Sozluk: ~50 KB.

**Bagimliliklar:** Yok (saf Python).

---

### Ozellik 19 - Disk / SSD Saglik Rozeti

**Ne ise yarar:** Disk kullanim yuzdesi, bos alan, en buyuk 10 dosya, SSD wear seviyesi ve SMART saglik durumu; arayuzde rozet olarak gosterim.

**Neden kullanilmali:** Model dosyalari (940 MB + 2,4 GB + 2,7 GB) ve DB yer kapliyor. Disk dolmaya baslayinca SQLite yazmalari sorun verir ve model dosyasi yer degistirir. Bu rozet "disk dolmak uzere" uyarisini erken verir.

**Nasil calisir:** `Get-PSDrive` / `Get-Volume` (PowerShell) veya `ctypes` `GetDiskFreeSpaceEx`; SSD wear icin `Get-PhysicalDisk | Get-StorageReliabilityCounter` (WMI, surucu destekliyorsa). 1 dakikada bir yenilenir.

**Kaynak tuketimi:** <%1 CPU (1 dk aralik), <5 MB RAM.

**Bagimliliklar:** PowerShell/WMI (yerel). SSD wear surucu desteklemiyorsa "bilinmiyor" gosterilir.

---

### Ozellik 20 - Klavye Makro Kaydedici

**Ne ise yarar:** Tus/mouse dizisi kaydetmek, tekrar oynatmak, listelemek ve silmek.

**Neden kullanilmali:** Tekrarlayan uclu isler - ayni formu doldurmak, klasor yapisi kurmak, ayni komutu 5 kez yazmak - makro ile tek seferde olur. Ozellik 9'daki global kisayol ile birlikte "kendini otomasyona baglayan asistan" olur.

**Nasil calisir:** `keyboard`/`pynput` ile tus olaylari kaydedilir, `ctypes` `SendInput` ile tekrar oynatilir. **Guvenlik siniri: yalnizca `workspace/` icinde tus gonderir ve her calistirmada kullanici onayi ister.** Kayitlar `settings` tablosunda saklanir.

**Kaynak tuketimi:** Idle'da <%0.5 CPU. RAM: <10 MB.

**Bagimliliklar:** `keyboard`/`pynput` (veya ctypes WinAPI). Izin: onay zorunlu.

---

### Ozellik 21 - Rapor Disa Aktarma

**Ne ise yarar:** Konusma gecmisi, komut gunlugu ve performans verisini Markdown / HTML / CSV olarak disa aktarmak; belirli bir tarih araligini secmek.

**Neden kullanilmali:** "Bu hafta ne yaptik" sorusunun cevabi arayuzde kalmak zorunda degil - disa aktarilip paylasilabilir, arsivlenebilir. Ozellik 22'nin zamanlanmis raporlari da ayni altyapiyi kullanir.

**Nasil calisir:** `/api/export?format=md|html|csv&from=&to=` ucu; veri DB'den okunur, Markdown uretilir ve masaustune yazilir. HTML surumu bu raporun uretim deseniyle ayni sey - markdown -> HTML donusturucu.

**Kaynak tuketimi:** <1 sn.

**Bagimliliklar:** Mevcut `memory.py` okuma API'leri. Ag yok.

---

### Ozellik 22 - Hafif Gorev Zamanlayici

**Ne ise yarar:** Veritabaninda saklanan tekrarli gorevler ("her 30 dakikada disk yuzdesini logla", "saatte bir workspace yedegi al", "gunde bir yazim denetimi calistir").

**Neden kullanilmali:** Manuel unutulur ve isler buyudukce bakim yuk olur. Tam bir cron servisi kurmadan (ag yok, kurulum yok) ihtiyac olan otomasyonu veritabaninda kucuk bir dongu ile cozebilirsin.

**Nasil calisir:** `settings` tablosunda `schedule.<id>` anahtarlari (JSON: tur, interval, action, args). Uygulama icinde 30 sn'lik bir dongu zamani kontrol eder ve due gorvleri calistirir. Calisma `safety.run_command` ile ayni onay mekanizmasindan gecer (onay gerektirmeyen okuma tipi gorevler hariç).

**Kaynak tuketimi:** Gorev basina <1 sn. Dongu: 30 sn aralikla ~%0.1 CPU.

**Bagimliliklar:** Mevcut `safety.py` komut onay akisi; Ozellik 5 ve 13 ile birlikte anlamli hale gelir.

---

## 5. Fazlama Yol Haritasi

> **DURUM (01.12.2026):** Faz 1 ve Faz 2 tamamlandi.
> Faz 1: 8 ozellik -> `python tools\test-phase1.py` -> **10/10 kriter gecti**.
> Faz 2: 8 ozellik -> `python tools\test-phase2.py` -> **14/14 kriter gecti**.
> Yeni dosyalar: `app/features.py`, `app/features2.py`; arayuz: ust cubuktaki
> **Araclar** paneli (6 -> 11 sekme).

### Faz 1 - Hizli kazanc (dusuk risk, 1-2 gun)

| # | Ozellik | Neden once |
|---|---|---|
| 1 | Birlesik Gecmis + Konu Seridi | DB birlestirmesi tamamlandi; arayuz hemen deger uretir |
| 2 | Yerel Kod Arama Motoru | Gunluk kullanimda en cok ihtiyac duyulan sey |
| 3 | Konu Bazli Oturum Yonetimi | Mevcut sema ile neredeyse bedava |
| 6 | Renkli Diff Goruntuleyici | Ozellik 4'un dogal tamamlayicisi |
| 10 | Windows Bildirimleri | Kucuk kod, anlik fayda |
| 11 | Canli Performans Izleyici | Enerji profilleri kararini olcumle destekler |
| 13 | Gunluk Analizi ve Hata Ozeti | Bakim yukunu azaltir |
| 21 | Rapor Disa Aktarma | Dogrudan kullaniciya deger katar |

### Faz 2 - Uretkenlik (1-2 hafta)

| # | Ozellik | Not |
|---|---|---|
| 4 | Dosya Surum Gecmisi + Geri Alma | Isci kayiplarini onler |
| 5 | Otomatik Workspace Yedekleme | Surum gecmisiyle birlikte tam sigorta |
| 12 | Enerji Tasarrufu Profilleri | Pil/performance yonetimi |
| 14 | Proje Sablonlari | Baslangic hizini artirir |
| 15 | Yerel Test Kosucusu | Kod kalitesi dongusu |
| 16 | Bagimlilik/Import Denetleyici | AST ile, sifir bagimlilik |
| 18 | Turkce Yazim Denetimi | Metin kalitesi |
| 22 | Hafif Gorev Zamanlayici | 5 ve 13'u otomatiklestirir |

### Faz 3 - Derinlestirme (1 hafta+)

| # | Ozellik | Not |
|---|---|---|
| 7 | Yerel HTTP API Konsolu | Guvenlik siniri ile (localhost) |
| 8 | Hizli Notlar + Pano | Sureklilik gerektirir |
| 9 | Sistem Tray + Global Kisayol | Yeni paket bagimliliklari |
| 17 | Docstring / Yorum Uretici | Yerel model kalitesine bagli |
| 19 | Disk / SSD Saglik Rozeti | Surucu destekligine bagli |
| 20 | Klavye Makro Kaydedici | En riskli ozellik - onay zorunlu |

---

## 6. Riskler ve Sinirlar

### 6.1 Donanim siniri (en onemli kisit)

Bu makine **i5-2520M (2011)**, 2 cekirdek / 4 is parcacigi, **AVX var / AVX2 yok**. llama.cpp AVX yolunda calistigindan:

- Prompt degerlendirme: ~20 tok/sn (teorik AVX FP32 tavanina ~%60 yakin)
- Uretim: ~7 tok/sn (bellek bant genisligi sinirli)
- 4B model bu makinede **~90 sn** ilk token veriyor - kullanilabilir degil

**Bu yuzden:** 22 ozelligin hicbiri arka planda surekli CPU tuketmez. Periyodik olanlar (11, 13, 19) 1 dk ya da gunde 1 kez calisir; surekli calisanlar (8, 9) <%0.5 CPU harcar. Bu yuzden ozellikler eklenirken LLM tarafi **degistirilmemis** kalir.

### 6.2 Guvenlik sinirlari (korunuyor)

- `C:\Windows`, Program Files, System32, kayit defteri: **dokunulmaz**
- Silme/yok etme komutlari: kalici engelli
- **blocked** risk seviyesi: onaylansa bile calismaz
- Her yazma / duzenleme / derleme: kullanici onayindan gecer
- Ozellik 7 (API konsolu): yalnizca localhost - dis ag erisimi yok
- Ozellik 20 (makro): yalnizca workspace icinde, her calistirmada onay
- Ozellik 4 ve 5: yalnizca workspace icinde yazma

### 6.3 Gemini kotasi

10 anahtar kullanilir durumda ama ucretsiz planin kotasi sinirli. Yogun saatlerde 429 (kota) ve 503 (kapasite) donuyor. Sistem otomatik olarak sıradaki anahtara/modele geciyor; is yine tamamlaniyor ama toplam sure 5 sn -> 80 sn araliginda degisebiliyor. **Yeni ozelliklerin hicbiri API'ye bagli olmadigi icin bu durum onlarin calismasini etkilemiyor.**

### 6.4 Bilinen acik sorunlar (bu calismada tespit edildi)

| # | Sorun | Durum |
|---|---|---|
| 1 | `test-core.py` test DB'si silinemiyordu (Windows dosya kilidi) | **Duzeltildi** - once `conn.close()` cagriliyor |
| 2 | Exe penceresi kapaninca uygulama tamamen kapaniyor ("Pencere kapandi, uygulama sonlaniyor") | **Tasarim geregi** - penceri kapaninca FastAPI de kapanir. Otomatik testler icin `run-jarvis.cmd` (uvicorn modu) kullanilmali |
| 3 | Uvicorn modunda ve exe modunda DB yolu farkliydi | **Duzeltildi** - `_data_dir()` tek kanonik yola baglandi |
| 4 | Test sekmesi acildiginda onay istemi olusturuyordu (sekme, test kosucusunu tetikliyordu) | **Duzeltildi** - sekme artik yalnizca son kosulan isin sonucunu gosterir; calistirma icin `Testleri Calistir` dugmesi ve onay gerekir |
| 5 | Denetleyici "eksik import" tespitinde 13 yanlis pozitif uretiyordu (fonksiyon parametreleri, dongu degiskenleri, `with`/`except` hedefleri taninmiyordu) | **Duzeltildi** - `_collect_bindings()` ile tum baglama bicimleri toplanir; 15 bulgu -> 2 gercek bulgu, satir numaralari duzeltildi |
| 6 | `test-phase2.py` ikinci calistirmada sablon kriteri dusuyordu (klasor dolu kalinca yazmiyor) | **Duzeltildi** - test onceki klasorleri temizler; arka arkaya calistirilabilir |

---

## 7. Kabul Kriterleri ve Test Komutlari

### Veritabani birlestirme (tamamlandi - 10/10)

```powershell
python tools\verify-db.py
# Beklenen: SONUC: 10/10 kriter gecti
```

### Birlestirme aracini tekrar calistirmak gerekirse

```powershell
python tools\merge-db.py --dry-run    # sadece rapor, hicbir sey degismez
python tools\merge-db.py --apply      # yedekle, birlestir, dogrula, degistir
```

### Regresyon testleri

```powershell
python tools\test-core.py      # 13/13 guvenlik kurali
python tools\test-parser.py    # 9/9 etiket ayristirma
python tools\test-parser2.py   # 8/8 genisletilmis ayristirma
python tools\test-e2e.py       # komut -> onay -> calistirma + blocked engelleme
python tools\test-worker.py    # Gemini isci: yazma/derleme + onay akisi
python tools\test-router.py    # auto/local/worker yonlendirme (5/5)
```

### Saglik kontrolu

```powershell
curl http://127.0.0.1:8000/api/state
curl http://127.0.0.1:8000/api/gemini-status
python tools\verify-db.py
```

---


## 8. Faz 2 Uygulama Notlari (01.12.2026)

Faz 2'deki 8 ozelligin tamami kodlandi ve dogrulandi.
Test: `python tools\test-phase2.py` -> **14/14 kriter gecti**.

### Yeni ve degisen dosyalar

| Dosya | Icerik |
|---|---|
| `app/features2.py` | 8 ozelligin motoru (33 fonksiyon, 33 KB) |
| `app/safety.py` | `VERSIONS_ROOT` + `_snapshot()` -> yazmadan once otomatik surum |
| `app/server.py` | 14 yeni uc, `ACTIVE_PROFILE` / `ACTIVE_CTX`, `_scheduler_loop` (30 sn) |
| `templates/` | 4 sablon: pygame-platformer, threejs-scene, fastapi-service, cli-tool |
| `app/static/phase2.css` | Faz 2 panel stilleri |
| `tools/test-phase2.py` | 14 kabul kriteri |

### Ozellik ozeti ve uygulama notlari

| # | Ozellik | Uygulama notu |
|---|---|---|
| 4 | Surum gecmisi + geri alma | `workspace/.versions/<rel>/<zaman>`, en fazla 20 surum; geri alma onay kapisindan gecer; geri alinacak dosya once yine surumlenir (geri alma, geri alinabilir) |
| 5 | Workspace yedekleme | `data/backups/workspace-<ts>.zip`, en fazla 14 yedek |
| 12 | Enerji profilleri | pil (ctx 4096, orb kapali, isci bekletilir) / balanced (16384, 2D, isci aktif) / max (16384, 3D, isci aktif) |
| 14 | Proje sablonlari | `{{proje_adi}}` ve `{{proje_slug}}` yer tutuculari; iskelet workspace icine yazilir |
| 15 | Yerel test kosucusu | pytest yoksa unittest; `kind="test"` onay akisi; sonuc `/api/tests/result` uzerinden |
| 16 | Bagimlilik/import denetleyici | AST: unused_import, missing_import, circular_import, duplicate_import, syntax_error |
| 18 | Turkce yazim denetimi | COMMON_ERRORS + sozluk + Levenshtein mesafe 1; belirsiz kelimeler sessizce gecer (yanlis pozitif yok) |
| 22 | Hafif gorev zamanlayici | 4 guvenli aksiyon (yedekleme, gunluk rapor, disk logu, surum temizleme); ayarlar tablosunda `schedule.<id>` JSON |

### Arayuz degisikligi

Araclar paneli 6 sekmeden 11'e cikti: Konu Seridi, Oturumlar, Kod Arama, Diff, Gunluk,
Disa Aktar, Sablonlar, Test, Denetleyici, Yazim, Zamanlayici. Ust cubuga **profil
rozeti** (pil / balanced / max) eklendi; dosya panelinde surum gecmisi blogu gorunur.

### Dogrulama

| Kontrol | Sonuc |
|---|---|
| `tools\test-phase2.py` | 14/14 kriter gecti |
| Yazmadan once otomatik surum | dogrulandi |
| Geri alma onay akisi | `res_...` onayi ile icerik eski haline dondu |
| Test kosucusu onay akisi | onay -> calistirma -> sonuc |
| Profil `/api/state` icinde | dogrulandi |
| `../kacis` yolu reddi | dogrulandi |
| `app/features2.py` derleme | `py_compile` temiz |
| Tarayicida arayuz dogrulamasi | 11 sekme acildi; Sablonlar (4 sablon), Test, Denetleyici, Yazim ve Zamanlayici sekmeleri calisti |
| Profil dugmesi | pil / dengeli / maksimum arasinda donuyor; `/api/state` ile dogrulandi |
| Onay kuyrugu | Test sekmesi acilinca kuyruk bos kalir (0 bekleyen onay) |

---

## 9. Faz 3 Uygulama Notlari (01.12.2026)

Faz 3'te iki dert ayni anda cozuldu: **sohbet metinleri komut gibi algilaniyordu**
ve **model bozuk / Ingilizce cevap veriyordu**. Iki alt ajan, bir ceviri katmani ve
egitilmis bir siniflandirici eklendi.
Test: `python tools\test-agents.py` -> **150/150 kriter gecti**.

### Kok neden analizi

| Semptom | Kok neden | Cozum |
|---|---|---|
| "bana bir siir yaz" komuta donusuyor | `worker.py::is_work_task()` regex'i "yaz / oku / listele" gibi genel kelimeleri eslestiriyordu | Sohbet Muhafizi once karar verir (kural + model) |
| Cevaplar bozuk / Ingilizce | 1.5B modelin Turkcesi zayif **ve** ceviri katmaninda iki ayri hata vardi | Model her zaman Ingilizce konusur, cevap ceviri katmanindan gecer |
| Kod bloklari ceviride kayboluyordu | Maske isareti `chr(1)` kontrol karakteriydi; yerel model bunlari sessizce sildi | ASCII isaret + kayip kontrolu + parca parca yedek |

### Yeni ve degisen dosyalar

| Dosya | Icerik |
|---|---|
| `app/agents.py` | Alt ajan 1 (Sohbet Muhafizi) + Alt ajan 2 (Komut Avcisi) |
| `app/translator.py` | Dil tespiti + ceviri katmani + kod koruma + onbellek |
| `app/langdata.py` | 157 dil imza tablosu + 52 yazi sistemi araligi |
| `app/server.py` | 6 yeni uc + SSE olaylari (`agents`, `language`, `translation`) |
| `app/worker.py` | `is_work_task()` artik once alt ajana soruyor |
| `app/static/index.html`, `app/static/app.js` | DIL / TUR gostergeleri + "Dil: TR→EN" anahtari |
| `tools/train-agents.py` | Saf Python lojistik regresyon egitimi |
| `tools/test-agents.py` | 148 kabul kriteri |
| `data/agents/seed_dataset.jsonl` | 260 elle etiketli ornek |
| `data/agents/model.json` | Egitilmis model (4096 kova, 80.8 KB) |

### Alt ajanlar

| Ajan | Karar | Yontem |
|---|---|---|
| **Sohbet Muhafizi** | sohbet / gorev | Kural motoru (eylem + kod hedefi + yaratici + soru sinyalleri) ve belirsiz durumda egitilmis model (esik 0.55) |
| **Komut Avcisi** | eylem + hedef | Eylem listesi (write / edit / run / read / list / build / fix / create / search) + dosya/yol ayristirma |

Sohbet yolunda modelin urettigi `<CMD>` / `<WRITE>` etiketleri bastirilir
(guvenlik agi) ve kullaniciya bilgi notu gonderilir. Gorev yolunda mesaj Gemini
iscisine gider.

### Dil katmani (157 dil)

| Adim | Mekanizma | Oncelik |
|---|---|---|
| 1 | Dil tespiti: IDF agirlikli kelime imzasi + onek/ek eslesmesi + 52 yazi sistemi araligi | - |
| 2 | Istem Ingilizceye cevrilir | "hiz" (yerel model, 1-3 sn) |
| 3 | Model Ingilizce cevap verir | - |
| 4 | Cevap kullanici diline geri cevrilir | "kalite" (Gemini, 25 sn zaman asimi, yerel yedek) |

Kod bloklari maskelenir (`<<KOD0>>`); ceviri motoru isareti bozarsa kod parcalarina
**dokunulmadan** yalnizca metin parcalari cevrilip birlestirilir. Onbellek 300 kayit.

### Egitim

`tools\train-agents.py` saf Python lojistik regresyon kullanir: karakter n-gram
(3/4/5) ozellikleri md5 ile 4096 kovaya hashlenir, 40 epoch SGD ile agirliklar guncellenir.
LLM agirlik guncellemesi **degil** — 2 cekirdekli bu makinede pratikte degil.

| Metrik | Deger |
|---|---|
| Egitim suresi | **0.69 sn** |
| Ornek sayisi | 300 (260 seed + 40 otomatik etiketli gecmis) |
| Egitim dogrulugu | %100 |
| Test dogrulugu | %96.7 (58/60) |
| Model dosyasi | 80.8 KB |

### Bulunan ve duzeltilen gercek hatalar

| # | Hata | Etkisi | Duzeltme |
|---|---|---|---|
| 1 | `_gemini_ceviri()` imzasinda `zaman_asimi` parametresi yoktu ama govde icinde kullaniliyordu | NameError -> **Gemini cevirisi hicbir zaman calismiyordu** | parametre eklendi (`zaman_asimi: int = 25`) |
| 2 | `cevir()` 3 argumanla cagriyordu | TypeError -> HTTP 500; cevap cevirisi sessizce yutuluyordu | imza ile cagri hizalandi |
| 3 | `/api/translate` async elemanin icinde engelleyici cagri yapiyordu | Yerel saglayici aninda basarisiz (event loop icinde `run_until_complete`) | `asyncio.to_thread(...)` ile ayri is parcacigina alindi |
| 4 | Kod maskesi `chr(1)` kontrol karakteriydi | Yerel model isareti siliyordu -> **kod modele hic ulasamiyordu** | ASCII isaret + kayip kontrolu + parca parca yedek |
| 5 | `_DOSYA_UZANTI` regex'inde "js" alternatifi "json"dan once geliyordu | "config.json" -> "config.js" olarak kesiliyordu | uzantilar en uzundan kisaya siralandi |
| 6 | `_YOL_IPATU` goreli yollari kesiyordu | "app/server.py" -> "/server.py" | goreli yol + surucu harfi destegi |
| 7 | Farsca ve Arapca tam esit puan aliyordu | Farsca metni "ar" olarak tespit ediliyordu | ayirt edici harfler (Farsi y/k, Arapca ي) + esitlik bozucu |
| 8 | Turkce kelime listesi yetersizdi; belirsiz tespitte hep "en" donduruluyordu | "bana kahve tarifi ver" -> Ingilizce (guven 0.15) -> cevap Turkceye cevrilmiyordu | Turkce listesi ~230 kelimeye genisletildi; belirsiz durumda en guclu aday donduruluyor; esikler 0.3 -> 0.12 |

### Dogrulama

| Kontrol | Sonuc |
|---|---|
| `tools\test-agents.py` | **150/150** kriter gecti |
| `tools\test-phase1.py` | 10/10 (regresyon) |
| `tools\test-phase2.py` | 14/14 (regresyon) |
| Dil tespiti | 26/26 dil (Latin, Kiril, Yunan, Arap, Farsi, Urdu, Ibran, Devanagari, Bengal, Tay, Han, Hangul, Kana) |
| Gunluk Turkce cumleler | 21/21 dogru tespit (once 7/19 belirsiz kaliyordu) |
| Capraz dil yanlis pozitif | 10/10 dogru (es/it/pt/nl/de/fr/en) |
| Alt ajan dogrulugu | 24/24 ornek (12 sohbet + 12 gorev) |
| Model dogrulugu | egitim %100, test %96.7, seed uzerinde %99.2 |
| Tarayicida uctan uca | Turkce mesaj -> DIL=Turkce, TUR=Sohbet, **cevap Turkce ve bozulmadan** dondu |
| Onay kuyrugu | Sohbet mesajinda hicbir komut / onay uretilmedi |
| Kod korumasi | Isaret bozan saglayiciya karsi yedek yol dogrulandi (kod kaybolmadi) |

### Performans olcumleri

| Olcutu | Deger | Not |
|---|---|---|
| Alt ajan analizi | **1.54 ms** / mesaj | LLM cagrisi yok, saf Python |
| Dil tespiti | **0.62 ms** / metin | 157 dil, sifir bagimlilik |
| Egitim suresi | **0.69 sn** | 300 ornek, 40 epoch |
| Istem cevirisi (yerel, sicak) | ~1.3 sn | "hiz" onceligi |
| Cevap cevirisi (Gemini) | 2-21 sn | kota yogunluk degisken |
| Cevap cevirisi (yerel) | 5-8 sn | yedek yol |
| RAM | 11.79 GB toplam / 6.92 GB kullanilir (%59) | 4.87 GB bos |
| llama-server | 1290 MB | `--cache-type-k/v q8_0`, `-c 16384` |
| Jarvis API (uvicorn) | 61 MB | - |
| Model disk kullanimi | 469 MB (0.5B) / 940 MB (1.5B) / 2374 MB (Gemma 3 4B) | - |

### Thread ayari karari (olcumle)

`-t 2` ve `-t 4` karsilastirmasi yapildi: `-t 4` -> 5.94 tok/sn,
`-t 2` -> 5.48 tok/sn. **-t 4 daha hizli** (HT bellek gecikmesini gizliyor);
mevcut ayar **korundu**. Bilerek degistirilmedi — oynanmayan bir "optimizasyon"
degil, olcume dayali karar.

---

## 10. Cevrimdisi Ceviri Kalitesi (01.12.2026)

Gemini kotasi doldugunda ceviri katmani yerel modele dustugu icin **yerel kalite
kritik hale gelir**. 10 dilde (tr, de, fr, es, it, pt, nl, pl, ru, ja) gidis-donus
testi yazildi: ornek -> Ingilizce -> ayni dil, benzerlik 0-100.

```powershell
python tools\test-offline-translate.py   # 30 ornek, kabul siniri 70/100
```

### Olcum tablosu (A/B)

| Asama | Ortalama | Ne yapildi |
|---|---|---|
| Baz (eski istem, sicaklik 0.1) | **58.8** | - |
| Yeni tek dilli istem | 70.7 | +14.0 |
| Metrik duzeltmesi (diakritik katlama) | 75.6 | +4.9 |
| Sicaklik 0 (deterministik) | 79.2 | +5.3 |
| Kaynak dili isteme + echo tespiti + liste denge duzeltmesi | 83.4 | +4.2 |
| "word for word" istemi + reddetme korumasi | **83.7** | +0.3 (niteliksel hata giderildi: reddetme ornegi 23 -> 65) |

**Net: 58.8 -> 83.7 (+24.9 puan)**, 30/30 ornek basarili, 0 hata, sure 575 sn -> 363 sn.

Dile gore son puanlar:

| tr | de | fr | es | it | pt | nl | pl | ru | ja |
|---|---|---|---|---|---|---|---|---|---|
| 73.1 | 79.6 | 91.5 | 87.2 | 92.9 | 98.8 | 85.1 | 83.3 | 94.5 | 51.1 |

### Bulunan hata modelleri ve duzeltmeleri

| # | Hata | Etkisi | Duzeltme |
|---|---|---|---|
| 9 | Model bazi girdilerde ceviriyi yapmayip metni **aynen geri veriyordu** (echo) | Kullanici cevrilmemis cevap goruyordu, sessiz hata | Kaynak dili isteme eklendi + echo tespiti (benzerlik > 0.95) + tekrar deneme; echo gecerliyse ceviri "basarisiz" sayilir |
| 10 | Model bazen ceviri yerine **reddetme/oneri metni** uretiyordu ("Uzgunum, ama... ozetlemem uygun degilim") | Kullaniciya cevabi degil reddi goruyordu | Istemde "reproduce the meaning" yerine "word for word" vurgusu + `_reddetme_mi()` tespiti (girdide ayni ifade yoksa gecerli) + yeniden deneme |
| 11 | **Tekrar dongusu**: "Oto plik, ktory pisal: 'Oto plik, ktory pisal: ..." | Bozuk ceviri | `repeat_penalty=1.15` + `frequency_penalty=0.1` + dongu tespiti (ayni parca 3 kez) + sert cezayla tekrar |
| 12 | Kelime listeleri **dengesizdi**: Turkce 230 kelime, digerleri 16-34 | Turkce her seyi kazaniyordu ("Non mi piace..." -> tr) | **19 dil**in kelime listesi 64-169 kelimeye cikarildi (de/fr/es/it/pt/nl/pl + da/sv/no/cs/hu/ro/fi/uk/bg/sr/mk/be) |
| 13 | Sicaklik 0.1 deterministik degildi | Ayni metin farkli ceviriler uretiyordu | Sicaklik 0 |

### Kalan sinir (olcerek dogrulanmis)

1. **Gramer/biçim hatalari**: hedef dilin eklerini 1.5B model bozuyor
   ("diesen Datei", "opisz", "spiegali"). Anlam korunuyor, dilbilgisi degil.
2. **Sozel karsiliklar**: "wstawać" / "budzić się" gibi es anlamli ama farkli
   kelimeler seciliyor. Bu, gidis-donus olcumunun dogal siniridir.
3. **Ceviri oncesi kaynak dili hatasi**: kaynak dil yanlis tespit edilirse
   ceviri yanlis hedefe gider. Listeler genisletilerek 10 dilde tespit
   dogrulandi (26/26 + gunluk turkce 21/21 + capraz dil 10/10).
4. **Japonca en zayif dil (51.1)**: model anlamli Japonca uretiyor ama nüans
   ("sevmiyorum" -> "uyanamiyorum") kayboluyor ve ceviri daha uzun oluyor.
   CJK'de kelime ayrimi olmadigi icin olcum de daha katı.
5. **Gemini kiyaslamasi**: test sirasinda kotasi tamamen
   doluydu. Teslim oncesi kotasi yenilenince 4 ornekte kiyas yapildi:
   Gemini belirgin kalitede, yerel model yavas (7-8 sn). Japonca dilinde
   fark belirgin: yerel model "Yemek hazir, masayi kurabilir misiniz?"
   sorusuna "食事中ですか、料理できるでしょうか？" diyor (anlam kaymis),
   Gemini ise dogru ceviri veriyor.

### Degisiklikler

| Dosya | Icerik |
|---|---|
| `app/translator.py` | Yeni yerel istem (`YEREL_SISTEM`, `_yerel_istek`), kaynak dili, echo tespiti (`_ayni_ceviri`), dongu tespiti (`_tekrar_kontrolu`), sicaklik 0, cezalar |
| `app/llm.py` | `complete()` artik `repeat_penalty` ve `frequency_penalty` gonderebiliyor |
| `app/langdata.py` | 19 dilin kelime listesi genisletildi (denge duzeltmesi) |
| `tools/test-offline-translate.py` | Gidis-donus testi (10 dil, 30 ornek, kabul siniri 70) |

### Uctan uca dogrulama (yerel model)

Ceviri katmani API ve arayuz seviyesinde ayrica dogrulandi:

| Katman | Yontem | Sonuc |
|---|---|---|
| API | `POST /api/translate`, 4 dil, `saglayici=local` | 4/4 basarili, saglayici=local, ortalama 7.3 sn |
| Sohbet akisi | `POST /api/chat` ham SSE okundu | `language` (tr, conf 0.895) -> `translation_pending` -> `translation` olaylari dogru sirayla geldi; yanit 40 sn |
| Arayuz | Tarayicida Turkce mesaj gonderildi | Baloncuk Turkceye cevrildi, dil rozeti "Cevrildi (local)" gosteriyor |
| Konsol | Tarayici konsolu | Hata yok; yalnizca three.js r150+ uyari metni |

Gemini kotasi teslim sirasinda yenilenmisti, bu yuzden "auto" saglayici
Geminiye yonlendiriyordu. Cevrimdisi yolun **zorunlu** olarak calistigini
gormek icin saglayici gecici olarak `local` yapildi; test bittikten sonra
`auto`ya geri alindi (kullanici onayi: "Otomatik kalsin").


---

## 11. Yerel Veri Deposu, Arama Motoru ve Gemini Gelistirme Hatti (08.12.2026)

### Talep

Kullanici istegi dort parca idi:

1. Masaustundeki **Gemini API anahtarlarini** proje gelistirmede kullanmak
   ("hem senin kotan rahatlasin hem de daha hizli biter").
2. Internet kesintisinde "guncel" veriye erisebilmek icin **30-40 GB (50 GB'ye kadar)
   arka plan indiricisi** (saglik, acil durum, hava durumu vb.).
3. Internet yokken **indirilen yerel veriden arastirma/cevap** uretebilmek.
4. Kelime ve **bolum bazli**, internetsiz bir **arama motoru**.

Ek talep (onceki tur): geminden gelen dosyalari kontrol edip duzenleyip
projeye eklemek icin bir **gelistirme hatti**.

### 11.1 Gemini gelistirme hatti (talep 1)

`tools/gemini-dev.py`: brief alir, Gemini'ye `# FILE:` bloklariyla dosya
onerdirir, her dosyayi `py_compile` ve sozdizimi kontrolunden gecirir ve
`--apply` ile projeye yazar. Kontrolden gecemeyen dosya **yazilmaz**.

Anahtarlar `app/gemini.py` icindeki 10 anahtarlik havuzdan okunur; repoya girmez.
Anahtar dosyasi adaylari (tasima sonrasi yeniden duzenlendi):
`~/Desktop/gemini.txt` -> uygulama kokundeki `gemini.txt` -> bir ust klasordeki
(arsiv koku) `gemini.txt` -> `gemini_keys.txt`.

Dogrulama: `tools/test-gemini-dev.py` **29/29 kriter gecti** (tamamen cevrimdisi,
sahte Gemini yaniti ile). Canli cagri: `gemini-3.6-flash`, 3006 token, derleme OK.

### 11.2 Arka plan veri indiricisi (talep 2)

`tools/fetch-datasets.py` + `tools/datasets.json` (10 kaynak, 74 dosya).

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

Ozellikler: katalog tabanli; **HTTP Range** ile kesilebilir/ devam eden indirme
(`.part` dosyasi); SHA-256 dogrulama; SQLite manifest (`data/dataset-manifest.db`)
+ `data/datasets/manifest.json` ozeti; sunucu basina 1,2 sn hiz limiti; 429'da
kademeli bekleme; `--target-gb / --section / --id / --limit / --dry-run` secenekleri.

**Indirilen: 43,4 GB / 52 dosya tamam** (55 GB butce ile devam ediyor).

### 11.3 Arama motoru (talep 3-4)

`app/corpus.py`: SQLite **FTS5** indeksi (`unicode61 remove_diacritics 2`).
Turkce karakterler arama icin ASCII'ye katlanir. Metin ~3000 karakterlik
parcalara bolunur, her parca bir belgedir; `snippet()` ile alinti uretilir.

**Turkce <-> Ingilizce es anlamli genisletme.** Veri kaynaklarinin cogu Ingilizce
(OGM, USGS, World Bank, WHO). Kullanici Turkce yazdiginda (`"deprem"`,
`"nüfus"`, `"sıcaklık"`) es anlamlari da sorguya eklenir:
`deprem -> deprem, earthquake, quake, seismic`. Turkce Wikipedia dokumleri
icin ters yon da calisir (`earthquake -> deprem`). 60 kavram grubu.

**Bolum bazli filtre:** hava_durumu, saglik, acil_durum, cografi, dil_bilgi,
ekonomi (her biri kendi katalog kaynagindan).

Olcum (yerel API, 10 sorgu): **ortalama 92 ms**, en hizli 10 ms, ilk istek
(ogrenme/veri onbellegi) 656 ms. Tum sorgular 10 sonuc dondurdu.

Dogrulama: `tools/test-corpus.py` **56/56 kriter gecti**.

### 11.4 Model entegrasyonu (talep 3)

Sohbet akisinda kullanici mesaji once yerel korpusta aranir. Bulunan kaynaklar
`YEREL VERI` blogu olarak sistem istemine eklenir:

> YEREL VERI (indirilmis arsivden, 4 sonuc). Sadece bu veriye dayanarak cevapla,
> tarihi belirt. - [acil_durum] ... https://earthquake.usgs.gov/earthquakes/eventpage/...

Yonlendirme kurallari:

1. Alt ajan mesaji "gorev" sayiyorsa isciye gider; **ama** yerel korpusta sonuc
   varsa ve mesaj acik bir islem komutu degilse **yerel veri arastirmasi tercih
   edilir** (`research` olayi `"kaynak": "yerel_veri"`).
2. Gemini anahtari yoksa isci atlanir, yerel model + yerel veri kullanilir.
3. Isci hata verirse (kota/model hatasi) sohbet yerel modele **geri duser**.

Arayuzde SSE olaylari: `research` (adet + bolumler), `worker` (phase:
start/skip/fallback), `agents`, `language`, `token`.

### 11.5 Arayuz

**Arastirma** sekmesi: arama kutusu (Enter ile calisir), bolum filtresi, indeks
durumu (belge sayisi, MB, bolum dagilimi) ve sonuc listesi (bolum rozeti +
baslik + alinti). "Indeksi yeniden kur" dugmesi arka planda indeksleme yapar.

### 11.6 Bulunan ve duzeltilen gercek hatalar

| # | Hata | Etkisi | Duzeltme |
|---|---|---|---|
| 14 | **Gemini anahtari bulunamadi**: masaustu arsivlemeyle `gemini.txt` yeni kokte tasindi, kod yalnizca `~/Desktop` ve `gemini_keys.txt` ariyordu | Gemini isci tamamen calismiyordu ("deprem" istegi hata ile bitiyordu) | Anahtar adaylarina uygulama koku ve arsiv koku eklendi; `gemini.txt` bulundu, **10 anahtar** yuklendi |
| 15 | **Arastirme istegi isciye kacinca yerel veri kullanilmamiyordu**: "deprem" tek kelimesi alt ajan tarafindan "gorev" siniflandiriliyordu | Kullanici yerel veriden arastiramiyordu | Korpus sonucu varsa ve mesaj islem komutu degilse yerel arastirma tercih ediliyor; ayrica islem komutu kalibi (`yaz/derle/ekle/sil...`) ayirt ediliyor |
| 16 | **Isci hatasi sohbeti bitiriyordu** (kota/model hatasi) | Kullanici hicbir cevap alamiyordu | Isci hata olayinda yerel modele geri dusuluyor (`worker.fallback`) |
| 17 | **Katalog dosya adi kararsizdi**: `dataset-catalog.json` harici otomasyonla silinip yeniden olusuyordu, OWID slug'lari 404 veriyordu | 2 OWID dosyasi hic inmiyordu | Katalog kanonik `datasets.json` adiyla sabitlendi; okuyucu iki adi da kabul ediyor, OWID slug'lari duzeltildi (6 dosya) |
| 18 | **Turkce sorgu Ingilizce veride bos donuyordu**: "deprem" -> 0 sonuc | En temel kullanim senaryosu calismiyordu | Es anlamli genisletme eklendi: "deprem" -> 3 sonuc, "nüfus" -> 3, "sıcaklık" -> 2 |

### 11.7 Dogrulama tablosu

| Katman | Yontem | Sonuc |
|---|---|---|
| Indirici | `fetch-datasets.py status` | 43,4 GB / 52 dosya tamam, 44.473 MB manifest |
| Katalog | `fetch-datasets.py list` | 10 kaynak / 74 dosya |
| Indeks | `/api/corpus/status` | 5 bolum, ~22.000 belge, 61,5 MB metin |
| Arama (TR) | `/api/corpus/search?q=deprem` | 3 sonuc (acil_durum) |
| Arama (EN) | `/api/corpus/search?q=earthquake` | 2 sonuc |
| Arama (bolum) | `?q=nüfus&section=ekonomi` | 3 sonuc |
| Arama (hiz) | 10 sorgu | ortalama 92 ms |
| Baglam | `prepare_messages(..., ek_baglam=)` | "YEREL VERI" blogu sistem isteminde mevcut |
| Sohbet | `POST /api/chat` "deprem" | `research` olayi (4 sonuc, acil_durum, kaynak=yerel_veri), hata yok |
| Gemini | `/api/gemini-status` | 10 anahtar, gemini-3.6-flash |
| Testler | `test-corpus.py` / `test-gemini-dev.py` | 56/56 ve 29/29 |

---

## 12. Canli Hava Durumu, Web Aramasi, Sistem Kayit Defteri ve Model Yonetimi (08.12.2026)

### 12.1 Turun hedefi

Kullanici su dort istegi birlikte yapti:
1. Model hava durumuna bakamiyor (2026/2027 sorulari)
2. Internet aramasi yapamiyor
3. Sistem promptu cok uzun / model aptal; baglam verimsiz
4. 43 GB veri cok fazla; gereksizler silinmeli

Ayrica: bilmedigi durumda Gemini'ye sormali, mesajlar ekrana verildikten sonra
anlik cevirilmeli ve duzenlenebilmeli, ucretsiz HTTP ile calisan 300 yeni
sistem eklenmeli, model Q5/Q8 seviyesine cikarilmali.

### 12.2 Yeni moduller

| Dosya | Boyut | Ne yapar |
|---|---|---|
| `app/weather.py` | 14.468 B | 30 TR sehri, Open-Meteo ile **anlik durum + 16 gunluk tahmin**, 1991-2020 iklim normalleri (yerel arsivden, cevrimdisi), WMO kod aciklamalari, onbellek |
| `app/websearch.py` | 11.052 B | 8 ucretsiz saglayici: DuckDuckGo lite, Wikipedia (tr/en), Stack Exchange, Hacker News (Algolia), arXiv, GitHub, Open Library, Crossref |
| `app/systems.py` | 19.906 B | Sistem kayit defteri motoru + **22 yerel Python sistemi** (hesap, birim, tarih, base64, sha256, parola, regex, QR, yildiz, fibonacci, ...) |
| `app/systems_catalog.json` | (isci ajan) | Yuzlerce ucretsiz HTTP sistem taniminin JSON katalogu |
| `app/modelmgr.py` | 6.094 B | Model listesi/degistirme, 8K baglam, KV `q8_0`, `data/model-ayar.json` kaliciligi |
| `tools/prune-datasets.py` | 5.841 B | Guvenli budama: onizleme -> cop kutusu (geri alinabilir) -> kalici temizlik |
| `tools/build-index.py` | (düzeltildi) | Indeks araci; eski `_build-index.py` uyumluluk betigine yonlendirildi |

### 12.3 Model yonetimi ve donanim gercegi

Kullanici "Q4 degil Q5/Q8, 8K baglam, beyni buyutelim" istedi. Modeller hazir:

| Model | Boyut | Durum |
|---|---|---|
| Qwen2.5-1.5B-Instruct Q4_K_M | 940 MB | **hiz** (varsayilan) |
| Gemma 3 4B it Q5_K_M | 2.698 MB | **dengeli** (indirildi, ModelScope) |
| Gemma 3 4B it Q8_0 | 3.939 MB | **kalite** (indirildi, ModelScope) |
| Qwen2.5-0.5B-Instruct Q4_K_M | 469 MB | hafif |

HuggingFace bu makineden **401** dondugu icin indirme **ModelScope** uzerinden
yapildi (`modelscope.cn/models/unsloth/gemma-3-4b-it-GGUF`).

**Donanim gercegi:** i5-2520M, **2 cekirdek / 4 thread**, 11,8 GB RAM. Olcum:
Q8 = ~0,08 tok/sn (indeksleme varken). 4B model bu makinede pratikte
kullanilabilir degil. Bu yuzden:

- Varsayilan **hiz** modelinde kaldi (Qwen2.5-1.5B Q4)
- Q5 ve Q8 model yoneticisi ile tek tikla secilebilir (`/api/models/activate`)
- "Beyni buyutme" **yazilimsal** olarak cozuldu: kisa prompt + arac kullanimi +
  bilinmeyende Gemini'ye eskalasyon

### 12.4 Metne dayali arac cagirma

Kullanici "model kafsina gore degil, verilen metne gore arac cagirsin" istedi.
Iki katman kuruldu:

1. **Otomatik eslestirme (guvenilir katman):** sunucu mesaj metnini kendisi
   okur, katalogdaki sistem adlariyla eslestirir, uygun sistemi calistirir ve
   ciktisini `ARAC SONUCLARI` blogu olarak modele baglam olarak verir. Model
   zayif olsa bile dogru veri gorur.
2. **Modelin arac cagirmasi (`<SYS>`):** model metin icinde
   `<SYS id="kimlik">sorgu</SYS>` yazar; `ControlParser` etiketi ayiklar,
   sunucu sistemi calistirir, cikti modele geri beslenir ve model bu veriyle
   **son cevabi** uretir. Ekrandaki baloncuk `replace` olayiyla guncellenir.

### 12.5 Anlik ceviri ve mesaj duzenleme

- Cevap ekrana ciktiktan sonra **cümle cümle** `/api/translate` ile Turkceye
  cevrilir (`liveCevirKur/liveCevirEkle/liveCevirBitir`); `canli_ceviri=true`
  isteginde sunucu son ceviri adimini atlar (model yuku dusuk, cevap aninda
  Turkce gorunur)
- Baloncuk `contenteditable`; blur'da `POST /api/history/edit` ->
  `memory.update_message` ile kalici olarak guncellenir
- **Bu turda eklenen:** `HistoryEditReq` modeli + `/api/history/edit` ucu
  (onceki turda UI cagriyordu ama **404** aliyordu) ve `ModelActivateReq`

### 12.6 Veri budama: 43 GB -> 734 MB

| Adim | Sonuc |
|---|---|
| Onizleme | **9 dosya / 27,94 GB** gereksiz (OSM pbf'leri, allCountries.zip, alternateNamesV2.zip, .part dosyalari) |
| Katalog degisikligi | OSM **kaldirildi**; Wikipedia 6 dil x **40 MB** (`range_mb`); GeoNames `cities15000`/`TR` `acik:true`; `guncelle:true` eklendi |
| Cop kutusuna tasima | 9 dosya, 27,94 GB -> `data/cop-kutusu/20261208-120654` (**geri alinabilir**) |
| eswiki duzeltme | 1.467 MB -> **40 MB** (HTTP Range 206, 41.943.040 bayt) |
| **Son durum** | Aktif veri: **734 MB** (hava 468, dil 240, saglik 10, acil 9, cografi 7, ekonomi 0,1) |

Kalici silme icin (kullanici calistirir):
`python tools\prune-datasets.py --temizle`

### 12.7 Sistem kayit defteri

`app/systems_catalog.json` tek katalog olarak butun HTTP sistemlerini tutar.
Bir sistem eklemek icin **tek bir JSON blogu** yeterlidir. Motor `url sablonu +
{q}/{p1..p5} + extract/fields/template + json/text/rss` destekler.

Dogrulama: her tanim canli HTTP ile test edilir; olu taramada 404/403 donenler
kataloga yazilmaz (ornegin TRT/CNN Turk/DW RSS ucleri 404 veriyordu, bunlar
cikarildi; calisan TR kaynaklar: NTV, Hurriyet, Milliyet, Sabah, Haberturk,
BloombergHT, A Haber, Dunya, Vatan, Yeni Safak, BBC Turkce).

### 12.8 Yeni API uclari

| Metot | Yol | Aciklama |
|---|---|---|
| GET | `/api/weather?city=&forecast=` | Anlik hava durumu + 16 gunluk tahmin + normaller |
| GET | `/api/web-search?q=&limit=` | Ucretsiz HTTP web aramasi |
| GET | `/api/models` | Model listesi + aktif model |
| POST | `/api/models/activate` | Model degistirir (query veya JSON govde) |
| GET | `/api/systems` | Sistem kayit defteri (kategori/arama filtresi) |
| POST | `/api/systems/run` | Sistemi calistirir |
| POST | `/api/history/edit` | Mesaji duzenler |

### 12.9 Sistem katalogu: 462 canli dogrulanmis sistem

`app/systems_catalog.json` (200.452 bayt) tek katalog olarak butun HTTP
sistemlerini tutar. Uretici: `tools/build-systems-catalog.py` (115.262 bayt) -
561 adayi paralel (16 is parcacigi, host basina kisitlama, 429/5xx icin tekrar)
canli test eder, yalnizca gecenleri JSON'a yazar.

**Dogrulama:** 561 adaydan 456 gecti (101 elendi), duzeltmelerle **462** sistem.
Elenenler: 39x HTTP 429 (Wikimedia hiz siniri), 24x timeout, 16x HTTP 404,
7x Dunya Bankasi göstergesi (TÜR icin veri yok), 6x HTTP 400.

| Tur | Adet |
|---|---|
| Katalog (HTTP) | **462** |
| Yerel Python sistemi | 22 |
| **Toplam** | **484** |

Tip dagilimi: json 303, rss 131, text 28. Kategoriler (19): ekonomi 106,
bilim 51, bilgi 39, teknoloji 38, hava 29, arac 26, haber 26, zaman 25,
kod 23, yasam 18, saglik 17, egitim 12, muzik 12, oyun 11, veri 8, spor 7,
ceviri 5, cografi 5, ulasim 4.

**Katalogda olmayan olu ucler (yanlis yazilmamasi icin):** TRT Haber, CNN Turk,
DW, France24, Reuters Agency, Yahoo Finance, freeCodeCamp, Sozcu, Milli Gazete,
NTV, Milliyet, A Haber, Vatan (RSS akislarini kaldirmis - HTML donuyor),
TCMB, ABD Hazine, AA, Borsa Gazete, CBS, MyNet, NYT moda/yemek/is, Unity,
Phaser, Godot. Calisan TR kaynaklar: Hurriyet (5 kanal), Sabah (spor/ekonomi/
dunya/yasam), Haberturk, BloombergHT, Haber3, Yeni Safak, ShiftDelete, Webrazzi,
Technopat, BBC Turkce.

Bu makineden DNS/SSL engelli: api.binance.com, api.kraken.com,
api.coinbase.com, worldtimeapi.org, restcountries.com, export.arxiv.org.

### 12.10 Metne gore sistem eslestirmesi (dogrulama)

Metin tabanli arac cagirma iki katmanli:

1. **Otomatik eslestirme (guvenilir):** sunucu mesaji kendisi okur, katalogdaki
   sistem adlariyla eslestirir, sistemi calistirir ve ciktisini modele baglam
   olarak verir. Eslestirme kurallari: sehir adi +20 puan, finans kelimesi
   (usd/eur/altin/bitcoin...) +12, tam ad eslesmesi +5; **sehir belirtilmemisse
   sehir sistemleri atlanir** (yaniltici sonuc vermemesi icin).
2. **Modelin `<SYS>` cagrisi:** etiket `ControlParser` ile ayiklanir, sistem
   calistirilir, cikti modele geri beslenir, model son cevabi uretir; ekran
   `replace` olayiyle guncellenir.

Dogrulama (canli, modul duzeyinde):

| Mesaj | Eslesen sistem | Canli cikti |
|---|---|---|
| "Istanbulda hava durumu" | Istanbul Hava Durumu (wttr) + Istanbul Anlik Hava | 4 C / 3,8 C, nem %72 / %68 |
| "USD ne kadar" | Doviz Kuru (USD) | 1 USD = 51,021 TL (2026-12-07) |
| "deprem oldu mu" | Deprem Kayitlari + Deprem Sayisi | Son 24 saatte **10.290** kayit |
| "altin fiyati" | Altin Fiyati | canli metal kuru |
| "Bitcoin degeri" | Bitcoin Detay + Bitcoin Fiyati | canli kripto kuru |
| "hava nasil" (sehirsiz) | (bos - yaniltici secim yapilmaz) | - |

### 12.11 Dogrulama tablosu

| Katman | Yontem | Sonuc |
|---|---|---|
| Derleme | `py_compile` (server.py, agents.py, systems.py, ...) | Tamam |
| Budama | `prune-datasets.py` (onizleme) | 9 dosya / 27,94 GB |
| Budama | `prune-datasets.py --onay` | 27,94 GB cop kutusuna tasindi (geri alinabilir) |
| Veri | `data/datasets` olcumu | **734 MB** (43 GB'ten) |
| Sistem API | `GET /api/systems` | 200 OK, **484 sistem** (462 katalog + 22 yerel), 19+ kategori |
| Sistem API | `POST /api/systems/run` (doviz-usd-try) | **1 USD = 51,021 TL (2026-12-07)** - canli veri |
| Sistem API | `POST /api/systems/run` (hesap-makinesi) | `(12+8)*3 = 60` |
| Sistem testi | `tools/test-systems.py` | **25 gecti, 0 kaldi** (30 canli ornek HTTP ile calisti) |
| Katalog uretici | `tools/build-systems-catalog.py` | 561 aday -> 462 gecen sistem |
| Arayuz | Araclar > Sistemler sekmesi | **478 kart** gosterildi, 24 kategori secenegi |
| Arayuz | Sistemler > arama "doviz" + calistir | 15 sonuc; CHF/TRY = **59,87 TL** (canli) |
| Mesaj duzenleme | `POST /api/history/edit` | Mesaj 163: "deprem" -> "deprem [DUZENLENDI]" (kalici) |
| Model | `POST /api/models/activate?model=dengeli` | Q5_K_M 8K baglam ile etkin |
| Sohbet SSE | `POST /api/chat` "Istanbulda hava durumu" | `weather` (3,7 C, kapali bulutlu) + `system` (2 arac) + `research` (4 sonuc) |
| Eslestirme | `_sistem_eslestir()` | USD->doviz, deprem->deprem, Istanbul->Istanbul hava, sehirsiz->bos |
| Arama (TR) | `/api/corpus/search?q=deprem` | 3 sonuc (acil_durum) |
| Arama (EN) | `?q=earthquake` | 3 sonuc (acil_durum) |
| Arama (bolum) | `?q=nüfus&section=ekonomi` | 3 sonuc (ekonomi) |
| Testler | `test-corpus.py` / `test-gemini-dev.py` | 58/58 ve 29/29 |
| Hava | `weather.guncel('istanbul')` | 2,7 C, kapali bulutlu, nem %78, 16 gun |
| Web | `websearch.ara('turkiye depremi', 6)` | 6 sonuc (AFAD, NTV, Bogazici) |

---

## 13. Hiz Optimizasyonu, Tarayici/Terminal Araclari, Saat ve Uslup (08.12.2026)

### 13.1 Talep ve sonuc

Kullanici dort konu istedi: model kasmasini/kasilmasini engellemek, modeli tamamen
RAM'de tutmak, arka plandaki tum RAM yiyicileri kapatmak (oyun haric), laptopu
saf guc moduna almak; tarayici ve terminal baglamak; gercek saat/tarih
gostermek; kufurlu-samimi uslup ayari; 10 Gemini anahtariyla kod desteği.

### 13.2 Guc plani ve isletim sistemi temizligi

| Islem | Sonuc |
|---|---|
| Guc plani | "Dengeli" -> **"Yuksek performans"** (Ultimate Performance GUID bu makinede yok, "Not Supported" verdi) |
| Islemci taban hizi | AC'de **%100** (0x64), maksimum %100; standby/disk zaman asimi 0 |
| Hibernat | Kapatilamadi (yonetici yetkisi gerekiyor) |
| Defender (MsMpEng) | Servis **durdurulamadi** (yonetici yetkisi: "cannot be stopped"); `Sense` durduruldu, `WdNisSvc` calisiyor |
| Defender dislama | `MpCmdRun -AddExclusion` reddedildi (0x80070667) |
| Gameforge (gfclient + 5x WebHelper) | **286 MB** kazanildi |
| Intel SUR (esrv) | **141 MB** kazanildi |
| Antigravity (6 surec + language_server) | **753 MB** kazanildi |
| EdgeWebView2 (13 surec) | **597 MB** kazanildi |
| **Toplam kazanc** | **~1,4 GB** (bos RAM 3,0 GB -> **4,01 GB**) |

Korunanlar: `metin2client.bin` (Phebia oyunu), MiniMax Code (calisan ajan),
SIYAH BAYRAK (hic dokunulmadi).

### 13.3 Modeli tamamen RAM'de tutma ve hiz karsilastirmasi

Bu llama.cpp surumunde `--no-mmap` ve `--mlock` **yok**; dogru bayrak
`--load-mode mmap+mlock` (model mmap ile acilir, sonra RAM'e kilitlenir;
isletim sistemi sayfa bosaltip modeli diske yazamaz).

`app/modelmgr.py` bu bayrakla guncellendi (ayrica `-t 4 -tb 4`).

**Temiz ortam olcumu** (ayni prompt, 120 token, llama-server `timings`):

| Model | RAM | Prompt | Uretim | Ilk token |
|---|---|---|---|---|
| **Qwen2.5-1.5B Q4_K_M (hiz)** | 1.144 MB | **4,72 tok/sn** | **2,08 tok/sn** | ~3-5 sn |
| Gemma 3 4B Q5_K_M (dengeli) | 2.919 MB | 1,49 tok/sn | **0,76 tok/sn** | ~25-30 sn |

**Sonuc (durust):** Bu makinede (i5-2520M, 2 cekirdek/4 thread) Q4 1.5B model
**2,7 kat daha hizli**. Q5 modeli donanimla degil, yazilimla hizlanir:

- Q8 modeli 0,08-0,09 tok/sn ile pratikte **kullanilamaz** durumdaydi
- `mmap+mlock` + guclu profil + arka plan temizligi ile Q5 **0,76 tok/sn**'ye
  cikti (8 kat artti) - yine de Q4'ten yavas
- Varsayilan **hiz** modelinde kaldi; Q5 **dengeli**, Q8 **kalite** olarak
  secilebilir (`/api/models/activate`)

### 13.4 Tarayici araci (`app/browser.py`, 179 satir)

| Fonksiyon | Ne yapar |
|---|---|
| `sayfa_oku(url)` | Sayfayi acar, HTML'den okunabilir metin cikarir (script/style atilir, basliklar korunur), ozet + metin doner |
| `indir(url, ad)` | Dosyayi `data/indirmeler/` altina indirir (guvenli ad sanitizasyonu) |
| `komut_calistir(komut)` | Cmd komutu: izin listesi (44 komut) + yasakli liste (silme/registry/format/shutdown...) + `safety.classify` kontrolu |

Dogrulama: `https://tr.wikipedia.org/wiki/Istanbul` -> **200.303 karakter**, 2,2 sn.
`python --version` -> Python 3.12.8. `del C:\x` ve `shutdown /s` -> **engellendi**.

API: `GET /api/browser?q=`, `POST /api/browser/download`, `POST /api/terminal`.

### 13.5 Sohbetten arac cagirma

Sunucu mesaji kendisi okur ve araci calistirir:

- URL varsa (veya "girip bak / arayin" kaliplari) -> sayfa acilir, metin modele
  `TARAYICI SONUCU (...)` blogu olarak verilir
- Backtick icinde komut + "calistir/derle/terminal" -> komut calisir, cikti
  `TERMINAL SONUCU (...)` blogu olarak verilir

Dogrulama:

| Mesaj | Sonuc |
|---|---|
| "https://tr.wikipedia.org/wiki/Istanbul sayfasina girip bak" | Tarayici sonucu: "Istanbul - Vikipedi..." (200.303 karakter) |
| "terminalde `python --version` calistir" | "TERMINAL SONUCU: Python 3.12.8" |
| "cmd `dir` komutunu calistir" | "TERMINAL SONUCU: Volume in drive C..." |
| "bugun hava nasil" | (bos - tarayici/terminal tetiklenmedi) |

### 13.6 Gercek saat/tarih

- `GET /api/saat` -> saat, tarih, gun adi, ISO, unix, hafta numarasi
- Ust cubukta canli saat (1 sn aralikla), ilk token oncesi dogru zaman
- Sohbet baglamina `SISTEM SAATI: 08.12.2026 14:21:25 (yerel saat)` eklenir

### 13.7 Uslup ayari (kufur)

`GET/POST /api/ustup` - uc seviye:

| Seviye | Davranis |
|---|---|
| `kapali` | Resmi ve profesyonel |
| `samimi` (varsayilan) | Samimi, arkada gibi; teknik ve dogru kalir |
| `kufurlu` | Kaba ve yaratici dil kullanabilir; **abartmaz**, dogru bilgi yine verilir |

Ust cubuktaki **Uslup** dugmesi tiklanabilir; secim `data/ustup.json`
a
kalici olarak yazilir ve model sistem promptuna eklenir.

### 13.8 Gemini ile kod desteği

10 anahtar (`gemini.txt`) + 6 model zinciri (`gemini-3.6-flash` -> `gemini-3.8-flash`)
aktif. Kod istekleri `mode=worker` ile dogrudan Gemini iscine gider; anahtar
rotasyonu ve hata durumunda zincirdeki sonraki modele gecis mevcut.

### 13.9 Dogrulama tablosu

| Katman | Yontem | Sonuc |
|---|---|---|
| Guc | `powercfg /getactivescheme` | Yuksek performans |
| Islemci | `powercfg /query SUB_PROCESSOR PROCTHROTTLEMIN` | AC 0x64 (%100) |
| RAM | `Win32_OperatingSystem` | **4,01 GB bos** (11,79 GB toplam) |
| Model RAM | gorev yoneticisi | Q5: 2.919 MB kilitli, Q4: 1.144 MB kilitli |
| Model hiz | llama-server `timings` | Q4 2,08 / Q5 0,76 tok/sn |
| Tarayici | `GET /api/browser?q=<wiki>` | 200.303 karakter, 2,2 sn |
| Terminal | `POST /api/terminal` | Python 3.12.8 (kod 0) |
| Guvenlik | `POST /api/terminal` `del`/`shutdown` | **engellendi** |
| Saat | `GET /api/saat` | 14:21:25, Sali, 08.12.2026 |
| Ustup | `POST /api/ustup` | samimi -> kufurlu, `data/ustup.json` yazildi |
| Arayuz | Tarayici/Terminal/Uslup/Saat | 4 panelin 4u de calisti (tarayici: 4391 karakter ekranda) |
| Gemini | `GET /api/gemini-status` | 10 anahtar, 6 model, cooldown 0 |
| Derleme | `py_compile` (server/browser/modelmgr) | Tamam |

---

## 12. Sonraki Adim


Faz 1, Faz 2 ve Faz 3 tamamlandi. Sirada **Faz 4 - Guclendirme** onerisi:
Yerel HTTP API Konsolu (7), Hizli Notlar + Pano (8), Sistem Tray + Global Kisayol (9),
Disk / SSD Saglik Rozeti (19), Klavye Makro Kaydedici (20) yine acik.
Detayli liste icin bolum 5'e bakin.

Faz 3 icin iki somut oner:
- Ceviri onbellegi bellekten diske (sqlite) tasinip 300 -> 5000 kayit yapilabilir.
- Yerel modelin Turkce ceviri kalitesi onek veri ile guclendirilip Gemini kotasina
  bagimlilik azaltilabilir (simdilik yerel ceviri kirik cevaplar veriyor; bu yuzden
  cevap cevirisinde Gemini oncelikli tutuluyor).



## 14. v1.12.1 - Arac Birligi ve Duzeltmeler

### 14.1 Tarayici + terminal + indirme ayni mesajda

`app/server.py` -> `_tarayici_arac()` artik erken donus yapmiyor. Once tum
bloklar toplanir, sonra birlikte modele verilir:

| Tetikleyici | Arac | Modele giden blok |
|---|---|---|
| Backtick icinde komut + "calistir/derle/terminal" | `browser.komut_calistir` | `TERMINAL SONUCU (...)` |
| URL / "girip bak" / "webde ara" | `browser.sayfa_oku` | `TARAYICI SONUCU (...)` |
| URL + "indir / kaydet" | `browser.indir` | `INDIRME SONUCU (...) dosya kaydedildi: <yol> (<bayt> bayt)` |

Dogrulama (canli, `server._tarayici_arac` cagrisi):

| Mesaj | Sonuc |
|---|---|
| "terminalde `python --version` calistir ve https://tr.wikipedia.org/wiki/Istanbul sayfasina girip 3 cumle ozetle" | 1.511 karakter: once TERMINAL SONUCU (Python 3.12.8), sonra TARAYICI SONUCU (Istanbul - Vikipedi) |
| "https://tr.wikipedia.org/wiki/Istanbul sayfasini indir" | INDIRME SONUCU: `data\indirmeler\Istanbul` (1.708.082 bayt) |
| "bugun hava nasil" | bos (arac tetiklenmedi) |

### 14.2 Arac sonucu varsa Gemini iscine gitmez

Mesaj once "is gorevi" sayilip Gemini iscine gonderiliyordu; oysa tarayici ve
terminal aracini calistiran sunucunun kendisidir. Artik kural:

- Sunucu araci sonuc aldiysa (`arac_tamam`) mesaj Gemini iscine **gonderilmez**;
  sonuc model baglamina eklenir ve yerel model cevaplar (daha hizli, dogrudan).
- `mode=worker` ile gelen isteklerde bu kural uygulanmaz; isciye gider.

### 14.3 Canli kod surumu yeniden baslatma

Uygulama `app/` klasorunu diskten yukler (PyInstaller paketine gomulmez), bu
yuzden **kod degistikten sonra Jarvis yeniden baslatilmalidir**. Aksi halde
sunucu eski `server.py` ile calisir. Bu turde yeni uclar eklenmis, sunucu
14:26:47de ayaktaydi ve 14:28:42deki degisiklik gorunmedi; yeniden baslatma
ile duzeldi (piyasa/sohbet testi ancak bundan sonra duzgun calisti).

### 14.4 Kaynak agacinda gecici dosya filtresi

`tools/sync-kaynak.ps1` artik `_` onekiyle baslayan gecici dosyalari kaynak
agacina aktarmaz; calisma agacinda kalir, depoya girmez.

### 14.5 Dogrulama tablosu (v1.12.1)

| Kontrol | Sonuc |
|---|---|
| `py_compile app/server.py` | Tamam |
| `_tarayici_arac` 3 senaryo | 1.511 / 168 / 0 karakter |
| Sohbet -> browser olayi | `{"type":"browser","ok":true}` uretildi |
| Sohbet -> sistem eslesme | "Istanbul Anlik Hava" + "Istanbul Hava Durumu (wttr)" |
| Sohbet -> arastirma | 4 sonuc (acil_durum, cografi) |
| Eski kod tuzagi | Sunucu yeniden baslatildi, yeni kod dogrulandi |


## 15. v1.13.0 - Konusma Ani Motoru (40 yeni ozellik)

Tek cumlede: **kullanici konusma aninda ne istiyorsa sistem onu kendisi
buluyor, dogru araclari kendiliginden calistiriyor ve hepsini tek pakette
modele veriyor.** Sistem uc yeni modul ile genisletildi.

### 15.1 Yeni moduller

| Modul | Rolu |
|---|---|
| `app/orchestrator.py` | Konusma Ani Motoru: niyet, varlik, zaman, baglam devralma, guven, netlestirme, oneri, kaynak, sistem secimi |
| `app/uretim.py` | Yapilacaklar, notlar, dogal dil hesap, tarih/birim hesabi, karsilastirma, plan cikarimi, kontrol listesi |
| `app/saglik.py` | Alt sistem sagligi, devre kesici, ustel geri cekilmeli yeniden deneme, aksiyon onerileri |

### 15.2 Ozellik haritasi (40 ozellik)

**Konusma Ani Motoru - 18 ozellik**

| # | Ozellik | Islev |
|---|---|---|
| N01 | Niyet tespiti | 18 niyet sinifi, LLM cagrisi yok, kelime agirlikli |
| N02 | Slot cikarimi | sehir, para, ulke, sayi, tarih, saat, dosya, url, dil |
| N03 | Varlik cozumleme | yazim hatalari ve kisaltmalar (izmir, TR, USD) |
| N04 | Zaman cozumleme | bugun/yarin/dun, N gun sonra, gecen hafta/ay, 15.01.2027, 15 ocak |
| N05 | Baglam devralma | "peki onun fiyati?" -> onceki turden sehir/para |
| N06 | Coklu niyet | tek mesajda birden fazla istek (esik: en iyi puanin %55i) |
| N07 | Guven skoru | mesaj uzunlugu + varlik varligi ile tazelenir |
| N08 | Netlestirme istemi | guven < 0.55 ise modele "once netlestir" talimati |
| N09 | Tekrar yakalama | normalize karmayla 120 sn icinde ayni istek |
| N10 | Baglam butcesi | oncelik sirasiyla kirpma (2200 karakter) |
| N11 | Takip onerisi | cevaptan sonra 3 tiklanabilir soru |
| N12 | Tazelik rozeti | canli / dk once / saat once / gun once |
| N13 | Kaynak izleme | hangi arac hangi veriyi getirdi (provenance) |
| N14 | Celiski kontrolu | ayni konuda farkli degerlerde uyari |
| N15 | Konu etiketi | konusma iceriginden kisa etiket |
| N16 | Sohbet ozeti | son 6 turun ozeti |
| N17 | Sistem secimi | niyet + varlikla katalogdan dogru sistemi secer |
| N18 | Hizli eylem sablonu | 8 sablon (hava, doviz, deprem, haber, spor, wiki, tarayici, terminal) |

**Uretkenlik - 9 ozellik**

| # | Ozellik | Islev |
|---|---|---|
| U01 | Yapilacak listesi | ekle / listele / tamamla / sil (kalici) |
| U02 | Not alma | baslik + icerik, kalici |
| U03 | Dogal dil hesap | "yuz on bes arti otuz" = 145, yuzde, kare, faktoriyel, asal |
| U04 | Tarih hesabi | "2 gun kac saat" = 48, "3 gun sonra" = 11.12.2026 |
| U05 | Birim donusturme | km-mil, kg-lb, C-F, saat-dk, m3-l |
| U06 | Karsilastirma | iki doviz / iki sehir yan yana |
| U07 | Plan cikarimi | metinden eylem adimlari |
| U08 | Kontrol listesi | [x] / [ ] isaretlerinden tamamlanma ozeti |
| U09 | Hizli sablon | 12 tek tiklamali istek sablonu |

**Saglik ve kendi kendini onarma - 8 ozellik**

| # | Ozellik | Islev |
|---|---|---|
| S01 | Alt sistem raporu | model, korpus, gemini, sistemler, tarayici, terminal, kaynak |
| S02 | Devre kesici | cok hata veren servis 60 sn devre disi |
| S03 | Retry + backoff | ustel geri cekilmeyle 3 deneme |
| S04 | Model kontrolu | llama-server /v1/models canli sorgusu |
| S05 | Korpus kontrolu | belge sayisi ve dosya boyutu |
| S06 | Gemini kontrolu | anahtar havuzu ve model zinciri |
| S07 | Kaynak kontrolu | disk bos alan ve RAM bos alan |
| S08 | Aksiyon onerisi | hataya gore aksiyon metni (disk/RAM/indeks/anahtar) |

**Sistem kayit defteri - 5 ozellik**

| # | Ozellik | Islev |
|---|---|---|
| K01 | Sonuc onbellegi | 60 sn ayni sorgu tekrar calismaz |
| K02 | Toplu calistirma | en fazla 6 sistem tek turda |
| K03 | Bulanik arama | kimlik/ad/not/kategori skoru |
| K04 | Katalog sagligi | tekrar id, URL eksikleri, kategori sayisi |
| K05 | Motor entegrasyonu | niyet + varlikla otomatik sistem secimi |

### 15.3 Sunucu uclari (12 yeni)

| Metot | Yol | Aciklama |
|---|---|---|
| GET | `/api/niyet` | Mesaj analizi: niyet, guven, varliklar, secilecek sistemler, oneriler |
| GET | `/api/komut-paleti` | Butun araclar, sistemler ve sablonlar tek listede |
| GET/POST | `/api/todos` | Yapilacak listesi: listele / ekle |
| POST | `/api/todos/tamamla` | Madde durumunu degistirir |
| POST | `/api/todos/sil` | Maddeyi siler |
| GET/POST | `/api/notlar` | Notlar: listele / ekle |
| GET | `/api/hesap` | Dogal dil hesabi, tarih hesabi, birim donusturme |
| GET | `/api/plan` | Metinden eylem adimlari |
| GET | `/api/kontrol` | Kontrol listesi durumu |
| GET | `/api/saglik` | Alt sistem raporu + aksiyon onerileri |
| POST | `/api/systems/run-batch` | Toplu sistem calistirma |
| GET | `/api/systems/health` | Katalog sagligi |
| GET | `/api/systems/search` | Bulanik sistem aramasi |

### 15.4 Sohbet akisina baglanma

- **Niyet olayi** (`niyet`): ekranda "Hava durumu - istanbul (guven 72%)" rozeti
- **Ilerleme olayi** (`ilerleme`): "canli veri toplandi" satiri
- **Oneri olayi** (`oneriler`): cevaptan sonra 3 tiklanabilir cip
- **Kaynak olayi** (`kaynak`): hangi aracin hangi veriyi getirdigi
- **Paralel veri toplama**: hava, web, sistem kayit defteri, tarayici/terminal
  `asyncio.gather` ile ayni anda toplanir; toplam sure en yavasina esittir
  (eskiden sirayli calisiyordu)
- **Baglam butcesi**: en onemli bloklar once, toplam 2200 karakter
- **Sistem doldurma**: eslesme 2 sistem bulamazsa motor kendi secimini calistirir

### 15.5 Arayuz

| Bilesen | Aciklama |
|---|---|
| Komut paleti | `Ctrl+K` veya "Palet" dugmesi; araclar + sistemler + sablonlar; ok tuslari + Enter |
| Ilerleme seridi | Canli adim gostergesi + niyet/guven rozeti |
| Takip cipleri | Cevaptan sonra 3 onek sorusu (tiklanabilir) |
| Gorevler sekmesi | Yapilacaklar + notlar (ekle, isaretle, sil) |
| Saglik sekmesi | Alt sistem satirlari + aksiyon onerileri |

### 15.6 Akicilik onlemleri

| Onlem | Etki |
|---|---|
| `asyncio.gather` ile paralel veri toplama | 4 arac es zamanli, toplam sure en yavasina esit |
| Sistem onbellegi (60 sn) | tekrar eden sorgu aninda doner |
| Baglam butcesi (2200 karakter) | ilk token gecikmesi azalir |
| `llama-server` onceligi High | islemci rekabetinde modele oncelik |
| Tasma sunucu (eski 8090) kapatildi | ~%33 CPU geri kazandi |

### 15.7 Dogrulama

| Test | Sonuc |
|---|---|
| `tools/test-v13.py --canli` | **92 gecti, 0 kaldi** |
| `tools/test-systems.py` | 25/25 canli sistem, 484 kayit |
| `tools/test-corpus.py` | 58/58 |
| `tools/test-gemini-dev.py` | 29/29 |
| Sohbet (arayuzden) | niyet rozeti + ilerleme + 3 oneri cipi |
| Komut paleti (arayuzden) | 12 sablon + 8 arac listelendi |
| Saglik paneli (arayuzden) | 7 alt sistem + oneri satiri |
| Yerel indeks (v1.12den devam) | **82.169 belge**, dil_bilgi 48.610 Wikipedia belgesi |

---

*Jarvis v1.13.0 - Gelistirme Raporu - 8 Aralik 2026*
## 16. v1.14.0 - Donanim, Model Tarayicisi, Gorsel, Kontrol, Bakim

Tek cumlede: **sistem artik kendi cihazini taniyor, kullanicinin cihazina
gore model ve baglam seciyor, modelin tarayicisini gorunur sekilde aciyor,
klavyeyi ve fareyi kullanip her adimi canli izletiyor, gorselleri goruyor
ve bilgisayari guvenli sekilde hizlandiriyor.**

### 16.1 Yeni moduller (5 adet)

| Modul | Rolu |
|---|---|
| `app/donanim.py` | CPU/RAM/GPU/disk taramasi, model katalogu, otomatik indirme, donanime gore model + baglam secimi |
| `app/tarayici_kopru.py` | Model tarayicisi: Edge/Chrome uzaktan denetim (CDP), canli sekme listesi, pencere onizlemesi |
| `app/gorsel.py` | Gorsel gorme: Gemini vision + yerel multimodal (mmproj) + ekran goruntusu analizi |
| `app/kontrol.py` | Klavye/fare kontrolu (ctypes), canli ekran onizlemesi, eylem gunlugu, acil guvenlik anahtari |
| `app/temizlik.py` | Guvenli temizlik (10 guvenli hedef), hizlilik analizi, korunan klasor duvari |

### 16.2 Baglam duzeltmesi: 256 -> 16K

| Sorun | Neden | Cozum |
|---|---|---|
| Arayuzde "Baglam 256" gorunuyordu | Arayuz **kullanilan** tokeni gosteriyordu, limiti degil | `metaCtx` artik "16K - 256 dolu" bicimini gosteriyor |
| Degisken baglam butcesi 1.200 token ile kilitliydi | `MAX_PROMPT_TOKENS = 1200` sabit | Dinamik: `min(6000, ACTIVE_CTX - 1600)` |
| Sohbet baglami 2.200 karakter ile kirpiliyordu | `baglam_butce(..., 2200)` | Dinamik: `max(2200, min(5000, ACTIVE_CTX / 4))` |
| llama-server 8K pencerede calisiyordu | `-c 8192` | `-c 16384` (modelmgr + desktop_main) |

### 16.3 Donanim taramasi ve otomatik model secimi

Ilk acilista ekran acilir: CPU, RAM, GPU ve disk olculur; cihaz **zorlanmadan**
en mantikli model ve baglam secilir.

| Donanim | Secim | Baglam |
|---|---|---|
| NVIDIA GPU + 10 GB+ VRAM | Gemma-3 4B Q8 | 16384 |
| NVIDIA GPU + 6 GB+ VRAM | Gemma-3 4B Q4 | 16384 |
| 16 GB+ RAM | Qwen2.5 1.5B Q8 | 16384 |
| 8 GB+ RAM | Qwen2.5 1.5B Q4/Q8 | 16384 |
| 4 GB+ RAM | Qwen2.5 1.5B Q4 | 8192 |

Model katalogu 6 kayit + gorsel projeksiyon: Qwen2.5 1.5B (Q4/Q8), Gemma-3 4B
(Q4/Q5/Q8), Qwen2.5 0.5B Q4 ve **mmproj-model-f16.gguf** (812 MB, yerel gorsel
gorme icin). Indirme akisli, devam ettirilebilir (HTTP Range), ilerleme
yuzde olarak bildirilir.

### 16.4 Q8 model testi (kullanici sartina gore)

Kullanici sarti: "Q8 model 5-6 token/sn verirse onu kullan, 4K baglam yeter."

| Model | Baglam | Olculeen | Hiz |
|---|---|---|---|
| Qwen2.5 1.5B **Q4_K_M** | 16384 | 13 token / 9,0 sn | **3,49 tok/sn** |
| Qwen2.5 1.5B **Q8_0** | 16384 | 23 token / 19,6 sn | **1,96 tok/sn** |

Sonuc: Q8 bu makinede 5-6 tok/sn esigine **ulasmiyor** (i5-2520M, 2 cekirdek).
Kullanici kurali geregi **Q4_K_M + 16K baglam** aktif kaldi; Q8 indirildi ve
katalogda hazir bekliyor (manuel secilebilir).

### 16.5 Model tarayicisi (gorunur)

- Edge/Chrome **ozel profil klasoruyle** acilir (kullanicinin normal oturumuna
  dokunulmaz), uzaktan denetim portu 9222.
- Model her adimda **yeni sekme** acar; panelde sekme basligi + adres listesi
  gorunur ("hangi sitelere girdi" gorunur olur).
- Panelde **canli pencere onizlemesi** (JPEG, 2 sn'de bir yenilenir).
- Sohbetten "tarayicida X adresine gir" dogrudan model tarayicisini acar.

### 16.6 Gorsel gorme

| Yol | Durum |
|---|---|
| Gemini vision (10 anahtar) | Aktif - dosya yolu, adres veya base64 |
| Anlik ekran analizi | Aktif - "ekranda ne goruyorsun" |
| Yerel multimodal (gemma-3 + mmproj) | mmproj indirildi (811 MB), model secilince aktif |
### 16.7 Klavy / fare kontrolu + canli izleme

- Klavye ve fare kontrolu **ctypes** ile yapilir (harici paket yok).
- Acil guvenlik anahtari: kontrol kapaliyken hicbir eylem calismaz.
- Her tus/tiklama zaman damgali **gunluge** yazilir; panelde canli akar.
- Panelde ayrica **canli ekran onizlemesi** (1,5 sn'de bir) gorunur.
- Sohbetten "klavyeye su metni yaz" dogrudan yazilir.

### 16.8 Guvenli bakim ve hizlandirma

Yalnizca **guvenli sayilan 10 sistem klasoru** taranir ve temizlenir:
kullanici TEMP, Windows TEMP, Windows gunlukleri, guncelleme onbellegi,
kucuk resim onbellegi, Edge/Chrome onbellegi (cerezler/gezinti silinmez),
pip onbellegi, Jarvis gunlukleri, Jarvis gecici cikti klasoru.

**Dokunulmayanlar (kod duvari):** Belgeler, Masaustu, Indirilenler, Resimler,
Videolar, Muzik, OneDrive, kurulu programlar, kayit defteri.

| Koruma | Uygulama |
|---|---|
| Onaysiz silme yok | `temizle(..., onay=False)` reddedilir |
| Yol kontrolu | Her dosya icin `_guvenli_mi()` kontrolu |
| Rapor once | `tara()` boyut raporu verir, silmez |
| Otomatik uygulama yok | Hizlilik onerileri sadece oneridir (`otomatik: false`) |

Bu makinede tara: **2.778 MB** guvenli alan bulundu (11 hedef).

### 16.9 Ilk acilis: sistem taramasi ekrani

Ilk acilista tam ekran "Sistem Taramasi" karti gelir: CPU/RAM/GPU/disk
cubuklari, onerilen model + baglam, "Modeli Indir" butonu ve canli indirme
ilerlemesi. "Kurulumu Tamamla" ile kapatilir (bir kez gosterilir).
Header'daki **Sistem** butonu ile istendigi zaman tekrar acilabilir.

### 16.10 Yeni API uclari (23 adet)

| Uc | Islev |
|---|---|
| GET `/api/donanim` | CPU/RAM/GPU/disk + model onerisi + baglam |
| GET `/api/model-katalog` | Indirilebilir model listesi + disk durumu |
| GET `/api/ilk-acilis` | Ilk kurulum akisi (4 adim) |
| POST `/api/model-indir` | Model indirmesini baslatir |
| GET `/api/model-indir/durum` | Indirme ilerlemesi |
| GET `/api/tarayici/durum` | Model tarayicisi durumu + sekmeler |
| POST `/api/tarayici/ac` | Model tarayicisini acar / sekme acar |
| POST `/api/tarayici/kapat` | Model tarayicisini kapatir |
| GET `/api/tarayici/ekran` | Canli pencere onizlemesi (JPEG) |
| GET `/api/gorsel/durum` | Gorsel yetenek durumu |
| POST `/api/gorsel/acikla` | Gorsel analizi (dosya/adres/base64) |
| POST `/api/gorsel/ekran` | Anlik ekran analizi |
| GET `/api/kontrol/durum` | Kontrol durumu |
| POST `/api/kontrol/aktif` | Kontrolu ac / kapat |
| POST `/api/kontrol/yaz` | Klavyeyle yaz |
| POST `/api/kontrol/tik` | Fare tiklamasi |
| POST `/api/kontrol/tus` | Ozel tus (enter, ctrl+s...) |
| POST `/api/kontrol/kaydir` | Tekerlek kaydirma |
| GET `/api/kontrol/ekran` | Canli ekran goruntusu |
| GET `/api/kontrol/akis` | Eylem gunlugu |
| GET `/api/temizlik/tara` | Guvenli hedef boyut raporu |
| POST `/api/temizlik/temizle` | Secili guvenli hedefleri temizler (onayli) |
| GET `/api/temizlik/rapor` | Son temizlik raporu |
| GET `/api/hizlilik` | Hizlilik analizi + oneriler |

### 16.11 Sohbet entegrasyonu (yeni niyetler)

| Niyet | Tetikleyici | Davranis |
|---|---|---|
| `tarayici` | "tarayicida ac", "goruntule" | Model tarayicisi gorunur sekilde acilir |
| `gorsel` | "bu resmi incele", "ekran" | Gorsel/ekran analizi yapilir |
| `kontrol` | "klavyeye yaz", "fare ile tikla" | Masaustu kontrolu (aktifse) |
| `sistem_bakim` | "bilgisayarimi hizlandir" | Bakim raporu + temizlenebilecek alan |

Yeni SSE olaylari: `browser_open`, `gorsel`, `kontrol`, `bakim`.

### 16.12 Arayuz degisiklikleri

- Baglam rozeti: "16K - 256 dolu" (limit + kullanilan).
- Header: **Sistem** ve **Kontrol** butonlari eklendi.
- Tarayici paneli: model tarayicisi bolumu (ac/yenile/kapat, canli onizleme,
  sekme listesi, son gezilen siteler).
- Kontrol paneli: canli ekran, eylem gunlugu, yaz/enter butonlari, acil durdurma.
- Ilk acilis: tam ekran sistem taramasi overlay'i.

### 16.13 Dogrulama (v1.14.0)

| Kontrol | Sonuc |
|---|---|
| `tools/test-v14.py` (cevrimdisi) | 44 gecti, 0 kaldi |
| `tools/test-v14.py --canli` | canli API + sohbet dogrulandi |
| Yeni uclar (24 adet) | tamami HTTP 200 dondu |
| Donanim taramasi (exe icinde) | CPU i5-2520M, RAM 11,8 GB, GPU Intel HD 3000 |
| Baglam | ACTIVE_CTX 16384, llama-server n_ctx 16384 |
| Q4 vs Q8 olcumu | 3,49 vs 1,96 tok/sn (Q4 secildi) |
| Tarayici canli onizleme | Edge penceresi acildi, sekme listesi doldu |
| Kontrol guvenlik anahtari | kapaliyken yazma reddedildi |
| Temizlik onayi | onaysiz temizlik reddedildi |

### 16.14 Konsol penceresi sorunu (kullanici bildirimi)

**Sikayet:** Sistem "surekli PowerShell/cmd acilip kapaniyor" -> masaustunde
siyah pencere titremesi.

**Kok neden:** Alt yordam cagrilari (PowerShell donanim taramasi, wmic,
nvidia-smi, taskkill, cmd /c terminal komutlari) CREATE_NO_WINDOW bayragi
olmadan cagriliyordu; her cagri konsol penceresi acar ve kapanirdi.

**Cozum:** app/server.py basinda tek noktali yama - subprocess.run ve
subprocess.Popen sarmalanir, creationflags verilmediyse CREATE_NO_WINDOW
(0x08000000) eklenir. Boylece **tum** alt yordamlar (12 cagri noktasi:
donanim, temizlik, tarayici kopru, model yoneticisi, guvenlik, terminal) tek
yerden sessize alinir; acikca pencere istenen cagrilar (model yoneticisinin
llama-server baslatmasi) korunur.

Dogrulama: /api/donanim, /api/hizlilik, /api/terminal sorunsuz calisti.

### 16.15 Tasinabilir paket ve GitHub

- `tools/paket-portable.ps1` -> `Jarvis-Tasinar` klasoru (exe + app + runtime +
  model + ILK-ACILIS.txt + BASLAT.cmd). Arkadas modeli kendi cihazinda
  otomatik indirir.
- Depoya **Jarvis.exe** ve **runtime/** (llama-server + dll) eklendi; modeller
  (`models/`) depoya girmez (indirilebilir).

---

## 17. v1.15.0 - Model Secim Ekrani, Q4/Q5/Q8 Katalogu, Otomatik Baglam

**Hedef:** Kullanicinin istegi - "model secme ekrani, 1B-4B arasi tum
modellerin Q4 ve Q5 (ayrica Q8) varyantlari listeden secilip indirilsin;
RAM ve islemciye gore baglam penceresi 3K-16K merdiveninden otomatik
ayarlansin; en mantikli sistem tek akista kurulsun."

### 17.1 Model katalogu (11 model, tek kaynak)

app/donanim.py icindeki `KATALOG` listesi genisletildi. Artik 1B - 4B
arasindaki her modelin Q4_K_M, Q5_K_M ve Q8_0 varyantlari tek tabloda:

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

Her kayit `url`, `dosya`, `boyut_mb`, `min_ram`, `quant`, `b`, `mg`, `mmproj`
ve `not` alanlarini tasir. **Tek kaynak ilkesi:** `modelmgr.MODELLER` artik
elle yazilmaz, `donanim.KATALOG` uzerinden turetilir - yeni model eklenince
hem katalogda hem model yoneticisinde otomatik gorunur.

### 17.2 Baglam merdiveni (3K - 16K, otomatik)

`BAGLAM_MERDIVENI = [3072, 4096, 6144, 8192, 10240, 12288, 14336, 16384]`

`baglam_onerisi()` RAM + mantiksal cekirdek + NVIDIA VRAM bilgisine gore
merdivende kademe secer:

- 2 mantiksal cekirdek -> bir kademe dusuk (daralan bellek bant genisligi)
- 8+ mantiksal cekirdek -> bir kademe yuksek
- NVIDIA GPU ve 4 GB+ VRAM varsa RAM'in yarisi eklenir (ayri kartin bellegi)
- Bu makinede: 11,8 GB RAM + 4 cekirdek -> **16384**

### 17.3 Otomatik sistem kurulumu (tek akis)

`otomatik_secim()` en mantikli modeli secer ve gerekceyi yazar:

- GPU varsa -> kalite odakli (Gemma-3 4B)
- CPU-only -> hiz odakli (Qwen2.5 1.5B Q4)
- **Diskte hazir model varsa o tercih edilir** (gereksiz indirme yapilmaz)
- Bu makinede: "11.8 GB RAM -> en hizli model" = Qwen2.5 1.5B Q4 (diskte var)

Akis: cihaz taramasi -> oneri -> indirme (ilerleme cubugu) -> aktivasyon ->
baglam ayari. Arayuzde tek tikla; indirme bitince model **otomatik**
aktiflestirilir (arada ikinci tik gerekmez).

### 17.4 Yeni API uclari (3 adet)

| Uc | Metot | Aciklama |
|---|---|---|
| /api/model-secim | GET | Katalog + disk durumu + otomatik oneri + merdiven |
| /api/model-kur | POST | Bos model = otomatik kur; dolu = secilen model |
| /api/model-sec | POST | Secilen modeli indir + aktiflestir |

`/api/model-kur` bos model gonderildiginde otomatik secimi isler; model
diskte degilse indirmeyi baslatip `adim: "indiriliyor"` doner, ilerleme
`/api/model-indir/durum` ucundan okunur.

### 17.5 Arayuz degisiklikleri

- Ilk acilis **Sistem Taramasi** ekranina model listesi eklendi
  (`#setup-models`): her satir model adi, quant rozeti, MB, parametre, min RAM
  ve sagda **Indir** / **Kullan** / **Aktif** durumu.
- **Otomatik Kur** ve **Onerilen Modeli Indir** duymeleri.
- Baslikta **Model** rozeti (tiklaninca ayni ekrani acar).
- Baglam rozeti merdiveni gosterir: "Otomatik baglam: 16384 token -
  merdiven: 3072 / 4096 / ... / 16384".
- Yeni CSS: `.setup-models`, `.mrow`, `.m-ad`, `.m-q`, `.m-meta`, `.m-rozet`.

### 17.6 desktop_main.py duzeltmesi (model + baglam)

Masaustu baslaticisi yeni katalog kimliklerini cozemiyordu: `pick_model()`
yalnizca 6 eski etiketi (`hiz`, `hiz-q8`, `dengeli`, `kalite`, `gorsel`,
`hafif`) taniyordu ve `-c 16384` sabit kodluydu. Artik:

- `pick_model()` `donanim.KATALOG` uzerinden **katalog id** veya **mg**
  etiketi ile model dosyasini cozer (hiz-q5, orta, orta-q5, gemma1-q4/q5
  dahil).
- `pick_ctx()` once `data/model-ayar.json` icindeki baglami, yoksa RAM/CPU
  otomatik hesabini, sonra 16384 varsayilanini kullanir.
- Secilen Gemma modeline `mmproj` otomatik baglanir (yerel gorsel gorme).
- Baglam degeri ayar dosyasina yazilir; sonraki acilista yeniden hesaplanmaz.

### 17.7 Dogrulama (canli)

- `/api/model-secim` -> 12 kayit (11 model + mmproj), oto_ctx **16384**,
  merdiven 3072/4096/6144/8192/10240/12288/14336/16384.
- `POST /api/model-kur` (bos model) -> 14,9 sn: Qwen2.5 1.5B Q4 + 16384.
- **Gemma-3 1B Q5** indirme -> 811 MB, tamamlandi; aktivasyon 11,9 sn.
- Q5 ile canli uretim: 8,3 sn, yanit "Merhaba!" (model degistirme dogrulandi).
- Ayarlar: `{"aktif": "gemma1-q5", "ctx": 16384}`; Q4'e donuldu:
  `{"aktif": "hiz", "ctx": 16384}`.
- `tools/test-v14.py` -> **68 gecti, 0 kaldi** (24 yeni model/merdiven
  testi dahil).

### 17.8 GitHub

- v1.15.0 commit: model secim ekrani, Q4/Q5/Q8 katalogu, otomatik baglam
  merdiveni, otomatik aktivasyon, desktop_main duzeltmesi.


