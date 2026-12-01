r"""Markdown -> HTML donusturucu (basit, bagimliliksiz).

    python tools\md2html.py <girdi.md> <cikti.html>

Desteklenen: basliklar, tablolar, listeler, blok alintilar, kod bloklari,
kalin/italik/satir ici kod, baglantilar, yatay cizgi.
"""
from __future__ import annotations

import html
import re
import sys

CSS = """
*{box-sizing:border-box}
body{margin:0;padding:40px 24px;background:#0f1115;color:#e6e8ee;
  font:15px/1.65 -apple-system,"Segoe UI",Roboto,sans-serif;}
wrap{max-width:980px;margin:0 auto;}
h1{font-size:30px;border-bottom:2px solid #2b3040;padding-bottom:14px;margin-top:0}
h2{font-size:22px;margin-top:40px;border-bottom:1px solid #2b3040;padding-bottom:8px;color:#8ab4f8}
h3{font-size:17px;margin-top:28px;color:#7dd3fc}
h4{font-size:15px;color:#c3c9d6}
p{margin:10px 0}
ul,ol{margin:10px 0 10px 22px;padding:0}
li{margin:4px 0}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:13.5px}
th,td{border:1px solid #2b3040;padding:8px 10px;text-align:left;vertical-align:top}
th{background:#171a21;color:#c3c9d6;font-weight:600}
tbody tr:nth-child(even){background:#12151b}
code{background:#1b1f28;color:#ffd479;padding:2px 6px;border-radius:5px;
  font-family:"Cascadia Code",Consolas,monospace;font-size:12.5px}
pre{background:#12151b;border:1px solid #2b3040;border-radius:9px;padding:14px;
  overflow-x:auto}
pre code{background:none;color:#d7dbe6;padding:0;font-size:12.5px;line-height:1.55}
blockquote{margin:14px 0;padding:10px 16px;border-left:3px solid #8ab4f8;
  background:#141821;color:#b9c0cf;border-radius:0 7px 7px 0}
hr{border:0;border-top:1px solid #2b3040;margin:32px 0}
a{color:#8ab4f8}
strong{color:#fff}
.meta{color:#7a8496;font-size:13px;margin-bottom:26px}
"""


def inline(text: str) -> str:
    out = html.escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', out)
    return out


def convert(md: str) -> str:
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # kod blogu
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = ' class="lang-%s"' % html.escape(lang) if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, html.escape("\n".join(buf))))
            continue

        # yatay cizgi
        if stripped in ("---", "***", "___"):
            out.append("<hr>")
            i += 1
            continue

        # baslik
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            lvl = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lvl, inline(m.group(2)), lvl))
            i += 1
            continue

        # tablo
        if ("|" in line and i + 1 < n and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1])):
            def cells(s):
                return [c.strip() for c in s.strip().strip("|").split("|")]
            head = cells(lines[i])
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(cells(lines[i]))
                i += 1
            t = ["<table><thead><tr>"]
            for h in head:
                t.append("<th>%s</th>" % inline(h))
            t.append("</tr></thead><tbody>")
            for r in rows:
                t.append("<tr>")
                for c in r:
                    t.append("<td>%s</td>" % inline(c))
                t.append("</tr>")
            t.append("</tbody></table>")
            out.append("".join(t))
            continue

        # blok alintisi
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % inline(" ".join(buf)))
            continue

        # listeler
        if re.match(r"^[-*]\s+", stripped):
            buf = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                buf.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join("<li>%s</li>" % inline(b) for b in buf) + "</ul>")
            continue
        if re.match(r"^\d+\.\s+", stripped):
            buf = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                buf.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join("<li>%s</li>" % inline(b) for b in buf) + "</ol>")
            continue

        # bos satir
        if not stripped:
            i += 1
            continue

        # paragraf
        buf = []
        while i < n and lines[i].strip() and not re.match(r"^(#{1,6}\s|```|>|[-*]\s|\d+\.\s|\|)", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append("<p>%s</p>" % inline(" ".join(buf)))
        else:
            i += 1

    return "\n".join(out)


def main() -> int:
    if len(sys.argv) < 3:
        print("kullanim: python tools\\md2html.py <girdi.md> <cikti.html>")
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "r", encoding="utf-8") as fh:
        md = fh.read()
    body = convert(md)
    title = "Jarvis - Gelistirme Raporu"
    html_out = ('<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>' + title + '</title><style>' + CSS + '</style></head>'
                '<body><div class="wrap">' + body + "</div></body></html>")
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(html_out)
    print("HTML yazildi: %s (%d karakter)" % (dst, len(html_out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
