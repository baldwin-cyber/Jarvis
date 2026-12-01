# -*- coding: utf-8 -*-
"""Ceviri katmani: 110+ dil algilama + iki yonlu ceviri (TR<->EN dahil).

Akis:
  1) Kullanici mesaji tespit edilir (dil_tespit).
  2) Modele gonderilmeden once mesaj INGLIZCEYE cevrilir (kod bloklari korunur).
  3) Model cevabi uretir.
  4) Cevap, kullanici diline geri cevrilir (kod bloklari korunur).

Saglayicilar:
  gemini  -> hizli, 100+ dilde yuksek kalite (internet gerekir)
  local   -> llama-server (Qwen) ile, tamamen cevrimdisi
  auto    -> gemini varsa o, yoksa local (varsayilan)
  none    -> ceviri yapilmaz

Hicbir paket/model dosyasi gerektirmez (dil tespiti langdata.py ile).
"""
from __future__ import annotations

import os
import re
import sys
import threading
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from langdata import DILLER, SCRIPT_ARALIK, SCRIPT_AYRICI  # noqa: E402

BT = chr(96)          # backtick (kod blogu isareti)
FENCE = BT * 3

# ---------------------------------------------------------------------
# Yapilandirma
# ---------------------------------------------------------------------

AYAR: Dict[str, Any] = {
    "aktif": True,
    "saglayici": "auto",          # auto | gemini | local | none
    "kaynak_dil": None,           # None = otomatik tespit
    "hedef_dil": "tr",            # arayuzde kullanilan varsayilan
    "model_dil": "en",            # modelin calistigi dil
    "yanit_dili": True,           # cevabi kullanici diline geri cevir
}

_KILIT = threading.Lock()
_GEMINI = None
_CACHE: Dict[Any, Dict[str, Any]] = {}
_CACHE_MAX = 300


def ayarla(**kw: Any) -> Dict[str, Any]:
    """Ceviri ayarlarini gunceller (config.json uzerinden)."""
    with _KILIT:
        for k, v in kw.items():
            if k in AYAR:
                AYAR[k] = v
    return dict(AYAR)


# ---------------------------------------------------------------------
# Metin normalizasyonu (aksan katlama)
# Imza kelimeleri ASCII yazildigi icin Turkce "icin" -> "icin" eslenir.
# ---------------------------------------------------------------------

_OZEL = {"ı": "i", "İ": "i", "I": "i", "i": "i", "ş": "s", "Ş": "s",
         "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c", "ö": "o", "Ö": "o",
         "ü": "u", "Ü": "u", "â": "a", "Â": "a", "î": "i", "Î": "i",
         "û": "u", "Û": "u", "ð": "d", "Ð": "d", "þ": "th", "Þ": "th"}


def katla(metin: str) -> str:
    """Aksanlari kaldirir; imza eslestirmeyi ASCII seviyesine indirir."""
    if not metin:
        return ""
    out = "".join(_OZEL.get(c, c) for c in metin)
    out = unicodedata.normalize("NFKD", out)
    out = "".join(c for c in out if not unicodedata.combining(c))
    return out.lower()


_KELIME_RE = re.compile(r"[\w\u0100-\uFFFF]+", re.UNICODE)


def _kelimeler(metin: str) -> List[str]:
    return [w for w in _KELIME_RE.findall(katla(metin)) if len(w) > 1]


_IMZA: Dict[str, List[str]] = {}
for _k, _v in DILLER.items():
    _IMZA[_k] = [katla(w) for w in _v[2].split() if w]

# IDF agirliklandirmasi: birden fazla dilin imza listesinde bulunan kelime
# (orn. "de", "da", "en", "mi", "bir") ayirt edici DEGILDIR, agirligi dusuk
# tutulur. Aksi halde Turkce her dili yenerdi.
import math  # noqa: E402

_DF: Dict[str, int] = {}
for _liste in _IMZA.values():
    for _w in _liste:
        _DF[_w] = _DF.get(_w, 0) + 1
_N_DIL = max(1, len(_IMZA))
_IDF: Dict[str, float] = {}
for _w, _c in _DF.items():
    _IDF[_w] = math.log((_N_DIL + 1.0) / (_c + 1.0)) + 0.35

