"""作例「お辞儀の原画と中割り」の、描く前に用意する物を作る（AI は使わない）。

  python examples/nakawari/make_sheets.py            # 下絵・はじめの原画・背景を作り、見本の紙を置く
  python examples/nakawari/make_sheets.py --mihon    # 自分で描かせた紙を、見本の紙に戻す

作る物（art/src/）
  tatsu.png           はじめの原画（立った絵）。これだけは、先に用意しておく絵
  genga_guide.png     原画の紙の下絵: 立つ・深いお辞儀の 2 人の棒人間
  naka_guide.png      中割りの紙の下絵: 棒人間 8 人。はしの 2 人の所には、celkit が原画を貼る
  *_guide.json        下絵の人形の目じるし（頭の横の位置・頭のてっぺん・靴の底）
  bg.png              背景（左は点 2 つ = 原画だけ、右は点 8 つ = 中割りも入れた版）
  mihon/              描けた紙の見本（examples/narration/bow の 8 枚を並べたもの）
  draw/raw/           描けた紙を置く所。まだなければ、見本を置く（自分で描かせた紙は上書きしない）
"""
from __future__ import annotations

import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SRC, BOW = HERE / "art" / "src", HERE.parent / "narration" / "bow"
SIZE = (1536, 1024)               # 紙の大きさ（3:2）
DEEP, N = 45.0, 8                 # いちばん深い傾き（度）と、原画も入れた枚数
CANVAS = (760, 1240)              # 1 枚の絵の台紙
GREEN = (0, 255, 0)
GRAY, DARK, RED = (150, 150, 150), (90, 90, 90), (220, 40, 40)

# 体の傾き。両はしに詰める（ゆっくり動き出し、まん中が速く、ゆっくり止まる）: 0・2・8・17・27・37・43・45 度
ANGLES = [DEEP * (1 - math.cos(math.pi * i / (N - 1))) / 2 for i in range(N)]


def pose(theta: float, H: float) -> dict:
    """足もとの左を原点、上を +y、前（右）を +x にした関節の位置。腰を軸に上体が倒れ、手は太ももの前をすべって下がる。

    腰は、倒れるほどうしろへ引く（つり合いを取るため）。下絵の腰が原画と食いちがうと、原画に移る所で体が横にとぶので、
    腰・頭・手の位置は、原画の絵を測って合わせてある（自分のキャラでも、はじめと終わりの原画に合わせる）"""
    a, k = math.radians(theta), theta / DEEP
    ankle, hip = (0.09 * H, 0.045 * H), (0.10 * H - 0.09 * H * k, 0.50 * H)
    knee = ((ankle[0] + hip[0]) / 2 + 0.004 * H, 0.27 * H)
    up, hd = (math.sin(a), math.cos(a)), (math.sin(a * (1 + 0.4 * k * k)), math.cos(a * (1 + 0.4 * k * k)))   # 頭は少し深く
    sh = (hip[0] + up[0] * 0.30 * H, hip[1] + up[1] * 0.30 * H)
    neck = (hip[0] + up[0] * 0.33 * H, hip[1] + up[1] * 0.33 * H)
    head = (neck[0] + hd[0] * 0.085 * H, neck[1] + hd[1] * 0.085 * H)
    t = 0.40 * k
    hand = (hip[0] + (knee[0] - hip[0]) * t + (0.088 - 0.028 * k) * H, hip[1] + (knee[1] - hip[1]) * t)
    # ひじ（うしろへ曲がる）
    dx, dy = hand[0] - sh[0], hand[1] - sh[1]
    d = max(1e-6, math.hypot(dx, dy))
    l1, l2 = 0.17 * H, 0.16 * H
    d2 = min(d, l1 + l2 - 1e-3)
    m = (l1 * l1 - l2 * l2 + d2 * d2) / (2 * d2)
    w = math.sqrt(max(0.0, l1 * l1 - m * m))
    mx, my = sh[0] + dx * m / d, sh[1] + dy * m / d
    elbow = min((mx + w * dy / d, my - w * dx / d), (mx - w * dy / d, my + w * dx / d))
    return {"ankle": ankle, "hip": hip, "knee": knee, "shoulder": sh, "neck": neck, "head": head, "hd": hd,
            "hand": hand, "elbow": elbow, "up": up}


