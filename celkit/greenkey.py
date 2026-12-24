"""緑（#00FF00）の上に描かせた絵から、緑を抜いて透明度つきの絵にする（AI を使わない、手元だけの抜き）。

緑らしさ（G − R と B の大きい方）が t0 以下は絵、t1 以上は抜く。間はまぜ、まじった縁は緑を引いて元の色に戻す。
線画の縁に乗った緑みは、緑が赤と青の大きい方を越えないように抑える。

    from celkit.greenkey import key_file
    key_file("fg_green.png", "fg.png")                    元の大きさで
    key_file("layer.jpg", "layer.png", size=(3407, 426))   縮めるときは、透明度をかけてから縮めて割り戻す（縁に黒や緑のふちが出ない）
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

T0, T1 = 40.0, 150.0


def _box(x: np.ndarray, r: int) -> np.ndarray:
    """(H, W, C) の縦横 (2r+1) の平均（端は、はみ出た所を数えない）"""
    for ax in (0, 1):
        n = x.shape[ax]
        cs = np.cumsum(np.concatenate([np.zeros_like(np.take(x, [0], axis=ax)), x], axis=ax), axis=ax)
        i = np.arange(n)
        hi, lo = np.minimum(i + r + 1, n), np.maximum(i - r, 0)
        x = (np.take(cs, hi, axis=ax) - np.take(cs, lo, axis=ax)) / np.expand_dims(hi - lo, tuple(k for k in range(x.ndim) if k != ax))
    return x


def key_green(rgb: np.ndarray, t0: float = T0, t1: float = T1):
    """(H, W, 3) の絵 → (色 float, 透明度 0〜1, 見つけた緑の色)"""
    f = rgb.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    gr = g - np.maximum(r, b)
    bgmask = gr > 200
    bg = np.median(f[bgmask], axis=0) if bgmask.any() else np.array([0, 255, 0], np.float32)
    a = np.clip((t1 - gr) / (t1 - t0), 0, 1)
    # 縁の色は、見せる透明度 a（きれいに抜くため細めにしてある）ではなく、まじり具合そのもの ac で緑を引いて戻す。
    # a で割ると緑を引きすぎて、縁が赤紫になる（太鼓など）
    bg_gr = max(float(bg[1] - max(bg[0], bg[2])), 1.0)
    ac = np.clip(1 - np.maximum(gr, 0) / bg_gr, 1e-3, 1)
    fg = (f - (1 - ac)[..., None] * bg) / ac[..., None]
    fg = np.where((a > 0.999)[..., None], f, fg)
    fg = np.clip(fg, 0, 255)
    # 縁（まじった所）の色は、すぐ内側の絵の色（たいてい線の色）を使う。緑を引いて戻す色は、
    # 絵の色の緑の量が分からないので、赤い物の縁が黄緑によごれる（提灯・綱など）
    solid = (a >= 0.98).astype(np.float32)[..., None]
    left = a < 0.98
    for r in (1, 2, 4, 8):
        if not left.any():
            break
        bs = _box(solid, r)[..., 0]
        ok = left & (bs > 1e-3)
        fg = np.where(ok[..., None], _box(f * solid, r) / np.maximum(bs, 1e-3)[..., None], fg)
        left = left & ~ok
    soft = a < 0.999                    # まじった所と、そのまわり 3 px
    soft = np.asarray(Image.fromarray(soft.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(7))) > 0
    # 緑は赤と青の大きい方まで。暗い縁（線）は、赤と青の間まで下げる（暗い線は緑みが目立ち、黄緑の線になる）
    lum = fg[..., 0] * 0.3 + fg[..., 1] * 0.59 + fg[..., 2] * 0.11
    k = np.clip((lum - 60) / 120, 0, 1)
    gcap = k * np.maximum(fg[..., 0], fg[..., 2]) + (1 - k) * (fg[..., 0] + fg[..., 2]) / 2
    fg[..., 1] = np.where(soft, np.minimum(fg[..., 1], gcap), fg[..., 1])
    return fg, a, bg


def _bleed(c: np.ndarray, al: np.ndarray) -> np.ndarray:
    """透明な所の色を、近くの絵の色で埋める（拡大・なめらかな補間で、縁に透明な所の色がにじまないように）"""
    hole = al < 1 / 255
    if not hole.any() or hole.all():
        return c
    pm = c * al[..., None]
    for r in (2, 8, 32, 128):
        bp = _box(pm, r)
        ba = _box(al[..., None], r)[..., 0]
        ok = hole & (ba > 1e-4)
        c = np.where(ok[..., None], bp / np.maximum(ba, 1e-4)[..., None], c)
        hole = hole & ~ok
        if not hole.any():
            break
    return c


def to_rgba(fg: np.ndarray, a: np.ndarray, size=None) -> Image.Image:
    """色と透明度 → RGBA の絵。size があれば、透明度をかけてから縮めて割り戻す。透明な所の色は近くの絵の色で埋める"""
    if size is None or tuple(size) == (fg.shape[1], fg.shape[0]):
        c, al = fg.astype(np.float32), a.astype(np.float32)
    else:
        pm = Image.fromarray(np.clip(fg * a[..., None], 0, 255).astype(np.uint8))
        al = Image.fromarray((a * 255).astype(np.uint8))
        pm = np.asarray(pm.resize(tuple(size), Image.LANCZOS)).astype(np.float32)
        al = np.asarray(al.resize(tuple(size), Image.LANCZOS)).astype(np.float32) / 255
        with np.errstate(divide="ignore", invalid="ignore"):
            c = np.where(al[..., None] > 1e-3, pm / np.maximum(al, 1e-3)[..., None], 0)
    c = _bleed(np.clip(c, 0, 255), np.clip(al, 0, 1))
    return Image.fromarray(np.dstack([np.clip(c, 0, 255), np.clip(al * 255, 0, 255)]).round().astype(np.uint8), "RGBA")


def key_file(src, dst, size=None, t0: float = T0, t1: float = T1) -> float:
    """緑の上の絵 src を抜いて dst（PNG）に書く。残した所の割合（0〜1）を返す"""
    rgb = np.asarray(Image.open(src).convert("RGB"))
    fg, a, _ = key_green(rgb, t0, t1)
    to_rgba(fg, a, size).save(Path(dst))
    return float(a.mean())
