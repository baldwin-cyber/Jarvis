# -*- coding: utf-8 -*-
r"""Jarvis v1.14 - Donanim, model tarayicisi, gorsel, kontrol, bakim testi.

Test edilenler:
  app/donanim.py       - CPU/RAM/GPU taramasi, model katalogu, indirme, oneri
  app/tarayici_kopru.py - model tarayicisi (Edge CDP), sekme listesi, canli onizleme
  app/gorsel.py        - gorsel analiz (Gemini/yerel), ekran goruntusu
  app/kontrol.py       - klavye/fare kontrolu, canli ekran, eylem gunlugu
  app/temizlik.py      - guvenli temizlik hedefleri, tarama, hizlilik analizi
  API uclari           - /api/donanim, /api/model-katalog, /api/ilk-acilis,
                         /api/tarayici/*, /api/gorsel/*, /api/kontrol/*,
                         /api/temizlik/*, /api/hizlilik

Kullanim: python tools\test-v14.py [--canli]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

GECTI = 0
KALDI = 0
HATALAR = []
BILGILER = []

API = "http://127.0.0.1:8000"


def gecti(ad: str, mesaj: str = "") -> None:
    global GECTI
    GECTI += 1
    print("  [GECTI] " + ad + ((" | " + mesaj) if mesaj else ""))


def kaldi(ad: str, mesaj: str = "") -> None:
    global KALDI
    KALDI += 1
    HATALAR.append(ad + ((" | " + mesaj) if mesaj else ""))
    print("  [KALDI] " + ad + ((" | " + mesaj) if mesaj else ""))


def esit(ad: str, gercek: object, beklenen: object) -> None:
    if gercek == beklenen:
        gecti(ad, str(gercek))
    else:
        kaldi(ad, "beklenen " + str(beklenen) + ", gelen " + str(gercek))


def dogru(ad: str, kosul: bool, mesaj: str = "") -> None:
    if kosul:
        gecti(ad, mesaj)
    else:
        kaldi(ad, mesaj)


def api_yol(yol: str) -> object:
    try:
        istek = urllib.request.Request(API + yol,
                                       headers={"Accept": "application/json"})
        with urllib.request.urlopen(istek, timeout=120) as cev:
            return json.loads(cev.read().decode("utf-8", "replace"))
    except Exception as exc:
        return {"ok": False, "hata": str(exc)}


def api_gonder(yol: str, govde: dict) -> object:
    try:
        veri = json.dumps(govde).encode("utf-8")
        istek = urllib.request.Request(
            API + yol, data=veri,
            headers={"Content-Type": "application/json",
                     "Accept": "application/json"}, method="POST")
        with urllib.request.urlopen(istek, timeout=120) as cev:
            return json.loads(cev.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read().decode("utf-8", "replace"))
        except Exception:
            return {"ok": False, "hata": "HTTP " + str(exc.code)}
    except Exception as exc:
        return {"ok": False, "hata": str(exc)}


def test_donanim() -> None:
    print("\n[donanim.py]")
    try:
        import donanim
    except Exception as exc:
        kaldi("donanim importu", str(exc))
        return
    rapor = donanim.donanim_tara()
    dogru("donanim_tara calisiyor", isinstance(rapor, dict))
    dogru("CPU bilgisi var", bool(rapor["cpu"]["ad"]) or rapor["cpu"]["mantik"] > 0,
          str(rapor["cpu"]["ad"])[:40])
    dogru("RAM bilgisi var", rapor["ram"]["toplam_mb"] > 0,
          str(rapor["ram_gb"]) + " GB")
    dogru("GPU bilgisi var", isinstance(rapor["gpu"], dict))
    dogru("disk bilgisi var", rapor["disk"]["toplam_gb"] > 0)
    katalog = donanim.model_katalog(rapor)
    dogru("model katalogu dolu", len(katalog) >= 5, str(len(katalog)) + " model")
    dogru("katalogta 1.5B var",
          any("1.5" in str(x.get("ad", "")) for x in katalog))
    dogru("katalogta mmproj var",
          any("mmproj" in str(x.get("id", "")) for x in katalog))
    oneri = donanim.model_onerisi(rapor)
    dogru("model onerisi var", bool(oneri.get("model_id")),
          str(oneri.get("ad")))
    dogru("baglam onerisi 4096-16384",
          4096 <= int(oneri.get("baglam", 0)) <= 16384,
          str(oneri.get("baglam")))
    ilk = donanim.ilk_acilis()
    dogru("ilk acilis akisi", len(ilk.get("adimlar", [])) == 4)
    dogru("ilk acilis model onerisi", bool(ilk.get("oneri", {}).get("ad")))
    durum = donanim.model_durumu()
    dogru("model durumu listesi", isinstance(durum.get("diskte"), list))


def test_tarayici() -> None:
    print("\n[tarayici_kopru.py]")
    try:
        import tarayici_kopru
    except Exception as exc:
        kaldi("tarayici_kopru importu", str(exc))
        return
    yol = tarayici_kopru.tarayici_yolu()
    dogru("tarayici bulundu", bool(yol), yol[-40:])
    durum = tarayici_kopru.durum()
    dogru("tarayici durumu", isinstance(durum, dict))
    dogru("sekme listesi tipi",
          isinstance(tarayici_kopru.sekme_listesi(), list))
    gunluk = tarayici_kopru.gezinti_gunlugu()
    dogru("gezinti gunlugu", isinstance(gunluk, dict))
    pencereler = tarayici_kopru._tum_pencereler()
    dogru("pencere listesi", isinstance(pencereler, list),
          str(len(pencereler)) + " pencere")


def test_gorsel() -> None:
    print("\n[gorsel.py]")
    try:
        import gorsel
    except Exception as exc:
        kaldi("gorsel importu", str(exc))
        return
    durum = gorsel.gorsel_durum()
    dogru("gorsel durumu", isinstance(durum, dict))
    dogru("gemini anahtari var", durum.get("gemini_anahtar", 0) > 0,
          str(durum.get("gemini_anahtar")))
    dogru("ekran analizi acik", durum.get("ekran") is True)
    veri, mime = gorsel.kisalt(b"gorsel verisi")
    dogru("kisalt calisiyor", isinstance(veri, bytes) and bool(mime), mime)
    dogru("varsayilan soru", len(gorsel.VARSAYILAN_SORU) > 10)


def test_kontrol() -> None:
    print("\n[kontrol.py]")
    try:
        import kontrol
    except Exception as exc:
        kaldi("kontrol importu", str(exc))
        return
    durum = kontrol.durum()
    dogru("kontrol durumu", isinstance(durum, dict))
    dogru("klavye hazir", durum.get("klavye") == "hazir")
    dogru("ekran cozunurlugu", durum["ekran"]["genislik"] > 0,
          str(durum["ekran"]["genislik"]) + "x" + str(durum["ekran"]["yukseklik"]))
    if not kontrol.AKTIF:
        sonuc = kontrol.yaz("test")
        dogru("kapaliyken yazma engellendi", sonuc.get("ok") is False,
              str(sonuc.get("not")))
    kontrol.aktif_ac()
    dogru("kontrol acildi", kontrol.AKTIF is True)
    akis = kontrol.akis()
    dogru("akis gunlugu", isinstance(akis.get("gunluk"), list))
    dogru("kontrol kapatildi", kontrol.durdur().get("ok") is True)
    dogru("kontrol kapali", kontrol.AKTIF is False)


def test_temizlik() -> None:
    print("\n[temizlik.py]")
    try:
        import temizlik
    except Exception as exc:
        kaldi("temizlik importu", str(exc))
        return
    hedefler = temizlik.hedefler()
    dogru("hedef listesi", len(hedefler) >= 5, str(len(hedefler)))
    for kor in ("Desktop", "Documents", "Downloads", "Program Files"):
        dogru("korunan: " + kor, kor in temizlik.KORUNAN)
    tara = temizlik.tara()
    dogru("tarama calisiyor", isinstance(tara.get("hedefler"), list))
    dogru("tarama toplam alan", tara.get("toplam_mb", 0) >= 0,
          str(tara.get("toplam_mb")) + " MB")
    sonuc = temizlik.temizle([], False)
    dogru("onaysiz temizlik engellendi", sonuc.get("ok") is False,
          str(sonuc.get("not")))
    analiz = temizlik.hizlilik_analizi()
    dogru("hizlilik analizi", isinstance(analiz.get("oneriler"), list))
    dogru("oneriler dolu", len(analiz.get("oneriler", [])) >= 1)
    for o in analiz.get("oneriler", []):
        dogru("oner otomatik uygulanmaz", o.get("otomatik") is False)


def api_sse(yol: str, mesaj: str, zaman_asimi: int = 480) -> list:
    """SSE akisini dinleyip olaylari toplar."""
    olaylar = []
    try:
        veri = json.dumps({"message": mesaj}).encode("utf-8")
        istek = urllib.request.Request(
            API + yol, data=veri,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as cev:
            for satir in cev:
                satir = satir.decode("utf-8", "replace").strip()
                if satir.startswith("data:"):
                    try:
                        olaylar.append(json.loads(satir[5:].strip()))
                    except Exception:
                        pass
                if olaylar and olaylar[-1].get("type") == "done":
                    break
    except Exception as exc:
        HATALAR.append("SSE hatasi: " + str(exc))
    return olaylar


def test_api() -> None:
    print("\n[API uclari]")
    d = api_yol("/api/donanim")
    dogru("GET /api/donanim", d.get("ok") is True)
    dogru("donanim CPU", bool(d.get("donanim", {}).get("cpu", {}).get("ad")),
          str(d.get("donanim", {}).get("cpu", {}).get("ad"))[:40])
    dogru("donanim RAM", d.get("donanim", {}).get("ram_gb", 0) > 0,
          str(d.get("donanim", {}).get("ram_gb")) + " GB")
    dogru("baglam onerisi 16K/8K",
          int(d.get("baglam", 0)) in (4096, 8192, 16384), str(d.get("baglam")))
    dogru("model onerisi", bool(d.get("oneri", {}).get("ad")),
          str(d.get("oneri", {}).get("ad")))

    k = api_yol("/api/model-katalog")
    dogru("GET /api/model-katalog", k.get("ok") is True)
    dogru("katalogda 5+ model", len(k.get("liste", [])) >= 5,
          str(len(k.get("liste", []))))

    i = api_yol("/api/ilk-acilis")
    dogru("GET /api/ilk-acilis", i.get("ok") is True or "oneri" in i)
    dogru("ilk acilis 4 adim", len(i.get("adimlar", [])) == 4)

    ind = api_yol("/api/model-indir/durum")
    dogru("GET /api/model-indir/durum", isinstance(ind, dict))

    t = api_yol("/api/tarayici/durum")
    dogru("GET /api/tarayici/durum", "acik" in t)
    dogru("tarayici portu 9222", t.get("port") == 9222)

    g = api_yol("/api/gorsel/durum")
    dogru("GET /api/gorsel/durum", g.get("gemini_anahtar", 0) > 0,
          str(g.get("gemini_anahtar")) + " anahtar")

    c = api_yol("/api/kontrol/durum")
    dogru("GET /api/kontrol/durum", "aktif" in c)
    ak = api_yol("/api/kontrol/akis")
    dogru("GET /api/kontrol/akis", isinstance(ak.get("gunluk"), list))

    tt = api_yol("/api/temizlik/tara")
    dogru("GET /api/temizlik/tara", len(tt.get("hedefler", [])) >= 5)
    dogru("temizlik korunanlar", "Documents" in tt.get("korunan", []))
    rap = api_yol("/api/temizlik/rapor")
    dogru("GET /api/temizlik/rapor", isinstance(rap, dict))
    hz = api_yol("/api/hizlilik")
    dogru("GET /api/hizlilik", isinstance(hz.get("oneriler"), list))

    n = api_yol("/api/niyet?q=bilgisayarimi%20hizlandir")
    dogru("niyet: sistem bakimi", n.get("niyet") == "sistem_bakim",
          str(n.get("niyet")))
    n2 = api_yol("/api/niyet?q=bu%20resmi%20incele")
    dogru("niyet: gorsel", n2.get("niyet") == "gorsel", str(n2.get("niyet")))
    n3 = api_yol("/api/niyet?q=klavyeye%20yaz")
    dogru("niyet: kontrol", n3.get("niyet") == "kontrol", str(n3.get("niyet")))
    n4 = api_yol("/api/niyet?q=tarayicida%20ac")
    dogru("niyet: tarayici", n4.get("niyet") == "tarayici", str(n4.get("niyet")))

    st = api_yol("/api/state")
    dogru("baglim 16384", int(st.get("ctx_limit", 0)) == 16384,
          str(st.get("ctx_limit")))

    # Tarayiciyi gercekten ac (gorunur pencere) ve kapat
    ac = api_gonder("/api/tarayici/ac", {"url": "https://example.com"})
    dogru("POST /api/tarayici/ac", ac.get("ok") is True, str(ac.get("not")))
    time.sleep(3)
    d2 = api_yol("/api/tarayici/durum")
    dogru("tarayici sekmeleri gorunur", len(d2.get("sekme", [])) >= 1,
          str(len(d2.get("sekme", []))) + " sekme")
    ek = api_yol("/api/tarayici/ekran")
    dogru("canli onizleme", ek.get("ok") is True, str(ek.get("not")))
    kapat = api_gonder("/api/tarayici/kapat", {})
    dogru("POST /api/tarayici/kapat", kapat.get("ok") is True)

    # Kontrol guvenlik anahtari
    k1 = api_gonder("/api/kontrol/aktif", {"tus": "ac"})
    dogru("POST /api/kontrol/aktif (ac)", k1.get("ok") is True)
    yazma = api_gonder("/api/kontrol/yaz", {"metin": "test"})
    dogru("POST /api/kontrol/yaz", "ok" in yazma)
    k2 = api_gonder("/api/kontrol/aktif", {"tus": "kapat"})
    dogru("POST /api/kontrol/aktif (kapat)", k2.get("ok") is True)
    dogru("kontrol kapali kaldi", k2.get("aktif") is False)


def test_model_secim() -> None:
    print("\n[Model secim ekrani - v1.15]")
    try:
        import donanim
    except Exception as exc:
        kaldi("donanim importu (model secim)", str(exc))
        return

    katalog = donanim.KATALOG
    dogru("katalog 11 model", len(katalog) == 11, str(len(katalog)))
    for b in (1.0, 1.5, 3.0, 4.0):
        dogru("katalogta " + str(b) + "B var",
              any(abs(float(k.get("b", 0)) - b) < 0.01 for k in katalog))
    quants = set(str(k.get("quant", "")) for k in katalog)
    dogru("Q4 varyanti var", "Q4_K_M" in quants, ",".join(sorted(quants)))
    dogru("Q5 varyanti var", "Q5_K_M" in quants, ",".join(sorted(quants)))
    dogru("Q8 varyanti var", "Q8_0" in quants, ",".join(sorted(quants)))
    q5_modeller = [k for k in katalog if str(k.get("quant")) == "Q5_K_M"]
    dogru("Q5 model sayisi >= 4", len(q5_modeller) >= 4, str(len(q5_modeller)))
    dogru("her modelde URL var",
          all(str(k.get("url", "")).startswith("http") for k in katalog))
    dogru("her modelde min_ram var",
          all(int(k.get("min_ram", 0)) > 0 for k in katalog))

    merdiven = list(donanim.BAGLAM_MERDIVENI)
    dogru("merdiven 8 kademe", len(merdiven) == 8, str(len(merdiven)))
    dogru("merdiven 3072 ile basliyor", merdiven[0] == 3072, str(merdiven[0]))
    dogru("merdiven 16384 ile bitiyor", merdiven[-1] == 16384, str(merdiven[-1]))
    dogru("merdiven artan", merdiven == sorted(merdiven))
    dogru("merdiven 3K-4K-6K-8K-10K-12K-14K-16K",
          merdiven == [3072, 4096, 6144, 8192, 10240, 12288, 14336, 16384],
          "/".join(str(x) for x in merdiven))

    rapor = donanim.donanim_tara()
    ctx = int(donanim.baglam_onerisi(rapor))
    dogru("oto baglam merdivende", ctx in merdiven, str(ctx))
    dogru("oto baglam 3072-16384 arasi", 3072 <= ctx <= 16384, str(ctx))
    dogru("oto baglam kararli",
          int(donanim.baglam_onerisi(rapor)) == ctx)

    oneri = donanim.otomatik_secim(rapor)
    dogru("oneri model_id var", bool(oneri.get("model_id")),
          str(oneri.get("model_id")))
    dogru("oneri gerekce var", bool(oneri.get("gerekce")),
          str(oneri.get("gerekce"))[:60])
    dogru("oneri baglam merdivende", int(oneri.get("baglam", 0)) in merdiven,
          str(oneri.get("baglam")))
    dogru("oneri diskte_var bilgisi var",
          "diskte_var" in oneri, str(oneri.get("diskte_var")))

    try:
        import modelmgr
    except Exception as exc:
        kaldi("modelmgr importu", str(exc))
        return
    dogru("modelmgr model sayisi = katalog",
          len(modelmgr.MODELLER) == len(katalog),
          str(len(modelmgr.MODELLER)) + " vs " + str(len(katalog)))
    oto = modelmgr._oto_ctx()
    dogru("modelmgr oto ctx merdivende", int(oto) in merdiven, str(oto))


def test_sohbet() -> None:
    print("\n[Sohbet entegrasyonu]")
    olaylar = api_sse("/api/chat", "bilgisayarim yavas, hizlandirir misin?")
    turler = [o.get("type") for o in olaylar]
    dogru("sohbet yanit verdi", "done" in turler, ",".join(turler[:6]))
    dogru("niyet olayi", "niyet" in turler)
    dogru("ilerleme olayi", "ilerleme" in turler)
    dogru("bakim olayi", "bakim" in turler)
    niyet = next((o for o in olaylar if o.get("type") == "niyet"), {})
    dogru("niyet sistem_bakim", niyet.get("ana") == "sistem_bakim",
          str(niyet.get("ana")))
    bakim = next((o for o in olaylar if o.get("type") == "bakim"), {})
    dogru("bakim onerileri geldi", len(bakim.get("oneriler", [])) >= 1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Jarvis v1.14 testi")
    ap.add_argument("--canli", action="store_true",
                    help="Canli API ve sohbet testlerini de calistir")
    args = ap.parse_args()

    print("Jarvis v1.14 - Donanim / Tarayici / Gorsel / Kontrol / Bakim / Model testi")
    print("Kok dizin: " + ROOT)

    test_donanim()
    test_tarayici()
    test_gorsel()
    test_kontrol()
    test_temizlik()
    test_model_secim()
    if args.canli:
        test_api()
        test_sohbet()
    else:
        print("")
        print("API testleri atlandi (--canli ile calistir)")

    print("")
    print("=" * 54)
    print("SONUC: %d gecti, %d kaldi" % (GECTI, KALDI))
    for b in BILGILER:
        print("  bilgi  " + b)
    for h in HATALAR:
        print("  hata   " + h)
    print("=" * 54)
    return 0 if KALDI == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
