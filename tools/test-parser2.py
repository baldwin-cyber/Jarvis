import sys
sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
from server import ControlParser

def parse(text, chunk=1):
    p = ControlParser()
    out = []
    for i in range(0, len(text), chunk):
        out.extend(p.feed(text[i:i+chunk]))
    out.extend(p.flush())
    return out

CASES = [
    ("CMD etiketi",            '<CMD reason="x">dir</CMD>',                      "cmd"),
    ("WRITE etiketi",          '<WRITE path="a.py">print(1)</WRITE>',            "write"),
    ("Satir ici komut",        'Komut: `dir`',                                  "cmd"),
    ("Satir ici komut BUYUK",  'KOMUT: `dir /b`',                               "cmd"),
    ("Shell kod blogu",        '```bash\ndir\n```',                        "cmd"),
    ("Fence icinde WRITE",     '```bash\n<WRITE path="a.py">print(1)</WRITE>\n```', "write"),
    ("Fence icinde CMD",       '```bash\n<CMD reason="y">dir</CMD>\n```',   "cmd"),
    ("Normal metin",           'Merhaba nasilsin?',                              None),
]

ok = 0
for name, text, expect in CASES:
    evs = parse(text)
    kinds = [e["kind"] for e in evs if e["kind"] in ("cmd", "write")]
    got = kinds[0] if kinds else None
    good = (got == expect)
    ok += 1 if good else 0
    print(("GECTI " if good else "KALDI ") + name + " | beklenen=" + str(expect) + " got=" + str(got) + " | " + str([e for e in evs if e["kind"] in ("cmd","write")]))

# yarim etiket tutma
p = ControlParser()
p.feed('Komut: `dir')
held = p.buf
print(("GECTI " if held else "KALDI ") + "Yarim satir ici komut tamponda | buf=" + repr(held))

print("SONUC: %d/%d" % (ok, len(CASES)))
