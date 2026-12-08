"""ControlParser birim testi - LLM gerekmez."""
import sys
sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

def run(chunks):
    p = S.ControlParser()
    events = []
    for c in chunks:
        events.extend(p.feed(c))
    events.extend(p.flush())
    return events

def check(name, chunks, want_cmd=None, want_text=None):
    ev = run(chunks)
    cmds = [e for e in ev if e["kind"] == "cmd"]
    wrs = [e for e in ev if e["kind"] == "write"]
    txt = "".join(e["text"] for e in ev if e["kind"] == "token")
    ok = True
    if want_cmd is not None:
        got = cmds[0]["command"] if cmds else None
        ok = ok and got == want_cmd
    if want_text is not None:
        ok = ok and want_text in txt
    print(("GECTI " if ok else "KALDI ") + name + " | metin=%r komut=%r" % (txt[:60], cmds))
    return ok

allok = True
allok &= check("tam etiket tek parca",
    ['<CMD reason="listele">dir C:\\</CMD>'], want_cmd="dir C:\\")
allok &= check("etiket iki parca",
    ['<CMD reason="listele">', 'dir C:\\</CMD>'], want_cmd="dir C:\\")
allok &= check("etiket uc parca",
    ['<CMD rea', 'son="listele">dir', ' C:\\</CMD>'], want_cmd="dir C:\\")
allok &= check("aciklama + etiket",
    ['Once bakayim.\n<CMD reason="x">', 'dir</CMD>'], want_cmd="dir",
    want_text="Once bakayim.")
allok &= check("WRITE iki parca",
    ['<WRITE path="games/a.py">print(1)', '</WRITE>'])
allok &= check("WRITE tam",
    ['<WRITE path="games/a.py">print(1)</WRITE>'])
allok &= check("normal metin dokunulmaz",
    ['Merhaba, nasilsin?'], want_text="Merhaba, nasilsin?")
allok &= check("etiket benzeri ama normal metin",
    ['5 < 6 ve 7 > 3', ' matematik'], want_text="matematik")
allok &= check("WRITE sonrasi normal metin",
    ['<WRITE path="x.py">k</WRITE>', 'Bitti.'], want_text="Bitti.")

print()
print("SONUC:", "TUM TESTLER GECTI" if allok else "HATA VAR")
