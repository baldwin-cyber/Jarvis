# -*- coding: utf-8 -*-
"""Cevrimdisi veri korpusu: SQLite FTS5 tabanli indeks ve arama.

Dosya duzeni:
  data/datasets/manifest.json   -> indirilen kaynaklarin listesi (indirici uretir)
  data/datasets/<bolum>/<id>/   -> indirilen ham dosyalar
  data/corpus.db                -> belgeler + FTS5 indeksi (bu modul uretir)

Akis:
  1) indeksle() manifest.json okur, her dosyanin metnini cikarir.
  2) Metin ~3000 karakterlik parcalara bolunur; her parca bir belge olur.
  3) Belge belgeler tablosuna, katlanmis metni belgeler_fts tablosuna yazilir.
  4) ara() FTS5 MATCH + bm25 ile arar, snippet() ile alinti uretir.

Kurallar:
  - Yalnizca standart kutuphane (pip yok, ag erisimi yok).
  - Turkce karakterler arama icin ASCII'ye katlanir (noktasiz i harici).
  - Hicbir islev hata firlatmaz; bozuk dosya veya manifest sessizce atlanir.
"""
from __future__ import annotations

import bz2
import gzip
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERI_KLASORU = os.path.join(KOK, "data", "datasets")
MANIFEST_YOLU = os.path.join(KOK, "data", "datasets", "manifest.json")
DB_YOLU = os.path.join(KOK, "data", "corpus.db")

BOLUMLER = ["hava_durumu", "saglik", "acil_durum", "cografi", "dil_bilgi",
            "ekonomi", "kamu", "diger"]

# Yazma islemleri bu kilit ile serilestirilir.
_KILIT = threading.Lock()

_PARCA_BOYUTU = 3000          # bir belgede en fazla karakter
_MAKS_OKUMA = 20 * 1024 * 1024  # tek dosyadan okunacak azami bayt
_IKILI_ESIK = 8192            # ilk N bayta bakilir (NUL tespiti)
_DOSYA_SINIRI = 20000         # disk olcumu icin azami dosya sayisi
_SORGULIMIT = 24              # tek sorguda azami kelime (es anlamlarla)

# Ikili dosya uzantilari (metin olarak okunamaz).
_IKILI_UZANTI = (".nc", ".netcdf", ".cdf", ".pbf", ".h5", ".hdf5", ".npy",
                 ".npz", ".parquet", ".png", ".jpg", ".jpeg", ".gif", ".webp",
                 ".bmp", ".tiff", ".zip", ".7z", ".rar", ".bin", ".db",
                 ".sqlite", ".exe", ".dll", ".so", ".mp4", ".mp3", ".wav")

# Noktasiz i (U+0131) ve I-ustu nokta (U+0130) NFKD ile ayrilmaz.
_NOKTASIZ_I = {0x131: "i", 0x130: "i"}

