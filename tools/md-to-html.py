# -*- coding: utf-8 -*-
r"""Gelistirme raporunu Markdown -> HTML cevirir.

Kullanim:
  python tools/md-to-html.py

Girdi : Jarvis-Gelistirme-Raporu.md (masaustu kokunde)
Cikti: Jarvis-Gelistirme-Raporu.html (ayni klasor)

Yalnizca std kutuphane kullanir (pip yok). Markdown alt kumesi desteklenir:
basliklar, listeler, kod blogu, tablo, tirnak, kalin/italik, yatay cizgi, link.
"""
from __future__ import annotations

import html
import io
import os
import re
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UST = os.path.dirname(KOK)

CSS = """
:root { color-scheme: dark; }
body { background:#0d1117; color:#c9d1d9; font-family:'Segoe UI',system-ui,sans-serif;
       max-width:1100px; margin:0 auto; padding:32px 24px; line-height:1.65; }
h1 { border-bottom:2px solid #238636; padding-bottom:10px; }
h2 { border-bottom:1px solid #30363d; padding-bottom:6px; margin-top:34px; color:#58a6ff; }
h3 { color:#7ee787; margin-top:26px; }
code { background:#161b22; padding:2px 6px; border-radius:4px; font-size:13px;
       font-family:Consolas,monospace; color:#ffa657; }
pre { background:#161b22; border:1px solid #30363d; border-radius:8px; padding:14px;
      overflow-x:auto; }
pre code { background:none; padding:0; color:#c9d1d9; }
table { border-collapse:collapse; margin:16px 0; width:100%; font-size:14px; }
th, td { border:1px solid #30363d; padding:8px 10px; text-align:left; }
th { background:#161b22; color:#58a6ff; }
tr:nth-child(even) td { background:#11161d; }
blockquote { border-left:4px solid #30363d; margin:12px 0; padding:4px 14px;
             color:#8b949e; }
hr { border:none; border-top:1px solid #30363d; margin:28px 0; }
a { color:#58a6ff; }
ul, ol { padding-left:26px; }
em { color:#8b949e; }
"""


def _satir_isle(satir: str, listeler: list) -> str:
    """Satiri HTML'e cevirir; blok etiketleri dondurur."""
    return satir


def cevir(md: str) -> str:
    satirlar = md.split(chr(10))
    cikti = []
    i = 0
    kod_blok = False
    liste_tipi = None
    while i < len(satirlar):
        s = satirlar[i]
        # --- kod blogu ---
        if s.strip().startswith("```"):
            if kod_blok:
                cikti.append("</code></pre>")
                kod_blok = False
            else:
                cikti.append("<pre><code>")
                kod_blok = True
            i += 1
            continue
        if kod_blok:
            cikti.append(html.escape(s))
            i += 1
            continue
        # --- tablo ---
        if s.strip().startswith("|") and i + 1 < len(satirlar) \
                and re.match(r"^\s*\|[\s:|-]+\|\s*$", satirlar[i + 1]):
            basliklar = [x.strip() for x in s.strip().strip("|").split("|")]
            i += 2
            cikti.append("<table>")
            cikti.append("<tr>" + "".join("<th>" + _ic(h) + "</th>" for h in basliklar) + "</tr>")
            while i < len(satirlar) and satirlar[i].strip().startswith("|"):
                hucreler = [x.strip() for x in satirlar[i].strip().strip("|").split("|")]
                cikti.append("<tr>" + "".join("<td>" + _ic(h) + "</td>" for h in hucreler) + "</tr>")
                i += 1
            cikti.append("</table>")
            continue
        # --- yatay cizgi ---
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", s):
            cikti.append("<hr>")
            i += 1
            continue
        # --- baslik ---
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            seviye = len(m.group(1))
            cikti.append("<h" + str(seviye) + ">" + _ic(m.group(2)) + "</h" + str(seviye) + ">")
            i += 1
            continue
        # --- tirnak ---
        if s.strip().startswith("> "):
            cikti.append("<blockquote>" + _ic(s.strip()[2:]) + "</blockquote>")
            i += 1
            continue
        # --- listeler ---
        m = re.match(r"^(\s*)([-*+])\s+(.*)$", s)
        if m:
            if liste_tipi != "ul":
                if liste_tipi:
                    cikti.append("</ul>")
                cikti.append("<ul>")
                liste_tipi = "ul"
            cikti.append("<li>" + _ic(m.group(3)) + "</li>")
            i += 1
            continue
        m = re.match(r"^(\s*)(\d+)\.\s+(.*)$", s)
        if m:
            if liste_tipi != "ol":
                if liste_tipi:
                    cikti.append("</ul>")
                cikti.append("<ol>")
                liste_tipi = "ol"
            cikti.append("<li>" + _ic(m.group(3)) + "</li>")
            i += 1
            continue
        if liste_tipi:
            cikti.append("</ul>")
            liste_tipi = None
        if not s.strip():
            i += 1
            continue
        cikti.append("<p>" + _ic(s) + "</p>")
        i += 1
    if liste_tipi:
        cikti.append("</ul>")
    if kod_blok:
        cikti.append("</code></pre>")
    return chr(10).join(cikti)


def _ic(metin: str) -> str:
    """Satir ici bicimlendirme: kod, kalin, italik, link."""
    s = html.escape(metin)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    return s


def main() -> int:
    md_yol = os.path.join(UST, "Jarvis-Gelistirme-Raporu.md")
    html_yol = os.path.join(UST, "Jarvis-Gelistirme-Raporu.html")
    if not os.path.isfile(md_yol):
        print("HATA: rapor bulunamadi: " + md_yol)
        return 1
    with io.open(md_yol, "r", encoding="utf-8") as fh:
        md = fh.read()
    govde = cevir(md)
    sayfa = ("<!DOCTYPE html><html lang=\"tr\"><head><meta charset=\"utf-8\"/>"
             "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"/>"
             "<title>Jarvis - Gelistirme Raporu</title><style>" + CSS + "</style>"
             "</head><body>" + govde + "</body></html>")
    with io.open(html_yol, "w", encoding="utf-8") as fh:
        fh.write(sayfa)
    print("HTML rapor yazildi: " + html_yol + " (" + str(len(sayfa)) + " bayt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())