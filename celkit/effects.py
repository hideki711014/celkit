"""撮影の効果の部品（`celkit film` と `celkit previz --edit` が使う）

絵の中身は変えない。置く・ずらす・重ねる・画面全体の明るさと色を変える、だけをする。

- 黒コマ・白コマ
- 集中線: 描いた線の絵の中心を、見せたい所（にらむ人の眉間など）に合わせて、かけ合わせる
- 反転（ネガ）
- ずらし: 当たって沈む動きのように、決めたコマだけ、選んだ絵を同じだけ動かす
- 腕の型: 「腕だけ残して、ほかは 1 色」に描かせた絵から、腕の形を取る（体 → 机 → 腕 の順に重ねるため）
- 明滅の数え: 1 秒の中で、画面の明るさが大きく変わる回数
"""
from __future__ import annotations

import json

import numpy as np
from PIL import Image, ImageFilter

from .util import is_num

WHITE, BLACK = ("白", "white"), ("黒", "black")
COVER = {"白": 1.0, "黒": 0.0}      # 絵の代わりに出す、1 色のコマの明るさ
FLASH_STEP = 25.0      # 1 コマで明るさ（0〜255 の平均）がこれ以上変わったら、大きな明暗の切りかえとして数える
FLASH_MAX = 3          # 1 秒に、ここまで


def solid(W: int, H: int, v: float) -> np.ndarray:
    return np.full((H, W, 3), v, np.float32)


# ---------------------------------------------------------------- 集中線

def turn(i: int, a: int, b: int, every: int, n: int) -> int | None:
    """a コマ目から b コマ目の前まで、n 枚を every コマごとに順に替えて出すときの、コマ i の絵の番号（出ていないコマは None）"""
    return (i - a) // every % n if a <= i < b else None


def lines_of(e: dict, cut: str) -> tuple[list[str], int]:
    """fx の集中線の (絵の並び, 何コマごとに替えるか)。書きまちがいは、絵を選ぶ前に知らせる"""
    fs, every = [e["lines"]] if isinstance(e["lines"], str) else e["lines"], e.get("every", 2)
    if not isinstance(fs, list) or not fs or not all(isinstance(f, str) and f for f in fs):
        raise SystemExit(f'{cut}: fx の lines（集中線の絵）は、["src/fx/lines_0.png", "src/fx/lines_1.png"] のように、絵を 1 枚以上書いてください（いまは {json.dumps(fs, ensure_ascii=False)}）')
    if not is_num(every) or every < 1:
        raise SystemExit(f"{cut}: fx の lines の every（何コマごとに絵を替えるか）は、1 以上の数で書いてください（いまは {json.dumps(every, ensure_ascii=False)}）")
    return fs, int(every)


def lines_map(im: Image.Image, center, W: int, H: int, spread: float = 1.35) -> np.ndarray:
    """集中線の絵（白の上の黒い線。線の中心は絵の真ん中）を、center（画面の横・縦 0〜1）に中心が来るように置いた、かけ合わせる値 (H, W, 3)。
    中心をずらしても画面のはしが欠けないよう、spread 倍に広げてから切る。足りないときは、足りるまで広げる"""
    cx, cy = float(center[0]), float(center[1])
    need = max(2 * max(cx, 1 - cx), 2 * max(cy, 1 - cy))
    spread = max(float(spread), need)
    w, h = im.size
    k = max(W * spread / w, H * spread / h)            # 画面の形に合わせて、短い方が足りるまで広げる
    bw, bh = W / k, H / k                              # 絵の上での、画面の大きさ
    x0, y0 = w / 2 - cx * bw, h / 2 - cy * bh
    t = im.convert("RGB").resize((W, H), Image.LANCZOS, box=(max(0.0, x0), max(0.0, y0), min(float(w), x0 + bw), min(float(h), y0 + bh)))
    return np.asarray(t, np.float32) / 255


# ---------------------------------------------------------------- ずらし

def nudge_at(e: dict, start: int, i: int, scale: float = 1.0) -> tuple[float, float]:
    """ずらし e（"dy": [0, 3, 5, 6, ...]、"dx": [...]。1920 幅の px で、start から 1 コマずつ）の、コマ i の量（画面の px）。並べた数のあとは 0"""
    k = i - start
    dx, dy = e.get("dx") or [], e.get("dy") or []
    return (float(dx[k]) * scale if 0 <= k < len(dx) else 0.0, float(dy[k]) * scale if 0 <= k < len(dy) else 0.0)


# ---------------------------------------------------------------- 1 色の地から型を取る