# Turkce <-> Ingilizce es anlamli kelime gruplari.
# Kullanici Turkce yazdiginda veri (OGM, USGS, Dunya Bankasi, WHO) Ingilizce
# oldugu icin ayni kavramin Ingilizce karsiliklari da sorguya eklenir.
# Turkce Wikipedia dokumleri icin ters yon de calisir.
_ESANLAM_GRUP: Dict[str, tuple] = {
    "deprem": ("deprem", "earthquake", "quake", "seismic"),
    "depremsellik": ("depremsellik", "seismicity"),
    "magnitud": ("magnitud", "magnitude"),
    "sarsinti": ("sarsinti", "seismic", "tremor"),
    "kurtarma": ("kurtarma", "rescue", "recovery"),
    "acil": ("acil", "emergency"),
    "kriz": ("kriz", "crisis"),
    "sel": ("sel", "flood"),
    "taskin": ("taskin", "flooding"),
    "kasirga": ("kasirga", "hurricane"),
    "firtina": ("firtina", "storm"),
    "tornado": ("tornado", "twister"),
    "volkan": ("volkan", "volcano"),
    "erupsiyon": ("erupsiyon", "eruption"),
    "yangin": ("yangin", "fire", "wildfire"),
    "tsunami": ("tsunami",),
    "hava": ("hava", "weather"),
    "sicaklik": ("sicaklik", "temperature"),
    "yagis": ("yagis", "rainfall", "precipitation"),
    "yas": ("yas", "rain", "precipitation"),
    "nem": ("nem", "humidity"),
    "ruzgar": ("ruzgar", "wind"),
    "basinc": ("basinc", "pressure"),
    "bulut": ("bulut", "cloud"),
    "kar": ("kar", "snow"),
    "don": ("don", "frost", "freeze"),
    "siklon": ("siklon", "cyclone", "typhoon"),
    "iklim": ("iklim", "climate"),
    "meteoroloji": ("meteoroloji", "meteorological"),
    "saglik": ("saglik", "health"),
    "hastalik": ("hastalik", "disease", "illness"),
    "enfeksiyon": ("enfeksiyon", "infection"),
    "epidemi": ("epidemi", "epidemic"),
    "pandemi": ("pandemi", "pandemic"),
    "asi": ("asi", "vaccine", "vaccination"),
    "olum": ("olum", "mortality", "death"),
    "yasam": ("yasam", "life", "longevity"),
    "omur": ("omur", "longevity"),
    "nufus": ("nufus", "population"),
    "dogum": ("dogum", "birth", "fertility"),
    "beslenme": ("beslenme", "nutrition"),
    "hijyen": ("hijyen", "hygiene"),
    "su": ("su", "water", "sanitation"),
    "ekonomi": ("ekonomi", "economy", "economic"),
    "enflasyon": ("enflasyon", "inflation"),
    "buyume": ("buyume", "growth"),
    "istihdam": ("istihdam", "employment"),
    "issizlik": ("issizlik", "unemployment"),
    "gelir": ("gelir", "income", "gdp"),
    "borc": ("borc", "debt"),
    "borsa": ("borsa", "stock", "market"),
    "ticaret": ("ticaret", "trade"),
    "cografi": ("cografi", "geography", "geographic"),
    "ulke": ("ulke", "country", "countries"),
    "sehir": ("sehir", "city"),
    "koordinat": ("koordinat", "coordinate", "latitude", "longitude"),
    "dil": ("dil", "language", "linguistic"),
    "sozluk": ("sozluk", "dictionary"),
    "ansiklopedi": ("ansiklopedi", "encyclopedia"),
    "bilgi": ("bilgi", "information", "knowledge"),
    "tarih": ("tarih", "history", "historical"),
    "kultur": ("kultur", "culture"),
    "din": ("din", "religion"),
    "spor": ("spor", "sport"),
    "futbol": ("futbol", "football", "soccer"),
    "enerji": ("enerji", "energy"),
    "elektrik": ("elektrik", "electricity", "power"),
    "emisyon": ("emisyon", "emission", "co2", "carbon"),
    "kirlilik": ("kirlilik", "pollution"),
    "kamu": ("kamu", "government", "public"),
}


def _esanalim_tablosu() -> Dict[str, tuple]:
    """Her yuzey formunu, ait oldugu kavram grubunun tum formlariyla esler."""
    tablo: Dict[str, tuple] = {}
    for grup in _ESANLAM_GRUP.values():
        for form in grup:
            sat = list(tablo.get(form, ()))
            for diger in grup:
                if diger not in sat:
                    sat.append(diger)
            tablo[form] = tuple(sat)
    return tablo


_ESANLAM = _esanalim_tablosu()

_SEMA_BELGE = (
    "CREATE TABLE IF NOT EXISTS belgeler("
    "id INTEGER PRIMARY KEY, bolum TEXT, baslik TEXT, kaynak_id TEXT, "
    "url TEXT, yol TEXT, tarih TEXT, metin TEXT)")
_SEMA_FTS = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS belgeler_fts USING fts5("
    "baslik, metin, content='belgeler', content_rowid='id', "
    "tokenize=\"unicode61 remove_diacritics 2\")")
_SEMA_META = (
    "CREATE TABLE IF NOT EXISTS meta(anahtar TEXT PRIMARY KEY, deger TEXT)")


# ---------------------------------------------------------------------
# Metin yardimcilari
# ---------------------------------------------------------------------

