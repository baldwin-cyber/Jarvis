# -*- coding: utf-8 -*-
r"""Toplu veri indirici: internet kesintisinde kullanilacak yerel veri deposu.

Kullanim:
  python tools\fetch-datasets.py list
  python tools\fetch-datasets.py status
  python tools\fetch-datasets.py fetch --target-gb 40
  python tools\fetch-datasets.py fetch --section hava_durumu,saglik --dry-run

Davranis:
  * Katalog tools\datasets.json dosyasindan okunur (kod degistirmeden).
  * Her dosya onceki indirmeye devam edebilir (.part + HTTP Range).
  * Durum SQLite veritabaninda tutulur; ozet data\datasets\manifest.json olarak yazilir.
  * Indirme arka planda calisacak sekilde kesilebilir (Ctrl-C).
"""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.request

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERI_KOK = os.path.join(KOK, "data", "datasets")
DB_YOLU = os.path.join(KOK, "data", "dataset-manifest.db")
MANIFEST_JSON = os.path.join(VERI_KOK, "manifest.json")
KATALOG_YOLU = os.path.join(KOK, "tools", "dataset-katalog.json")
LOG_YOLU = os.path.join(KOK, "logs", "fetch-datasets.log")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JarvisDataset/1.0"
GB = 1024.0 * 1024.0 * 1024.0
MB = 1024.0 * 1024.0
ARALIK_SN = 1.2
_SON_ISTEK = {}


def _bekle_ve_kisa(url):
    """Ayni sunucuya cok hizli istek atilmasini engeller (429 korumasi)."""
    parcalar = url.split("/")
    host = parcalar[2] if len(parcalar) > 2 else url
    son = _SON_ISTEK.get(host, 0.0)
    kalan = ARALIK_SN - (time.time() - son)
    if kalan > 0:
        time.sleep(kalan)
    _SON_ISTEK[host] = time.time()


def log(mesaj):
    zaman = time.strftime("%Y-%m-%d %H:%M:%S")
    satir = "[" + zaman + "] " + mesaj
    print(satir, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG_YOLU), exist_ok=True)
        with open(LOG_YOLU, "a", encoding="utf-8") as fh:
            fh.write(satir + chr(10))
    except Exception:
        pass


