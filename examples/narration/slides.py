"""解説の画面「中割りってなに？」（celkit narrate の content.slides の作例。solo と duo で使う）。

celkit narrate が呼ぶもの:
  css(L)            画面の決まり（L は割り付け: corners・sub など）
  html(name, k, L)  画面の名前（narration.json の content.keys）ごとの中身。k は動く画面のコマの番号
  anim(name)        動く画面のコマの並び (seq, くり返しの始まり)。動かない画面は None

お辞儀の 8 枚は bow/（原画 1・8 と中割り 6 枚。1 秒 8 枚）。頭の重心の動いた幅は 1・34・58・58・53・43・16 px で、
動き始めと終わりが詰まっている（画面の点と目盛りは、この測った位置をそのまま使う）。
"""
import base64
import io
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BOW = HERE / "bow"
ACC = "#e8664a"      # 原画・強調
SUBC = "#4f7fb0"     # 中割り
CROP = (50, 40, 640, 1140)    # 8 枚の不透明な所の合わせた範囲（x 68〜610、y 64〜1118）に少し余白
CROP_H = (170, 40, 650, 470)  # 重ね絵は頭と肩の所だけ（頭の重心の点が大きく見えるように）
HEAD = [(272, 172), (273, 172), (306, 178), (359, 202), (407, 235), (435, 280), (441, 322), (445, 338)]  # 頭の重心（絵の座標）

# お辞儀のコマ（再生の絵）: 1 枚 3 コマ（1 秒 8 枚）。はじめ 0.3 秒止め、下げて 0.75 秒止め、上げて 0.75 秒止め、をくり返す
PLAY = [0] * 7 + [i for i in range(8) for _ in range(3)] + [7] * 18 + [i for i in range(7, -1, -1) for _ in range(3)] + [0] * 18


def b64(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@lru_cache(None)
def bow_imgs(h: int) -> tuple:
    out = []
    for i in range(8):
        im = Image.open(BOW / f"{i + 1:02d}.png").convert("RGBA").crop(CROP)
        w = round(im.width * h / im.height)
        out.append(b64(im.resize((w, h), Image.LANCZOS)))
    return tuple(out)


@lru_cache(None)
def onion(h: int, hl: bool) -> str:
    """8 枚を薄く重ねた絵（オニオンスキン）に、頭の重心の点を描く。"""
    s = h / (CROP_H[3] - CROP_H[1])
    W = round((CROP_H[2] - CROP_H[0]) * s)
    base = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    for i in range(8):
        im = Image.open(BOW / f"{i + 1:02d}.png").convert("RGBA").crop(CROP_H).resize((W, h), Image.LANCZOS)
        a = 0.55 if i in (0, 7) else 0.28
        im.putalpha(im.getchannel("A").point(lambda v, a=a: int(v * a)))
        base.alpha_composite(im)
    d = ImageDraw.Draw(base)
    pts = [((x - CROP_H[0]) * s, (y - CROP_H[1]) * s) for x, y in HEAD]
    d.line(pts, fill=(120, 110, 100, 220), width=4)
    r = max(9, round(h * 0.02))
    for i in (1, 2, 3, 4, 5, 6, 0, 7):   # 原画の点（1・8）を上に描く（1 と 2 は 1 px しか離れていない）
        x, y = pts[i]
        end = i in (0, 1, 2, 5, 6, 7)
        c = (232, 102, 74, 255) if (hl and end) or i in (0, 7) else (79, 127, 176, 255)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c, outline=(255, 255, 255, 255), width=3)
    return b64(base)


@lru_cache(None)
def chart(hl: bool) -> str:
    """頭の重心の動いた道のりを、横 1 本の目盛りにした絵（タイミングの目盛り）。"""
    dist = [0.0]
    for (x0, y0), (x1, y1) in zip(HEAD, HEAD[1:]):
        dist.append(dist[-1] + math.hypot(x1 - x0, y1 - y0))
    W, L, R = 860, 40, 820
    xs = [L + (R - L) * v / dist[-1] for v in dist]
    ticks = ""
    lab = list(xs)
    for i in range(7):
        if lab[i + 1] - lab[i] < 30:   # 1 と 2 は 1 px しか離れていない（動き始めはほとんど動かない）
            mid = (lab[i] + lab[i + 1]) / 2
            lab[i], lab[i + 1] = mid - 15, mid + 15
    for i, x in enumerate(xs):
        key = i in (0, 7)
        c = ACC if key or (hl and i in (0, 1, 2, 5, 6, 7)) else SUBC
        hgt = 54 if key else 36
        ticks += (f'<line x1="{x:.1f}" y1="{70 - hgt / 2}" x2="{x:.1f}" y2="{70 + hgt / 2}" stroke="{c}" stroke-width="{6 if key else 5}" stroke-linecap="round"/>'
                  f'<text x="{lab[i]:.1f}" y="{136}" font-size="32" text-anchor="middle" fill="{c}" font-weight="700">{i + 1}</text>')
    brk = ""
    if hl:
        for a, b in ((xs[0], xs[2]), (xs[5], xs[7])):
            brk += (f'<path d="M{a - 6:.1f} 28 L{a - 6:.1f} 16 L{b + 6:.1f} 16 L{b + 6:.1f} 28" fill="none" stroke="{ACC}" stroke-width="4"/>'
                    f'<text x="{(a + b) / 2:.1f}" y="4" font-size="36" text-anchor="middle" fill="{ACC}" font-weight="800">つめる</text>')
    return (f'<svg width="{W}" height="150" viewBox="0 -24 {W} 174" style="overflow:visible">'
            f'<line x1="{L - 10}" y1="70" x2="{R + 10}" y2="70" stroke="#b9b2a3" stroke-width="4"/>{ticks}{brk}</svg>')