def _ascii_tablosu() -> dict:
    """Latin/Yunan/Kiril karakterlerini ASCII karsiliklarına ceviren tablo.

    Tablo bir kez kurulur. str.translate C hizinda calistigi icin
    karakter basina Python dongusunden (ve unicodedata.normalize'dan)
    cok daha hizlidir.

    NOT: FTS5 tokenizer'i (unicode61 remove_diacritics 2) zaten aksanlari
    kaldirip kucuk harfe indirir; buradaki tablo Turkce'nin noktasiz i
    (i) ve I-ustu nokta (I) gibi normalize edilmeyen harflerini
    duzeltir.
    """
    tablo = {}
    for cp in range(0x00C0, 0x0530):
        ch = chr(cp)
        if ch.isascii():
            continue
        ayrisim = unicodedata.normalize("NFKD", ch)
        tablo[cp] = "".join(c for c in ayrisim if not unicodedata.combining(c))
    tablo[0x0131] = "i"   # noktasiz i
    tablo[0x0130] = "i"   # I-ustu nokta
    return tablo


_ASCII_TABLO = _ascii_tablosu()


def _katla(metin: str) -> str:
    """Turkce karakterleri ASCII'ye indirger (arama anahtari icin).

    1) Aksanli harfler tabloyla dogrudan ASCII'ye cevrilir
       (s/s, g/g, u/u, o/o, c/c ... otomatik).
    2) Noktasiz i (U+0131) ve I-ustu nokta (U+0130) elle eslenir.
    Sonuc kucuk harfe cevrilir.

    PERFORMANS: Onceki surum karakter basina iki Python dongusu +
    unicodedata.normalize kullaniyordu (0,25 MB/sn). Simdi tablo +
    str.translate ile ayni sonuc ~100 kat hizli uretilir.
    """
    if not metin:
        return ""
    if metin.isascii():
        return metin.lower()
    return metin.translate(_ASCII_TABLO).lower()


def _ayikla(akis, en_fazla: int) -> bytes:
    """Akistan en fazla en_fazla bayt okur."""
    parcalar: List[bytes] = []
    toplam = 0
    while toplam < en_fazla:
        blok = akis.read(65536)
        if not blok:
            break
        parcalar.append(blok)
        toplam += len(blok)
    return b"".join(parcalar)[:en_fazla]


def _metin_oku(yol: str, en_fazla: int = 20 * 1024 * 1024) -> str:
    """Dosyayi metin olarak okur.

    - Duz metin, .gz (gzip) ve .bz2 (bzip2) desteklenir; sikistirilmis
      dosyalar akis halinde (streaming) acilir.
    - Ilk 8 KB icinde NUL bayti varsa dosya ikili sayilir (netCDF, pbf,
      resim...) ve "" doner.
    - Okunamayan/bozuk dosyada "" doner; hata firlatmaz.
    """
    try:
        if not yol or not os.path.isfile(yol):
            return ""
        kucuk = yol.lower()
        if kucuk.endswith(".gz") or kucuk.endswith(".gzip") or kucuk.endswith(".tgz"):
            with gzip.open(yol, "rb") as akis:
                veri = _ayikla(akis, en_fazla)
        elif kucuk.endswith(".bz2"):
            with bz2.open(yol, "rb") as akis:
                veri = _ayikla(akis, en_fazla)
        else:
            if kucuk.endswith(_IKILI_UZANTI):
                return ""
            with open(yol, "rb") as fh:
                veri = fh.read(en_fazla)
    except Exception:
        return ""
    if not veri:
        return ""
    if b"\x00" in veri[:_IKILI_ESIK]:
        return ""
    return veri.decode("utf-8", "replace")


def _son_bolme(metin: str, boyut: int) -> int:
    """Verilen pencere icinde tercih edilen satir sonunu bulur."""
    dilim = metin.rfind("\n\n", 0, boyut)
    if dilim > 0:
        return dilim + 2
    dilim = metin.rfind("\n", 0, boyut)
    if dilim > 0:
        return dilim + 1
    return boyut


def _parcala(metin: str, boyut: int = 3000) -> list:
    """Metni ~boyut karakterlik parcalara boler.

    Kirpma noktasi olarak once bos satir, sonra satir sonu tercih edilir.
    """
    if not metin:
        return []
    try:
        boyut = int(boyut)
    except Exception:
        boyut = _PARCA_BOYUTU
    if boyut < 200:
        boyut = 200
    parcalar: List[str] = []
    kalan = metin
    while kalan:
        if len(kalan) <= boyut:
            parcalar.append(kalan)
            break
        dilim = _son_bolme(kalan, boyut)
        parcalar.append(kalan[:dilim])
        kalan = kalan[dilim:]
    return [p for p in (x.strip() for x in parcalar) if p]


