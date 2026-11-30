#!/usr/bin/env python3
"""
Сборка ресурс-пака DonateShop • Dark Fantasy (Minecraft Java 1.21.11).

Один ZIP, который содержит ВСЁ:

  1. assets/minecraft/textures/gui/container/generic_54.png (256x256)
     Перекрашенная ванильная текстура контейнера. Окно на 27 слотов
     (Bukkit.createInventory) клиент рисует именно из неё: верх 0..70 плюс
     блок инвентаря с 126. Слоты в текстуре стоят по ванильным координатам
     (17/35/53, 71/89/107, инвентарь 139/157/175, хотбар 197; по X с 7),
     поэтому предметы попадают ровно в ячейки. Работает с любым jar.

  2. assets/donateshop/font/gui.json + assets/donateshop/textures/font/*.png
     Текстовые плашки в заголовке окна: глиф 176x24 (<= 256 px — лимит атласа
     шрифта), height 24 / ascent 20, символы U+E000..U+E004.
     Заголовок плагина ставит шрифт явно (Component.text(glyph).font(...)),
     поэтому глиф ищется в donateshop:gui, а не в ванильном default.
     space-провайдер U+E010 (-8 px) компенсирует titleLabelX = 8.

  ВАЖНО: assets/minecraft/font/default.json мы НЕ трогаем.
     Любая подмена ванильного шрифта (и «с нуля», и с include/*) у этого
     клиента заканчивалась ошибкой «Не удалось загрузить ресурсы», поэтому
     плашки живут только в своём пространстве имён donateshop:gui, а на случай
     если заголовок пришёл без font, в текстуру окна запечена плашка-подложка
     (её видно всегда, текст поверх неё рисует клиент).

Почему раньше «плашек не было»: сначала ZIP собирался вообще без шрифта, потом
шрифт лежал только в donateshop:gui — и если клиент его не находил, символ
рисовался пустотой (ни плашки, ни буквы-заглушки).

Запуск:  python3 tools/build_pack.py
"""
from __future__ import annotations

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
# ряды слотов контейнера (левый верхний угол спрайта 18x18) для каждого вида окна
CONTAINER_ROWS = {
    "generic_54": (17, 35, 53, 71, 89, 107),   # 54 слота, окно 27 берёт верхние 3
    "shulker_box": (17, 35, 53),               # шалкер: 27 слотов, своя текстура
    "dispenser": (83,),                        # раздатчик/дроппер: 9 слотов
}
CONTAINER_ROWS = CONTAINER_ROWS["generic_54"]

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


def build_container_sheet(title_text: str | None = None) -> Image.Image:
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

    # плашка-подложка под заголовок: видна всегда, даже без шрифта пака
    bx0, by0, bx1, by1 = 7, 3, 168, 16
    for y in range(by0, by1 + 1):
        t = (y - by0) / (by1 - by0)
        d.line([(bx0, y), (bx1, y)],
               fill=lerp(lerp((58, 32, 92), ACCENT, 0.22),
                         lerp((24, 12, 42), ACCENT, 0.08), t))
    d.rectangle([bx0, by0, bx1, by1], outline=(8, 4, 14))
    d.rectangle([bx0 + 1, by0 + 1, bx1 - 1, by1 - 1],
                outline=lerp(ACCENT, (255, 255, 255), 0.30))
    d.line([(bx0 + 2, by0 + 2), (bx1 - 2, by0 + 2)], fill=(206, 190, 255, 120))
    for gx in (bx0 + 3, bx1 - 5):
        d.rectangle([gx, by0 + 5, gx + 2, by0 + 9], fill=lerp(ACCENT, (255, 255, 255), 0.5))
        d.point((gx + 1, by0 + 4), fill=(255, 255, 255))
        d.point((gx + 1, by0 + 10), fill=lerp(ACCENT, (0, 0, 0), 0.5))

    # текст, запечённый в текстуру: виден без шрифта и без правок плагина
    # (клиент дорисует свой заголовок поверх — если он пустой, остаётся наш)
    if title_text:
        tw = len(title_text) * 6 - 1
        tx = bx0 + (bx1 - bx0 + 1 - tw) // 2
        ty = by0 + (by1 - by0 + 1 - 7) // 2
        draw_text(d, tx + 1, ty + 1, title_text, (24, 10, 42))
        draw_text(d, tx, ty, title_text, (240, 232, 255))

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
    for row_y in CONTAINER_ROWS:                    # слоты контейнера
        for col in range(9):
            img.paste(tile, (7 + 18 * col, row_y - 1))

    # разделитель между контейнером и инвентарём (ванильный: 124..138)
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