# Yazi sistemi -> o dili paylasan diger diller (ayirt edici karakterlerinden
# cikarilir). Ornek: "fa" (Farsca) ayirt edici harfleri Arapca yazi sistemi
# icinde oldugu icin Arapca ile ayni grupta sayilir.
_AYRICI_SCRIPT: Dict[str, str] = {}
for _lang, _chars in SCRIPT_AYRICI.items():
    if not _chars:
        continue
    for _k, _bas, _bit in SCRIPT_ARALIK:
        if any(_bas <= ord(_c) <= _bit for _c in _chars):
            _AYRICI_SCRIPT[_lang] = _k
            break

# Onek (prefix) eslestirme tabani: Turkce ekler icin
# "dosyasini" -> "dosya", "duzenler" -> "duzenle".
_PREFIX_MAP: Dict[str, List[Tuple[str, str]]] = {}
for _dil, _liste in _IMZA.items():
    for _w in _liste:
        if len(_w) < 4:
            continue
        for _n in range(4, len(_w) + 1):
            _PREFIX_MAP.setdefault(_w[:_n], []).append((_dil, _w))


# ---------------------------------------------------------------------
# Dil tespiti
# ---------------------------------------------------------------------


def _script_oranlari(metin: str) -> Dict[str, float]:
    """Metindeki karakterlerin yazi sistemi dagilimi (oran)."""
    if not metin:
        return {}
    sayac: Dict[str, int] = {}
    latin = 0
    toplam = 0
    for ch in metin:
        if not ch.isalpha():
            continue
        toplam += 1
        cp = ord(ch)
        bulundu = False
        for dil, bas, bit in SCRIPT_ARALIK:
            if bas <= cp <= bit:
                sayac[dil] = sayac.get(dil, 0) + 1
                bulundu = True
                break
        if not bulundu:
            if cp < 0x0250:
                latin += 1
            else:
                sayac["diger"] = sayac.get("diger", 0) + 1
    if toplam == 0:
        return {}
    out = {k: v / float(toplam) for k, v in sayac.items()}
    if latin:
        out["latin"] = latin / float(toplam)
    return out


def _ayirici_ayirimi(dil: str, metin: str) -> int:
    """Esit puanli dilleri ayirt edici karakter sayisiyla siralar."""
    ozel = SCRIPT_AYRICI.get(dil, "")
    if not ozel:
        kayit = DILLER.get(dil)
        ozel = (kayit[3] if kayit else "") or ""
    return sum(1 for c in metin if ord(c) >= 0x80 and c in ozel)


