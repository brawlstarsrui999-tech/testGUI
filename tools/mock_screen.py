#!/usr/bin/env python3
"""Мок экрана: окно 27 слотов (generic_54: верх 0..70 + блок 126..221)
плюс плашка-заголовок в позиции, где её рисует клиент.

Нужен, чтобы ловить ошибки в координатах ДО запуска игры.
titleLabelX = 8, titleLabelY = 6, базовая линия = 13;
глиф height=24, ascent=20 -> верх на 6 + 7 - 20 = -7 (7 строк уходят вверх).
"""
import io, json, os, zipfile
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, "DonateShop-DarkFantasy-ResourcePack-1.21.11.zip")
OUT = os.path.join(ROOT, "resourcepack", "preview-title.png")


def main() -> None:
    zf = zipfile.ZipFile(ZIP)
    sheet = Image.open(io.BytesIO(zf.read(
        "assets/minecraft/textures/gui/container/generic_54.png"))).convert("RGBA")
    # глифы берём из ванильного default.json: он есть и работает при любом
    # заголовке (с font=donateshop:gui и без него)
    font = json.loads(zf.read("assets/minecraft/font/default.json"))
    glyphs = {}
    for prov in font["providers"]:
        if prov.get("type") != "bitmap":
            continue
        rel = prov["file"].split(":", 1)[1]          # textures/font/main.png
        path = "assets/donateshop/" + rel
        img = Image.open(io.BytesIO(zf.read(path))).convert("RGBA")
        scale = prov["height"] / img.height if prov["height"] != img.height else 1
        if prov["height"] != img.height:
            img = img.resize((round(img.width * scale), prov["height"]), Image.NEAREST)
        glyphs[prov["chars"][0]] = (img, prov["ascent"])

    def window_with(ch):
        screen = Image.new("RGBA", (176, 166), (0, 0, 0, 0))
        screen.paste(sheet.crop((0, 0, 176, 71)), (0, 0))
        screen.paste(sheet.crop((0, 126, 176, 222)), (0, 71))
        img, ascent = glyphs[ch]
        x0, y0 = 8, 6 + 7 - ascent          # как считает клиент
        visible = img.crop((0, max(0, -y0), img.width, img.height - max(0, -y0)))
        tmp = Image.new("RGBA", screen.size, (0, 0, 0, 0))
        tmp.alpha_composite(visible, (x0, max(0, y0)))
        clipped = Image.new("RGBA", screen.size, (0, 0, 0, 0))
        clipped.paste(tmp.crop((0, 0, 176, 166)), (0, 0))
        screen.alpha_composite(clipped)
        return screen

    ordered = [chr(0xE000 + i) for i in range(5)]
    pad = 10
    out = Image.new("RGBA", (176 * 5 + pad * 6, 166 + pad * 2), (24, 24, 28, 255))
    for i, ch in enumerate(ordered):
        out.alpha_composite(window_with(ch), (pad + i * (176 + pad), pad))
    out.resize((out.width * 2, out.height * 2), Image.NEAREST).save(OUT)
    print("saved", OUT, "glyphs:", [hex(ord(c)) for c in glyphs])


if __name__ == "__main__":
    main()