def _alinti(metin: str, uzunluk: int = 220) -> str:
    """Tek satirlik kisa alinti uretir."""
    s = re.sub(r"\s+", " ", metin or "").strip()
    if len(s) > uzunluk:
        s = s[:uzunluk].rsplit(" ", 1)[0] + "..."
    return s


def _bolum_norm(deger: Any) -> str:
    """Bölum adini normalizer; bilinmeyen degerler 'diger' olur."""
    ad = str(deger or "").strip().lower()
    if ad in BOLUMLER:
        return ad
    return "diger"


def _simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------
# Veritabani yardimcilari
# ---------------------------------------------------------------------

def _baglan(yol: Optional[str] = None) -> Optional[sqlite3.Connection]:
    """Veritabanina baglanir; gerekirse klasoru ve DB dosyasini olusturur."""
    hedef = yol or DB_YOLU
    try:
        klasor = os.path.dirname(os.path.abspath(hedef))
        if klasor and not os.path.isdir(klasor):
            os.makedirs(klasor, exist_ok=True)
        con = sqlite3.connect(hedef, timeout=30)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            pass
        return con
    except Exception:
        return None


def _tablolari_kur(con: sqlite3.Connection) -> None:
    con.execute(_SEMA_BELGE)
    con.execute(_SEMA_FTS)
    con.execute(_SEMA_META)


def _tablolari_sil(con: sqlite3.Connection) -> None:
    """Indeksi bastan kurmak icin tablolari dusurur."""
    for ddl in ("DROP TABLE IF EXISTS belgeler_fts",
                "DROP TABLE IF EXISTS belgeler",
                "DROP TABLE IF EXISTS meta"):
        try:
            con.execute(ddl)
        except sqlite3.Error:
            pass


def _meta_yaz(con: sqlite3.Connection, anahtar: str, deger: str) -> None:
    try:
        con.execute("INSERT OR REPLACE INTO meta(anahtar, deger) VALUES (?,?)",
                    (anahtar, deger))
    except sqlite3.Error:
        pass


def _meta_oku(con: sqlite3.Connection, anahtar: str) -> str:
    try:
        satir = con.execute("SELECT deger FROM meta WHERE anahtar = ?",
                            (anahtar,)).fetchone()
        if satir and satir["deger"]:
            return str(satir["deger"])
    except sqlite3.Error:
        pass
    return ""


# ---------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------

def _manifest_oku() -> dict:
    """manifest.json dosyasini okur. Bozuk/eksik dosyada {} doner."""
    try:
        with open(MANIFEST_YOLU, "r", encoding="utf-8") as fh:
            veri = json.load(fh)
        if isinstance(veri, dict):
            return veri
    except Exception:
        pass
    return {}


def _baslik_uret(metin: str, yol: str, kaynak: dict = None,
                  dosya: dict = None) -> str:
    """Belge basligini uretir.

    Siradan metin dosyalarinda ilk bos olmayan satir kullanilir.
    Yapisal dosyalarda (JSON/GeoJSON/CSV/XML) ilk satir anlamsiz oldugu
    icin icerikten anlamli bir alan (place / title / <title>) aranir; bulunamazsa
    kaynak adi + dosya adi gosterilir.
    """
    metin = metin or ""
    ad = os.path.basename(yol)
    temel = ad.lower()
    for ek in (".bz2", ".gz", ".xz", ".zst"):
        if temel.endswith(ek):
            temel = temel[:-len(ek)]
    yapisal = temel.endswith((".json", ".geojson", ".ndjson", ".csv", ".tsv",
                               ".xml", ".pbf", ".zip"))

    if yapisal:
        for desen in (r'"place"\s*:\s*"([^"]{3,90})"',
                      r'"title"\s*:\s*"([^"]{3,110})"',
                      r'"name"\s*:\s*"([^"]{3,110})"',
                      r"<title>(.*?)</title>"):
            es = re.search(desen, metin, re.S)
            if es:
                deger = " ".join(es.group(1).split())
                if deger:
                    return deger[:120]

    ilk = ""
    for satir in metin.splitlines():
        s = satir.strip()
        if s:
            ilk = s
            break
    if ilk and not yapisal and not ilk.startswith(("{", "[")):
        return ilk[:120]

    kaynak_adi = str((kaynak or {}).get("ad") or "").strip()
    dosya_adi = str((dosya or {}).get("dosya") or ad).strip()
    if kaynak_adi and dosya_adi:
        return (kaynak_adi + " - " + dosya_adi)[:120]
    if kaynak_adi:
        return kaynak_adi[:120]
    return (dosya_adi or ad)[:120]