def dil_tespit(metin: str) -> Dict[str, Any]:
    """Metnin dilini tespit eder.

    Doner: lang, ad, en_ad, conf, method, skorlar
    """
    metin = (metin or "").strip()
    if not metin:
        return {"lang": "en", "ad": "Ingilizce", "en_ad": "English",
                "conf": 0.0, "method": "bos", "skorlar": {}}

    tokenlar = set(_kelimeler(metin))
    skorlar: Dict[str, float] = {}

    # 1) Kelime imzalari (IDF agirlikli) + ek (onek) eslesmesi
    for dil, kelimeler in _IMZA.items():
        if not kelimeler:
            continue
        puan = 0.0
        for w in kelimeler:
            if w in tokenlar:
                puan += _IDF.get(w, 1.0)
        if puan > 0:
            skorlar[dil] = puan

    onek_puan: Dict[str, float] = {}
    for t in tokenlar:
        en_iyi: Dict[str, float] = {}
        for n in range(4, min(len(t), 18) + 1):
            for dil, w in _PREFIX_MAP.get(t[:n], ()):
                p = _IDF.get(w, 1.0) * 0.6
                if p > en_iyi.get(dil, 0.0):
                    en_iyi[dil] = p
        for dil, p in en_iyi.items():
            onek_puan[dil] = onek_puan.get(dil, 0.0) + p
    for dil, p in onek_puan.items():
        skorlar[dil] = skorlar.get(dil, 0.0) + p

    # 2) Ozel karakter imzalari. YALNIZCA ASCII disi karakterler sayilir;
    # aksi halde "c,g,i,o,s,u,a" gibi her metinde bulunan harfler
    # Turkceye surekli bonus verirdi.
    ascii_disi = [c for c in metin if ord(c) >= 0x80]
    if ascii_disi:
        for dil, v in DILLER.items():
            ozel = v[3]
            if len(ozel) < 2:
                continue
            adet = sum(1 for c in ascii_disi if c in ozel)
            if adet:
                skorlar[dil] = skorlar.get(dil, 0.0) + min(adet, 6) * 1.1

    # 3) Yazi sistemi sinyali (guclu)
    oranlar = _script_oranlari(metin)
    en_cok = ""
    en_oran = 0.0
    for dil, oran in oranlar.items():
        if dil == "latin":
            continue
        if oran > en_oran:
            en_cok, en_oran = dil, oran
    if en_cok and en_oran > 0.5:
        # Ayni yazi sistemini paylasan TUM diller taban puani alir;
        # ayirt edici karakterler onlar arasinda siralamayi yapar.
        grup = [en_cok]
        grup += [d for d, s in _AYRICI_SCRIPT.items() if s == en_cok]
        for dil in grup:
            if dil not in DILLER:
                continue
            skorlar[dil] = skorlar.get(dil, 0.0) + 8.0 * en_oran
            ozel = SCRIPT_AYRICI.get(dil, "")
            if ozel:
                adet = sum(1 for c in ascii_disi if c in ozel)
                if adet:
                    skorlar[dil] += min(7.0, adet * 3.0)

    if not skorlar:
        return {"lang": "en", "ad": "Ingilizce", "en_ad": "English",
                "conf": 0.15, "method": "varsayilan", "skorlar": {}}

    sirali = sorted(skorlar.items(),
                    key=lambda kv: (-kv[1], -_ayirici_ayirimi(kv[0], metin)))
    en_iyi_dil, en_iyi_puan = sirali[0]
    ikinci = sirali[1][1] if len(sirali) > 1 else 0.0
    toplam = en_iyi_puan + ikinci
    conf = round(en_iyi_puan / toplam, 3) if toplam > 0 else 0.0
    guven = min(1.0, en_iyi_puan / 8.0) * (0.5 + 0.5 * conf)

    ad = DILLER.get(en_iyi_dil, ("?", "?"))[0]
    en_ad = DILLER.get(en_iyi_dil, ("?", "?"))[1]
    if en_iyi_puan < 1.2:
        # Yeterli kanit yok: en guclu aday dil olarak isaretlenir, guven dusuk
        # kalir. Once "en" donduruluyordu; bu durumda Turkce bir mesaj ceviri
        # katmanina hic girmedigi icin cevap Ingilizce kaliyordu.
        return {"lang": en_iyi_dil, "ad": ad, "en_ad": en_ad,
                "conf": round(min(0.3, guven), 3), "method": "belirsiz",
                "skorlar": dict(sirali[:5])}
    yontem = "script" if (en_cok and en_oran > 0.5 and en_iyi_dil == en_cok) else "stopword"
    return {"lang": en_iyi_dil, "ad": ad, "en_ad": en_ad,
            "conf": round(guven, 3), "method": yontem,
            "skorlar": dict(sirali[:5])}


# ---------------------------------------------------------------------
# Kod bloklari korumasi
# ---------------------------------------------------------------------

_KOD_RE = re.compile("(" + FENCE + ".*?" + FENCE + "|" + BT + "[^" + BT + "\\n]+" + BT + ")", re.S)


def _bolumle(metin: str) -> List[Tuple[bool, str]]:
    """Metni (kod_dilbilgisi, metin) parcalarina boler."""
    parcalar: List[Tuple[bool, str]] = []
    for parca in _KOD_RE.split(metin or ""):
        if not parca:
            continue
        kod = parca.startswith(FENCE) or (parca.startswith(BT) and parca.endswith(BT))
        parcalar.append((kod, parca))
    return parcalar


# Kod isareti: duz ASCII ve ceviri motorlarinin bozamayacagi sekilde.
# Once kontrol karakteri (chr(1)) kullaniliyordu; yerel model bunlari
# sessizce sildigi icin kod icerigi modele hic ulasamiyordu.
_ISARET = "<<KOD%d>>"


