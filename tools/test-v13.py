# -*- coding: utf-8 -*-
r"""Jarvis v1.13 - Konusma Ani Motoru testi.

Test edilenler:
  app/orchestrator.py  - niyet, slot, varlik, zaman, devralma, guven,
                         netlestirme, baglam butcesi, oneri, kaynak, sistem secimi
  app/uretim.py        - yapilacak, not, dogal dil hesap, tarih, birim, plan
  app/saglik.py        - devre kesici, retry, alt sistem raporu
  app/systems.py       - onbellek, toplu calistirma, bulanik arama, saglik
  API uclari           - /api/niyet, /api/hesap, /api/saglik, ...

Kullanim: python tools\test-v13.py [--canli]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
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
    if mesaj:
        print("  [GECTI] " + ad + " | " + mesaj)
    else:
        print("  [GECTI] " + ad)


def kaldi(ad: str, mesaj: str = "") -> None:
    global KALDI
    KALDI += 1
    HATALAR.append(ad + (" | " + mesaj if mesaj else ""))
    print("  [KALDI] " + ad + (" | " + mesaj if mesaj else ""))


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


class FakeMemory:
    """Test icin bellek taklidi (gercek DB dokunulmaz)."""

    def __init__(self) -> None:
        self.ayarlar = {}

    def get_setting(self, key: str, default: str = "") -> str:
        return self.ayarlar.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        self.ayarlar[key] = value


def api_yol(yol: str) -> object:
    try:
        with urllib.request.urlopen(API + yol, timeout=20) as cev:
            return json.loads(cev.read().decode("utf-8", "replace"))
    except Exception as exc:
        return {"ok": False, "hata": str(exc)[:150]}


# ---------------------------------------------------------------------
# orchestrator
# ---------------------------------------------------------------------


def test_orchestrator() -> None:
    print("")
    print("Konusma Ani Motoru (orchestrator)")
    import orchestrator as o

    n = o.niyet_tespit("istanbulda hava nasil")
    esit("niyet: hava", n["ana"], "hava")
    dogru("niyet guveni > 0.4", n["guven"] > 0.4, str(n["guven"]))
    esit("niyet: doviz", o.niyet_tespit("1 dolar kac tl")["ana"], "doviz")
    esit("niyet: deprem", o.niyet_tespit("son depremler")["ana"], "deprem")
    esit("niyet: haber", o.niyet_tespit("gundem ozeti")["ana"], "haber")
    esit("niyet: tarih", o.niyet_tespit("yarin 3 gun sonra")["ana"], "tarih")
    esit("niyet: sohbet", o.niyet_tespit("merhaba nasilsin")["ana"], "sohbet")
    dogru("kisa kelime sozcuk siniri (asi != asistanbul)",
         o.niyet_tespit("istanbulda hava nasil")["ana"] == "hava")

    s = o.slot_cikar("istanbulda hava nasil")
    esit("slot sehir", s["sehir"], "istanbul")
    esit("slot para (USD)", o.slot_cikar("1 dolar kac tl")["para"], "USD")
    esit("slot ulke (TR)", o.slot_cikar("turkiye tatil gunleri")["ulke"], "TR")
    dogru("slot tarih (yarin)", o.slot_cikar("yarin")["tarih"] is not None)
    dogru("slot url", o.slot_cikar("https://tr.wikipedia.org/wiki/Istanbul")["url"]
         .startswith("https://"))

    v = o.varlik_coz("izmirde yagmurlu")
    esit("varlik sehir (izmir)", v["sehir"], "izmir")

    z = o.zaman_coz("gecen hafta")
    dogru("zaman: gecen hafta araligi",
         z.get("baslangic") is not None and z.get("bitis") is not None)
    z2 = o.zaman_coz("15.01.2027")
    esit("zaman: mutlak tarih", z2.get("etiket"), "15.01.2027")

    gecmis = [{"role": "user", "content": "istanbul hava durumu ve dolar kuru"}]
    d = o.baglam_devral("peki onun fiyati", gecmis)
    esit("devralma: sehir", d["sehir"], "istanbul")
    esit("devralma: para", d["para"], "USD")
    esit("devralma yok (belirsiz mesaj)", o.baglam_devral("ne var", gecmis)["sehir"], "")

    coklu = o.coklu_niyet("istanbulda hava nasil ve dolar kuru")
    dogru("coklu niyet listesi", len(coklu) >= 2, str(coklu))
    g = o.guven_skoru(o.niyet_tespit("istanbulda hava nasil"), "istanbulda hava nasil")
    dogru("guven skoru", 0.4 < g <= 1.0, str(g))
    n2 = o.netlestir_iste({"ana": "hava", "guven": 0.2}, {})
    dogru("netlestirme istemi (sehir eksik)", "sehir" in n2, n2[:60])
    esit("netlestirme yok (guvenli)",
         o.netlestir_iste({"ana": "hava", "guven": 0.9}, {"sehir": "istanbul"}), "")

    esit("ozgunluk ayni mesaj", o.ozgunluk("Merhaba"), o.ozgunluk("merhaba "))
    esit("tekrar yok (ilk cagri)", o.tekrar_mi("ozgunluk testi mesaji"), False)
    o.tekrar_mi("ozgunluk testi mesaji")
    dogru("tekrar yakalama (2. kez)", o.tekrar_mi("ozgunluk testi mesaji"))

    bloklar = ["HAVA: " + ("x" * 900), "TERMINAL SONUCU: " + ("y" * 900),
               "WEB: " + ("z" * 900)]
    kirp = o.baglam_butce(bloklar, 1200)
    dogru("baglam butcesi kirpma", sum(len(x) for x in kirp) <= 1200,
         str(sum(len(x) for x in kirp)))
    dogru("baglam butcesi oncelik (terminal korunur)",
         any(x.startswith("TERMINAL") for x in kirp))

    oner = o.oneri_uret("istanbulda hava nasil")
    esit("oneri sayisi", len(oner), 3)
    dogru("oneri metni dolu", all(len(x) > 3 for x in oner))

    kaynak = o.kaynak_topla(["[ARAC: Hava Anlik] 12 derece", "HAVA: 12 derece"])
    esit("kaynak toplama", kaynak, ["ARAC: Hava Anlik"])
    esit("tazelik rozeti (canli)", o.tazelik_rozeti(), "canli")
    dogru("celiski kontrolu",
         len(o.celiski_kontrol([{"baslik": "USD", "deger": "50"},
                               {"baslik": "usd", "deger": "51"}])) >= 1)
    esit("konu etiketi", len(o.konu_etiketi([{"role": "user",
                                          "content": "istanbul hava durumu"}])) > 0, True)
    dogru("sohbet ozeti", len(o.sohbet_ozeti([{"role": "user",
                                              "content": "merhaba"}])) > 0)

    sec = o.sistem_sec("1 dolar kac tl")
    dogru("sistem secimi (doviz)",
         any("doviz" in x["id"] for x in sec), str([x["id"] for x in sec]))
    sec2 = o.sistem_sec("istanbulda hava nasil")
    dogru("sistem secimi (sehir hava)",
         any("hava" in x["id"] for x in sec2), str([x["id"] for x in sec2]))
    dogru("hizli eylem listesi", len(o.hizli_eylem({"sehir": "ankara"})) >= 8)

# ---------------------------------------------------------------------
# uretim
# ---------------------------------------------------------------------


def test_uretim() -> None:
    print("")
    print("Uretkenlik (uretim)")
    import uretim as u
    m = FakeMemory()

    r = u.todo_ekle(m, "raporu bitir")
    dogru("todo ekleme", r.get("ok") is True, str(r.get("adet")))
    dogru("todo listeleme", len(u.todo_liste(m)) == 1)
    t = u.todo_tamamla(m, "raporu")
    esit("todo tamamlama", t.get("durum"), "tamamlandi")
    dogru("todo silme", u.todo_sil(m, "raporu")["silinen"] == 1)

    dogru("not ekleme", u.not_ekle(m, "toplanti", "yarin 10:00").get("ok") is True)
    dogru("not listeleme", len(u.not_liste(m)) == 1)

    esit("hesap: yuz on bes artı otuz",
         u.hesapla("yuz on bes arti otuz").get("sonuc"), 145.0)
    esit("hesap: parantez", u.hesapla("(12+8)*3/2").get("sonuc"), 30.0)
    esit("hesap: yuzde", u.hesapla("yuzde 20 arti 200").get("sonuc"), 240.0)
    esit("hesap: kare", u.hesapla("7 sayisinin karesi").get("sonuc"), 49.0)
    esit("hesap: asal", u.hesapla("13 asal mi").get("sonuc"), True)
    dogru("hesap: gecersiz ifade", u.hesapla("merhaba").get("ok") is False)

    esit("tarih: 2 gun kac saat", u.tarih_hesabi("2 gun kac saat").get("sonuc"), 48)
    dogru("tarih: 3 gun sonra (tarih bicimi)",
         len(str(u.tarih_hesabi("3 gun sonra").get("sonuc"))) == 10,
         str(u.tarih_hesabi("3 gun sonra").get("sonuc")))

    dogru("birim: km -> mil", abs(u.birim_degistir("5 km kac mil")["sonuc"] - 3.1069) < 0.01)
    esit("birim: derece -> fahrenheit",
         u.birim_degistir("20 derece kac fahrenheit").get("sonuc"), 68.0)

    plan = u.plan_cikar("- birinci adim\n- ikinci adim\n3. ucuncu")
    esit("plan adim sayisi", plan.get("adet"), 3)
    kontrol = u.kontrol_et("[x] a yapildi\n[ ] b bekliyor")
    esit("kontrol: adet", kontrol.get("adet"), 2)
    esit("kontrol: tamamlanan", kontrol.get("tamamlanan"), 1)
    dogru("sablon listesi", len(u.sablonlar()) >= 10)


# ---------------------------------------------------------------------
# saglik
# ---------------------------------------------------------------------


def test_saglik() -> None:
    print("")
    print("Saglik (saglik)")
    import saglik as s

    d = s.DevreKesici(esik=2, bekleme_sn=60)
    dogru("devre: izin var", d.izin("x") is True)
    d.hata("x")
    d.hata("x")
    dogru("devre: esik sonrasi kapali", d.izin("x") is False)
    d.basarili("x")
    dogru("devre: basarili sonrasi tekrar izin", d.izin("x") is True)

    deneme = {"sayi": 0}

    def patlayan():
        deneme["sayi"] += 1
        if deneme["sayi"] < 3:
            raise RuntimeError("gecici hata")
        return "ok"

    r = s.yeniden_dene(patlayan, deneme=3, bekleme_sn=0.01)
    dogru("retry: ucuncu denemede basarili", r.get("ok") is True, str(r.get("deneme")))
    r2 = s.yeniden_dene(lambda: 1 / 0, deneme=2, bekleme_sn=0.01)
    dogru("retry: kalici hatada basarisiz", r2.get("ok") is False)

    rapor = s.saglik_raporu()
    dogru("saglik raporu uretildi", isinstance(rapor.get("alt"), dict))
    dogru("saglik raporu: model alt sistemi", "model" in rapor["alt"])
    dogru("saglik raporu: gemini alt sistemi", "gemini" in rapor["alt"])
    oneri = s.oneri_listesi(rapor)
    dogru("saglik onerisi uretildi", len(oneri) >= 1)


# ---------------------------------------------------------------------
# systems
# ---------------------------------------------------------------------


def test_systems() -> None:
    print("")
    print("Sistem kayit defteri (systems)")
    import systems as sy

    adet = len(sy.listele())
    dogru("katalog yuklu", adet > 400, str(adet) + " sistem")
    s1 = sy.calistir("tarih-saat", "")
    dogru("yerel sistem calisti", s1.get("ok") is True, str(s1.get("cikti"))[:40])
    s2 = sy.calistir("tarih-saat", "")
    dogru("onbellek kullanildi", s2.get("onbellek") is True)
    sy.onbellek_temizle()
    s3 = sy.calistir("tarih-saat", "")
    dogru("onbellek temizlendi", s3.get("onbellek") is False)
    toplu = sy.calistir_toplu(["tarih-saat", "hesap-makinesi"], "(2+2)")
    dogru("toplu calistirma", len(toplu) == 2)
    arama = sy.ara_sistem("doviz")
    dogru("bulanik arama", len(arama) > 0, str(len(arama)) + " sonuc")
    sag = sy.saglik()
    dogru("katalog sagligi", sag.get("katalog", 0) > 400, str(sag.get("katalog")))


# ---------------------------------------------------------------------
# API (canli)
# ---------------------------------------------------------------------


def test_api() -> None:
    print("")
    print("API uclari (canli)")
    d = api_yol("/api/niyet?q=istanbulda%20hava%20nasil")
    dogru("GET /api/niyet", d.get("ok") is True)
    esit("GET /api/niyet niyet", d.get("niyet"), "hava")
    dogru("GET /api/niyet oneriler", len(d.get("oneriler") or []) == 3)
    dogru("GET /api/niyet hizli eylem", len(d.get("hizli_eylem") or []) >= 8)

    d = api_yol("/api/hesap?q=5%20km%20kac%20mil")
    dogru("GET /api/hesap", d.get("ok") is True)
    dogru("GET /api/hesap sonuc", d.get("sonuc", {}).get("sonuc") is not None)

    d = api_yol("/api/saglik")
    dogru("GET /api/saglik", d.get("ok") is True)
    dogru("GET /api/saglik alt sistemler", len(d.get("alt") or {}) >= 6)
    dogru("GET /api/saglik oneriler", len(d.get("oneri") or []) >= 1)

    d = api_yol("/api/komut-paleti?q=doviz")
    dogru("GET /api/komut-paleti", d.get("ok") is True)
    dogru("GET /api/komut-paleti sonuc", len(d.get("liste") or []) > 0)

    d = api_yol("/api/todos")
    dogru("GET /api/todos", d.get("ok") is True)

    d = api_yol("/api/notlar")
    dogru("GET /api/notlar", d.get("ok") is True)

    d = api_yol("/api/systems/health")
    dogru("GET /api/systems/health", d.get("ok") is True)

    d = api_yol("/api/systems/search?q=altin")
    dogru("GET /api/systems/search", d.get("ok") is True)
    dogru("GET /api/systems/search sonuc", len(d.get("liste") or []) > 0)

    d = api_yol("/api/plan?q=-%20bir%0A-%20iki")
    dogru("GET /api/plan", d.get("ok") is True)

    d = api_yol("/api/kontrol?q=%5Bx%5D%20a%0A%5B%20%5D%20b")
    dogru("GET /api/kontrol", d.get("ok") is True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Jarvis v1.13 testi")
    ap.add_argument("--canli", action="store_true",
                    help="Canli API testlerini de calistir")
    args = ap.parse_args()

    print("Jarvis v1.13 - Konusma Ani Motoru testi")
    print("Kok dizin: " + ROOT)

    test_orchestrator()
    test_uretim()
    test_saglik()
    test_systems()
    if args.canli:
        test_api()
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
    return 1 if KALDI else 0


if __name__ == "__main__":
    sys.exit(main())

