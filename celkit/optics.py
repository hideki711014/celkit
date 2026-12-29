"""撮影の仕上げ（差し込む光 light・にじみ bloom・ボケ blur）。`celkit film` と `celkit previz --edit` が使う

書いたカットと層にだけ効く。書かなければ、絵は 1 画素も変わらない。描いた絵の形は変えず、重ねた画面に光を足すか、層をぼかすだけ。
使うと画面はやわらかく、今のアニメの撮影に近くなり、そのぶん、線と色がくっきりしたセル画らしさはうすれる。どちらにするかは、作る人が選ぶ。
--plain を付けて撮ると、設定を書いたまま、仕上げを入れない版を別の名前（.plain）で書き出すので、見比べて選べる。

  "light": {"at": [1.05, -0.2], "color": "#fff0cf", "strength": 0.22, "size": 1.25, "rays": 0.5, "sway": 1}
      差し込む光。at（必ず書く）は光の元の場所（画面の横・縦 0〜1。画面の外でもよい）。向きは、描いた影の向きに合わせる（影が左へ落ちていれば、右上）。
      strength: 強さ、size: 届く広さ（画面の高さの何倍か）、rays: 光の筋（0 で筋なし）、sway: 筋のゆれ（0 で止める）
  "bloom": {"amount": 0.3, "size": 26, "start": 0.6}
      にじみ。明るい所（start から上。0〜1）の光を、size px（1920 幅）でまわりへ広げる。true なら、この値で入れる
      どちらも、film（か previz.edit）に書けば全部のカットに、カットに書けばそのカットに効く。カットでは、変える所だけを書く。false なら、そのカットには入れない
  "blur": 6   {"r": 18, "shine": 14, "area": [0, 0.645, 1, 1]}
      ボケ（film の層と、{ } で書いた bg）。r はレンズの丸の半径（1920 幅の画面の px）。shine は、小さなきらめき（海の照り返し・木もれ日・夜の灯り）を何倍に光らせて、
      丸い玉に開くか。area は、きらめきを探す所（絵の [左, 上, 右, 下] 0〜1）。雲の筆あとも小さくて明るいので、海なら海の中だけにする
"""
from __future__ import annotations

import json
import math

import cv2
import numpy as np
from PIL import Image

from . import checks
from .util import hex_rgb

LUM = np.array([.2126, .7152, .0722], np.float32)
LIGHT = {"color": "#fff0cf", "strength": .22, "size": 1.25, "rays": .5, "sway": 1}
BLOOM = {"amount": .3, "size": 26, "start": .6}


# ---------------------------------------------------------------- 設定
def settings(base: dict, own: dict, where: str, whole: str) -> dict:
    """カットに入れる {"light": 値, "bloom": 値}（入れないものは None）。base: 全部のカットの設定（film か previz.edit）、own: カットの設定。where・whole: 知らせに使う、それぞれの場所"""
    out = {}
    for k, DEF, rules, eg in (("light", LIGHT, checks.LIGHT_VALUES, '{"at": [1.05, -0.2], "strength": 0.22}'), ("bloom", BLOOM, checks.BLOOM_VALUES, '{"amount": 0.3}')):
        for d, at in ((base, whole), (own, where)):
            v = d.get(k)
            if v is not None and not isinstance(v, (bool, dict)):
                raise SystemExit(f"{at} の {k} は、{eg} のように {{ }} で書くか、入れないなら false にしてください（いまは {json.dumps(v, ensure_ascii=False)}）")
            checks.values(v if isinstance(v, dict) else {}, rules, f"{at} の {k}")
        b, o = base.get(k), own.get(k)
        if o is False or o is None and b in (None, False):
            out[k] = None
            continue
        given = {a: v for d in (b, o) if isinstance(d, dict) for a, v in d.items() if v is not None}
        if k == "light" and "at" not in given:
            raise SystemExit(f"{where if o is not None else whole} の light には、光の元の場所 at も書いてください: {eg}"
                             "（画面の横・縦 0〜1。画面の外でもよい。向きは、描いた影の向きに合わせます。影が左へ落ちていれば、右上）")
        out[k] = {a: given.get(a, DEF.get(a)) for a in rules}
    return out