def stick(d: ImageDraw.ImageDraw, ox: float, oy: float, H: float, theta: float) -> None:
    P = pose(theta, H)

    def q(p):
        return ox + p[0], oy - p[1]

    w, half = max(4, int(H * 0.045)), 0.07 * H
    d.line([q(P["hip"]), q(P["knee"]), q(P["ankle"])], fill=GRAY, width=int(w * 1.3), joint="curve")
    d.polygon([q((0.065 * H, 0)), q((0.205 * H, 0)), q((0.19 * H, 0.03 * H)), q((0.065 * H, 0.055 * H))], fill=DARK)          # 靴
    nx, ny = P["up"][1], -P["up"][0]
    hip, sh = P["hip"], P["shoulder"]
    d.polygon([q((hip[0] - nx * half, hip[1] - ny * half)), q((hip[0] + nx * half * 0.9, hip[1] + ny * half * 0.9)),
               q((sh[0] + nx * half * 0.8, sh[1] + ny * half * 0.8)), q((sh[0] - nx * half * 0.9, sh[1] - ny * half * 0.9))],
              fill=GRAY)                                                                                     # 胴
    d.line([q(sh), q(P["neck"])], fill=GRAY, width=w)
    (hx, hy), r, hd = q(P["head"]), 0.075 * H, P["hd"]
    d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=GRAY)
    fx, fy = hd[1], -hd[0]                                                                                   # 顔の前（鼻の三角）
    c = P["head"]
    d.polygon([q((c[0] + fx * r * 1.25, c[1] + fy * r * 1.25)),
               q((c[0] + fx * r * 0.8 + hd[0] * r * 0.25, c[1] + fy * r * 0.8 + hd[1] * r * 0.25)),
               q((c[0] + fx * r * 0.8 - hd[0] * r * 0.25, c[1] + fy * r * 0.8 - hd[1] * r * 0.25))], fill=DARK)
    d.line([q(sh), q(P["elbow"]), q(P["hand"])], fill=RED, width=max(3, int(w * 0.8)), joint="curve")        # 手前の腕
    hx, hy = q(P["hand"])
    d.ellipse([hx - 0.022 * H, hy - 0.022 * H, hx + 0.022 * H, hy + 0.022 * H], fill=RED)


def figure(k: int) -> Image.Image:
    """見本の k 枚目（1〜8。透明な背景）"""
    return Image.open(BOW / f"{k:02d}.png").convert("RGBA")


def marks(k: int, s: float) -> tuple[float, float, float]:
    """見本の絵の目じるし（台紙の px × s）: 頭の横の位置（上 15% の重心）・頭のてっぺん・靴の底"""
    m = np.asarray(figure(k))[..., 3] > 127
    ys = np.where(m.any(1))[0]
    top, bot = int(ys[0]), int(ys[-1])
    cx = float(np.nonzero(m[top: top + int((bot - top) * 0.15)])[1].mean())
    return cx * s, top * s, bot * s


def sheet(name: str, grid: tuple[int, int], H: float, hipx: float, angles: list[float], figs: list[int]) -> None:
    """下絵（棒人間）と目じるしと、同じ並びの見本の紙を作る。H は立った背の高さ（紙の px）"""
    (W, Hh), (cols, rows) = SIZE, grid
    cw, ch, s = W / cols, Hh / rows, H / 1055                       # 1055 = 見本の立った背（px）
    guide, ans = Image.new("RGB", SIZE, "white"), Image.new("RGB", (round(W / s), round(Hh / s)), GREEN)   # 見本の紙は、絵を縮めない大きさ
    d, cells = ImageDraw.Draw(guide), []
    for i, (th, k) in enumerate(zip(angles, figs)):
        ox, oy = (i % cols) * cw + cw * hipx, (i // cols) * ch + ch * 0.95
        stick(d, ox, oy, H, th)
        hx, top, bot = marks(k, s)
        x0, y0 = ox - 162 * s, oy - bot                             # 162 = 見本のかかとの横の位置（px）
        cells.append({"head_x": round(x0 + hx, 1), "head_top": round(y0 + top, 1), "foot_y": round(oy, 1)})
        f = figure(k)
        ans.paste(f, (round(x0 / s), round(y0 / s)), f)
    guide.save(SRC / f"{name}_guide.png")
    (SRC / f"{name}_guide.json").write_text(json.dumps({"cells": cells}, indent=1), encoding="utf-8")
    ans.save(SRC / "mihon" / f"ko_{name}_sheet.png")


def backdrop() -> None:
    im = Image.new("RGB", (1920, 1080), (246, 239, 226))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 960, 1920, 1080], fill=(226, 213, 192))
    d.line([(960, 120), (960, 900)], fill=(214, 202, 184), width=4)
    for cx, n in ((480, 2), (1440, 8)):                             # 使う絵の枚数だけの点
        for i in range(n):
            x = cx + (i - (n - 1) / 2) * 46
            d.ellipse([x - 13, 1007, x + 13, 1033], fill=(196, 74, 60) if i in (0, n - 1) else (150, 140, 126))
    im.save(SRC / "bg.png")


def main() -> None:
    raw = SRC / "draw" / "raw"
    for p in (SRC / "mihon", raw):
        p.mkdir(parents=True, exist_ok=True)
    key = Image.new("RGB", CANVAS, GREEN)
    f = figure(1)
    key.paste(f, (40, 40), f)
    key.save(SRC / "tatsu.png")
    key.save(SRC / "draw" / "ko_tatsu.png")                         # film は draw/ko_<絵>.png を順に見せる
    sheet("genga", (2, 1), 860, 0.33, [0.0, DEEP], [1, 8])
    sheet("naka", (4, 2), 430, 0.33, ANGLES, list(range(1, 9)))
    backdrop()
    for n in ("genga", "naka"):
        to = raw / f"ko_{n}_sheet.png"
        if "--mihon" in sys.argv[1:] or not to.exists():
            shutil.copyfile(SRC / "mihon" / to.name, to)
            print(f"  見本の紙を置いた: {to.relative_to(HERE)}")
        else:
            print(f"  もうある紙はそのまま: {to.relative_to(HERE)}（見本に戻すときは --mihon）")
    print("  次は python -m celkit draw examples/nakawari --place")


if __name__ == "__main__":
    main()
