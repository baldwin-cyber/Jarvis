"""Yakalanmis parcalarla parser dogrulama."""
import sys
sys.path.insert(0, r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app")
import server as S

chunks = ['Merhaba', '!', ' Ben', ' JAR', 'VIS', '.', ' On', 'iniz', 'i', ' y', 'ar', 'ay', 'acak', '.', '\n\n',
          'S', 'im', 'di', 'ki', ' kl', 'as', 'or', 'unu', 'z', 'de', 'ki', ' dos', 'y', 'alar', 'i', ' list',
          'el', 'iy', 'or', 'um', '.', '\n\n', '<', 'CMD', ' reason', '="', 'list', 'ele', '">', 'dir',
          '</', 'CMD', '>', '\n']

p = S.ControlParser()
ev = []
for c in chunks:
    ev.extend(p.feed(c))
ev.extend(p.flush())
cmds = [e for e in ev if e["kind"] in ("cmd", "write")]
txt = "".join(e["text"] for e in ev if e["kind"] == "token")
print("komut:", cmds)
print("metin:", repr(txt))
print("SONUC:", "GECTI" if cmds and "<CMD" not in txt else "KALDI")
