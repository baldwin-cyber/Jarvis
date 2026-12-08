# -*- coding: utf-8 -*-
"""Jarvis sistem katalogu ureticisi (katalog uretici).

Gorev: ADAYLAR listesindeki HTTP sistem adaylarini canli olarak dogrular ve
yalnizca dogrulanan adaylari app/systems_catalog.json dosyasina yazar.

Dogrulama kriterleri (app/systems.py motoruyla birebir ayni istek):
  * HTTP 200 olmali (404/403/000/timeout elenir)
  * tip "json"  -> govde JSON olarak parse edilmeli
  * tip "rss"   -> govde icinde <item> bulunmali
  * tip "text"  -> govde bos olmamali
  * cikti alani (template/fields/extract) bos kalmamali; ayrica varsa
    "kontrol" yolu None donmemeli (yani gercek veri gelmeli)

Kullanim:
    python -u tools/build-systems-catalog.py
    python -u tools/build-systems-catalog.py --kontrol 30   (canli ornek kontrol)
    python -u tools/build-systems-catalog.py --kategori hava  (tek kategori)

Not: Kod icinde Turkce karakter kullanilmaz (ASCII kurali).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import systems as S  # noqa: E402

KATALOG_YOLU = os.path.join(ROOT, "app", "systems_catalog.json")
ZAMAN_ASIMI = 12
ISPARK = 10
HOST_ARALIK = 0.3
HOST_KILIT = threading.Lock()
_HOST_SONRAKI = {}
YENIDEN_DENE_KODLAR = ("429", "500", "502", "503", "504")


def J(kimlik, ad, kategori, notu, url, ornek="", tip="json", kontrol=None, **ek):
    """JSON tipi sistem adayi."""
    d = {"id": kimlik, "ad": ad, "kategori": kategori, "not": notu,
         "url": url, "type": tip, "ornek": ornek}
    if kontrol:
        d["_kontrol"] = kontrol
    d.update(ek)
    return d


def R(kimlik, ad, kategori, notu, url, limit=5):
    """RSS tipi sistem adayi."""
    return {"id": kimlik, "ad": ad, "kategori": kategori, "not": notu,
            "url": url, "type": "rss", "limit": limit,
            "ornek": "guncel basliklar"}


def T(kimlik, ad, kategori, notu, url, ornek="", kontrol=None):
    """Duz metin tipi sistem adayi."""
    d = {"id": kimlik, "ad": ad, "kategori": kategori, "not": notu,
         "url": url, "type": "text", "ornek": ornek}
    if kontrol:
        d["_kontrol"] = kontrol
    return d


# =====================================================================
# 1) RSS HABER SISTEMLERI
# =====================================================================
RSS = [
    R("haber-hurriyet-ekonomi", "Hurriyet Ekonomi", "haber",
      "Hurriyet ekonomi haberleri RSS akisi", "https://www.hurriyet.com.tr/rss/ekonomi"),
    R("haber-hurriyet-spor", "Hurriyet Spor", "haber",
      "Hurriyet spor haberleri RSS akisi", "https://www.hurriyet.com.tr/rss/spor"),
    R("haber-hurriyet-teknoloji", "Hurriyet Teknoloji", "haber",
      "Hurriyet teknoloji haberleri RSS akisi", "https://www.hurriyet.com.tr/rss/teknoloji"),
    R("haber-hurriyet-dunya", "Hurriyet Dunya", "haber",
      "Hurriyet dunya haberleri RSS akisi", "https://www.hurriyet.com.tr/rss/dunya"),
    R("haber-hurriyet-gundem", "Hurriyet Gundem", "haber",
      "Hurriyet gundem haberleri RSS akisi", "https://www.hurriyet.com.tr/rss/gundem"),
    R("haber-sabah-spor", "Sabah Spor", "haber",
      "Sabah spor haberleri RSS akisi", "https://www.sabah.com.tr/rss/spor.xml"),
    R("haber-sabah-ekonomi", "Sabah Ekonomi", "haber",
      "Sabah ekonomi haberleri RSS akisi", "https://www.sabah.com.tr/rss/ekonomi.xml"),
    R("haber-sabah-dunya", "Sabah Dunya", "haber",
      "Sabah dunya haberleri RSS akisi", "https://www.sabah.com.tr/rss/dunya.xml"),
    R("haber-sabah-yasam", "Sabah Yasam", "yasam",
      "Sabah yasam ve magazin haberleri", "https://www.sabah.com.tr/rss/yasam.xml"),
    R("haber-haberturk", "Haberturk", "haber",
      "Haberturk gundem haberleri RSS akisi", "https://www.haberturk.com/rss"),
    R("haber-bloomberght", "Bloomberg HT", "ekonomi",
      "Bloomberg HT ekonomi haberleri RSS akisi", "https://www.bloomberght.com/rss"),
    R("haber-dunya", "Dunya", "haber",
      "Dunya gazetesi haberleri RSS akisi", "https://www.dunya.com/rss"),
    R("haber-yenisafak", "Yeni Safak", "haber",
      "Yeni Safak haberleri RSS akisi", "https://www.yenisafak.com/rss"),
    R("haber-shiftdelete", "ShiftDelete", "teknoloji",
      "ShiftDelete teknoloji haberleri RSS akisi", "https://www.shiftdelete.net/feed"),
    R("haber-webrazzi", "Webrazzi", "teknoloji",
      "Webrazzi teknoloji gundemi RSS akisi", "https://webrazzi.com/feed/"),
    R("haber-technopat", "Technopat", "teknoloji",
      "Technopat teknoloji haberleri RSS akisi", "https://www.technopat.net/feed/"),
    R("haber-aljazeera", "Al Jazeera", "haber",
      "Al Jazeera dunya haberleri RSS akisi", "https://www.aljazeera.com/xml/rss/all.xml"),
    R("haber-euronews", "Euronews", "haber",
      "Euronews haberleri RSS akisi", "https://www.euronews.com/rss?level=theme&name=news"),
    R("haber-guardian-dunya", "The Guardian Dunya", "haber",
      "Guardian dunya haberleri RSS akisi", "https://www.theguardian.com/world/rss"),
    R("haber-guardian-uk", "The Guardian UK", "haber",
      "Guardian Ingiltere haberleri RSS akisi", "https://www.theguardian.com/uk/rss"),
    R("haber-guardian-teknoloji", "The Guardian Teknoloji", "teknoloji",
      "Guardian teknoloji haberleri RSS akisi", "https://www.theguardian.com/uk/technology/rss"),
    R("haber-guardian-ekonomi", "The Guardian Ekonomi", "ekonomi",
      "Guardian ekonomi haberleri RSS akisi", "https://www.theguardian.com/uk/business/rss"),
    R("haber-guardian-cevre", "The Guardian Cevre", "bilim",
      "Guardian cevre haberleri RSS akisi", "https://www.theguardian.com/uk/environment/rss"),
    R("haber-guardian-spor", "The Guardian Spor", "spor",
      "Guardian spor haberleri RSS akisi", "https://www.theguardian.com/uk/sport/rss"),
    R("haber-npr-ana", "NPR Ana Haber", "haber",
      "NPR ana haber akisi", "https://feeds.npr.org/1001/rss.xml"),
    R("haber-npr-ekonomi", "NPR Ekonomi", "ekonomi",
      "NPR ekonomi haberleri akisi", "https://feeds.npr.org/1017/rss.xml"),
    R("haber-npr-bilim", "NPR Bilim", "bilim",
      "NPR bilim haberleri akisi", "https://feeds.npr.org/1019/rss.xml"),
    R("haber-npr-saglik", "NPR Saglik", "saglik",
      "NPR saglik haberleri akisi", "https://feeds.npr.org/1006/rss.xml"),
    R("haber-npr-para", "NPR Para", "ekonomi",
      "NPR para ve ekonomi akisi", "https://feeds.npr.org/1057/rss.xml"),
    R("haber-npr-bilim-teknoloji", "NPR Bilim Teknoloji", "bilim",
      "NPR bilim ve teknoloji akisi", "https://feeds.npr.org/1039/rss.xml"),
    R("haber-npr-sanat", "NPR Sanat", "yasam",
      "NPR sanat ve kultur akisi", "https://feeds.npr.org/1018/rss.xml"),
    R("haber-nyt-dunya", "New York Times Dunya", "haber",
      "NYT dunya haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    R("haber-nyt-teknoloji", "New York Times Teknoloji", "teknoloji",
      "NYT teknoloji haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml"),
    R("haber-nyt-ekonomi", "New York Times Ekonomi", "ekonomi",
      "NYT ekonomi haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"),
    R("haber-nyt-bilim", "New York Times Bilim", "bilim",
      "NYT bilim haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Science.xml"),
    R("haber-nyt-saglik", "New York Times Saglik", "saglik",
      "NYT saglik haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Health.xml"),
    R("haber-nyt-opinion", "New York Times Gorus", "haber",
      "NYT gorus yazilari RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Opinion.xml"),
    R("haber-nyt-kitap", "New York Times Kitap", "egitim",
      "NYT kitap haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Books.xml"),
    R("haber-bbc-turkce", "BBC Turkce", "haber",
      "BBC Turkce haberleri RSS akisi", "https://feeds.bbci.co.uk/turkce/rss.xml"),
    R("haber-bbc-dunya", "BBC Dunya", "haber",
      "BBC dunya haberleri RSS akisi", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    R("haber-bbc-teknoloji", "BBC Teknoloji", "teknoloji",
      "BBC teknoloji haberleri RSS akisi", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    R("haber-bbc-ekonomi", "BBC Ekonomi", "ekonomi",
      "BBC ekonomi haberleri RSS akisi", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    R("haber-bbc-bilim", "BBC Bilim", "bilim",
      "BBC bilim haberleri RSS akisi", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    R("haber-bbc-spor", "BBC Spor", "spor",
      "BBC spor haberleri RSS akisi", "https://feeds.bbci.co.uk/sport/rss.xml"),
    R("haber-bbc-saglik", "BBC Saglik", "saglik",
      "BBC saglik haberleri RSS akisi", "https://feeds.bbci.co.uk/news/health/rss.xml"),
    R("haber-bbc-sanat", "BBC Sanat", "yasam",
      "BBC eglence ve sanat akisi", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
    R("haber-cnbc-ana", "CNBC Ana Haber", "ekonomi",
      "CNBC ana ekonomi haberleri akisi", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    R("haber-cnbc-opsiyon", "CNBC Opsiyon", "ekonomi",
      "CNBC opsiyon piyasasi haberleri", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    R("haber-cnbc-varlik", "CNBC Varlik", "ekonomi",
      "CNBC varlik sinifi haberleri", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
    R("haber-marketwatch-ana", "MarketWatch Ana Haber", "ekonomi",
      "MarketWatch ana ekonomi haberleri", "https://feeds.marketwatch.com/marketwatch/topstories/"),
    R("haber-marketwatch-pulse", "MarketWatch Market Pulse", "ekonomi",
      "MarketWatch piyasa nabzi haberleri", "https://feeds.marketwatch.com/marketwatch/marketpulse/"),
    R("haber-marketwatch-bulten", "MarketWatch Bulten", "ekonomi",
      "MarketWatch gunluk piyasa bultenleri", "https://feeds.marketwatch.com/marketwatch/bulletins/"),
    R("haber-investing", "Investing.com", "ekonomi",
      "Investing.com ekonomi haberleri akisi", "https://www.investing.com/rss/news.rss"),
    R("haber-cbs-ana", "CBS News", "haber",
      "CBS News ana haber akisi", "https://www.cbsnews.com/latest/rss/main"),
    R("haber-cbs-teknoloji", "CBS News Teknoloji", "teknoloji",
      "CBS News teknoloji haberleri", "https://www.cbsnews.com/latest/rss/technology"),
    R("haber-nbc-dunya", "NBC News Dunya", "haber",
      "NBC News dunya haberleri akisi", "https://feeds.nbcnews.com/nbcnews/public/world"),
    R("haber-nbc-ekonomi", "NBC News Ekonomi", "ekonomi",
      "NBC News ekonomi haberleri akisi", "https://feeds.nbcnews.com/nbcnews/public/business"),
    R("teknoloji-arstechnica", "Ars Technica", "teknoloji",
      "Ars Technica teknoloji haberleri", "https://arstechnica.com/feed/"),
    R("teknoloji-slackhq", "Slack Blog", "teknoloji",
      "Slack blog yazilari RSS akisi", "https://slackhq.com/feed"),
    R("teknoloji-hackernews", "Hacker News", "teknoloji",
      "Hacker News en cok konusulan basliklar", "https://news.ycombinator.com/rss"),
    R("teknoloji-lobsters", "Lobsters", "teknoloji",
      "Lobsters teknoloji tartisma akisi", "https://lobste.rs/rss"),
    R("teknoloji-devto", "Dev.to", "teknoloji",
      "Dev.to yazilim yazilari akisi", "https://dev.to/feed"),
    R("teknoloji-stackoverflow-blog", "Stack Overflow Blog", "teknoloji",
      "Stack Overflow blog yazilari", "https://stackoverflow.blog/feed/"),
    R("teknoloji-github-blog", "GitHub Blog", "teknoloji",
      "GitHub blog duyurulari", "https://github.blog/feed/"),
    R("teknoloji-google-research", "Google Research", "bilim",
      "Google Research blog yazilari", "https://research.google/blog/rss/"),
    R("teknoloji-openai-blog", "OpenAI Blog", "teknoloji",
      "OpenAI blog yazilari RSS akisi", "https://openai.com/blog/rss.xml"),
    R("teknoloji-openai-news", "OpenAI News", "teknoloji",
      "OpenAI duyuru akisi", "https://openai.com/news/rss.xml"),
    R("teknoloji-google-blog", "Google Blog", "teknoloji",
      "Google blog yazilari RSS akisi", "https://blog.google/rss/"),
    R("teknoloji-huggingface", "Hugging Face Blog", "teknoloji",
      "Hugging Face blog yazilari", "https://huggingface.co/blog/feed.xml"),
    R("teknoloji-aws", "AWS Blog", "teknoloji",
      "Amazon Web Services blog akisi", "https://aws.amazon.com/blogs/aws/feed/"),
    R("teknoloji-netflix", "Netflix TechBlog", "teknoloji",
      "Netflix teknoloji blog yazilari", "https://netflixtechblog.com/feed/"),
    R("teknoloji-smashingmagazine", "Smashing Magazine", "teknoloji",
      "Smashing Magazine web tasarim yazilari", "https://www.smashingmagazine.com/feed/"),
    R("teknoloji-css-tricks", "CSS-Tricks", "teknoloji",
      "CSS-Tricks web gelistirme yazilari", "https://css-tricks.com/feed/"),
    R("teknoloji-medium-programming", "Medium Programing", "teknoloji",
      "Medium programing etiketi akisi", "https://medium.com/feed/tag/programming"),
    R("teknoloji-jetbrains", "JetBrains Blog", "teknoloji",
      "JetBrains gelistirici blog yazilari", "https://blog.jetbrains.com/feed/"),
    R("teknoloji-svelte", "Svelte Blog", "teknoloji",
      "Svelte framework blog yazilari", "https://svelte.dev/blog/rss.xml"),
    R("teknoloji-react", "React Blog", "teknoloji",
      "React blog duyurulari", "https://react.dev/rss.xml"),
    R("teknoloji-spotify", "Spotify Engineering", "teknoloji",
      "Spotify muhendislik blog yazilari", "https://engineering.atspotify.com/feed"),
    R("teknoloji-graphql", "GraphQL Blog", "teknoloji",
      "GraphQL blog yazilari", "https://graphql.org/blog/rss.xml"),
    R("teknoloji-portswigger", "PortSwigger Research", "teknoloji",
      "PortSwigger guvenlik arastirma blogu", "https://portswigger.net/research/rss"),
    R("teknoloji-bleepingcomputer", "BleepingComputer", "teknoloji",
      "BleepingComputer siber guvenlik haberleri", "https://www.bleepingcomputer.com/feed/"),
    R("teknoloji-darkreading", "Dark Reading", "teknoloji",
      "Dark Reading siber guvenlik haberleri", "https://www.darkreading.com/rss.xml"),
    R("teknoloji-krebs", "Krebs on Security", "teknoloji",
      "Krebs on Security siber guvenlik yazilari", "https://krebsonsecurity.com/feed/"),
    R("bilim-sciencedaily-bilim", "ScienceDaily Bilim", "bilim",
      "ScienceDaily bilim haberleri akisi", "https://www.sciencedaily.com/rss/top/science.xml"),
    R("bilim-sciencedaily-teknoloji", "ScienceDaily Teknoloji", "bilim",
      "ScienceDaily teknoloji haberleri", "https://www.sciencedaily.com/rss/top/technology.xml"),
    R("bilim-phys-org", "Phys.org", "bilim",
      "Phys.org bilim haberleri RSS akisi", "https://phys.org/rss-feed/"),
    R("bilim-phys-uzay", "Phys.org Uzay", "bilim",
      "Phys.org uzay bilimi haberleri", "https://phys.org/rss-feed/space-news/"),
    R("bilim-phys-teknoloji", "Phys.org Teknoloji", "bilim",
      "Phys.org teknoloji haberleri akisi", "https://phys.org/rss-feed/technology-news/"),
    R("bilim-nature", "Nature", "bilim",
      "Nature dergi basliklari RSS akisi", "https://www.nature.com/nature.rss"),
    R("bilim-newscientist", "New Scientist", "bilim",
      "New Scientist bilim haberleri akisi", "https://www.newscientist.com/feed/home/"),
    R("haber-haber3", "Haber3", "haber",
      "Haber3 gundem haberleri adayi", "https://www.haber3.com/rss"),
    R("haber-medyanews", "MedyaNews", "haber",
      "MedyaNews haberleri adayi", "https://www.medyanews.net/rss"),
    R("haber-aa", "Anadolu Ajansi", "haber",
      "AA haber akisi adayi", "https://www.aa.com.tr/tr/rss/default?cache=1"),
    R("haber-borsagazete", "Borsa Gazete", "ekonomi",
      "Borsa Gazete ekonomi akisi adayi", "https://www.borsagazete.com/rss"),
    R("haber-mynet", "Mynet", "haber",
      "Mynet haber akisi adayi", "https://www.mynet.com/rss"),
    R("haber-ekonomist", "Ekonomist", "ekonomi",
      "Ekonomist ekonomi yazilari adayi", "https://www.ekonomist.com.tr/rss"),
    R("haber-finsburg", "Finsburg", "ekonomi",
      "Finsburg finans haberleri adayi", "https://www.finsburg.com/rss"),
    R("haber-trthaber", "TRT Haber", "haber",
      "TRT Haber haber akisi adayi", "https://www.trthaber.com/rss"),
    R("haber-borsa", "Borsa.com", "ekonomi",
      "Borsa.com piyasa haberleri adayi", "https://www.borsa.com/rss"),
    R("haber-sondakika", "Sondakika", "haber",
      "Sondakika haber akisi adayi", "https://www.sondakika.com/rss"),
    R("bilim-sciam", "Scientific American", "bilim",
      "Scientific American bilim haberleri adayi", "https://rss.sciam.com/Science-and-Technology"),
    R("bilim-scientificamerican", "Scientific American Blog", "bilim",
      "Scientific American blog akisi adayi", "https://www.scientificamerican.com/platform/syndication/rss/"),
    R("bilim-newscientist-teknoloji", "New Scientist Teknoloji", "bilim",
      "New Scientist teknoloji akisi adayi", "https://www.newscientist.com/subject/technology/feed/"),
    R("bilim-phys-dunya", "Phys.org Dunya", "bilim",
      "Phys.org dunya bilim haberleri adayi", "https://phys.org/rss-feed/earth-news/"),
    R("bilim-phys-saglik", "Phys.org Saglik", "saglik",
      "Phys.org saglik haberleri adayi", "https://phys.org/rss-feed/health-news/"),
    R("bilim-sd-saglik", "ScienceDaily Saglik", "saglik",
      "ScienceDaily saglik haberleri adayi", "https://www.sciencedaily.com/rss/top/health_medicine.xml"),
    R("bilim-sd-cevre", "ScienceDaily Cevre", "bilim",
      "ScienceDaily cevre haberleri adayi", "https://www.sciencedaily.com/rss/top/environment.xml"),
    R("bilim-sd-yapay-zeka", "ScienceDaily Yapay Zeka", "bilim",
      "ScienceDaily yapay zeka haberleri adayi", "https://www.sciencedaily.com/rss/top/computers_math/artificial_intelligence.xml"),
    R("teknoloji-webkit", "WebKit Blog", "teknoloji",
      "WebKit blog yazilari adayi", "https://webkit.org/blog/feed/"),
    R("teknoloji-hacks-mozilla", "Hacks Mozilla", "teknoloji",
      "Mozilla Hacks blog yazilari adayi", "https://hacks.mozilla.org/feed/"),
    R("teknoloji-mdn", "MDN Blog", "teknoloji",
      "MDN gelistirici blog yazilari adayi", "https://developer.mozilla.org/en-US/blog/rss.xml"),
    R("teknoloji-godot", "Godot Engine", "teknoloji",
      "Godot Engine blog yazilari adayi", "https://godotengine.org/feed/"),
    R("teknoloji-blender", "Blender", "teknoloji",
      "Blender blog yazilari adayi", "https://www.blender.org/feed/"),
    R("teknoloji-unity", "Unity Blog", "teknoloji",
      "Unity blog yazilari adayi", "https://unity.com/blog/feed/rss"),
    R("teknoloji-phaser", "Phaser Blog", "oyun",
      "Phaser oyun motoru blog yazilari adayi", "https://phaser.io/feed"),
]



# =====================================================================
# 2) DOVIZ, FINANS, EKONOMI
# =====================================================================
EKONOMI = [
    J("doviz-usd-try", "USD/TRY Doviz Kuru", "ekonomi",
      "1 Amerikan Dolarinin Turk Lirasi kuru",
      "https://api.frankfurter.app/latest?from=USD&to=TRY", "USD",
      kontrol="rates.TRY", template="1 USD = {rates.TRY} TL (tarih {date})"),
    J("doviz-eur-try", "EUR/TRY Doviz Kuru", "ekonomi",
      "1 Euro'nun Turk Lirasi kuru",
      "https://api.frankfurter.app/latest?from=EUR&to=TRY", "EUR",
      kontrol="rates.TRY", template="1 EUR = {rates.TRY} TL (tarih {date})"),
    J("doviz-tum-kurlar", "Tum Doviz Kurlari", "ekonomi",
      "Frankfurter uzerinden guncel tum kurlar",
      "https://api.frankfurter.app/latest?base=USD", "USD",
      kontrol="rates.EUR",
      fields=[["EUR", "rates.EUR"], ["GBP", "rates.GBP"], ["JPY", "rates.JPY"],
              ["CHF", "rates.CHF"], ["TRY", "rates.TRY"]]),
    J("doviz-gecmis", "Doviz Gecmisi", "ekonomi",
      "Belirli bir donem icin EUR/TRY kuru serisi",
      "https://api.frankfurter.app/2024-01-01..2024-01-07?from=EUR&to=TRY", "EUR",
      kontrol="rates.2024-01-02.TRY",
      fields=[["02.01.2024", "rates.2024-01-02.TRY"], ["03.01.2024", "rates.2024-01-03.TRY"],
              ["04.01.2024", "rates.2024-01-04.TRY"], ["05.01.2024", "rates.2024-01-05.TRY"]]),
    J("doviz-para-birimleri", "Para Birimleri Listesi", "ekonomi",
      "Frankfurter desteklenen para birimleri listesi",
      "https://api.frankfurter.app/currencies", "TRY",
      kontrol="TRY",
      fields=[["USD", "USD"], ["EUR", "EUR"], ["GBP", "GBP"],
              ["JPY", "JPY"], ["TRY", "TRY"]]),
    J("doviz-erapi-usd", "Doviz Kuru (USD)", "ekonomi",
      "Open er-api uzerinden USD bazli guncel kurlar",
      "https://open.er-api.com/v6/latest/USD", "USD",
      kontrol="rates.TRY", template="1 USD = {rates.TRY} TL"),
    J("doviz-erapi-eur", "Doviz Kuru (EUR)", "ekonomi",
      "Open er-api uzerinden EUR bazli guncel kurlar",
      "https://open.er-api.com/v6/latest/EUR", "EUR",
      kontrol="rates.TRY", template="1 EUR = {rates.TRY} TL"),
    J("doviz-floatrates-usd", "FloatRates USD", "ekonomi",
      "Floatrates guncel USD bazli kurlar",
      "https://www.floatrates.com/daily/usd.json", "USD",
      kontrol="try.rate", template="1 USD = {try.rate} TRY"),
    J("doviz-floatrates-eur", "FloatRates EUR", "ekonomi",
      "Floatrates guncel EUR bazli kurlar",
      "https://www.floatrates.com/daily/eur.json", "EUR",
      kontrol="try.rate", template="1 EUR = {try.rate} TRY"),
    J("kripto-bitcoin-fiyat", "Bitcoin Fiyati", "ekonomi",
      "CoinGecko uzerinden guncel Bitcoin fiyati",
      "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", "bitcoin",
      kontrol="bitcoin.usd", template="BTC = {bitcoin.usd} USD"),
    J("kripto-iki-parca", "Bitcoin ve Ethereum Fiyati", "ekonomi",
      "CoinGecko uzerinden iki kripto para fiyati",
      "https://api.coingecko.com/api/v3/simple/price?ids=ethereum,bitcoin&vs_currencies=usd", "bitcoin",
      kontrol="ethereum.usd",
      fields=[["ETH", "ethereum.usd"], ["BTC", "bitcoin.usd"]]),
    J("kripto-bitcoin-detay", "Bitcoin Detay", "ekonomi",
      "CoinGecko Bitcoin kripto para detay sayisi",
      "https://api.coingecko.com/api/v3/coins/bitcoin", "bitcoin",
      kontrol="market_data.current_price.usd",
      fields=[["Ad", "name"], ["Sembol", "symbol"],
              ["Fiyat (USD)", "market_data.current_price.usd"],
              ["En yuksek 24s", "market_data.high_24h.usd"],
              ["Piyasa cap", "market_data.market_cap.usd"]]),
    J("kripto-global-piyasa", "Kripto Global Piyasa", "ekonomi",
      "CoinGecko toplam kripto piyasa istatistikleri",
      "https://api.coingecko.com/api/v3/global", "global",
      kontrol="data.total_market_cap.usd",
      fields=[["Toplam piyasa cap (USD)", "data.total_market_cap.usd"],
              ["24s hacmi (USD)", "data.total_volume.usd"],
              ["Aktif kripto sayisi", "data.active_cryptocurrencies"]]),
    J("kripto-coinpaprika-btc", "CoinPaprika Bitcoin", "ekonomi",
      "CoinPaprika Bitcoin fiyat ve piyasa verileri",
      "https://api.coinpaprika.com/v1/tickers/btc-bitcoin", "btc-bitcoin",
      kontrol="quotes.USD.price",
      fields=[["Ad", "name"], ["Sembol", "symbol"], ["Rank", "rank"],
              ["Fiyat (USD)", "quotes.USD.price"],
              ["Piyasa cap", "quotes.USD.market_cap"]]),
    J("kripto-coinpaprika-eth", "CoinPaprika Ethereum", "ekonomi",
      "CoinPaprika Ethereum fiyat ve piyasa verileri",
      "https://api.coinpaprika.com/v1/tickers/eth-ethereum", "eth-ethereum",
      kontrol="quotes.USD.price",
      fields=[["Ad", "name"], ["Sembol", "symbol"], ["Rank", "rank"],
              ["Fiyat (USD)", "quotes.USD.price"]]),
    J("kripto-coinpaprika-global", "CoinPaprika Global", "ekonomi",
      "CoinPaprika toplam piyasa istatistikleri",
      "https://api.coinpaprika.com/v1/global", "global",
      kontrol="market_cap_usd",
      fields=[["Piyasa cap (USD)", "market_cap_usd"], ["Hacim 24s", "volume_24h_usd"],
              ["BTC dominance", "bitcoin_dominance_percentage"],
              ["Kripto sayisi", "cryptocurrencies_number"]]),
    J("kripto-coinpaprika-coin", "CoinPaprika Coin Bilgisi", "ekonomi",
      "CoinPaprika kripto para birimi temel bilgileri",
      "https://api.coinpaprika.com/v1/coins/btc-bitcoin", "btc-bitcoin",
      kontrol="name",
      fields=[["Ad", "name"], ["Sembol", "symbol"], ["Rank", "rank"],
              ["Aktif", "is_active"], ["Max arz", "max_supply"]]),
    J("metal-altin", "Altin Fiyati", "ekonomi",
      "Ons altin guncel fiyati (USD)",
      "https://api.gold-api.com/price/XAU", "XAU",
      kontrol="price", template="Ons altin = {price} USD"),
    J("metal-gumus", "Gumus Fiyati", "ekonomi",
      "Ons gumus guncel fiyati (USD)",
      "https://api.gold-api.com/price/XAG", "XAG",
      kontrol="price", template="Ons gumus = {price} USD"),
    J("metal-platin", "Platin Fiyati", "ekonomi",
      "Ons platin guncel fiyati (USD)",
      "https://api.gold-api.com/price/XPT", "XPT",
      kontrol="price", template="Ons platin = {price} USD"),
    J("ekonomi-us-borc", "AB Kamu Borcu", "ekonomi",
      "AB Hazine Borclari Servisi toplam borc verisi",
      "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/mspd_table_1?page%5Bsize%5D=1",
      "borc", kontrol="data.0.total_mil_amt",
      fields=[["Tarih", "data.0.record_date"], ["Toplam (milyon)", "data.0.total_mil_amt"],
              ["Hisse turu", "data.0.security_type_desc"]]),
    J("ekonomi-ecb-doviz", "ECB Euro Kuru", "ekonomi",
      "Avrupa Merkez Bankasi USD/EUR kuru verisi",
      "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=jsondata",
      "USD", kontrol="dataSets.0.series.0:0:0:0:0.observations.0.0",
      fields=[["USD/EUR kuru", "dataSets.0.series.0:0:0:0:0.observations.0.0"],
              ["Hazirlayan", "header.sender.id"],
              ["Gecerlilik", "dataSets.0.validFrom"]]),
    J("ekonomi-fred-gdp", "ABGS GSYH Serisi", "ekonomi",
      "FRED uzerinden ABD GSYH csv serisi",
      "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDP", "GDP", tip="text"),
    J("ekonomi-tcmb-doviz", "TCMB Doviz Kurlari", "ekonomi",
      "TCMB guncel kurlar XML servisi adayi",
      "https://www.tcmb.gov.tr/kurlar/kurlar_tr.xml", "kurlar", tip="text"),
]


# =====================================================================
# 3) DUNYA BANKASI GOSTERGELERI (her biri ayri sistem)
# =====================================================================
WB_GOSTERGELER = [
    ("ny-gdp-mkttp-cd", "GSYH (USD)", "Turkiye gayri safi yurt ici hasila", ""),
    ("ny-gdp-pcap-cd", "Kisi Basi GSYH", "Turkiye kisi basi gayri safi yurt ici hasila", ""),
    ("ny-gdp-mkttp-kd-zg", "GSYH Buyume Orani", "Turkiye yillik GSYH buyume orani", ""),
    ("sp-pop-totl", "Nufus", "Turkiye toplam nufus degeri", ""),
    ("sp-urb-totl-in-zs", "Nufusun Kent Yuzdesi", "Turkiye kentte yasayan nufus orani", ""),
    ("sl-uem-totl-zs", "Isizlik Orani", "Turkiye toplam isizlik orani", ""),
    ("sl-uem-1524-zs", "Genc Isizlik Orani", "Turkiye 15-24 yas isizlik orani", ""),
    ("sm-pop-netm", "Net Gocmenlik", "Turkiye net gocmen sayisi", ""),
    ("it-net-user-zs", "Internet Kullanici Orani", "Turkiye internet kullanicisi orani", ""),
    ("ms-mil-xpnd-gd-zs", "Askeri Harcama", "Askeri harcamalarin GSYH icindeki payi", ""),
    ("cm-mkt-lcap-cd", "Piyasa Kapitalizasyonu", "Turkiye borsa piyasa degeri", ""),
    ("ne-exp-gnfs-zs", "Mal Ihracati", "Mal ihracatinin GSYH icindeki payi", ""),
    ("ne-imp-gnfs-zs", "Mal Ithalati", "Mal ithalatinin GSYH icindeki payi", ""),
    ("fs-ast-prvt-gd-zs", "Dogrudan Yatirim", "Dogrudan yatirimin GSYH icindeki payi", ""),
    ("sp-pop-totl-fe-zs", "Kadin Nufus Orani", "Turkiye toplam nufusta kadin orani", ""),
    ("bx-klt-dinv-wd-gd-zs", "Dogrudan Yatirim (BM)", "Dogrudan yatirimin GSYH icindeki payi (BM)", ""),
    ("fm-lbl-bmny-zg", "Para Arzi Buyumesi", "Merkez bankasi para arzindaki yillik buyume", ""),
    ("sh-dyn-mort", "Olum Orani (Yil)", "Turkiye dogal nedenlerden olum orani", "&mrnev=1"),
    ("sp-dyn-le00-in", "Nufus Degisimi (Yil)", "Turkiye yillik nufus degisimi orani", "&mrnev=1"),
    ("dt-oda-odat-cd", "Resmi Gelisim Yardimi", "Turkiye resmi gelisim yardimi tutari", "&mrnev=1"),
    ("se-xpd-prim-zs", "Egitim Harcamasi", "Egitim harcamasinin GSYH icindeki payi", "&mrnev=1"),
    ("sn-itk-defc-zs", "Beyin Fikri Haklari", "Yerli basina alinan fikri mualiyet haklari", "&mrnev=1"),
    ("it-net-secr-p6", "Guvenlik Internet Trafigi", "Guvenli internet protokolu trafigi", "&mrnev=1"),
    ("sh-xpd-chex-pc-cd", "Saglik Harcamasi (Kisi Basi)", "Kisi basi saglik harcama tutari", "&mrnev=1"),
    ("ny-gdp-pcap-kd-zg", "Kisi Basi GSYH Buyumesi", "Kisi basi GSYH yillik buyume orani", "&mrnev=1"),
    ("ag-lnd-agri-zs", "Tarim Alani Orani", "Tarim alaninin toplam alan icindeki payi", "&mrnev=1"),
    ("sp-pop-dpnd", "Nufus Yogunlugu", "Kilometrekare basina nufus yogunlugu", "&mrnev=1"),
    ("se-ter-enrr", "Ortaogretim Kayit Orani", "Ortaogretim brut kayit orani", "&mrnev=1"),
    ("sh-xpd-chex-gd-zs", "Saglik Harcamasi (GSYH)", "Saglik harcamasinin GSYH icindeki payi", "&mrnev=1"),
    ("nv-ind-totl-zs", "Sanayi Sektoru Payi", "Sanayinin GSYH icindeki payi", "&mrnev=1"),
    ("nv-agr-totl-zs", "Tarim Sektoru Payi", "Tarimin GSYH icindeki payi", "&mrnev=1"),
    ("nv-srv-totl-zs", "Hizmet Sektoru Payi", "Hizmetlerin GSYH icindeki payi", "&mrnev=1"),
    ("fp-cpi-totl-zg", "Tuketici Fiyat Enflasyonu", "Yillik tuketici fiyat endeksi artisi", "&mrnev=1"),
    ("fi-res-totl-cd", "Resmi Rezervler", "Merkez bankasi resmi rezerv tutari", "&mrnev=1"),
    ("gc-totl-gdp-zs", "Vergi Geliri Payi", "Vergi gelirinin GSYH icindeki payi", "&mrnev=1"),
    ("dt-dod-dect-cd", "Dis Borc", "Dis borc stok tutari", "&mrnev=1"),
    ("en-pop-dnst", "Dogal Nufus Artisi", "Dogal nufus artisinin yillik orani", "&mrnev=1"),
    ("sh-sta-mmrt", "Anne Olum Orani", "Anne olum orani (her canli dogum basina)", "&mrnev=1"),
]

DUNYA_BANKI = []
for _kod, _ad, _not, _ek in WB_GOSTERGELER:
    DUNYA_BANKI.append(J(
        "dunya-bankasi-" + _kod, "Dunya Bankasi " + _ad, "ekonomi", _not,
        "https://api.worldbank.org/v2/country/TUR/indicator/%s?format=json%s"
        % (_kod.upper().replace("-", "."), _ek),
        "TUR", kontrol="1.0.value",
        fields=[["Yil", "1.0.date"], ["Deger", "1.0.value"],
                ["Gosterge", "1.0.indicator.value"]]))

DUNYA_BANKI += [
    J("dunya-bankasi-ulke", "Dunya Bankasi Turkiye Bilgisi", "ekonomi",
      "Dunya Bankasi Turkiye ulke kaydi",
      "https://api.worldbank.org/v2/country/TUR?format=json", "TUR",
      kontrol="1.0.name",
      fields=[["Ulke adi", "1.0.name"], ["Kod", "1.0.id"], ["Bolge", "1.0.region.value"],
              ["Para birimi", "1.0.currencyUnit"], ["Baskent", "1.0.capitalCity"]]),
    J("dunya-bankasi-ulkeler", "Dunya Bankasi Ulke Listesi", "ekonomi",
      "Dunya Bankasi ulke listesi ilk kayitlari",
      "https://api.worldbank.org/v2/country?format=json&per_page=5", "ulke",
      kontrol="1.0.name", fields=[["Toplam ulke", "0.total"], ["Ilk ulke", "1.0.name"]]),
    J("dunya-bankasi-gostergeler", "Dunya Bankasi Gosterge Listesi", "ekonomi",
      "Dunya Bankasi gosterge katalogu",
      "https://api.worldbank.org/v2/indicator?format=json&per_page=5", "gosterge",
      kontrol="1.0.name", fields=[["Toplam gosterge", "0.total"], ["Ilk gosterge", "1.0.name"]]),
    J("dunya-bankasi-bolgeler", "Dunya Bankasi Bolge Listesi", "ekonomi",
      "Dunya Bankasi bolge tanimlari",
      "https://api.worldbank.org/v2/region?format=json&per_page=5", "bolge",
      kontrol="1.0.name", fields=[["Toplam bolge", "0.total"], ["Ilk bolge", "1.0.name"]]),
    J("dunya-bankasi-diller", "Dunya Bankasi Dil Listesi", "ekonomi",
      "Dunya Bankasi dil tanimlari",
      "https://api.worldbank.org/v2/language?format=json&per_page=5", "dil",
      kontrol="1.0.name", fields=[["Toplam dil", "0.total"], ["Ilk dil", "1.0.name"]]),
]



# =====================================================================
# 4) HAVA, IKLIM, CEVRE
# =====================================================================
HAVA = [
    J("hava-istanbul-guncel", "Istanbul Anlik Hava", "hava",
      "Istanbul icin anlik sicaklik, nem ve ruzgar",
      "https://api.open-meteo.com/v1/forecast?latitude=41.01&longitude=28.97&current=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m",
      "Istanbul", kontrol="current.temperature_2m",
      fields=[["Sicaklik (C)", "current.temperature_2m"],
              ["Hissedilen (C)", "current.apparent_temperature"],
              ["Nem (%)", "current.relative_humidity_2m"],
              ["Ruzgar (km/s)", "current.wind_speed_10m"]]),
    J("hava-ankara-guncel", "Ankara Anlik Hava", "hava",
      "Ankara icin anlik hava durumu",
      "https://api.open-meteo.com/v1/forecast?latitude=39.92&longitude=32.85&current=temperature_2m,relative_humidity_2m,wind_speed_10m",
      "Ankara", kontrol="current.temperature_2m",
      fields=[["Sicaklik (C)", "current.temperature_2m"],
              ["Nem (%)", "current.relative_humidity_2m"],
              ["Ruzgar (km/s)", "current.wind_speed_10m"]]),
    J("hava-izmir-guncel", "Izmir Anlik Hava", "hava",
      "Izmir icin anlik hava durumu",
      "https://api.open-meteo.com/v1/forecast?latitude=38.46&longitude=27.21&current=temperature_2m,relative_humidity_2m,wind_speed_10m",
      "Izmir", kontrol="current.temperature_2m",
      fields=[["Sicaklik (C)", "current.temperature_2m"],
              ["Nem (%)", "current.relative_humidity_2m"],
              ["Ruzgar (km/s)", "current.wind_speed_10m"]]),
    J("hava-antalya-guncel", "Antalya Anlik Hava", "hava",
      "Antalya icin anlik hava durumu",
      "https://api.open-meteo.com/v1/forecast?latitude=36.89&longitude=30.71&current=temperature_2m,relative_humidity_2m,wind_speed_10m",
      "Antalya", kontrol="current.temperature_2m",
      fields=[["Sicaklik (C)", "current.temperature_2m"],
              ["Nem (%)", "current.relative_humidity_2m"],
              ["Ruzgar (km/s)", "current.wind_speed_10m"]]),
    J("hava-gunluk-tahmin", "Gunluk Hava Tahmini", "hava",
      "Istanbul icin gunluk en yuksek ve en dusuk sicaklik",
      "https://api.open-meteo.com/v1/forecast?latitude=41.01&longitude=28.97&daily=temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=auto",
      "Istanbul", kontrol="daily.temperature_2m_max.0",
      fields=[["En yuksek (C)", "daily.temperature_2m_max.0"],
              ["En dusuk (C)", "daily.temperature_2m_min.0"],
              ["Yagis (mm)", "daily.precipitation_sum.0"]]),
    J("hava-kalite-pm10", "Hava Kalitesi PM10", "hava",
      "Istanbul PM10 ve PM2.5 hava kirliligi olcerleri",
      "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=41.01&longitude=28.97&current=pm10,pm2_5,european_aqi",
      "Istanbul", kontrol="current.pm10",
      fields=[["PM10", "current.pm10"], ["PM2.5", "current.pm2_5"],
              ["Avrupa AQI", "current.european_aqi"]]),
    J("hava-dalga", "Deniz Dalga Durumu", "hava",
      "Marmara denizi dalga yuksekligi ve periyodu",
      "https://marine-api.open-meteo.com/v1/marine?latitude=41&longitude=29&current=wave_height,wave_direction,wave_period",
      "Marmara", kontrol="current.wave_height",
      fields=[["Dalga (m)", "current.wave_height"],
              ["Yon (derece)", "current.wave_direction"],
              ["Periyot (s)", "current.wave_period"]]),
    J("hava-tarihsel", "Tarihsel Hava Verisi", "hava",
      "2024 basi Istanbul gunluk sicaklik arsivi",
      "https://archive-api.open-meteo.com/v1/archive?latitude=41.01&longitude=28.97&start_date=2024-01-01&end_date=2024-01-05&daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min",
      "Istanbul", kontrol="daily.temperature_2m_mean.0",
      fields=[["Ort sicaklik", "daily.temperature_2m_mean.0"],
              ["En yuksek", "daily.temperature_2m_max.0"],
              ["En dusuk", "daily.temperature_2m_min.0"]]),
    J("hava-gun-dogum", "Gun Dogum ve Batim", "hava",
      "Istanbul icin gun dogum, batim ve gun uzunlugu",
      "https://api.sunrise-sunset.org/json?lat=41.01&lng=28.97", "Istanbul",
      kontrol="results.sunrise",
      fields=[["Dogum", "results.sunrise"], ["Batim", "results.sunset"],
              ["Gun uzunlugu", "results.day_length"],
              ["Ogle", "results.solar_noon"]]),
    J("hava-wttr-istanbul", "Istanbul Hava Durumu (wttr)", "hava",
      "wttr.in uzerinden Istanbul detayli hava durumu",
      "https://wttr.in/Istanbul?format=j1", "Istanbul",
      kontrol="current_condition.0.temp_C",
      fields=[["Sicaklik (C)", "current_condition.0.temp_C"],
              ["Hissedilen (C)", "current_condition.0.FeelsLikeC"],
              ["Durum", "current_condition.0.weatherDesc.0.value"],
              ["Nem (%)", "current_condition.0.humidity"],
              ["Yer", "nearest_area.0.areaName.0.value"]]),
    J("hava-wttr-antalya", "Antalya Hava Durumu (wttr)", "hava",
      "wttr.in uzerinden Antalya hava durumu",
      "https://wttr.in/Antalya?format=j1", "Antalya",
      kontrol="current_condition.0.temp_C",
      fields=[["Sicaklik (C)", "current_condition.0.temp_C"],
              ["Durum", "current_condition.0.weatherDesc.0.value"],
              ["Ruzgar (km/s)", "current_condition.0.windspeedKmph"]]),
    J("hava-wttr-kisa", "Hava Durumu Ozeti", "hava",
      "Tek satirlik kisa hava durumu ozeti",
      "https://wttr.in/Istanbul?format=%l:+%c+%t", "Istanbul", tip="text"),
    J("ulasim-meteoroloji-metar", "Meteoroloji METAR", "ulasim",
      "Istanbul Ataturk METAR ucus hava durumu",
      "https://aviationweather.gov/api/data/metar?ids=LTFM&format=json", "LTFM",
      kontrol="0.temp",
      fields=[["ICAO", "0.icaoId"], ["Sicaklik (C)", "0.temp"], ["Ruzgar", "0.wspd"],
              ["Yon", "0.wdir"], ["Zaman", "0.reportTime"]]),
    J("hava-weather-gov-nokta", "Weather.gov Nokta Tahmini", "hava",
      "ABD NOAA nokta bazli hava tahmini",
      "https://api.weather.gov/points/40.7,-74", "40.7,-74",
      kontrol="properties.forecast",
      fields=[["Enlem", "geometry.coordinates.1"],
              ["Boylam", "geometry.coordinates.0"],
              ["Tahmin adresi", "properties.forecast"]]),
    J("hava-weather-gov-olcum", "Weather.gov Olcum", "hava",
      "ABD NOAA istasyon anlik olcum verisi",
      "https://api.weather.gov/stations/KJFK/observations/latest", "KJFK",
      kontrol="properties.temperature.value",
      fields=[["Sicaklik (C)", "properties.temperature.value"],
              ["Durum", "properties.textDescription"],
              ["Ruzgar (km/s)", "properties.windSpeed.value"]]),
    J("hava-weather-gov-uyari", "Weather.gov Uyari", "hava",
      "ABD NOAA aktif hava durumu uyarilari",
      "https://api.weather.gov/alerts/active?area=CA", "CA",
      kontrol="features.0.properties.headline",
      fields=[["Olay", "features.0.properties.event"],
              ["Baslik", "features.0.properties.headline"],
              ["Bolge", "features.0.properties.areaDesc"]]),
]


# =====================================================================
# 5) COGRAFYA, ADRES, IP
# =====================================================================
COGRAFI = [
    J("cografi-adres-arama", "Adres Arama", "cografi",
      "OpenStreetMap uzerinden adres ve koordinat arama",
      "https://nominatim.openstreetmap.org/search?q={q}&format=json", "istanbul",
      kontrol="0.display_name",
      fields=[["Adres", "0.display_name"], ["Enlem", "0.lat"], ["Boylam", "0.lon"],
              ["Tur", "0.type"], ["Kategori", "0.category"]]),
    J("cografi-adres-ters", "Ters Adres Cozumu", "cografi",
      "Koordinattan adres cozumleme",
      "https://nominatim.openstreetmap.org/reverse?lat=41.01&lon=28.97&format=json",
      "41.01,28.97", kontrol="display_name",
      fields=[["Adres", "display_name"], ["Il", "address.state"],
              ["Ilce", "address.county"], ["Semt", "address.suburb"]]),
    J("cografi-sehir-arama", "Sehir Arama", "cografi",
      "Sehir merkezi koordinat arama",
      "https://nominatim.openstreetmap.org/search?city=Istanbul&country=Turkey&format=json",
      "Istanbul", kontrol="0.display_name",
      fields=[["Adres", "0.display_name"], ["Enlem", "0.lat"], ["Boylam", "0.lon"]]),
    J("cografi-bigdata-adres", "BigDataCloud Adres", "cografi",
      "BigDataCloud ters cografi kodlama servisi",
      "https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=41.01&longitude=28.97&localityLanguage=tr",
      "41.01,28.97", kontrol="countryName",
      fields=[["Ulke", "countryName"], ["Sehir", "city"], ["Ilce", "locality"],
              ["Saat dilimi", "timeZone"]]),
    J("cografi-geocoding", "Open-Meteo Geocoding", "cografi",
      "Open-Meteo sehir ve koordinat arama",
      "https://geocoding-api.open-meteo.com/v1/search?name={q}&count=5&language=tr",
      "Istanbul", kontrol="results.0.name",
      fields=[["Ad", "results.0.name"], ["Enlem", "results.0.latitude"],
              ["Boylam", "results.0.longitude"], ["Ulke", "results.0.country"]]),
    J("ulasim-ip-adresim", "Kendi IP Adresim", "ulasim",
      "Baglantinin ozel IP adresini verir",
      "https://api.ipify.org?format=json", "ip", kontrol="ip",
      template="IP adresiniz: {ip}"),
    J("ulasim-ip-bilgi", "IP Konum Bilgisi", "ulasim",
      "Verilen IP adresinin ulke ve ISP bilgisi",
      "https://api.iplocation.net/?ip=8.8.8.8", "8.8.8.8", kontrol="country_name",
      fields=[["IP", "ip"], ["Ulke", "country_name"], ["ISP", "isp"],
              ["Enlem", "latitude"], ["Boylam", "longitude"]]),
    J("ulasim-httpbin-ip", "HTTP Bin IP", "ulasim",
      "Httpbin uzerinden gorulen IP adresi",
      "https://httpbin.org/ip", "ip", kontrol="origin",
      template="Gorulen IP: {origin}"),
]


# =====================================================================
# 6) WIKIPEDIA VE ILGILI WIKILER (her dil ayri sistem)
# =====================================================================
WIKI_DILLER = [
    ("en", "Ingilizce"), ("de", "Almanca"), ("fr", "Fransizca"),
    ("es", "Ispanyolca"), ("it", "Italyanca"), ("ar", "Arapca"),
    ("ru", "Rusca"), ("ja", "Japoncuca"), ("zh", "Cince"),
    ("pt", "Portekizce"), ("nl", "Felemenkce"), ("pl", "Lehce"),
    ("ko", "Korece"), ("fa", "Farsca"), ("el", "Yunanca"),
    ("hu", "Macarca"), ("uk", "Ukraynaca"), ("sv", "Isvece"),
    ("cs", "Cekce"), ("ro", "Rumence"), ("fi", "Fincede"),
    ("da", "Danimarkaca"), ("nb", "Norvecece"), ("id", "Endonezce"),
    ("vi", "Vietnamca"), ("ms", "Malezce"), ("he", "Ibrece"),
    ("hi", "Hintce"), ("bn", "Bengalce"), ("ca", "Katalanca"),
    ("sk", "Slovakce"), ("sl", "Slovence"), ("hr", "Hirvatica"),
    ("th", "Tayca"), ("et", "Estonca"), ("lt", "Litvanyaca"),
    ("lv", "Latvce"), ("ga", "Irisce"), ("gl", "Galce"),
    ("eo", "Esperanto"), ("eu", "Baskca"), ("sq", "Arnavutca"),
    ("bg", "Bulgarca"), ("bs", "Bosnakca"), ("is", "Izlandaca"),
    ("mt", "Malta"), ("cy", "Keltce"), ("la", "Latince"),
]

WIKI = []
for _dil, _dilad in WIKI_DILLER:
    WIKI.append(J(
        "wikipedia-" + _dil, "Wikipedia " + _dilad, "bilgi",
        _dilad + " Wikipedia madde arama",
        "https://%s.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json"
        % _dil, "istanbul", kontrol="query.search.0.title",
        fields=[["Baslik", "query.search.0.title"],
                ["Ozet", "query.search.0.snippet"],
                ["Toplam sonuc", "query.searchinfo.totalhits"]]))

WIKI += [
    J("wikipedia-tr", "Wikipedia Turkce", "bilgi",
      "Turkce Wikipedia madde arama",
      "https://tr.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "istanbul", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"],
              ["Ozet", "query.search.0.snippet"],
              ["Toplam sonuc", "query.searchinfo.totalhits"]]),
    J("wikipedia-ozet-api", "Wikipedia Core Arama", "bilgi",
      "Wikimedia Core API ile madde arama",
      "https://api.wikimedia.org/core/v1/wikipedia/en/search/page?q={q}&limit=3",
      "istanbul", kontrol="pages.0.title",
      fields=[["Baslik", "pages.0.title"], ["Aciklama", "pages.0.description"],
              ["Ozet", "pages.0.excerpt"]]),
    J("bilgi-wikidata", "Wikidata Arama", "bilgi",
      "Wikidata varlik ve kavram arama",
      "https://www.wikidata.org/w/api.php?action=wbsearchentities&search={q}&language=tr&format=json",
      "istanbul", kontrol="search.0.label",
      fields=[["Etiket", "search.0.label"], ["Aciklama", "search.0.description"],
              ["Kimlik", "search.0.id"]]),
    J("bilgi-wikimedia-commons", "Wikimedia Commons", "bilgi",
      "Wikimedia Commons gorsel arama",
      "https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "istanbul", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("egitim-wikisource", "Wikisource", "egitim",
      "Wikisource metin ve eser arama",
      "https://tr.wikisource.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "osmanli", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("haber-wikinews", "Wikinews", "haber",
      "Wikinews haber arama",
      "https://tr.wikinews.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "turkiye", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("bilgi-wikiquote", "Wikiquote", "bilgi",
      "Wikiquote alinti ve soz arama",
      "https://tr.wikiquote.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "ataturk", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("egitim-wikivoyage", "Wikivoyage", "egitim",
      "Wikivoyage sehir ve gezi rehberi arama",
      "https://tr.wikivoyage.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "istanbul", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("egitim-wikibooks", "Wikibooks", "egitim",
      "Wikibooks ders kitabi arama",
      "https://tr.wikibooks.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "python", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
    J("egitim-wiktionary", "Wiktionary", "egitim",
      "Wiktionary sozluk arama",
      "https://tr.wiktionary.org/w/api.php?action=query&list=search&srsearch={q}&format=json",
      "ev", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"], ["Ozet", "query.search.0.snippet"]]),
]



# =====================================================================
# 7) KOD, PAKET YONETIMI, YIGIN TASI
# =====================================================================
KOD = [
    J("kod-github-arama", "GitHub Repo Arama", "kod",
      "GitHub uzerinde depo arama",
      "https://api.github.com/search/repositories?q={q}", "jarvis",
      kontrol="items.0.full_name",
      fields=[["Toplam sonuc", "total_count"], ["Ilk depo", "items.0.full_name"],
              ["Aciklama", "items.0.description"],
              ["Yildiz", "items.0.stargazers_count"]]),
    J("kod-github-kullanici", "GitHub Kullanici", "kod",
      "GitHub kullanici profili bilgileri",
      "https://api.github.com/users/{q}", "torvalds", kontrol="login",
      fields=[["Login", "login"], ["Ad", "name"], ["Konum", "location"],
              ["Hesap", "html_url"], ["Acik repo", "public_repos"]]),
    J("kod-github-kullanici-repo", "GitHub Kullanici Repolari", "kod",
      "GitHub kullanici deposu listesi",
      "https://api.github.com/users/{q}/repos", "torvalds", kontrol="0.name",
      fields=[["Ilk repo", "0.name"], ["Yildiz", "0.stargazers_count"],
              ["Dil", "0.language"]]),
    J("kod-github-issue", "GitHub Issue Arama", "kod",
      "GitHub uzerinde issue arama",
      "https://api.github.com/search/issues?q={q}", "jarvis",
      kontrol="items.0.title",
      fields=[["Toplam sonuc", "total_count"], ["Baslik", "items.0.title"],
              ["Durum", "items.0.state"], ["Yorum", "items.0.comments"]]),
    J("kod-github-kullanici-arama", "GitHub Kullanici Arama", "kod",
      "GitHub kullanici ve organizyon arama",
      "https://api.github.com/search/users?q={q}", "torvalds",
      kontrol="items.0.login",
      fields=[["Toplam", "total_count"], ["Kullanici", "items.0.login"]]),
    J("kod-github-olaylar", "GitHub Olaylari", "kod",
      "GitHub son gerceklesen olay akisi",
      "https://api.github.com/events", "olay", kontrol="0.type",
      fields=[["Tip", "0.type"], ["Aktor", "0.actor.login"],
              ["Repo", "0.repo.name"], ["Tarih", "0.created_at"]]),
    J("kod-github-gist", "GitHub Gistleri", "kod",
      "GitHub herkese acik gist listesi",
      "https://api.github.com/gists/public", "gist", kontrol="0.id",
      fields=[["Kimlik", "0.id"], ["Aciklama", "0.description"],
              ["Adres", "0.html_url"]]),
    J("kod-gitlab-arama", "GitLab Proje Arama", "kod",
      "GitLab uzerinde acik proje arama",
      "https://gitlab.com/api/v4/projects?search={q}", "jarvis",
      kontrol="0.path_with_namespace",
      fields=[["Ad", "0.name"], ["Yol", "0.path_with_namespace"],
              ["Aciklama", "0.description"], ["Yildiz", "0.star_count"]]),
    J("kod-npm-arama", "npm Paket Arama", "kod",
      "npm kayit defterinde paket arama",
      "https://registry.npmjs.org/-/v1/search?text={q}", "react",
      kontrol="objects.0.package.name",
      fields=[["Toplam", "total"], ["Paket", "objects.0.package.name"],
              ["Aciklama", "objects.0.package.description"],
              ["Surum", "objects.0.package.version"]]),
    J("kod-npm-paket", "npm Paket Bilgisi", "kod",
      "npm kayit defterinde tek paket bilgisi",
      "https://registry.npmjs.org/{q}", "react", kontrol="name",
      fields=[["Ad", "name"], ["En son surum", "dist-tags.latest"],
              ["Aciklama", "description"]]),
    J("kod-pypi-paket", "PyPI Paket Bilgisi", "kod",
      "PyPI uzerinde Python paketi bilgisi",
      "https://pypi.org/pypi/{q}/json", "requests", kontrol="info.name",
      fields=[["Ad", "info.name"], ["Surum", "info.version"],
              ["Ozet", "info.summary"], ["Ana sayfa", "info.home_page"]]),
    J("kod-crates-paket", "Crates.io Paket Bilgisi", "kod",
      "Crates.io Rust paketi bilgisi",
      "https://crates.io/api/v1/crates/{q}", "serde", kontrol="crate.name",
      fields=[["Ad", "crate.name"], ["En surum", "crate.max_version"],
              ["Indirme", "crate.downloads"], ["Aciklama", "crate.description"]]),
    J("kod-crates-arama", "Crates.io Arama", "kod",
      "Crates.io uzerinde paket arama",
      "https://crates.io/api/v1/crates?q={q}", "serde", kontrol="crates.0.name",
      fields=[["Ilk paket", "crates.0.name"], ["Indirme", "crates.0.downloads"]]),
    J("kod-stackexchange-etiket", "Stack Exchange Etiket", "kod",
      "Stack Overflow etiket arama",
      "https://api.stackexchange.com/2.3/tags?site=stackoverflow&inname={q}", "python",
      kontrol="items.0.name",
      fields=[["Etiket", "items.0.name"], ["Soru sayisi", "items.0.count"]]),
    J("kod-stackexchange-siteler", "Stack Exchange Siteleri", "kod",
      "Stack Exchange platform listesi",
      "https://api.stackexchange.com/2.3/sites", "site", kontrol="items.0.name",
      fields=[["Site", "items.0.name"], ["Kimlik", "items.0.api_site_id"]]),
    J("kod-stackexchange-kullanicilar", "Stack Exchange Kullanicilari", "kod",
      "Stack Overflow kullanici arama",
      "https://api.stackexchange.com/2.3/users?site=stackoverflow&inname={q}", "python",
      kontrol="items.0.display_name",
      fields=[["Kullanici", "items.0.display_name"],
              ["Reputasyon", "items.0.reputation"],
              ["Bronz", "items.0.bronze"]]),
    J("kod-stackexchange-sorular", "Stack Exchange Sorulari", "kod",
      "Stack Overflow soru arama",
      "https://api.stackexchange.com/2.3/questions?site=stackoverflow&order=desc&sort=votes&q={q}",
      "python", kontrol="items.0.title",
      fields=[["Baslik", "items.0.title"], ["Oylar", "items.0.score"],
              ["Cevap", "items.0.answer_count"], ["Etiket", "items.0.tags.0"]]),
    J("kod-stackexchange-cevaplar", "Stack Exchange Cevaplari", "kod",
      "Stack Overflow cevap arama",
      "https://api.stackexchange.com/2.3/answers?site=stackoverflow&order=desc&sort=votes&q={q}",
      "python", kontrol="items.0.body",
      fields=[["Cevap", "items.0.body"], ["Oylar", "items.0.score"],
              ["Kabul edildi", "items.0.is_accepted"]]),
    J("bilgi-datamuse-sonuc", "Datamuse Kelime", "bilgi",
      "Datamuse kelime ve kavram onerisi",
      "https://api.datamuse.com/words?sp={q}", "jarvis", kontrol="0.word",
      fields=[["Kelime", "0.word"], ["Skor", "0.score"]]),
    J("bilgi-datamuse-kafiye", "Datamuse Kafiye", "bilgi",
      "Datamuse kafiye bulma",
      "https://api.datamuse.com/words?rel_rhy={q}", "car", kontrol="0.word",
      fields=[["Kelime", "0.word"], ["Skor", "0.score"]]),
    J("bilgi-datamuse-esanl", "Datamuse Esanl", "bilgi",
      "Datamuse es anlamli kelime onerisi",
      "https://api.datamuse.com/words?ml={q}", "phone", kontrol="0.word",
      fields=[["Kelime", "0.word"], ["Skor", "0.score"]]),
    J("egitim-sozluk-api", "Sozluk API", "egitim",
      "Ingilizce sozluk tanimi ve telaffuzu",
      "https://api.dictionaryapi.dev/api/v2/entries/en/{q}", "hello", kontrol="0.word",
      fields=[["Kelime", "0.word"],
              ["Anlam", "0.meanings.0.definitions.0.definition"],
              ["Fonetik", "0.phonetics.0.text"]]),
]


# =====================================================================
# 8) BILIM, UZAY, SAGLIK
# =====================================================================
BILIM = [
    J("bilim-crossref-makale", "Crossref Makale Arama", "bilim",
      "Crossref uzerinden bilimsel makale arama",
      "https://api.crossref.org/works?query={q}&rows=3", "physics",
      kontrol="message.total-results",
      fields=[["Toplam sonuc", "message.total-results"],
              ["Yazar", "message.items.0.author.0.family"],
              ["Yil", "message.items.0.issued.date-parts.0.0"],
              ["Tur", "message.items.0.type"]]),
    J("bilim-crossref-dergiler", "Crossref Dergi Listesi", "bilim",
      "Crossref dergi kayitlari",
      "https://api.crossref.org/journals?query={q}&rows=3", "nature",
      kontrol="message.total-results",
      fields=[["Toplam", "message.total-results"], ["Dergi", "message.items.0.title"],
              ["ISSN", "message.items.0.ISSN"]]),
    J("bilim-openalex-makaleler", "OpenAlex Makale Arama", "bilim",
      "OpenAlex uzerinden bilimsel makale arama",
      "https://api.openalex.org/works?search={q}", "physics",
      kontrol="results.0.title",
      fields=[["Toplam", "meta.count"], ["Baslik", "results.0.title"],
              ["Yil", "results.0.publication_year"],
              ["Kaynak", "results.0.primary_location.source.display_name"]]),
    J("bilim-openalex-yazarlar", "OpenAlex Yazar Arama", "bilim",
      "OpenAlex uzerinden bilim insan arama",
      "https://api.openalex.org/authors?search={q}", "einstein",
      kontrol="results.0.display_name",
      fields=[["Toplam", "meta.count"], ["Ad", "results.0.display_name"],
              ["Calisma sayisi", "results.0.works_count"],
              ["Ulke", "results.0.country_code"]]),
    J("saglik-europepmc", "Europe PMC Arama", "saglik",
      "Europe PMC bilimsel makale ve biyomedikal arama",
      "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&format=json",
      "malaria", kontrol="hitCount",
      fields=[["Toplam", "hitCount"], ["Baslik", "resultList.result.0.title"],
              ["Yil", "resultList.result.0.pubYear"]]),
    J("egitim-openlibrary", "Open Library Kitap Arama", "egitim",
      "Open Library kitap katalogu arama",
      "https://openlibrary.org/search.json?q={q}", "harry", kontrol="numFound",
      fields=[["Toplam", "numFound"], ["Baslik", "docs.0.title"],
              ["Yazar", "docs.0.author_name.0"], ["Yil", "docs.0.first_publish_year"]]),
    J("egitim-gutendex", "Gutenberg Kitap Arama", "egitim",
      "Project Gutenberg ucretsiz kitap arama",
      "https://gutendex.com/books/?search={q}", "adventure", kontrol="count",
      fields=[["Toplam", "count"], ["Kitap", "results.0.title"],
              ["Yazar", "results.0.authors.0.name"],
              ["Dil", "results.0.languages.0"]]),
    J("egitim-archive-org", "Internet Archive Arama", "egitim",
      "Internet Archive koleksiyonlarinda arama",
      "https://archive.org/advancedsearch.php?q={q}&fl%5B%5D=identifier&rows=3&output=json",
      "python", kontrol="response.numFound",
      fields=[["Toplam", "response.numFound"], ["Kimlik", "response.docs.0.identifier"]]),
    J("bilim-gbif-arama", "GBIF Tur Arama", "bilim",
      "GBIF biyolojik tur kayitlari arama",
      "https://api.gbif.org/v1/species/search?q={q}", "felis", kontrol="count",
      fields=[["Toplam", "count"], ["Bilimsel ad", "results.0.scientificName"],
              ["Sira", "results.0.rank"]]),
    J("bilim-gbif-eslesme", "GBIF Tur Eslestirme", "bilim",
      "GBIF ile bilimsel ad eslestirme",
      "https://api.gbif.org/v1/species/match?name={q}", "Panthera tigris",
      kontrol="scientificName",
      fields=[["Bilimsel ad", "scientificName"], ["Kanonik ad", "canonicalName"],
              ["Durum", "status"], ["Guven", "confidence"]]),
    J("bilim-gbif-kayit", "GBIF Gozlem Kayitlari", "bilim",
      "GBIF gozlem kayitlari arama",
      "https://api.gbif.org/v1/occurrence/search?scientific_name={q}&limit=3",
      "Panthera tigris", kontrol="count",
      fields=[["Toplam", "count"], ["Tur", "results.0.scientificName"],
              ["Tarih", "results.0.eventDate"]]),
    J("bilim-gbif-veriseti", "GBIF Veri Seti Arama", "bilim",
      "GBIF veri seti katalogu",
      "https://api.gbif.org/v1/dataset/search?q={q}", "bird", kontrol="count",
      fields=[["Toplam", "count"], ["Veri seti", "results.0.title"]]),
    J("bilim-inaturalist-tur", "iNaturalist Tur Arama", "bilim",
      "iNaturalist turler arama",
      "https://api.inaturalist.org/v1/taxa?q={q}", "felis", kontrol="total_results",
      fields=[["Toplam", "total_results"], ["Ad", "results.0.name"],
              ["Alem", "results.0.kingdom"], ["Sira", "results.0.rank"]]),
    J("bilim-inaturalist-gozlem", "iNaturalist Gozlemleri", "bilim",
      "iNaturalist gozlem kayitlari",
      "https://api.inaturalist.org/v1/observations?taxon_id=40151&per_page=3", "40151",
      kontrol="total_results",
      fields=[["Toplam", "total_results"], ["Tur", "results.0.taxon.name"],
              ["Tarih", "results.0.observed_on"]]),
    J("bilim-pubchem-agirlik", "PubChem Molekul Agirligi", "bilim",
      "PubChem uzerinden molekul mol agirligi",
      "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{q}/property/MolecularWeight/JSON",
      "water", kontrol="PropertyTable.Properties.0.MolecularWeight",
      fields=[["Agirlik", "PropertyTable.Properties.0.MolecularWeight"],
              ["CID", "PropertyTable.Properties.0.CID"]]),
    J("bilim-pubchem-formul", "PubChem Molekul Formulu", "bilim",
      "PubChem uzerinden molekul formulu",
      "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{q}/property/MolecularFormula/JSON",
      "aspirin", kontrol="PropertyTable.Properties.0.MolecularFormula",
      fields=[["Formul", "PropertyTable.Properties.0.MolecularFormula"]]),
    J("bilim-nasa-gorseller", "NASA Gorsel Arama", "bilim",
      "NASA gorsel ve video arama",
      "https://images-api.nasa.gov/search?q={q}&media_type=image", "earth",
      kontrol="collection.metadata.total_hits",
      fields=[["Toplam", "collection.metadata.total_hits"],
              ["Ilk oge", "collection.items.0"]]),
    J("bilim-nasa-video", "NASA Video Arama", "bilim",
      "NASA video kutuphanesi arama",
      "https://images-api.nasa.gov/search?q={q}&media_type=video", "mars",
      kontrol="collection.metadata.total_hits",
      fields=[["Toplam", "collection.metadata.total_hits"],
              ["Ilk oge", "collection.items.0"]]),
    J("bilim-deprem", "Deprem Kayitlari", "bilim",
      "USGS son deprem kayitlari",
      "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&limit=3",
      "deprem", kontrol="features.0.properties.place",
      fields=[["Deprem sayisi", "metadata.count"],
              ["Yer", "features.0.properties.place"],
              ["Buyukluk", "features.0.properties.mag"],
              ["Zaman", "features.0.properties.time"]]),
    J("bilim-deprem-sayisi", "Deprem Sayisi", "bilim",
      "USGS son 24 saat deprem sayaci",
      "https://earthquake.usgs.gov/fdsnws/event/1/count?format=geojson", "deprem",
      kontrol="count", template="Son 24 saatte {count} deprem kaydi"),
    J("saglik-fda-gida", "FDA Gida Geri Cekme", "saglik",
      "openFDA gida geri cekme kayitlari",
      "https://api.fda.gov/food/enforcement.json?limit=1", "gida",
      kontrol="results.0.product_description",
      fields=[["Urun", "results.0.product_description"],
              ["Firma", "results.0.recalling_firm"],
              ["Sebep", "results.0.reason_for_recall"],
              ["Tarih", "results.0.recall_initiation_date"]]),
    J("saglik-fda-ilac", "FDA Ilac Etiketi", "saglik",
      "openFDA ilac etiketi bilgileri",
      "https://api.fda.gov/drug/label.json?limit=1", "ilac",
      kontrol="results.0.effective_time",
      fields=[["Marka", "results.0.openfda.brand_name.0"],
              ["Etken madde", "results.0.openfda.generic_name.0"],
              ["Uretici", "results.0.openfda.manufacturer_name.0"],
              ["Yururluk", "results.0.effective_time"]]),
    J("saglik-fda-cihaz", "FDA Cihaz Geri Cekme", "saglik",
      "openFDA cihaz geri cekme kayitlari",
      "https://api.fda.gov/device/recall.json?limit=1", "cihaz",
      kontrol="results.0.recall_initiation_date",
      fields=[["Cihaz", "results.0.device.0.device_name.0"],
              ["Sebep", "results.0.reason_for_recall"],
              ["Tarih", "results.0.recall_initiation_date"]]),
    J("saglik-fda-drugrs", "FDA Ilac Onaylari", "saglik",
      "openFDA DrugsFDA uygulama kayitlari",
      "https://api.fda.gov/drug/drugsfda.json?limit=1", "ilac",
      kontrol="results.0.application_number",
      fields=[["Uygulama no", "results.0.application_number"],
              ["Urun", "results.0.products.0.brand_name"],
              ["Aktif madde", "results.0.products.0.active_ingredients.0.name"]]),
    J("saglik-klinik-calisma", "Klinik Calisma Arama", "saglik",
      "ClinicalTrials.gov klinik calisma arama",
      "https://clinicaltrials.gov/api/v2/studies?query.term={q}&pageSize=1", "diabetes",
      kontrol="studies.0.protocolSection.identificationModule.nctId",
      fields=[["NCT", "studies.0.protocolSection.identificationModule.nctId"],
              ["Baslik", "studies.0.protocolSection.identificationModule.briefTitle"],
              ["Durum", "studies.0.protocolSection.statusModule.overallStatus"]]),
    J("saglik-klinik-durum", "Aktif Klinik Calismalar", "saglik",
      "Recruiting durumundaki klinik calismalar",
      "https://clinicaltrials.gov/api/v2/studies?filter.overallStatus=RECRUITING&pageSize=1",
      "calisma", kontrol="studies.0.protocolSection.identificationModule.nctId",
      fields=[["NCT", "studies.0.protocolSection.identificationModule.nctId"],
              ["Baslik", "studies.0.protocolSection.identificationModule.briefTitle"],
              ["Durum", "studies.0.protocolSection.statusModule.overallStatus"]]),
    J("saglik-cdc-nedenler", "CDC Olum Nedenleri", "saglik",
      "CDC data.gov olum nedeni kayitlari",
      "https://data.cdc.gov/resource/bi63-dtpu.json?$limit=2", "olum",
      kontrol="0.cause_name",
      fields=[["Yil", "0.year"], ["Neden", "0.cause_name"], ["Olum", "0.deaths"]]),
    J("saglik-cdc-covid", "CDC COVID Dagitim Verisi", "saglik",
      "CDC data.gov COVID-19 asi dagitim kayitlari",
      "https://data.cdc.gov/resource/unsk-b7fc.json?$limit=2", "covid",
      kontrol="0.location",
      fields=[["Tarih", "0.date"], ["Yer", "0.location"],
              ["Dagitim", "0.distributed"], ["Janssen", "0.distributed_janssen"]]),
]



# =====================================================================
# 9) MUZIK, OYUN, EGLENCE, YASAM
# =====================================================================
YASAM = [
    J("muzik-deezer-arama", "Deezer Sarki Arama", "muzik",
      "Deezer uzerinden sarki arama",
      "https://api.deezer.com/search?q={q}", "ney", kontrol="data.0.title",
      fields=[["Parca", "data.0.title"], ["Sanatci", "data.0.artist.name"],
              ["Sure (sn)", "data.0.duration"], ["Album", "data.0.album.title"]]),
    J("muzik-deezer-liste", "Deezer Populer Liste", "muzik",
      "Deezer Turkiye populer parca listesi",
      "https://api.deezer.com/chart/0/tracks", "liste", kontrol="data.0.title",
      fields=[["Parca", "data.0.title"], ["Sira", "data.0.rank"],
              ["Sanatci", "data.0.artist.name"]]),
    J("muzik-deezer-sanatci", "Deezer Sanatci", "muzik",
      "Deezer sanatci profil bilgileri",
      "https://api.deezer.com/artist/27", "sanatci", kontrol="name",
      fields=[["Ad", "name"], ["Tur", "type"], ["Album sayisi", "nb_album"]]),
    J("muzik-deezer-turler", "Deezer Muzik Turleri", "muzik",
      "Deezer muzik turleri listesi",
      "https://api.deezer.com/genre", "tur", kontrol="data.0.name",
      fields=[["Tur", "data.0.name"], ["Kimlik", "data.0.id"]]),
    J("muzik-itunes-arama", "iTunes Muzik Arama", "muzik",
      "iTunes Store uzerinden muzik arama",
      "https://itunes.apple.com/search?term={q}&media=music", "muzik",
      kontrol="results.0.trackName",
      fields=[["Parca", "results.0.trackName"], ["Sanatci", "results.0.artistName"],
              ["Album", "results.0.collectionName"], ["Tur", "results.0.primaryGenreName"]]),
    J("muzik-itunes-podcast", "iTunes Podcast Arama", "muzik",
      "iTunes Store uzerinden podcast arama",
      "https://itunes.apple.com/search?term={q}&media=podcast", "jarvis",
      kontrol="results.0.collectionName",
      fields=[["Podcast", "results.0.collectionName"], ["Yazar", "results.0.artistName"]]),
    J("muzik-itunes-lookup", "iTunes Podcast Detay", "muzik",
      "iTunes Store tek podcast kaydi",
      "https://itunes.apple.com/lookup?id=1440833098", "podcast",
      kontrol="results.0.collectionName",
      fields=[["Ad", "results.0.collectionName"],
              ["Tur", "results.0.primaryGenreName"]]),
    J("oyun-tvmaze-diziler", "TVmaze Diziler", "oyun",
      "TVmaze dizi listesi",
      "https://api.tvmaze.com/shows?page=1", "dizi", kontrol="0.name",
      fields=[["Ad", "0.name"], ["Tur", "0.type"], ["Durum", "0.status"],
              ["Yil", "0.premiered"]]),
    J("oyun-tvmaze-dizi-detay", "TVmaze Dizi Detayi", "oyun",
      "TVmaze tek dizi kaydi",
      "https://api.tvmaze.com/shows/1", "dizi", kontrol="name",
      fields=[["Ad", "name"], ["Tur", "type"], ["Durum", "status"],
              ["Ozet", "summary"]]),
    J("oyun-tvmaze-arama", "TVmaze Dizi Arama", "oyun",
      "TVmaze uzerinde dizi arama",
      "https://api.tvmaze.com/search/shows?q={q}", "friends",
      kontrol="0.show.name",
      fields=[["Dizi", "0.show.name"], ["Skor", "0.score"],
              ["Tur", "0.show.type"], ["Durum", "0.show.status"]]),
    J("oyun-tvmaze-oyuncu", "TVmaze Oyuncu Arama", "oyun",
      "TVmaze uzerinde oyuncu arama",
      "https://api.tvmaze.com/search/people?q={q}", "smith",
      kontrol="0.person.name",
      fields=[["Oyuncu", "0.person.name"], ["Skor", "0.score"]]),
    J("oyun-trivia-soru", "Trivia Sorusu", "oyun",
      "Open Trivia DB uzerinden soru ve cevap",
      "https://opentdb.com/api.php?amount=5", "soru", kontrol="results.0.question",
      fields=[["Soru", "results.0.question"], ["Zorluk", "results.0.difficulty"],
              ["Kategori", "results.0.category"],
              ["Dogru cevap", "results.0.correct_answer"]]),
    J("oyun-pokemon", "Pokemon Bilgisi", "oyun",
      "PokeAPI uzerinden pokemon bilgisi",
      "https://pokeapi.co/api/v2/pokemon/25", "pikachu", kontrol="name",
      fields=[["Ad", "name"], ["Tip", "types.0.type.name"],
              ["Boy", "height"], ["Agirlik", "weight"]]),
    J("oyun-pokemon-liste", "Pokemon Listesi", "oyun",
      "PokeAPI uzerinden pokemon listesi",
      "https://pokeapi.co/api/v2/pokemon?limit=5", "pokemon",
      kontrol="results.0.name",
      fields=[["Toplam", "count"], ["Ilk pokemon", "results.0.name"]]),
    J("yasam-yemek-tarifi", "Yemek Tarifi", "yasam",
      "TheMealDB uzerinden yemek tarifi arama",
      "https://www.themealdb.com/api/json/v1/1/search.php?s={q}", "arrabiata",
      kontrol="meals.0.strMeal",
      fields=[["Yemek", "meals.0.strMeal"], ["Kategori", "meals.0.strCategory"],
              ["Ulke", "meals.0.strArea"], ["Tarif", "meals.0.strInstructions"]]),
    J("yasam-rastgele-yemek", "Rastgele Yemek Tarifi", "yasam",
      "TheMealDB uzerinden rastgele yemek tarifi",
      "https://www.themealdb.com/api/json/v1/1/random.php", "tarif",
      kontrol="meals.0.strMeal",
      fields=[["Yemek", "meals.0.strMeal"], ["Kategori", "meals.0.strCategory"],
              ["Ulke", "meals.0.strArea"]]),
    J("yasam-kedibilgisi", "Kedi Bilgisi", "yasam",
      "Catfact uzerinden eglendirici kedi bilgileri",
      "https://catfact.ninja/fact", "kedi", kontrol="fact",
      template="Bilgi: {fact}"),
    J("yasam-kopek-resmi", "Kopek Resmi", "yasam",
      "Dog CEO uzerinden rastgele kopek resmi",
      "https://dog.ceo/api/breeds/image/random", "kopek", kontrol="message",
      fields=[["Resim adresi", "message"], ["Durum", "status"]]),
    J("yasam-tavsiye", "Gunun Tavsiyesi", "yasam",
      "Advice Slip uzerinden gunluk tavsiye",
      "https://api.adviceslip.com/advice", "tavsiye", kontrol="slip.advice",
      template="Tavsiye: {slip.advice}"),
    J("yasam-tavsiye-arama", "Tavsiye Arama", "yasam",
      "Advice Slip uzerinde konu bazli tavsiye arama",
      "https://api.adviceslip.com/advice/search/{q}", "love",
      kontrol="slips.0.advice",
      fields=[["Tavsiye", "slips.0.advice"], ["Toplam", "total_results"]]),
    J("yasam-alinti", "Rastgele Alinti", "yasam",
      "ZenQuotes uzerinden rastgele alinti",
      "https://zenquotes.io/api/random", "alinti", kontrol="0.q",
      fields=[["Alinti", "0.q"], ["Yazar", "0.a"]]),
    J("yasam-fikir", "Eglendirici Bilgi", "yasam",
      "UselessFacts uzerinden eglendirici bilgiler",
      "https://uselessfacts.jsph.pl/api/v2/facts/random", "bilgi", kontrol="text",
      fields=[["Bilgi", "text"], ["Kaynak", "source"]]),
    J("oyun-chucknorris", "Chuck Norris Fikrasi", "oyun",
      "Chuck Norris API uzerinden rastgele fikra",
      "https://api.chucknorris.io/jokes/random", "fikra", kontrol="value",
      fields=[["Fikra", "value"], ["Kategori", "categories.0"],
              ["Tarih", "created_at"]]),
    J("veri-jsonplaceholder", "JSON Placeholder Gonderi", "veri",
      "JsonPlaceholder ornek gonderi verisi",
      "https://jsonplaceholder.typicode.com/posts/1", "gonderi", kontrol="title",
      fields=[["Baslik", "title"], ["Govde", "body"], ["Kullanici", "userId"]]),
    J("veri-jsonplaceholder-kullanici", "JSON Placeholder Kullanici", "veri",
      "JsonPlaceholder ornek kullanici verisi",
      "https://jsonplaceholder.typicode.com/users/1", "kullanici", kontrol="name",
      fields=[["Ad", "name"], ["E-posta", "email"], ["Sehir", "address.city"]]),
    J("veri-jsonplaceholder-yorum", "JSON Placeholder Yorumlar", "veri",
      "JsonPlaceholder ornek yorum listesi",
      "https://jsonplaceholder.typicode.com/comments", "yorum", kontrol="0.body",
      fields=[["Yorum", "0.body"], ["Post", "0.postId"]]),
    J("veri-dummyjson", "Dummy JSON Gonderileri", "veri",
      "DummyJSON ornek gonderi verisi",
      "https://dummyjson.com/posts?limit=3", "gonderi", kontrol="posts.0.title",
      fields=[["Baslik", "posts.0.title"], ["Yazar", "posts.0.userId"],
              ["Etiket", "posts.0.tags.0"]]),
    J("veri-httpbin-uuid", "UUID Uret (HTTP)", "veri",
      "Httpbin uzerinden UUID uretimi",
      "https://httpbin.org/uuid", "uuid", kontrol="uuid",
      template="UUID: {uuid}"),
    J("veri-httpbin-json", "HTTP Bin JSON", "veri",
      "Httpbin uzerinden ornek JSON yaniti",
      "https://httpbin.org/json", "json", kontrol="slideshow.title",
      fields=[["Slayt basligi", "slideshow.title"],
              ["Slayt", "slideshow.slides.0.title"]]),
]


# =====================================================================
# 10) SPOR
# =====================================================================
SPOR = [
    J("spor-ligler", "Ayak Tenisi Ligleri", "spor",
      "OpenLigaDB uzerinden lig listesi",
      "https://api.openligadb.de/getavailablesports", "lig", kontrol="0.sportName",
      fields=[["Spor", "0.sportName"], ["Spor kimligi", "0.sportId"]]),
    J("spor-mac-2025", "Bundesliga Maclari 2025", "spor",
      "OpenLigaDB uzerinden 2025 sezonu mac sonuclari",
      "https://api.openligadb.de/getmatchdata/bl1/2025", "mac", kontrol="0.team1.teamName",
      fields=[["Ev sahibi", "0.team1.teamName"], ["Ev skoru", "0.team1.points"],
              ["Deprem", "0.team2.teamName"], ["Deplasman skoru", "0.team2.points"],
              ["Tarih", "0.matchDateTime"]]),
    J("spor-mac-2024", "Bundesliga Maclari 2024", "spor",
      "OpenLigaDB uzerinden 2024 sezonu mac sonuclari",
      "https://api.openligadb.de/getmatchdata/bl1/2024", "mac", kontrol="0.team1.teamName",
      fields=[["Ev sahibi", "0.team1.teamName"], ["Ev skoru", "0.team1.points"],
              ["Deplasman skoru", "0.team2.points"], ["Tarih", "0.matchDateTime"]]),
    J("spor-mac-2023", "Bundesliga Maclari 2023", "spor",
      "OpenLigaDB uzerinden 2023 sezonu mac sonuclari",
      "https://api.openligadb.de/getmatchdata/bl1/2023", "mac", kontrol="0.team1.teamName",
      fields=[["Ev sahibi", "0.team1.teamName"], ["Ev skoru", "0.team1.points"],
              ["Deplasman skoru", "0.team2.points"], ["Tarih", "0.matchDateTime"]]),
    J("spor-guncel-grup", "Guncel Lig Grubu", "spor",
      "OpenLigaDB uzerinden guncel lig grubu maclari",
      "https://api.openligadb.de/getcurrentgroup/bl1", "grup", kontrol="0.groupName",
      fields=[["Grup", "0.groupName"], ["Mac sayisi", "0.matches.0.matchID"]]),
]


# =====================================================================
# 11) ZAMAN VE TATIL
# =====================================================================
ZAMAN = [
    J("zaman-istanbul-saati", "Istanbul Saati", "zaman",
      "Istanbul yerel saati ve tarihi",
      "https://timeapi.io/api/Time/current/zone?timeZone=Europe/Istanbul", "saat",
      kontrol="date", template="Istanbul saati: {date} {time}"),
    J("zaman-tatil-turkiye", "Turkiye Resmi Tatilleri", "zaman",
      "2026 yili Turkiye resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/TR", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Bayram", "0.localName"],
              ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-abd", "ABD Resmi Tatilleri", "zaman",
      "2026 yili ABD resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/US", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-almanya", "Almanya Resmi Tatilleri", "zaman",
      "2026 yili Almanya resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/DE", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-fransa", "Fransa Resmi Tatilleri", "zaman",
      "2026 yili Fransa resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/FR", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-ingiltere", "Ingiltere Resmi Tatilleri", "zaman",
      "2026 yili Ingiltere resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/GB", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-hollanda", "Hollanda Resmi Tatilleri", "zaman",
      "2026 yili Hollanda resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/NL", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
    J("zaman-tatil-ispanya", "Ispanya Resmi Tatilleri", "zaman",
      "2026 yili Ispanya resmi tatil listesi",
      "https://date.nager.at/api/v3/PublicHolidays/2026/ES", "tatil",
      kontrol="0.date",
      fields=[["Tarih", "0.date"], ["Ad", "0.localName"], ["Ulke", "0.countryCode"]]),
]


# =====================================================================
# 12) MATEMATIK (mathjs)
# =====================================================================
MATEMATIK = [
    T("matematik-hesap", "Matematik Hesaplayici", "arac",
      "Verilen matematik ifadesini hesaplar",
      "https://api.mathjs.org/v4/?expr={q}", "sqrt(16)"),
]

MATEMATIK_IFADELER = [
    ("toplama", "Toplama (2+2)", "2%2B2", "Iki sayinin toplami"),
    ("kare-kok", "Kare Kok (sqrt 16)", "sqrt(16)", "Sayinin kare koku"),
    ("sinus", "Sinus (pi/2)", "sin(pi%2F2)", "Sinus trigonometrik hesabi"),
    ("logaritma", "Logaritma (log 100)", "log(100)", "Dogal logaritma hesabi"),
    ("us", "Us (2^10)", "2%5E10", "Ustel hesaplama"),
    ("yuvarlama", "Yuvarlama (round 3.7)", "round(3.7)", "Yaklasik tam sayi yuvarlama"),
    ("ortalama", "Ortalama (mean 1,2,3)", "mean(1,2,3)", "Sayilarin aritmetik ortalamasi"),
    ("turev", "Turev (x^2)", "derivative(%22x%5E2%22,%22x%22)", "Fonksiyon turevi"),
    ("sadelestirme", "Sadelestirme", "simplify(%22x%2Bx%22)", "Ifade sadelestirme"),
    ("faktoriyel", "Faktoriyel (5!)", "5%21", "Faktoriyel hesabi"),
    ("asal-mi", "Asal Sayi (97)", "isPrime(97)", "Asal sayi kontrolu"),
    ("mesafe-cevir", "Radyan Donusumu", "toRadians(180)", "Dereceyi radyana cevirir"),
    ("hex", "Onaltilik (hex 255)", "hex(255)", "Sayiyi onaltiliga cevirme"),
    ("medyan", "Medyan (1,3,2)", "median(1,3,2)", "Veri seti medyani"),
    ("ebob", "EBOB (12,18)", "gcd(12,18)", "En buyuk ortak bolen"),
    ("ekok", "EKOK (4,6)", "lcm(4,6)", "En kucuk ortak kat"),
    ("mod", "Mod (10,3)", "mod(10,3)", "Modulo islemi"),
    ("skaler-carpim", "Skaler Carpim", "dot([1,2],[3,4])", "Vektorler arasi skaler carpim"),
    ("hipotenuz", "Hipotenuz (3,4)", "hypot(3,4)", "Dik ucgen hipotenuzu"),
    ("kombinasyon", "Kombinasyon (5,2)", "combinations(5,2)", "Kombinasyon hesabi"),
    ("toplam-aralik", "Aralik Toplami", "sum(range(1,11))", "Araliktaki sayilarin toplami"),
    ("mutlak-deger", "Mutlak Deger (-7)", "abs(-7)", "Mutlak deger hesabi"),
    ("tavan", "Tavan (ceil 2.1)", "ceil(2.1)", "Yukari yuvarlama"),
    ("eksponent", "Eksponent (exp 1)", "exp(1)", "e ussu hesaplama"),
    ("kup-kok", "Kup Kok (cbrt 27)", "cbrt(27)", "Kup koku hesabi"),
    ("en-buyuk", "En Buyuk (1,9,3)", "max(1,9,3)", "En buyuk deger"),
    ("en-kucuk", "En Kucuk (1,9,3)", "min(1,9,3)", "En kucuk deger"),
    ("tam-sayi", "Tam Sayi (fix x)", "fix(x)", "Ondalik kesir atma"),
    ("aritmetik-geometrik", "AGM", "agm(2,8)", "Aritmetik geometrik mean"),
]

for _ad, _baslik, _ifade, _notu in MATEMATIK_IFADELER:
    MATEMATIK.append(T(
        "matematik-" + _ad, _baslik, "arac", _notu,
        "https://api.mathjs.org/v4/?expr=" + _ifade,
        _ifade.replace("%2B", "+").replace("%2F", "/").replace("%5E", "^")
        .replace("%21", "!").replace("%22", chr(34))))


# =====================================================================
# 13) CEVIRI
# =====================================================================
CEVIRI = [
    J("ceviri-tr-en", "Ceviri TR -> EN", "ceviri",
      "Turkce metni Ingilizceye cevirir",
      "https://translate.googleapis.com/translate_a/single?client=gtx&sl=tr&tl=en&dt=t&q={q}",
      "merhaba", kontrol="0.0", extract="0.0"),
    J("ceviri-en-tr", "Ceviri EN -> TR", "ceviri",
      "Ingilizce metni Turkceye cevirir",
      "https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=tr&dt=t&q={q}",
      "hello", kontrol="0.0", extract="0.0"),
    J("ceviri-tr-de", "Ceviri TR -> DE", "ceviri",
      "Turkce metni Almancaya cevirir",
      "https://translate.googleapis.com/translate_a/single?client=gtx&sl=tr&tl=de&dt=t&q={q}",
      "merhaba", kontrol="0.0", extract="0.0"),
    J("ceviri-tr-ar", "Ceviri TR -> AR", "ceviri",
      "Turkce metni Arabcaya cevirir",
      "https://translate.googleapis.com/translate_a/single?client=gtx&sl=tr&tl=ar&dt=t&q={q}",
      "merhaba", kontrol="0.0", extract="0.0"),
    J("ceviri-mymemory", "MyMemory Ceviri", "ceviri",
      "MyMemory ucretsiz ceviri servisi",
      "https://api.mymemory.translated.net/get?q={q}&langpair=en%7Ctr", "hello",
      kontrol="responseData.translatedText", extract="responseData.translatedText"),
]




# =====================================================================
# 14) EK KATEGORILER: RSS, DUNYA BANKASI, TATIL, MATEMATIK, SEHIRLER
# =====================================================================
RSS += [
    R("haber-nyt-egitim", "NYT Egitim", "egitim",
      "NYT egitim haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Education.xml"),
    R("haber-nyt-moda", "NYT Moda", "yasam",
      "NYT moda haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Fashion.xml"),
    R("haber-nyt-seyahat", "NYT Seyahat", "yasam",
      "NYT seyahat haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Travel.xml"),
    R("haber-nyt-sanat", "NYT Sanat", "yasam",
      "NYT sanat haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Arts.xml"),
    R("haber-nyt-yemek", "NYT Yemek", "yasam",
      "NYT yemek haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Food.xml"),
    R("haber-nyt-otomobil", "NYT Otomobil", "ekonomi",
      "NYT otomobil haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Automobiles.xml"),
    R("haber-nyt-iklim", "NYT Iklim", "bilim",
      "NYT iklim haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Climate.xml"),
    R("haber-nyt-is", "NYT Is Ilanlari", "ekonomi",
      "NYT is ve ekonomi akisi", "https://rss.nytimes.com/services/xml/rss/nyt/Job.xml"),
    R("haber-nyt-emlak", "NYT Emlak", "ekonomi",
      "NYT emlak haberleri RSS akisi", "https://rss.nytimes.com/services/xml/rss/nyt/RealEstate.xml"),
    R("haber-cbs-saglik", "CBS News Saglik", "saglik",
      "CBS News saglik haberleri", "https://www.cbsnews.com/latest/rss/health"),
    R("haber-cbs-bilim", "CBS News Bilim", "bilim",
      "CBS News bilim haberleri", "https://www.cbsnews.com/latest/rss/science"),
    R("haber-cbs-ekonomi", "CBS News Ekonomi", "ekonomi",
      "CBS News ekonomi haberleri", "https://www.cbsnews.com/latest/rss/money"),
    R("haber-nbc-saglik", "NBC News Saglik", "saglik",
      "NBC News saglik haberleri", "https://feeds.nbcnews.com/nbcnews/public/health"),
    R("haber-nbc-bilim", "NBC News Bilim", "bilim",
      "NBC News bilim haberleri", "https://feeds.nbcnews.com/nbcnews/public/science"),
    R("haber-guardian-bilim", "The Guardian Bilim", "bilim",
      "Guardian bilim haberleri RSS akisi", "https://www.theguardian.com/science/rss"),
    R("haber-guardian-gorus", "The Guardian Gorus", "haber",
      "Guardian yorum ve gorus yazilari", "https://www.theguardian.com/commentisfree/rss"),
    R("haber-guardian-medya", "The Guardian Medya", "teknoloji",
      "Guardian medya haberleri", "https://www.theguardian.com/media/rss"),
    R("haber-guardian-sinema", "The Guardian Sinema", "yasam",
      "Guardian sinema haberleri", "https://www.theguardian.com/film/rss"),
    R("haber-guardian-seyahat", "The Guardian Seyahat", "yasam",
      "Guardian seyahat yazilari", "https://www.theguardian.com/travel/rss"),
    R("haber-guardian-yasam", "The Guardian Yasam", "yasam",
      "Guardian yasam ve stil yazilari", "https://www.theguardian.com/lifeandstyle/rss"),
    R("haber-guardian-muzik", "The Guardian Muzik", "muzik",
      "Guardian muzik yazilari", "https://www.theguardian.com/music/rss"),
    R("haber-guardian-kitap", "The Guardian Kitap", "egitim",
      "Guardian kitap yazilari", "https://www.theguardian.com/books/rss"),
    R("haber-guardian-kultur", "The Guardian Kultur", "yasam",
      "Guardian kultur yazilari", "https://www.theguardian.com/culture/rss"),
    R("haber-guardian-toplum", "The Guardian Toplum", "haber",
      "Guardian toplum haberleri", "https://www.theguardian.com/society/rss"),
    R("haber-guardian-kalkinma", "The Guardian Kalkinma", "bilim",
      "Guardian kalkinma yazilari", "https://www.theguardian.com/global-development/rss"),
    R("egitim-bbc-egitim", "BBC Egitim", "egitim",
      "BBC egitim haberleri akisi", "https://feeds.bbci.co.uk/news/education/rss.xml"),
    R("bilim-sd-enerji", "ScienceDaily Enerji", "bilim",
      "ScienceDaily enerji haberleri adayi", "https://www.sciencedaily.com/rss/top/energy.xml"),
    R("bilim-sd-toplum", "ScienceDaily Toplum", "bilim",
      "ScienceDaily toplum haberleri adayi", "https://www.sciencedaily.com/rss/top/society.xml"),
    R("bilim-phys-biyoloji", "Phys.org Biyoloji", "bilim",
      "Phys.org biyoloji haberleri adayi", "https://phys.org/rss-feed/biology-news/"),
    R("bilim-phys-kimya", "Phys.org Kimya", "bilim",
      "Phys.org kimya haberleri adayi", "https://phys.org/rss-feed/chemistry-news/"),
    R("bilim-newscientist-uzay", "New Scientist Uzay", "bilim",
      "New Scientist uzay akisi adayi", "https://www.newscientist.com/subject/space/feed/"),
    R("bilim-newscientist-saglik", "New Scientist Saglik", "saglik",
      "New Scientist saglik akisi adayi", "https://www.newscientist.com/subject/health/feed/"),
    R("ekonomi-marketwatch-son", "MarketWatch Son Haberler", "ekonomi",
      "MarketWatch son haberler akisi adayi", "https://feeds.marketwatch.com/marketwatch/latest-news/"),
    R("teknoloji-hackaday", "Hackaday", "teknoloji",
      "Hackaday proje haberleri adayi", "https://www.hackaday.com/feed/"),
    R("teknoloji-microsoft-arastirma", "Microsoft Research", "bilim",
      "Microsoft Research blog yazilari adayi", "https://www.microsoft.com/en-us/research/feed/"),
    R("bilim-nasa-blog", "NASA Blog", "bilim",
      "NASA blog yazilari adayi", "https://www.nasa.gov/feed/"),
]

WB_EK = [
    ("sp-urb-grow-totl-zs", "Kent Buyume Orani", "Turkiye kent nufusunun yillik buyume orani"),
    ("ny-gdp-totl-rt-zs", "Dogal Kaynak Geliri", "Dogal kaynaklardan gelirin GSYH icindeki payi"),
    ("si-pov-nahc", "Yoksulluk Orani", "Ulusal yoksulluk orani"),
    ("si-pov-gini", "Gini Katsayisi", "Gelir dagilimi Gini katsayisi"),
    ("sl-uem-1524-fe-zs", "Genc Kadin Isizlik", "15-24 yas kadin isizlik orani"),
    ("sl-uem-1524-ma-zs", "Genc Erkek Isizlik", "15-24 yas erkek isizlik orani"),
    ("sp-pop-totl-ma-zs", "Erkek Nufus Orani", "Turkiye toplam nufusta erkek orani"),
    ("it-cel-sets-p2", "Mobil Abone Sayisi", "Yuz kisi basina mobil telefon aboneligi"),
    ("sh-med-phys-zs", "Doktor Yogunlugu", "Doktor sayisinin nufus orani"),
    ("sh-med-beds-zs", "Yatak Yogunlugu", "Hastane yatak sayisinin nufus orani"),
    ("nv-ind-manf-zs", "Imalat Sanayi Payi", "Imalat sanayinin GSYH icindeki payi"),
    ("nv-agr-totl-kd-zg", "Tarim Buyumesi", "Tarim sektorunun yillik buyume orani"),
    ("bx-gsr-fcty-cd", "Dogrudan Yatirim Toplam", "Dogrudan yatirim toplami (USD)"),
    ("bx-klt-dinv-cd-wd", "Yabanci Yatirim", "Brut yabanci sermaye ile yatirim (USD)"),
    ("ne-gdi-totl-zs", "Net Gayri Safi Gelir", "GSYH icin net gayri safi gelir payi"),
    ("gc-xpn-totl-gd-zs", "Harcama Payi", "Harcamalarin GSYH icindeki payi"),
    ("gc-bal-cash-gd-zs", "Nakit Fazlasi", "Nakit fazlasinin GSYH icindeki payi"),
    ("fr-inr-lend", "Resmi Araclar", "Dogrudan yabanci resmi araclari (USD)"),
    ("ms-mil-xpnd-cd", "Askeri Harcama (USD)", "Askeri harcamalarin tutari (USD)"),
    ("sp-dyn-cbrt-in", "Dogal Nufus Artisi", "Dogal nufus artisinin yillik orani"),
]
for _kod, _ad, _notu in WB_EK:
    DUNYA_BANKI.append(J(
        "dunya-bankasi-" + _kod, "Dunya Bankasi " + _ad, "ekonomi", _notu,
        "https://api.worldbank.org/v2/country/TUR/indicator/%s?format=json&mrnev=1"
        % _kod.upper().replace("-", "."),
        "TUR", kontrol="1.0.value",
        fields=[["Yil", "1.0.date"], ["Deger", "1.0.value"],
                ["Gosterge", "1.0.indicator.value"]]))

NAGER_ULKELER = [
    ("ca", "Kanada"), ("it", "Italya"), ("pt", "Portekiz"), ("se", "Isvece"),
    ("no", "Norvece"), ("dk", "Danimarka"), ("fi", "Finlandia"), ("jp", "Japonya"),
    ("cn", "Cin"), ("br", "Brezilya"), ("mx", "Meksika"), ("kr", "Guney Kore"),
    ("ie", "Irlanda"), ("nz", "Yeni Zelanda"), ("za", "Guney Afrika"),
    ("in", "Hindistan"), ("pl", "Polonya"), ("gr", "Yunanistan"),
]
for _ulke, _ad in NAGER_ULKELER:
    ZAMAN.append(J(
        "zaman-tatil-" + _ulke, _ad + " Resmi Tatilleri", "zaman",
        "2026 yili " + _ad + " resmi tatil listesi",
        "https://date.nager.at/api/v3/PublicHolidays/2026/" + _ulke.upper(), "tatil",
        kontrol="0.date",
        fields=[["Tarih", "0.date"], ["Ad", "0.localName"],
                ["Ulke", "0.countryCode"]]))

MATEMATIK_EK = [
    ("permutasyon", "Permutasyon (5,2)", "nPr(5,2)", "Permutasyon hesabi"),
    ("kombinasyon2", "Kombinasyon (5,2)", "nCr(5,2)", "Kombinasyon hesabi"),
    ("carpan", "Aralik Carpimi", "prod(range(1,6))", "Araliktaki sayilarin carpimi"),
    ("log10", "Logaritma 10 (log10 1000)", "log10(1000)", "Ondalik logaritma"),
    ("log2", "Logaritma 2 (log2 1024)", "log2(1024)", "Ikili logaritma"),
    ("zemin", "Zemin (floor 3.9)", "floor(3.9)", "Asagi yuvarlama"),
    ("isaret", "Isaret (sign -3)", "sign(-3)", "Isaret fonksiyonu"),
    ("ikili", "Ikiliye Cevir (5)", "toBinary(5)", "Sayiyi ikili tabana cevirme"),
    ("roma", "Roma Rakami (1990)", "toRoman(1990)", "Sayiyi roma rakamina cevirme"),
    ("determinant", "Matris Determinanti", "det([[1,2],[3,4]])", "2x2 matris determinanti"),
    ("norm", "Vektor Normu", "norm([3,4])", "Vektorun norm degeri"),
    ("kok", "Kok Derecesi", "nthRoot(32,5)", "Kok derecesi hesabi"),
    ("kare", "Kare (7)", "square(7)", "Sayinin karesi"),
    ("topla", "Toplama Fonksiyonu", "add(7,5)", "Toplama islemi"),
    ("carp", "Carpma Fonksiyonu", "multiply(6,7)", "Carpma islemi"),
    ("bol", "Bolme Fonksiyonu", "divide(84,7)", "Bolme islemi"),
    ("cikar", "Cikarma Fonksiyonu", "subtract(10,4)", "Cikarma islemi"),
]
for _ad, _baslik, _ifade, _notu in MATEMATIK_EK:
    MATEMATIK.append(T(
        "matematik-" + _ad, _baslik, "arac", _notu,
        "https://api.mathjs.org/v4/?expr=" + _ifade, _ifade))

SEHIRLER = [
    ("trabzon", 41.0, 39.72), ("konya", 37.87, 32.48), ("adana", 37.0, 35.32),
    ("gaziantep", 37.07, 37.38), ("kayseri", 38.73, 35.49), ("samsun", 41.29, 36.33),
    ("bursa", 40.19, 29.06), ("eskisehir", 39.77, 30.52), ("erzurum", 39.9, 41.27),
    ("diyarbakir", 37.91, 40.23), ("mersin", 36.81, 34.64), ("van", 38.49, 43.38),
]
for _ad, _enlem, _boylam in SEHIRLER:
    HAVA.append(J(
        "hava-" + _ad + "-guncel", _ad.capitalize() + " Anlik Hava", "hava",
        _ad.capitalize() + " icin anlik hava durumu",
        "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m" % (_enlem, _boylam),
        _ad, kontrol="current.temperature_2m",
        fields=[["Sicaklik (C)", "current.temperature_2m"],
                ["Nem (%)", "current.relative_humidity_2m"],
                ["Ruzgar (km/s)", "current.wind_speed_10m"]]))


EK_JSON = [
    J("doviz-gbp-try", "GBP/TRY Doviz Kuru", "ekonomi",
      "1 Ingiliz Sterlininin Turk Lirasi kuru",
      "https://api.frankfurter.app/latest?from=GBP&to=TRY", "GBP",
      kontrol="rates.TRY", template="1 GBP = {rates.TRY} TL"),
    J("doviz-chf-try", "CHF/TRY Doviz Kuru", "ekonomi",
      "1 Isvicre Franginin Turk Lirasi kuru",
      "https://api.frankfurter.app/latest?from=CHF&to=TRY", "CHF",
      kontrol="rates.TRY", template="1 CHF = {rates.TRY} TL"),
    J("doviz-erapi-gbp", "Doviz Kuru (GBP)", "ekonomi",
      "Open er-api uzerinden GBP bazli kurlar",
      "https://open.er-api.com/v6/latest/GBP", "GBP",
      kontrol="rates.TRY", template="1 GBP = {rates.TRY} TL"),
    J("doviz-floatrates-gbp", "FloatRates GBP", "ekonomi",
      "Floatrates guncel GBP bazli kurlar",
      "https://www.floatrates.com/daily/gbp.json", "GBP",
      kontrol="try.rate", template="1 GBP = {try.rate} TRY"),
    J("doviz-gecmis-yaz", "Yaz Aylari Doviz Gecmisi", "ekonomi",
      "2024 yaz donemi USD/EUR kuru serisi",
      "https://api.frankfurter.app/2024-06-01..2024-06-10?from=USD&to=EUR", "USD",
      kontrol="start_date",
      fields=[["03.06.2024", "rates.2024-06-03.EUR"], ["04.06.2024", "rates.2024-06-04.EUR"],
              ["05.06.2024", "rates.2024-06-05.EUR"], ["06.06.2024", "rates.2024-06-06.EUR"],
              ["07.06.2024", "rates.2024-06-07.EUR"]]),
    J("ekonomi-treasury-doviz", "AB Hazine Doviz Kurlari", "ekonomi",
      "AB Hazine Borclari Servisi resmi kurlari",
      "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/rates_of_exchange?page%5Bsize%5D=1",
      "kurlar", kontrol="data.0.country",
      fields=[["Ulke", "data.0.country"], ["Para birimi", "data.0.currency"],
              ["Kur", "data.0.exchange_rate"], ["Tarih", "data.0.record_date"]]),
    J("kripto-solana-fiyat", "Solana Fiyati", "ekonomi",
      "CoinGecko uzerinden guncel Solana fiyati",
      "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd", "solana",
      kontrol="solana.usd", template="SOL = {solana.usd} USD"),
    J("kripto-ethereum-detay", "Ethereum Detay", "ekonomi",
      "CoinGecko Ethereum kripto para detay sayisi",
      "https://api.coingecko.com/api/v3/coins/ethereum", "ethereum",
      kontrol="market_data.current_price.usd",
      fields=[["Ad", "name"], ["Sembol", "symbol"],
              ["Fiyat (USD)", "market_data.current_price.usd"],
              ["Piyasa cap", "market_data.market_cap.usd"]]),
    J("kripto-coinpaprika-doge", "CoinPaprika Dogecoin", "ekonomi",
      "CoinPaprika Dogecoin fiyat ve piyasa verileri",
      "https://api.coinpaprika.com/v1/tickers/doge-dogecoin", "doge-dogecoin",
      kontrol="quotes.USD.price",
      fields=[["Ad", "name"], ["Sembol", "symbol"], ["Rank", "rank"],
              ["Fiyat (USD)", "quotes.USD.price"]]),
    J("kripto-coinpaprika-eth-coin", "CoinPaprika Ethereum Coin", "ekonomi",
      "CoinPaprika Ethereum kripto para birimi kaydi",
      "https://api.coinpaprika.com/v1/coins/eth-ethereum", "eth-ethereum",
      kontrol="name",
      fields=[["Ad", "name"], ["Sembol", "symbol"], ["Rank", "rank"]]),
    J("metal-palladium", "Palladyum Fiyati", "ekonomi",
      "Ons palladyum guncel fiyati (USD)",
      "https://api.gold-api.com/price/XPD", "XPD",
      kontrol="price", template="Ons palladyum = {price} USD"),
    J("oyun-trivia-bilgi", "Trivia Genel Bilgi", "oyun",
      "Open Trivia DB genel bilgi kategorisi",
      "https://opentdb.com/api.php?category=9&amount=5", "soru",
      kontrol="results.0.question",
      fields=[["Soru", "results.0.question"], ["Zorluk", "results.0.difficulty"],
              ["Dogru cevap", "results.0.correct_answer"]]),
    J("spor-trivia-spor", "Trivia Spor Sorulari", "spor",
      "Open Trivia DB spor kategorisi",
      "https://opentdb.com/api.php?category=21&amount=5", "soru",
      kontrol="results.0.question",
      fields=[["Soru", "results.0.question"], ["Zorluk", "results.0.difficulty"],
              ["Dogru cevap", "results.0.correct_answer"]]),
    J("muzik-deezer-album-arama", "Deezer Album Arama", "muzik",
      "Deezer uzerinden album arama",
      "https://api.deezer.com/search/album?q={q}", "abbey", kontrol="data.0.title",
      fields=[["Album", "data.0.title"], ["Sanatci", "data.0.artist.name"],
              ["Parca sayisi", "data.0.nb_tracks"]]),
    J("muzik-deezer-sanatci-arama", "Deezer Sanatci Arama", "muzik",
      "Deezer uzerinden sanatci arama",
      "https://api.deezer.com/search/artist?q={q}", "beatles", kontrol="data.0.name",
      fields=[["Sanatci", "data.0.name"], ["Album sayisi", "data.0.nb_album"]]),
    J("muzik-deezer-album-detay", "Deezer Album Detayi", "muzik",
      "Deezer tek album kaydi",
      "https://api.deezer.com/album/302127", "album", kontrol="title",
      fields=[["Album", "title"], ["Sanatci", "artist.name"],
              ["Parca sayisi", "nb_tracks"]]),
    J("muzik-deezer-parca-detay", "Deezer Parca Detayi", "muzik",
      "Deezer tek parca kaydi",
      "https://api.deezer.com/track/3135556", "parca", kontrol="title",
      fields=[["Parca", "title"], ["Sanatci", "artist.name"],
              ["Sure (sn)", "duration"]]),
    J("muzik-deezer-liste", "Deezer Playlist Detayi", "muzik",
      "Deezer coklu liste kaydi",
      "https://api.deezer.com/playlist/1313621739", "liste", kontrol="name",
      fields=[["Liste", "name"], ["Parca sayisi", "nb_tracks"],
              ["Takipci", "nb_users"]]),
    J("oyun-tvmaze-dizi-2", "TVmaze Dizi Kaydi", "oyun",
      "TVmaze ikinci dizi kaydi",
      "https://api.tvmaze.com/shows/2", "dizi", kontrol="name",
      fields=[["Ad", "name"], ["Tur", "type"], ["Durum", "status"]]),
    J("oyun-tvmaze-bolumler", "TVmaze Dizi Bolumleri", "oyun",
      "TVmaze dizi bolum listesi",
      "https://api.tvmaze.com/shows/1/episodes", "bolum", kontrol="0.name",
      fields=[["Ilk bolum", "0.name"], ["Sezon", "0.season"],
              ["No", "0.number"]]),
    J("kod-stackexchange-etiket-detay", "Stack Exchange Etiket Detayi", "kod",
      "Stack Overflow etiket ayrintilari",
      "https://api.stackexchange.com/2.3/tags/{q}/info?site=stackoverflow", "python",
      kontrol="items.0.tag_name",
      fields=[["Etiket", "items.0.tag_name"], ["Soru sayisi", "items.0.count"],
              ["Aciklama", "items.0.description"]]),
    J("kod-stackexchange-yorumlar", "Stack Exchange Yorumlari", "kod",
      "Stack Overflow yorum arama",
      "https://api.stackexchange.com/2.3/comments?site=stackoverflow&order=desc&sort=creation&q={q}",
      "python", kontrol="items.0.body",
      fields=[["Yorum", "items.0.body"], ["Oylar", "items.0.score"]]),
    J("kod-github-takipciler", "GitHub Takipciler", "kod",
      "GitHub kullanici takipci listesi",
      "https://api.github.com/users/{q}/followers", "torvalds", kontrol="0.login",
      fields=[["Takipci", "0.login"], ["Hesap", "0.html_url"]]),
    J("kod-github-repo-detay", "GitHub Repo Detayi", "kod",
      "GitHub deposu ayrintilari",
      "https://api.github.com/repos/rust-lang/rust", "rust", kontrol="full_name",
      fields=[["Ad", "full_name"], ["Dil", "language"], ["Yildiz", "stargazers_count"],
              ["Aciklama", "description"]]),
    J("kod-github-konu-arama", "GitHub Konu Arama", "kod",
      "GitHub konu etiketi arama",
      "https://api.github.com/search/topics?q={q}", "python",
      kontrol="items.0.name",
      fields=[["Toplam", "total_count"], ["Konu", "items.0.name"],
              ["Aciklama", "items.0.short_description"]]),
    J("kod-gitlab-kullanici", "GitLab Kullanici Arama", "kod",
      "GitLab kullanici bilgisi",
      "https://gitlab.com/api/v4/users?username={q}", "gitlab",
      kontrol="0.username",
      fields=[["Kullanici", "0.username"], ["Ad", "0.name"],
              ["Konum", "0.location"]]),
    J("kod-gitlab-grup", "GitLab Grup Arama", "kod",
      "GitLab grup arama",
      "https://gitlab.com/api/v4/groups?search={q}", "python",
      kontrol="0.name",
      fields=[["Grup", "0.name"], ["Yol", "0.path"],
              ["Proje", "0.project_count"]]),
    J("kod-crates-surumler", "Crates.io Surum Listesi", "kod",
      "Crates.io paket surum gecmisi",
      "https://crates.io/api/v1/crates/{q}/versions", "serde",
      kontrol="versions.0.num",
      fields=[["En son surum", "versions.0.num"],
              ["Yayin tarihi", "versions.0.created_at"],
              ["Indirme", "versions.0.downloads"]]),
]
EK_JSON += [
    J("bilim-uniprot-arama", "UniProt Protein Arama", "bilim",
      "UniProt protein veritabaninda arama",
      "https://rest.uniprot.org/uniprotkb/search?query={q}&format=json", "insulin",
      kontrol="results.0.uniProtkbId",
      fields=[["Kimlik", "results.0.uniProtkbId"],
              ["Ad", "results.0.proteinDescription.recommendedName.fullName.value"],
              ["Gen", "results.0.genes.0.geneName.value"]]),
    J("bilim-uniprot-detay", "UniProt Protein Detayi", "bilim",
      "UniProt tek protein kaydi",
      "https://rest.uniprot.org/uniprotkb/P01308.json", "P01308",
      kontrol="uniProtkbId",
      fields=[["Kimlik", "uniProtkbId"], ["Uzunluk", "sequence.length"],
              ["Organizma", "organism.scientificName"]]),
    J("bilim-ensembl-gen", "EnsEMBL Gen Sorgusu", "bilim",
      "EnsEMBL insan gen sembolu sorgusu",
      "https://rest.ensembl.org/lookup/symbol/homo_sapiens/{q}?content-type=application/json",
      "BRCA1", kontrol="display_name",
      fields=[["Gen", "display_name"], ["Aciklama", "description"],
              ["Konum", "seq_region_name"], ["Tur", "object_type"]],
      headers={"Content-Type": "application/json"}),
    J("yasam-gida-urunu", "Open Food Facts Urun", "yasam",
      "Open Food Facts urun besin bilgileri",
      "https://world.openfoodfacts.org/api/v2/product/3017620422002.json", "urun",
      kontrol="product.product_name",
      fields=[["Urun", "product.product_name"], ["Marka", "product.brands"],
              ["Kalori", "product.nutriments.energy-kcal_100g"]]),
    J("yasam-yemek-kategori", "Yemek Kategorisi", "yasam",
      "TheMealDB kategoriye gore tarif listesi",
      "https://www.themealdb.com/api/json/v1/1/filter.php?c=chicken", "tavuk",
      kontrol="meals.0.strMeal",
      fields=[["Ilk yemek", "meals.0.strMeal"], ["Ulke", "meals.0.strArea"],
              ["Kategori", "meals.0.strCategory"]]),
    J("yasam-yemek-uyke", "Ulkeye Gore Tarifler", "yasam",
      "TheMealDB ulkeye gore tarif listesi",
      "https://www.themealdb.com/api/json/v1/1/list.php?a=Turkish", "turk",
      kontrol="meals.0.strMeal",
      fields=[["Ilk yemek", "meals.0.strMeal"], ["Ulke", "meals.0.strArea"],
              ["Kategori", "meals.0.strCategory"]]),
    J("bilim-gbif-turkiye-gozlem", "GBIF Turkiye Gozlemleri", "bilim",
      "GBIF Turkiye icindeki gozlem kayitlari",
      "https://api.gbif.org/v1/occurrence/search?country=TR&limit=3", "gozlem",
      kontrol="count",
      fields=[["Toplam", "count"], ["Tur", "results.0.scientificName"],
              ["Tarih", "results.0.eventDate"]]),
    J("bilim-gbif-tur-turu", "GBIF Tur Turu Arama", "bilim",
      "GBIF tur seviyesine gore arama",
      "https://api.gbif.org/v1/species/search?q={q}&rank=SPECIES&limit=5", "felis",
      kontrol="count",
      fields=[["Toplam", "count"], ["Bilimsel ad", "results.0.scientificName"]]),
    J("bilgi-datamuse-tanim", "Datamuse Kesin Kelime", "bilgi",
      "Datamuse kesin kelime bulma",
      "https://api.datamuse.com/words?sp={q}&md=d", "jarvis", kontrol="0.word",
      fields=[["Kelime", "0.word"], ["Skor", "0.score"]]),
    J("saglik-klinik-turkiye", "Turkiye Klinik Calismalari", "saglik",
      "ClinicalTrials.gov Turkiye konumlu calismalar",
      "https://clinicaltrials.gov/api/v2/studies?query.locn=Turkey&pageSize=1",
      "turkiye", kontrol="studies.0.protocolSection.identificationModule.nctId",
      fields=[["NCT", "studies.0.protocolSection.identificationModule.nctId"],
              ["Baslik", "studies.0.protocolSection.identificationModule.briefTitle"],
              ["Durum", "studies.0.protocolSection.statusModule.overallStatus"]]),
    J("saglik-klinik-hastalik", "Hastalik Bazli Calismalar", "saglik",
      "ClinicalTrials.gov hastalik konulu calismalar",
      "https://clinicaltrials.gov/api/v2/studies?query.cond=diabetes&pageSize=1",
      "diabetes", kontrol="studies.0.protocolSection.identificationModule.nctId",
      fields=[["NCT", "studies.0.protocolSection.identificationModule.nctId"],
              ["Baslik", "studies.0.protocolSection.identificationModule.briefTitle"],
              ["Durum", "studies.0.protocolSection.statusModule.overallStatus"]]),
    J("hava-saatlik-tahmin", "Saatlik Hava Tahmini", "hava",
      "Istanbul icin saatlik sicaklik tahmini",
      "https://api.open-meteo.com/v1/forecast?latitude=41.01&longitude=28.97&hourly=temperature_2m&forecast_days=1",
      "Istanbul", kontrol="hourly.temperature_2m.0",
      fields=[["Ilk saat", "hourly.temperature_2m.0"],
              ["Ikinci saat", "hourly.temperature_2m.1"],
              ["Ucuncu saat", "hourly.temperature_2m.2"]]),
    J("hava-kalite-oz", "Hava Kalitesi Gazlari", "hava",
      "Istanbul ozon ve azot dioksit olcerleri",
      "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=41.01&longitude=28.97&current=ozone,nitrogen_dioxide,sulphur_dioxide",
      "Istanbul", kontrol="current.ozone",
      fields=[["Ozon", "current.ozone"],
              ["Azot dioksit", "current.nitrogen_dioxide"],
              ["Kukurt dioksit", "current.sulphur_dioxide"]]),
    J("hava-dalga-ruzgar", "Ruzgar Dalga Durumu", "hava",
      "Marmara denizi ruzgar dalgasi yuksekligi",
      "https://marine-api.open-meteo.com/v1/marine?latitude=41&longitude=29&current=wind_wave_height,wind_wave_direction",
      "Marmara", kontrol="current.wind_wave_height",
      fields=[["Ruzgar dalgasi (m)", "current.wind_wave_height"],
              ["Yon (derece)", "current.wind_wave_direction"]]),
    J("hava-tarihsel-izmir", "Izmir Tarihsel Hava", "hava",
      "2024 yaz donemi Izmir gunluk sicaklik arsivi",
      "https://archive-api.open-meteo.com/v1/archive?latitude=38.46&longitude=27.21&start_date=2024-07-01&end_date=2024-07-05&daily=temperature_2m_mean",
      "Izmir", kontrol="daily.temperature_2m_mean.0",
      fields=[["Ort sicaklik", "daily.temperature_2m_mean.0"]]),
    J("bilim-openalex-acik-erisim", "OpenAlex Acik Erisim", "bilim",
      "OpenAlex acik erisimli makale arama",
      "https://api.openalex.org/works?filter=is_oa:true&search={q}", "physics",
      kontrol="results.0.title",
      fields=[["Toplam", "meta.count"], ["Baslik", "results.0.title"],
              ["Yil", "results.0.publication_year"]]),
    J("bilim-crossref-makale-tur", "Crossref Makale Turu", "bilim",
      "Crossref dergi makalesi filtresiyle arama",
      "https://api.crossref.org/works?filter=type:journal-article&rows=3", "science",
      kontrol="message.total-results",
      fields=[["Toplam", "message.total-results"],
              ["Tur", "message.items.0.type"]]),
    J("veri-restful-api", "RESTful API Ornegi", "veri",
      "Restful API test verisi adayi",
      "https://api.restful-api.dev/objects/1", "nesne", kontrol="name",
      fields=[["Ad", "name"], ["Tur", "data.category"]]),
    J("veri-sampleapis", "Sample APIs Film Listesi", "veri",
      "Sample APIs ornek veri listesi adayi",
      "https://api.sampleapis.com/movies/animation", "film", kontrol="0.title",
      fields=[["Ilk film", "0.title"], ["Yil", "0.year"]]),
]
EK_JSON += [
    J("wikipedia-" + _dil, "Wikipedia " + _dilad, "bilgi",
      _dilad + " Wikipedia madde arama",
      "https://%s.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json"
      % _dil, "istanbul", kontrol="query.search.0.title",
      fields=[["Baslik", "query.search.0.title"],
              ["Ozet", "query.search.0.snippet"],
              ["Toplam sonuc", "query.searchinfo.totalhits"]])
    for _dil, _dilad in [
        ("simple", "Basit"), ("az", "Azerice"), ("kk", "Kazakca"), ("ky", "Kirgizca"),
        ("uz", "Ozbekce"), ("tt", "Tatarca"), ("ug", "Uygurca"), ("be", "Belarusca"),
        ("ia", "Interlingua"), ("ka", "Gurcuca"), ("mn", "Mongolca"), ("ne", "Nepalce"),
        ("si", "Sinhala"), ("sw", "Svahili"), ("tl", "Tagalog"), ("zu", "Zulu"),
        ("war", "Waray"), ("yo", "Yoruba"), ("sat", "Santali"),
    ]
]
# =====================================================================
# ADAY LISTESI
# =====================================================================
ADAYLAR = []
for _grup in (RSS, EKONOMI, DUNYA_BANKI, HAVA, COGRAFI, WIKI, KOD, BILIM,
              YASAM, SPOR, ZAMAN, MATEMATIK, CEVIRI, EK_JSON):
    ADAYLAR.extend(_grup)


# =====================================================================
# DOGRULAMA
# =====================================================================
def _url_uret(tanim, sorgu):
    """Motor ile ayni sekilde URL uretir."""
    q = urllib.parse.quote(str(sorgu or ""))
    url = str(tanim.get("url") or "")
    url = url.replace("{q}", q)
    for i in range(1, 6):
        url = url.replace("{p" + str(i) + "}",
                          urllib.parse.quote(str(tanim.get("p" + str(i)) or "")))
    return url


def _host_bekle(url):
    """Ayni hosta cok hizli istek atmayi engeller (rate limit korumasi)."""
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        host = ""
    if not host:
        return
    with HOST_KILIT:
        simdi = time.time()
        sonraki = _HOST_SONRAKI.get(host, 0.0)
        _HOST_SONRAKI[host] = max(simdi, sonraki) + HOST_ARALIK
        bekle = max(0.0, sonraki - simdi)
    if bekle > 0:
        time.sleep(bekle)


def _tek_dene(tanim):
    """Tek HTTP denemesi. (metin, hata) doner; hata varsa metin None."""
    url = _url_uret(tanim, tanim.get("ornek"))
    _host_bekle(url)
    metin = S._istek(url, str(tanim.get("method") or "GET"),
                     tanim.get("headers"), str(tanim.get("body") or ""),
                     ZAMAN_ASIMI)
    if not metin:
        return None, "yanit yok (timeout veya baglanti hatasi)"
    if metin.startswith("__HTTP_"):
        return None, "HTTP " + metin.replace("__HTTP_", "").replace("__", "")
    return metin, ""


def dogrula(tanim):
    """Adayi canli test eder. (ok, sebep, ornek) doner.

    Gecici hatalarda (429/5xx/timeout) birkac kez yeniden dener.
    """
    metin = None
    sebep = ""
    for deneme in range(4):
        metin, sebep = _tek_dene(tanim)
        if metin is not None:
            break
        kod = sebep[5:].strip() if sebep.startswith("HTTP ") else ""
        if kod in YENIDEN_DENE_KODLAR or not kod:
            time.sleep(2.0 * (deneme + 1))
            continue
        break
    if metin is None:
        return False, sebep, ""
    tip = str(tanim.get("type") or "json")
    if tip == "rss":
        ogeler = S._rss_oge(metin, int(tanim.get("limit") or 5))
        if not ogeler:
            return False, "RSS ogesi bulunamadi", ""
        return True, "", ogeler[0][:60]
    if tip == "text":
        if not metin.strip():
            return False, "bos metin", ""
        return True, "", metin.strip()[:60].replace("\n", " ")
    try:
        veri = json.loads(metin)
    except Exception:
        return False, "JSON parse edilemedi", ""
    kontrol = tanim.get("_kontrol")
    deger = None
    if kontrol:
        deger = S._yol(veri, kontrol)
        if deger is None:
            return False, "kontrol yolu bos: " + kontrol, ""
    if tanim.get("template"):
        cikti = S._bicim(str(tanim["template"]), veri)
        if not cikti.strip():
            return False, "template bos cikti", ""
    elif tanim.get("fields"):
        satirlar = []
        for alan in tanim["fields"]:
            d = S._yol(veri, str(alan[1]))
            if d is None:
                continue
            satirlar.append(str(alan[0]) + ": " + S._kisalt(d, 120))
        if not satirlar:
            return False, "fields ile veri alinamadi", ""
    return True, "", S._kisalt(deger, 60) if deger is not None else "ok"


def temizle(tanim):
    """Yazilacak tanimden gecici alanlari temizler."""
    return dict((k, v) for k, v in tanim.items() if not k.startswith("_"))


def main():
    ap = argparse.ArgumentParser(description="Jarvis sistem katalogu ureticisi")
    ap.add_argument("--kontrol", type=int, default=0,
                    help="Katalog yazildiktan sonra N sistemi canli calistir")
    ap.add_argument("--kategori", default="", help="Sadece tek kategoriyi uret")
    ap.add_argument("--yaz-sonuc", dest="yaz", action="store_true", default=True,
                    help="Katalog dosyasini yaz")
    ap.add_argument("--yazma", dest="yaz", action="store_false",
                    help="Katalog dosyasini yazma")
    args = ap.parse_args()

    adaylar = ADAYLAR
    if args.kategori:
        adaylar = [t for t in adaylar if t.get("kategori") == args.kategori]

    gorulen = set()
    temiz = []
    for t in adaylar:
        if t["id"] in gorulen:
            print("  [ATLANDI] yinelenen id: " + t["id"])
            continue
        gorulen.add(t["id"])
        temiz.append(t)

    print("Aday sayisi: " + str(len(temiz)))
    gecen = []
    kalan = []
    with ThreadPoolExecutor(max_workers=ISPARK) as havuz:
        isler = {}
        for t in temiz:
            isler[havuz.submit(dogrula, t)] = t
        for gelecek in as_completed(isler):
            t = isler[gelecek]
            ok, sebep, ornek = gelecek.result()
            if ok:
                gecen.append(t)
            else:
                kalan.append((t, sebep))

    print("")
    print("Gecen: " + str(len(gecen)))
    print("Kalan: " + str(len(kalan)))
    for t, sebep in sorted(kalan, key=lambda x: x[0]["id"]):
        print("  [KALDI] " + t["id"] + " :: " + sebep)

    if args.yaz and gecen:
        sirali = sorted(gecen, key=lambda t: (t["kategori"], t["ad"]))
        veri = {"surum": 1, "sistemler": [temizle(t) for t in sirali]}
        with open(KATALOG_YOLU, "w", encoding="utf-8") as fh:
            json.dump(veri, fh, ensure_ascii=False, indent=2)
        print("")
        print("Yazildi: " + KATALOG_YOLU + " (" + str(len(sirali)) + " sistem)")

    dagilim = {}
    for t in gecen:
        dagilim[t["kategori"]] = dagilim.get(t["kategori"], 0) + 1
    print("")
    print("Kategori dagilimi:")
    for k in sorted(dagilim):
        print("  " + k + ": " + str(dagilim[k]))

    if args.kontrol:
        print("")
        print("Canli kontrol: " + str(args.kontrol) + " sistem")
        basarili = 0
        for t in gecen[:args.kontrol]:
            r = S.calistir_http(temizle(t), t.get("ornek", ""))
            if r.get("ok"):
                basarili += 1
            else:
                print("  [HATA] " + t["id"] + " :: " + str(r.get("hata")))
        print("  basarili: " + str(basarili) + "/" + str(args.kontrol))

    return 0


if __name__ == "__main__":
    sys.exit(main())

