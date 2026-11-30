#!/usr/bin/env python3
"""Три мини-пака для локализации «Не удалось загрузить ресурсы».

Ставятся ПО ОДНОМУ, чтобы понять, что именно клиент не переваривает:

  1. test-ok.zip     — кастомный namespace + простой bitmap-глиф 16x16
                       (height 16, ascent 12), как в официальных гайдах.
                       Если ошибка есть → клиент/пак в целом, не наш шрифт.
  2. test-ascii.zip  — добавляем существующему глифу '★' (U+2605) высоту 24
                       и ascent 20 (как у наших плашек). ascent == height-4,
                       то есть 20 vs 24 — проверка «большой глиф».
  3. test-wrap.zip   — плашка 176x24 под символом U+E000, как в основном паке.

Если падает только 3 (или 2+3) — проблема в размере/метриках глифа. Если 1 —
клиент не грузит кастомные шрифты вообще (тогда шрифтовой путь для этого
клиента закрыт, и остаётся плашка-подложка в текстуре окна).

Запуск: python3 tools/make_tests.py
"""
from __future__ import annotations

import io
import json
import os
import zipfile

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "resourcepack", "tests")

META = json.dumps({
    "pack": {
        "description": "DonateShop тест загрузки шрифта",
        "min_format": [65, 0],
        "max_format": [99, 0],
    }
}, ensure_ascii=False, indent=2).encode()


def png(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def glyph(size, fill, text=None) -> Image.Image:
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, size[0] - 1, size[1] - 1], fill=fill)
    if text:
        d.text((2, 2), text, fill=(255, 255, 255, 255))
    return img


def write(path: str, files: dict[str, bytes]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.mcmeta", META)
        for name, data in sorted(files.items()):
            zf.writestr(name, data)
    print(f"{path}: {os.path.getsize(path)} байт")
    for name in sorted(files):
        print("   ", name)


def main() -> None:
    # 1. простой глиф 16x16 в своём namespace
    write(os.path.join(OUT, "1-test-ok.zip"), {
        "assets/donateshop/font/test.json": json.dumps({"providers": [{
            "type": "bitmap", "file": "donateshop:textures/font/test.png",
            "height": 16, "ascent": 12, "chars": ["\ue100"],
        }]}, indent=2).encode(),
        "assets/donateshop/textures/font/test.png": png(glyph((16, 16), (120, 60, 200, 255))),
    })

    # 2. большой глиф 24 px: height 24 / ascent 20
    write(os.path.join(OUT, "2-test-big.zip"), {
        "assets/donateshop/font/test.json": json.dumps({"providers": [{
            "type": "bitmap", "file": "donateshop:textures/font/test.png",
            "height": 24, "ascent": 20, "chars": ["\ue101"],
        }]}, indent=2).encode(),
        "assets/donateshop/textures/font/test.png": png(glyph((24, 24), (200, 60, 120, 255))),
    })

    # 3. плашка 176x24 — как в основном паке
    banner = Image.new("RGBA", (176, 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(banner)
    d.rectangle([0, 7, 163, 23], fill=(90, 45, 150, 255), outline=(220, 200, 255, 255))
    d.text((8, 10), "TEST BANNER", fill=(255, 255, 255, 255))
    write(os.path.join(OUT, "3-test-wrap.zip"), {
        "assets/donateshop/font/test.json": json.dumps({"providers": [{
            "type": "bitmap", "file": "donateshop:textures/font/test.png",
            "height": 24, "ascent": 20, "chars": ["\ue102"],
        }]}, indent=2).encode(),
        "assets/donateshop/textures/font/test.png": png(banner),
    })


if __name__ == "__main__":
    main()
