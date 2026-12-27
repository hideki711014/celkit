"""絵の下ごしらえ: 緑の背景を抜いてセルにする、口やまばたきの表を 1 枚ずつに分ける。

art.json（場面フォルダの art/ に置く）に書いた手順を順にやる:
{
  "frame": [1672, 941],                       // 元の絵の大きさ（置き場所の基準）
  "cels":   [{"name": "table", "src": "src/table.png", "key": "green"}],   // key: green（緑を抜く・既定）/ alpha（PNG の透明度をそのまま）/ none
                                              //   / nb3（Nano Banana 3 の切り抜きを使う。先に python -m celkit cutout。celkit/redraw.py）
  "copies": [{"name": "bg", "src": "src/bg.png"}],
  "sheets": [{"name": "mouth", "src": "src/mouths.png", "parts": ["X","A","I","U","E","O","N"]}]
}
出力: art/cels/<name>.png と art/cels/index.json（元の絵の中の位置）

人物のポーズ（poses[]）に "grade": "night"（または {"knee": 8, "k": 0.55, "chroma": 0.6, "cool": 8}）と書くと、
セルの色を、いちばん細かい絵（4K の清書の紙から切り出した絵）で夜の色に塗ってから縮める（形・透明度はセルのまま）。
映像の中で暗くする（scene.json の lighting の dark・tint）と、小さく縮めたあとの絵をさらに沈めるので、
髪などの暗い所の中の描き分けがつぶれる。明るさをあとで落とさず、はじめから暗くした絵を作る。
grade を使う人物は、scene.json の lighting の layers から外す（二重に暗くしない）。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .util import alpha_of, is_num, read_json, read_kept, write_json


_warned: set = set()   # 1 回だけ知らせる


def key_alpha(rgb: np.ndarray, lo: float = 18, hi: float = 70, clean: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """緑の強さ（g − max(r, b)）から透明度を出し、縁の緑かぶりを消す。"""
    r, g, b = [rgb[..., i].astype(np.float32) for i in range(3)]
    spill = g - np.maximum(r, b)
    alpha = 1.0 - np.clip((spill - lo) / (hi - lo), 0, 1)
    # 小さなごみと穴を掃除する
    solid = alpha > 0.5
    if clean:
        solid = ndimage.binary_opening(solid, iterations=1)
    lab, n = ndimage.label(solid)
    if n:
        sizes = ndimage.sum(solid, lab, range(1, n + 1))
        keep = np.isin(lab, 1 + np.where(sizes >= 60)[0])
        alpha = np.where(keep | (alpha < 0.5), alpha, 0)
        alpha = np.where(ndimage.binary_dilation(keep, iterations=2), alpha, 0)
    out = rgb.astype(np.float32).copy()
    out[..., 1] = np.minimum(g, np.maximum(r, b) + np.clip(spill, 0, None) * 0.15)
    return out.clip(0, 255).astype(np.uint8), alpha


def bare_alpha(im: Image.Image) -> bool:
    """背景が透明な PNG で、透明な所の下が緑でない絵か（緑を抜くと、透明な所がまっ黒になる絵）。"""
    if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
        return False
    a = np.asarray(im.convert("RGBA"))
    clear = a[..., 3] < 8
    if clear.mean() < 0.01:
        return False
    r, g, b = [a[..., i][clear].astype(np.int16) for i in range(3)]
    return float((g - np.maximum(r, b) > 40).mean()) < 0.5


def own_alpha(p: Path) -> bool:
    """もう透明度を持っている絵か（切り抜かずに、そのまま使う）"""
    with Image.open(p) as im:
        return im.mode == "RGBA" or alpha_of(im) is not None


def cut(src: Path, key: str | None = "green", clean: bool = True) -> Image.Image:
    if key == "alpha":  # 透明度を持った PNG（コードで切り分けた絵など）は、そのまま使う
        return Image.open(src).convert("RGBA")
    im = Image.open(src)
    if key == "green" and bare_alpha(im):   # 緑の上でなく、はじめから背景が透明な絵
        if str(src) not in _warned:
            _warned.add(str(src))
            print(f"  {Path(src).name}: 背景が透明な PNG なので、緑を抜かずにそのまま使った")
        return im.convert("RGBA")
    im = im.convert("RGB")
    rgb = np.asarray(im)
    if key != "green":
        a = np.ones(rgb.shape[:2], np.float32)
        return Image.fromarray(np.dstack([rgb, (a * 255).astype(np.uint8)]), "RGBA")
    rgb2, a = key_alpha(rgb, clean=clean)
    return Image.fromarray(np.dstack([rgb2, (a * 255).astype(np.uint8)]), "RGBA")


def cut_src(art: Path, rel: str, key: str | None = "green", rgb: str = "source") -> Image.Image:
    """art からの相対パスの絵を切り抜く。key が "nb3" なら、Nano Banana 3 の切り抜き（python -m celkit cutout）を使う。
    まだ切り抜いていなければ、緑を抜く。"""
    if key == "nb3":
        from .redraw import load_cutout
        got = load_cutout(art, rel, rgb)
        if got is not None:
            return got[0]
        if rel not in _warned:
            _warned.add(rel)
            print(f"  ⚠ {rel}: Nano Banana 3 の切り抜きがまだないので、緑を抜いた（python -m celkit cutout）")
        key = "green"
    return cut(art / rel, key)


def bleed(img: Image.Image, solid: float = 0.97) -> Image.Image:
    """半透明のふち（緑を抜いた残り）の色を、いちばん近い不透明な所の色にかえる（透明度はそのまま）。
    逆光のふち（明るい髪のふちなど）は、緑と混ざって黄緑の筋が残りやすい。art.json の cels で "bleed": true。"""
    a = np.asarray(img).copy()
    # ふちの近くの黄緑・オリーブ色（緑と混ざって、緑の強さでは抜けなかった所。g ≧ r で、b が低い）は、絵ではないので消す。
    # 人物の色（肌・髪・服）は r が g より大きいので、かからない
    r, g, b = [a[..., i].astype(np.int16) for i in range(3)]
    near = ndimage.binary_dilation(a[..., 3] < 128, iterations=16)
    a[..., 3] = np.where(near & (g >= r - 4) & (b < 0.75 * g), 0, a[..., 3])
    edge = a[..., 3] < solid * 255
    _, (iy, ix) = ndimage.distance_transform_edt(edge, return_indices=True)
    a[..., :3] = np.where(edge[..., None], a[iy, ix, :3], a[..., :3])
    return Image.fromarray(a, "RGBA")


def erase(img: Image.Image, boxes: list[list[int]], grow: int = 6) -> Image.Image:
    """描き込まれた部品（目など）を消す。箱の中の「暗くて色の薄い所」だけを、まわりの明るい色で埋める。
    鼻のように色の濃い部品が箱にかかっていても、そこは残る。"""
    a = np.asarray(img).astype(np.float32).copy()
    rgb = a[..., :3]
    lum = rgb.mean(axis=2)
    sat = (rgb.max(axis=2) - rgb.min(axis=2)) / 255.0  # 色の濃さ（暗い色でも大きくならない測り方）
    for x, y, w, h in boxes:
        x0, y0, x1, y1 = x - grow, y - grow, x + w + grow, y + h + grow
        ring = np.concatenate([rgb[y0 - 8 : y0, x0:x1].reshape(-1, 3), rgb[y0:y1, x0 - 8 : x0].reshape(-1, 3),
                               rgb[y0:y1, x1 : x1 + 8].reshape(-1, 3)])
        bright = ring[ring.mean(axis=1) > np.percentile(ring.mean(axis=1), 40)]
        snow = np.median(bright, axis=0)
        box = np.zeros(lum.shape, bool)
        box[y0:y1, x0:x1] = True
        mask = box & (sat < 0.2) & (lum < snow.mean() - 12)
        mask = ndimage.binary_dilation(mask, iterations=2) & box & (sat < 0.2)
        # 塗る強さを少しぼかして、ふちをなじませる
        soft = ndimage.gaussian_filter(mask.astype(np.float32), 1.2)
        soft = np.maximum(soft, mask * 1.0)[..., None]
        rgb[:] = rgb * (1 - soft) + snow[None, None, :] * soft
    a[..., :3] = rgb
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), img.mode)


def bbox(img: Image.Image, pad: int = 2) -> tuple[int, int, int, int]:
    a = np.asarray(img)[..., 3] > 8
    ys, xs = np.where(a)
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1, y1 = min(img.width, xs.max() + 1 + pad), min(img.height, ys.max() + 1 + pad)
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)


def split_parts(img: Image.Image, count: int) -> list[Image.Image]:
    """横 1 列に並んだ絵を count 個に分ける。小さな部品（両目など）は、間のすき間がいちばん広いところで区切ってまとめる。"""
    a = np.asarray(img)[..., 3] > 40
    a = ndimage.binary_closing(a, iterations=3)
    lab, n = ndimage.label(a)
    objs = ndimage.find_objects(lab)
    comps, small = [], 0
    for i, sl in enumerate(objs):
        size = int((lab[sl] == i + 1).sum())
        if size < 80:
            small += size > 12
            continue
        comps.append((sl[1].start, sl[1].stop, sl[0].start, sl[0].stop))
    if len(comps) < count:
        raise SystemExit(f"部品が {len(comps)} 個しか見つかりません（{count} 個ほしい）"
                         + (f"。小さな点 {small} 個は数えていません" if small else ""))
    comps.sort()
    notes = [f"小さな点 {small} 個は、ごみとして数えていません"] if small else []
    # 横方向のすき間で count 組に分ける
    gaps = [(comps[i + 1][0] - max(c[1] for c in comps[: i + 1]), i) for i in range(len(comps) - 1)]
    order = sorted(gaps, reverse=True)
    cuts = sorted(i for _, i in order[: count - 1])
    if 1 < count < len(comps) and order[count - 2][0] < order[count - 1][0] * 1.3:   # 組の間と、組の中（左右の目の間）の広さが近い
        notes.append(f"組と組の間（{order[count - 2][0]} px）が、組の中のすき間（{order[count - 1][0]} px）とあまり変わりません。"
                     "左右の目などが別の組に分かれていないか確かめて、組の間をもっと広くあける")
    groups, start = [], 0
    for c in cuts + [len(comps) - 1]:
        groups.append(comps[start : c + 1])
        start = c + 1
    boxes = []
    for g in groups:
        x0 = min(c[0] for c in g); x1 = max(c[1] for c in g)
        y0 = min(c[2] for c in g); y1 = max(c[3] for c in g)
        boxes.append((x0, y0, x1, y1))
    # 全部を同じ大きさの台紙に、真ん中そろえで置く（差し替えてもずれないように）
    W = max(b[2] - b[0] for b in boxes) + 8
    H = max(b[3] - b[1] for b in boxes) + 8
    out = []
    for x0, y0, x1, y1 in boxes:
        piece = img.crop((x0, y0, x1, y1))
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        canvas.paste(piece, ((W - piece.width) // 2, (H - piece.height) // 2))
        out.append(canvas)
    for n in notes:
        print(f"  ⚠ {n}")
    return out


def fade_edges(img: Image.Image, fade: dict) -> Image.Image:
    a = np.asarray(img.convert("RGBA")).copy()
    h, w = a.shape[:2]
    al = a[..., 3].astype(np.float32)
    for side, n in fade.items():
        n = int(n)
        r = np.linspace(0, 1, n) ** 1.5
        if side == "bottom":
            al[h - n :] *= r[::-1, None]
        elif side == "top":
            al[:n] *= r[:, None]
        elif side == "left":
            al[:, :n] *= r[None, :]
        elif side == "right":
            al[:, w - n :] *= r[None, ::-1]
    a[..., 3] = al.astype(np.uint8)
    return Image.fromarray(a, "RGBA")


def extend_bottom(img: Image.Image, E: dict) -> Image.Image:
    """下のふちを、霞（かすみ）で下へのばす。E = {"px": のばす高さ, "haze": "#rrggbb", "ease": 霞の色になるまでの割合（0〜1）,
    "blur": 横のぼかし px}。遠くの山の裾が切れて、奥の空が見えてしまうのを防ぐ（手前の層の木のすき間から霞が見える）。
    のばす色は、絵のいちばん下の色（列ごと、横にぼかす）から始めて、haze の色へ移る。左右はつながったまま。"""
    from scipy import ndimage

    a = np.asarray(img.convert("RGBA")).astype(np.float32)
    h, w = a.shape[:2]
    al = a[..., 3]
    # 列ごとに、いちばん下の不透明な所の色を取る
    rows = np.where(al > 200, np.arange(h)[:, None], -1).max(axis=0)
    rows = np.where(rows < 0, h - 1, rows)
    # いちばん下の数行は抜いた背景の色が混じりやすいので、少し上（skip〜skip+span 行上）の色の中央値を使う
    skip, span = int(E.get("skip", 10)), int(E.get("span", 24))
    cols = np.arange(w)
    samp = np.stack([a[np.clip(rows - skip - i, 0, h - 1), cols, :3] for i in range(span)])
    edge = np.median(samp, axis=0)
    blur = int(E.get("blur", 60))
    edge = np.stack([ndimage.uniform_filter1d(edge[:, c], blur, mode="wrap") for c in range(3)], axis=1)
    haze = np.array(_hex(E.get("haze", "#b49ab4"))[:3], np.float32)
    n = int(E.get("px", 200))
    t = np.clip(np.linspace(0, 1, n) / max(1e-3, E.get("ease", 0.6)), 0, 1) ** 0.8
    ext = edge[None, :, :] * (1 - t[:, None, None]) + haze[None, None, :] * t[:, None, None]
    out = np.zeros((h + n, w, 4), np.float32)
    out[:h] = a
    out[h:, :, :3] = ext
    out[h:, :, 3] = 255
    # 元の絵のいちばん下の skip 行（背景の色が混じった所）と、透けている所は、のばした色で埋める
    lowest = max(0, rows.min() - skip)
    for y in range(lowest, h):
        bad = y > rows - skip
        if bad.any():
            k = np.clip((rows[bad] - y) / max(1, skip), 0, 1)[:, None]  # 下へ行くほど、のばした色に
            out[y, bad, :3] = out[y, bad, :3] * k + edge[bad] * (1 - k)
        m = (al[y] < 255) & (y >= rows - skip)  # 山の上のふち（空との境目）は触らない
        if m.any():
            k = al[y, m, None] / 255.0
            out[y, m, :3] = a[y, m, :3] * k + edge[m] * (1 - k)
            out[y, m, 3] = np.where(y >= rows[m], 255, al[y, m])
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")


def seamless(img: Image.Image, overlap: int) -> Image.Image:
    """右端 overlap px を左端に重ねて混ぜ、横につなぎ目なく並べられる絵にする（幅は overlap だけ縮む）。
    透明な所のある絵（草の帯など）は、透け具合を混ぜると、形のちがう所が半分透けて「もや」に見える。
    透け具合は混ぜたあとに 0.5 を境に切り分け（形が途中で入れ替わる）、色は、絵のある側から取る。"""
    a = np.asarray(img).astype(np.float32)
    w = a.shape[1]
    out = a[:, : w - overlap].copy()
    ramp = np.linspace(0, 1, overlap)[None, :, None]
    L, R = a[:, w - overlap :], a[:, :overlap]
    if a.shape[2] == 4:
        al, ar = L[..., 3:] / 255, R[..., 3:] / 255
        wl, wr = (1 - ramp) * al, ramp * ar
        rgb = (L[..., :3] * wl + R[..., :3] * wr) / np.maximum(wl + wr, 1e-6)
        alpha = np.clip(((wl + wr) - 0.5) * 6 + 0.5, 0, 1) * 255
        out[:, :overlap] = np.concatenate([rgb, alpha], axis=2)
    else:
        out[:, :overlap] = L * (1 - ramp) + R * ramp
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), img.mode)


def _gray(img: Image.Image) -> np.ndarray:
    a = np.asarray(img.convert("RGBA")).astype(np.float32)
    return (a[..., :3].mean(axis=2) * (a[..., 3] / 255.0))


def find_face(img: np.ndarray, tmpl: np.ndarray, at: tuple[int, int], search: int) -> tuple[int, int, float]:
    """tmpl（基準の顔）が img のどこにあるかを、元の位置 at のまわり ±search px で探す（正規化相互相関）。"""
    from scipy.signal import fftconvolve

    x0, y0 = at
    th, tw = tmpl.shape
    X0, Y0 = max(0, x0 - search), max(0, y0 - search)
    X1, Y1 = min(img.shape[1], x0 + tw + search), min(img.shape[0], y0 + th + search)
    reg = img[Y0:Y1, X0:X1]
    t = tmpl - tmpl.mean()
    num = fftconvolve(reg, t[::-1, ::-1], mode="valid")
    ones = np.ones_like(tmpl)
    s1 = fftconvolve(reg, ones, mode="valid")
    s2 = fftconvolve(reg ** 2, ones, mode="valid")
    tt = (t ** 2).sum()
    var = s2 - s1 ** 2 / tmpl.size
    ncc = num / (np.sqrt(np.maximum(var, 1e-6)) * np.sqrt(tt) + 1e-6)
    ncc[var < 0.2 * tt] = -1  # 何も描かれていない所（抜いた背景）は候補にしない
    iy, ix = np.unravel_index(np.argmax(ncc), ncc.shape)
    return int(X0 + ix - x0), int(Y0 + iy - y0), float(ncc[iy, ix])


def _align(base: np.ndarray, moving: np.ndarray) -> tuple[int, int]:
    """位相相関で、moving を base に重ねるためのずれ（px）を出す。"""
    A = np.fft.fft2(base - base.mean())
    B = np.fft.fft2(moving - moving.mean())
    R = A * np.conj(B)
    r = np.fft.ifft2(R / (np.abs(R) + 1e-9)).real
    dy, dx = np.unravel_index(np.argmax(r), r.shape)
    h, w = base.shape
    if dy > h // 2:
        dy -= h
    if dx > w // 2:
        dx -= w
    return int(dx), int(dy)


def face_parts(art: Path, F: dict) -> tuple[dict, dict]:
    """F = {"name", "base": 基準ポーズの絵, "crop": [x,y,w,h] 顔の範囲, "box": [x,y,w,h] 切り出す範囲,
            "variants": {"X": null（基準のまま）, "A": "src/faces/..png", ...}, "feather": 0.3}
    variants の絵は crop の範囲を描き直させたもの（大きさは何でもよい）。crop の大きさに縮めて位置を合わせ、box の所を切り出す。
    base と同じ大きさの絵（ポーズの絵ごと目だけ描き直させ、元の絵に重ねたもの）なら、縮めずに crop の所を切り出す。
    切り出しは楕円で、ふちをぼかす。
    "mask": "diff" なら、楕円ではなく、どれかの差し替えで基準と色が変わった所（を少し太らせてぼかした所）だけを切り出す。
      "keepThin": px なら、細かいゆらぎを落とす処理で一緒に落ちた細い線のうち、残った所につながり、そこから px 以内の分は戻す。
    目のように楕円に収まりにくい所や、box のふちまで変わる所に使う。"grow"（太らせる px、既定 6）と "blur"（ぼかし、既定 2.5）で調整。
    "blend": "multiply" なら、貼りかえずに色を掛ける部品にする（頬の赤みなど。重なった目や口の差し替えを消さない）。
      "strength"（0〜1、掛ける強さ）、"skipDark"（赤の比がこれより小さい所は線のずれとみなして掛けない。既定 0.85）。
      box は赤み全体を余裕をもって囲む（box のふちで色が切れないように）。mask は使わない。
    "keepOutline": px なら、横顔の輪郭（緑のふち）からその px までは基準のままにする（口を開けた横顔で、輪郭が二重にならないように）。
    "cut": true なら、描き直しで輪郭が内側へ入った所（基準は顔、描き直しは背景）を、下の絵から削る（プレイヤーが下の絵を透かす）。
      横顔で口を開けると、くちびるの所が欠け、あごが下がる。重ねるだけでは基準の輪郭が残るので、削りの絵（_cut.png）も書き出す。
      keepOutline は使わない。返す 2 つ目は index に足すもの（{"cuts": {...}}）。
    "redraw" に書いた差し替え（Nano Banana 3 で描き直させる。python -m celkit faces）は、variants に書いていなければ
    src/faces/<name>_<キー>.png として足す。まだ描けていない差し替えは飛ばす。
    "gaze" なら、目の差し替えごとに、黒目を動かした絵を足す（gaze_variants。キーは 目の文字 + 黒目の文字、例 "ol"）。
    "whole": {"キー": 絵, ...} なら、その差し替えを、髪の下に隠れる所まで丸ごと描いた絵（差し替えと同じ大きさ・位置。
      Nano Banana 3 に目じりの先などを描き足させたもの）を、差し替えと同じように切り出して cels/<name>_<キー>_whole.png に置き、
      index の "whole" に入れる。黒目を動かした絵（gaze）は、目の文字のキーの絵を使う。使うのは cutout の clearFill
      （clear で髪の下を消した所に、この絵の目の線を敷く。clear_parts を見る。例: 先生の 14 度の目じりの先）。"""
    from .redraw import face_variant_path
    variants = dict(F.get("variants") or {})
    for k in F.get("redraw") or {}:
        variants.setdefault(k, face_variant_path(F, k))
    missing = [k for k, s in variants.items() if s is not None and not (art / s).is_file()]
    if missing:
        print(f"  ⚠ {F['name']}: まだ描けていない差し替え {', '.join(missing)}"
              + ("（python -m celkit faces）" if any(k in (F.get("redraw") or {}) for k in missing) else ""))
        variants = {k: s for k, s in variants.items() if k not in missing}
    F = {**F, "variants": variants}
    base = Image.open(art / F["base"]).convert("RGB")
    cx, cy, cw, ch = F["crop"]
    bx, by, bw, bh = F["box"]
    if not (cx <= bx and cy <= by and bx + bw <= cx + cw and by + bh <= cy + ch):
        raise SystemExit(f"art.json の faces の {F['name']}: box {F['box']} が crop {F['crop']} からはみ出しています")
    crop = base.crop((cx, cy, cx + cw, cy + ch))
    g0 = np.asarray(crop.convert("L")).astype(np.float32)
    box = lambda im: np.asarray(im)[by - cy : by - cy + bh, bx - cx : bx - cx + bw]
    ims, shifts = {}, {}
    for key, src in F["variants"].items():
        if src is None:
            v = crop
        else:
            v = Image.open(art / src).convert("RGB")
            # 紙の全体を描いた絵か、顔の範囲（crop）だけを描いた絵か。大きさが紙と同じなら紙の全体。ちがう大きさでも、
            # 縦横比が紙に合って顔の範囲に合わないなら（描かせた道具が少し違う大きさで返した絵）、紙の大きさにそろえてから切り出す
            ar, ab, ac = v.width / v.height, base.width / base.height, cw / ch
            if v.size != base.size and abs(ar / ab - 1) < 0.02 and abs(ac / ab - 1) > 0.05:
                print(f"  {F['name']}_{key}: 絵が {v.width}x{v.height} なので、紙の大きさ {base.width}x{base.height} にそろえて使った")
                v = v.resize(base.size, Image.LANCZOS)
            v = v.crop((cx, cy, cx + cw, cy + ch)) if v.size == base.size else v.resize((cw, ch), Image.LANCZOS)
            dx, dy = _align(g0, np.asarray(v.convert("L")).astype(np.float32))
            shifts[key] = (dx, dy)
            v = Image.fromarray(np.roll(np.asarray(v), (dy, dx), axis=(0, 1)))
        ims[key] = v
    moved = gaze_variants(art, F, ims, base, g0) if F.get("gaze") else []
    if F.get("mask") == "diff":
        b0 = box(crop).astype(np.int16)
        m = np.zeros((bh, bw), bool)
        for key in [k for k, src in F["variants"].items() if src is not None] + moved:
            m |= np.abs(box(ims[key]).astype(np.int16) - b0).sum(2) > F.get("threshold", 60)
        m0 = m
        m = ndimage.binary_opening(m)  # 描き直しの細かいゆらぎは拾わない
        if F.get("keepThin"):
            # 開く処理で落ちた細い線（眉じりの先など、ななめ 1〜2 px の所）のうち、残った所につながり、そこから keepThin px 以内の分を戻す。
            # 落ちたままだと部品のふちがその手前で終わり、下の絵（頭の部品）の基準の眉じりの先が半分すけて、灰色の点に見えた
            # （先生の 14 度の w・a）
            reach = ndimage.binary_dilation(m, iterations=int(F["keepThin"]))
            m = ndimage.binary_propagation(m, structure=np.ones((3, 3)), mask=m | (m0 & reach))
        m = ndimage.binary_dilation(m, iterations=F.get("grow", 6))
        if F.get("keepOutline") and not F.get("cut"):
            # 横顔の輪郭（緑のふち）の近くは基準のままにする。描き直しで輪郭がずれると、透ける所から基準の輪郭がのぞいて二重になるため
            green = key_alpha(box(crop), clean=False)[1] < 0.5
            for key, src in F["variants"].items():
                if src is not None:
                    green |= key_alpha(box(ims[key]), clean=False)[1] < 0.5
            keep = ndimage.binary_dilation(green, iterations=F["keepOutline"])
            m &= ~keep
        alpha = np.clip(ndimage.gaussian_filter(m.astype(np.float32), F.get("blur", 2.5)), 0, 1)
        if F.get("keepOutline") and not F.get("cut"):
            alpha[keep] = 0  # ぼかしで輪郭の所へにじませない（描き直しの輪郭がうっすら残るため）
    else:
        yy, xx = np.mgrid[0:bh, 0:bw]
        d = np.sqrt(((xx + 0.5 - bw / 2) / (bw / 2)) ** 2 + ((yy + 0.5 - bh / 2) / (bh / 2)) ** 2)
        feather = F.get("feather", 0.3)
        alpha = np.clip((1 - d) / feather, 0, 1)
    files, cuts = {}, {}
    lows = [k.lower() for k in ims]

    def fname(key: str) -> str:
        # 大文字と小文字だけが違うキーがあるときは、大文字の前に - を入れる（oL → o-L）
        if lows.count(key.lower()) > 1:
            key = "".join("-" + c if c.isupper() else c for c in key)
        return key

    for key, v in ims.items():
        if F.get("blend") == "multiply":
            # 色を掛ける部品（頬の赤み・影）: 基準からの色の比を、なめらかな色の広がりにして白地に描く。
            # 白は何も変えないので、下の目や口の差し替えを消さない。
            # 線のずれ（赤まで暗くなる所）や、明るくなった所は色ではないので除き、まわりの比で埋める
            r = np.clip((box(v).astype(np.float32) + 1) / (box(crop).astype(np.float32) + 1), 0, 1.5)
            bad = (r[..., 0] < F.get("skipDark", 0.85)) | (r.max(-1) > 1.04)
            ok = (~ndimage.binary_dilation(bad, iterations=1)).astype(np.float32)
            wgt = ndimage.gaussian_filter(ok, 3)
            rf = np.stack([ndimage.gaussian_filter(r[..., c] * ok, 3) for c in range(3)], -1) / np.maximum(wgt, 1e-3)[..., None]
            rf[wgt < 0.05] = 1
            amt = np.clip(1 - np.clip(rf, 0, 1), 0, 1)
            amt = np.clip(amt - F.get("dead", 0.03), 0, 1)  # 描き直しの細かいゆらぎは掛けない
            rgb = np.round(255 * (1 - F.get("strength", 1) * amt)).astype(np.uint8)
            rgba = np.dstack([rgb, np.full((bh, bw), 255, np.uint8)])
            f = f"cels/{F['name']}_{fname(key)}.png"
            Image.fromarray(rgba, "RGBA").save(art / f)
            files[key] = f
            continue
        a = box(v)
        a, ka = key_alpha(a, clean=False)  # 顔のふちにかかった緑の背景は透かす
        rgba = np.dstack([a, (alpha * ka * 255).astype(np.uint8)])
        f = f"cels/{F['name']}_{fname(key)}.png"
        Image.fromarray(rgba, "RGBA").save(art / f)
        files[key] = f
        if F.get("cut"):
            # 削りの絵: 部品の範囲の中で、描き直しが背景になった所。アルファに入れる（色の変換を受けないように）
            cut = np.clip(alpha * (1 - ka), 0, 1)
            z = np.zeros((bh, bw), np.uint8)
            f = f"cels/{F['name']}_{fname(key)}_cut.png"
            Image.fromarray(np.dstack([z, z, z, (cut * 255).astype(np.uint8)]), "RGBA").save(art / f)
            cuts[key] = f
    wholes = {}
    W = F.get("whole") or {}
    for key in ims:
        # 差し替えのキーで探し、なければ黒目を動かした絵の目の文字で探す（"hl" → "h"）
        wk = key if key in W else (key[0] if key[0] in W and key not in F["variants"] else None)
        if wk is None:
            continue
        if not (art / W[wk]).is_file():
            print(f"  ⚠ {F['name']}: 丸ごとの絵がありません: {W[wk]}")
            continue
        v = Image.open(art / W[wk]).convert("RGB")
        v = v.crop((cx, cy, cx + cw, cy + ch)) if v.size == base.size else v.resize((cw, ch), Image.LANCZOS)
        # 差し替えと同じだけずらす（丸ごとの絵は差し替えに重ねてそろえてある）
        dx, dy = shifts[wk] if wk in shifts else _align(g0, np.asarray(v.convert("L")).astype(np.float32))
        v = np.roll(np.asarray(v), (dy, dx), axis=(0, 1))
        f = f"cels/{F['name']}_{fname(key)}_whole.png"
        Image.fromarray(np.ascontiguousarray(box(v))).save(art / f)
        wholes[key] = f
    extra = {}
    if cuts:
        extra["cuts"] = cuts
    if wholes:
        extra["whole"] = wholes
    return files, extra


# ---------- 黒目を動かす（faces の "gaze"） ----------
# 目の差し替え（o・h・w など）ごとに「黒目のない、白目だけの目」の絵をもらい、
#   開いた所 = 白目だけの絵の白目の所（穴は埋める）
#   黒目     = 差し替えの絵と白目だけの絵の、開いた所の中で違う所
# として、黒目を move の分だけずらし、開いた所で切り抜いて重ねた絵を、キー「目の文字 + 黒目の文字」で足す。
# 開いた所の外（まつ毛・まぶた・肌）は差し替えの絵のまま。中心（ずらさない）は、元の差し替えの絵をそのまま使う。
# 黒目の文字は scene.json の部品の "track": ["<人>.eyes", "<人>.gaze"] で選ぶ（ない組は目の文字だけの絵）。
# 白目だけの絵は、隠れていた白目を描かせたもの（Nano Banana 3 などに「黒目だけ消して、白目を描き足して」）。
# まつ毛に隠れていた黒目の上は、"iris" に、緑の上に丸ごと描かせた黒目を渡す（見えている黒目は差し替えの絵のまま）。
def eye_opening(rgb: np.ndarray, near: np.ndarray, G: dict) -> np.ndarray:
    """白目だけの絵から、目の開いた所（0〜1）を取る。白目 = 明るく、赤が青より強くない所（肌は赤が強い）。"""
    r, b = rgb[..., 0], rgb[..., 2]
    m = (rgb.max(-1) > G.get("light", 175)) & (r - b < G.get("warm", 18)) & near
    lab, n = ndimage.label(m)
    if n:
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        m = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s >= G.get("minArea", 60)])
    m = ndimage.binary_fill_holes(m)
    # ふちの 1 px は、絵のにじみ（白目と肌・まつ毛の中間の色）の濃さで半分だけ開ける。
    # 白黒の型をぼかすと、ななめのふちが階段になった（横を見たとき、目頭の側で黒目のふちがぎざぎざ）
    light, warm = G.get("light", 175), G.get("warm", 18)
    ramp = np.clip((rgb.max(-1) - (light - 55)) / 55, 0, 1) * np.clip((warm + 22 - (r - b)) / 22, 0, 1)
    core = ndimage.binary_erosion(m)
    band = ndimage.binary_dilation(m) & ~core & near
    return np.where(core, 1.0, np.where(band, ramp, 0.0)).astype(np.float32)


def _shift(a: np.ndarray, dx: float, dy: float) -> np.ndarray:
    sh = (dy, dx) + (0,) * (a.ndim - 2)
    return ndimage.shift(a, sh, order=1, mode="constant", cval=0.0)


def green_key(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """緑の上に描かせた絵から、色（緑のにじみを抜いた）と透明度（0〜1）。"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    a = np.clip((120.0 - (g - np.maximum(r, b))) / 80.0, 0, 1)
    out = rgb.copy()
    out[..., 1] = np.minimum(g, np.maximum(r, b))
    return out, a