def kod_koruyucu(metin: str) -> str:
    """Kod bloklarini gecici isaretlerle degistirir (ceviri oncesi)."""
    parcalar = _bolumle(metin)
    if not parcalar:
        return metin
    out = []
    sayac = 0
    for kod, parca in parcalar:
        if kod:
            out.append(_ISARET % sayac)
            sayac += 1
        else:
            out.append(parca)
    return "".join(out)


def kod_geri_koy(metin: str, parcalar: List[Tuple[bool, str]]) -> str:
    """Isaretleri geri kod ile degistirir."""
    out = metin or ""
    i = 0
    for kod, parca in parcalar:
        if kod:
            out = out.replace(_ISARET % i, parca)
            i += 1
    return out


def _isaretler_korundu(metin: str, parcalar: List[Tuple[bool, str]]) -> bool:
    """Ceviri sonrasi tum kod isaretleri yerinde mi? (kayip kontrolu)"""
    i = 0
    for kod, _ in parcalar:
        if kod:
            if (_ISARET % i) not in (metin or ""):
                return False
            i += 1
    return True


# ---------------------------------------------------------------------
# Ceviri saglayicilari
# ---------------------------------------------------------------------

GEMINI_SISTEM = ("Sen profesyonel bir cevirmensin. Kurallar: "
                 "1) Sadece ceviri metnini yaz, baska hicbir sey yazma. "
                 "2) Kod, dosya yolu, komut, sayi, teknik terim ve ozel "
                 "adlari degistirme. "
                 "3) Kaynak metin zaten hedef dildeyse aynen geri dondur. "
                 "4) Kod bloklarini, HTML etiketlerini ve degiskenleri oldugu "
                 "gibi koru. "
                 "5) Ceviri dogal ve akici olsun; kelime kelime degil.")


def _temizle_yanit(metin: str) -> str:
    """Ceviri yanitindaki kod blok isaretlerini ve bicim artiklarini temizler."""
    out = (metin or "").strip()
    if out.startswith(FENCE):
        out = re.sub("^" + FENCE + "[a-zA-Z]*\\n?", "", out)
        out = re.sub("\\n?" + FENCE + "$", "", out)
    # "Translation:" / "Here is the translation:" gibi on eklerini at
    out = re.sub("^(?:translation|ceviri|cevirisi|translated text)\\s*[:\\-]\\s*",
                 "", out, flags=re.I)
    out = re.sub("^(?:here is|iste|the)\\b[^\\n:]{0,60}:\\s*", "", out, flags=re.I)
    out = out.strip()
    # Markdown kalin yazim ve tirnak artiklari
    if len(out) > 2 and out.startswith("**") and out.endswith("**"):
        out = out[2:-2].strip()
    if len(out) > 2 and out[0] == chr(34) and out[-1] == chr(34):
        out = out[1:-1].strip()
    return out.strip()


def _gemini_ceviri(metin: str, hedef_ad: str,
                   zaman_asimi: int = 25) -> Optional[str]:
    """Gemini isci ile ceviri (hizli, 100+ dil).

    zaman_asimi parametresi once eksikti: govde icindeki referans NameError
    veriyor, cagri tarafi ise 3 arguman gecirdigi icin TypeError veriyordu.
    Bu yuzden Gemini cevirisi hicbir zaman calismiyordu.
    """
    global _GEMINI
    try:
        from gemini import GeminiClient, GeminiError
    except Exception:
        return None
    if _GEMINI is None:
        try:
            _GEMINI = GeminiClient(max_attempts=2, timeout=zaman_asimi)
        except Exception:
            return None
    istek = ("Asagidaki metni %s diline cevir. Metin zaten %s dilindeyse "
             "aynen yaz. SADECE cevirinin kendisini yaz; aciklama, etiket, tirnak "
             "veya bicimlendirme ekleme.\n\n---\n%s\n---" % (hedef_ad, hedef_ad, metin))
    try:
        sonuc = _GEMINI.generate(
            [{"role": "system", "content": GEMINI_SISTEM},
             {"role": "user", "content": istek}],
            temperature=0.1, max_output_tokens=2048)
    except Exception:
        return None
    return _temizle_yanit((sonuc or {}).get("text") or "") or None


