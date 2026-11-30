#!/usr/bin/env python3
"""
Сборка исправленного ресурс-пака DonateShop • Dark Fantasy.

Два независимых варианта:

  A) container-gui (по умолчанию)
     Перекрашивает ВАНИЛЬНУЮ текстуру контейнера
     assets/minecraft/textures/gui/container/generic_54.png (256x256).
     Грузится без OptiFine, без ItemsAdder, без шрифта и работает с ЛЮБОЙ
     версией плагина: окно 27 слотов (Bukkit/GUI-плагины) использует именно
     эту текстуру. Слоты перерисовываются ровно там, где их рисует клиент
     (интерьер 18x18, шаг 18, x = 8 + 18*i, y = 18 / 36 / 54,
     инвентарь 84 / 102 / 120, хотбар 142).

  B) font (--with-font)
     Мини-иконки в заголовке окна через свой шрифт donateshop:gui.
     Работает только если плагин ставит шрифт явно (Key.key(...)),
     как в текущем jar. Глиф <= 256x256 (это был баг старого пака: 271x117).

Запуск:
    python3 tools/build_pack.py
    python3 tools/build_pack.py --with-font
"""
from __future__ import annotations

import argparse
import io
import json
import os
import zipfile
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "resourcepack")
ZIP_PATH = os.path.join(ROOT, "DonateShop-DarkFantasy-ResourcePack-1.21.11.zip")

W, H = 256, 256
PANEL_W, PANEL_H = 176, 222  # текстура контейнера: 54 слота; окно 27 = верх 0..70 + низ 126..221

# --------------------------------------------------------------- палитра
SLOT_IN = (58, 42, 80)
SLOT_IN_HI = (74, 54, 100)
SLOT_IN_LO = (44, 31, 62)
SLOT_LINE_HI = (150, 108, 205)
SLOT_LINE = (96, 66, 138)
SLOT_LINE_LO = (34, 21, 50)
SLOT_HI = (255, 255, 255)
SLOT_SH = (55, 55, 55)

BG_TOP = (30, 18, 48)
BG_BOTTOM = (15, 9, 26)
BORDER_OUT = (5, 3, 9)
BORDER_MID = (30, 17, 48)
BORDER_IN = (96, 56, 146)
PANEL_DIV = (20, 11, 35)

ACCENT = (168, 85, 247)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def slot_tile() -> Image.Image:
    """18x18 слот в стиле Dark Fantasy: тёмно-фиолетовая впадина + рамка."""
    t = Image.new("RGB", (18, 18), SLOT_IN)
    d = ImageDraw.Draw(t)
    # внутренняя впадина с мягким вертикальным градиентом
    for y in range(1, 17):
        col = lerp(SLOT_IN_HI, SLOT_IN_LO, (y - 1) / 15)
        d.line([(1, y), (16, y)], fill=col)
    # рамка: светлая сверху/слева, тёмная снизу/справа (как у ванильного слота)
    d.line([(0, 0), (17, 0)], fill=SLOT_SH)
    d.line([(0, 0), (0, 17)], fill=SLOT_SH)
    d.line([(1, 1), (16, 1)], fill=SLOT_LINE_HI)
    d.line([(1, 1), (1, 16)], fill=SLOT_LINE_HI)
    d.line([(2, 2), (15, 2)], fill=SLOT_LINE)
    d.line([(2, 2), (2, 15)], fill=SLOT_LINE)
    d.line([(1, 17), (17, 17)], fill=SLOT_LINE)
    d.line([(17, 1), (17, 17)], fill=SLOT_LINE)
    d.line([(0, 17), (1, 17)], fill=SLOT_SH)
    d.line([(17, 0), (17, 1)], fill=SLOT_SH)
    return t