def _span_fill(m: np.ndarray) -> np.ndarray:
    """丸い形のふちの欠け（黒目のハイライトなど、白目と同じ色で抜けた所）を埋める。
    かたまりごとに、横の行・縦の列それぞれで端から端までを埋めて、どちらかで埋まった所を足す。"""
    out = m.copy()
    lab, n = ndimage.label(m)
    for i, sl in enumerate(ndimage.find_objects(lab)):
        c = lab[sl] == i + 1
        rows = np.zeros_like(c); cols = np.zeros_like(c)
        for y in range(c.shape[0]):
            xs = np.nonzero(c[y])[0]
            if len(xs):
                rows[y, xs.min() : xs.max() + 1] = True
        for x in range(c.shape[1]):
            ys = np.nonzero(c[:, x])[0]
            if len(ys):
                cols[ys.min() : ys.max() + 1, x] = True
        out[sl] |= rows | cols
    return out


def _fit_iris(fa: np.ndarray, vis: np.ndarray, op: np.ndarray, reach: int = 12,
              fr: np.ndarray | None = None, V: np.ndarray | None = None) -> list[tuple]:
    """描かせた黒目（透明度 fa）を、目ごとに、見えている黒目（vis）に合わせる大きさと位置。
    色（fr と差し替えの絵 V）があれば、見えている黒目の内がわで色の差がいちばん小さいものを選ぶ
    （形の重なりだけでは、まつ毛に接する上と下のふちの位置が決まらず、下のふちの線が 3 px ずれた）。
    なければ、見えている所（開いた所の中）どうしの重なりがいちばん大きいもの。[(目の範囲, 大きさ, dx, dy, 重なり)]"""
    lab, n = ndimage.label(fa > 0.5)
    if not n:
        return []
    sizes = ndimage.sum(fa > 0.5, lab, range(1, n + 1))
    fits = []
    for i in np.argsort(sizes)[::-1][:2]:
        comp = lab == i + 1
        ys, xs = np.nonzero(comp)
        y0, y1 = max(0, ys.min() - reach - 20), min(fa.shape[0], ys.max() + reach + 21)
        x0, x1 = max(0, xs.min() - reach - 20), min(fa.shape[1], xs.max() + reach + 21)
        win = (slice(y0, y1), slice(x0, x1))
        f = (fa * comp)[win]
        v, o = vis[win], op[win] > 0.5
        cy, cx = ys.mean() - y0, xs.mean() - x0
        use_color = fr is not None and V is not None
        if use_color:
            core = ndimage.binary_erosion(v, iterations=2)
            Vc = V[win][core]
            fc = np.stack([fr[..., k][win] * f for k in range(3)], -1)
        best = (np.inf, 0, 1.0, 0, 0)
        by_shape = (0, 1.0, 0, 0)
        for s in np.arange(0.90, 1.101, 0.02):
            off = [cy - cy / s, cx - cx / s]
            ma = ndimage.affine_transform(f, [1 / s, 1 / s], offset=off, order=1)
            m = ma > 0.5
            if use_color:
                mc = np.stack([ndimage.affine_transform(fc[..., k], [1 / s, 1 / s], offset=off, order=1) for k in range(3)], -1)
                mc = mc / np.maximum(ma, 1e-4)[..., None]
            for dy in range(-reach, reach + 1):
                mm = np.roll(m, dy, axis=0)
                for dx in range(-reach, reach + 1):
                    t = np.roll(mm, dx, axis=1) & o
                    inter = (t & v).sum()
                    iou = inter / max(1, (t | v).sum())
                    if iou > by_shape[0]:
                        by_shape = (iou, float(s), dx, dy)
                    if use_color:
                        if iou < 0.9:
                            continue
                        cov = np.roll(mm, dx, axis=1)[core]
                        col = np.roll(mc, (dy, dx), axis=(0, 1))[core]
                        err = np.where(cov, np.abs(col - Vc).mean(-1), 255.0).mean()
                    else:
                        err = -iou
                    if err < best[0]:
                        best = (err, iou, float(s), dx, dy)
        if not np.isfinite(best[0]):  # 形が 9 割も重ならないときは、形の重なりだけで決める
            best = (0, *by_shape)
        fits.append(((y0, y1, x0, x1), comp, best[2], best[3], best[4], best[1], (cy + y0, cx + x0)))
    return fits