def ground_color(rgb: np.ndarray) -> np.ndarray:
    """絵のふち（上下左右の 1%）でいちばん多い色 = 塗りつぶした地の色"""
    h, w = rgb.shape[:2]
    m = max(2, min(h, w) // 100)
    edge = np.concatenate([rgb[:m].reshape(-1, 3), rgb[-m:].reshape(-1, 3), rgb[:, :m].reshape(-1, 3), rgb[:, -m:].reshape(-1, 3)])
    q = (edge.astype(int) // 16) @ np.array([256, 16, 1])
    v, n = np.unique(q, return_counts=True)
    return np.median(edge[q == v[n.argmax()]], axis=0).astype(np.float32)


def flat_keep(rgb: np.ndarray, color=None, far: float = 110.0, speck: float = 0.0005) -> np.ndarray:
    """1 色の地（緑・マゼンタなど）の上に残った物の所（True）。小さなごみは落とし、物の中の小さな穴は埋める。
    far: 地の色からこれより遠い色を、残った物とみる（0〜255 の色の距離）"""
    from scipy import ndimage as ndi
    f = rgb.astype(np.float32)
    c = ground_color(rgb) if color is None else np.asarray(color, np.float32)
    hard = np.sqrt(((f - c) ** 2).sum(-1)) > far
    lim = speck * hard.size

    def big(m):
        lab, n = ndi.label(m)
        if not n:
            return m
        size = ndi.sum(m, lab, range(1, n + 1))
        return np.isin(lab, 1 + np.where(size > lim)[0])
    keep = big(hard)
    return keep | (~big(~keep) & ~keep)


def part_mask(drawn: Image.Image, ref: Image.Image, reach: int = 32, what: str = "型の絵") -> tuple[Image.Image, tuple[int, int], float]:
    """「腕と手と持つ物だけ（机だけ）残し、ほかは 1 色」に描かせた絵 drawn と、元の絵 ref（人のセルか、背景）から、残した所の型（L、ref の大きさ）を作る。
    描かせた絵は数 px ずれて返ることがあるので、色がいちばん合う所へ動かしてから型にする。型だけを使い、見せるのは元の絵の画素。
    → (型, 動かした量, 合わせたあとの色の差 0〜255)"""
    W, H = ref.size
    if abs(drawn.width / drawn.height / (W / H) - 1) > 0.01:
        raise SystemExit(f"{what} の縦横比（{drawn.width}×{drawn.height}）が、元の絵（{W}×{H}）と違います。\n"
                         "  画像 AI は、頼んだのと違う縦横比で返すことがあります。元の絵と同じ範囲に切ってから使ってください（引きのばすと、ずれます）")
    P = np.asarray(drawn.convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32)
    keep = flat_keep(P)
    if not keep.any():
        raise SystemExit(f"{what} に、残した所がありません（全部が 1 色で塗りつぶされている）")
    bg = Image.new("RGBA", (W, H), (*[int(v) for v in ground_color(P)], 255))
    bg.alpha_composite(ref.convert("RGBA"))
    C = np.asarray(bg.convert("RGB")).astype(np.float32)
    from scipy import ndimage as ndi
    ys, xs = np.nonzero(ndi.binary_erosion(keep, iterations=3))      # ふちを除いた、残した所の点（多すぎたら間引く）で比べる
    if not len(ys):
        ys, xs = np.nonzero(keep)
    k = max(1, len(ys) // 60000)
    ys, xs = ys[::k], xs[::k]
    A = P[ys, xs]

    def diff(dx, dy):
        y, x = ys + dy, xs + dx
        ok = (y >= 0) & (y < H) & (x >= 0) & (x < W)
        return float(np.abs(A[ok] - C[y[ok], x[ok]]).mean()) if ok.any() else 1e9
    q = max(1, reach // 8)                             # 荒く探してから、半分ずつ細かくする
    n, x, y = reach // q, 0, 0
    while True:
        d, _, x, y = min((diff(x + a * q, y + b * q), abs(a) + abs(b), x + a * q, y + b * q) for a in range(-n, n + 1) for b in range(-n, n + 1))
        if q == 1:
            break
        q, n = max(1, q // 2), 2
    mask = Image.fromarray((np.roll(keep, (y, x), (0, 1)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
    return mask, (x, y), d


def part_note(f: str, sh, d: float) -> str:
    return f"  型 {f}: 動かした量 {sh} px、合わせたあとの色の差 {d:.1f}/255" + ("（大きい。元の絵と違う絵かもしれない）" if d > 25 else "")


# ---------------------------------------------------------------- 明滅

def luma(fr: np.ndarray) -> float:
    """コマの明るさの平均（0〜255）"""
    return float((fr.reshape(-1, 3).mean(0) * np.array([0.299, 0.587, 0.114])).sum() * 255)


def flash_report(lum: list[float], fps: int) -> tuple[int, int, int]:
    """→ (大きな明暗の切りかえの数, 1 秒の中でいちばん多い数, その 1 秒の始まりのコマ)"""
    jumps = [k for k in range(1, len(lum)) if abs(lum[k] - lum[k - 1]) >= FLASH_STEP]
    if not jumps:
        return 0, 0, 0
    worst = max((sum(1 for j in jumps if s <= j < s + fps), -s) for s in jumps)
    return len(jumps), worst[0], -worst[1]


def print_flashes(lum: list[float], fps: int) -> None:
    n, worst, at = flash_report(lum, fps)
    if worst > FLASH_MAX:
        print(f"  注意: 大きな明暗の切りかえが、1 秒の中に {worst} 回あります（{at} コマ目 = {at / fps:.2f} 秒から）。"
              f"{FLASH_MAX} 回までにしてください（強い点滅は、見る人の体に障ることがある）")
    elif n:
        print(f"  大きな明暗の切りかえ {n} 回、1 秒の中でいちばん多い所で {worst} 回（{FLASH_MAX} 回まで）")