# ---------------------------------------------------------------------
# Indeksleme
# ---------------------------------------------------------------------

def _yol_duzelt(yol: str, kaynak: dict, dosya: dict) -> str:
    """Manifest'teki yol tasindiysa guncel konuma geri basar.

    Veri klasoru tasindiginda (orn. masaustu duzenlemesi) manifest eski
    yollari tasimaya devam eder. Eski yol bulunamazsa dosya VERI_KLASORU
    altinda ayni bolum/kaynak/dosya adi ile yeniden aranir.
    """
    yol = os.path.abspath(yol)
    if os.path.isfile(yol):
        return yol
    bolum = str(kaynak.get("bolum") or "diger")
    k_id = str(kaynak.get("id") or "")
    ad = str(dosya.get("dosya") or os.path.basename(yol))
    ad = ad.replace(chr(92), "/").split("/")[-1]
    deneme = os.path.join(VERI_KLASORU, bolum, k_id, ad)
    if os.path.isfile(deneme):
        return deneme
    return yol


def indeksle(bolum: str = None, ilerleme=None) -> dict:
    """Veri korpusunu (yeniden) indeksler.

    Parametreler:
      bolum    : yalnizca bu bolum indekslensin (None ise tum bolumler)
      ilerleme : istege bagli geri cagirma; her dosya icin mesaj alir

    Doner:
      {"belge": n, "dosya": n, "hata": n, "sure_sn": float, "bolumler": {...}}

    Notlar:
      - Tablolar bastan kurulur (eski indeks silinir).
      - manifest.json yoksa sifir sayaclarla doner.
      - Eksik/ikili/okunamayan dosyalar atlanir ve "hata" sayacina girer.
    """
    baslangic = time.time()
    sonuc: Dict[str, Any] = {"belge": 0, "dosya": 0, "hata": 0,
                              "sure_sn": 0.0, "bolumler": {}}
    veri = _manifest_oku()
    kaynaklar = veri.get("kaynaklar") or []
    if not isinstance(kaynaklar, list):
        kaynaklar = []

    hedef = _bolum_norm(bolum) if bolum else None

    with _KILIT:
        con = _baglan()
        if con is None:
            sonuc["sure_sn"] = round(time.time() - baslangic, 3)
            return sonuc
        try:
            _tablolari_sil(con)
            _tablolari_kur(con)
            _meta_yaz(con, "son_indeks", _simdi())
            con.commit()

            satir = con.execute(
                "SELECT COALESCE(MAX(id), 0) FROM belgeler").fetchone()
            sonraki_id = int(satir[0] or 0) + 1

            for kaynak in kaynaklar:
                if not isinstance(kaynak, dict):
                    sonuc["hata"] += 1
                    continue
                kaynak_id = str(kaynak.get("id") or "").strip()
                bol = _bolum_norm(kaynak.get("bolum"))
                if hedef and bol != hedef:
                    continue
                kaynak_url = str(kaynak.get("url") or "").strip()
                dosyalar = kaynak.get("dosyalar") or []
                if not isinstance(dosyalar, list):
                    continue
                for dosya in dosyalar:
                    if not isinstance(dosya, dict):
                        sonuc["hata"] += 1
                        continue
                    yol = str(dosya.get("yol") or "").strip()
                    if not yol:
                        sonuc["hata"] += 1
                        continue
                    yol = _yol_duzelt(yol, kaynak, dosya)
                    sonuc["dosya"] += 1
                    _bildir(ilerleme, "Indeksleniyor: " + os.path.basename(yol))
                    if not os.path.isfile(yol):
                        sonuc["hata"] += 1
                        continue
                    metin = _metin_oku(yol)
                    if not metin.strip():
                        sonuc["hata"] += 1
                        continue
                    baslik = _baslik_uret(metin, yol, kaynak, dosya)
                    url = str(dosya.get("url") or kaynak_url or "").strip()
                    tarih = str(dosya.get("tarih")
                                or kaynak.get("tarih")
                                or veri.get("guncelleme") or "").strip()
                    for parca in _parcala(metin, _PARCA_BOYUTU):
                        con.execute(
                            "INSERT INTO belgeler(id, bolum, baslik, kaynak_id,"
                            " url, yol, tarih, metin) VALUES (?,?,?,?,?,?,?,?)",
                            (sonraki_id, bol, baslik, kaynak_id, url, yol,
                             tarih, parca))
                        con.execute(
                            "INSERT INTO belgeler_fts(rowid, baslik, metin)"
                            " VALUES (?,?,?)",
                            (sonraki_id, _katla(baslik), _katla(parca)))
                        sonraki_id += 1
                        sonuc["belge"] += 1
                        sonuc["bolumler"][bol] = sonuc["bolumler"].get(bol, 0) + 1
                con.commit()
            con.commit()
        except Exception:
            try:
                con.rollback()
            except sqlite3.Error:
                pass
        finally:
            try:
                con.close()
            except Exception:
                pass

    sonuc["sure_sn"] = round(time.time() - baslangic, 3)
    return sonuc


