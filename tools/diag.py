import sys, re
sys.path.insert(0, r"C:\Users\WantaBlack\Desktop\Jarvis\app")
import server as S

print("CMD_RE.pattern  :", repr(S.CMD_RE.pattern))
print("WRITE_RE.pattern:", repr(S.WRITE_RE.pattern))
print("SHELL_RE.pattern:", repr(S.SHELL_RE.pattern))

t = '<CMD reason="x">dir</CMD>'
print("CMD_RE.search:", S.CMD_RE.search(t))
t2 = '<WRITE path="a.py">print(1)</WRITE>'
print("WRITE_RE.search:", S.WRITE_RE.search(t2))
t3 = 'Komut: `dir`'
print("INLINE.search:", S.INLINE_CMD_RE.search(t3))

p = S.ControlParser()
evs = []
for ch in t:
    evs.extend(p.feed(ch))
evs.extend(p.flush())
print("EVENTS:", evs)