def center_x(L: dict) -> int:
    """大きな絵の真ん中: 人のいない所の真ん中あたり（右下だけなら 700、左下だけなら 1220、両方なら 960）。"""
    c = set(L["corners"])
    return 960 if c == {"right", "left"} else (700 if c == {"right"} else 1220)


def fig(i: int, h: int, tag=None, cls="") -> str:
    t = ""
    if tag == "key":
        t = '<div class="tag key">原画</div>'
    elif tag == "mid":
        t = '<div class="tag mid">中割り</div>'
    return f'<div class="fig {cls}"><img src="{bow_imgs(460)[i]}" style="height:{h}px">{t}</div>'


def anim(name: str):
    return (PLAY, 7) if name == "play" else None


def html(name: str, k: int, L: dict) -> str:
    bx = center_x(L)
    if name == "title":
        return ('<div class="top center"><div class="eyebrow">アニメの作り方</div>'
                '<div class="title">中割りってなに？</div><div class="sub">おじぎの動きで見てみよう</div></div>')
    if name in ("keys_plain", "keys", "keys_q"):
        tag = None if name == "keys_plain" else "key"
        gap = '<div class="gap">？</div>' if name == "keys_q" else '<div class="gap empty"></div>'
        return f'<div class="top row">{fig(0, 460, tag)}{gap}{fig(7, 460, tag)}</div>'
    if name == "fill":
        figs = "".join(fig(i, 440, "key" if i in (0, 7) else "mid", "tight") for i in range(8))
        return f'<div class="top row">{figs}</div>'
    if name == "play":
        return (f'<div class="big" style="left:{bx - 230}px"><img src="{bow_imgs(800)[k]}" style="height:800px">'
                f'<div class="cnt">{k + 1}</div></div>'
                f'<div class="note" style="left:{bx - 560}px">1 秒に 8 枚<br><span class="key">原画 2 枚</span> ＋ <span class="mid">中割り 6 枚</span></div>')
    if name in ("spacing", "spacing_hl"):
        hl = name == "spacing_hl"
        return (f'<div class="onion" style="left:{bx - 270}px"><img src="{onion(500, hl)}"></div>'
                f'<div class="chartbox" style="left:{bx - 430}px"><div class="clab">頭の動いた幅</div>{chart(hl)}</div>')
    if name == "summary":
        return ('<div class="top center"><div class="eyebrow">まとめ</div>'
                '<div class="title s">中割りは<br><span class="acc">両はしを つめる</span></div></div>')
    raise SystemExit(f"画面の名前「{name}」は nakawari_slides にありません")


def css(L: dict) -> str:
    return f"""
.top{{position:absolute;left:60px;right:60px;top:40px;height:540px;display:flex;align-items:center;justify-content:center;}}
.center{{flex-direction:column;text-align:center;}}
.row{{gap:18px;}}
.fig{{position:relative;display:flex;flex-direction:column;align-items:center;}}
.fig.tight{{margin:0 -14px;}}
.tag{{margin-top:6px;font-size:38px;font-weight:800;padding:2px 18px;border-radius:12px;color:#fff;}}
.tag.key{{background:{ACC};}}
.tag.mid{{background:{SUBC};font-size:30px;}}
.gap{{width:560px;height:440px;margin:0 30px 56px;border:5px dashed #cfc7b6;border-radius:24px;display:flex;align-items:center;justify-content:center;
  font-size:160px;font-weight:800;color:{ACC};}}
.gap.empty{{border-color:transparent;}}
.eyebrow{{font-size:42px;color:{ACC};font-weight:700;letter-spacing:.15em;}}
.title{{font-size:120px;font-weight:800;margin-top:20px;letter-spacing:.03em;}}
.title.s{{font-size:100px;line-height:1.3;}}
.sub{{font-size:50px;color:#6b6676;margin-top:30px;}}
.acc{{color:{ACC};}}
.big{{position:absolute;top:40px;width:460px;display:flex;justify-content:center;}}
.cnt{{position:absolute;right:-60px;top:10px;font-size:64px;font-weight:800;color:#b9b2a3;}}
.note{{position:absolute;top:120px;width:420px;font-size:40px;line-height:1.6;font-weight:700;text-align:right;white-space:nowrap;}}
.note .key{{color:{ACC};}} .note .mid{{color:{SUBC};}}
.onion{{position:absolute;top:30px;}}
.chartbox{{position:absolute;top:556px;width:860px;}}
.clab{{font-size:30px;color:#6b6676;font-weight:700;margin:0 0 22px 30px;}}
"""