def build_container_sheet() -> Image.Image:
    """Текстура контейнера по ВАНИЛЬНЫМ координатам (иначе блоки уедут).

    Клиент рисует окно из двух кусков одной текстуры:
      * верх  — (0..imageHeight-94)  -> у 27-слотового окна это y 0..71;
      * низ   — (126..221) со сдвигом -> инвентарь игрока и хотбар.
    Поэтому слоты ставим ровно там, где они у ванилы:
      17 / 35 / 53     — 3 ряда контейнера (видны в окне 27 слотов);
      71 / 89 / 107    — ещё 3 ряда (для сундуков на 54 слота);
      139 / 157 / 175  — инвентарь игрока;
      197              — хотбар;
    по X слоты начинаются с 7 (18x18 спрайт), предмет — с 8.
    """
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # фон панели 176x222 (27 слотов = 166, сундук 54 = 222)
    for y in range(PANEL_H):
        img.paste(Image.new("RGB", (PANEL_W, 1), lerp(BG_TOP, BG_BOTTOM, y / (PANEL_H - 1))), (0, y))

    # подсветка шапки — под заголовком клиента
    for y in range(4, 16):
        d.line([(4, y), (PANEL_W - 5, y)], fill=lerp(BG_TOP, ACCENT, 0.26 * (1 - (y - 4) / 11)))

    # рамка
    d.rectangle([0, 0, PANEL_W - 1, PANEL_H - 1], outline=BORDER_OUT)
    d.rectangle([1, 1, PANEL_W - 2, PANEL_H - 2], outline=BORDER_MID)
    d.rectangle([2, 2, PANEL_W - 3, PANEL_H - 3], outline=BORDER_IN)
    d.rectangle([3, 3, PANEL_W - 4, PANEL_H - 4], outline=(18, 10, 32))
    for cx, cy in ((4, 4), (PANEL_W - 12, 4), (4, PANEL_H - 12), (PANEL_W - 12, PANEL_H - 12)):
        d.rectangle([cx, cy, cx + 7, cy + 7], fill=(10, 5, 18))
        d.rectangle([cx + 1, cy + 1, cx + 6, cy + 6], fill=ACCENT)
        d.point((cx + 2, cy + 2), fill=(226, 205, 255))
        d.point((cx + 6, cy + 6), fill=(70, 30, 118))

    tile = slot_tile()
    for row in range(6):                            # слоты контейнера
        for col in range(9):
            img.paste(tile, (7 + 18 * col, 17 + 18 * row))

    # разделитель между контейнером и инвентарём (ванильный: 124..139)
    d.rectangle([4, 124, PANEL_W - 5, 138], fill=PANEL_DIV)
    for x in range(5, PANEL_W - 5):
        d.point((x, 124), fill=(78, 45, 118))
        d.point((x, 126), fill=(52, 30, 82))
        d.point((x, 138), fill=(8, 4, 16))

    for row_y in (139, 157, 175):                   # инвентарь игрока
        for col in range(9):
            img.paste(tile, (7 + 18 * col, row_y))
    for col in range(9):                            # хотбар
        img.paste(tile, (7 + 18 * col, 197))
    return img


def preview_27slot(sheet: Image.Image) -> Image.Image:
    """Как выглядит окно 27 слотов: верх 0..71 + блок инвентаря 126..221."""
    top = sheet.crop((0, 0, PANEL_W, 71))
    bottom = sheet.crop((0, 126, PANEL_W, 222))
    out = Image.new("RGBA", (PANEL_W, 71 + bottom.height))
    out.paste(top, (0, 0))
    out.paste(bottom, (0, 71))
    return out


# ------------------------------------------------------------------ шрифт
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "11110", "10001", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "11110", "10000", "10000", "10000", "11111"),
    "F": ("11111", "10000", "11110", "10000", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "11111", "10001", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    " ": ("00000",) * 7,
}


def draw_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, color) -> None:
    for ch in text.upper():
        rows = FONT.get(ch, FONT[" "])
        for ry, row in enumerate(rows):
            for rx, b in enumerate(row):
                if b == "1":
                    draw.point((x + rx, y + ry), fill=color)
        x += 6


