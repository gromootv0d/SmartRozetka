"""Генерация иконки для трея — батарейка с цветовой индикацией."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw


def ico_path() -> Optional[str]:
    """Путь к assets/icon.ico — работает и в .exe (PyInstaller), и из исходников.

    Возвращает None, если файл не найден.
    """
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    candidate = base / "assets" / "icon.ico"
    return str(candidate) if candidate.exists() else None


def make_icon(percent: int = -1, plug_on: Optional[bool] = None, enabled: bool = True) -> Image.Image:
    """Рисует иконку батарейки 64x64.

    Цвет заливки: зелёный (заряжаем), серый (выключен контроль),
    красный (мало), иначе синий. Заполнение по проценту.
    """
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Корпус батарейки (горизонтальный)
    body = (8, 20, 52, 44)
    cap = (52, 27, 58, 37)
    d.rectangle(body, outline=(230, 230, 230, 255), width=3)
    d.rectangle(cap, fill=(230, 230, 230, 255))

    if not enabled:
        fill = (140, 140, 140, 255)
    elif plug_on:
        fill = (60, 200, 90, 255)        # заряжаем — зелёный
    elif percent >= 0 and percent <= 25:
        fill = (230, 70, 70, 255)        # мало — красный
    else:
        fill = (70, 150, 240, 255)       # норма — синий

    # Уровень заполнения
    inner_left, inner_top, inner_right, inner_bottom = 11, 23, 49, 41
    frac = 1.0 if percent < 0 else max(0.0, min(1.0, percent / 100.0))
    width = int((inner_right - inner_left) * frac)
    if width > 0:
        d.rectangle((inner_left, inner_top, inner_left + width, inner_bottom), fill=fill)

    return img
