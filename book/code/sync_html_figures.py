#!/usr/bin/env python3
"""Скопировать book/figures/ в book/out/figures/ для просмотра HTML-сборки.

Skribisto создаёт HTML в book/out/, но ссылки на рисунки в главах имеют вид
`figures/...` (относительно корня проекта book/). Это нужно WeasyPrint для PDF.
Браузер же открывает HTML из book/out/, поэтому для HTML нужна копия рисунков
в book/out/figures/. Pdf эту копию не использует.
"""
from __future__ import annotations

import shutil
from pathlib import Path

BOOK_ROOT = Path(__file__).resolve().parents[1]
SRC = BOOK_ROOT / "figures"
DST = BOOK_ROOT / "out" / "figures"


def main() -> None:
    if not SRC.is_dir():
        raise SystemExit(f"Нет каталога рисунков: {SRC}")
    DST.mkdir(parents=True, exist_ok=True)
    copied = 0
    for item in SRC.iterdir():
        if item.is_file():
            shutil.copy2(item, DST / item.name)
            copied += 1
    print(f"Скопировано {copied} файлов: {SRC} -> {DST}")


if __name__ == "__main__":
    main()