def db_ac():
    os.makedirs(os.path.dirname(DB_YOLU), exist_ok=True)
    con = sqlite3.connect(DB_YOLU, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("""CREATE TABLE IF NOT EXISTS dosyalar(
        kaynak_id TEXT, dosya TEXT, url TEXT, yol TEXT,
        bayt INTEGER DEFAULT 0, sha256 TEXT, durum TEXT, hata TEXT,
        indirilme TEXT, deneme INTEGER DEFAULT 0, boyut INTEGER DEFAULT 0,
        PRIMARY KEY(kaynak_id, dosya))""")
    con.commit()
    return con


def katalog_yukle():
    """Katalogu okur; iki dosya adi da desteklenir (canli + yedek katalog)."""
    adaylar = [
        os.path.join(KOK, "tools", "datasets.json"),
        os.path.join(KOK, "tools", "dataset-catalog.json"),
    ]
    for yol in adaylar:
        if not os.path.exists(yol):
            continue
        try:
            with open(yol, "r", encoding="utf-8") as fh:
                kaynaklar = json.load(fh).get("kaynaklar", [])
            if kaynaklar:
                return kaynaklar
        except Exception:
            continue
    return []


def hedefler(kaynak):
    """Katalog kaynagini indirilecek dosya listesine acar."""
    tip = kaynak.get("tip", "sabit")
    cikti = []
    if tip == "coklu":
        for d in kaynak.get("dosyalar", []):
            kayit = {"url": d["url"], "dosya": d["dosya"]}
            if d.get("range_mb"):
                kayit["range_mb"] = d["range_mb"]
            if d.get("acik"):
                kayit["acik"] = True
            if d.get("guncelle"):
                kayit["guncelle"] = True
            cikti.append(kayit)
    elif tip == "sabit":
        cikti.append({"url": kaynak["url"], "dosya": kaynak["dosya"]})
    elif tip == "api":
        sablon = kaynak["url_sablon"]
        for k in kaynak.get("kayitlar", []):
            cikti.append({"url": sablon.format(**k), "dosya": str(k.get("ad", "kayit")) + ".json"})
    return cikti


def url_olcugu(url):
    """Dosyanin toplam boyutunu ogrenir (Range istegi ile). None = bilinmiyor."""
    try:
        istek = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
        with urllib.request.urlopen(istek, timeout=30) as cev:
            ar = cev.headers.get("Content-Range")
            if ar and "/" in ar:
                return int(ar.split("/")[-1])
            uz = cev.headers.get("Content-Length")
            if uz:
                return int(uz)
    except Exception:
        return None
    return None


def sha256_hesapla(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as fh:
        while True:
            blok = fh.read(4 * 1024 * 1024)
            if not blok:
                break
            h.update(blok)
    return h.hexdigest()


def indir(url, hedef, bekle=5, limit_mb=0):
    """Indirir; devam edebilir. Doner: (basarili, hata_mesaji, bayt).

    limit_mb verilirse sadece dosyanin basindaki o kadar MB indirilir
    (devasa dump'lar icin; HTTP Range destekleyen sunucularda).
    """
    parca = hedef + ".part"
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    mevcut = os.path.getsize(parca) if os.path.exists(parca) else 0
    limit_bayt = int(limit_mb * MB) if limit_mb else 0
    son_hata = ""
    for den in range(1, bekle + 1):
        basliklar = {"User-Agent": UA}
        mod = "wb"
        if limit_bayt:
            basliklar["Range"] = "bytes=" + str(mevcut) + "-" + str(limit_bayt - 1)
            mod = "ab" if mevcut > 0 else "wb"
        elif mevcut > 0:
            basliklar["Range"] = "bytes=" + str(mevcut) + "-"
            mod = "ab"
        _bekle_ve_kisa(url)
        try:
            istek = urllib.request.Request(url, headers=basliklar)
            with urllib.request.urlopen(istek, timeout=120) as cev:
                if mevcut > 0 and cev.status == 200:
                    mod = "wb"
                    mevcut = 0
                son_yazma = time.time()
                yazilan = mevcut
                with open(parca, mod) as fh:
                    while True:
                        blok = cev.read(1024 * 256)
                        if not blok:
                            break
                        fh.write(blok)
                        yazilan += len(blok)
                        if limit_bayt and yazilan >= limit_bayt:
                            break
                        if time.time() - son_yazma > 20:
                            son_yazma = time.time()
                            log("    " + os.path.basename(hedef) + " " + str(int(yazilan / MB)) + " MB")
            os.replace(parca, hedef)
            return True, "", os.path.getsize(hedef)
        except urllib.error.HTTPError as e:
            son_hata = "HTTP " + str(e.code)
            if e.code == 416:
                os.replace(parca, hedef)
                return True, "", os.path.getsize(hedef)
            if e.code in (404, 403, 401):
                break
            if e.code == 429:
                # Sunucu hiz limiti: daha uzun bekle ve yeniden dene.
                log("    hiz limiti (429) - " + str(20 * den) + " sn bekleniyor")
                time.sleep(20 * den)
                continue
        except Exception as e:
            son_hata = str(e)[:120]
        mevcut = os.path.getsize(parca) if os.path.exists(parca) else 0
        log("    hata (" + str(den) + "/" + str(bekle) + "): " + son_hata + " - tekrar denenecek")
        time.sleep(min(30, den * 5))
    return False, son_hata, mevcut


def zip_ac(yol, klasor):
    """Zip dosyasini ayni klasore acar; acilan dosya yollarini doner.

    Boylece ikili zip yerine duz metin dosyasi indekslenir.
    """
    cikti = []
    try:
        import zipfile
        with zipfile.ZipFile(yol) as zf:
            for ad in zf.namelist():
                if ad.endswith("/"):
                    continue
                hedef = os.path.join(klasor, os.path.basename(ad))
                if os.path.exists(hedef) and os.path.getsize(hedef) > 0:
                    cikti.append(hedef)
                    continue
                with zf.open(ad) as src, open(hedef, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                cikti.append(hedef)
    except Exception as exc:
        log("    zip acilamadi (" + os.path.basename(yol) + "): " + str(exc)[:80])
    return cikti


def manifest_yaz(con):
    """Veritabanindan ozet manifest.json uretir (arama motoru bunu okur)."""
    kaynaklar = katalog_yukle()
    satirlar = con.execute("SELECT kaynak_id, dosya, url, yol, bayt, sha256, durum, indirilme"
                           " FROM dosyalar WHERE durum = ?", ("tamam",)).fetchall()
    gruplu = {}
    for k_id, dosya, url, yol, bayt, sha, durum, tarih in satirlar:
        gruplu.setdefault(k_id, []).append({"dosya": dosya, "url": url, "yol": yol,
                                            "bayt": bayt, "sha256": sha, "tarih": tarih})
    cikti = []
    for kaynak in kaynaklar:
        k_id = kaynak.get("id")
        if k_id not in gruplu:
            continue
        cikti.append({"id": k_id, "bolum": kaynak.get("bolum", "diger"),
                      "ad": kaynak.get("ad", k_id), "lisans": kaynak.get("lisans", ""),
                      "url": kaynak.get("url", ""), "dosyalar": gruplu[k_id]})
    os.makedirs(VERI_KOK, exist_ok=True)
    veri = {"surum": 1, "guncelleme": time.strftime("%Y-%m-%dT%H:%M:%S"), "kaynaklar": cikti}
    tmp = MANIFEST_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(veri, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, MANIFEST_JSON)
    return len(cikti), len(satirlar)


def katalog_listele():
    kaynaklar = katalog_yukle()
    print("ID".ljust(24), "BOLUM".ljust(12), "DOSYA".ljust(6), "ONCELIK".ljust(9), "AD")
    for k in kaynaklar:
        n = len(hedefler(k))
        print(str(k.get("id", "")).ljust(24), str(k.get("bolum", "")).ljust(12),
              str(n).ljust(6), str(k.get("oncelik", 2)).ljust(9), k.get("ad", "")[:58])
    print(chr(10) + "Toplam kaynak: " + str(len(kaynaklar)))


def durum_yaz(con):
    satir = con.execute("SELECT durum, COUNT(*), SUM(bayt) FROM dosyalar GROUP BY durum").fetchall()
    print("DURUM".ljust(14), "ADET".ljust(7), "TOPLAM")
    for durum, adet, bayt in satir:
        print(str(durum).ljust(14), str(adet).ljust(7), str(int((bayt or 0) / MB)) + " MB")
    try:
        bos = shutil.disk_usage(VERI_KOK).free / GB
        print(chr(10) + "Bos disk: " + str(round(bos, 1)) + " GB")
    except Exception:
        pass
    print("Manifest: " + (MANIFEST_JSON if os.path.exists(MANIFEST_JSON) else "yok"))


def fetch(args):
    kaynaklar = katalog_yukle()
    if args.bolumler:
        istenen = set(x.strip() for x in args.bolumler.split(","))
        kaynaklar = [k for k in kaynaklar if k.get("bolum") in istenen]
    if args.kaynak_id:
        kaynaklar = [k for k in kaynaklar if k.get("id") == args.kaynak_id]
    if not kaynaklar:
        print("Secime uyan kaynak yok.")
        return 1
    kaynaklar.sort(key=lambda k: (k.get("oncelik", 2), len(hedefler(k))))
    os.makedirs(VERI_KOK, exist_ok=True)
    con = db_ac()
    butce = args.hedef_gb * GB
    inen = 0
    tamam = 0
    hatali = 0
    baslangic = time.time()
    try:
        for kaynak in kaynaklar:
            k_id = kaynak.get("id")
            bolum = kaynak.get("bolum", "diger")
            klasor = os.path.join(VERI_KOK, bolum, k_id)
            os.makedirs(klasor, exist_ok=True)
            dosyalar = hedefler(kaynak)
            if args.limit:
                dosyalar = dosyalar[:args.limit]
            for d in dosyalar:
                if inen >= butce:
                    log("Butce doldu (" + str(args.hedef_gb) + " GB) - duruluyor.")
                    return 0
                hedef = os.path.join(klasor, d["dosya"])
                kayit = con.execute("SELECT durum, bayt FROM dosyalar WHERE kaynak_id = ? AND dosya = ?",
                                   (k_id, d["dosya"])).fetchone()
                guncel = bool(kaynak.get("guncelle") or d.get("guncelle"))
                if (kayit and kayit[0] == "tamam" and os.path.exists(hedef)
                        and not guncel):
                    inen += kayit[1] or 0
                    tamam += 1
                    continue
                if args.max_dosya_mb and os.path.exists(hedef):
                    pass
                boyut = url_olcugu(d["url"])
                if args.max_dosya_mb and boyut and boyut > args.max_dosya_mb * MB:
                    log("ATLANDI (limit): " + d["dosya"] + " - " + str(int(boyut / MB)) + " MB")
                    con.execute("INSERT OR REPLACE INTO dosyalar(kaynak_id,dosya,url,yol,durum,hata,deneme)"
                                " VALUES (?,?,?,?,?,?,?)",
                                (k_id, d["dosya"], d["url"], hedef, "atlandi", "boyut limiti", 0))
                    con.commit()
                    continue
                log("INDIRILIYOR: " + k_id + "/" + d["dosya"] + (" (" + str(int(boyut / MB)) + " MB)" if boyut else "")
                    + (" [ilk " + str(d.get("range_mb")) + " MB]" if d.get("range_mb") else ""))
                basarili, hata, bayt = indir(d["url"], hedef, limit_mb=d.get("range_mb") or 0)
                if basarili:
                    sa = sha256_hesapla(hedef)
                    con.execute("INSERT OR REPLACE INTO dosyalar(kaynak_id,dosya,url,yol,bayt,sha256,durum,hata,indirilme,deneme,boyut)"
                                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (k_id, d["dosya"], d["url"], hedef, bayt, sa, "tamam", "",
                                 time.strftime("%Y-%m-%dT%H:%M:%S"), 1, boyut or 0))
                    con.commit()
                    inen += bayt
                    tamam += 1
                    log("    TAMAM: " + str(int(bayt / MB)) + " MB")
                    if d.get("acik"):
                        for acilan in zip_ac(hedef, klasor):
                            a_bayt = os.path.getsize(acilan)
                            a_sa = sha256_hesapla(acilan)
                            con.execute("INSERT OR REPLACE INTO dosyalar(kaynak_id,dosya,url,yol,bayt,sha256,durum,hata,indirilme,deneme,boyut)"
                                        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                        (k_id, os.path.basename(acilan), d["url"], acilan,
                                         a_bayt, a_sa, "tamam", "",
                                         time.strftime("%Y-%m-%dT%H:%M:%S"), 1, a_bayt))
                            log("    ACIK: " + os.path.basename(acilan) + " ("
                                + str(int(a_bayt / MB)) + " MB)")
                        con.commit()
                else:
                    con.execute("INSERT OR REPLACE INTO dosyalar(kaynak_id,dosya,url,yol,durum,hata,deneme)"
                                " VALUES (?,?,?,?,?,?,?)",
                                (k_id, d["dosya"], d["url"], hedef, "hata", hata, 3))
                    con.commit()
                    hatali += 1
                    log("    BASARISIZ: " + hata)
                n_say, n_dosya = manifest_yaz(con)
        n_say, n_dosya = manifest_yaz(con)
    finally:
        try:
            manifest_yaz(con)
        except Exception:
            pass
        con.close()
    sure = time.time() - baslangic
    log("=" * 56)
    log("Bitti: " + str(tamam) + " dosya tamam, " + str(hatali) + " hata, " +
        str(round(inen / GB, 2)) + " GB, " + str(int(sure)) + " sn")
    return 0


def main():
    ay = argparse.ArgumentParser(description="Jarvis yerel veri deposu indiricisi")
    ay.add_argument("komut", choices=["list", "status", "fetch"], help="islem")
    ay.add_argument("--target-gb", type=float, default=40.0, dest="hedef_gb", help="toplam indirme butcesi (GB)")
    ay.add_argument("--section", dest="bolumler", default="", help="bolum filtresi (virgulle ayirilmis)")
    ay.add_argument("--id", dest="kaynak_id", default="", help="tek kaynak indir")
    ay.add_argument("--limit", type=int, default=0, help="kaynak basina dosya limiti")
    ay.add_argument("--max-dosya-mb", type=float, default=0, dest="max_dosya_mb", help="bu boyuttan buyuk dosyalari atla")
    ay.add_argument("--dry-run", action="store_true", dest="dry_run", help="indirmeden listele")
    args = ay.parse_args()
    if args.komut == "list":
        katalog_listele()
        return 0
    con = db_ac()
    try:
        if args.komut == "status":
            durum_yaz(con)
            return 0
        if args.dry_run:
            kaynaklar = katalog_yukle()
            if args.bolumler:
                istenen = set(x.strip() for x in args.bolumler.split(","))
                kaynaklar = [k for k in kaynaklar if k.get("bolum") in istenen]
            if args.kaynak_id:
                kaynaklar = [k for k in kaynaklar if k.get("id") == args.kaynak_id]
            kaynaklar.sort(key=lambda k: (k.get("oncelik", 2), len(hedefler(k))))
            toplam = 0
            for k in kaynaklar:
                n = len(hedefler(k))
                toplam += n
                print(str(k.get("id", "")).ljust(24), str(k.get("bolum", "")).ljust(12),
                      str(n).ljust(5), "dosya")
            print(chr(10) + "Toplam dosya: " + str(toplam))
            return 0
        return fetch(args)
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