def blur_of(v) -> tuple | None:
    """層の blur → (半径, きらめきの強さ, きらめきを探す所) か None（ぼかさない）"""
    b = v if isinstance(v, dict) else {"r": v or 0}
    return (float(b["r"]), float(b.get("shine") or 0), tuple(b.get("area") or (0, 0, 1, 1))) if b["r"] else None


def _on(c: dict) -> list[str]:
    """film のカット c（load_cfg を通したもの）に入る仕上げの名前"""
    soft = sum(1 for L in [c.get("bg"), *(c.get("layers") or [])] if isinstance(L, dict) and blur_of(L.get("blur")))
    return [w for k, w in (("light", "差し込む光"), ("bloom", "にじみ")) if c.get(k)] + ([f"ボケ {soft} 枚"] if soft else [])


def tell(on: dict, plain: bool) -> None:
    """どのカットに仕上げが入るかを知らせる。on: {カット: [仕上げの名前]}"""
    on = {n: w for n, w in on.items() if w}
    if plain:
        print("  --plain: " + (f"撮影の仕上げを入れずに撮ります（書いてあるカット: {'・'.join(on)}）" if on else "撮影の仕上げが書かれていないので、いつもと同じ絵になります"))
    elif on:
        print(f"  撮影の仕上げ: {'、'.join(f'{n}（{chr(12539).join(w)}）' for n, w in on.items())}。入れない版も見るなら --plain")


def film_look(cuts: dict, plain: bool) -> None:
    """film の撮影の仕上げを知らせる。plain なら、カットの設定から外す"""
    tell({n: _on(c) for n, c in cuts.items()}, plain)
    if plain:
        for c in cuts.values():
            c["light"] = c["bloom"] = None
            for L in [c.get("bg"), *(c.get("layers") or [])]:
                if isinstance(L, dict):
                    L.pop("blur", None)