def build_container_variant(kind: str, title_text: str | None) -> Image.Image:
    """Своя перекрашенная текстура для ванильных контейнеров со своей PNG.

    generic_54  — сундук / бочка / любое окно плагина на 27 слотов;
    shulker_box — окно 27 слотов, но СВОЯ текстура (slot rows 18/36/54 + инвентарь);
    dispenser   — окно 9 слотов (slot row 84).
    """
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rows = {"generic_54": (17, 35, 53, 71, 89, 107),
            "shulker_box": (17, 35, 53),
            "dispenser": (83,)}[kind]
    panel_h = 222 if kind != "dispenser" else 166
    for y in range(panel_h):
        d.line([(0, y), (PANEL_W - 1, y)], fill=lerp(BG_TOP, BG_BOTTOM, y / (panel_h - 1)))
    bx0, by0, bx1, by1 = 7, 3, 168, 16
    for y in range(by0, by1 + 1):
        t = (y - by0) / (by1 - by0)
        d.line([(bx0, y), (bx1, y)],
               fill=lerp(lerp((58, 32, 92), ACCENT, 0.22),
                         lerp((24, 12, 42), ACCENT, 0.08), t))
    d.rectangle([bx0, by0, bx1, by1], outline=(8, 4, 14))
    d.rectangle([bx0 + 1, by0 + 1, bx1 - 1, by1 - 1], outline=lerp(ACCENT, (255, 255, 255), 0.30))
    d.rectangle([0, 0, PANEL_W - 1, panel_h - 1], outline=BORDER_OUT)
    d.rectangle([1, 1, PANEL_W - 2, panel_h - 2], outline=BORDER_MID)
    d.rectangle([2, 2, PANEL_W - 3, panel_h - 3], outline=BORDER_IN)
    d.rectangle([3, 3, PANEL_W - 4, panel_h - 4], outline=(18, 10, 32))
    if title_text:
        tw = len(title_text) * 6 - 1
        tx = bx0 + (bx1 - bx0 + 1 - tw) // 2
        ty = by0 + (by1 - by0 + 1 - 7) // 2
        draw_text(d, tx + 1, ty + 1, title_text, (24, 10, 42))
        draw_text(d, tx, ty, title_text, (240, 232, 255))
    tile = slot_tile()
    for row_y in rows:
        for col in range(9):
            img.paste(tile, (7 + 18 * col, row_y))
    if kind != "dispenser":
        for row_y in (139, 157, 175):
            for col in range(9):
                img.paste(tile, (7 + 18 * col, row_y))
        for col in range(9):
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


BANNER_H = 17          # видимая высота плашки на экране
GLYPH_H = 24           # высота глифа: height в gui.json
ASCENT = 20            # ascent = height - 4  ->  y0 = titleLabelY + 7 - ascent
TOP_PAD = GLYPH_H - BANNER_H  # 7 строк сверху обрезаются окном, рисуем ровно их


