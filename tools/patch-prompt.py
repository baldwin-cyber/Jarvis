"""SYSTEM_PROMPT blogunu server.py icinde degistirir (prompt.txt okunur)."""
import io
import re
import sys

server = r"C:\Users\WantaBlack\Desktop\Jarvis\app\server.py"
block_file = r"C:\Users\WantaBlack\Desktop\Jarvis\tools\_prompt_block.txt"

with io.open(server, "r", encoding="utf-8", newline="") as fh:
    src = fh.read()
with io.open(block_file, "r", encoding="utf-8", newline="") as fh:
    block = fh.read()

block = block.strip("\n")
m = re.search(r'SYSTEM_PROMPT = """.*?"""', src, re.S)
if not m:
    print("HATA: SYSTEM_PROMPT bulunamadi")
    sys.exit(1)
src = src[:m.start()] + block + src[m.end():]
with io.open(server, "w", encoding="utf-8", newline="") as fh:
    fh.write(src)
print("OK: eski=%d yeni=%d" % (m.end() - m.start(), len(block)))
