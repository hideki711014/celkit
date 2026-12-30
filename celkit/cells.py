"""何枚も並べた紙（緑か透明の地）を、ます目で切り分ける: python -m celkit cells <紙> --grid 3x2 --names hashiru_1 hashiru_2 ...（お金はかからない）

動物・小道具・煙・画面いっぱいの寄りのように、足や頭でそろえられない絵に使う（人の立ち姿は、足や頭でそろえる draw の moves が合う）。
- 絵は、のばさない・動かさない。どの絵も同じ大きさの、緑の地の紙になり、ます目の中の場所がそのまま残る。film の層の file に並べると、描いたとおりの場所の変わり方で動く
- ます目からはみ出した絵（しっぽ・はねる土など）は、切らずに残す。そのぶん、全部の紙のまわりを同じだけ広げる
- はなれた小さな絵（土けむりの粒など）は、重心のあるます目の絵に入れる。となりの絵のはみ出しは入れない
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from . import checks
from .util import Before


def _grid(text: str | None) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*[x×X✕,]\s*(\d+)\s*", str(text or ""))
    if not m or not int(m[1]) or not int(m[2]):
        raise SystemExit("cells には、--grid 3x2 のように、並べた絵の 横の数x縦の数 を書いてください" + (f"（いまは {text}）" if text else ""))
    return int(m[1]), int(m[2])


def split(img: np.ndarray, cols: int, rows: int, use: list[int]) -> tuple[list, tuple[int, int, int, int]]:
    """紙 img（BGR。緑の地）→ (use のます目ごとの絵, ます目のまわりに足した px（左・上・右・下）)。use: 絵のあるます目の番号（左上から右へ、次に下の段）"""
    import cv2
    from .draw import _not_green, _with_edge
    H, W = img.shape[:2]
    seen = _not_green(img) > 0
    if seen.mean() > 0.98:
        raise SystemExit("緑の地が見つかりません。緑（#00FF00）か透明の地に、絵を並べた紙を渡してください")
    m = cv2.morphologyEx(seen.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    k, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    own = np.full(k, -1)                                          # かたまり → ます目の番号
    for i in range(1, k):
        if st[i, cv2.CC_STAT_AREA] >= max(12, m.sum() * 0.00005):
            own[i] = min(int(cen[i][1] * rows / H), rows - 1) * cols + min(int(cen[i][0] * cols / W), cols - 1)
    cell = np.where(lab > 0, own[lab], -1)
    at = lambda n: f"上から {n // cols + 1} 段目の、左から {n % cols + 1} つ目"
    xs, ys = [round(W * c / cols) for c in range(cols + 1)], [round(H * r / rows) for r in range(rows + 1)]
    masks, lone, more = [], [], [0, 0, 0, 0]
    for n in use:
        mm, (r, c) = cell == n, divmod(n, cols)
        if not mm.any():
            here = cell[ys[r]:ys[r + 1], xs[c]:xs[c + 1]]
            lone.append(at(n) + ("（となりの絵とつながっています）" if (here >= 0).mean() > 0.03 else ""))
            continue
        full = _with_edge(mm) & ~((cell >= 0) & ~mm)              # ふちの線は残し、となりの絵は入れない
        yy, xx = np.nonzero(full.any(1))[0], np.nonzero(full.any(0))[0]
        more = [max(a, b) for a, b in zip(more, (xs[c] - xx[0], ys[r] - yy[0], xx[-1] + 1 - xs[c + 1], yy[-1] + 1 - ys[r + 1]))]
        masks.append((full, xs[c], ys[r]))
    if lone:
        raise SystemExit("絵が見つからないます目があります: " + "、".join(lone) + "。--grid の数を確かめ、何も描いていないます目の名前は - にしてください。"
                         "つながっている絵は、間をあけて描き直してもらいます")
    if extra := sorted({int(n) for n in own if n >= 0} - set(use)):
        print(f"  ⚠ 名前のないます目にも、絵があります（{'、'.join(map(at, extra))}）。使うなら、--names に名前を足してください")
    cw, ch = max(b - a for a, b in zip(xs, xs[1:])), max(b - a for a, b in zip(ys, ys[1:]))
    out = []
    for full, x, y in masks:
        yy, xx = np.nonzero(full)
        pic = np.zeros((ch + more[1] + more[3], cw + more[0] + more[2], 3), np.uint8)
        pic[:] = (0, 255, 0)
        pic[yy - y + more[1], xx - x + more[0]] = img[yy, xx]
        out.append(pic)
    return out, tuple(int(v) for v in more)


def run(sheet: Path, grid: str | None = None, names: list[str] | None = None, out: str | None = None) -> list[Path]:
    """out: 置くフォルダ（書かなければ、紙と同じ所）。names: 左上から右へ、次に下の段の順。- は、何も描いていないます目"""
    from PIL import Image
    from .draw import _imread, _not_green
    cols, rows = _grid(grid)
    names = names or [f"{sheet.stem}_{i + 1}" for i in range(cols * rows)]
    if len(names) > cols * rows:
        raise SystemExit(f"--names の名前が {len(names)} 個あります。{cols}×{rows} の紙には {cols * rows} 個までです")
    use = [i for i, n in enumerate(names) if n != "-"]
    checks.file_names([names[i] for i in use], "--names", "絵の名前")
    home = Path(out).resolve() if out else sheet.parent
    if home.is_file() or home.suffix:
        raise SystemExit(f"--out には、絵を置くフォルダを書いてください（いまは {out}）")
    if any((home / f"{names[i]}.png").resolve() == sheet for i in use):
        raise SystemExit(f"切り分けた絵の名前が、紙そのもの（{sheet.name}）と同じです。--names か --out を変えてください")
    pics, more = split(_imread(sheet), cols, rows, use)
    art = next((p for p in home.parents if (p / "art.json").is_file()), None)
    before = Before(art or home, None if art else home / "before", "切り直す前の絵")
    boxes, made = [], []
    for i, pic in zip(use, pics):
        p = home / f"{names[i]}.png"
        before.image(Image.fromarray(pic[..., ::-1]), p)
        yy, xx = np.nonzero(_not_green(pic))
        boxes.append((xx.min(), yy.min(), xx.max() + 1, yy.max() + 1))
        made.append(p)
    h, w = pics[0].shape[:2]
    print(f"[cells] {sheet.name} → {len(made)} 枚（どれも {w}×{h} px" + (f"。はみ出した絵を切らないように、ます目のまわりを 左 {more[0]}・上 {more[1]}・右 {more[2]}・下 {more[3]} px 広げた" if any(more) else "") + f"）→ {home}")
    a = boxes[0]
    for p, b in zip(made, boxes):
        far = "" if b is a else f"、1 枚目から まん中 {((b[0] + b[2]) - (a[0] + a[2])) / 2 / w:+.1%}・下のふち {(b[3] - a[3]) / h:+.1%}・高さ {(b[3] - b[1]) / (a[3] - a[1]):.2f} 倍"
        print(f"  {p.name}: 絵は {b[2] - b[0]}×{b[3] - b[1]} px{far}")
    return made
