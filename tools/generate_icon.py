"""Генерирует assets/icon.ico — батарейка с молнией (умная зарядка).

Запуск:  python tools/generate_icon.py
Рисуем в большом масштабе и уменьшаем — так края получаются гладкими.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icon.ico"

SCALE = 16          # супер-сэмплинг для гладких краёв
BASE = 256          # итоговый «логический» размер
S = BASE * SCALE

GREEN = (54, 199, 88, 255)
GREEN_DARK = (38, 160, 68, 255)
WHITE = (245, 247, 250, 255)
OUTLINE = (33, 41, 54, 255)
BG = (24, 120, 230, 255)        # синяя «плашка» под батарейкой
BOLT = (255, 214, 64, 255)      # жёлтая молния


def rounded(draw, box, radius, **kw):
    draw.rounded_rectangle(box, radius=radius, **kw)


def render() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Фоновая плашка со скруглением
    pad = 10 * SCALE
    rounded(d, (pad, pad, S - pad, S - pad), radius=48 * SCALE, fill=BG)

    # Корпус батарейки (горизонтальный), по центру плашки
    bx0, by0, bx1, by1 = 52 * SCALE, 92 * SCALE, 188 * SCALE, 164 * SCALE
    body_r = 16 * SCALE
    rounded(d, (bx0, by0, bx1, by1), radius=body_r,
            fill=WHITE, outline=OUTLINE, width=6 * SCALE)

    # Плюсовой «носик» справа
    nub_w, nub_h = 18 * SCALE, 36 * SCALE
    ny0 = (by0 + by1) // 2 - nub_h // 2
    rounded(d, (bx1, ny0, bx1 + nub_w, ny0 + nub_h), radius=6 * SCALE, fill=OUTLINE)

    # Заполнение ~75% зелёным
    inset = 12 * SCALE
    fx0, fy0, fy1 = bx0 + inset, by0 + inset, by1 - inset
    fill_frac = 0.75
    fx1 = fx0 + int((bx1 - inset - fx0) * fill_frac)
    rounded(d, (fx0, fy0, fx1, fy1), radius=8 * SCALE, fill=GREEN)

    # Молния по центру батарейки
    cx, cy = (bx0 + bx1) // 2, (by0 + by1) // 2
    u = 26 * SCALE
    bolt = [
        (cx + 2 * u // 3, cy - 5 * u // 3),
        (cx - 4 * u // 3, cy + u // 5),
        (cx - u // 6, cy + u // 5),
        (cx - 2 * u // 3, cy + 5 * u // 3),
        (cx + 4 * u // 3, cy - u // 5),
        (cx + u // 6, cy - u // 5),
    ]
    d.polygon(bolt, fill=BOLT, outline=OUTLINE)

    return img.resize((BASE, BASE), Image.LANCZOS)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img = render()
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save(OUT, format="ICO", sizes=sizes)
    # Заодно PNG для README/превью
    img.save(OUT.with_suffix(".png"), format="PNG")
    print(f"Готово: {OUT}  и  {OUT.with_suffix('.png')}")


if __name__ == "__main__":
    main()
