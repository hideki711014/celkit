"""作例「まわりこみ」の絵を、コードで描く（AI も外の道具も使わない）。

  python -m celkit previz examples/mawari --bg   # 1. どこから見た絵が要るかを決めて、下絵を写す（Blender）
  python examples/mawari/make_art.py             # 2. 下絵と同じ所から見た絵を描く（本番では、ここを画像 AI か人が描く）
  python -m celkit previz examples/mawari --bg   # 3. 絵を部屋の形に貼って、1 コマずつ写す
  python -m celkit film examples/mawari          # 4. 子ぐまを重ねて、音を付ける → examples/mawari/build/mawari.mp4

描く絵（art/src/bg/）
  heya_room.png      部屋の真ん中から見回した 1 枚。テレビ・本棚・いす・鉢植えは描かず、影だけを残す
  heya_ceiling.png   天井（真下から見上げた 1 枚）        heya_floor.png  床（真上から見下ろした 1 枚）
  heya_terebi.png・heya_hondana.png  テレビと本棚（見える面が全部入る所から）
  heya_hashira.png   柱（部屋の絵からは見えない面）
  heya_isu.png       丸いす（1 枚を、カメラと一緒に回して使う）
  heya_ueki.png      鉢植え（透明な地。いつもカメラへ向けて立てる）
  ../kuma/0000.png … 子ぐま（カメラの向きに合わせて描いた絵。2 コマごとに差し替える）
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from celkit.previz import cam_u              # noqa: E402  カメラの動きの割合（celkit と同じ計算）
from celkit.previz_finish import cam_pose   # noqa: E402  カメラの位置（同じ）

ART = HERE / "art"
CFG = json.loads((ART / "art.json").read_text(encoding="utf-8"))["previz"]
ITEMS = {it["name"]: it for it in CFG["set"]["items"]}
INK = np.array([58, 40, 42], np.float32)
LAMP = np.array([0.35, 0.25, 2.2], np.float32)      # 明かり（どの絵でも同じ所。影がつながる）
SS = 2
CHUNK = 60_000                                      # 一度に計算する光線の数（小さい方が速い）


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


# ---------------------------------------------------------------- 光線を当てる（箱と、立った円柱だけ）
def cast(names, a, d):
    """a（3 か N×3）から d（N×3）へ。(距離, 物の番号, 面の番号) 面: 0〜5 は箱の x- x+ y- y+ z- z+、円柱は 6 が横"""
    n = len(d)
    t, who, face = np.full(n, 1e9, np.float32), np.full(n, -1, np.int16), np.zeros(n, np.int8)
    a = np.broadcast_to(np.asarray(a, np.float32), d.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1 / d
        for k, nm in enumerate(names):
            it = ITEMS[nm]
            if it["type"] == "box":
                near, f, far = np.full(n, -1e9, np.float32), np.zeros(n, np.int8), np.full(n, 1e9, np.float32)
                for ax, key in enumerate("xyz"):
                    p, q = ((np.float32(v) - a[:, ax]) * inv[:, ax] for v in it[key])
                    lo = np.minimum(p, q)
                    f = np.where(lo > near, np.where(d[:, ax] > 0, 2 * ax, 2 * ax + 1), f)
                    near, far = np.maximum(near, lo), np.minimum(far, np.maximum(p, q))
                ok = (near < far) & (near > 1e-3) & (near < t)
            else:
                (cx, cy), r, (z0, z1) = it["at"], it["radius"], it["z"]
                x, y = a[:, 0] - cx, a[:, 1] - cy
                A = d[:, 0] ** 2 + d[:, 1] ** 2
                B, C = x * d[:, 0] + y * d[:, 1], x * x + y * y - r * r
                s = (-B - np.sqrt(B * B - A * C)) / A
                z = a[:, 2] + s * d[:, 2]
                side = (s > 1e-3) & (z >= z0) & (z <= z1)
                near, f = np.where(side, s, 1e9), np.full(n, 6, np.int8)
                for zz, code in ((z0, 4), (z1, 5)):
                    c = (zz - a[:, 2]) * inv[:, 2]
                    cap = (c > 1e-3) & (c < near) & ((x + c * d[:, 0]) ** 2 + (y + c * d[:, 1]) ** 2 <= r * r) & ((d[:, 2] > 0) == (code == 4))
                    near, f = np.where(cap, c, near), np.where(cap, code, f)
                ok = near < t
            t, who, face = np.where(ok, near, t).astype(np.float32), np.where(ok, k, who), np.where(ok, f, face)
    return t, who, face


# ---------------------------------------------------------------- 物ごとの絵がら（その点の色と、線を引く所）
def grain(u, v, k=1.0):
    """木目: 0〜1 のむら"""
    return 0.5 + 0.5 * np.sin(u * 46 * k + 2.2 * np.sin(v * 3.1) + 1.3 * np.sin(v * 7.3 + u * 9))


def wood(c, u, v, k=1.0, amount=0.10):
    g = grain(u, v, k)
    return c * (1 - amount * (g > 0.82)[:, None] - amount * 0.45 * (g < 0.25)[:, None])


def box_in(u, v, u0, u1, v0, v1, w):
    """長方形の中か、ふちの線の上か"""
    inn = (u > u0) & (u < u1) & (v > v0) & (v < v1)
    core = (u > u0 + w) & (u < u1 - w) & (v > v0 + w) & (v < v1 - w)
    return inn, inn & ~core


def disc(u, v, cu, cv, r, w):
    q = np.hypot(u - cu, v - cv)
    return q < r, np.abs(q - r) < w / 2


RNG = random.Random(4)
SHELF = []                                          # 本棚の段ごとの本: (左はし, 高さ, 色)
for _row in range(4):
    _y, _b = 0.41, []
    while _y < 1.39:
        _w = RNG.uniform(0.035, 0.075)
        _b.append((_y, RNG.uniform(0.21, 0.31), rgb(RNG.choice(["#d9574a", "#f0b64a", "#5b8fc4", "#6fae74", "#efe6d0", "#a872b0", "#e88a5a"]))))
        _y += _w
    SHELF.append((np.array([b[0] for b in _b] + [1.39], np.float32), np.array([b[1] for b in _b], np.float32), np.array([b[2] for b in _b])))


def paint(nm, face, p, lw):
    """物 nm の上の点 p の色（0〜255）と、線の所。lw: 線の太さ（m）"""
    x, y, z = p.T
    base = np.broadcast_to(rgb(ITEMS[nm]["color"]), p.shape).copy()
    ink = np.zeros(len(p), bool)
    if nm.startswith("kabe"):
        u = x if nm in ("kabe_minami", "kabe_kita") else y
        a, b = np.floor(u / 0.16), np.floor(z / 0.16)
        cu, cv = (a + 0.5 + 0.25 * ((b % 2) * 2 - 1)) * 0.16, (b + 0.5) * 0.16
        base[np.hypot(u - cu, z - cv) < 0.016] = rgb("#f3f4dc")          # 壁紙の水玉
        low = z < 0.62
        base[low] = rgb("#f2ead6")
        ink |= low & (np.abs((u / 0.2) % 1 - 0.5) < lw * 0.6 / 0.2)       # 腰板の目地
        rail = (z > 0.62) & (z < 0.69) | (z < 0.09)
        base[rail] = rgb("#e2cfa8")
        for h in (0.09, 0.62, 0.69):
            ink |= np.abs(z - h) < lw * 0.45
    elif nm == "yuka":
        a = np.floor(x / 0.22)
        yy = y + (a * 0.77) % 1.3
        base = wood(base * (1 + 0.05 * np.sin(a * 2.4 + np.floor(yy / 1.3) * 3.7))[:, None], x, y)
        ink |= (np.abs((x / 0.22) % 1) < lw * 0.7 / 0.22) | (np.abs((yy / 1.3) % 1) < lw * 0.7 / 1.3)
    elif nm == "rug":
        r = np.hypot(x, y)
        ring = ((r > 0.58) & (r < 0.65)) | ((r > 0.34) & (r < 0.37))
        th = np.arctan2(y, x)
        star = (r > 0.42) & (r < 0.53) & (np.abs((th / (2 * math.pi) * 16) % 1 - 0.5) < 0.2)
        base[ring | star] = rgb("#f6e2bc")
    elif nm == "tenjou":
        ink |= np.abs((x / 0.4) % 1 - 0.5) < lw * 0.6 / 0.4
    elif nm.startswith("hari"):
        base = wood(base, z * 3 + y * 3, x)
    elif nm == "hashira":
        base = wood(base, x * 2 + y * 2, z)
    elif nm == "mado" and face == 2:
        base[:] = rgb("#f6efe0")
        for u0, u1 in ((0.42, 0.92), (0.98, 1.48)):
            for v0, v1 in ((0.92, 1.37), (1.43, 1.88)):
                inn, edge = box_in(x, z, u0, u1, v0, v1, lw)
                t = np.clip((z - 0.9) / 1.0, 0, 1)[:, None]
                sky = rgb("#cfeaf6") * (1 - t) + rgb("#7fbfe6") * t
                for cx, cz, r in ((0.58, 1.18, 0.10), (0.69, 1.23, 0.13), (0.82, 1.18, 0.10), (1.20, 1.60, 0.08), (1.29, 1.64, 0.11), (1.39, 1.60, 0.08)):
                    sky[(np.hypot(x - cx, z - cz) < r) & (z > cz - 0.05)] = 252
                base[inn] = sky[inn]
                ink |= edge
    elif nm == "doa":
        base = wood(base, y * 2, z)
        if face == 0:
            for v0, v1 in ((0.18, 0.82), (1.02, 1.78)):
                inn, edge = box_in(y, z, -0.12, 0.47, v0, v1, lw)
                base[inn] *= 0.9
                ink |= edge
            inn, edge = disc(y, z, -0.17, 0.93, 0.032, lw)
            base[inn] = rgb("#f4cf62")
            ink |= edge
    elif nm == "hondana":
        base = wood(base, y * 3 + x * 3, z)
        if face == 1:
            for row, (ys, hs, cs) in enumerate(SHELF):
                v0 = 0.09 + row * 0.395
                inn, edge = box_in(y, z, 0.40, 1.40, v0, v0 + 0.35, lw)
                k = np.clip(np.searchsorted(ys, y) - 1, 0, len(hs) - 1)
                book = inn & (z < v0 + hs[k])
                base[inn] = rgb("#4a3028")
                base[book] = cs[k][book]
                band = book & (np.abs(z - v0 - 0.05) < 0.008)
                base[band] = 245
                ink |= edge | (book & ((y - ys[k] < lw * 0.8) | (z > v0 + hs[k] - lw)))
    elif nm == "terebi_dai":
        base = wood(base, z * 2 + x * 0.3, x + y)
        if face == 3:
            for u0, u1 in ((0.50, 0.93), (0.97, 1.40)):
                inn, edge = box_in(x, z, u0, u1, 0.07, 0.36, lw)
                base[inn] *= 1.08
                ink |= edge
                inn, edge = disc(x, z, (u0 + u1) / 2, 0.24, 0.022, lw)
                base[inn] = rgb("#f4cf62")
                ink |= edge
    elif nm == "terebi" and face == 3:
        u, v = np.abs(x - 0.99) - 0.13, np.abs(z - 0.665) - 0.10
        q = np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0)
        base[q < 0.075] = rgb("#f2e4c4")
        base[q < 0.05] = rgb("#5f8f98")
        base[(q < 0.05) & (np.abs(x + z - 1.75) < 0.05)] = rgb("#a8ccd0")
        ink |= (np.abs(q - 0.075) < lw / 2) | (np.abs(q - 0.05) < lw / 2)
        for cz in (0.80, 0.69):
            inn, edge = disc(x, z, 0.71, cz, 0.036, lw)
            base[inn] = rgb("#f2e4c4")
            ink |= edge | (inn & (np.abs(x - 0.71) < lw * 0.7) & (z > cz))
        ink |= (np.abs(x - 0.71) < 0.045) & (z > 0.49) & (z < 0.61) & (np.abs(((z - 0.49) / 0.03) % 1 - 0.5) < 0.16)
    elif nm == "isu_za" and face == 5:
        base = base * 1.16
    return np.clip(base, 0, 255), ink


FACE = np.array([0.86, 0.90, 0.93, 0.97, 0.78, 1.06, 0.92], np.float32)     # 面の向きごとの明るさ


def picture(names, solid, a, d, size, lw_px, lw_m):
    """光線 1 本ずつに色を付けて、ふちに線を引く。names: 写る物、solid: 影を落とす物"""
    w, h = size
    idx = [slice(i, i + CHUNK) for i in range(0, w * h, CHUNK)]

    def one(s):
        dd = d(s)
        aa = a(s) if callable(a) else a
        t, who, face = cast(names, aa, dd)
        p = np.asarray(aa, np.float32) + dd * t[:, None]
        col, ink = np.zeros_like(p), np.zeros(len(p), bool)
        kf = who.astype(np.int32) * 8 + face
        for c in np.flatnonzero(np.bincount(kf[who >= 0], minlength=1)):
            k, f = divmod(int(c), 8)
            if True:
                m = np.flatnonzero(kf == c)
                col[m], ink[m] = paint(names[k], f, p[m], lw_m)
                col[m] *= FACE[f] if not names[k].startswith("kabe") else 0.98
                if f == 6:                                                   # 円柱の横は、右を影に
                    it = ITEMS[names[k]]
                    q = (p[m][:, :2] - np.array(it["at"], np.float32)) / it["radius"]
                    e = (np.asarray(aa, np.float32) if np.ndim(aa) == 1 else aa[m][0])[:2] - np.array(it["at"], np.float32)
                    e = e / np.linalg.norm(e)
                    col[m] *= np.where(q @ np.array([-e[1], e[0]]) > 0.35, 0.80, 1.0)[:, None]
        up = np.flatnonzero(np.array([n.startswith(("kabe", "yuka", "rug")) for n in names] + [False])[who])   # 壁と床に落ちる影
        if len(up):
            L = LAMP - p[up]
            D = np.linalg.norm(L, axis=1, keepdims=True)
            ts, blk, _ = cast(solid, p[up] + L / D * 4e-3, (L / D).astype(np.float32))
            col[up[(blk >= 0) & (ts < D[:, 0])]] *= np.array([0.76, 0.72, 0.80], np.float32)                      # くっきり 1 段
        n = 1 + 0.022 * (np.sin(p[:, 0] * 3.1 + p[:, 2] * 2.3) + np.sin(p[:, 1] * 2.7 - p[:, 2] * 3.3))   # 塗りのむら
        col *= n[:, None]
        col = np.where(ink[:, None], col * 0.35 + INK * 0.65, col)
        return np.clip(col, 0, 255).astype(np.uint8), (who.astype(np.int32) + 1) * 8 + face
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        got = list(ex.map(one, idx))
    col = np.concatenate([g[0] for g in got]).reshape(h, w, 3)
    key = np.concatenate([g[1] for g in got]).reshape(h, w)
    e = np.zeros((h, w), bool)
    e[:, 1:] |= key[:, 1:] != key[:, :-1]
    e[1:] |= key[1:] != key[:-1]
    m = Image.fromarray((e * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(max(3, round(lw_px * SS) | 1)))
    im = Image.fromarray(col)
    im.paste(tuple(int(v) for v in INK), (0, 0), m.point(lambda v: v * 0.86))
    return im.resize((w // SS, h // SS), Image.LANCZOS)


def grid(s, w):
    k = np.arange(s.start, s.stop)
    return (k % w).astype(np.float32) + 0.5, (k // w).astype(np.float32) + 0.5


def room_picture(P, names, solid):
    """部屋の真ん中から見回した絵: 横は角度、縦は tan"""
    w = 3600 * SS
    (l0, l1), (h0, h1) = P["lon"], P["h"]
    h = round(w / SS * (h1 - h0) / math.radians(l1 - l0)) * SS

    def d(s):
        x, y = grid(slice(s.start, min(s.stop, w * h)), w)
        lon = np.radians(l1 - (l1 - l0) * x / w)
        v = np.stack([-np.sin(lon), np.cos(lon), h1 - (h1 - h0) * y / h], 1)
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)
    return picture(names, solid, np.array(P["at"], np.float32), d, (w, h), 4, 0.010)


def flat_picture(F, names, solid, up):
    """真下から見上げた天井・真上から見下ろした床"""
    w = (2000 if up else 2800) * SS
    (cx, cy), (ww, dd) = F["center"], F["wide"]
    h = round(w / SS * dd / ww) * SS

    def a(s):
        x, y = grid(slice(s.start, min(s.stop, w * h)), w)
        py = (y / h - 0.5) * dd
        return np.stack([cx + (x / w - 0.5) * ww, cy + (py if up else -py), np.full_like(x, F["z"])], 1).astype(np.float32)

    def d(s):
        n = min(s.stop, w * h) - s.start
        return np.tile(np.array([1e-6, 1e-6, 1 if up else -1], np.float32), (n, 1))
    return picture(names, solid, a, d, (w, h), 5, 0.008)


def view_picture(v, names, solid, dist, line=0.010):
    """1 か所から見た、ふつうのカメラの絵"""
    k = 1400 / max(v["size"])
    w, h = (round(c * k) * SS for c in v["size"])
    eye, aim = (np.array(v[q], np.float32) for q in ("eye", "aim"))
    fw = (aim - eye) / np.linalg.norm(aim - eye)
    rt = np.cross(fw, [0, 0, 1.0])
    rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    f = v["lens"] / 36.0 * w

    def d(s):
        x, y = grid(slice(s.start, min(s.stop, w * h)), w)
        q = fw + rt * ((x - w / 2) / f)[:, None] - up * ((y - h / 2) / f)[:, None]
        return (q / np.linalg.norm(q, axis=1, keepdims=True)).astype(np.float32)
    return picture(names, solid, eye, d, (w, h), line * f / SS / dist, line * 0.9)


# ---------------------------------------------------------------- 筆で描く物（鉢植え・子ぐま）
def oval(cx, cy, rx, ry, a=0.0, n=60):
    c, s = math.cos(a), math.sin(a)
    return [(cx + rx * math.cos(t) * c - ry * math.sin(t) * s, cy + rx * math.cos(t) * s + ry * math.sin(t) * c) for t in (2 * math.pi * k / n for k in range(n))]


class Paper:
    """透明な紙。(x0, y0) は、紙の左上が画面のどこか"""

    def __init__(self, w, h, x0=0, y0=0):
        self.im = Image.new("RGBA", (w * SS, h * SS), (*(int(v) for v in INK), 0))
        self.o = x0, y0

    def q(self, pts):
        return [((x - self.o[0]) * SS, (y - self.o[1]) * SS) for x, y in pts]

    def shape(self, pts, fill, shade=None, dx=0, dy=0, line=6.0, clip=None):
        """1 色のベタ + 影 1 色 + ふちの線（影は、形を (dx, dy) ずらして重ならない所）"""
        q = self.q(pts)
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(q, fill=255)
        if clip:                                                             # この形の中だけに描く（丸の上の模様）
            k = Image.new("L", self.im.size, 0)
            ImageDraw.Draw(k).polygon(self.q(clip), fill=255)
            m = ImageChops.multiply(m, k)
        self.im.paste((*(int(v) for v in rgb(fill)), 255), (0, 0), m)
        if shade:
            self.im.paste((*(int(v) for v in rgb(shade)), 255), (0, 0), ImageChops.subtract(m, ImageChops.offset(m, round(dx * SS), round(dy * SS))))
        if line:
            self.line(pts + pts[:1], line)

    def line(self, pts, w=6.0, color=None):
        d, r, c = ImageDraw.Draw(self.im), w * SS / 2, tuple(int(v) for v in (INK if color is None else rgb(color))) + (255,)
        q = self.q(pts)
        d.line(q, fill=c, width=max(1, round(2 * r)), joint="curve")
        for x, y in (q[0], q[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=c)

    def done(self):
        return self.im.resize((self.im.width // SS, self.im.height // SS), Image.LANCZOS)


def plant(V):
    v = V["views"][0]
    h = 1800
    w = round(h * v["size"][0] / v["size"][1])
    D = math.dist(v["eye"], V["center"])
    k = w / (D * 36.0 / v["lens"])                       # 1 m が何 px か
    c = Paper(w, h)

    def p(x, z):
        return w / 2 + x * k, h / 2 - (z - V["center"][2]) * k

    def leaf(x0, z0, x1, z1, wide, fill, shade):
        n, (dx, dz) = 24, (x1 - x0, z1 - z0)
        L = math.hypot(dx, dz)
        mid = [(x0 + dx * t + 0.10 * L * math.sin(math.pi * t) * (1 if dx > 0 else -1), z0 + dz * t + 0.12 * L * math.sin(math.pi * t)) for t in (j / n for j in range(n + 1))]
        side = [wide * math.sin(math.pi * (j / n) ** 0.75) for j in range(n + 1)]
        nx, nz = -dz / L, dx / L
        a = [p(x + nx * s, z + nz * s) for (x, z), s in zip(mid, side)]
        b = [p(x - nx * s, z - nz * s) for (x, z), s in zip(mid, side)]
        c.shape(a + b[::-1], fill, shade, -8, -14, 7)
        c.line([p(*q) for q in mid[1:-3]], 4)
    for x1, z1, wd, sh in ((-0.30, 0.86, 0.075, 1), (0.31, 0.90, 0.075, 1), (-0.22, 1.12, 0.08, 1), (0.24, 1.16, 0.08, 1), (0.02, 1.32, 0.085, 0), (-0.28, 0.62, 0.07, 0), (0.28, 0.64, 0.07, 0), (-0.10, 0.96, 0.075, 0), (0.12, 0.92, 0.075, 0)):
        leaf(0.0, 0.30, x1, z1, wd, "#5f9f58" if sh else "#7cb866", "#467f4b" if sh else "#5b9a55")
    pot = [p(-0.17, 0.30), p(0.17, 0.30), p(0.125, 0.0), p(-0.125, 0.0)]
    c.shape(pot, "#d9835a", "#b4603f", -40, 0, 7)
    c.shape([p(-0.19, 0.345), p(0.19, 0.345), p(0.19, 0.27), p(-0.19, 0.27)], "#e39468", "#b4603f", -46, 0, 7)
    return c.done()


FUR, FUR_S, MILK, MILK_S = "#d99a5e", "#b4744a", "#fbe8c8", "#e6c49c"
FACING = np.array([-0.4226, 0.9063, 0.0])                # 子ぐまの正面（最後にカメラが来る方）
SIDE = np.array([0.9063, 0.4226, 0.0])                   # 子ぐまの左手の側から右手の側へ（正面を向いて右が +）
UP = np.array([0.0, 0.0, 1.0])


def bear(cut, i, W, H, wave=0.0, smile=0.0, blink=False):
    """i コマ目のカメラから見た子ぐま。体は丸の集まりで、奥から順に描く"""
    u = cam_u(cut, i, CFG["fps"])
    pos, fw, rt, up, lens = cam_pose(cut["camera"], cut["to_camera"], u)
    f = lens / 36.0 * W

    def at(q):
        d = np.asarray(q) - pos
        z = d @ fw
        return W / 2 + f * (d @ rt) / z, H / 2 - f * (d @ up) / z, f / z

    def world(r, fr, h):
        """体の右（画面では左）へ r、前へ fr、高さ h"""
        return SIDE * r + FACING * fr + UP * h
    box = (W * 7 // 24, H // 12, W * 17 // 24, H)                             # 子ぐまが入る所だけを描いて、画面の大きさの絵に置く
    c, todo = Paper(box[2] - box[0], box[3] - box[1], *box[:2]), []

    def ball(q, r, rz=None, fill=FUR, shade=FUR_S, line=6.0, bias=0.0):
        x, y, k = at(q)
        todo.append((-(np.asarray(q) - pos) @ fw + bias, lambda: c.shape(oval(x, y, r * k, (rz or r) * k), fill, shade, -0.16 * r * k, -0.14 * r * k, line)))

    def limb(a, b, ra, rb, fill=FUR, shade=FUR_S, bias=0.0):
        (x0, y0, k0), (x1, y1, k1) = at(a), at(b)
        t = math.atan2(y1 - y0, x1 - x0)
        pts = [(x0 + ra * k0 * math.cos(t + math.pi / 2 + math.pi * j / 14), y0 + ra * k0 * math.sin(t + math.pi / 2 + math.pi * j / 14)) for j in range(15)]
        pts += [(x1 + rb * k1 * math.cos(t - math.pi / 2 + math.pi * j / 14), y1 + rb * k1 * math.sin(t - math.pi / 2 + math.pi * j / 14)) for j in range(15)]
        todo.append((-((np.asarray(a) + np.asarray(b)) / 2 - pos) @ fw + bias, lambda: c.shape(pts, fill, shade, -10, -8)))
    head, belly = world(0, 0.02, 0.80), world(0, 0, 0.32)
    R = 0.245
    nose = head + FACING * 0.215 - UP * 0.055                                # 鼻先の丸

    def rim(q, r, rz):
        x, y, k = at(q)
        return oval(x, y, r * k, rz * k)

    def spot(lat, lon, rx, ry, fill, center=head, r=R, clip=None, line=0.0, see=0.10):
        """丸の上の模様。向こう側に回ったら描かない。横を向くほど細くなる"""
        n = SIDE * math.sin(lon) * math.cos(lat) + FACING * math.cos(lon) * math.cos(lat) + UP * math.sin(lat)
        q = center + n * r
        v = pos - q
        if float(n @ v) / np.linalg.norm(v) < see:
            return None
        x, y, k = at(q)
        sx = max(0.18, math.sqrt(max(0.0, 1 - float(n @ rt) ** 2)))
        if fill:
            c.shape(oval(x, y, rx * k * sx, ry * k), fill, line=line, clip=clip)
        return x, y, k, sx
    # 足もとの影
    x, y, k = at(world(0, 0, 0.012))
    m = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(m).polygon(c.q(oval(x, y, 0.27 * k, 0.10 * k)), fill=88)
    c.im.putalpha(m)
    # 足・体・腕・しっぽ・えりまき
    for s in (-1, 1):
        ball(world(0.10 * s, 0.05, 0.075), 0.092, 0.078)
    ball(belly, 0.185, 0.235)
    body = todo[-1][1]
    ball(world(0, -0.19, 0.20), 0.06, fill=MILK, shade=MILK_S)
    limb(world(-0.15, 0.0, 0.47), world(-0.245, 0.05, 0.27), 0.055, 0.06)
    a = math.radians(-62 + 128 * wave)
    limb(world(0.15, 0.0, 0.47), world(0.15 + 0.22 * math.cos(a), 0.05, 0.47 + 0.22 * math.sin(a)), 0.055, 0.062, bias=0.3 if wave > 0.4 else 0.0)
    ball(world(0, 0, 0.565), 0.165, 0.055, "#d9574a", "#ad3b3c", bias=0.22)
    limb(world(0.07, -0.15, 0.55), world(0.10, -0.18, 0.40), 0.038, 0.045, "#d9574a", "#ad3b3c", bias=0.06)
    for s in (-1, 1):                                                        # 耳
        ball(world(0.185 * s, -0.01, 1.00), 0.078)
    for _, go in sorted(todo, key=lambda t: t[0]):
        go()
        if go is body:
            spot(-0.02, 0, 0.115, 0.15, MILK, belly, 0.16, rim(belly, 0.180, 0.230))
    for s in (-1, 1):
        q = world(0.185 * s, -0.01, 1.00)
        spot(0.1, 0, 0.042, 0.042, "#f2b79a", q, 0.03)

    def muzzle():
        x, y, k = at(nose)
        c.shape(oval(x, y, 0.086 * k, 0.068 * k), MILK, MILK_S, -0.012 * k, -0.010 * k, 5)
    front = float((pos - head) @ FACING) > 0
    if not front:                                                            # うしろから見るときは、頭に隠れる
        muzzle()
    todo.clear()
    ball(head, R, R * 0.93)
    todo[0][1]()
    ring = rim(head, R - 0.004, (R - 0.004) * 0.93)
    for s in (-1, 1):
        spot(-0.16, 0.86 * s, 0.040, 0.026, "#f3a98c", clip=ring)
        e = spot(0.10, 0.42 * s, 0.026, 0.036, None if blink else "#3a282a", clip=ring)
        if e and blink:
            x, y, k, sx = e
            c.line([(x + 0.034 * k * sx * t, y - 0.016 * k * (1 - t * t)) for t in (j / 6 for j in range(-6, 7))], 7)
        elif e:
            x, y, k, sx = e
            c.shape(oval(x - 0.008 * k * sx, y - 0.013 * k, 0.009 * k * sx, 0.012 * k), "#ffffff", line=0, clip=ring)
    if front:
        muzzle()
        spot(0.42, 0, 0.030, 0.021, "#3a282a", nose, 0.075, see=-0.3)
        m = spot(-0.12, 0, 0, 0, None, nose, 0.075)
        if m:
            x, y, k, sx = m
            if smile > 0.5:
                c.shape([(x + 0.034 * k * sx * math.cos(t), y + 0.038 * k * math.sin(t)) for t in (math.pi * (1 - j / 14) for j in range(15))], "#b5403e", line=5)
            else:
                for s in (-1, 1):
                    c.line([(x + s * 0.017 * k * sx * (1 - math.cos(t)), y + 0.016 * k * math.sin(t)) for t in (math.pi * j / 10 for j in range(11))], 5)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    im.paste(c.done(), box[:2])
    return im


def main():
    pj = ART / "src" / "previz" / "bg" / "heya_plan.json"
    if not pj.exists():
        raise SystemExit("先に `python -m celkit previz examples/mawari --bg` を動かして、どこから見た絵が要るかを決めてください")
    plan = json.loads(pj.read_text(encoding="utf-8"))
    out = ART / "src" / "bg"
    out.mkdir(parents=True, exist_ok=True)
    away = ("terebi", "hondana", "isu", "ueki")                       # 部屋の絵には描かない物（影だけ残す）
    solid = [n for n in ITEMS if not n.startswith("ueki")]
    base = [n for n in ITEMS if not n.startswith(away)]
    jobs = {"room": lambda: room_picture(plan["room"], base, solid),
            "ceiling": lambda: flat_picture(plan["ceiling"], [n for n in ITEMS if n.startswith(("tenjou", "hari"))], solid, True),
            "floor": lambda: flat_picture(plan["floor"], ["yuka", "rug"], solid, False)}
    for k, dist, line in (("terebi", 3.0, 0.010), ("hondana", 2.6, 0.010), ("hashira", 1.75, 0.010), ("isu", 1.0, 0.005)):
        jobs[k] = lambda k=k, dist=dist, line=line: view_picture(plan["parts"][k]["views"][0], base + [n for n in ITEMS if n.startswith(k) and n not in base], solid, dist, line)
    jobs["ueki"] = lambda: plant(plan["parts"]["ueki"])
    print("[make_art] 部屋の絵を描く")
    for k, go in jobs.items():
        im = go()
        im.save(out / f"heya_{k}.png")
        print(f"  art/src/bg/heya_{k}.png  {im.width}×{im.height}", flush=True)
    cut, (W, H) = CFG["cuts"][0], CFG["size"]
    kd = ART / "src" / "kuma"
    kd.mkdir(parents=True, exist_ok=True)
    end, n = round(cut["camera_until"] * CFG["fps"]), round((cut["to"] - cut["from"]) * CFG["fps"])

    def one(i):
        k = i - end                                        # 回り終わってから: 手を上げて笑い、まばたきを 1 回
        wave = 0.0 if k < 2 else min(1.0, (k - 0) / 6) + (0.10 if (k // 4) % 2 and k > 7 else 0.0)
        bear(cut, i, W, H, wave, 1.0 if k >= 4 else 0.0, blink=k in (0, 2)).save(kd / f"{i:04d}.png")
    print("[make_art] 子ぐまを描く（2 コマごと）")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, range(0, n, 2)))
    print(f"  art/src/kuma/0000.png …（{len(range(0, n, 2))} 枚）")


if __name__ == "__main__":
    main()