# Yerel model icin ayri, sade sistem promptu. Gemini icin yazilmis
# uzun Turkce kurallar 1.5B modelde karsi ceviri yerine "ceviri yapmiyorum"
# tarzi bir cevap uretiyordu.
YEREL_SISTEM = ("You are a translation engine. Output only the translated text. "
                "Never answer the question, never explain, never comment, "
                "never add words that are not in the text.")

_NORM_RE = re.compile(r"[^\w\u0100-\uFFFF]+", re.UNICODE)


def _norm_ceviri(metin: str) -> str:
    """Ceviri karsilastirmasi icin normalize et."""
    return re.sub(r"\s+", " ", _NORM_RE.sub(" ", katla(metin or ""))).strip()


def _ayni_ceviri(girdi: str, ceviri: str) -> bool:
    """Saglayici metni aynen geri mi verdi? (cevirmeyi reddetti)

    Kucuk model bazi girdilerde ceviri yapmayip metni oldugu gibi
    donduruyor ("Oggi fa molto bene..." -> ayni metin). Bu sessiz bir
    hatadir: kullanici cevrilmemis bir cevap gorur. Ayrica kaynak dil
    bilindigi icin isteme hem kaynak hem hedef dili yazilir.
    """
    a = _norm_ceviri(girdi)
    b = _norm_ceviri(ceviri)
    if len(a) < 15 or len(b) < 15:
        return False
    if a == b:
        return True
    try:
        import difflib
        return difflib.SequenceMatcher(None, a, b).ratio() > 0.95
    except Exception:
        return False


def _yerel_istek(metin: str, hedef_ad: str, kaynak_ad: str = "") -> str:
    """Yerel modele gonderilecek ceviri istemi (kisa ve tek dilli).

    Kaynak dil biliniyorsa yazilir: model metni aynen geri vermeyi
    (echo) engeller.
    "reproduce the meaning" yerine "word for word" denir: kucuk model
    "meaning" ifadesini ozetleme istegi sanip reddetme metni uretiyordu
    (A/B: 70.3 -> 75.2, reddetme ornegi 23 -> 65).
    """
    kaynak = ("The text is written in %s. " % kaynak_ad) if kaynak_ad else ""
    return ("%sTranslate the text into %s word for word. Keep every word, "
            "every detail and the same order. Do not summarize, do not "
            "shorten, do not add or remove anything. Output only the "
            "translation.\n\nText:\n%s\n\nTranslation:"
            % (kaynak, hedef_ad, metin))


# Yerel modelin cezaları (olcume dayali ayar).
YEREL_CEZA = 1.15           # tekrar cezasi (dongu kirisini keser)
YEREL_SIKLIK_CEZA = 0.1     # frekans cezasi


def _tekrar_kontrolu(metin: str) -> bool:
    """Ayni parcacin tekrarlanmasi (dongu) tespiti.

    Kucuk model bazi cevirilerde donguye giriyor:
    "Oto plik, ktory pisal: 'Oto plik, ktory pisal: ..." gibi.
    Boyle bir cikti kullanicinin gordugune kesinlikle konulmamali.
    """
    m = re.sub(r"\s+", " ", (metin or "")).strip()
    if len(m) < 60:
        return False
    for boyut in (24, 40):
        parca = m[:boyut]
        if parca and m.count(parca) >= 3:
            return True
    return False


_RED_KALIP = ("uzgunum", "i'm sorry", "i am sorry", "sorry,",
              "i apologize", "as an ai", "i cannot", "i can't", "yapamam")


def _reddetme_mi(girdi: str, ceviri: str) -> bool:
    """Model ceviri yerine reddetme/ozur metni uretti mi?

    Kucuk model bazen "Uzgunum, ama ... uygun degilim" gibi bir oneri metni
    uretiyordu; bu metin kullaniciya gosterilmemeli. Girdide ayni ifade
    varsa (or. "I'm sorry" cevirisi) gecersiz sayilmaz.
    """
    m = katla(ceviri or "").lower()
    g = katla(girdi or "").lower()
    for k in _RED_KALIP:
        if k in m and k not in g:
            return True
    return False