def gaze_variants(art: Path, F: dict, ims: dict, base: Image.Image, g0: np.ndarray) -> list[str]:
    """F["gaze"] = {"whites": {"o": "src/faces/..._white_o.png", ...}, "move": {"l": [-14, 0], "r": [14, 0], ...},
                   "iris": {"o": "src/faces/..._iris_o.png", "h": "src/faces/..._iris_h.png"}}
    move は元の絵の px（右・下がプラス）。iris は目の形ごとに、まつ毛に隠れていた所まで描かせた黒目（緑の上）。
    {"src": ..., "for": ["o", "h"]} と書くと、1 枚をいくつかの目の形に使う。
    見えている黒目は差し替えの絵のまま、隠れていた所だけ iris の絵を使う（下を見たとき、黒目の上が欠けない）。
    ims に「目の文字 + 黒目の文字」の絵を足し、足したキーを返す。"""
    G = F["gaze"]
    cx, cy, cw, ch = F["crop"]
    bx, by, bw, bh = F["box"]
    near = np.zeros((ch, cw), bool)
    near[by - cy : by - cy + bh, bx - cx : bx - cx + bw] = True

    def load(src):
        im = Image.open(art / src).convert("RGB")
        im = im.crop((cx, cy, cx + cw, cy + ch)) if im.size == base.size else im.resize((cw, ch), Image.LANCZOS)
        dx, dy = _align(g0, np.asarray(im.convert("L")).astype(np.float32))
        return np.roll(np.asarray(im), (dy, dx), axis=(0, 1)).astype(np.float32)

    IR = G.get("iris") or {}
    irises = {S: IR["src"] for S in IR.get("for", [])} if "src" in IR else {k: v for k, v in IR.items() if k != "note"}
    added = []
    for S, src in G["whites"].items():
        if S not in ims:
            print(f"  ⚠ {F['name']}: 黒目を動かす目 {S} の差し替えがありません")
            continue
        if not (art / src).is_file():
            print(f"  ⚠ {F['name']}: 白目だけの絵 {src} がありません（{S} の黒目は動かさない）")
            continue
        W = load(src)
        V = np.asarray(ims[S]).astype(np.float32)
        op = eye_opening(W, near, G)
        thr = G.get("threshold", 60)
        diff = (np.abs(V - W).sum(-1) > thr) & near
        vis = ndimage.binary_fill_holes(ndimage.binary_opening(diff & (op > 0.5)))
        vis = _span_fill(vis) & (op > 0.5)
        # 白目だけの絵を使う所: 開いた所と、元の黒目のまわり（開いた所のふちに元の黒目が残らないように）
        m = np.maximum(op, np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(diff, iterations=2).astype(np.float32), 0.6) * 1.5, 0, 1))
        under = V * (1 - m[..., None]) + W * m[..., None]
        note = ""
        fits = []
        fa = None
        if S in irises:
            if (art / irises[S]).is_file():
                fr, fa = green_key(load(irises[S]))
                fa = fa * near
            else:
                print(f"  ⚠ {F['name']}: 隠れていた所まで描いた黒目 {irises[S]} がありません（{S} は見えている黒目だけ動かす）")
        if fa is not None:
            for (y0, y1, x0, x1), comp, sc, dx, dy, iou, (my, mx) in _fit_iris(fa, vis, op, fr=fr, V=V):
                c = (my - my / sc, mx - mx / sc)
                ta = ndimage.affine_transform(fa * comp, [1 / sc, 1 / sc], offset=c, order=1)
                tr = np.stack([ndimage.affine_transform(fr[..., k] * fa * comp, [1 / sc, 1 / sc], offset=c, order=1) for k in range(3)], -1)
                fits.append((_shift(ta, dx, dy), _shift(tr, dx, dy)))
                note += f" 黒目の大きさ {sc:.2f}・ずらし {dx},{dy}・重なり {iou:.2f}"
                # 開いた所の中は、描かせた黒目の形（1 px 内がわ）も黒目に入れる（色は差し替えの絵のまま）
                vis |= ndimage.binary_erosion(fits[-1][0] > 0.5) & (op > 0.5)
        ia = np.clip(ndimage.gaussian_filter(vis.astype(np.float32), 0.6) * 1.3, 0, 1) * (op > 0.02)
        pre = V * ia[..., None]
        # 描かせた黒目を使うのは、上まぶたに隠れていた所（開いた所より上）と、開いた所の上のふちの 2 px だけ。
        # 上のふちは差し替えの絵でまつ毛の黒とまざっていて、そのまま動かすと黒目の中に暗い線が出た。
        # 下は差し替えの絵の黒目のふちの線が見えているので使わない（半目の描かせた黒目は下が 2〜3 px 長く、線が二重になった）
        o5 = op > 0.5
        top = np.where(o5.any(0), o5.argmax(0), ch)
        rows = np.arange(ch)[:, None]
        upper = (rows < top[None, :]) | (o5 & (rows < top[None, :] + 2))
        for ta, tr in fits:
            wf = ta * upper
            pre = tr * upper[..., None] + pre * (1 - wf)[..., None]
            ia = wf + ia * (1 - wf)
        # 黒目は、開いた所のまわり 1 px のうち、まつ毛の黒でない所（まつ毛のふちの灰色）まで覆う
        # （白目だけの絵のまつ毛のふちが開いた所に入らず、下を見ると黒目とまつ毛の間に明るい線が出た）
        ring = ndimage.binary_dilation(op > 0.5) & (W.max(-1) > 60)
        opi = np.maximum(op, ring.astype(np.float32))
        # 黒目が、線のない所（目頭の白目と肌の境）で肌に触れたら、その目はそこから少しだけ入った所で止める。
        # 大きく動かすと、黒目が肌の所で切れて、切り抜いたように見えた。目頭の側の目だけ止まり、目じりの側の目は動く。
        # 見るのは横に動かすときの、動く向きの横に肌がある所だけ（下まぶたに沿って切れるのは、まぶたに隠れて見えるのでよい）
        skin = (op < 0.5) & (W.max(-1) > 200) & ((W[..., 0] - W[..., 2]) > 35) & near
        xm = bx - cx + bw / 2
        cols = np.arange(cw)[None, :]
        halves = [np.broadcast_to(cols < xm, op.shape), np.broadcast_to(cols >= xm, op.shape)]
        tol, tuck = G.get("touch", 12), G.get("tuck", 2)

        def touch(half, dx):
            side = np.zeros_like(skin)
            for k in (1, 2):
                side |= np.roll(skin, -k if dx > 0 else k, axis=1)
            return int(((_shift(ia * half, dx, 0) > 0.5) & (op > 0.5) & side).sum())

        moves, lim = {}, []
        for g, (mx_, my_) in G["move"].items():
            per = []
            for hi, half in enumerate(halves):
                t = 1.0
                if mx_:
                    sgn, d = np.sign(mx_), 0.5
                    while d <= abs(mx_):
                        if touch(half, sgn * d) > tol:
                            t = min(1.0, (d + tuck) / abs(mx_))
                            break
                        d += 0.5
                per.append((mx_ * t, my_ * t))
                if t < 1:
                    lim.append(f"{g} の{'左' if hi == 0 else '右'}目 {abs(mx_):.0f}→{abs(mx_ * t):.1f}")
            moves[g] = per
        if lim:
            note += "（目頭で止めた: " + "、".join(lim) + "）"
        for g, per in moves.items():
            sa = sum(_shift(ia * half, mx_, my_) for half, (mx_, my_) in zip(halves, per))
            sp = sum(_shift(pre * half[..., None], mx_, my_) for half, (mx_, my_) in zip(halves, per))
            a = sa * opi
            c = sp / np.maximum(sa, 1e-4)[..., None]
            out = under * (1 - a[..., None]) + c * a[..., None]
            ims[S + g] = Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8))
            added.append(S + g)
        print(f"  {F['name']}: 目 {S} の黒目 {int(vis.sum())} px を {len(G['move'])} 方向へ動かした絵{note}")
    return added


# ---------- 口をコードで描く（mouths） ----------
# 描き直させた口は、1 枚ごとに位置や大きさが変わりやすい。口は形が単純なので、コードで描いて形と位置をそろえる。
# 形は口の幅 w を 1 とした座標（x 右、y 下）。top は上のふち、bottom は下のふち、half は横の半分の幅。
MOUTH_SHAPES = {
    "X": {"line": 0.5},                                   # 閉じ: 線
    "N": {"line": 0.36},                                  # 軽く閉じ: 短い線
    "E": {"half": 0.42, "top": -0.06, "bottom": 0.24, "tongue": 0.5},   # 半開き
    "A": {"half": 0.40, "top": -0.10, "bottom": 0.52, "tongue": 0.45, "taper": 0.72},  # 大きく開く
    "I": {"half": 0.50, "top": -0.05, "bottom": 0.13, "teeth": 0.45},   # 横に広い
    "U": {"oval": [0.16, 0.13], "at": 0.06},              # 小さくすぼめる
    "O": {"oval": [0.24, 0.27], "at": 0.12, "tongue": 0.5},             # 丸く開く
}


def _inpaint(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """mask の所を、いちばん近い mask の外の色で埋めて、少しぼかす（口の線を消して肌にする）。"""
    from scipy import ndimage

    _, (iy, ix) = ndimage.distance_transform_edt(mask, return_indices=True)
    out = rgb[iy, ix].astype(np.float32)
    soft = np.stack([ndimage.uniform_filter(out[..., c], 5) for c in range(3)], axis=2)
    m = ndimage.uniform_filter(mask.astype(np.float32), 3)[..., None]
    return (out * (1 - m) + soft * m).clip(0, 255).astype(np.uint8)


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4)) + (255,)