def _bildir(ilerleme, mesaj: str) -> None:
    """Ilerleme geri cagirmasini guvenli sekilde yapar."""
    if not callable(ilerleme):
        return
    try:
        ilerleme(mesaj)
    except Exception:
        pass


# ---------------------------------------------------------------------
# Arama
# ---------------------------------------------------------------------

def _fts_sorgu(sorgu: str) -> str:
    """Kullanici metnini guvenli bir FTS5 MATCH ifadesine cevirir.

    Turkce karakterler katlanir, her kelime tirnak icine alinir; boylece
    FTS5 sozdizimi hatalari (tirnaksiz karakter vb.) olusmaz.
    """
    katlanmis = _katla(sorgu or "")
    kelimeler = re.findall(r"[a-z0-9]+", katlanmis)
    benzersiz: List[str] = []
    for k in kelimeler:
        if not k:
            continue
        adaylar = _ESANLAM.get(k, (k,))
        for t in adaylar:
            if t and t not in benzersiz:
                benzersiz.append(t)
            if len(benzersiz) >= _SORGULIMIT:
                break
        if len(benzersiz) >= _SORGULIMIT:
            break
    return " OR ".join('"%s"' % k for k in benzersiz)


def ara(sorgu: str, bolum: str = None, limit: int = 10) -> list:
    """FTS5 ile arama yapar.

    Parametreler:
      sorgu : arama metni (bos ise en son belgeler doner)
      bolum : bolum filtresi (None ise tum bolumler)
      limit : 1..50 arasi (asilirsa kirpilir)

    Doner: [{"baslik", "bolum", "url", "yol", "alinti", "alaka", "tarih"}, ...]
    Not: alaka degeri FTS5 bm25 skoru (dusuk = daha iyi eslesme).
    """
    try:
        limit = int(limit)
    except Exception:
        limit = 10
    limit = max(1, min(50, limit))
    bolum_filtre = str(bolum or "").strip()

    # Veri seti henuz kurulmadiysa arama bos doner.
    if not os.path.isfile(MANIFEST_YOLU):
        return []

    con = _baglan()
    if con is None:
        return []
    try:
        metin = str(sorgu or "").strip()
        if not metin:
            return _son_belgeler(con, bolum_filtre, limit)
        eslesme = _fts_sorgu(metin)
        if not eslesme:
            return []
        sql = ("SELECT b.baslik AS baslik, b.bolum AS bolum, b.url AS url,"
               " b.yol AS yol, b.tarih AS tarih, b.metin AS metin,"
               " snippet(belgeler_fts, 1, '', '', ' ... ', 12) AS alinti,"
               " bm25(belgeler_fts) AS alaka"
               " FROM belgeler_fts JOIN belgeler b ON b.id = belgeler_fts.rowid"
               " WHERE belgeler_fts MATCH ?")
        args: List[Any] = [eslesme]
        if bolum_filtre:
            sql += " AND b.bolum = ?"
            args.append(bolum_filtre)
        sql += " ORDER BY alaka, b.tarih DESC LIMIT ?"
        args.append(limit)
        satirlar = con.execute(sql, args).fetchall()
        return [_sonuc_sozlugu(s) for s in satirlar]
    except sqlite3.Error:
        return []
    except Exception:
        return []
    finally:
        try:
            con.close()
        except Exception:
            pass