def _yerel_ceviri(metin: str, hedef_ad: str,
                 kaynak_ad: str = "") -> Optional[str]:
    """Yerel llama-server (Qwen) ile ceviri - tamamen cevrimdisi."""
    try:
        import asyncio
        from llm import LlamaClient
    except Exception:
        return None
    istek = _yerel_istek(metin, hedef_ad, kaynak_ad)

    async def _calis(temp: float, ceza: float, siklik: float) -> str:
        cl = LlamaClient()
        return await cl.complete(
            [{"role": "system", "content": YEREL_SISTEM},
             {"role": "user", "content": istek}],
            temperature=temp, max_tokens=1200,
            repeat_penalty=ceza, frequency_penalty=siklik)

    loop = asyncio.new_event_loop()
    try:
        # Sicaklik 0: ceviri deterministik olur ve olcumde +5 puan
        # (A/B: temp 0.1 -> 73.9, temp 0 -> 79.2).
        cev = loop.run_until_complete(_calis(0.0, YEREL_CEZA, YEREL_SIKLIK_CEZA))
        if cev and _tekrar_kontrolu(cev):
            # Dongu varsa daha sert ceza ile bir kez daha dene.
            cev = loop.run_until_complete(_calis(0.2, 1.4, 0.4))
            if cev and _tekrar_kontrolu(cev):
                return None
        if cev and _ayni_ceviri(metin, cev):
            # Model metni aynen geri vermis: kaynak dili belirtip yeniden dene.
            cev = loop.run_until_complete(_calis(0.3, 1.2, 0.2))
            if cev and _ayni_ceviri(metin, cev):
                return None
        if cev and _reddetme_mi(metin, cev):
            # Reddetme metni uretilmis: bir kez daha dene, olmazsa basarisiz.
            cev = loop.run_until_complete(_calis(0.4, 1.1, 0.0))
            if cev and _reddetme_mi(metin, cev):
                return None
        return cev
    except Exception:
        return None
    finally:
        try:
            loop.close()
        except Exception:
            pass
    return _temizle_yanit(cev) or None


def _ceviri_adimi(metin: str, hedef_ad: str, saglayici: str,
                  oncelik: str, kaynak_ad: str = "") -> Tuple[Optional[str], str]:
    """Tek bir metin parcasi icin ceviri. (metin, saglayici) doner."""
    # oncelik="hiz"   -> yerel model once (sicak onbellekte 1-2 sn)
    # oncelik="kalite"-> gemini once, zaman asimi olursa yerel modele dusulur
    siralar = ("local", "gemini") if oncelik == "hiz" else ("gemini", "local")
    # Kalit kritik cevap cevirisinde Gemini beklenir (kota nedeniyle yavas olabilir).
    zaman_asimi = 25 if oncelik == "kalite" else 8
    for adim in siralar:
        if adim == "gemini" and saglayici in ("gemini", "auto"):
            ceviri = _gemini_ceviri(metin, hedef_ad, zaman_asimi)
            if (ceviri and not _ayni_ceviri(metin, ceviri)
                    and not _reddetme_mi(metin, ceviri)):
                return ceviri, "gemini"
        elif adim == "local" and saglayici in ("local", "auto"):
            ceviri = _yerel_ceviri(metin, hedef_ad, kaynak_ad)
            if (ceviri and not _ayni_ceviri(metin, ceviri)
                    and not _reddetme_mi(metin, ceviri)):
                return ceviri, "local"
    return None, ""


def _segmentli_ceviri(parcalar: List[Tuple[bool, str]], hedef_ad: str,
                      saglayici: str, oncelik: str,
                      kaynak_ad: str = "") -> Optional[str]:
    """Kod parcalarini cevirmeden, yalnizca metin parcalarini cevirir.

    Ceviri motoru isaretleri bozdugu durumda devreye girer; boylece kod
    icerigi hicbir kosulda kaybolmaz.
    """
    out = []
    for kod, parca in parcalar:
        if kod or not parca.strip():
            out.append(parca)
            continue
        adim, _ = _ceviri_adimi(parca, hedef_ad, saglayici, oncelik,
                                       kaynak_ad)
        if not adim:
            return None
        out.append(adim)
    return "".join(out)