def build_menu_art(title: str, accent) -> Image.Image:
    """Плашка-заголовок: глиф 176x24, видимая часть — нижние 17 px.

    Клиент рисует название контейнера от левого края (titleLabelX = 8) на
    titleLabelY = 6, базовая линия = 6 + 7. При height = 24 / ascent = 20
    верх глифа уходит на -7, поэтому первые 7 строк прозрачные, а сама плашка
    занимает экранные y = 0..16 и x = 8..171 (ширина 164).
    """
    img = Image.new("RGBA", (176, GLYPH_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y0 = TOP_PAD                     # первая видимая строка
    x0, x1 = 0, 163                  # ширина плашки 164
    # заливка с градиентом акцента
    for y in range(y0 + 1, y0 + BANNER_H - 1):
        t = (y - y0) / (BANNER_H - 1)
        d.line([(x0 + 1, y), (x1 - 1, y)],
               fill=lerp(lerp((62, 34, 98), accent, 0.28),
                         lerp((24, 12, 42), accent, 0.10), t) + (255,))
    # рамка: тёмная внешняя + акцентная внутренняя
    d.rectangle([x0, y0, x1, y0 + BANNER_H - 1], outline=(10, 5, 18))
    d.rectangle([x0 + 1, y0 + 1, x1 - 1, y0 + BANNER_H - 2],
                outline=lerp(accent, (255, 255, 255), 0.32))
    d.line([(x0 + 2, y0 + 2), (x1 - 2, y0 + 2)], fill=(214, 200, 255, 140))
    # самоцветы по краям
    for gx in (x0 + 3, x1 - 5):
        d.rectangle([gx, y0 + 6, gx + 2, y0 + 10], fill=lerp(accent, (255, 255, 255), 0.55))
        d.point((gx + 1, y0 + 5), fill=(255, 255, 255))
        d.point((gx + 1, y0 + 11), fill=lerp(accent, (0, 0, 0), 0.5))
    # текст по центру плашки
    tw = len(title) * 6 - 1
    tx = x0 + (x1 - x0 + 1 - tw) // 2
    ty = y0 + (BANNER_H - 7) // 2
    draw_text(d, tx + 1, ty + 1, title, (24, 10, 42))          # тень
    draw_text(d, tx, ty, title, (240, 232, 255))               # сам текст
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
    import sys
    no_font = "--no-font" in sys.argv   # безопасный вариант: только окно, без шрифта
    font_only = "--font-only" in sys.argv  # только плашки-заголовки, сундук не трогаем
    baked = "DONATE SHOP" if "--title" not in sys.argv else None
    if "--no-title" in sys.argv:
        baked = None

    files: dict[str, bytes] = {}

    # ---- A: ванильный контейнер (работает всегда) ----
    sheet = build_container_sheet(baked if no_font else None)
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

    # ---- B: текстовые плашки в заголовке через свой шрифт ----
    providers = []
    preview = Image.new("RGBA", (176 * 5 + 32, 40), (40, 40, 44, 255))
    for idx, (name, (title, accent)) in enumerate(MENUS.items()):
        art = build_menu_art(title, accent)
        b = io.BytesIO()
        art.save(b, "PNG")
        files[f"assets/donateshop/textures/font/{name}.png"] = b.getvalue()
        providers.append({
            "type": "bitmap",
            "file": f"donateshop:textures/font/{name}.png",
            "height": GLYPH_H,
            "ascent": ASCENT,
            "chars": [chr(0xE000 + idx)],
        })
        preview.alpha_composite(art, (8 + idx * (176 + 6), 8))
    files["assets/donateshop/font/gui.json"] = json.dumps(
        {"providers": providers}, ensure_ascii=False, indent=2).encode()

    # файл для проверки шрифта: скопировать символ из него и вставить в чат игры.
    # Если в чате видна плашка — шрифт пака работает; в заголовке будет тоже.
    glyphs_txt = "".join(chr(0xE000 + i) for i in range(len(MENUS))) + "\n"
    files["glyph-copy.txt"] = glyphs_txt.encode()
    preview.save(os.path.join(SRC_DIR, "preview-font.png"))

    files["pack.png"] = _icon_bytes()

    meta = {
        "pack": {
            "description": ("DonateShop • Dark Fantasy GUI • только плашки в заголовке"
                            if font_only else
                            "DonateShop • Dark Fantasy GUI • окно + запечённый заголовок"
                            if no_font else
                            "DonateShop • Dark Fantasy GUI • окно + плашки в заголовке"),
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

    if no_font:
        # без шрифта: в паке только текстуры окон (эта связка уже загружалась)
        files = {k: v for k, v in files.items() if not k.endswith(("gui.json",)) and
                 "textures/font/" not in k and k != "glyph-copy.txt"}
        # у шалкера и раздатчика СВОИ ванильные текстуры -> свои надписи без шрифта
        files["assets/minecraft/textures/gui/container/shulker_box.png"] = _png(
            build_container_variant("shulker_box", "RANKS"))
        files["assets/minecraft/textures/gui/container/dispenser.png"] = _png(
            build_container_variant("dispenser", "ITEMS"))
    else:
        files["assets/optigui/gui/donateshop_main.json"] = json.dumps({
            "containers": ["minecraft:barrel", "minecraft:chest", "minecraft:trapped_chest"],
            "textures": {
                "minecraft:textures/gui/container/generic_54.png":
                    "donateshop:textures/gui/container/generic_54_donateshop.png",
            },
        }, ensure_ascii=False, indent=2).encode()
        # текстура для OptiGUI-правила (отдельная копия, чтобы не путать с ванильной)
        files["assets/donateshop/textures/gui/container/generic_54_donateshop.png"] = \
            files["assets/minecraft/textures/gui/container/generic_54.png"]

    if font_only:
        # только заголовки: окно/слоты остаются ванильными, плашка рисуется
        # поверх заголовка тем шрифтом, что пришёл в самом заголовке
        files = {k: v for k, v in files.items()
                 if k.startswith("assets/donateshop/") or k in ("pack.mcmeta", "pack.png", "glyph-copy.txt")}

    if font_only:
        target = ZIP_PATH.replace(".zip", "-TITLE.zip")
    elif no_font:
        target = ZIP_PATH.replace(".zip", "-SAFE.zip")
    else:
        target = ZIP_PATH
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


def _png(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _icon_bytes() -> bytes:
    # pack.png держим 64x64 (иконка пака, не глиф)
    b = io.BytesIO()
    build_icon().save(b, "PNG")
    return b.getvalue()


if __name__ == "__main__":
    main()