def _son_belgeler(con: sqlite3.Connection, bolum_filtre: str,
                   limit: int) -> list:
    """Bos sorgu icin en son eklenen belgeleri doner."""
    sql = ("SELECT baslik, bolum, url, yol, tarih, metin FROM belgeler")
    args: List[Any] = []
    if bolum_filtre:
        sql += " WHERE bolum = ?"
        args.append(bolum_filtre)
    sql += " ORDER BY tarih DESC, id DESC LIMIT ?"
    args.append(limit)
    try:
        satirlar = con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    return [{"baslik": s["baslik"] or "", "bolum": s["bolum"] or "",
             "url": s["url"] or "", "yol": s["yol"] or "",
             "alinti": _alinti(s["metin"]), "alaka": 0.0,
             "tarih": s["tarih"] or ""} for s in satirlar]


def _sonuc_sozlugu(satir: sqlite3.Row) -> dict:
    """DB satirini API sozlugune cevirir."""
    alinti = satir["alinti"] or ""
    if not alinti.strip():
        alinti = _alinti(satir["metin"])
    try:
        alaka = round(float(satir["alaka"]), 6)
    except Exception:
        alaka = 0.0
    return {"baslik": satir["baslik"] or "", "bolum": satir["bolum"] or "",
            "url": satir["url"] or "", "yol": satir["yol"] or "",
            "alinti": alinti, "alaka": alaka, "tarih": satir["tarih"] or ""}


# ---------------------------------------------------------------------
# Durum
# ---------------------------------------------------------------------

def _disk_bayt(klasor: str, en_fazla: int = _DOSYA_SINIRI) -> int:
    """Veri klasorunun toplam boyutu (bayt). Yürüyüş sınırlıdır."""
    toplam = 0
    sayac = 0
    if not klasor or not os.path.isdir(klasor):
        return 0
    try:
        for _kok, _dirler, dosyalar in os.walk(klasor):
            for ad in dosyalar:
                if sayac >= en_fazla:
                    return toplam
                sayac += 1
                try:
                    toplam += os.path.getsize(os.path.join(_kok, ad))
                except OSError:
                    pass
    except Exception:
        pass
    return toplam


def durum() -> dict:
    """Indeks ve veri seti durumu (arayuz / API icin)."""
    sonuc: Dict[str, Any] = {
        "db": DB_YOLU,
        "belge": 0,
        "kaynak": 0,
        "bolumler": {},
        "bayt": 0,
        "son_indeks": "",
        "manifest": os.path.isfile(MANIFEST_YOLU),
        "veri_klasoru": VERI_KLASORU,
        "disk_bayt": _disk_bayt(VERI_KLASORU),
    }
    if not os.path.isfile(DB_YOLU):
        return sonuc
    con = _baglan()
    if con is None:
        return sonuc
    try:
        satir = con.execute(
            "SELECT COUNT(*) AS n, COUNT(DISTINCT kaynak_id) AS k,"
            " COALESCE(SUM(LENGTH(CAST(metin AS BLOB))), 0) AS b"
            " FROM belgeler").fetchone()
        sonuc["belge"] = int(satir["n"] or 0)
        sonuc["kaynak"] = int(satir["k"] or 0)
        sonuc["bayt"] = int(satir["b"] or 0)
        for s in con.execute(
                "SELECT bolum, COUNT(*) AS n FROM belgeler GROUP BY bolum"):
            sonuc["bolumler"][s["bolum"] or "diger"] = int(s["n"] or 0)
        sonuc["son_indeks"] = _meta_oku(con, "son_indeks")
    except sqlite3.Error:
        pass
    except Exception:
        pass
    finally:
        try:
            con.close()
        except Exception:
            pass
    return sonuc


def bolum_listesi() -> list:
    """Bolum bazli belge sayilari: [{"bolum": ad, "ad": n}, ...]"""
    liste: List[Dict[str, Any]] = []
    if not os.path.isfile(DB_YOLU):
        return liste
    con = _baglan()
    if con is None:
        return liste
    try:
        for s in con.execute(
                "SELECT bolum, COUNT(*) AS n FROM belgeler"
                " GROUP BY bolum ORDER BY n DESC, bolum ASC"):
            liste.append({"bolum": s["bolum"] or "diger", "ad": int(s["n"] or 0)})
    except sqlite3.Error:
        pass
    except Exception:
        pass
    finally:
        try:
            con.close()
        except Exception:
            pass
    return liste