def draw_mouth(size: tuple[int, int], center: tuple[float, float], w: float, shape: dict, M: dict, ss: int = 8) -> Image.Image:
    """口 1 つを透明な絵に描く（ss 倍で描いて縮め、線をなめらかにする）。"""
    from PIL import ImageDraw

    W, H = size
    im = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = center[0] * ss, center[1] * ss
    u = w * ss
    lw = max(1, round(M.get("lineWidth", 1.8) * ss))
    line, inside = _hex(M.get("line", "#3b1f1c")), _hex(M.get("inside", "#6e2626"))
    tongue, teeth = _hex(M.get("tongue", "#d9776c")), _hex(M.get("teeth", "#fbf3ea"))
    sm = M.get("smile", 0.05)
    P = lambda x, y: (cx + x * u, cy + y * u)
    if "line" in shape:
        h = shape["line"]
        pts = [P(-h + 2 * h * i / 20, sm * (1 - ((i - 10) / 10) ** 2)) for i in range(21)]
        d.line(pts, fill=line, width=lw, joint="curve")
        for e in (pts[0], pts[-1]):
            d.ellipse([e[0] - lw / 2, e[1] - lw / 2, e[0] + lw / 2, e[1] + lw / 2], fill=line)
    else:
        if "oval" in shape:
            rx, ry = shape["oval"]
            oy = shape.get("at", 0)
            pts = [P(rx * np.cos(a), oy + ry * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)]
            top, bottom = oy - ry, oy + ry
        else:
            h, top, bottom, taper = shape["half"], shape["top"], shape["bottom"], shape.get("taper", 0.85)
            # 上のふちは少し弧、下は丸く（下へ行くほど狭く）
            upper = [P(-h + 2 * h * i / 16, top + sm * 0.5 * (1 - ((i - 8) / 8) ** 2)) for i in range(17)]
            lower = [P(h * taper * np.cos(a), top + (bottom - top) * np.sin(a)) for a in np.linspace(0, np.pi, 24)]
            pts = upper + lower
        d.polygon(pts, fill=inside)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        over = Image.new("RGBA", im.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(over)
        if shape.get("tongue"):
            th = (bottom - top) * shape["tongue"]
            od.ellipse([*P(-0.3, bottom - th), *P(0.3, bottom + th * 0.6)], fill=tongue)
        if shape.get("teeth"):
            od.rectangle([*P(-0.6, top - 0.1), *P(0.6, top + (bottom - top) * shape["teeth"])], fill=teeth)
        im.paste(over, (0, 0), Image.composite(over, Image.new("RGBA", im.size), mask).getchannel("A"))
        d.line(pts + [pts[0]], fill=line, width=lw, joint="curve")
    im = im.resize((W, H), Image.LANCZOS)
    if M.get("angle"):
        im = im.rotate(-M["angle"], resample=Image.BICUBIC, center=center)
    return im


def mouth_parts(art: Path, M: dict, src: str | None = None, shift: tuple[int, int] = (0, 0), tag: str = "") -> tuple[dict, list[float]]:
    """M = {"name", "base": 基準ポーズの絵, "box": [x,y,w,h] 口のまわり（この中の元の口を消して描く）,
            "erase": [x,y,w,h] 元の口の線がある所, "center": [x,y], "width": 口の幅 px, "angle": 度,
            "line"・"inside"・"tongue"・"teeth": 色, "lineWidth": px, "shapes": {"A": {...}} 形の上書き,
            "poses": "hikari"（art.json の poses の名前。ポーズごとに、そのポーズの絵の肌で口のまわりを塗り直す）}
    src・shift を渡すと、その絵の、顔のずれ shift だけ動かした所から肌を取る（ポーズごとの口）。"""
    base = np.asarray(Image.open(art / (src or M["base"])).convert("RGB"))
    sx, sy = shift
    bx, by, bw, bh = M["box"]
    patch = base[by + sy : by + sy + bh, bx + sx : bx + sx + bw].copy()
    ex, ey, ew, eh = M.get("erase", M["box"])
    lum = patch.astype(np.float32).mean(axis=2)
    region = np.zeros(lum.shape, bool)
    region[ey - by : ey - by + eh, ex - bx : ex - bx + ew] = True
    skin = np.median(lum[region])
    from scipy import ndimage
    mask = ndimage.binary_dilation(region & (lum < skin - M.get("dark", 28)), iterations=2)
    clean = _inpaint(patch, mask)
    a, ka = key_alpha(clean, clean=False)
    yy, xx = np.mgrid[0:bh, 0:bw]
    dd = np.sqrt(((xx + 0.5 - bw / 2) / (bw / 2)) ** 2 + ((yy + 0.5 - bh / 2) / (bh / 2)) ** 2)
    alpha = np.clip((1 - dd) / M.get("feather", 0.3), 0, 1) * ka
    cx, cy = M["center"][0] - bx, M["center"][1] - by
    shapes = {k: {**v, **M.get("shapes", {}).get(k, {})} for k, v in MOUTH_SHAPES.items()}
    files = {}
    for key in M.get("keys", list(shapes)):
        skin_im = Image.fromarray(np.dstack([a, (alpha * 255).astype(np.uint8)]), "RGBA")
        skin_im.alpha_composite(draw_mouth((bw, bh), (cx, cy), M["width"], shapes[key], M))
        f = f"cels/{M['name']}{tag}_{key}.png"
        skin_im.save(art / f)
        files[key] = f
    return files, [bx + bw / 2, by + bh / 2]


def cutout(art: Path, outdir: Path, index: dict, C: dict, src: np.ndarray | None = None) -> tuple[dict, np.ndarray]:
    """C = {"name", "cel": 切り出すセルの名前（cels/index.json の名前）, "mask": 元の絵と同じ大きさの白黒の抜き型,
            "grow": 抜き型を広げる px（線の外側まで部品に入れる。既定 2）, "feather": ふちのぼかし px（既定 1.2）,
            "inpaint": 埋めるときに見るまわりの広さ px（既定 8）, "fillGrow": 埋める所を抜き型より広げる px（既定 4）,
            "plate": 抜いた所の下を描き足させた絵（元の絵と同じ大きさの透明つきの絵。髪の房を部品にするときなど）,
            "plateFeather": 描き足させた絵から元の絵へ移るふちの幅 px（既定 3）,
            "fill": false（セルは埋めない。耳のように、部品をセルの上に重ねて置くだけのとき）,
            "clear": ["部品の名前", ...]（顔の部品などのうち、切り出した所に重なる絵を消す。眉の部品に入った前髪の先など）,
            "clearFill": {"under": 下に見える絵, "keep": ["o"]}（clear で消した所に、下の絵の基準の目の線がのぞくときは肌の色で埋める。
                         clear_parts を見る）,
            "from": 部品の絵を取る絵（元の絵と同じ大きさの透明つきの絵。セルの絵の代わりに使う。肩のうしろに隠れる房の先へ、
                    毛の色を下へのばして足した絵など。房が跳ねても肩との間にすきまが出ないように）,
            "patch": 切る前にセルの絵へ重ねる、直した所だけの絵（元の絵と同じ大きさの透明つきの絵。色だけ替える。
                     元の絵で髪の上に描かれた眉の線を消させた所など）,
            "shade": {"skin": [下の肌の部品], "under": [先に切った、下に重なる髪の部品], "zone": [x, y, w, h], "pad": 30,
                      "near": 眉の部品の名前, "nearGrow": 10, "color": [影の色 r, g, b], "line": [線の色]}
                     （髪の部品のすきまを、すき通る影にする。顔の部品ができてから run がする。shade_gaps を見る）}
    部品は index の parts に {files: {"_": ...}, size, anchor（元の絵の中の真ん中）} で入る。セルの絵は、抜いた所を埋めて上書きする。
    src を渡すと、部品はその絵（埋める前のセルの絵）から切る（隣り合う部品を続けて切るとき、先に埋めた所が次の部品のふちに入らないように）。
    返す 2 つ目は、部品の透明度（元の絵の大きさ。clear に使う）。"""
    import cv2

    cel = index["cels"][C["cel"]]
    bx, by, bw, bh = cel["box"]
    img = np.asarray(Image.open(art / cel["file"]).convert("RGBA")).copy()
    src = img if src is None else src
    full = np.asarray(Image.open(art / C["mask"]).convert("L")) > 127
    m = full[by : by + bh, bx : bx + bw]
    g = int(C.get("grow", 2))
    m = ndimage.binary_dilation(m, iterations=g) if g > 0 else m   # iterations=0 は「変わらなくなるまで」になり、全部が型になる
    soft = ndimage.gaussian_filter(m.astype(np.float32), float(C.get("feather", 1.2)))
    soft = np.maximum(soft, ndimage.binary_erosion(m, iterations=1))
    ys, xs = np.where(soft > 0.01)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    if C.get("from"):
        src = np.asarray(Image.open(art / C["from"]).convert("RGBA"))[by : by + bh, bx : bx + bw]
    if C.get("patch"):
        # 切る前に、直した所だけの絵（元の絵と同じ大きさの透明つき）をセルの絵に重ねる。色だけ替え、透明度はセルの絵のまま
        pt = np.asarray(Image.open(art / C["patch"]).convert("RGBA")).astype(np.float32)[by : by + bh, bx : bx + bw]
        pa = pt[..., 3:4] / 255
        src = src.copy()
        src[..., :3] = (src[..., :3].astype(np.float32) * (1 - pa) + pt[..., :3] * pa).round().clip(0, 255).astype(np.uint8)
    piece = src[y0:y1, x0:x1].copy()
    piece[..., 3] = (piece[..., 3].astype(np.float32) * soft[y0:y1, x0:x1]).astype(np.uint8)
    f = f"cels/{C['name']}.png"
    Image.fromarray(piece, "RGBA").save(art / f)
    softFull = np.zeros(full.shape, np.float32)
    softFull[by : by + bh, bx : bx + bw] = soft * (src[..., 3] / 255.0)
    if C.get("plate"):
        # 抜いた所を、下を描き足させた絵で埋める（部品が動くと、のぞいた所に耳・首・肩が見える）。ふちは plateFeather px で元の絵へ移る
        pl = np.asarray(Image.open(art / C["plate"]).convert("RGBA")).astype(np.float32)[by : by + bh, bx : bx + bw]
        core = ndimage.binary_dilation(m, iterations=int(C.get("fillGrow", 4)))
        ring = float(C.get("plateFeather", 3))
        w = np.clip(1 - ndimage.distance_transform_edt(~core) / max(ring, 1e-6), 0, 1)[..., None]
        a0, a1 = img[..., 3:4] / 255.0, pl[..., 3:4] / 255.0
        A = a0 * (1 - w) + a1 * w
        rgb = (img[..., :3] * a0 * (1 - w) + pl[..., :3] * a1 * w) / np.maximum(A, 1e-6)
        img = np.dstack([np.where(A > 0, rgb, img[..., :3]), A * 255]).round().clip(0, 255).astype(np.uint8)
    elif C.get("fill", True):
        # 抜いた所を、まわりの色で埋める
        fill = ndimage.binary_dilation(m, iterations=int(C.get("fillGrow", 4))) & (img[..., 3] > 0)
        rgb = cv2.inpaint(np.ascontiguousarray(img[..., :3]), fill.astype(np.uint8) * 255, float(C.get("inpaint", 8)), cv2.INPAINT_TELEA)
        img[..., :3] = np.where(fill[..., None], rgb, img[..., :3])
    if C.get("plate") or C.get("fill", True):
        Image.fromarray(img, "RGBA").save(art / cel["file"])
    return {"files": {"_": f}, "size": [int(x1 - x0), int(y1 - y0)], "anchor": [bx + (x0 + x1) / 2, by + (y0 + y1) / 2]}, softFull


def _put_full(im: np.ndarray, x0: int, y0: int, shape) -> np.ndarray:
    """im を、元の絵の大きさ（shape = (高さ, 幅)）の透明な紙の (x0, y0) に置く（はみ出す所は切る）。"""
    H, W = shape[:2]
    out = np.zeros((H, W) + im.shape[2:], np.float32)
    h, w = im.shape[:2]
    sx0, sy0, sx1, sy1 = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if sx1 > sx0 and sy1 > sy0:
        out[sy0:sy1, sx0:sx1] = im[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0]
    return out


def shade_gaps(art: Path, index: dict, piece: np.ndarray, px: int, py: int, S: dict, shape, name: str = "") -> np.ndarray:
    """髪の部品（piece。元の絵の (px, py) に置く）のうち、zone（眉の箱を pad px 広げた所）で、型の外の肌から黒い線を越えずに
    つながる明るい所（房のすきまの肌と、髪が額に落とす影）を、すき通る影（色 color のまわり・透明度 a）にする。
    元の絵から型で切った前髪と耳の前の髪は、房のきわの影と房のすきまの肌まで型に入り、下の眉がそこだけ見えなかった。
    眉を髪の上に出すのは不可（前髪が上、眉はその下。うまくいかないときは、重ねの順ではなく
    前髪のくりぬき方を直す）。
      skin: 下に見える肌の部品（後ろの髪・体と頭）。基準の眉などの色は、まわりの明るい肌をならした色に置きかえて、影の下の肌とする。
      under: 先に切った、下に重なる髪の部品（すき通る影にしたもの）。肌の上に重ねてから解く。
    すきまは、下が肌か眉（zone の箱）の所で、肌に影を落とした色（色 color の向き）に合う明るい所。房に囲まれて閉じたすきまも入れる。
    影は c = a·影の色 + (1-a)·下の肌 で、下が肌なら元と同じ色になる中で a がいちばん小さい（影の色がいちばん暗い）ものにする
    （かけ算の影に近く、下の眉の暗い線が明るくならない）。影の中の小さな島（spot px まで。消させた眉の線の消し残しの点など）も、
    まわりの影の色で影にする。線の外の肌色のふち（型を広げて入った所）は透明にする。影・肌と黒い線の間の 1〜2 px は、
    うすい黒い線（line）＋影に分ける（下が肌なら元と同じ色）。下がほかの髪の所は変えない。"""
    H, W = shape[:2]

    def place(names, base):
        for n in names:
            P = index["parts"].get(n)
            if not P:
                print(f"  ⚠ shade: 部品がありません: {n}")
                continue
            im = np.asarray(Image.open(art / P["files"]["_"]).convert("RGBA")).astype(np.float32)
            h, w = im.shape[:2]
            L = _put_full(im, int(round(P["anchor"][0] - w / 2)), int(round(P["anchor"][1] - h / 2)), shape)
            a = L[..., 3:4] / 255
            base = base * (1 - a) + L[..., :3] * a
        return base

    Y = np.array([0.299, 0.587, 0.114], np.float32)
    u0 = place(S.get("skin", []), np.full((H, W, 3), 255, np.float32))
    sk = ((u0 @ Y) > 190) & (u0[..., 0] - u0[..., 1] < 70)
    wts = ndimage.gaussian_filter(sk.astype(np.float32), 5)
    u = np.stack([ndimage.gaussian_filter(u0[..., i] * sk, 5) for i in range(3)], -1) / np.maximum(wts, 1e-3)[..., None]
    u = np.where(sk[..., None], u0, u)
    u = place(S.get("under", []), u)
    zx, zy, zw, zh = S["zone"]
    pad = int(S.get("pad", 30))
    zone = np.zeros((H, W), bool)
    zone[max(zy - pad, 0) : zy + zh + pad, max(zx - pad, 0) : zx + zw + pad] = True
    if S.get("near"):
        # どれかの差し替えで眉がある所から nearGrow px までだけ（眉が見えるはずのすきまだけ。顔のふちなど眉から遠いすきまは、
        # 髪がゆれると下の髪の線が透けて赤い線に見えたので、元の塗りのまま）
        P = index["parts"].get(S["near"])
        if not P:
            print(f"  ⚠ shade: 部品がありません: {S['near']}")
        else:
            nm = np.zeros((H, W), bool)
            for f in P["files"].values():
                im = np.asarray(Image.open(art / f).convert("RGBA")).astype(np.float32)
                h, w = im.shape[:2]
                L = _put_full(im, int(round(P["anchor"][0] - w / 2)), int(round(P["anchor"][1] - h / 2)), shape)
                nm |= (L[..., 3] > 128) & ((L[..., :3] @ Y) < 120)
            zone &= ndimage.binary_dilation(nm, iterations=int(S.get("nearGrow", 10)))
    S0 = np.array(S["color"], np.float32)
    K = np.array(S.get("line", [6, 6, 5]), np.float32)
    hp = _put_full(piece, px, py, shape)
    c, ha = hp[..., :3], hp[..., 3] / 255
    R, G = c[..., 0], c[..., 1]
    lum = c @ Y
    dvec = u - S0
    a = np.clip(((u - c) * dvec).sum(-1) / np.maximum((dvec * dvec).sum(-1), 1e-6), 0, 1)
    fit = np.abs(c - (u - a[..., None] * dvec)).max(-1)
    bright = (lum > 150) & (R - G < 80)
    outside = ha < 0.02
    okU = sk.copy()   # 下が肌か眉の所（ほかの髪の上では解かない）
    okU[max(zy, 0) : zy + zh, max(zx, 0) : zx + zw] = True
    # すきま: 下が肌か眉の所で、肌に影を落とした色に合う明るい所（房に囲まれて閉じたすきまも。閉じたすきまで眉が見えなかった）
    gap = okU & bright & (ha > 0.02) & (fit < 10) & zone
    # 線の外の肌色のふち（型を広げて入った 1〜2 px。眉の上で白い点に見えた）は透明にする
    skinpx = okU & bright & (ha > 0.02) & zone & ~gap & (a < 0.05) & (np.abs(c - u).max(-1) < 30)
    holes = ndimage.binary_fill_holes(gap | outside) & ~(gap | outside) & zone
    hl, hn = ndimage.label(holes)
    spot = np.zeros_like(gap)
    if hn:
        sz = ndimage.sum(holes, hl, np.arange(1, hn + 1))
        spot = np.isin(hl, 1 + np.nonzero(sz <= int(S.get("spot", 12)))[0])
    # 影は、下が肌なら元と同じ色になる中で、いちばんうすい濃さ・いちばん暗い色にする（かけ算の影に近い。
    # 下の眉の暗い線が、影で明るくならない。決まった色の向きで解くと、眉の線が赤く明るくなった）。島はまわりの影の色から
    g0 = gap & ~spot
    gw = ndimage.uniform_filter(g0.astype(np.float32), 5)
    cf = np.stack([ndimage.uniform_filter(np.where(g0, c[..., i], 0), 5) for i in range(3)], -1) / np.maximum(gw, 1e-6)[..., None]
    ct = np.where(spot[..., None], cf, c)
    gap = gap | spot
    a = np.where(gap, np.clip((1 - ct / np.maximum(u, 1)).max(-1), 0, 1), a)
    new = hp.copy()
    Sx = np.where((a >= 0.02)[..., None], (ct - (1 - a)[..., None] * u) / np.maximum(a, 0.02)[..., None], S0).clip(0, 255)
    new[..., :3] = np.where(gap[..., None], Sx, c)
    new[..., 3] = np.where(gap, a * ha * 255, hp[..., 3])
    # 影と黒い線の間（線と影・肌が混ざった 1〜2 px）を、うすい黒い線＋影に分ける
    wg = ndimage.uniform_filter(gap.astype(np.float32), 5)
    an = ndimage.uniform_filter(np.where(gap, a, 0), 5) / np.maximum(wg, 1e-6)
    Sn = np.stack([ndimage.uniform_filter(np.where(gap, a * Sx[..., i], 0), 5) for i in range(3)], -1) / np.maximum(an * wg, 1e-6)[..., None]
    Sn = np.where((an > 0.02)[..., None], Sn, S0)
    fr = ndimage.binary_dilation(gap | skinpx | (outside & okU), iterations=2) & ~gap & ~skinpx & (ha > 0.02) & zone & okU
    v = an[..., None] * Sn + (1 - an[..., None]) * u
    kv = K - v
    t = np.clip(((c - v) * kv).sum(-1) / np.maximum((kv * kv).sum(-1), 1e-6), 0, 1)
    rfit = np.abs(c - (t[..., None] * K + (1 - t[..., None]) * v)).max(-1)
    at = t + (1 - t) * an
    col = (c - (1 - at)[..., None] * u) / np.maximum(at, 1e-6)[..., None]
    # うすいふち（線が 2 割より少ない、ほとんど肌の画素）は、元の色から解くと色がとぶので、線と影を混ぜた色にする
    # （元の色のまま残すと、眉の上で白い点に見えた。肌の上では元とのずれが rfit まで）
    thin = fr & (rfit < 12) & (at >= 0.02) & (at < 0.2)
    fr &= (rfit < 20) & (t < 0.95) & (at >= 0.2) & (col.min(-1) > -8) & (col.max(-1) < 263)
    mc = (t[..., None] * K + ((1 - t) * an)[..., None] * Sn) / np.maximum(at, 1e-6)[..., None]
    new[..., :3] = np.where(fr[..., None], col.clip(0, 255), np.where(thin[..., None], mc.clip(0, 255), new[..., :3]))
    new[..., 3] = np.where(fr | thin, at * ha * 255, new[..., 3])
    new[..., 3] = np.where(skinpx, 0, new[..., 3])
    h, w = piece.shape[:2]
    out = new[py : py + h, px : px + w].round().clip(0, 255).astype(np.uint8)
    print(f"  {name}: すきまをすき通る影に {int(gap.sum())} px（影の中の島 {int(spot.sum())} px）、線のふち {int(fr.sum())} px、"
          f"うすいふち {int(thin.sum())} px、線の外の肌色のふちを透明に {int(skinpx.sum())} px")
    return out


def _crop_full(a: np.ndarray, x0: int, y0: int, w: int, h: int) -> np.ndarray:
    """元の絵の大きさの a から、(x0, y0) から w×h を切る（はみ出す所は 0）。"""
    out = np.zeros((h, w) + a.shape[2:], a.dtype)
    sx0, sy0, sx1, sy1 = max(x0, 0), max(y0, 0), min(x0 + w, a.shape[1]), min(y0 + h, a.shape[0])
    if sx1 > sx0 and sy1 > sy0:
        out[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0] = a[sy0:sy1, sx0:sx1]
    return out


def clear_parts(art: Path, index: dict, names: list, soft: np.ndarray, grow: int = 2, fill: dict | None = None) -> None:
    """部品の絵（全部の差し替え）から、soft（元の絵の大きさの 0〜1）の所を消す。前髪を部品にしたとき、眉の部品に入っていた前髪の先を消す。
    fill = {"under": 部品の下に見える絵（元の絵と同じ大きさ。髪を外して描き足した頭の部品）, "keep": ["o"],
            "reach": たどる px（既定 20）, "dark": 黒い線とみなす明るさ（既定 75）, "hairLum": 茶色い髪の明るさの上（既定 180）,
            "hairGR": 茶色い髪とみなす緑と赤の比の上（既定 0.62）, "orphan": 消す小さな黒いかけらの大きさ px（既定 40）,
            "orphanNear": 消した所からの近さ px（既定 12。髪の型が房の先まで届いていないと、差し替えの房の先が型から離れて残る）,
            "orphanPaint": true（消したかけらのうち、髪の型の外の所は透明にせず、丸ごとの絵か、まわりの肌の色で塗る）,
            "orphanInpaint": 塗るときに見るまわりの広さ px（既定 4）,
            "gazeFromBase": true（黒目を動かした絵の房の切れ端は、o の仲間と同じく、元の目で見つけた房のそばだけ替える）}:
      消した所は透明になって、下の頭の部品が見える。頭の部品には基準の目（開いた目）が髪の下まで描いてあるので、閉じた目などの
      差し替えのとき、髪が垂れて動くと（首をかしげる・顔を向ける）、目じりのはねや上まつげの先が、肌の上に浮いて見えた。
      fill があれば、キーが keep の文字で始まらない差し替え（o・o-D・ol は keep）では、下の絵の黒い線のうち、見えている基準の目の線
      （keep の最初のキーの絵の所）から reach px までつながる所で、差し替えの絵が覆いきれていない所（消した所か、ふちのぼかしで
      すけていて差し替えの絵が黒い線でない所）を、まわりの肌の色で埋めて下に敷く。茶色い髪の近くは埋めない。keep の差し替えは消すだけ。
      また、どの差し替えでも、消した所のそばに残った小さな黒いかけら（目の線とつながらない、細い髪の房の切れ端）を消す。
      部品に "whole"（髪の下まで丸ごと描いた差し替えの絵。face_parts を見る）がある差し替えは、下の基準の目の線を残さず
      肌の色で埋め、消した所に丸ごとの絵の目（線・白目。肌と髪の色でない所で、見えている目とつながる所）を敷く
      （半分開いた目などで、下の開いた目の目じりの先と形が合わず、髪が動くと段に見えた）。
      見えている所に残った細い房の切れ端（目じりの上のとげ、白目を横切る灰色の線）も、丸ごとの絵（房を消させた）に替える（_whole_strand）。
      keep の差し替え（開いた目 o）に丸ごとの絵があれば、房の切れ端だけを替える（黒目を動かした絵は、o で見つけた房のそばだけ）。"""
    import cv2

    s = ndimage.grey_dilation(soft, size=(2 * grow + 1, 2 * grow + 1)) if grow else soft
    under = np.asarray(Image.open(art / fill["under"]).convert("RGBA")) if fill else None
    keep = tuple((fill or {}).get("keep", ["o"]))
    for n in names:
        P = index["parts"].get(n)
        if not P:
            print(f"  ⚠ clear: 部品がありません: {n}")
            continue
        ax, ay = P["anchor"]
        L0 = clean = U = None
        filled, npx = [], 0
        if fill and keep[0] in P["files"]:
            ref = np.asarray(Image.open(art / P["files"][keep[0]]).convert("RGBA"))
            h, w = ref.shape[:2]
            x0, y0 = int(round(ax - w / 2)), int(round(ay - h / 2))
            cut = _crop_full(s, x0, y0, w, h)
            U = _crop_full(under, x0, y0, w, h)
            lum = U[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
            solid = U[..., 3] > 127
            # 茶色い髪: 明るさ 20 以上で、色合いが赤い所（緑が赤の hairGR 倍より小さい）。髪のふちの線や影のこげ茶（明るさ 20〜60）も入る。
            # 目の線の芯はほとんど真っ黒（明るさ 12 ほど）なので入らない。黒い線のふちのぼやけた所は肌と黒のまざりで、緑と赤の比が肌と同じ
            rgbU = U[..., :3].astype(np.float32)
            # ほとんど黒い所は緑と赤の比がばらつくので、赤と緑の差（hairRG 以上）も見る（14 度の右の目じりの線が髪とみなされて残った）
            hair = (solid & (lum >= 20) & (lum < fill.get("hairLum", 180)) & (rgbU[..., 1] < rgbU[..., 0] * fill.get("hairGR", 0.62))
                    & (rgbU[..., 0] - rgbU[..., 1] >= fill.get("hairRG", 20)))
            # 髪は大きなかたまり。目の線の先のうすい茶色の 1〜2 px は髪にしない（そこを埋めず、黒い点が残った）
            hl, hn = ndimage.label(hair, structure=np.ones((3, 3)))
            if hn:
                hs = ndimage.sum(hair, hl, np.arange(1, hn + 1))
                hair = np.isin(hl, 1 + np.nonzero(hs >= fill.get("hairMin", 30))[0])
            # 髪のふちの明るいピンクと、その外の細い線も髪のうち（14 度の左で、ふちが肌の色に塗られた）
            rim = (solid & (lum >= 20) & (lum < 205) & (rgbU[..., 1] < rgbU[..., 0] * fill.get("rimGR", 0.74))
                   & (rgbU[..., 0] - rgbU[..., 1] >= 20) & ndimage.binary_dilation(hair, iterations=int(fill.get("rimNear", 3))))
            hair = hair | rim
            dark = solid & (lum < fill.get("dark", 75)) & ~hair
            # 見えている基準の目の線から、黒い線をたどる。たどるのは reach px まで（14 度では目じりが髪のふちの線に
            # くっついていて、長くたどると髪の線まで拾い、髪を肌の色でこすったようになった）
            reach = dark & (ref[..., 3] > 127) & (cut < 0.05)
            for _ in range(int(fill.get("reach", 20))):
                reach = ndimage.binary_dilation(reach, structure=np.ones((3, 3), bool)) & dark
            # 茶色い髪の近くは埋めない（髪のふちの線は残す。14 度では目じりのはねが髪のふちにくっついている）
            near_hair = ndimage.uniform_filter(hair.astype(np.float32), 5) > fill.get("hairNear", 0.2)   # 髪から 2 px ほどまで
            L0 = reach & ~near_hair
            if L0.any():
                # 埋める色: まわりの肌の所だけの色をなめらかに平均したもの（まわりの色で穴を埋めるやり方では、
                # 目の線のまわりの白目や黒目の色がまざって灰色になった）
                skin = (solid & (lum > 160) & ~hair & (rgbU[..., 1] > rgbU[..., 0] * 0.72)
                        & (rgbU[..., 1] < rgbU[..., 0] * 0.95)).astype(np.float32)
                sg = float(fill.get("skinBlur", 6))
                wgt = ndimage.gaussian_filter(skin, sg)
                clean = np.stack([ndimage.gaussian_filter(rgbU[..., c] * skin, sg) for c in range(3)], -1) / np.maximum(wgt, 1e-3)[..., None]
                # 太い線のまん中など、まわりに肌の少ない所は、広い範囲の肌の色を使う
                wg2 = ndimage.gaussian_filter(skin, sg * 4)
                wide = np.stack([ndimage.gaussian_filter(rgbU[..., c] * skin, sg * 4) for c in range(3)], -1) / np.maximum(wg2, 1e-3)[..., None]
                clean = np.where((wgt < 0.02)[..., None], np.where((wg2 < 0.002)[..., None], rgbU, wide), clean)
            else:
                L0 = None
        wholes = (P.get("whole") or {}) if fill else {}
        nwhole = nstrand = 0
        # keep の元の差し替え（o）を先に。その房の切れ端の所を、黒目を動かした差し替え（ol など）にも使う
        rest_fix = {}
        # 黒目を動かした絵の房の切れ端を、元の目（keep のほか、"gazeFromBase" なら 1 文字の差し替え h・w なども）で見つけた房のそばだけ替える。
        # 動かした絵（hr・wr など）の黒目は丸ごとの絵の黒目と位置がちがい、黒目を房と取りちがえて白目に替え、黒目が縦に切れた
        # （先生の正面）。o の仲間と同じ決まり（下の rk）にする。14 度などほかのポーズは今までどおり
        bases = tuple(keep) + (tuple(k for k in P["files"] if len(k) == 1 and k not in keep) if fill and fill.get("gazeFromBase") else ())
        for key, f in sorted(P["files"].items(), key=lambda kv: 0 if kv[0] in keep else 1):
            im = np.asarray(Image.open(art / f).convert("RGBA")).copy()
            h, w = im.shape[:2]
            x0, y0 = int(round(ax - w / 2)), int(round(ay - h / 2))
            cut = _crop_full(s, x0, y0, w, h)
            wf = wholes.get(key)
            im[..., 3] = (im[..., 3] * (1 - np.clip(cut, 0, 1))).round().astype(np.uint8)
            removed = None
            if fill:
                # 消した所のそばに残った、小さな黒いかけら（差し替えの絵に描かれた細い髪の房が、髪の型から少しずれていて
                # 消しきれずに残ったもの。目の線とはつながらない）を消す（先生の正面、右目の上）
                vl = im[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
                vd = (vl < fill.get("dark", 75)) & (im[..., 3] > 32)
                lab, nl = ndimage.label(vd, structure=np.ones((3, 3)))
                if nl:
                    near = ndimage.binary_dilation(cut > 0.01, iterations=int(fill.get("orphanNear", 12)))
                    idx = np.arange(1, nl + 1)
                    size = ndimage.sum(vd, lab, idx)
                    touch = ndimage.maximum(near, lab, idx)
                    bad = idx[(size < fill.get("orphan", 40)) & (touch > 0)]
                    if len(bad):
                        # かけらのまわり 2 px もいっしょに消す（房の明るいすじやぼやけた灰色が残ったため。下は頭の部品の肌）
                        rm = ndimage.binary_dilation(np.isin(lab, bad), iterations=2)
                        # 同じ房の続き（途中が灰色で切れて、別のかけらになった端）も消す。灰色までつないで、
                        # 消した所のすぐそばに残る小さな所だけ（14 度の閉じた目で、房の下の端が残った）
                        vg = (vl < fill.get("dark", 75) + 40) & (im[..., 3] > 32)
                        lg, ng = ndimage.label(vg, structure=np.ones((3, 3)))
                        if ng:
                            gi = np.arange(1, ng + 1)
                            for _ in range(3):
                                rest = ndimage.sum(vg & ~rm, lg, gi)
                                tg = ndimage.maximum(ndimage.binary_dilation(rm, iterations=2), lg, gi)
                                add = np.isin(lg, gi[(rest > 0) & (rest < fill.get("orphan", 40)) & (tg > 0)]) & ~rm
                                if not add.any():
                                    break
                                # ななめのとなりも含めて 2 px、灰色（肌でない所）まで消す（房の先のうすい灰色が点で残った）
                                rm = rm | (ndimage.binary_dilation(add, structure=np.ones((3, 3)), iterations=2) & (vl < 200))
                        # 消した所のうち、髪の型の外（cut がない、ふだん見えている所）は透明にしない。透明にすると、下の頭の部品に髪の下まで
                        # 描いてある開いた目の線のふちがのぞき、その上に敷く肌の色（頭の部品の肌）も差し替えの肌と少しちがって、
                        # 房の形がうすい点々で残った（先生の正面、閉じた目の右の目じりの上）。透明度はそのままで、
                        # 丸ごとの絵がある差し替えはその色、ない差し替え（c・s・m）はまわりの差し替えの肌の色（cv2.inpaint）で塗る。
                        # fill の "orphanPaint": true のときだけ（14 度などほかのポーズは今までどおり。キャラの箱のポーズの clearFill で付ける）
                        vis = rm & (cut < 0.01) & (im[..., 3] > 0) if fill.get("orphanPaint") else None
                        if vis is not None:
                            # 房の先のうすい灰色（明るさ 115〜205）が、消した所のすぐ外に 2〜3 px の点で残った（正面の m）。
                            # 消した所にくっつく小さな所（orphan px 未満。まぶたの線や白目の影は大きいので入らない）も塗る
                            tg2 = (vl < fill.get("orphanTail", 205)) & (im[..., 3] > 32) & ~rm
                            lt, nt = ndimage.label(tg2, structure=np.ones((3, 3)))
                            if nt:
                                it = np.arange(1, nt + 1)
                                tt = ndimage.maximum(ndimage.binary_dilation(rm, structure=np.ones((3, 3))), lt, it)
                                tail = np.isin(lt, it[(ndimage.sum(tg2, lt, it) < fill.get("orphan", 40)) & (tt > 0)]) & (cut < 0.01)
                                vis = vis | tail
                        if vis is not None and vis.any():
                            Wv = None
                            if wf:
                                Wv = np.asarray(Image.open(art / wf).convert("RGB"))
                                Wv = Wv if Wv.shape[:2] == (h, w) else None
                            if Wv is None:
                                unknown = (rm | vis | (cut > 0.01) | (im[..., 3] < 64)).astype(np.uint8) * 255
                                Wv = cv2.inpaint(np.ascontiguousarray(im[..., :3]), unknown, float(fill.get("orphanInpaint", 4)), cv2.INPAINT_TELEA)
                            im[..., :3] = np.where(vis[..., None], Wv, im[..., :3])
                            rm = rm & ~vis
                        im[..., 3] = np.where(rm, 0, im[..., 3]).astype(np.uint8)
                        removed = rm
            fm = None
            if L0 is not None and not key.startswith(keep) and L0.shape == (h, w):
                # 埋める所: 下の基準の目の線のうち、この差し替えの絵が覆いきれていない（すけている）所で、
                # 髪の下（差し替えの中が分からない）か、差し替えの絵が黒い線でない所（ふちのぼかしで下の線がうすく見えていた）
                vl = im[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
                need = L0 & (im[..., 3] < 250) & ((cut > 0.01) | (vl > fill.get("dark", 75) + 40)
                                                    | (removed if removed is not None else False))   # かけらを消した穴も埋める
                if need.any() and not wf:
                    # 差し替えの目の線が髪の型のふちまで来ていて、下の線がその続きになっている所は残す
                    # （開いた目では下の目じりの先がそのまま続きになる。埋めると目じりが丸く切れた）
                    # 丸ごとの絵がある差し替えは、続きも丸ごとの絵の線を使うので、下の線は全部埋める
                    own = (vl < fill.get("dark", 75)) & (im[..., 3] > 200)
                    own_edge = own & ndimage.binary_dilation(cut > 0.01, iterations=int(fill.get("contNear", 2)))
                    if own_edge.any():
                        nlab, nn = ndimage.label(need, structure=np.ones((3, 3)))
                        if nn:
                            nidx = np.arange(1, nn + 1)
                            cont = ndimage.maximum(ndimage.binary_dilation(own_edge, iterations=1), nlab, nidx)
                            need = need & ~np.isin(nlab, nidx[cont > 0])
                if need.any():
                    keep_hair = ~ndimage.binary_dilation(hair, iterations=1)   # 髪とそのふちには肌の色を塗らない
                    m = ndimage.binary_dilation(need, iterations=2) & keep_hair & (U[..., 3] > 0)
                    fm = np.clip(ndimage.gaussian_filter(m.astype(np.float32), 0.7) * 1.5, 0, 1) * (U[..., 3] / 255.0) * keep_hair
                    filled.append(key)
                    npx = max(npx, int(need.sum()))
            wa = None
            if wf:
                Wim = np.asarray(Image.open(art / wf).convert("RGB")).astype(np.float32)
                if Wim.shape[:2] == (h, w):
                    if not key.startswith(keep):
                        wa = _whole_eye(Wim, im, cut, fill)
                        if wa is not None:
                            nwhole += 1
                    # 見えている所に残った髪の房の切れ端（目じりの上や白目を横切る細い線。丸ごとの絵では消させた）を、
                    # 丸ごとの絵に替える（正面の d などで、目じりの上の「T」の縦の線が残った）。
                    # keep の差し替え（開いた目 o。目じりは下の頭の部品のまま）も、房の線だけは替える。o の黒目を動かした絵（ol など）は、
                    # 丸ごとの絵の黒目と位置が違い、黒目のつやの差を房と取りちがえた（14 度の左目で、つやが白く欠けた）。
                    # その絵の房の切れ端は o の房と同じ所ではなく、数 px ずれている（白目も描き直されている）ので、
                    # o で見つけた房から wholeRestNear px 以内だけを替える（小さな切れ端と、まぶたの線にくっついた切れ端も。正面の oU で 2 px の点が残った）
                    rk = next((k for k in bases if key.startswith(k) and k != key), None)
                    if rk is not None and rk in rest_fix:
                        rfb, rim = rest_fix[rk]
                        # 動いた黒目（太い・茶色）は房ではない（正面の or で、黒目が白く欠けた）: 細い線で、茶色の少ない切れ端だけ
                        fb = None
                        if rfb is not None and rfb.shape == im.shape[:2]:
                            fb = _whole_strand(Wim, im, cut, dict(fill, wholeFixMin=fill.get("wholeRestMin", 2), wholeLineRing=fill.get("wholeRestRing", 0.5)),
                                               only=ndimage.binary_dilation(rfb > 0.01, iterations=int(fill.get("wholeRestNear", 8))),
                                               close=ndimage.binary_dilation(rfb > 0.01, iterations=2))
                            # o と同じ色の所は o と同じに替える（まぶたの上の肌に残った茶色の房の線は、茶色なので上では拾わない。
                            # o で消えて ol で残ると、目を動かしたときに線が出たり消えたりする）
                            # 黒目を動かした絵は描き直してあり、同じ房でも色が 40 ほどちがう（12 までにしたら、房が点線になって残った）。
                            # 40 までは o と同じに替え、64 に向けてうすくする（動いた黒目は o の白目と 100 以上ちがうので替えない）
                            dso = np.abs(im[..., :3].astype(np.int16) - rim[..., :3].astype(np.int16)).max(-1).astype(np.float32)
                            s0, s1 = float(fill.get("wholeSame", 40)), float(fill.get("wholeSameFar", 64))
                            # まわり 5 px に o とちがう所（動いた黒目）があれば替えない（黒い房と黒目のふちがたまたま重なった所を
                            # 白目に替えて、正面の or で黒目のふちに白いすじが入った）
                            fs = rfb * ndimage.minimum_filter(np.clip((s1 - dso) / (s1 - s0), 0, 1), size=int(fill.get("wholeSameAround", 5))) * (im[..., 3] > 200)
                            fb = fs if fb is None else np.maximum(fb, fs)
                            if not fb.any():
                                fb = None
                    else:
                        fb = _whole_strand(Wim, im, cut, fill)
                        if key in bases:
                            rest_fix[key] = (fb, im.copy())
                    if fb is not None:
                        im[..., :3] = (im[..., :3] * (1 - fb[..., None]) + Wim * fb[..., None]).round().clip(0, 255).astype(np.uint8)
                        nstrand += 1
            if fm is not None or wa is not None:
                # 下から: 肌の色（下の基準の目の線を埋める）→ 丸ごとの絵の目 → 差し替えの絵（消した所はすけている）
                lr = np.zeros((h, w, 3), np.float32)
                la = np.zeros((h, w, 1), np.float32)
                if fm is not None:
                    lr, la = clean.astype(np.float32), fm[..., None]
                if wa is not None:
                    wa3 = wa[..., None]
                    A1 = wa3 + la * (1 - wa3)
                    lr = (Wim * wa3 + lr * la * (1 - wa3)) / np.maximum(A1, 1e-6)
                    la = A1
                a = im[..., 3:4] / 255.0
                bb = la * (1 - a)
                A = a + bb
                rgb = (im[..., :3] * a + lr * bb) / np.maximum(A, 1e-6)
                im = np.dstack([np.where(A > 0, rgb, im[..., :3]), A * 255]).round().clip(0, 255).astype(np.uint8)
            Image.fromarray(im, "RGBA").save(art / f)
        if filled:
            print(f"    {n}: 下の絵の基準の目の線（多い差し替えで {npx} px）を、{len(filled)} 枚で肌の色で埋めた（{'・'.join(keep)} で始まる差し替えは消すだけ）")
        if nwhole:
            print(f"    {n}: 髪の下に、丸ごと描いた目を {nwhole} 枚で敷いた")
        if nstrand:
            print(f"    {n}: 見えている所に残った房の切れ端を、{nstrand} 枚で丸ごとの絵に替えた")


def _whole_eye(Wim: np.ndarray, im: np.ndarray, cut: np.ndarray, fill: dict) -> np.ndarray | None:
    """丸ごとの絵（Wim、部品と同じ大きさの RGB）から、髪の下に敷く目の所の透明度（0〜1）。
    目 = 肌の色でも茶色い髪の色でもない所（線・白目・白目の影・線のふちのにじみ）のうち、差し替えの見えている目の線と
    つながる所。敷くのは、髪の型で消した所（cut）とそのまわり 2 px だけ（見えている所は差し替えの絵のまま）。"""
    lum = Wim @ np.array([0.299, 0.587, 0.114], np.float32)
    r, g = Wim[..., 0], Wim[..., 1]
    skin = (lum > fill.get("wholeSkinLum", 150)) & (g > r * 0.70) & (g < r * 0.96)
    hair = (lum >= 20) & (lum < fill.get("hairLum", 180)) & (g < r * fill.get("hairGR", 0.62)) & (r - g >= fill.get("hairRG", 20))
    hl, hn = ndimage.label(hair, structure=np.ones((3, 3)))
    if hn:
        hs = ndimage.sum(hair, hl, np.arange(1, hn + 1))
        hair = ndimage.binary_dilation(np.isin(hl, 1 + np.nonzero(hs >= fill.get("hairMin", 30))[0]), iterations=2)
    eye = ~skin & ~hair
    vl = im[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    own = (vl < fill.get("dark", 75)) & (im[..., 3] > 200)
    lab, n = ndimage.label(eye, structure=np.ones((3, 3)))
    if not n or not own.any():
        return None
    idx = np.arange(1, n + 1)
    hit = ndimage.maximum(ndimage.binary_dilation(own, iterations=1), lab, idx)
    eye = np.isin(lab, idx[hit > 0])
    region = ndimage.binary_dilation(cut > 0.01, iterations=2)
    rs = np.clip(ndimage.gaussian_filter(region.astype(np.float32), 1.0) * 1.5, 0, 1)
    wa = eye.astype(np.float32) * rs
    return wa if wa.max() > 0 else None


def _whole_strand(Wim: np.ndarray, im: np.ndarray, cut: np.ndarray, fill: dict, only: np.ndarray | None = None,

                  close: np.ndarray | None = None) -> np.ndarray | None:
    """差し替えの見えている所に残った細い髪の房の切れ端を、丸ごとの絵に替える所の割合（0〜1）。
    切れ端 = 髪の型で消した所から wholeFixNear px 以内で、差し替えは暗い（線）のに、丸ごとの絵では明るい（肌・白目）所と、
    wholeLineNear px 以内で、白目を横切る灰色の細い線（丸ごとの絵では白目か肌。まわりが丸ごとの絵の黒い線に沿うものは除く）。
    小さすぎるもの（線のふちのにじみのずれ。wholeFixMin px 未満）は除く。"""
    lv = np.array([0.299, 0.587, 0.114], np.float32)
    vl = im[..., :3].astype(np.float32) @ lv
    wl = Wim @ lv
    near = ndimage.binary_dilation(cut > 0.01, iterations=int(fill.get("wholeFixNear", 14)))
    st = (near & (im[..., 3] > 200) & (cut < 0.5) & (vl < fill.get("dark", 75) + 40)
          & (wl > vl + fill.get("wholeFixGap", 80)))
    lab, n = ndimage.label(st, structure=np.ones((3, 3)))
    if n:
        idx = np.arange(1, n + 1)
        st = np.isin(lab, idx[ndimage.sum(st, lab, idx) >= fill.get("wholeFixMin", 6)])
    # 白目を横切る灰色の細い線（房の先がうすく描かれたもの。正面の d・l・w で、目じりから 30 px ほど内側に残った）:
    # 少し遠くまで見て、丸ごとの絵では白目（上まぶたの下の青い影も）か肌の明るさの所。まわりが丸ごとの絵の黒い線に沿っている所（まつげや
    # 上まぶたの線が 1 px ずれただけの所）は除く
    near2 = ndimage.binary_dilation(cut > 0.01, iterations=int(fill.get("wholeLineNear", 40)))
    gl = (near2 & (im[..., 3] > 200) & (cut < 0.5) & (vl < 200) & (wl > fill.get("wholeLineLight", 150)) & (wl > vl + fill.get("wholeLineGap", 50)))
    lab2, n2 = ndimage.label(gl, structure=np.ones((3, 3)))
    if n2:
        idx2 = np.arange(1, n2 + 1)
        size2 = ndimage.sum(gl, lab2, idx2)
        wdark = wl < fill.get("dark", 75) + 40
        ok = []
        for i in idx2[size2 >= fill.get("wholeFixMin", 6)]:
            comp = lab2 == i
            rr = ndimage.binary_dilation(comp, iterations=1) & ~comp
            if rr.any() and (wdark & rr).sum() / rr.sum() < fill.get("wholeLineRing", 0.3):
                ok.append(i)
        if ok:
            st = st | np.isin(lab2, ok)
    if only is not None and st.any():
        # only の所（o で見つけた房のそば）にかかる、細い（いちばん太い所の半分の幅が wholeThin px まで）、
        # 茶色の少ない（wholeBrown の割合まで）切れ端だけ（黒目を動かした絵で、動いた黒目を房と取りちがえないように）。
        # 全部が close の中（o で消した房の 2 px 以内）にある細い切れ端は、茶色でもよい（まぶたの上の肌に残る房の先の点。
        # 14 度の ol などで「！」の点のように残った）
        lab3, n3 = ndimage.label(st, structure=np.ones((3, 3)))
        idx3 = np.arange(1, n3 + 1)
        rgb = im[..., :3].astype(np.float32)
        brown = ((rgb[..., 0] - rgb[..., 2]) > fill.get("brownRB", 25)) & (rgb.mean(-1) > 25)
        ok = ((ndimage.maximum(only, lab3, idx3) > 0)
              & (ndimage.maximum(ndimage.distance_transform_edt(st), lab3, idx3) <= fill.get("wholeThin", 2.0))
              & ((ndimage.mean(brown, lab3, idx3) <= fill.get("wholeBrown", 0.2))
                 | ((ndimage.minimum(close, lab3, idx3) > 0) if close is not None else False)))
        st = np.isin(lab3, idx3[ok])
    if not st.any():
        return None
    m = ndimage.binary_dilation(st, iterations=1)
    return np.clip(ndimage.gaussian_filter(m.astype(np.float32), 0.7) * 1.5, 0, 1)


def check_art(art: Path, spec: dict, faces_only: bool = False) -> None:
    """art.json の書きまちがいと、絵の置き忘れを、セルを書き出す前に知らせる（draw・film・previz の中身は、それぞれの命令で見る）"""
    text = lambda v: isinstance(v, str) and v != ""
    lost = []

    def need(ok, what, eg, v):
        if not ok:
            raise SystemExit(f"art.json の {what}は、{eg} のように書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")

    def pic(what, v, must=True):
        if v is None and not must:
            return
        need(text(v), f"{what}（絵の場所。art フォルダから）", '"src/bg.png"', v)
        if not (art / v).is_file():
            lost.append(f"  {what}: {art / v}")

    def rect(what, v):
        need(isinstance(v, list) and len(v) == 4 and all(map(is_num, v)) and v[2] > 0 and v[3] > 0, f"{what}（元の絵の中の範囲）", "[横, 縦, 幅, 高さ]", v)

    def each(k):
        ls = spec.get(k) or []
        need(isinstance(ls, list) and all(isinstance(x, dict) for x in ls), f"{k} ", '[{"name": "名前", ...}, ...]', spec.get(k))
        for n, x in enumerate(ls, 1):
            need(text(x.get("name")), f"{k} の {n} つ目の name ", '"名前"', x.get("name"))
            yield x["name"], x

    need(isinstance(spec, dict), "全体", '{"frame": [1920, 1080], "cels": [...]}', spec)
    for n, F in each("faces"):
        rect(f"faces の {n} の crop", F.get("crop"))
        pic(f"faces の {n} の base", F.get("base"))
        if not faces_only:
            rect(f"faces の {n} の box", F.get("box"))
    if not faces_only:
        for k in ("copies", "cels", "sheets"):
            for n, c in each(k):
                pic(f"{k} の {n} の src", c.get("src"))
                need(k != "sheets" or isinstance(c.get("parts"), list) and c["parts"] and all(map(text, c["parts"])), f"sheets の {n} の parts（絵の並びの名前）", '["A", "I", "O"]', c.get("parts"))
        for n, P in each("poses"):
            cels = P.get("cels")
            need(isinstance(cels, dict) and cels, f"poses の {n} の cels ", '{"stand": "stand.png"}', cels)
            need(text(P.get("base")) and P["base"] in cels, f"poses の {n} の base（基準のポーズ。cels に書いた名前）", json.dumps(next(iter(cels)), ensure_ascii=False), P.get("base"))
            for p, f in cels.items():
                pic(f"poses の {n} の cels の {p}", f)
            if P.get("faceBox"):
                rect(f"poses の {n} の faceBox", P["faceBox"])
            G = P.get("grade")
            need(not G or (all(k in GRADES["night"] and is_num(v) for k, v in G.items()) if isinstance(G, dict) else text(G) and G in GRADES),
                 f"poses の {n} の grade（色の仕上げ）", "・".join(f'"{k}"' for k in GRADES) + f" か {json.dumps(GRADES['night'])}", G)
        for n, C in each("cutouts"):
            need(text(C.get("cel")), f"cutouts の {n} の cel（切り出すセルの名前）", '"hikari_sit"', C.get("cel"))
            pic(f"cutouts の {n} の mask", C.get("mask"))
            for k in ("plate", "from", "patch"):
                pic(f"cutouts の {n} の {k}", C.get(k), must=False)
        for n, M in each("mouths"):
            pic(f"mouths の {n} の base", M.get("base"))
            rect(f"mouths の {n} の box", M.get("box"))
    if lost:
        mk = art.parent / "make_art.py"
        raise SystemExit("絵がありません（セルは、まだ何も書き出していません）:\n" + "\n".join(lost[:20]) + (f"\n  ほか {len(lost) - 20} 枚" if len(lost) > 20 else "")
                         + (f"\n  先に python \"{mk}\" で絵を描いてください" if mk.is_file() else "\n  art.json に書いた場所（art フォルダから）を確かめてください"))


def face_crops(scene_dir: str) -> None:
    """faces の基準の顔を、描き直しの元として src/faces/<name>_base.png に書き出す（3 倍に拡大）。"""
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    check_art(art, spec, faces_only=True)
    if not spec.get("faces"):
        print("  art.json に faces（顔の差し替え）がないので、書き出す顔はありません")
        return
    (art / "src" / "faces").mkdir(parents=True, exist_ok=True)
    done = set()
    for F in spec.get("faces", []):
        key = (F["base"], tuple(F["crop"]))
        if key in done:
            continue
        done.add(key)
        x, y, w, h = F["crop"]
        im = Image.open(art / F["base"]).convert("RGB").crop((x, y, x + w, y + h))
        out = art / "src" / "faces" / f"{Path(F['base']).stem}_base.png"
        im.resize((w * 3, h * 3), Image.LANCZOS).save(out)
        print(f"  → {out.relative_to(art)}")


def _base_height(art: Path, P: dict) -> int:
    """基準のポーズの人物の背の高さ（台紙の px）。"""
    a = np.asarray(cut(art / P["cels"][P["base"]], "green"))[..., 3] > 0
    ys = np.where(a.any(1))[0]
    return int(ys[-1] - ys[0]) if len(ys) else 1


GRADES = {
    # 夜: 線や髪のような暗い所はそのまま残し、明るい所だけを縮め（L* が knee より上を k 倍）、色みを chroma 倍にして、
    #     明るい所ほど青みに寄せる（cool）
    "night": {"knee": 8.0, "k": 0.55, "chroma": 0.6, "cool": 8.0},
}


def grade_rgb(rgb: np.ndarray, G: dict) -> np.ndarray:
    """RGB（uint8）の色を、Lab で夜の色などに置きかえる（形はさわらない）"""
    import cv2
    lab = cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2Lab)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    kn, k = float(G.get("knee", 8.0)), float(G.get("k", 0.55))
    L2 = np.where(L <= kn, L, kn + k * (L - kn))
    c = float(G.get("chroma", 0.6))
    b2 = b * c - float(G.get("cool", 8.0)) * np.clip(L2 / 27.0, 0, 1.3)
    out = cv2.cvtColor(np.dstack([L2, a * c, b2]).astype(np.float32), cv2.COLOR_Lab2RGB)
    return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)


def graded_cel(art: Path, P: dict, pose: str, cel: Image.Image) -> tuple[Image.Image, str]:
    """セル（切り抜いた RGBA）の色を、いちばん細かい絵に色の仕上げ（P["grade"]）をかけてから縮めたものに置きかえる。
    描いた紙の絵には、紙ごとの色の直し（draw の _apply_fix: 色ごとの明るさの平均とばらつきをそろえる）がかかっている。
    細かい絵を縮めてセルと比べ、同じ直しを出して、細かい絵にかけてから仕上げる（紙ごとに色がずれてちらつかないように）。"""
    import cv2
    from .draw import _hires_figure
    G = P["grade"] if isinstance(P["grade"], dict) else GRADES[P["grade"]]
    c = np.asarray(cel.convert("RGBA")).copy()
    al = c[..., 3]
    out = c.copy()
    out[..., :3] = grade_rgb(c[..., :3], G)          # 下地: セルの大きさのまま仕上げた色（ふちの薄い所の分）
    hi = _hires_figure(art, P, pose)
    ys, xs = np.nonzero(al > 128)
    if hi is None or len(ys) == 0:
        return Image.fromarray(out, "RGBA"), "色の仕上げ（細かい絵なし。セルの大きさで）"
    hi = cv2.cvtColor(hi, cv2.COLOR_BGR2RGB)
    g = hi.astype(int)
    fg = (g[..., 1] - np.maximum(g[..., 0], g[..., 2])) < 60
    hy, hx = np.nonzero(fg)
    hi, fg = hi[hy.min() : hy.max() + 1, hx.min() : hx.max() + 1].copy(), fg[hy.min() : hy.max() + 1, hx.min() : hx.max() + 1]
    lum = hi[fg].astype(np.float32).mean(1)
    line = np.median(hi[fg][lum <= np.percentile(lum, 5)], axis=0)     # 線の色（まわりをこの色にして縮める。ふちが緑にならない）
    hi[~fg] = line.astype(np.uint8)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    small = cv2.resize(hi, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    inner = ndimage.binary_erosion(al[y0:y1, x0:x1] == 255, iterations=2)
    if inner.sum() < 200:
        return Image.fromarray(out, "RGBA"), "色の仕上げ（重なりが少ない。セルの大きさで）"
    src, dst = small[inner].astype(np.float32), c[y0:y1, x0:x1, :3][inner].astype(np.float32)
    k = np.clip((dst.std(0) + 1e-3) / (src.std(0) + 1e-3), 0.6, 1.6)
    fixed = np.clip((hi.astype(np.float32) - src.mean(0)) * k + dst.mean(0), 0, 255).astype(np.uint8)
    small = cv2.resize(grade_rgb(fixed, G), (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    out[y0:y1, x0:x1, :3] = small
    d = (dst.mean(0) - src.mean(0))
    return Image.fromarray(out, "RGBA"), f"色の仕上げ（{hi.shape[1]}x{hi.shape[0]} の絵から。紙の色の直し RGB {d[0]:+.0f} {d[1]:+.0f} {d[2]:+.0f}）"


def tell_sizes(sizes: dict, frame: list) -> None:
    """縦横比は "frame" と同じで、大きさだけちがう絵の知らせ。sizes: {(横, 縦): [絵の名前]}。
    縦横比のちがう絵（横長の背景・別の紙に描いた物）は、わざとその大きさなので知らせない"""
    W, H = frame
    for (w, h), names in sizes.items():
        if abs(w / h / (W / H) - 1) > 0.01 or abs(w / W - 1) < 0.01:
            continue
        who = "・".join(names[:6]) + (f" ほか {len(names) - 6} 枚" if len(names) > 6 else "")
        print(f'  ⚠ "frame"（{W}×{H}）と大きさのちがう絵があります: {who}（{w}×{h}）。絵は縮めも広げもせずに置くので、{w / W:.2f} 倍の大きさで映り、場所もずれます。\n'
              f'    どの絵もこの大きさなら "frame" を [{w}, {h}] に（box・camera などの置き場所の数字も、その px で）。この絵だけなら、絵を {W}×{H} にしてください')


def run(scene_dir: str) -> None:
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    if not spec.get("frame"):
        raise SystemExit(f'{art / "art.json"} に "frame": [横, 縦] がありません。元の絵の大きさ（置き場所の基準の px）を書いてください。例: "frame": [1920, 1080]')
    check_art(art, spec)
    outdir = art / "cels"
    outdir.mkdir(exist_ok=True)
    index = {"frame": spec["frame"], "cels": {}, "parts": {}}
    sizes = {}                                         # 元の絵の大きさ: {(横, 縦): [絵の名前]}
    if spec.get("view"):  # 撮る枠（紙より小さい。stage.js）
        index["view"] = spec["view"]

    for c in spec.get("copies", []):
        im = Image.open(art / c["src"])
        if alpha_of(im) is not None:
            print(f"  ⚠ {c['name']}: 透明な所のある絵が copies にあります。copies は透明を残さず、奥の層を隠します。"
                  f'cels に {{"name": "{c["name"]}", "src": "{c["src"]}", "key": "alpha"}} と書いてください')
        im = im.convert("RGB")
        sizes.setdefault(im.size, []).append(c["name"])
        im.save(outdir / f"{c['name']}.png")
        index["cels"][c["name"]] = {"file": f"cels/{c['name']}.png", "box": [0, 0, im.width, im.height]}
        print(f"  {c['name']}: そのまま")

    for c in spec.get("cels", []):
        im = cut_src(art, c["src"], c.get("key", "green"), c.get("rgb", "source"))
        sizes.setdefault(im.size, []).append(c["name"])
        if c.get("bleed"):
            im = bleed(im)
        if c.get("erase"):
            im = erase(im, c["erase"])
        x, y, w, h = bbox(im)
        if c.get("mirror"):  # 横に流す層: 左右を反転した絵を右につなげる。つなぎ目の両側が同じ列になるので、継ぎ目が出ない
            x = 0
            im = im.crop((0, y, im.width, y + h))
            both = Image.new(im.mode, (im.width * 2, h))
            both.paste(im, (0, 0))
            both.paste(im.transpose(Image.FLIP_LEFT_RIGHT), (im.width, 0))
            im, w = both, both.width
        elif c.get("seamless"):  # 横に流す層: 横は切らずに、左右の端を重ねてつなぐ
            x, w = 0, im.width
            im = seamless(im.crop((0, y, im.width, y + h)), int(c["seamless"]))
            w = im.width
        else:
            im = im.crop((x, y, x + w, y + h))
        if c.get("extend"):  # 下へ霞でのばす（例 {"px": 220, "haze": "#c79aa8"}）。box の高さもその分のびる
            im = extend_bottom(im, c["extend"])
            h = im.height
        if c.get("fade"):  # ふちを透かす（例 {"bottom": 40}: 下 40px をだんだん透明に。切り口の直線を見せない）
            im = fade_edges(im, c["fade"])
        im.save(outdir / f"{c['name']}.png")
        index["cels"][c["name"]] = {"file": f"cels/{c['name']}.png", "box": [x, y, w, h]}
        print(f"  {c['name']}: 切り抜き（幅 {w} × 高さ {h}、左上 {x},{y}）")

    # ポーズ: 人ごとに、基準のポーズの顔の位置を、ほかのポーズの中で探す
    #   draw で描かせた原画と中割り（src/draw/）も、描けているものはポーズに入れる（celkit/draw.py）
    from .draw import _cycle_specs, cycle_moves, pose_cels
    index["poseSets"] = {}
    all_cels = {}
    for P in spec.get("poses", []):
        cels, noface, between, missing = pose_cels(art, P)
        all_cels[P["name"]] = cels
        index["poseSets"][P["name"]] = {"poses": {pose: f"{P['name']}_{pose}" for pose in cels}, "between": between}
        if missing:
            print(f"  {P['name']}: まだ描けていない絵 {len(missing)} 枚（python -m celkit draw）: {'、'.join(missing)}")
        # 繰り返しの絵（歩きなど）: 絵の順と、1 枚進むごとに踏んでいる足が動く量（背景をこれに合わせて動かす）
        cycles = {}
        for C in _cycle_specs(P.get("draw") or {}):
            if not all(n in cels for n in C["names"]):
                continue
            if C.get("swing") is not None:  # 腰から上の歩き: 足が映らないので、背景は loop.speed で流す（足に合わせない）
                cycles[C["name"]] = {"poses": C["names"], "step": C["step"], "facing": C["facing"]}
                if C.get("holds"):
                    cycles[C["name"]]["holds"] = C["holds"]
                print(f"  {P['name']}_{C['name']}: 腕の振りの {len(C['names'])} 枚、"
                      + (f"{C['holds']} コマずつ" if C.get("holds") else f"{C['step']} コマずつ"))
                continue
            if C.get("puppet"):  # 部品を動かして描いた歩き: 地面の速さは、描いたときに決まっている（ずらさない）
                pj = art / "src" / "draw" / f"{P['name']}_{C['name']}.json"
                info = read_kept(pj, "python -m celkit puppet <場面> を動かしてください", need=("even",))
                n = len(C["names"])
                cycles[C["name"]] = {"poses": C["names"], "moves": [info["even"]] * n, "even": info["even"],
                                     "offsets": [0.0] * n, "step": C["step"], "facing": C["facing"]}
                print(f"  {P['name']}_{C['name']}: 部品を動かして描いた {n} 枚、{C['step']} コマずつ。"
                      f"地面は 1 枚あたり {info['even']:.2f} px（足はすべらない）")
                continue
            if C.get("move"):   # 自分で決めて描いた歩き: 踏んでいる足が 1 枚ごとに動く量（絵の px）を、測らずに書いてある数にする
                n, even = len(C["names"]), abs(float(C["move"])) * (1 if C["facing"] == "left" else -1)
                cycles[C["name"]] = {"poses": C["names"], "moves": [even] * n, "even": round(even, 2), "offsets": [0.0] * n,
                                     "step": C["step"], "facing": C["facing"]}
                print(f"  {P['name']}_{C['name']}: {n} 枚。背景は、書いてある move のとおり、1 枚あたり {even:.1f} px の一定の速さ")
                continue
            mv = cycle_moves(art, P, C)
            if not mv or not mv["moves"]:
                print(f"  {P['name']}_{C['name']}: 地面を踏んでいる足が見つからず、背景の動きを決められない")
                continue
            # 背景は一定の速さで流す（1 枚あたり、動く量の平均）。描けた絵の足の動きはそろっていないので、
            # 絵を 1 枚ずつ横にずらして、踏んでいる足が 1 枚ごとにちょうど平均だけ動くようにする（offsets、台紙の px）
            moves = mv["moves"]
            fit = mv.get("fit")
            if fit:  # 下絵があるとき: 踏んでいる間のかかとの並びに当てた直線から（draw.py の _stance_fit）
                mean, off = fit["even"], fit["offsets"]
            else:
                mean = sum(moves) / len(moves)
                off = [0.0]
                for m in moves[:-1]:
                    off.append(off[-1] + mean - m)
                c = sum(off) / len(off)
                off = [o - c for o in off]
            # glue: 足の動きのずれのうち、絵をずらして直す割合（1 で足が地面に止まる。体は前後にゆれる。0 で体はゆれず、足がすべる）
            off = [round(o * C["glue"], 1) for o in off]
            cycles[C["name"]] = {"poses": C["names"], "moves": moves, "even": round(mean, 2), "offsets": off,
                                 "step": C["step"], "facing": C["facing"]}
            g = f"（{', '.join(C['names'][i] for i in mv['guessed'])} の次は、足が測れず平均で）" if mv["guessed"] else ""
            print(f"  {P['name']}_{C['name']}: {len(C['names'])} 枚。踏んでいる足が 1 枚ごとに動く量 {moves} px、"
                  f"1 回りで {sum(moves):.0f} px{g}")
            if mv.get("dev"):
                print(f"    下絵とのずれ（踏んでいる足の位置、px）: " + "、".join(
                    f"{n} {d:+.0f}" + (" ⚠" if abs(d) > 0.03 * _base_height(art, P) else "")
                    for n, d in zip(C["names"], mv["dev"]) if d is not None))
            if fit:
                print(f"    踏んでいる間のかかとの並びに当てた直線: 1 枚あたり {fit['even']:.1f} px（1 歩ずつ {fit['steps']}、"
                      f"使えた絵 {len(fit['used'])}/{len(C['names'])} 枚）")
            print(f"    背景は 1 枚あたり {mean:.1f} px の一定の速さ。足をそろえるために絵をずらす量 {off} px"
                  + (f"（⚠ いちばん大きいずれ {max(abs(o) for o in off):.0f} px。体が前後にゆれて見えるかもしれない）"
                     if max(abs(o) for o in off) > 0.03 * _base_height(art, P) else ""))
        if cycles:
            index["poseSets"][P["name"]]["cycles"] = cycles
        pkey = "nb3" if P.get("key") == "nb3" else "green"  # "nb3": Nano Banana 3 の切り抜きを使う（python -m celkit cutout）
        base_im = cut_src(art, P["cels"][P["base"]], pkey, P.get("rgb", "source"))
        if not P.get("faceBox"):  # 顔の部品を使わない人（歩くだけの人など）
            noface = set(cels)
            fx = fy = fw = fh = 0
            tmpl = None
        else:
            fx, fy, fw, fh = P["faceBox"]
            tmpl = _gray(base_im)[fy : fy + fh, fx : fx + fw]
        for pose, src in cels.items():
            im = cut_src(art, src, "alpha" if own_alpha(art / src) else pkey, P.get("rgb", "source"))
            x, y, w, h = bbox(im)
            name = f"{P['name']}_{pose}"
            sizes.setdefault(im.size, []).append(name)
            ic = im.crop((x, y, x + w, y + h))
            gnote = ""
            if P.get("grade"):   # 色の仕上げ（夜の色など）。顔を探すのは、もとの絵（im）のまま
                ic, gnote = graded_cel(art, P, pose, ic)
            ic.save(outdir / f"{name}.png")
            entry = {"file": f"cels/{name}.png", "box": [x, y, w, h]}
            # faceAt: {"turnL2": [0, 0]} … 顔のずれを探さずに決める。顔の向きが変わった原画に、その原画から作った顔の部品
            #   （faces の base をその原画にし、scene.json で poses: ["turnL2"] にした部品）を、元の絵の中の位置のまま重ねるとき。
            #   描かせた原画は顔なしになるが、これを書いたポーズは顔ありにする
            fa = (P.get("faceAt") or {}).get(pose)
            if fa is not None:
                entry["face"] = [int(fa[0]), int(fa[1])]
                note = f"顔のずれは決めた値 ({int(fa[0]):+d},{int(fa[1]):+d})"
            elif pose in noface:
                entry["face"] = None
                note = "顔の部品なし"
            else:
                dx, dy, score = find_face(_gray(im), tmpl, (fx, fy), P.get("search", 260))
                entry["face"] = [dx, dy]
                entry["faceScore"] = round(score, 3)
                note = f"顔のずれ ({dx:+d},{dy:+d}) 一致 {score:.2f}"
            index["cels"][name] = entry
            print(f"  {name}: {w}x{h} @({x},{y})  {note}" + (f"  {gnote}" if gnote else ""))

    # 切り出し（cutouts）: セルの一部（胴体の手前に重なった手など）を、別に動かせる部品にする。
    # 抜いた所は、まわりの色で埋める（部品が少し動いたとき、ふちの下からもとの手がのぞかないように）
    # 部品はどれも、埋める前のセルの絵から切る（隣り合う部品のふちに、先に埋めた所が入らないように）
    clears, before = [], {}
    for C in spec.get("cutouts", []):
        if C["cel"] not in before:
            before[C["cel"]] = np.asarray(Image.open(art / index["cels"][C["cel"]]["file"]).convert("RGBA")).copy()
        entry, soft = cutout(art, outdir, index, C, before[C["cel"]])
        index["parts"][C["name"]] = entry
        how = ("描き足させた絵 " + C["plate"] + " で埋めた") if C.get("plate") else ("埋めた" if C.get("fill", True) else "セルはそのまま")
        print(f"  {C['name']}: {C['cel']} から切り出し {entry['size'][0]}x{entry['size'][1]}（抜いた所は{how}）")
        if C.get("clear"):
            clears.append((C, soft))

    # 顔の部品: 顔だけ描き直させた絵から、口や目の所だけを切り出す
    for F in spec.get("faces", []):
        files, extra = face_parts(art, F)
        bx, by, bw, bh = F["box"]
        index["parts"][F["name"]] = {"files": files, "size": [bw, bh], "anchor": [bx + bw / 2, by + bh / 2], **extra}
        if F.get("blend"):
            index["parts"][F["name"]]["blend"] = F["blend"]
        print(f"  {F['name']}: {len(files)} 枚 {bw}x{bh}")

    # 口をコードで描く
    for M in spec.get("mouths", []):
        files, anchor = mouth_parts(art, M)
        entry = {"files": files, "size": M["box"][2:], "anchor": anchor}
        # ポーズごとの口: 絵を別々に描かせたポーズは肌の色が少しずつ違うので、口のまわりはそのポーズの絵から取る
        P = next((p for p in spec.get("poses", []) if p["name"] == M.get("poses")), None)
        if P:
            entry["byPose"] = {}
            for pose, src in all_cels.get(P["name"], P["cels"]).items():
                cel = index["cels"].get(f"{P['name']}_{pose}", {})
                if pose == P["base"] or not cel.get("face"):
                    continue
                f2, _ = mouth_parts(art, M, src=src, shift=tuple(cel["face"]), tag=f"@{pose}")
                entry["byPose"][f"{P['name']}_{pose}"] = f2
        index["parts"][M["name"]] = entry
        print(f"  {M['name']}: コードで {len(files)} 枚" + (f"（ポーズ別 {len(entry['byPose'])} 組）" if P else ""))

    # 髪の部品のすきまを、すき通る影にする（cutouts の shade。眉の部品ができてから、切った順に）
    fh, fw = spec["frame"][1], spec["frame"][0]
    for C in spec.get("cutouts", []):
        if C.get("shade") and C["name"] in index["parts"]:
            P = index["parts"][C["name"]]
            fp = art / P["files"]["_"]
            piece = np.asarray(Image.open(fp).convert("RGBA"))
            ph, pw = piece.shape[:2]
            out = shade_gaps(art, index, piece, int(round(P["anchor"][0] - pw / 2)), int(round(P["anchor"][1] - ph / 2)),
                             C["shade"], (fh, fw), C["name"])
            Image.fromarray(out, "RGBA").save(fp)

    # 切り出した所に重なる顔の部品の絵を消す（cutouts の clear。部品の前髪が動いても、眉の部品に写った前髪の先が残らないように）
    for C, soft in clears:
        clear_parts(art, index, C["clear"], soft, int(C.get("clearGrow", 2)), C.get("clearFill"))
        print(f"  {C['name']}: {'、'.join(C['clear'])} の絵から、重なる所を消した")

    # 透明な plate で丸ごと消した（部品だけで見せる）セルに、消し残しがないかを見る。残った画素は、部品が動くと
    # 離れた線や点に見える（先生の 14 度で、後ろ髪の細い房の毛先が下の絵に残り、首をかしげると黒い線に見えた）
    seen = set()
    for C in spec.get("cutouts", []):
        if not C.get("plate") or C["cel"] in seen:
            continue
        seen.add(C["cel"])
        if Image.open(art / C["plate"]).convert("RGBA").getextrema()[3][1] > 0:
            continue
        e = index["cels"][C["cel"]]
        left = np.asarray(Image.open(art / e["file"]).convert("RGBA"))[..., 3] > 8
        if left.any():
            lab, n = ndimage.label(left, structure=np.ones((3, 3)))
            bx, by = e["box"][:2]
            big = max(ndimage.find_objects(lab), key=lambda sl: (sl[0].stop - sl[0].start) * (sl[1].stop - sl[1].start))
            print(f"  ⚠ {C['cel']}: 部品を抜いたあとも、下の絵に {int(left.sum())} px（{n} か所）残っています。部品が動くと離れた線や点に見えます"
                  f"（いちばん大きい所は紙の x {bx + big[1].start}〜{bx + big[1].stop - 1}、y {by + big[0].start}〜{by + big[0].stop - 1}。"
                  f"消す型 {C['mask']} が、元の絵の見える所を全部含むようにする）")

    for s in spec.get("sheets", []):
        im = cut(art / s["src"], "green", clean=False)
        pieces = split_parts(im, len(s["parts"]))
        blank = s.get("empty", [])   # 何も出さない差し替え（赤くない頬・汗のない顔など）。絵はいらない
        both = [n for n in blank if n in s["parts"]]
        if both:
            raise SystemExit(f"sheets の {s['name']}: {'・'.join(both)} が parts と empty の両方にあります")
        files = {}
        for name, p in [*zip(s["parts"], pieces), *((n, Image.new("RGBA", pieces[0].size, (0, 0, 0, 0))) for n in blank)]:
            flip = s.get("flip", {}).get(name)
            if flip == "v":
                p = p.transpose(Image.FLIP_TOP_BOTTOM)
            elif flip == "h":
                p = p.transpose(Image.FLIP_LEFT_RIGHT)
            f = f"cels/{s['name']}_{name}.png"
            p.save(art / f)
            files[name] = f
        index["parts"][s["name"]] = {"files": files, "size": [pieces[0].width, pieces[0].height]}
        print(f"  {s['name']}: {len(pieces)} 枚 {pieces[0].width}x{pieces[0].height}" + (f"、何も出さない {'・'.join(blank)}" if blank else ""))

    write_json(art / "cels" / "index.json", index)
    tell_sizes(sizes, spec["frame"])
