"""見本の場面「夕方の丘」の絵を、コードで描く（AI も外の道具も使わない）。

  python examples/hello/make_art.py      # art/src/*.png を描く → python -m celkit art examples/hello

層（奥 → 手前）: 空・雲・山・町・丘・草と柵。どの絵も 1920x1080 で、空のほかは透明な所を持つ PNG。
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1920, 1080
SS = 2                                   # 2 倍で描いて縮める（線のふちをなめらかに）
OUT = Path(__file__).resolve().parent / "art" / "src"


def canvas():
    return Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))


def save(im: Image.Image, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    im.resize((W, H), Image.LANCZOS).save(OUT / f"{name}.png")
    print(f"  art/src/{name}.png")


def ridge(rng, y0, amp, n, w=W * SS):
    """横にのびる山の線（いくつかの波を重ねる）"""
    xs = np.linspace(0, w, n)
    ph = [rng.uniform(0, 6.28) for _ in range(3)]
    ys = [y0 + amp * (0.55 * math.sin(x / w * 3.1 + ph[0]) + 0.3 * math.sin(x / w * 7.3 + ph[1]) + 0.15 * math.sin(x / w * 17 + ph[2]))
          for x in xs]
    return list(zip(xs, ys))


def sky():
    """空: 上は藍、下は橙。低い太陽と、そのまわりの光"""
    y = np.linspace(0, 1, H)[:, None]
    top, mid, low = np.array([46, 52, 110]), np.array([190, 120, 170]), np.array([255, 178, 110])
    c = np.where(y < 0.55, top + (mid - top) * (y / 0.55), mid + (low - mid) * ((y - 0.55) / 0.45))
    a = np.repeat(c[:, None, :], W, 1).reshape(H, W, 3)
    yy, xx = np.mgrid[0:H, 0:W]
    sx, sy = 1340, 610
    d = np.hypot(xx - sx, yy - sy)
    glow = np.exp(-(d / 260) ** 2)[..., None] * 0.55
    a = a * (1 - glow) + np.array([255, 226, 160]) * glow
    sun = (d < 46)[..., None]
    a = np.where(sun, np.array([255, 244, 210]), a)
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(1))   # 太陽のふちをなめらかに
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / "sky.png")
    print("  art/src/sky.png")


def clouds(rng):
    im = canvas()
    d = ImageDraw.Draw(im)
    for cx, cy, s in ((380, 230, 1.0), (900, 160, 0.8), (1560, 300, 1.1), (1180, 420, 0.6)):
        for _ in range(9):
            w, h = rng.uniform(140, 260) * s, rng.uniform(26, 44) * s
            x, y = cx + rng.uniform(-170, 170) * s, cy + rng.uniform(-14, 14) * s
            d.ellipse([(x - w) * SS, (y - h) * SS, (x + w) * SS, (y + h) * SS], fill=(255, 196, 190, 235))
        d.ellipse([(cx - 230 * s) * SS, (cy + 4) * SS, (cx + 230 * s) * SS, (cy + 30 * s) * SS], fill=(236, 150, 160, 235))
    save(im, "clouds")


def mountains(rng):
    im = canvas()
    d = ImageDraw.Draw(im)
    for y0, amp, col in ((640, 90, (124, 104, 160, 255)), (700, 60, (96, 84, 140, 255))):
        pts = ridge(rng, y0 * SS, amp * SS, 120)
        d.polygon(pts + [(W * SS, H * SS), (0, H * SS)], fill=col)
    save(im, "mountains")


def town(rng):
    im = canvas()
    d = ImageDraw.Draw(im)
    base = 820
    x = -20
    while x < W:
        w, h = rng.uniform(60, 120), rng.uniform(40, 90)
        roof = rng.uniform(22, 40)
        col = (62, 58, 96, 255)
        d.rectangle([x * SS, (base - h) * SS, (x + w) * SS, base * SS], fill=col)
        d.polygon([(x - 6) * SS, (base - h) * SS, (x + w / 2) * SS, (base - h - roof) * SS, (x + w + 6) * SS, (base - h) * SS], fill=(52, 48, 84, 255))
        for _ in range(rng.randint(1, 3)):
            wx, wy = x + rng.uniform(10, w - 22), base - h + rng.uniform(10, h - 24)
            d.rectangle([wx * SS, wy * SS, (wx + 12) * SS, (wy + 14) * SS], fill=(255, 214, 140, 255))
        x += w + rng.uniform(6, 30)
    d.rectangle([0, base * SS, W * SS, H * SS], fill=(62, 58, 96, 255))
    save(im, "town")


def hill(rng):
    im = canvas()
    d = ImageDraw.Draw(im)
    pts = [(x, y + 60 * SS * (x / (W * SS) - 0.5) ** 2 * 4) for x, y in ridge(rng, 860 * SS, 26 * SS, 80)]
    d.polygon(pts + [(W * SS, H * SS), (0, H * SS)], fill=(58, 92, 78, 255))
    # 丘の上の木（幹と、まるい葉）
    tx, ty = 560, 838
    d.rectangle([(tx - 9) * SS, (ty - 120) * SS, (tx + 9) * SS, (ty + 10) * SS], fill=(54, 40, 46, 255))
    for ox, oy, r in ((0, -170, 80), (-60, -130, 60), (62, -128, 62), (0, -112, 66)):
        d.ellipse([(tx + ox - r) * SS, (ty + oy - r) * SS, (tx + ox + r) * SS, (ty + oy + r) * SS], fill=(44, 76, 70, 255))
    save(im, "hill")


def front(rng):
    """手前: 草と、柵（いちばん近い層）"""
    im = canvas()
    d = ImageDraw.Draw(im)
    d.rectangle([0, 1000 * SS, W * SS, H * SS], fill=(34, 52, 48, 255))
    for _ in range(420):
        x = rng.uniform(0, W)
        h = rng.uniform(40, 120)
        lean = rng.uniform(-24, 24)
        d.polygon([(x - 5) * SS, 1080 * SS, (x + lean) * SS, (1010 - h) * SS, (x + 5) * SS, 1080 * SS], fill=(40, 62, 54, 255))
    for x in range(1180, 1960, 150):
        d.rectangle([x * SS, 900 * SS, (x + 18) * SS, 1080 * SS], fill=(92, 66, 58, 255))
    for y in (930, 985):
        d.rectangle([1170 * SS, y * SS, W * SS, (y + 12) * SS], fill=(108, 78, 66, 255))
    save(im, "front")


if __name__ == "__main__":
    rng = random.Random(7)
    OUT.mkdir(parents=True, exist_ok=True)
    sky()
    clouds(rng)
    mountains(rng)
    town(rng)
    hill(rng)
    front(rng)
