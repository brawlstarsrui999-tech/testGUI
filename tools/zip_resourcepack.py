#!/usr/bin/env python3
"""Собирает DonateShop-DarkFantasy-ResourcePack-1.21.11.zip из папки resourcepack/.
pack.mcmeta должен лежать в КОРНЕ архива (частая причина «пак не грузится»)."""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "resourcepack")
ZIP = os.path.join(ROOT, "DonateShop-DarkFantasy-ResourcePack-1.21.11.zip")

with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
    for base, _dirs, files in os.walk(SRC):
        for fn in sorted(files):
            full = os.path.join(base, fn)
            zf.write(full, os.path.relpath(full, SRC).replace(os.sep, "/"))

with zipfile.ZipFile(ZIP) as zf:
    names = zf.namelist()
assert "pack.mcmeta" in names, names
print(f"{ZIP}: {os.path.getsize(ZIP)} байт, файлов: {len(names)}")
for n in names:
    print("  ", n)
