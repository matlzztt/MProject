#!/usr/bin/env python3
"""Render src/img/og.jpg, the 1200x630 card shown when the site is shared (A8).

    python tools/og_card.py

Not part of the build: it needs Pillow, and build.py is stdlib-only on
purpose. Rerun it when the name, role line or portrait changes, and commit
the JPEG. Text is set in Segoe UI, not Petrov - the Petrov files are a trial
licence (A10) and should not be baked into an image that travels.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
OUT = SRC / "img" / "og.jpg"
FONTS = Path(r"C:\Windows\Fonts")

W, H = 1200, 630
PAPER = (255, 255, 255)
INK = (11, 11, 13)
MUTE = (124, 124, 133)
ACCENT = (255, 74, 28)


def mark_polygon(path_d: str, scale: float, ox: float, oy: float):
    """Flatten the logo's SVG path (M/L/C/Z only) into a polygon."""
    toks = re.findall(r"[MLCZ]|-?\d+(?:\.\d+)?", path_d)
    pts, cur, i, cmd = [], (0.0, 0.0), 0, None
    while i < len(toks):
        if toks[i] in "MLCZ":
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                continue
        if cmd in "ML":
            cur = (float(toks[i]), float(toks[i + 1]))
            pts.append(cur)
            i += 2
        elif cmd == "C":
            c = [float(t) for t in toks[i:i + 6]]
            p0, p1, p2, p3 = cur, (c[0], c[1]), (c[2], c[3]), (c[4], c[5])
            for k in range(1, 17):
                t = k / 16
                u = 1 - t
                pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
            cur = p3
            i += 6
    return [((x - 40) * scale + ox, (y - 69) * scale + oy) for x, y in pts]


def main() -> None:
    html = (SRC / "index.html").read_text(encoding="utf-8")
    path_d = re.search(r'<symbol id="mark"[^>]*><path d="([^"]+)"', html).group(1)

    ss = 2  # supersample, then downscale, for smooth edges
    card = Image.new("RGB", (W * ss, H * ss), PAPER)
    d = ImageDraw.Draw(card)

    # Portrait, right-aligned and cropped to the card height.
    p = Image.open(SRC / "img" / "p_front.webp").convert("RGB")
    ph = H * ss
    pw = round(p.width * ph / p.height)
    p = p.resize((pw, ph), Image.LANCZOS)
    card.paste(p, (W * ss - pw + 40 * ss, 0))

    x = 72 * ss
    d.polygon(mark_polygon(path_d, 0.36 * ss, x, 64 * ss), fill=INK)

    mono = ImageFont.truetype(str(FONTS / "consola.ttf"), 22 * ss)
    d.text((x + 96 * ss, 74 * ss), "matlzztt.github.io", font=mono, fill=INK)

    light = ImageFont.truetype(str(FONTS / "segoeuil.ttf"), 92 * ss)
    bold = ImageFont.truetype(str(FONTS / "segoeuib.ttf"), 92 * ss)
    y = 178 * ss
    for word, font in (("Matheus", light), ("Vilaverde", light), ("Lazzarotto", bold)):
        d.text((x - 6 * ss, y), word, font=font, fill=INK)
        y += 96 * ss

    role = ImageFont.truetype(str(FONTS / "segoeui.ttf"), 30 * ss)
    role_b = ImageFont.truetype(str(FONTS / "segoeuib.ttf"), 30 * ss)
    y += 34 * ss
    d.text((x, y), "Software developer.", font=role, fill=MUTE)
    w = d.textlength("Software developer. ", font=role)
    d.text((x + w, y), "End to end", font=role_b, fill=INK)
    w += d.textlength("End to end", font=role_b)
    d.text((x + w, y), ".", font=role_b, fill=ACCENT)

    card.resize((W, H), Image.LANCZOS).save(OUT, "JPEG", quality=86, optimize=True, progressive=True)
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
