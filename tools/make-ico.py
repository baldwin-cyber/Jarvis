import os
from PIL import Image

src = r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis-logo.png"
out = r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\assets\jarvis.ico"
os.makedirs(os.path.dirname(out), exist_ok=True)
img = Image.open(src).convert("RGBA")
print("kaynak boyut:", img.size)
# kare olmayan girdileri kirp (ortala)
w, h = img.size
if w != h:
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side))
img = img.resize((1024, 1024), Image.LANCZOS)
img.save(out, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("ico yazildi:", out, os.path.getsize(out), "bayt")
# 256px PNG de app dizinine
img.resize((256, 256), Image.LANCZOS).save(r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\assets\jarvis-icon-256.png")
print("256px png yazildi")