def build_menu_art(title: str, accent) -> Image.Image:
    """Иконка-заголовок: плашка 176x24 (<=256 px) без запечённого текста клиента."""
    img = Image.new("RGBA", (176, 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(3, 21):
        d.line([(8, y), (167, y)], fill=lerp(lerp((58, 30, 92), accent, 0.25),
                                             (26, 13, 44), (y - 3) / 17) + (255,))
    d.rectangle([8, 3, 167, 20], outline=lerp(accent, (255, 255, 255), 0.35))
    d.rectangle([7, 2, 168, 21], outline=(10, 5, 18))
    d.line([(9, 4), (166, 4)], fill=(205, 190, 255, 150))
    for gx in (3, 169):
        d.rectangle([gx, 9, gx + 3, 13], fill=lerp(accent, (255, 255, 255), 0.5))
    tx = 8 + (160 - (len(title) * 6 - 1)) // 2
    draw_text(d, tx, 8, title, (237, 228, 255))
    return img


MENUS = {
    "main": ("DONATE SHOP", (168, 85, 247)),
    "ranks": ("RANKS", (203, 163, 80)),
    "durations": ("DURATION", (139, 92, 246)),
    "items": ("ITEMS", (56, 189, 248)),
    "confirm": ("CONFIRM", (52, 211, 153)),
}


def build_icon() -> Image.Image:
    icon = Image.new("RGBA", (64, 64), (20, 11, 34, 255))
    d = ImageDraw.Draw(icon)
    d.rectangle([0, 0, 63, 63], outline=(5, 3, 9))
    d.rectangle([2, 2, 61, 61], outline=BORDER_IN)
    tile = slot_tile()
    for row in range(2):
        for col in range(2):
            icon.alpha_composite(tile.convert("RGBA"), (10 + 20 * col, 24 + 20 * row))
    gem = [".####.", "#OWWO#", "#OXXO#", "#OWWO#", ".####."]
    ox, oy = 23, 6
    for ry, row in enumerate(gem):
        for rx, ch in enumerate(row):
            if ch == ".":
                continue
            color = {"#": (58, 30, 92), "O": ACCENT, "W": (196, 160, 255), "X": (255, 255, 255)}[ch]
            d.point((ox + rx, oy + ry), fill=color)
    return icon


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-font", action="store_true",
                    help="дополнительно положить мини-иконки в заголовок (нужен jar, "
                         "который ставит шрифт явно)")
    args = ap.parse_args()

    files: dict[str, bytes] = {}

    # ---- A: ванильный контейнер (работает всегда) ----
    sheet = build_container_sheet()
    buf = io.BytesIO()
    sheet.save(buf, "PNG")
    files["assets/minecraft/textures/gui/container/generic_54.png"] = buf.getvalue()
    sheet.save(os.path.join(SRC_DIR, "preview-container.png"))
    preview_27slot(sheet).resize((PANEL_W * 2, 166 * 2), Image.NEAREST).save(
        os.path.join(SRC_DIR, "preview-27slot.png"))

    # слот как спрайт — чтобы окна, которые берут slot.png, тоже были в стиле
    buf_slot = io.BytesIO()
    slot_tile().resize((18, 18), Image.NEAREST).save(buf_slot, "PNG")
    files["assets/minecraft/textures/gui/sprites/container/slot.png"] = buf_slot.getvalue()

    # ---- B: иконки-заголовки через свой шрифт ----
    if args.with_font:
        providers = [{"type": "space", "advances": {"\ue010": -8}}]
        preview = Image.new("RGBA", (176 * 5 + 32, 40), (40, 40, 44, 255))
        for idx, (name, (title, accent)) in enumerate(MENUS.items()):
            art = build_menu_art(title, accent)
            b = io.BytesIO()
            art.save(b, "PNG")
            files[f"assets/donateshop/textures/font/{name}.png"] = b.getvalue()
            providers.append({
                "type": "bitmap",
                "file": f"donateshop:textures/font/{name}.png",
                "height": 24,
                "ascent": 20,
                "chars": [chr(0xE000 + idx)],
            })
            preview.alpha_composite(art, (8 + idx * (176 + 6), 8))
        files["assets/donateshop/font/gui.json"] = json.dumps(
            {"providers": providers}, ensure_ascii=False, indent=2).encode()
        preview.save(os.path.join(SRC_DIR, "preview-font.png"))

    files["pack.png"] = _icon_bytes()

    meta = {
        "pack": {
            "description": "DonateShop • Dark Fantasy GUI • фикс: ванильная текстура контейнера"
                           + (" + иконки-заголовки" if args.with_font else ""),
            "min_format": [65, 0],
            "max_format": [99, 0],
        }
    }
    files["pack.mcmeta"] = json.dumps(meta, ensure_ascii=False, indent=2).encode()

    # ---- сохраняем распакованный вид + ZIP (pack.mcmeta строго в корне) ----
    for rel, data in files.items():
        full = os.path.join(SRC_DIR, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(data)

    target = ZIP_PATH if not args.with_font else ZIP_PATH.replace(".zip", "-FONT.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, data in sorted(files.items()):
            zf.writestr(rel, data)
    with zipfile.ZipFile(target) as zf:
        names = zf.namelist()
        assert "pack.mcmeta" in names, names
        for n in names:
            if n.endswith(".png") and n != "pack.png":
                im = Image.open(io.BytesIO(zf.read(n)))
                assert im.size[0] <= 256 and im.size[1] <= 256, (n, im.size)
    print(f"{target}: {os.path.getsize(target)} байт, файлов {len(names)}")
    for n in names:
        print("  ", n)


def _icon_bytes() -> bytes:
    # pack.png держим 64x64 (иконка пака, не глиф)
    b = io.BytesIO()
    build_icon().save(b, "PNG")
    return b.getvalue()


if __name__ == "__main__":
    main()
