# -*- coding: utf-8 -*-
"""Jarvis alt ajanlari - sohbet mi, yazilim gorevi mi?

ALT AJAN 1 - Sohbet Muhafizi:
    Bir mesajin SADECE SOHBET mi yoksa YAZILIM GOREVI mi oldugunu belirler.
    Kural motoru (yuksek kesinlik) + egitilmis siniflandirici (varsa).

ALT AJAN 2 - Komut Avcisi:
    Gorev varsa eylemi (yaz/duzenle/calistir/...) ve hedefi (dosya yolu) cikarir.
    Boylece isci ajan "komutu" tahmin etmez, net bir hedef alir.

HEDEF: Kucuk modelin "sohbeti komut sanip" kod yazmaya calismasini engellemek.
Her ikisi de ANLIKTIR (LLM cagrisi YOK) - CPU ve sure maliyeti ~0.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)


# ---------------------------------------------------------------------
# Kural tablolari
# ---------------------------------------------------------------------

# Yazilim gorevi yapan fiiller (TR + EN)
EYLEM_TR = [
    "yaz", "yazsana", "yazdir", "yazdirsin", "olustur", "olustursana", "ekle",
    "eklesene", "duzenle", "duzenlesene", "degistir", "sil", "kaldir",
    "duzelt", "duzeltsene", "derle", "derlesene", "calistir", "calistirsana",
    "kostur", "kosursene", "test", "testet", "oku", "okuman", "listele",
    "ara", "kur", "guncelle", "aktar", "aktarsana", "yeniden yaz", "refactor",
    "ayikla", "coz", "calistirilsin", "incele", "goster", "yazdirsin",
]

EYLEM_EN = [
    "write", "create", "add", "edit", "change", "modify", "delete", "remove",
    "fix", "build", "compile", "run", "execute", "test", "read", "open",
    "list", "search", "install", "update", "refactor", "debug", "generate",
    "make", "rename", "move", "copy", "download", "print", "show", "check",
]

# Kod/nesne hedefleri (bir hedef varsa mesaj buyuk ihtimalle gorevdir)
HEDEF_TR = [
    "dosya", "dosyalar", "klasor", "klasoru", "proje", "projesi", "program",
    "programi", "script", "kod", "kodu", "fonksiyon", "sinif", "modul",
    "test", "testler", "uygulama", "oyun", "sayfa", "proje klasoru",
]
HEDEF_EN = [
    "file", "files", "folder", "directory", "project", "program", "script",
    "code", "function", "class", "module", "test", "tests", "app", "game",
    "page", "library", "package", "config",
]

# Yaratici / gunluk yazim istekleri -> KOD DEGIL, sohbettir.
YARATICI_TR = [
    "siir", "hikaye", "roman", "masal", "yemek tarifi", "tarif", "recete",
    "meme", "slogan", "motivasyon", "soz", "sarki soz", "eposta", "e-posta",
    "mail", "mesaj yaz", "cv", "ozgecmis", "mektup", "blog yazisi", "makale",
    "odev", "sunum", "manzara", "aciklama yaz", "ozet yaz", "paylasim",
]
YARATICI_EN = [
    "poem", "story", "haiku", "recipe", "joke", "slogan", "motivation",
    "email", "e-mail", "letter", "essay", "article", "blog post", "caption",
    "resume", "cv", "summary", "prayer", "speech",
]

# Bilgi / tanim sorulari -> sohbet
SORU_TR = [
    "nedir", "ne demek", "ne ise yarar", "nasil calisir", "acikla", "anlat",
    "farki", "farkinda", "neden", "nasil", "hangi", "kim", "kac", "nerede",
    "ne kadar", "ornekle", "ornegin", "tanim", "bilgi ver", "soyle",
]
SORU_EN = [
    "what is", "whats", "what are", "what does", "how does", "how do",
    "how can", "explain", "tell me about", "difference between", "why",
    "which", "who is", "where is", "when did", "example of", "meaning",
]

# Jarvis hakkinda / kucuk sohbet
KUCUK_SOHBET_TR = [
    "merhaba", "selam", "nasilsin", "ne haber", "tesekkur", "tesekkurler",
    "tamam", "anladim", "olur", "olur mu", "napiyorsun", "sen kimsin",
    "ne yapabilirsin", "nasil calisiyorsun", "iyi geceler", "gunaydin",
    "kolay gelsin", "hos bulduk", "seni seviyorum", "gorusuruz",
]
KUCUK_SOHBET_EN = [
    "hello", "hi there", "how are you", "thanks", "thank you", "ok",
    "okay", "got it", "who are you", "what can you do", "good night",
    "good morning", "see you", "nice to meet you",
]


def _katla(metin: str) -> str:
    """Aksan katlama + kucuk harf (Turkce ekler icin)."""
    try:
        from translator import katla as _k
        return _k(metin)
    except Exception:
        return (metin or "").lower()


def _liste_esles(dizin: List[str], metin_kat: str, sozcuk: bool = False) -> List[str]:
    """Dizin icindeki kaliplarin metinde bulundugunu dondurur."""
    bulunan: List[str] = []
    for kalip in dizin:
        if sozcuk:
            if re.search(r"(?<![\w])" + re.escape(kalip) + r"(?![\w])", metin_kat):
                bulunan.append(kalip)
        elif kalip in metin_kat:
            bulunan.append(kalip)
    return bulunan


_DOSYA_UZANTI = re.compile(r"[\w./\\-]+\.(?:sqlite|yaml|json|toml|html|scss|java|jsx|tsx|ini|cfg|csv|bat|ps1|cpp|hpp|php|sql|exe|dll|log|txt|pyw|xml|css|md|py|js|ts|cs|kt|go|rs|rb|db)", re.I)
_YOL_IPATU = re.compile(r"(?:[A-Za-z]:[\\/][\w.\\/-]+|workspace[/\\][\w.\\/-]+|\b[\w-]+(?:[/\\][\w.-]+)*[/\\][\w.-]+\.[A-Za-z0-9]{1,6}\b)", re.I)
_SOZ_KOD = re.compile(r"```|<CMD|<WRITE|def |class |import |function |const |let |var ", re.I)


# ---------------------------------------------------------------------
# ALT AJAN 1 - Sohbet Muhafizi
# ---------------------------------------------------------------------


class SohbetMuhafizi:
    """Mesaj: sohbet mi, yazilim gorevi mi?

    Doner:
      {"tur": "sohbet" | "gorev", "guven": 0.0-1.0, "eylem": "...",
       "gerekce": "...", "sinyaller": {...}}
    """

    AD = "Sohbet Muhafizi"
    GOREV_ESIK = 0.55          # egitilmis model icin karar esigi

    def __init__(self, model_yolu: Optional[str] = None):
        self.model_yolu = model_yolu or os.path.join(ROOT, "data", "agents", "model.json")
        self._model = None
        self._model_yuklendi = False

    # -- model ---------------------------------------------------------
    def _modeli_yukle(self) -> Optional[Dict[str, Any]]:
        if self._model_yuklendi:
            return self._model
        self._model_yuklendi = True
        try:
            if os.path.isfile(self.model_yolu):
                with open(self.model_yolu, "r", encoding="utf-8") as fh:
                    self._model = json.load(fh)
        except Exception:
            self._model = None
        return self._model

    def model_var(self) -> bool:
        return self._modeli_yukle() is not None

    def _ozellikler(self, metin: str) -> List[int]:
        """Karakter n-gram (3-5) -> sabit boyutlu hash indeksi."""
        model = self._modeli_yukle() or {}
        boyut = int(model.get("ozellik_sayisi", 4096))
        n_list = model.get("ngram", [3, 4, 5])
        temiz = _katla(metin)
        indeksler: List[int] = []
        for n in n_list:
            for i in range(max(0, len(temiz) - n + 1)):
                parca = temiz[i:i + n]
                h = int(hashlib.md5(parca.encode("utf-8")).hexdigest()[:8], 16)
                indeksler.append(h % boyut)
        return indeksler

    def _model_tahmin(self, metin: str) -> Tuple[float, Dict[str, Any]]:
        """(p_gorev, detay) - saf python sigmoid, model yoksa (0.0, {})."""
        model = self._modeli_yukle()
        if not model:
            return 0.0, {"model": "yok"}
        agirliklar = model.get("agirliklar") or []
        if not agirliklar:
            return 0.0, {"model": "bozuk"}
        z = float(model.get("bias", 0.0))
        for idx in self._ozellikler(metin):
            if idx < len(agirliklar):
                z += agirliklar[idx]
        p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
        return p, {"model": "egitilmis", "p_gorev": round(p, 3),
                   "egitim": model.get("egitim", {})}

    # -- kural motoru --------------------------------------------------
    def _sinyaller(self, metin: str) -> Dict[str, Any]:
        m = _katla(metin)
        eylem_tr = _liste_esles(EYLEM_TR, m, sozcuk=True)
        eylem_en = _liste_esles(EYLEM_EN, m, sozcuk=True)
        hedef_tr = _liste_esles(HEDEF_TR, m, sozcuk=True)
        hedef_en = _liste_esles(HEDEF_EN, m, sozcuk=True)
        yaratici = _liste_esles(YARATICI_TR, m, sozcuk=True) + _liste_esles(YARATICI_EN, m, sozcuk=True)
        soru = _liste_esles(SORU_TR, m, sozcuk=True) + _liste_esles(SORU_EN, m, sozcuk=True)
        kucuk = _liste_esles(KUCUK_SOHBET_TR, m, sozcuk=True) + _liste_esles(KUCUK_SOHBET_EN, m, sozcuk=True)
        dosyalar = _DOSYA_UZANTI.findall(metin or "")
        yollar = _YOL_IPATU.findall(metin or "")
        kod_lu = bool(_SOZ_KOD.search(metin or ""))
        soru_isi = "?" in (metin or "")
        return {"eylem_tr": eylem_tr, "eylem_en": eylem_en,
                "hedef_tr": hedef_tr, "hedef_en": hedef_en,
                "yaratici": yaratici, "soru": soru, "kucuk": kucuk,
                "dosya": dosyalar, "yol": yollar, "kod_lu": kod_lu,
                "soru_isi": soru_isi}

    # -- ana analiz ----------------------------------------------------
    def analiz(self, mesaj: str) -> Dict[str, Any]:
        mesaj = (mesaj or "").strip()
        if not mesaj:
            return {"tur": "sohbet", "guven": 1.0, "eylem": "chat",
                    "gerekce": "Bos mesaj.", "sinyaller": {}}
        s = self._sinyaller(mesaj)
        eylemler = s["eylem_tr"] + s["eylem_en"]
        hedefler = s["hedef_tr"] + s["hedef_en"]
        kod_hedefi = bool(s["dosya"] or s["yol"] or s["kod_lu"])
        nesne_hedefi = bool(hedefler)
        toplam_hedef = kod_hedefi or nesne_hedefi

        # GOREV sinyalleri
        eylem_var = bool(eylemler)
        guclu_gorev = eylem_var and toplam_hedef
        # Yaratici istek: eylem olsa bile kod hedefi yoksa sohbettir
        yaratici_kurali = bool(s["yaratici"]) and not kod_hedefi
        # Bilgi sorusu: eylem olsa bile kod hedefi yoksa sohbettir
        soru_kurali = bool(s["soru"]) and not kod_hedefi
        # Sadece soru isareti + kod hedefi yoksa sohbettir
        sadece_soru = s["soru_isi"] and not toplam_hedef
        kucuk_sohbet = bool(s["kucuk"]) and not guclu_gorev

        p_model, model_detay = self._model_tahmin(mesaj)

        if guclu_gorev and not yaratici_kurali and not soru_kurali:
            return {"tur": "gorev", "guven": 0.9,
                    "eylem": self._en_uygun_eylem(eylemler),
                    "gerekce": "Eylem + kod/nesne hedefi birlikte.",
                    "sinyaller": s, "model": model_detay}
        if yaratici_kurali or soru_kurali or sadece_soru or kucuk_sohbet:
            neden = ("Yaratici yazim istegi" if yaratici_kurali else
                     "Bilgi sorusu" if soru_kurali else
                     "Sadece soru isareti" if sadece_soru else "Kucuk sohbet")
            return {"tur": "sohbet", "guven": 0.85, "eylem": "chat",
                    "gerekce": neden + "; kod hedefi yok.",
                    "sinyaller": s, "model": model_detay}

        # Belirsiz: egitilmis model karar verir
        if self.model_var() and p_model >= self.GOREV_ESIK:
            return {"tur": "gorev", "guven": round(p_model, 3),
                    "eylem": self._en_uygun_eylem(eylemler) or "unknown",
                    "gerekce": "Egitilmis siniflandirici p=%.2f" % p_model,
                    "sinyaller": s, "model": model_detay}
        if self.model_var():
            return {"tur": "sohbet", "guven": round(1.0 - p_model, 3),
                    "eylem": "chat",
                    "gerekce": "Egitilmis siniflandirici p=%.2f" % p_model,
                    "sinyaller": s, "model": model_detay}

        # Model yok: eylem+hedef olmadiginda sohbet, aksi halde belirsiz gorev
        if eylem_var:
            return {"tur": "gorev", "guven": 0.55,
                    "eylem": self._en_uygun_eylem(eylemler),
                    "gerekce": "Eylem var ama hedef zayif; dikkatli yonlendirme.",
                    "sinyaller": s, "model": model_detay}
        return {"tur": "sohbet", "guven": 0.7, "eylem": "chat",
                "gerekce": "Yazilim eylemi tespit edilmedi.",
                "sinyaller": s, "model": model_detay}

    @staticmethod
    def _en_uygun_eylem(eylemler: List[str]) -> str:
        """Eylem listesinden aksiyon turunu secer."""
        eslesme = [
            (["yaz", "yazdir", "yazsana", "write", "generate", "create", "olustur"], "write"),
            (["duzenle", "degistir", "edit", "modify", "change", "duzelt", "fix"], "edit"),
            (["sil", "kaldir", "delete", "remove"], "edit"),
            (["calistir", "kostur", "run", "execute"], "run"),
            (["derle", "build", "compile"], "build"),
            (["oku", "okuman", "read", "open"], "read"),
            (["listele", "list", "goster", "show"], "list"),
            (["ara", "search"], "search"),
            (["test", "testet"], "run"),
            (["ekle", "add"], "write"),
        ]
        for anahtar, aksiyon in eslesme:
            for e in eylemler:
                if e in anahtar:
                    return aksiyon
        return "unknown"


# ---------------------------------------------------------------------
# ALT AJAN 2 - Komut Avcisi
# ---------------------------------------------------------------------

_NOKTA = " .,;:\"" + chr(39)


class KomutAvcisi:
    """Gorev mesajindan eylemi ve hedefi cikarir.

    Doner:
      {"eylem": "write", "hedef": "oyun.py", "hedef_tipi": "dosya",
       "guven": 0.9, "gerekce": "...", "onerilen": "..."}
    """

    AD = "Komut Avcisi"

    EYLEM_ADI = {
        "write": "create a new file",
        "edit": "modify an existing file",
        "run": "run the project / tests",
        "read": "read a file",
        "list": "list the files",
        "build": "build / compile the project",
        "fix": "fix the reported error",
        "create": "create the project structure",
        "search": "search in the codebase",
        "unknown": "analyze and act on the request",
    }

    def analiz(self, mesaj: str, muhafiz_sonuc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        mesaj = (mesaj or "").strip()
        if muhafiz_sonuc is None:
            s = SohbetMuhafizi()._sinyaller(mesaj)
        else:
            s = muhafiz_sonuc.get("sinyaller", {})
        eylemler = (s.get("eylem_tr") or []) + (s.get("eylem_en") or [])
        eylem = SohbetMuhafizi._en_uygun_eylem(eylemler)
        if muhafiz_sonuc and muhafiz_sonuc.get("eylem") not in (None, "chat", "unknown"):
            eylem = muhafiz_sonuc["eylem"]

        hedef, hedef_tipi = self._hedef_bul(mesaj)
        guven = 0.6
        if hedef:
            guven = 0.9
        elif eylem != "unknown":
            guven = 0.65

        onerilen = self.EYLEM_ADI.get(eylem, self.EYLEM_ADI["unknown"])
        if hedef:
            onerilen += " -> " + hedef

        return {"eylem": eylem, "hedef": hedef, "hedef_tipi": hedef_tipi,
                "guven": guven, "onerilen": onerilen,
                "gerekce": self._gerekce(eylem, hedef)}

    @staticmethod
    def _hedef_bul(mesaj: str) -> Tuple[str, str]:
        """Dosya yolu / dosya adi hedefini bulur."""
        yol = _YOL_IPATU.search(mesaj or "")
        if yol:
            return yol.group(0).strip(_NOKTA), "yol"
        dosya = _DOSYA_UZANTI.search(mesaj or "")
        if dosya:
            return dosya.group(0).strip(_NOKTA), "dosya"
        for ad in ("requirements.txt", "readme.md", "main.py", "index.html",
                   "app.py", "server.py", "config.json"):
            if ad in (mesaj or "").lower():
                return ad, "dosya"
        m = re.search(r"([\w.-]{2,40})\s+(?:dosyas[ıi]n[ıi]|dosyas[ıi]|file)",
                      mesaj or "", re.I)
        if m:
            return m.group(1), "ad"
        return "", ""

    @staticmethod
    def _gerekce(eylem: str, hedef: str) -> str:
        if eylem == "unknown" and not hedef:
            return "Eylem ve hedef bulunamadi."
        if not hedef:
            return "Eylem: %s (hedef belirtilmemis)." % eylem
        return "Eylem: %s | Hedef: %s" % (eylem, hedef)


# ---------------------------------------------------------------------
# Modul seviyesi tekil ornekler
# ---------------------------------------------------------------------

SOHBET_MUHAFIZI = SohbetMuhafizi()
KOMUT_AVCISI = KomutAvcisi()


def analiz_et(mesaj: str) -> Dict[str, Any]:
    """Iki alt ajani sirasiyla calistirir."""
    muhafiz = SOHBET_MUHAFIZI.analiz(mesaj)
    if muhafiz["tur"] == "gorev":
        komut = KOMUT_AVCISI.analiz(mesaj, muhafiz)
        yonlendirme = "isci"
    else:
        komut = {"eylem": "chat", "hedef": "", "hedef_tipi": "", "guven": 1.0,
                 "onerilen": "yanitla (kod/mesaj uretme)",
                 "gerekce": "Sohbet olarak yorumlandi."}
        yonlendirme = "yerel"
    return {"sohbet": muhafiz, "komut": komut, "yonlendirme": yonlendirme}


def durum() -> Dict[str, Any]:
    """Alt ajanlarin durumu (arayuz / API icin)."""
    return {"sohbet_muhafizi": {"ad": SohbetMuhafizi.AD,
                                "model": SOHBET_MUHAFIZI.model_var(),
                                "model_yolu": SOHBET_MUHAFIZI.model_yolu,
                                "esik": SohbetMuhafizi.GOREV_ESIK},
            "komut_avcisi": {"ad": KomutAvcisi.AD,
                             "eylemler": sorted(set(KomutAvcisi.EYLEM_ADI.keys()))},
            "kural_esikleri": {"gorev": SohbetMuhafizi.GOREV_ESIK}}


# Sohbet modunda kullanilan sistem promptu: komut uretmeyi yasaklar.
SOHBET_SYSTEM_PROMPT = """Sen JARVIS'sin: Turkce, sakin, yardimci bir asistan.

