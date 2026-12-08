#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jarvis Faz 3 test betigi: alt ajanlar, dil katmani, egitim, API.

Kapsam:
  1) Alt ajan 1 - Sohbet Muhafizi (sohbet mi, yazilim gorevi mi)
  2) Alt ajan 2 - Komut Avcisi (eylem + hedef cikarimi)
  3) Dil tespiti (26 dil, coklu yazi sistemi)
  4) Ceviri katmani (kod koruma, onbellek, saglayici secimi)
  5) Egitilmis siniflandirici + veri seti
  6) Sunucu API uclari (sunucu kapaliysa atlanir)

Calistirma:
    python tools/test-agents.py
"""
import inspect
import json
import math
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import agents       # noqa: E402
import translator   # noqa: E402
import langdata     # noqa: E402

GECTI = 0
KALDI = 0
HATALAR = []
BILGILER = []


def ok(islem, kosul, not_=""):
    global GECTI, KALDI
    if kosul:
        GECTI += 1
        print("  [GECTI] " + islem)
    else:
        KALDI += 1
        HATALAR.append(islem + ((" :: " + not_) if not_ else ""))
        print("  [KALDI] " + islem + ((" :: " + not_) if not_ else ""))


def bilgi(ad, metin):
    BILGILER.append(ad + ": " + metin)
    print("  [BILGI] " + ad + ": " + metin)


def baslik(ad):
    print("")
    print("=== " + ad + " ===")


# ---------------------------------------------------------------------
# Ornek veriler
# ---------------------------------------------------------------------
SOHBET = [
    "merhaba, nasilsin?",
    "bana bir siir yaz",
    "bu kod ne yapiyor?",
    "tesekkurler, harika olmus",
    "jarvis kimdir?",
    "bugun hava nasil?",
    "seni seviyorum",
    "ne yapabiliyorsun?",
    "hello, how are you?",
    "write me a poem about the sea",
    "what does this code do?",
    "can you explain the difference between list and tuple?",
]

GOREV = [
    ("app/server.py dosyasini oku", "read"),
    ("yeni bir dosya olustur: test.py", "write"),
    ("bu hatayi duzelt", "edit"),
    ("projeni calistir", "run"),
    ("klasordeki dosyalari listele", "list"),
    ("read the file config.json", "read"),
    ("create a new python script", "write"),
    ("fix the bug in main.py", "edit"),
    ("run the tests", "run"),
    ("search for 'def main' in the project", "search"),
    ("build the project", "build"),
    ("bu dosyayi duzenle", "edit"),
]

HEDEFLER = [
    ("app/server.py dosyasini oku", "app/server.py"),
    ("yeni bir dosya olustur: test.py", "test.py"),
    ("fix the bug in main.py", "main.py"),
    ("read the file config.json", "config.json"),
    ("src/utils/helper.py dosyasini oku", "src/utils/helper.py"),
    ("C:/Users/WantaBlack/Masaustu_Arsivi/2026-12-08/Jarvis/app/server.py ac",
     "C:/Users/WantaBlack/Masaustu_Arsivi/2026-12-08/Jarvis/app/server.py"),
]

DILLER = [
    ("tr", "Merhaba, bugün hava çok güzel ve ben çok mutluyum."),
    ("en", "The weather is very nice today and I am really happy about it."),
    ("fr", "Bonjour, il fait tres beau aujourd hui et je suis tres content."),
    ("de", "Das Wetter ist heute sehr schoen und ich bin sehr gluecklich."),
    ("es", "Hola, hace muy buen tiempo hoy y estoy muy contento con eso."),
    ("it", "Ciao, oggi fa molto bene e sono molto contento per questo."),
    ("pt", "Ola, hoje esta muito bom e estou muito feliz com isso."),
    ("nl", "Hoi, het is vandaag mooi weer en ik ben erg blij met dat."),
    ("pl", "Czesc, dzisiaj jest bardzo piekna pogoda i jestem bardzo zadowolony."),
    ("sv", "Hej, det ar mycket vackert vader idag och jag ar mycket glad."),
    ("da", "Hej, vejret er meget smukt i dag, og jeg er meget glad."),
    ("fi", "Hei, saa on erittain kaunis paiva ja olen hyvin onnellinen."),
    ("cs", "Ahoj, dnes je velmi krasny den a jsem velmi stastny."),
    ("ja", "こんにちは、今日はとても良い天気ですね、散歩に行きましょう。"),
    ("ko", "안녕하세요, 오늘은 날씨가 아주 좋네요, 산책하러 가요."),
    ("ru", "Привет, сегодня очень хорошая погода, и я очень счастлив."),
    ("ar", "مرحبا، الطقس جميل جدا اليوم وأنا سعيد جدا، ماذا تفعل؟"),
    ("fa", "سلام، هوا امروز خیلی خوب است و من خیلی خوشحالم، چه کار می‌کنی؟"),
    ("ur", "السلام، آج موسم بہت اچھا ہے اور میں بہت خوش ہوں۔"),
    ("he", "שלום, מזג האוויר נפלא היום ואני מאושר מאוד."),
    ("zh", "你好，今天天气很好，我很开心，我们去散步吧。"),
    ("el", "Γεια σου, σήμερα ο καιρός είναι πολύ ωραίος και είμαι πολύ χαρούμενος."),
    ("hi", "नमस्ते, आज का मौसम बहुत अच्छा है और मैं बहुत खुश हूं, चलें घूमने चलते हैं।"),
    ("bn", "হ্যালো, আজ আবহাওয়া খুব ভালো এবং আমি খুব খুশি, হেঁটে ঘুরতে যাই।"),
    ("th", "สวัสดีครับ วันนี้อากาศดีมากและผมมีความสุขมาก ไปเดินเล่นกันไหม"),
    ("vi", "Xin chào, hôm nay thời tiết rất đẹp và tôi rất vui, đi dạo nhé."),
]


# Gunluk Turkce cümleler: her biri dogru tespit edilmeli.
TURKCE_GUNLUK = [
    "bana kahve tarifi ver",
    "kahve nasil yapilir",
    "bana bir sey yapabilir misin",
    "bugun hava nasil",
    "lutfen dosyayi oku",
    "aciklama yapar misin",
    "bu hatayi duzelt",
    "bana bir yazi yaz",
    "ne yapabiliyorsun",
    "tesekkurler",
    "merhaba",
    "bu kod ne ise yarar",
    "ornek kod ver",
    "kendini tanit",
    "bana bir plan yap",
    "seni seviyorum",
    "napaliyorsun",
    "gorusmek uzere",
    "buyrun masada",
    "yemek tarifi istiyorum",
    "bana sohbet ozelligini anlat",
]

# Turkce kelime listesi genisletildiginde diger dillerde yanlis pozitif
# olusmamalidir.
CAPRAZ = [
    ("es", "quiero ver el menu del restaurante por favor"),
    ("it", "vorrei vedere il menu del ristorante per favore"),
    ("pt", "quero ver o menu do restaurante por favor"),
    ("nl", "ik wil graag het menu van het restaurant zien"),
    ("de", "ich moechte gerne die karte vom restaurant sehen"),
    ("fr", "je voudrais voir le menu du restaurant sil vous plait"),
    ("en", "I would like to see the restaurant menu please"),
    ("en", "thanks you were very helpful"),
    ("en", "what are you doing"),
    ("en", "I need a food recipe please"),
]


# ---------------------------------------------------------------------
# 1) ALT AJAN 1 - Sohbet Muhafizi
# ---------------------------------------------------------------------
def test_sohbet_muhafizi():
    baslik("1) Alt ajan 1 - Sohbet Muhafizi")
    ok("egitilmis model yuklu", agents.SOHBET_MUHAFIZI.model_var(),
       agents.SOHBET_MUHAFIZI.model_yolu)
    for mesaj in SOHBET:
        a = agents.analiz_et(mesaj)
        s = a["sohbet"]
        ok("sohbet | " + mesaj, s["tur"] == "sohbet",
           "tur=" + s["tur"] + " / " + s.get("gerekce", ""))
        ok("komut uretilmedi | " + mesaj, a["komut"]["eylem"] == "chat",
           "eylem=" + a["komut"]["eylem"])
        ok("yerel modele yonlendirildi | " + mesaj, a["yonlendirme"] == "yerel",
           "yonlendirme=" + a["yonlendirme"])
    for mesaj, _ in GOREV:
        a = agents.analiz_et(mesaj)
        s = a["sohbet"]
        ok("gorev | " + mesaj, s["tur"] == "gorev",
           "tur=" + s["tur"] + " / " + s.get("gerekce", ""))
        ok("isciye yonlendirildi | " + mesaj, a["yonlendirme"] == "isci",
           "yonlendirme=" + a["yonlendirme"])


# ---------------------------------------------------------------------
# 2) ALT AJAN 2 - Komut Avcisi
# ---------------------------------------------------------------------
def test_komut_avcisi():
    baslik("2) Alt ajan 2 - Komut Avcisi")
    for mesaj, beklenen in GOREV:
        k = agents.analiz_et(mesaj)["komut"]
        ok("eylem | " + mesaj, k["eylem"] == beklenen,
           "eylem=" + k["eylem"] + " beklenen=" + beklenen)
    for mesaj, beklenen in HEDEFLER:
        k = agents.KOMUT_AVCISI.analiz(mesaj)
        ok("hedef | " + mesaj, k["hedef"] == beklenen,
           "hedef=" + str(k["hedef"]) + " beklenen=" + beklenen)
        ok("hedef tipi | " + mesaj, k["hedef_tipi"] in ("yol", "dosya"),
           "tip=" + k["hedef_tipi"])
    k = agents.KOMUT_AVCISI.analiz("app/server.py dosyasini oku")
    ok("onerilen komut metni uretildi", len(k["onerilen"]) > 5, k["onerilen"])
    ok("gerekce uretildi", len(k["gerekce"]) > 5, k["gerekce"])


# ---------------------------------------------------------------------
# 3) Dil tespiti
# ---------------------------------------------------------------------
def test_dil_tespiti():
    baslik("3) Dil tespiti (%d dil)" % len(DILLER))
    ok("dil tablosu 150+ dil", len(langdata.DILLER) >= 150, str(len(langdata.DILLER)))
    ok("yazi sistemi tablosu dolu", len(langdata.SCRIPT_ARALIK) >= 40,
       str(len(langdata.SCRIPT_ARALIK)))
    dogru = 0
    for beklenen, metin in DILLER:
        t = translator.dil_tespit(metin)
        if t["lang"] == beklenen:
            dogru += 1
            ok("dil | " + beklenen, True)
        else:
            ok("dil | " + beklenen, False,
               "tespit=" + t["lang"] + " conf=" + str(t["conf"]))
    bilgi("dil tespiti", "%d/%d" % (dogru, len(DILLER)))
    ok("dil tespiti en az %90", dogru >= 0.9 * len(DILLER),
       "%d/%d" % (dogru, len(DILLER)))

    tr_dogru = 0
    for metin in TURKCE_GUNLUK:
        t = translator.dil_tespit(metin)
        if t["lang"] == "tr" and t["conf"] >= 0.3:
            tr_dogru += 1
        else:
            ok("gunluk turkce | " + metin, False,
               "tespit=" + t["lang"] + " conf=" + str(t["conf"]))
    ok("gunluk turkce cumleler dogru tespit edildi",
       tr_dogru == len(TURKCE_GUNLUK),
       "%d/%d" % (tr_dogru, len(TURKCE_GUNLUK)))
    bilgi("gunluk turkce", "%d/%d" % (tr_dogru, len(TURKCE_GUNLUK)))

    cp_dogru = 0
    for beklenen, metin in CAPRAZ:
        t = translator.dil_tespit(metin)
        if t["lang"] == beklenen:
            cp_dogru += 1
        else:
            ok("capraz dil | " + beklenen + " | " + metin[:28], False,
               "tespit=" + t["lang"])
    ok("capraz dil yanlis pozitif yok", cp_dogru == len(CAPRAZ),
       "%d/%d" % (cp_dogru, len(CAPRAZ)))


# ---------------------------------------------------------------------
# 4) Ceviri katmani
# ---------------------------------------------------------------------
def test_ceviri():
    baslik("4) Ceviri katmani")
    kod = ("Merhaba, bu bir test metni.\n\n" + translator.FENCE + "python\n"
           "print('selam')\n" + translator.FENCE + "\n\nNasil gidiyor?")
    parcalar = translator._bolumle(kod)
    kor = translator.kod_koruyucu(kod)
    ok("kod blogu maskelendi", "print('selam')" not in kor)
    ok("kod blogu isaretlendi", (translator._ISARET % 0) in kor)
    ok("kod roundtrip ayni", translator.kod_geri_koy(kor, parcalar) == kod)

    r = translator.cevir("Merhaba, nasilsin?", "en", saglayici="none")
    ok("saglayici=none metni degistirmedi",
       r["ok"] and r["text"] == "Merhaba, nasilsin?", r.get("not", ""))
    r = translator.cevir("Hello there", "en")
    ok("ayni dilde ceviri yapilmadi",
       r["ok"] and r["text"] == "Hello there", r.get("not", ""))

    # Saglayici cagri sozlesmesi: Gemini 3 parametre almalidir (zaman asimi dahil).
    imza = list(inspect.signature(translator._gemini_ceviri).parameters)
    ok("gemini saglayici imzasi", imza[:3] == ["metin", "hedef_ad", "zaman_asimi"],
       str(imza))

    gercek_gemini = translator._gemini_ceviri

    def sahte_gemini(metin, hedef_ad, zaman_asimi=25):
        return "SAHTE CEVIRI"

    translator._gemini_ceviri = sahte_gemini
    try:
        cev, kim = translator._ceviri_adimi("Merhaba dunya", "Turkish", "gemini", "kalite")
    finally:
        translator._gemini_ceviri = gercek_gemini
    ok("kalite onceliginde gemini once denendi",
       cev == "SAHTE CEVIRI" and kim == "gemini", "%s / %s" % (cev, kim))

    kaynak = "Merhaba, nasil gidiyorsun? Bugun hava cok guzel."
    r1 = translator.cevir(kaynak, "en", saglayici="local", oncelik="hiz")
    ok("TR->EN ceviri uretildi", r1["ok"] and len(r1["text"]) > 5,
       r1.get("not", ""))
    bilgi("TR->EN saglayici", str(r1.get("saglayici", "?")) + " | " + r1.get("not", ""))
    if r1["ok"]:
        r2 = translator.cevir(kaynak, "en", saglayici="local", oncelik="hiz")
        ok("onbellek 2. cagri aninda", "Onbellekten" in r2.get("not", ""),
           r2.get("not", ""))
        ok("onbellek ayni metni dondurdu", r2["text"] == r1["text"])
    r3 = translator.cevir(kod, "en", saglayici="local", oncelik="hiz")
    if r3["ok"]:
        ok("ceviri sonrasi kod blogu korundu", "print('selam')" in r3["text"])
    else:
        bilgi("kodlu ceviri", "saglayici cevap vermedi: " + r3.get("not", ""))

    # Isaretleri bozan bir saglayiciya karsi yedek yol calisiyor mu?
    translator._CACHE.clear()
    gercek = translator._yerel_ceviri

    def bozucu(metin, hedef_ad, kaynak_ad=""):
        cev = gercek(metin, hedef_ad, kaynak_ad)
        if not cev:
            return None
        for i in range(5):
            cev = cev.replace(translator._ISARET % i, "")
        return cev

    translator._yerel_ceviri = bozucu
    try:
        r4 = translator.cevir(kod, "en", saglayici="local", oncelik="hiz")
    finally:
        translator._yerel_ceviri = gercek
    ok("isaret bozulunca kod yine korundu",
       r4["ok"] and "print('selam')" in r4["text"], r4.get("not", ""))


# ---------------------------------------------------------------------
# 5) Egitilmis siniflandirici + veri seti
# ---------------------------------------------------------------------
def test_egitim():
    baslik("5) Egitilmis siniflandirici + veri seti")
    model_yol = os.path.join(ROOT, "data", "agents", "model.json")
    seed_yol = os.path.join(ROOT, "data", "agents", "seed_dataset.jsonl")
    ok("model.json var", os.path.isfile(model_yol), model_yol)
    ok("seed_dataset.jsonl var", os.path.isfile(seed_yol), seed_yol)
    if not (os.path.isfile(model_yol) and os.path.isfile(seed_yol)):
        return

    with open(model_yol, "r", encoding="utf-8") as fh:
        model = json.load(fh)
    agirliklar = model.get("agirliklar") or []
    ok("model agirliklari dolu", len(agirliklar) == int(model.get("ozellik_sayisi", 0)),
       str(len(agirliklar)))
    ok("model etiketleri chat/task", set(model.get("etiketler") or []) == {"chat", "task"})
    eg = model.get("egitim") or {}
    dogr = eg.get("dogrulama") or {}
    ok("egitim dogrulugu >= %95", float(dogr.get("egitim", 0)) >= 0.95,
       str(dogr.get("egitim")))
    ok("test dogrulugu >= %90", float(dogr.get("test", 0)) >= 0.90,
       str(dogr.get("test")))
    ok("egitim suresi < 5 sn", float(eg.get("sure_sn", 99)) < 5.0,
       str(eg.get("sure_sn")))

    ornekler = []
    with open(seed_yol, "r", encoding="utf-8") as fh:
        for satir in fh:
            satir = satir.strip()
            if satir:
                ornekler.append(json.loads(satir))
    ok("seed ornek sayisi >= 250", len(ornekler) >= 250, str(len(ornekler)))
    etiketler = [o.get("label") for o in ornekler]
    ok("seed etiketleri sadece chat/task", set(etiketler) <= {"chat", "task"},
       str(sorted(set(etiketler))))
    oran = etiketler.count("chat") / float(len(etiketler))
    ok("seed etiket dengesi", 0.30 < oran < 0.70, "%.2f" % oran)
    ok("seed icinde komut etiketi yok",
       not any("<CMD>" in (o.get("text") or "") or "<WRITE>" in (o.get("text") or "")
               for o in ornekler))
    ok("seed metinleri bos degil",
       all((o.get("text") or "").strip() for o in ornekler))

    muhafiz = agents.SohbetMuhafizi(model_yol)
    bias = float(model.get("bias", 0.0))
    esik = agents.SohbetMuhafizi.GOREV_ESIK
    dogru = 0
    for o in ornekler:
        z = bias
        for i in muhafiz._ozellikler(o.get("text") or ""):
            if i < len(agirliklar):
                z += agirliklar[i]
        p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
        tahmin = "task" if p >= esik else "chat"
        if tahmin == o.get("label"):
            dogru += 1
    model_oran = dogru / float(len(ornekler))
    ok("modelin seed uzerindeki dogrulugu >= %95", model_oran >= 0.95,
       "%d/%d = %.1f%%" % (dogru, len(ornekler), model_oran * 100))
    bilgi("model dogrulugu", "%.1f%%" % (model_oran * 100))


# ---------------------------------------------------------------------
# 6) Sunucu API uclari
# ---------------------------------------------------------------------
TABAN = "http://127.0.0.1:8000"


def _get(yol):
    return json.loads(urllib.request.urlopen(TABAN + yol, timeout=10).read().decode("utf-8"))


def _post(yol, veri):
    istek = urllib.request.Request(
        TABAN + yol, data=json.dumps(veri).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(istek, timeout=15).read().decode("utf-8"))


def test_api():
    baslik("6) Sunucu API uclari")
    try:
        _get("/api/agents/status")
    except Exception as exc:
        bilgi("API", "sunucu kapali, API testi atlandi: " + str(exc)[:70])
        return
    d = _get("/api/agents/status")
    ok("GET /api/agents/status", "sohbet_muhafizi" in d and "komut_avcisi" in d)
    d = _get("/api/detect-language?q=merhaba+nasilsin")
    ok("GET /api/detect-language", d.get("lang") == "tr", str(d)[:90])
    d = _get("/api/translator/status")
    ok("GET /api/translator/status", "aktif" in d and "saglayici" in d, str(d)[:90])
    d = _post("/api/agents/analyze", {"message": "bana bir siir yaz"})
    ok("POST /api/agents/analyze sohbet",
       d.get("sohbet", {}).get("tur") == "sohbet", str(d)[:120])
    d = _post("/api/agents/analyze", {"message": "app/server.py dosyasini oku"})
    ok("POST /api/agents/analyze gorev",
       d.get("sohbet", {}).get("tur") == "gorev", str(d)[:120])
    d = _post("/api/translate", {"text": "Hello", "target": "en", "provider": "none"})
    ok("POST /api/translate", d.get("ok") is True, str(d)[:120])
    # Yerel saglayici: async uctan noktada dogrudan cagrilinca aninda basarisiz
    # oluyordu (event loop icinde run_until_complete). Bu test onu yakalar.
    d = _post("/api/translate", {"text": "The weather is nice today, take a walk.",
                                 "target": "tr", "provider": "local"})
    ok("POST /api/translate yerel saglayici",
       d.get("ok") is True and d.get("saglayici") == "local", str(d)[:140])


# ---------------------------------------------------------------------
def main():
    print("Jarvis Faz 3 test betigi")
    print("Kok dizin: " + ROOT)
    test_sohbet_muhafizi()
    test_komut_avcisi()
    test_dil_tespiti()
    test_ceviri()
    test_egitim()
    test_api()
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
