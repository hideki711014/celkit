"""書き出した mp4 から等間隔にコマを抜いて、1 枚の一覧画像にする（見直し用）。ffmpeg は使わない（OpenCV で読む）。
film と previz --edit の --frames（動画を書き出さずに、続きのコマを 1 枚に並べる）も、コマの選び方（chosen）と並べ方（lay）をここから使う。"""
from __future__ import annotations

import re
from pathlib import Path

from .util import need_secs

MOST = 48                                  # 1 枚に並べるコマの、いちばん多い数


def chosen(text: str, cuts: list[tuple[str, int]], only=None) -> tuple[list[tuple[int, int, int | None]], str, list[tuple[int, int, int | None]]]:
    """--frames（text）→ (並べるコマ [(cuts の何番目か, カットの中のコマ, 通しのコマ)], ファイルの名前に付ける字, 間引く前の、頼まれたコマの全部)。
    cuts: つなぐ順の [(名前, 長さ)]。長さ 0 は、まだ決まっていないカット（それより後ろは、通しのコマが分からないので None）。
    --only でカットを 1 つ選んだら、番号はそのカットの中のコマ（同じカットを何度も並べる作品では、1 回目）。選ばなければ、つないだ 1 本の通しのコマ"""
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-~〜～]\s*(\d+)\s*)?", str(text))
    if not m or int(m[2] or m[1]) < int(m[1]):
        raise SystemExit(f"--frames は、40-60 のように、はじめのコマと終わりのコマを - でつないで書いてください（1 コマだけなら 40。いまは {text}）")
    a, b, names = int(m[1]), int(m[2] or m[1]), list(dict.fromkeys(only or []))
    if len(names) > 1:
        raise SystemExit("--frames と一緒に書く --only は、カット 1 つにしてください（番号は、そのカットの中のコマになります）。"
                         "カットをまたいで見るなら、--only を書かずに、つないだ 1 本の通しのコマで書きます")
    start, at = [], 0
    for _, n in cuts:
        start.append(at)
        at = at + n if n and at is not None else None
    qs = [next(i for i, (n, _) in enumerate(cuts) if n == names[0])] if names else [i for i, s in enumerate(start) if s is not None]
    every = [(q, i, None if start[q] is None else start[q] + i) for q in qs for i in range(cuts[q][1])]
    what, empty = names[0] if names else "つないだ 1 本", next((n for q in qs for n, k in [cuts[q]] if not k), None)
    if a >= len(every):
        raise SystemExit(f"{empty} の長さが決まっていないので、そのコマを数えられません（frames か、層の sheet を書いてください）" if empty else
                         f"--frames の {text} のコマがありません（{what} は {len(every)} コマ。0〜{len(every) - 1} で書いてください）")
    if b >= len(every):
        print(f"  {what} は {len(every)} コマなので、{len(every) - 1} までを並べます")
        b = len(every) - 1
    step = -(-(b - a + 1) // MOST)
    if step > 1:
        print(f"  {b - a + 1} コマあるので、{step} コマおきに並べます（1 コマずつ見るなら、{MOST} コマまでにしてください）")
    return every[a:b + 1:step], (f"{names[0]}_" if names else "") + (f"{a}-{b}" if b > a else f"{a}"), every[a:b + 1]


def tile(n: int) -> int:
    """n コマ並べるときの、1 コマの幅（px）。少なければ大きく"""
    return 2880 // (2 if n <= 4 else 4 if n <= 12 else 6)


def lay(shots: list[tuple[int, int, int | None]], names: list[str], pics, sounds: list[tuple[int, str]], fps: int, out: Path, span=None) -> Path:
    """chosen で選んだコマ shots を、1 枚に並べる。字（カットとその中のコマ・通しのコマ・秒と、そこで鳴り始める音）は、絵を隠さないように、コマの上の帯に書く。
    names: つなぐ順のカットの名前。pics: shots の順の画面（0〜255）。sounds: [(通しのコマ。分からなければカットの中のコマ, 音の名前)]
    span: chosen の、間引く前のコマの全部。間引いて飛ばしたコマの音は、その前の絵に、鳴るコマの名前を付けて書く（span の外の音は書かない）"""
    from PIL import Image, ImageDraw
    from .previz_edit import _font
    from .util import Steps
    label = [n + (f"#{k}" if (k := names[:i + 1].count(n)) > 1 else "") for i, n in enumerate(names)]
    pos = [i if g is None else g for _, i, g in shots]
    step = pos[1] - pos[0] if len(pos) > 1 else 1
    own = {i if g is None else g: (q, i) for q, i, g in span or shots}                                  # 頼まれたコマ → そのコマのカットと、カットの中のコマ
    rings = [list(dict.fromkeys((f, s) for f, s in sounds if p <= f < p + step and f in own)) for p in pos]
    call = lambda f: f"{label[own[f][0]]}+{own[f][1]}"
    here = [[*dict.fromkeys(s if f == p else f"{call(f)} {s}" for f, s in ss)] for p, ss in zip(pos, rings)]
    w = tile(len(shots))
    cols, fs = min(len(shots), 2880 // w), min(32, w // 24)
    ft, line = _font(fs), round(fs * 1.45)
    bar = line * (2 if any(here) else 1) + 4
    sheet, h, tell = None, 0, Steps("コマを並べる", len(shots))
    for k, ((q, i, g), ss, px) in enumerate(zip(shots, here, pics)):
        tell(k)
        im = Image.fromarray(px)
        if sheet is None:
            h = round(im.height * (w - 4) / im.width)                                                   # 隣のコマとの間に、4 px のすき間
            sheet = Image.new("RGB", (cols * w - 4, -(-len(shots) // cols) * (h + bar)), "black")
        x, y = k % cols * w, k // cols * (h + bar)
        sheet.paste(im.resize((w - 4, h), Image.LANCZOS), (x, y + bar))
        d = ImageDraw.Draw(sheet)
        d.rectangle((x, y, x + w - 5, y + bar - 1), fill=((34, 44, 66), (70, 44, 34))[q % 2])        # カットが替わる所で、帯の色が替わる
        rows = [(f"{label[q]}+{i}" + ("" if g is None else f"   #{g}   {g / fps:.2f} 秒"), "white"), ("♪ " + "・".join(ss) if ss else "", "#ffd977")]
        for j, (s, c) in enumerate(rows):
            while s and d.textlength(s, font=ft) > w - 16:
                s = s[:-2] + "…"
            d.text((x + 6, y + 2 + j * line), s, fill=c, font=ft)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    if any(here):
        at: dict = {}
        for f, s in (r for ss in rings for r in ss):
            at.setdefault(f, []).append(s)
        print("  音: " + "、".join(f"{call(f)} {'・'.join(ss)}" for f, ss in sorted(at.items())))
    (q0, i0, _), (q1, i1, _) = shots[0], shots[-1]
    print(f"  {label[q0]}+{i0}" + (f" 〜 {label[q1]}+{i1}" if len(shots) > 1 else "") + f"（{len(shots)} コマ）→ {out}")
    return out


def run(video: str, count: int = 12, cols: int = 4, width: int = 480, out: str | None = None,
        t0: float | None = None, t1: float | None = None) -> Path:
    """t0・t1（秒）: この間だけを並べる。48 コマまでなら 1 コマずつ全部（速い動きや、絵が替わる所を見るとき）。"""
    import cv2
    from PIL import Image, ImageDraw

    need_secs("--from", t0)
    need_secs("--to", t1)
    v = Path(video)
    outp = Path(out) if out else v.with_name(v.stem + "_contact.jpg")
    cap = cv2.VideoCapture(str(v))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    if n <= 0:
        raise SystemExit(f"{v} のコマを読めませんでした")
    a = 0 if t0 is None else round(t0 * fps)
    b = n if t1 is None else min(n, round(t1 * fps) + 1)
    if a >= b:
        raise SystemExit(f"--from と --to の間にコマがありません（動画は {n / fps:.2f} 秒）")
    part = t0 is not None or t1 is not None
    if part:
        cols, count = 6, min(48, b - a)
        if not out:
            outp = v.with_name(f"{v.stem}_contact_{a}-{b - 1}.jpg")
    shots = []
    for k in range(count):
        f = min(b - 1, a + int((k + 0.5) * (b - a) / count))   # 区間のまん中のコマ
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, img = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        im = im.resize((width, round(im.height * width / im.width)))
        t = f / fps
        label = f"{int(t // 60):02d}:{t % 60:05.2f}" + (f"  #{f}" if part else "")
        d = ImageDraw.Draw(im)
        d.rectangle((4, 4, 12 + 7 * len(label), 22), fill=(0, 0, 0))
        d.text((8, 7), label, fill=(255, 255, 255))
        shots.append(im)
    cap.release()
    if not shots:
        raise SystemExit(f"{v} のコマを読めませんでした")
    w, h = shots[0].size
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), "black")
    for i, im in enumerate(shots):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    outp.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(outp, quality=90)
    print(f"  → {outp}")
    return outp