KURALLAR:
- Kullaniciya SADECE sordugunu cevapla; kafasina gore ek is yapma.
- Bildiginden baska bir sey uydurma. Emin degilsen "bilmiyorum" de.
- Kullanici SOHBET ediyor: HICBIR komut uretme, HICBIR dosya yazma,
  HICBIR komut etiketi (<CMD> / <WRITE>) kullanma.
- Verilen YEREL VERI / HAVA DURUMU / WEB ARAMASI / ARAC SONUCLARI
  bloklarini kaynak olarak kullan; tarih ve kaynak belirt.
- Bir arac gerekiyorsa <SYS id="kimlik">sorgu</SYS> yaz; sunucu calistirip
  sonucu geri verir. Verilen metne uygun araci sec, kafana gore arac secme.
- En fazla 3-4 cumle yaz. Dogal ve oz ol.
- Kod veya komut istenirse once kisa bir aciklama yap ve onayini sor;
  icerigi otomatik calistirma."""


# Ceviri katmani ACIK iken kullanilan Ingilizce promptlar. Model Ingilizce
# yanit verir; cevap kullanici diline geri cevrilir. Boylece zayif modelin
# dogrudan Turkce cevabindaki bozulma onlenir.
SYSTEM_PROMPT_EN = """You are JARVIS. Rules:
- Do ONLY what the user's message asks; never invent extra work.
- Never invent facts. If you are unsure, say you don't know.
- To run a command use <CMD reason="why">command</CMD>.
- To write a file use <WRITE path="file.py">code</WRITE>.
- Only write inside the project workspace. Never touch system folders.
- Never delete anything. Reply in English, at most 3 sentences."""


SOHBET_SYSTEM_PROMPT_EN = """You are JARVIS: a calm, helpful assistant.

RULES:
- Answer ONLY what the user asked; never invent extra work.
- Never invent facts. If you are unsure, say you don't know.
- The user is CHATTING: do NOT produce commands, do NOT write files,
  do NOT use the tags <CMD> or <WRITE>.
- Use the YEREL VERI / HAVA DURUMU / WEB ARAMASI / ARAC SONUCLARI blocks
  as sources and state the date of the data.
- If a tool is needed, write <SYS id="tool-id">query</SYS>; the server runs it
  and returns the result. Pick the tool that matches the given text.
- Reply in English, at most 3-4 sentences. If the user asks for code or a
  command, explain briefly and ask for confirmation first."""