# ---------------------------------------------------------------- 層のボケ
def _ramp(x, a, b):
    """a 以下は 0、b 以上は 1、あいだはなめらかに"""
    t = np.clip((x - a) / max(1e-6, b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _disc(r: float) -> np.ndarray:
    """半径 r（px）の丸（合わせて 1）。ふちは 1 px でなめらかに"""
    n = math.ceil(r + 1)
    y, x = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
    k = np.clip(r + .5 - np.hypot(x, y), 0, 1)
    return k / k.sum()


def _room(al: np.ndarray, r: float) -> int:
    """ぼかした絵が、台紙のはしで切れないように足す余白（px）。はしまで描いた絵（背景・横に流す帯）には足さない"""
    if max(al[0].max(), al[-1].max(), al[:, 0].max(), al[:, -1].max()) > 0 or not al.any():
        return 0
    y, x = np.flatnonzero(al.any(1)), np.flatnonzero(al.any(0))
    return max(0, math.ceil(r + 1) - int(min(y[0], x[0], len(al) - 1 - y[-1], al.shape[1] - 1 - x[-1])))


def lens(im: Image.Image, r: float, shine: float = 0.0, area=(0, 0, 1, 1)) -> tuple[Image.Image, int]:
    """絵 im を、半径 r（絵の px）の丸いレンズでぼかす → (絵, まわりに足した余白 px)。
    色の値のままぼかすと、明るい点が灰色に沈むので、光の量にしてからぼかす"""
    whole = im.mode == "RGB"
    a = np.asarray(im.convert("RGBA"), np.float32) / 255
    h, w = a.shape[:2]
    m = _room(a[..., 3], r)
    if m:
        a = np.pad(a, ((m, m), (m, m), (0, 0)))
    c, al = a[..., :3] ** 2.2, a[..., 3:4]
    if shine:                                                  # まわりより明るい小さな点だけを光らせる（雲のような広い白まで光らせると、白くつぶれて太る）
        lum = (a[..., :3] @ LUM) * al[..., 0]
        k = max(3, int(r * .8) | 1)
        around = cv2.morphologyEx(lum, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        inside = np.zeros_like(lum)
        inside[m + round(area[1] * h):m + round(area[3] * h), m + round(area[0] * w):m + round(area[2] * w)] = 1
        c = c * (1 + shine * inside * _ramp(lum - around, .12, .45))[..., None]
    x = cv2.filter2D(np.dstack([c * al, al]), cv2.CV_32F, _disc(r), borderType=cv2.BORDER_REPLICATE)
    al = np.clip(x[..., 3:4], 0, 1)
    c = np.clip(x[..., :3] / np.maximum(al, 1e-4), 0, 1) ** (1 / 2.2)
    out = (np.dstack([c, al]) * 255 + .5).astype(np.uint8)
    return (Image.fromarray(out[..., :3].copy(), "RGB") if whole else Image.fromarray(out, "RGBA")), m


# ---------------------------------------------------------------- 画面の光
def _soft(x: np.ndarray, s: float) -> np.ndarray:
    """大きくぼかす（小さくしてからぼかすので速い）"""
    h, w = x.shape[:2]
    q = max(1, int(s / 6))
    y = cv2.resize(x, (max(1, w // q), max(1, h // q)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(y, (0, 0), max(.01, s / q)), (w, h), interpolation=cv2.INTER_CUBIC)


def bloom(fr: np.ndarray, amount: float, size: float, start: float) -> np.ndarray:
    """明るい所の光を、まわりへ広げて足す"""
    s = size * fr.shape[1] / 1920
    hl = fr * _ramp(fr @ LUM, start, 1.0)[..., None]
    return 1 - (1 - fr) * (1 - amount * np.clip(.6 * _soft(hl, s) + .4 * _soft(hl, s * 3), 0, 1))


def _beams(W: int, H: int, t: float, at, size: float, rays: float, sway: float) -> np.ndarray:
    """at から広がる光の強さ（0〜1）。太い筋と細い筋を重ね、1 本ずつ別の速さで少しだけゆらす"""
    q = 4                                                      # なめらかな光なので、1/4 の大きさで作る
    y, x = np.mgrid[0:max(1, H // q), 0:max(1, W // q)].astype(np.float32)
    dx, dy = (x * q / W - at[0]) * W / H, y * q / H - at[1]
    d, th = np.hypot(dx, dy), np.arctan2(dy, dx)
    rng = np.random.default_rng(3)
    s = np.zeros_like(d)
    for f, g in ((7, 1), (13, .7), (23, .45)):
        s += g * np.sin(th * f + rng.uniform(0, 6.28) + .35 * sway * math.sin(t * rng.uniform(.3, .6) + rng.uniform(0, 6.28)))
    v = np.exp(-(d / size) ** 2 * 1.2) * (1 - rays + rays * _ramp(s / 2.15, -.2, .9))
    return cv2.resize(v, (W, H), interpolation=cv2.INTER_CUBIC)


def light(fr: np.ndarray, t: float, at, color: str, strength: float, size: float, rays: float, sway: float) -> np.ndarray:
    """画面に、t 秒の差し込む光を足す"""
    c = np.array(hex_rgb(color, "light の color"), np.float32) / 255
    v = np.clip(_beams(fr.shape[1], fr.shape[0], t, at, size, rays, sway), 0, 1)[..., None] * strength
    return 1 - (1 - fr) * (1 - v * c)


def moves(S: dict) -> bool:
    """光の筋がゆれるか（ゆれるなら、止めの絵でも 1 コマずつちがう画面になる）"""
    L = S["light"]
    return bool(L and L["strength"] and L["rays"] and L["sway"])


def shine(fr: np.ndarray, S: dict, i: int, fps: float) -> np.ndarray:
    """コマ i の画面 fr（0〜1）に、差し込む光とにじみを足す。S は settings の値"""
    if not (S["light"] or S["bloom"]):
        return fr
    fr = np.clip(fr, 0, 1)
    if S["light"]:
        fr = light(fr, i / fps, **S["light"])
    if S["bloom"]:
        fr = bloom(fr, **S["bloom"])
    # 空のようななめらかな色に段が出ないように、目に見えない細かい粒を混ぜる
    return np.clip(fr + (np.random.default_rng(i).random(fr.shape, np.float32) - .5) / 255, 0, 1)
