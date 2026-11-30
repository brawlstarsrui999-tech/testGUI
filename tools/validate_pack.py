#!/usr/bin/env python3
"""Проверка ресурс-пака по правилам клиента (без запуска игры).

Ловит ровно те ошибки, из-за которых Minecraft пишет
«Не удалось загрузить ресурсы» или молча не рисует глиф:

  * нет pack.mcmeta в корне / битый JSON;
  * pack_format вне диапазона игры;
  * JSON с BOM или битой кодировкой;
  * font-провайдер без обязательных полей, ascent > height, плейсхолдер
    символа (U+FFFD) вместо настоящего codepoint;
  * глиф больше 256x256 (лимит атласа шрифта);
  * ссылка на текстуру, которой нет в паке;
  * default.json без ванильных include/* — замена ванильного шрифта вместо
    мержа (частая причина «не удалось загрузить ресурсы»).

Запуск: python3 tools/validate_pack.py [путь-к-zip]
"""
from __future__ import annotations

import io
import json
import os
import sys
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ZIP = os.path.join(ROOT, "DonateShop-DarkFantasy-ResourcePack-1.21.11.zip")

VANILLA_INCLUDES = ("minecraft:include/space", "minecraft:include/default", "minecraft:include/unifont")
PROVIDER_TYPES = {"bitmap", "space", "ttf", "unihex", "reference", "legacy_unicode"}


def fail(errors: list[str], msg: str) -> None:
    errors.append(msg)


def first_int(value):
    """min_format/max_format бывают [major, minor] или одним числом."""
    if isinstance(value, int):
        return value
    if isinstance(value, list) and value and isinstance(value[0], int):
        return value[0]
    return None


def check_json(zf: zipfile.ZipFile, name: str, errors: list[str]):
    raw = zf.read(name)
    if raw.startswith(b"\xef\xbb\xbf"):
        fail(errors, f"{name}: начинается с BOM — клиент не примет такой JSON")
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        fail(errors, f"{name}: не UTF-8 ({e})")
        return None
    if "\ufffd" in text:
        fail(errors, f"{name}: содержит U+FFFD (битый символ) — codepoint потерялся")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        fail(errors, f"{name}: битый JSON — {e}")
        return None


def check_font(zf: zipfile.ZipFile, name: str, data, errors: list[str], warn: list[str]) -> None:
    if not isinstance(data, dict) or "providers" not in data:
        fail(errors, f"{name}: нет ключа providers")
        return
    if name == "assets/minecraft/font/default.json":
        ids = {p.get("id") for p in data["providers"] if p.get("type") == "reference"}
        missing = [i for i in VANILLA_INCLUDES if i not in ids]
        if missing:
            fail(errors, f"{name}: нет ванильных reference-провайдеров {missing} — "
                         "шрифт заменён вместо мержа, клиент не загрузит ресурсы")

    seen: set[str] = set()
    for i, prov in enumerate(data["providers"]):
        where = f"{name}#providers[{i}]"
        ptype = prov.get("type")
        if ptype not in PROVIDER_TYPES:
            fail(errors, f"{where}: неизвестный type={ptype!r}")
            continue
        if ptype == "reference":
            if not prov.get("id"):
                fail(errors, f"{where}: reference без id")
            continue
        if ptype == "space":
            adv = prov.get("advances")
            if not isinstance(adv, dict) or not adv:
                fail(errors, f"{where}: space без advances")
            continue
        if ptype != "bitmap":
            continue
        for key in ("file", "ascent", "height", "chars"):
            if key not in prov:
                fail(errors, f"{where}: bitmap без поля {key}")
        chars = prov.get("chars") or []
        ascent, height = prov.get("ascent"), prov.get("height")
        if isinstance(ascent, int) and isinstance(height, int) and ascent > height:
            fail(errors, f"{where}: ascent {ascent} > height {height} — шрифт не загрузится")
        if not chars:
            fail(errors, f"{where}: пустой chars")
        for row in chars:
            for ch in row:
                if ch == "\ufffd":
                    fail(errors, f"{where}: символ U+FFFD вместо codepoint")
                if ch in seen:
                    fail(errors, f"{where}: символ U+{ord(ch):04X} объявлен дважды")
                seen.add(ch)
                if not (0xE000 <= ord(ch) <= 0xF8FF or 0x100 <= ord(ch)):
                    warn.append(f"{where}: символ U+{ord(ch):04X} вне Private Use Area — "
                                "может конфликтовать с ванильным текстом")

        file = prov.get("file", "")
        if ":" not in file:
            fail(errors, f"{where}: file без namespace ({file})")
            continue
        ns, rel = file.split(":", 1)
        tex = f"assets/{ns}/{rel}"
        if not tex.endswith(".png"):
            tex += ".png"
        if tex not in zf.namelist():
            fail(errors, f"{where}: нет текстуры {tex}")
            continue
        img = Image.open(io.BytesIO(zf.read(tex)))
        if img.size[0] > 256 or img.size[1] > 256:
            fail(errors, f"{where}: глиф {img.size[0]}x{img.size[1]} > 256x256 "
                         f"(атлас шрифта) — глиф не отрисуется")
        if img.mode not in ("RGBA", "LA", "P"):
            warn.append(f"{where}: {tex} без альфа-канала ({img.mode})")


def check(zip_path: str) -> int:
    errors: list[str] = []
    warn: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if "pack.mcmeta" not in names:
            fail(errors, "pack.mcmeta не в корне архива")
        else:
            meta = check_json(zf, "pack.mcmeta", errors)
            if isinstance(meta, dict):
                pack = meta.get("pack", {})
                lo = first_int(pack.get("min_format", pack.get("pack_format")))
                hi = first_int(pack.get("max_format", pack.get("pack_format")))
                if lo is None or hi is None:
                    fail(errors, "pack.mcmeta: нет min_format/max_format/pack_format")
                else:
                    if lo > hi:
                        fail(errors, f"pack.mcmeta: min_format {lo} > max_format {hi}")
                    if hi < 65:
                        fail(errors, f"pack.mcmeta: max_format {hi} < 65 — на 1.21.11 пак "
                                     "помечается несовместимым")
        for n in names:
            if n.endswith(".json"):
                data = check_json(zf, n, errors)
                if data is not None and "/font/" in n:
                    check_font(zf, n, data, errors, warn)
        for n in names:
            if not n.endswith(".png"):
                continue
            img = Image.open(io.BytesIO(zf.read(n)))
            if n.startswith("assets/") and img.size[0] > 256 and img.size[1] > 256:
                fail(errors, f"{n}: {img.size[0]}x{img.size[1]} — больше лимита клиента")

    for w in warn:
        print("  ПРЕДУПРЕЖДЕНИЕ:", w)
    if errors:
        print(f"ОШИБКИ ({len(errors)}):")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK: {os.path.basename(zip_path)} — {len(names)} файлов, ошибок нет")
    return 0


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ZIP
    raise SystemExit(check(path))


if __name__ == "__main__":
    main()
