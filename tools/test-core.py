"""Guvenlik katmani ve sozdizimi testi."""
import sys
import os

APP = r"C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\app"
sys.path.insert(0, APP)

import safety

CASES = [
    ("dir", "safe"),
    ("echo merhaba", "safe"),
    ("git status", "safe"),
    ("python game.py", "warn"),
    ("mkdir games", "warn"),
    ("del C:\\Windows\\System32\\config", "blocked"),
    ("Remove-Item C:\\test.txt", "blocked"),
    ("reg delete HKLM\\SOFTWARE", "blocked"),
    ("Start-Process notepad -Verb RunAs", "blocked"),
    ("rd /s /q C:\\Users", "blocked"),
    ("cipher /w:C:\\x", "blocked"),
    ("shutdown /s", "blocked"),
    ("vssadmin delete shadows", "blocked"),
]

print("=== Guvenlik siniflandirma testi ===")
passed = 0
for cmd, expected in CASES:
    risk, why = safety.classify(cmd)
    ok = risk == expected
    passed += 1 if ok else 0
    print(f"  {'OK ' if ok else 'FAIL'}  {cmd[:42]:42} -> {risk:8} ({why[:44]})")

print(f"  Sonuc: {passed}/{len(CASES)} dogru")

print("=== Yol korumasi testi ===")
ws = safety.WORKSPACE
inside = safety.path_allowed(os.path.join(ws, "games", "main.py"))
outside = safety.path_allowed(r"C:\\Users\\WantaBlack\\Masaustu_Arsivi\\2026-12-08\\Windows\system.ini")
sysdir = safety.path_allowed(r"C:\\Windows\\System32\\drivers\\etc\\hosts")
print(f"  workspace ici izin   : {inside} (beklenen True)")
print(f"  workspace disi izin  : {outside} (beklenen False)")
print(f"  sistem dosyasi izin  : {sysdir} (beklenen False)")

print("=== Bellek (SQLite) testi ===")
from memory import Memory
# Test veritabani gecici klasorde tutulur; kanonik data/ klasoru
# yalnizca gercek kullanim icindir.
_TEST_DB = os.path.join(os.environ.get("TEMP", "."), "jarvis_test_mem.db")
if os.path.exists(_TEST_DB):
    os.remove(_TEST_DB)
mem = Memory(_TEST_DB)
mem.add_message("user", "Jarvis Python ile oyun yapabilir mi?")
mem.add_message("assistant", "Evet, Pygame ile yapabilir.")
mem.add_message("user", "3D orb nasil yapilir?")
hits = mem.search("Pygame")
print(f"  arama sonucu: {len(hits)} kayit, ilk: {hits[0]['content'][:48] if hits else '-'}")
print(f"  istatistik: {mem.stats()}")
mem.conn.close()
os.remove(_TEST_DB)
print("  test veritabani temizlendi")