def cevir(metin: str, hedef_dil: str = "en",
          saglayici: Optional[str] = None,
          oncelik: str = "kalite") -> Dict[str, Any]:
    """Metni hedef dile cevirir. Kod bloklari korunur."""
    metin = metin or ""
    hedef_dil = (hedef_dil or "en").strip()
    saglayici = (saglayici or AYAR.get("saglayici") or "auto").strip().lower()
    sonuc: Dict[str, Any] = {"ok": False, "text": metin, "saglayici": saglayici,
                            "hedef": hedef_dil, "kaynak": "", "not": ""}
    if not metin.strip():
        sonuc["ok"] = True
        sonuc["not"] = "Bos metin."
        return sonuc
    if saglayici == "none":
        sonuc["ok"] = True
        sonuc["not"] = "Ceviri kapali."
        return sonuc

    tespit = dil_tespit(metin)
    sonuc["kaynak"] = tespit["lang"]
    if tespit["lang"] == hedef_dil:
        sonuc["ok"] = True
        sonuc["text"] = metin
        sonuc["not"] = "Zaten hedef dilde."
        return sonuc

    parcalar = _bolumle(metin)
    korunmus = kod_koruyucu(metin)
    hedef_ad = DILLER.get(hedef_dil, ("", hedef_dil))[1] or hedef_dil
    # Kaynak dili biliniyorsa isteme yazilir: yerel model metni aynen geri
    # vermeyi (echo) bu sayede birakir.
    kaynak_ad = DILLER.get(tespit["lang"], ("", ""))[1] or ""

    # Bellek: ayni metin tekrar cevrilirse aninda doner.
    anahtar = (metin.strip()[:400], hedef_dil, saglayici, oncelik)
    if anahtar in _CACHE:
        eski = dict(_CACHE[anahtar])
        eski["not"] = "Onbellekten."
        return eski

    ceviri, kullanilan = _ceviri_adimi(korunmus, hedef_ad, saglayici,
                                          oncelik, kaynak_ad)

    if not ceviri:
        sonuc["not"] = "Ceviri saglayicisi cevap vermedi; metin aynen gonderildi."
        sonuc["saglayici"] = "none"
        return sonuc

    if _isaretler_korundu(ceviri, parcalar):
        sonuc["text"] = kod_geri_koy(ceviri, parcalar)
    else:
        # Ceviri motoru isaretleri bozdu: kod parcalarini cevirmeden,
        # yalnizca metin parcalarini cevirip birlestir (kayip yok).
        parcali = _segmentli_ceviri(parcalar, hedef_ad, saglayici,
                                       oncelik, kaynak_ad)
        if parcali is not None:
            sonuc["text"] = parcali
            sonuc["not"] = "Kod isaretleri bozuldu; kod parca parca korundu."
        else:
            sonuc["text"] = kod_geri_koy(ceviri, parcalar)
    sonuc["ok"] = True
    sonuc["saglayici"] = kullanilan
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.clear()
    _CACHE[anahtar] = dict(sonuc)
    return sonuc


def config_yukle(yol: Optional[str] = None) -> Dict[str, Any]:
    """config/config.json icindeki 'translator' bolumunu uygular."""
    if not yol:
        yol = os.path.join(os.path.dirname(HERE), "config", "config.json")
    try:
        with open(yol, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except Exception:
        return dict(AYAR)
    bolum = cfg.get("translator") or {}
    for anahtar in ("aktif", "saglayici", "hedef_dil", "model_dil", "yanit_dili"):
        if anahtar in bolum:
            AYAR[anahtar] = bolum[anahtar]
    return dict(AYAR)


config_yukle()


def durum() -> Dict[str, Any]:
    """Ceviri katmaninin durumu (arayuz / API icin)."""
    return {"aktif": AYAR.get("aktif"), "saglayici": AYAR.get("saglayici"),
            "hedef_dil": AYAR.get("hedef_dil"), "model_dil": AYAR.get("model_dil"),
            "yanit_dili": AYAR.get("yanit_dili"),
            "dil_sayisi": len(DILLER), "script_sayisi": len(SCRIPT_ARALIK)}