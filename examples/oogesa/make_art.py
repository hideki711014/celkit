"""作例「だんごを突く」の絵を、コードで描く（AI も外の道具も使わない）。

  python examples/oogesa/make_art.py      # art/src/ に絵を描く
  python -m celkit film examples/oogesa   # → examples/oogesa/build/oogesa.mp4

どの絵も、人が描くときと同じ役目に分けてある。
  bg_*.png           背景（机も描いてある 1 枚）
  desk.png           机だけを残し、ほかを緑で塗りつぶした絵（画像 AI に頼むときと同じ形。celkit は型にだけ使う）
  ko_<絵>.png        子ども（足まで描いた 1 枚。透明な地）
  ko_<絵>_arm.png    同じ子の、机の上に出る腕と棒だけを残し、ほかをマゼンタで塗りつぶした絵
  dango.png          だんご
  lines_*.png        集中線（白の上の黒い線。中心は絵の真ん中）
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

W, H, SS = 1920, 1080, 2
OUT = Path(__file__).resolve().parent / "art" / "src"
INK = (52, 38, 40)
SKIN, SKIN_S = (255, 214, 178), (238, 172, 140)
HAIR, HAIR_S = (74, 52, 50), (52, 36, 40)
SHIRT, SHIRT_S = (250, 196, 66), (220, 150, 48)
PANTS, PANTS_S = (74, 112, 170), (52, 80, 132)
STICK, STICK_S = (196, 136, 82), (150, 96, 58)


def curve(pts, closed=True, n=14):
    """点をなめらかにつなぐ（Catmull-Rom）"""
    m, out = len(pts), []
    for i in range(m if closed else m - 1):
        p = [pts[(i + k) % m] if closed else pts[min(max(i + k, 0), m - 1)] for k in (-1, 0, 1, 2)]
        for j in range(n):
            t = j / n
            out.append(tuple(0.5 * (2 * p[1][a] + (p[2][a] - p[0][a]) * t + (2 * p[0][a] - 5 * p[1][a] + 4 * p[2][a] - p[3][a]) * t * t
                                    + (3 * p[1][a] - p[0][a] - 3 * p[2][a] + p[3][a]) * t ** 3) for a in (0, 1)))
    return out if closed else out + [tuple(pts[-1])]


def oval(cx, cy, rx, ry, n=48, a0=0.0):
    return [(cx + rx * math.cos(a0 + 2 * math.pi * k / n), cy + ry * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]


def limb(a, b, ra, rb):
    """a から b へ、太さ ra → rb の腕や足"""
    t = math.atan2(b[1] - a[1], b[0] - a[0])
    p = [(a[0] + ra * math.cos(t + math.pi / 2 + math.pi * k / 12), a[1] + ra * math.sin(t + math.pi / 2 + math.pi * k / 12)) for k in range(13)]
    return p + [(b[0] + rb * math.cos(t - math.pi / 2 + math.pi * k / 12), b[1] + rb * math.sin(t - math.pi / 2 + math.pi * k / 12)) for k in range(13)]


class Paper:
    """紙 1 枚。zoom と at で、同じ絵を寄って描ける（at が画面の真ん中に来る）"""

    def __init__(self, ground=(0, 0, 0, 0), zoom=1.0, at=(W / 2, H / 2)):
        self.im = Image.new("RGBA", (W * SS, H * SS), ground)
        self.z, self.at = zoom, at

    def p(self, pts):
        return [((x - self.at[0]) * self.z * SS + W * SS / 2, (y - self.at[1]) * self.z * SS + H * SS / 2) for x, y in pts]

    def shape(self, pts, fill, shade=None, dx=-14, dy=-16, line=5.0, ink=INK):
        """ベタ塗り 1 色 + 影 1 色 + ふちの線。影は、形を (dx, dy) ずらして重ならない所"""
        q = self.p(pts)
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(q, fill=255)
        self.im.paste((*fill, 255), (0, 0), m)
        if shade:
            k = self.z * SS
            lit = ImageChops.offset(m, round(dx * k), round(dy * k))
            self.im.paste((*shade, 255), (0, 0), ImageChops.subtract(m, lit))
        if line:
            self.line(pts + [pts[0]], line, ink)

    def line(self, pts, w=5.0, ink=INK):
        q, d, r = self.p(pts), ImageDraw.Draw(self.im), w * self.z ** 0.6 * SS / 2
        d.line(q, fill=(*ink, 255), width=max(1, round(r * 2)), joint="curve")
        for x, y in (q[0], q[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=(*ink, 255))

    def save(self, name, rgb=False):
        OUT.mkdir(parents=True, exist_ok=True)
        im = self.im.resize((W, H), Image.LANCZOS)
        (im.convert("RGB") if rgb else im).save(OUT / f"{name}.png")
        print(f"  art/src/{name}.png")


# ---------------------------------------------------------------- 背景と机

def room(c: Paper):
    c.shape([(-400, -400), (2400, -400), (2400, 760), (-400, 760)], (244, 226, 190), line=0)
    for x in range(-360, 2400, 240):                       # 壁の板
        c.line([(x, -400), (x, 640)], 3, (226, 202, 160))
    c.shape([(-400, 640), (2400, 640), (2400, 672), (-400, 672)], (176, 124, 84), (150, 100, 66), 0, -12, 4)
    c.shape([(-400, 672), (2400, 672), (2400, 1500), (-400, 1500)], (206, 188, 122), line=0)
    for k in range(-6, 16):                                # 畳の線
        c.line([(960 + (k - 5) * 190, 672), (960 + (k - 5) * 420, 1500)], 3, (178, 158, 96))
    c.shape([(1290, 110), (1730, 110), (1730, 470), (1290, 470)], (150, 206, 236), line=0)                       # 窓と雲
    for x, y, rx, ry in ((1400, 232, 62, 34), (1452, 212, 52, 42), (1500, 236, 60, 30), (1590, 372, 56, 30), (1644, 356, 48, 38), (1684, 378, 40, 24)):
        c.shape(oval(x, y, rx, ry), (255, 255, 255), line=0)
    c.line([(1510, 110), (1510, 470)], 12, (150, 100, 66))
    c.line([(1290, 290), (1730, 290)], 12, (150, 100, 66))
    c.line([(1290, 110), (1730, 110), (1730, 470), (1290, 470), (1290, 110)], 18, (150, 100, 66))


def desk(c: Paper):
    top = [(330, 742), (1650, 742), (1880, 930), (100, 930)]
    for x in (190, 1730):                                  # 机の足
        c.shape([(x, 960), (x + 70, 960), (x + 62, 1062), (x + 8, 1062)], (160, 96, 60), (118, 68, 44), 0, 34, 6)
    c.shape([(100, 930), (1880, 930), (1872, 984), (108, 984)], (160, 96, 60), line=6)
    c.shape(top, (206, 138, 88), line=6)
    for y0, x0, x1 in ((780, 420, 900), (820, 1300, 1640), (880, 260, 640), (900, 1180, 1500)):      # 木目
        c.line(curve([(x0, y0), ((x0 + x1) / 2, y0 - 6), (x1, y0 + 2)], False), 3, (182, 114, 70))
    c.shape(oval(1230, 836, 214, 50), (176, 112, 70), line=0)                                       # 皿の影
    c.shape(oval(1220, 822, 210, 50), (250, 250, 246), (216, 222, 232), 0, -14, 5)
    c.shape(oval(1220, 814, 150, 30), (236, 240, 246), line=3, ink=(170, 182, 204))


# ---------------------------------------------------------------- 子ども

def face(c: Paper, mood: str):
    cx, cy = 560, 372
    c.shape(oval(cx - 172, cy + 26, 34, 42), SKIN, SKIN_S, 8, -8)
    c.shape(oval(cx + 172, cy + 26, 34, 42), SKIN, SKIN_S, -8, -8)
    c.shape(curve([(cx, cy - 190), (cx + 150, cy - 110), (cx + 172, cy + 40), (cx + 96, cy + 156), (cx, cy + 184), (cx - 96, cy + 156), (cx - 172, cy + 40), (cx - 150, cy - 110)]),
            SKIN, SKIN_S, -16, -18)
    for s in (-1, 1):
        ex = cx + 24 + s * 78                              # 右（だんごの方）を見ている
        if mood == "guruguru":                             # 目を回す
            c.line([(ex + r * math.cos(t), cy + 34 + r * math.sin(t)) for r, t in ((2 + k * 0.72, k * 0.36 * s) for k in range(56))], 5)
        else:
            c.shape(oval(ex, cy + 34, 40, 50), (255, 255, 255), line=0)
            c.shape(oval(ex + 13, cy + 38, 25, 34), (66, 46, 44), line=0)
            c.shape(oval(ex + 4, cy + 24, 9, 12), (255, 255, 255), line=0)
            c.line(curve([(ex - 44, cy + 22), (ex - 10, cy - 20), (ex + 42, cy + 14)], False), 9)
        by = cy - 44
        lift = {"niramu": (-20, 26), "tsuku": (-26, 30), "guruguru": (12, -12)}[mood]                # まゆの 外・内
        c.line([(ex + s * 54, by + lift[0]), (ex - s * 40, by + lift[1])], 13, HAIR_S)
        c.shape(oval(ex + s * 26, cy + 100, 26, 13), (250, 176, 150), line=0)
    if mood == "niramu":
        c.line(curve([(cx - 12, cy + 128), (cx + 26, cy + 114), (cx + 62, cy + 126)], False), 7)
    elif mood == "tsuku":
        c.shape(curve([(cx - 26, cy + 104), (cx + 28, cy + 92), (cx + 78, cy + 104), (cx + 60, cy + 150), (cx + 24, cy + 162), (cx - 12, cy + 150)]), (150, 48, 48), line=6)
    else:
        c.shape(oval(cx + 24, cy + 126, 24, 20), (150, 48, 48), line=6)
    # 前髪（とがった房）
    hair = [(cx - 188, cy + 40), (cx - 206, cy - 90), (cx - 120, cy - 214), (cx + 10, cy - 246), (cx + 140, cy - 206), (cx + 206, cy - 90), (cx + 186, cy + 40),
            (cx + 158, cy - 50), (cx + 128, cy - 14), (cx + 96, cy - 84), (cx + 50, cy - 26), (cx + 8, cy - 92), (cx - 40, cy - 22), (cx - 86, cy - 88), (cx - 128, cy - 10), (cx - 160, cy - 52)]
    c.shape(curve(hair[:7], False) + hair[7:], HAIR, HAIR_S, 10, -20)      # 頭の丸みはなめらかに、房の先はとがらせる
    c.line(curve([(cx - 90, cy - 170), (cx - 10, cy - 196), (cx + 70, cy - 176)], False), 12, (128, 100, 92))


def body(c: Paper, lean=0):
    """足まで描く（机に隠れる所も、最初から描いておく）"""
    c.shape(limb((470, 800), (300, 900), 74, 58), PANTS, PANTS_S)
    c.shape(limb((650, 800), (820, 900), 74, 58), PANTS, PANTS_S)
    c.shape(limb((320, 890), (600, 926), 40, 34), SKIN, SKIN_S, 0, -14)
    c.shape(limb((800, 890), (520, 938), 40, 34), SKIN, SKIN_S, 0, -14)
    c.shape(curve([(460 + lean, 560), (560 + lean, 534), (664 + lean, 560), (706, 700), (702, 846), (560, 868), (418, 846), (414, 700)]), SHIRT, SHIRT_S, -18, -10)
    c.shape(limb((560 + lean, 520), (560 + lean, 566), 44, 46), SKIN, SKIN_S, -10, -10, 0)


def arm(c: Paper, sh, el, ha, tip=None, stick=300, ghost=False):
    """肩 → ひじ → 手。tip があれば、手からその向きへ棒を出す"""
    if tip is not None:
        L = math.hypot(tip[0] - ha[0], tip[1] - ha[1])
        u = ((tip[0] - ha[0]) / L, (tip[1] - ha[1]) / L)
        c.shape(limb((ha[0] - u[0] * 70, ha[1] - u[1] * 70), (ha[0] + u[0] * stick, ha[1] + u[1] * stick), 10, 7), STICK, STICK_S, 0, -7, 4)
    c.shape(limb(el, ha, 36, 27), SKIN, SKIN_S, 0, -12)
    c.shape(limb(sh, el, 50, 46), SHIRT, SHIRT_S, 0, -16)
    c.shape(oval(ha[0], ha[1], 42, 38), SKIN, SKIN_S, -6, -12)
    if tip is not None:                                    # にぎった指
        for k in (-1, 0, 1):
            c.line([(ha[0] + k * 15 + 2, ha[1] - 24), (ha[0] + k * 15 + 8, ha[1] + 6)], 4)


POSE = {   # 肩, ひじ, 手, 棒の先の向き, 顔, 体の傾き
    "kamae": ((680, 620), (620, 742), (742, 700), (1100, 742), "niramu", 0),
    "tame": ((660, 612), (500, 690), (470, 560), (830, 640), "niramu", -14),
    "tsuku": ((694, 626), (800, 700), (868, 728), (1168, 768), "tsuku", 22),
    "guru": ((676, 620), (640, 770), (770, 800), None, "guruguru", 0),
}


def child(name, only_arm=False, zoom=1.0, at=(W / 2, H / 2)):
    c = Paper((255, 0, 255, 255) if only_arm else (0, 0, 0, 0), zoom, at)
    sh, el, ha, tip, mood, lean = POSE["tsuku" if name == "obake" else name]
    if not only_arm:
        body(c, lean)
        face(c, mood)
    arm(c, (450 + lean, 630), (396, 770), (500, 806))      # 机に置いた、もう片方の手
    if name == "obake":                                    # おばけ: 引いた所から突いた所までの腕を何本も。あいだに流れの線
        for k, u in enumerate((0.0, 0.42, 0.72, 1.0)):
            a, b = POSE["tame"], POSE["tsuku"]
            m = [tuple(p + (q - p) * u for p, q in zip(a[j], b[j])) for j in range(4)]
            arm(c, m[0], m[1], (m[2][0], m[2][1] - 60 * math.sin(math.pi * u)), m[3], 300)
        for k, dy in enumerate((-96, -58, -20, 24)):
            c.line(curve([(700, 640 + dy * 0.5), (860, 672 + dy * 0.7), (1060 - k * 24, 742 + dy * 0.6)], False), 7, (255, 250, 238))
    else:
        arm(c, sh, el, ha, tip, 304)
    return c


def dango():
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 380, 380], fill=(*INK, 255))
    d.ellipse([34, 34, 366, 366], fill=(214, 226, 150, 255))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).ellipse([34, 34, 366, 366], fill=255)
    lit = ImageChops.offset(m, -44, -52)
    im.paste((176, 192, 112, 255), (0, 0), ImageChops.subtract(m, lit))
    d.ellipse([104, 84, 168, 132], fill=(248, 252, 224, 255))
    im.resize((200, 200), Image.LANCZOS).save(OUT / "dango.png")
    print("  art/src/dango.png")


def lines(name, seed):
    """集中線: 細長い三角を、ふちから真ん中へ"""
    rng, im = random.Random(seed), Image.new("L", (W * SS, H * SS), 255)
    d, a = ImageDraw.Draw(im), 0.0
    cx, cy, R = W * SS / 2, H * SS / 2, 1300 * SS
    while a < 2 * math.pi:
        w = rng.uniform(0.002, 0.014)
        r = rng.uniform(0.62, 0.98)
        x, y = cx + W * SS / 2 * r * math.cos(a), cy + H * SS / 2 * r * math.sin(a)
        d.polygon([(x, y), (cx + R * math.cos(a - w), cy + R * math.sin(a - w)), (cx + R * math.cos(a + w), cy + R * math.sin(a + w))], fill=0)
        a += w * 2 + rng.uniform(0.004, 0.05)
    im.resize((W, H), Image.LANCZOS).convert("RGB").save(OUT / f"{name}.png")
    print(f"  art/src/{name}.png")


def main():
    print("[make_art] 絵を描く")
    OUT.mkdir(parents=True, exist_ok=True)
    c = Paper()
    room(c)
    desk(c)
    c.save("bg", rgb=True)
    c = Paper((0, 255, 0, 255))
    desk(c)
    c.save("desk", rgb=True)
    for n in ("kamae", "tame", "obake", "tsuku", "guru"):
        child(n).save(f"ko_{n}")
        child(n, only_arm=True).save(f"ko_{n}_arm", rgb=True)
    near = dict(zoom=2.0, at=(600, 400))                   # 寄りのカットは、寄って描き直す（引きの絵を大きくすると、線がぼける）
    c = Paper(**near)
    room(c)
    c.save("bg_yori", rgb=True)
    child("kamae", **near).save("ko_yori")
    dango()
    lines("lines_0", 1)
    lines("lines_1", 2)


if __name__ == "__main__":
    main()
