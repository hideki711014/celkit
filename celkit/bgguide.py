"""カメラの動きに合わせて、背景をどこまで広く・どれだけ細かく描くかを決める（`celkit bgguide <場面>`。無料）

カメラを決めてから、背景を描く。先に画面ちょうどの背景を描くと、カメラが動いたときに絵のはしが見え、寄ったときにぼける。
scene.json の camera と layers（film の場面なら、カットの zoom）を 1 コマずつたどり、層ごとに
- カメラに映る所の全部（描く範囲）と、頼む縦横比・要る横幅（px）
- はじめの画面（赤）と終わりの画面（青）の場所を描いた図  build/bgguide/<層>_frames.png
- 画像 AI（Nano Banana 3）に渡す文と絵                     art/src/draw/nb3/bgguide_<層>/
を出す。描いた絵を art/src/bg/<層>.png（.jpg も可）に置いて、もう一度動かすと、層に書く overscan と move を出す。

art/art.json の "bgs"（書かなくても、範囲と大きさは出る）:
  "bgs": {
    "say": "A small shopping street in a Japanese town, autumn, 5 p.m., low orange sun from the left.",   場所・時刻・光（英語）
    "style": "src/bg/style.png",                         色と描き方の見本（省ける）
    "margin": 0.03,                                      まわりの余り（画面の幅・高さの何倍か。画面の揺れがあるカットは大きく）
    "layers": {
      "town":  {"say": "A row of low shops ...", "rough": "src/bg/rough_town.png"},   rough: 物の置き場所だけの下絵（省ける。頼む縦横比で）
      "front": {"say": "Tall grass ...", "ground": "magenta"}                         ground: 奥が透ける層の地の色（green か magenta）
    }                                                    ほかに "aspect": "16:9"（頼む縦横比を自分で決める）、"margin"（この層だけの余り）
  }
celkit previz --bg の下絵から描く（描いた）背景は、範囲を決め直さず、下絵の広さで置く数字を出す（この範囲で描き直すなら --redo）。
絵は、描いたときの範囲（art/src/bg/bgguide.json）で置く。あとでカメラを変えて絵のはしが見えるようになったら、知らせる。
回り込み（orbit・tilt）は、1 枚の絵では写せない: celkit previz --bg の rooms を使う。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .scene import Scene, make_time, unset
from .previz_bg import _file_sig, _same_file
from .util import LONG_4K, Before, alpha_of, in_order, is_num, off_by, read_json, write_json

LONG_4K = 4096 ** 2          # 4K の絵の広さ（px）。縦横比が変わっても、およそ同じ広さで返る
GROUND = {"green": "#00FF00", "magenta": "#FF00FF"}
SLIP = 8                     # 足もとのずれを知らせる大きさ（1920 幅の px）


# ---------------------------------------------------------------- カメラをたどる
def _ease(name: str, x: float) -> float:   # player/stage.js の EASE と同じ
    if name == "linear":
        return x
    if name == "in":
        return x ** 3
    if name == "out":
        return 1 - (1 - x) ** 3
    if name == "step":
        return 0.0
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def _sample(keys: list, t: float, dflt: float) -> float:
    if not keys:
        return dflt
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0, _), (t1, v1, e) in zip(keys, keys[1:]):
        if t < t1:
            return v0 + (v1 - v0) * _ease(e or "inOut", (t - t0) / max(1e-6, t1 - t0))
    return keys[-1][1]


def _to_keys(a, where: str, T) -> list:
    """キーの並び [[時刻, 値, ease], ...] か、数 1 つ（player/stage.js の toKeys と同じ決まり・同じ文）"""
    if a is None or is_num(a):
        return [] if a is None else [[0.0, a, None]]
    if not isinstance(a, list) or not all(isinstance(k, list) and len(k) > 1 and is_num(k[1]) for k in a):
        raise SystemExit(f"{where} は、[[時刻, 値], ...] の並びか、数 1 つで書いてください（いまは {json.dumps(a, ensure_ascii=False)}）")
    return sorted(([T(k[0]), k[1], k[2] if len(k) > 2 else None] for k in a), key=lambda k: k[0])


def _nums(where: str, o, need: tuple, may: tuple) -> None:
    """数で書く所の点検（player/stage.js の nums と同じ決まり・同じ文）。null は、書いていないのと同じ"""
    if not isinstance(o, dict):
        raise SystemExit(f"{where}は、{{ }} で書いてください")
    for k in (*need, *may):
        v = o.get(k)
        if k in need if v is None else not is_num(v):
            raise SystemExit(f"{where}: {k} は、数で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")


def _bumps(B: dict | None, T, ts: list[float], who: str = "") -> list[float]:
    """anim の bumps（ガタン・ゴトンの短い揺れ）の、コマごとのずれ（player/stage.js の rng・animValue と同じ式）"""
    if B is None or B is False:
        return [0.0] * len(ts)
    _nums(f"anim の bumps（{who}）", B, ("amp",), ("every", "pair", "decay", "offset", "seed", "gain"))
    if B.get("every") is not None and not B["every"] > 0:
        raise SystemExit(f"anim の bumps（{who}）: every（何秒おきか）は、0 より大きい数で書いてください（いまは {B['every']}）")
    every, amp = math.inf if B.get("every") is None else B["every"], B["amp"]       # every がなければ 1 回だけ
    s, at = int(B.get("seed") or 11), []
    t, end = T(B.get("from", 0)) + (B.get("offset") or 0.3), T(B.get("to", "end"))
    while t < end:
        at += [t, t + B["pair"]] if B.get("pair") else [t]
        s = (s * 1664525 + 1013904223) % 2 ** 32
        t += every * (0.9 + s / 2 ** 32 * 0.2)
    decay = B.get("decay") or 0.1
    return [sum(amp * min(1.0, (t - b) / 0.025) * math.exp(-(t - b) / decay) for b in at if 0 <= t - b < decay * 5) for t in ts]


def _length(sc: Scene) -> tuple[float, list]:
    """場面の長さ（秒）と、台詞の時刻"""
    if sc.lines:
        b = sc.made_lines()
        if not b:
            raise SystemExit("台詞の時刻がまだ決まっていません。先に python -m celkit voice を動かしてください（カメラの時刻を台詞から決めるため）")
        return float(b["duration"]), b["lines"]
    return float(sc.data.get("tail", 2.0)), []


def _camera(sc: Scene) -> tuple:
    """(時刻の読み方, カメラのキー, コマごとの時刻)"""
    D = sc.data
    dur, lines = _length(sc)
    T = make_time(lines, dur, D.get("times"))
    cam = {p: sorted(([T(c["t"]), float(c[p]), c.get("ease")] for c in D.get("camera") or [] if c.get(p) is not None), key=lambda k: k[0])
           for p in ("x", "y", "zoom", "orbit", "tilt", "roll")}
    return T, cam, [i / sc.fps for i in range(max(1, round(dur * sc.fps)))]


def scene_windows(sc: Scene) -> tuple[list[dict], list[str]]:
    """層ごとに、1 コマずつの「カメラに映る枠」を、その層の px（画面の真ん中が 0、カメラを動かさなければ画面と同じ大きさ）で出す。"""
    D = sc.data
    W, H = D.get("size", [1920, 1080])
    F = float(D.get("focusDepth") or 8)
    T, cam, ts = _camera(sc)
    n = len(ts)
    anim: dict = {}
    for A in D.get("anim") or []:
        for i in A.get("layers") or [A.get("layer")]:
            anim.setdefault(i, {})[A["prop"]] = A
    notes, out = [], []
    if any(abs(v) > 0.5 for p in ("orbit", "tilt") for _, v, _ in cam[p]):
        notes.append("カメラが回り込む（orbit・tilt）所は、数えていません。人や部屋のまわりを回るカメラは、1 枚の絵では写せません: "
                     "celkit previz --bg の rooms（docs/making.ja.md の「回り込み」）")
    for L in D.get("layers") or []:
        why = ("繰り返して流す層（loop）" if L.get("loop") else "絵を差し替える層（poses）" if L.get("poses") else
               "網で曲げる層（rig）" if L.get("rig") else None if L.get("type") == "lights" else f"{L['type']} の層" if L.get("type") else None if L.get("cel") else "絵のない層")
        if why:
            notes.append(f"{L.get('id')}: {why}なので、数えていません")
            continue
        d = float(L["depth"])
        A = anim.get(L["id"], {})
        if set(A) & {"scale", "rot", "swing"}:
            notes.append(f"{L['id']}: anim の scale・rot・swing は数えていません（まわりの余りを大きめに）")
        ks = {p: _to_keys(A.get(p, {}).get("keys"), f"anim（{L['id']} の {p}）の keys", T) for p in ("x", "y")}
        for p in ("x", "y"):
            for w in _list(A.get(p, {}).get("wave")):
                _nums(f"anim の wave（{L['id']} の {p}）", w, ("amp", "period"), ("phase", "fade"))
                if not w["period"]:
                    raise SystemExit(f"anim の wave（{L['id']} の {p}）: period（1 回揺れる秒）は、0 でない数で書いてください")
        amp = {p: sum(abs(w["amp"]) for w in _list(A.get(p, {}).get("wave"))) for p in ("x", "y")}
        bump = {p: _bumps(A.get(p, {}).get("bumps"), T, ts, f"{L['id']} の {p}") for p in ("x", "y")}
        win, gone = [], []                                       # gone: 層がカメラの後ろにあるコマ（寄って通りぬける・引いて前に出てくる）
        for i, t in enumerate(ts):
            z = _sample(cam["zoom"], t, 1.0)
            k = (d - F + F / z) / d                              # 映る枠の大きさ（層の px で、画面の何倍か）
            if k <= 0.02:
                gone.append(i)
                continue
            r = math.radians(_sample(cam["roll"], t, 0.0))
            hw, hh = W / 2 * k, H / 2 * k
            hw, hh = hw * abs(math.cos(r)) + hh * abs(math.sin(r)), hh * abs(math.cos(r)) + hw * abs(math.sin(r))
            cx = _sample(cam["x"], t, 0.0) * F / d - _sample(ks["x"], t, 0.0) - bump["x"][i]
            cy = _sample(cam["y"], t, 0.0) * F / d - _sample(ks["y"], t, 0.0) - bump["y"][i]
            win.append((cx - hw - amp["x"], cy - hh - amp["y"], cx + hw + amp["x"], cy + hh + amp["y"], 1 / k))
        through = None
        if gone:
            on = set(gone)
            runs = [(i, next(j for j in range(i, n) if j + 1 not in on)) for i in gone if i - 1 not in on]
            through = (f"{'・'.join(f'{ts[a]:.2f}〜{(b + 1) / sc.fps:.2f} 秒' for a, b in runs)}は、この層がカメラの後ろになり、映りません（depth {d:g}）" if win else
                       f"場面のあいだずっと、この層はカメラの後ろにあって映りません（depth {d:g}）")
        out.append({"id": L["id"], "win": win, "layer": L, "size": (W, H), "fps": sc.fps, "through": through})
    return out, notes


def _whole_picture(p: Path) -> bool:
    """四方のふちまで描いてある、1 枚の景色か（透明な所や、緑の地がない）"""
    from .greenkey import key_green
    with Image.open(p) as im:
        w, h = im.size
        e = np.concatenate([np.asarray(im.crop(b).convert("RGBA")).reshape(-1, 4) for b in ((0, 0, 1, h), (w - 1, 0, w, h), (0, 0, w, 1), (0, h - 1, w, h))])
    return bool((e[:, 3] > 250).all() and key_green(e[None, :, :3])[1].min() > 0.5)


def _steps(xs: list[float]) -> list[float]:
    """横の場所の並び xs → 1 コマごとに流れた量。1 周の終わりで頭へ戻る所のように、1 コマだけ逆へとぶ継ぎ目は、流れたのではないので 0 にする"""
    d = [b - a for a, b in zip(xs, xs[1:])]
    way = 1 if sum(v > 0 for v in d) >= sum(v < 0 for v in d) else -1
    back = [False, *(v * way < 0 for v in d), False]
    return [0.0 if back[i + 1] and not back[i] and not back[i + 2] else abs(v) for i, v in enumerate(d)]


def _still_people(n: str, C: dict, bg: dict, at: list, W: int, num: int, keys, cut) -> list[str]:
    """背景が流れている間、動いていない層と、その間に背景が流れる px。画面に出ている間だけを見る（cut: film の Cut。長さが決まっていなければ None）"""
    from .film import NONE
    from .effects import COVER
    out, went = [], _steps([v[0] * W for v in at])
    for L in C.get("layers") or []:
        if L is bg or "book" in L or L.get("on") or float(L.get("width", 1)) >= 1 and L.get("path"):      # 親につないだ部品は、親の動きで見る
            continue
        on = [x not in (*NONE, *COVER) for x in cut.shown(L["name"])] if cut else [True] * num
        me = [keys(L["path"], i, base=(None, None, 1.0, 0.0))[0] for i in range(num)] if L.get("path") else [0.0] * num
        best, cur = (0.0, 0, 0), None
        for i in range(1, num):
            d = went[i - 1]
            if on[i] and on[i - 1] and abs(at[i][0] - at[i - 1][0]) * W > 0.05 and abs(me[i] - me[i - 1]) * W < 0.05:
                cur = (cur[0] + d, cur[1], i) if cur else (d, i - 1, i)
                best = max(best, cur)
            else:
                cur = None
        if best[0] >= SLIP * W / 1920:
            out.append(f"足もと: {n} の {best[1]}〜{best[2]} コマ目は、{bg['name']} が {best[0]:.0f} px 流れる間、{L['name']} は動いていません。立ち止まっている人なら、足がすべって見えます"
                       "（その場で足を動かす歩き・走りの絵なら、このままで合っています）")
    return out


def feet(sc: Scene, art: Path, cfg: dict, recs: list[dict]) -> list[str]:
    """人物の層と、そのすぐ奥の「ふちまで描いた背景」が、カメラの動きで何 px ずれるか。奥行きのちがう層はずれるのが正しいので、数字だけを出す。
    カメラがとぶ所（ease が step のキー）は、別のカットなので、分けて数える。足もとが画面の外にある間は見ない。
    絵がまだない層は、カメラと depth だけで見積もる（足もとは、画面の真ん中・上から 9 割とみる）。描く前なら、depth を直すだけで済む"""
    D = sc.data
    W, H = D.get("size", [1920, 1080])
    F = float(D.get("focusDepth") or 8)
    T, cam, ts = _camera(sc)
    if any(abs(v) > 0.5 for p in ("orbit", "tilt") for _, v, _ in cam[p]) or not any(len(cam[p]) > 1 for p in ("x", "y", "zoom")):
        return []
    idx_p = art / "cels" / "index.json"
    idx = read_json(idx_p) if idx_p.is_file() else {}
    back, full = [], {}
    said = (cfg.get("bgs") or {}).get("layers") or {}
    for r in recs:
        L = r["layer"]
        got = now_lights(r, art, cfg, D.get("frameFit")) if L.get("type") else now(r, art, cfg, D.get("frameFit"))
        full[L["id"]] = bool(L.get("type")) or bool(got and got[1] is not None and got[0].is_file() and _whole_picture(got[0]))
        ahead = got is None and not (said.get(L["id"]) or {}).get("ground")          # まだ描いていない層。抜く地の色（ground）を決めた層のほかは、背景かもしれない
        full[L["id"]] |= ahead and L["id"] in said
        back += [(L, full[L["id"]])] if full[L["id"]] or ahead else []
    out, early, jumps = [], [], sorted({t for p in cam.values() for t, _, how in p if how == "step"})
    for L in D.get("layers") or []:
        who, first = L.get("cel"), next((k[1] for k in _list(L.get("pose")) if isinstance(k, list) and len(k) > 1), None)
        if L.get("poses"):                                     # ポーズの層は、はじめのポーズ
            ps = L["poses"] if isinstance(L["poses"], dict) else ((idx.get("poseSets") or {}).get(L["poses"]) or {}).get("poses") or {}
            who = ps.get(first) if isinstance(first, str) else next(iter(ps.values()), None)
        cel = (idx.get("cels") or {}).get(who) if isinstance(who, str) else None
        box, guess = (cel or {}).get("box"), cel is None and bool(L.get("cel") or L.get("poses"))
        if L.get("type") or L.get("loop") or full.get(L.get("id")) or not (box or guess) or any(A.get("prop") == "x" and L.get("id") in (A.get("layers") or [A.get("layer")]) for A in D.get("anim") or []):
            continue
        d = float(L["depth"])
        if guess and not F / 2 <= d <= F * 2:                  # 人が立つ近さの層だけ（遠くの山や雲、レンズのすぐ前の物は見ない）
            continue
        x, y, w, h = (-0.1 * W, -0.2 * H, 0.2 * W, 0.6 * H) if guess else _rect(L, cfg, W, H, D.get("frameFit"), box)
        foot = (x + w / 2, y + h)                              # 画面の真ん中を 0 とした、足もと
        if not (any(L.get(k) for k in ("poses", "parts", "rig")) or w < 0.45 * W and h > 1.2 * w):       # 人の形でない切り抜き（山・家並みなど）は見ない
            continue
        near = min((b for b in back if b[0] is not L and d <= float(b[0]["depth"]) <= d * 1.4), key=lambda b: (not b[1], float(b[0]["depth"])), default=(None,))[0]
        if near is None or not (abs(foot[0]) < W / 2 and foot[1] < H / 2 * 0.98 and h > 0.15 * H):       # 足もとが画面の外（胸から上の絵）や、小さな物は見ない
            continue
        e = float(near["depth"])
        gaps: dict = {}
        for t in ts:
            z = _sample(cam["zoom"], t, 1.0)
            k = [(q - F + F / z) / q for q in (d, e)]
            if min(k) > 0.02:
                at = [[(foot[i] - _sample(cam[p], t, 0.0) * F / q) / m for i, p in enumerate("xy")] for q, m in zip((d, e), k)]
                if abs(at[0][0]) < W / 2 and abs(at[0][1]) < H / 2:
                    gaps.setdefault(sum(t >= j - 1e-6 for j in jumps), []).append([a - b for a, b in zip(*at)])
        px = max((float(np.hypot(*np.ptp(np.array(g), axis=0))) for g in gaps.values()), default=0.0)
        if px >= SLIP * W / 1920 and guess:
            early.append(f"{L['id']}（depth {d:g}）と {near['id']}（depth {e:g}）は約 {px:.0f} px")
        elif px >= SLIP * W / 1920:
            out.append(f"足もと: {L['id']}（depth {d:g}）と {near['id']}（depth {e:g}）は、カメラの動きで約 {px:.0f} px ずれます。{L['id']} が {near['id']} の地面に立っているなら、"
                       f"depth を {e:g}（手前に重ねるなら {e * 0.995:.4g}）にそろえてください。離れて手前にある物なら、このままで合っています")
    if early:
        out.append(f"足もとの見積もり（celkit art の前なので、カメラと depth だけで）: カメラの動きで、{'、'.join(early)} ずれます。\n"
                   "    奥の層の地面に人や物を立たせる組があれば、絵を描く前に、depth を奥の層とそろえてください（手前に重ねるなら、ほんの少し小さく）。離れて手前にある物なら、このままで合っています")
    return out


def _names(files: list[str]) -> dict:
    """背景の絵 → 呼び名（図と渡す文の名前になる）。ふだんはファイル名。別のフォルダに同じ名前の絵があれば、フォルダの名前まで入れて分ける。
    それでも重なれば（a.1/x.png と a_1/x.png など）、場所から決まる印を付ける。大文字と小文字だけの違いは、同じ名前とみる（Windows・Mac のファイル名）"""
    word = lambda s: re.sub(r"[^\w-]+", "_", s).strip("_")
    out = {f: Path(f).stem for f in files}
    base = lambda f: word(Path(f).with_suffix("").as_posix())
    for longer in (base, word, lambda f: f"{base(f)}_{hashlib.md5(f.encode()).hexdigest()[:6]}"):
        n = [v.casefold() for v in out.values()]
        out.update({f: longer(f) for f in files if n.count(out[f].casefold()) > 1})
    return out


def film_windows(scene: Path, cfg: dict) -> tuple[list[dict], list[str]]:
    """film のカットの背景と、層で流す広い背景（path）: 寄り引き（zoom）と動きから、映る枠を出す。同じ絵を使うカットはまとめる。"""
    from .effects import COVER
    from .film import Cut, Pictures, _keys, angle_at, cut_frames, load_cfg
    F = load_cfg(scene)
    W, H = F.get("size", [1920, 1080])
    pics, by, notes = Pictures(Path(scene)), {}, []
    said, hidden = (cfg.get("bgs") or {}).get("layers") or {}, set()          # hidden: 流す背景が画面をずっとおおっていて、下の bg が見えないカット
    for n, C in F["cuts"].items():
        cut = Cut(pics, n, C, W, H, int(F.get("fps", 24))) if cut_frames(C) else None       # どの層がどのコマに出るかは、撮る所と同じ物で見る
        flows = {}                                     # 横に流す広い層の、いちばん速い所の px/コマ
        for L in C.get("layers") or []:
            if "book" in L or L.get("sheet") or not L.get("path") or not L.get("file") or "{" in L["file"]:
                continue
            if L.get("on"):                                # 親につないだ部品。場所と幅は、画面でなく親の絵の中で数えてある
                if L.get("solid"):
                    notes.append(f"{n} の {L['name']}: ほかの層につないだ（on）背景は、描く範囲に数えられません。絵のはしが画面に入らないかは、film --only {n} --frames 0-47 などで見てください")
                continue
            f, w = Path(L["file"]).as_posix(), float(L.get("width", 1.0))
            num = cut_frames(C) or max([48] + [int(k[0]) + 1 for k in L["path"]])
            at = [(v + [w, a0][len(v) - 2:])[:4] for i in range(num) for a0 in [angle_at(L, i)] for v in [_keys(L["path"], i, base=(None, None, w, a0))]]     # [横, 縦, 幅, 角度]
            if max(v[2] for v in at) < 1:
                continue
            grow = any(v[2] <= 0 for v in at)       # 幅 0 から広がる（0 へ縮む）絵: 画面より小さい間は、はしが見えるのが狙いなので、描く範囲に数えない
            count = [i for i, v in enumerate(at) if not grow or v[2] >= 1]
            w0 = at[count[0]][2]
            p = Path(scene) / "art" / f
            if max(v[0] for v in at) - min(v[0] for v in at) > 0.1:       # 地を抜いた層（手前の道・草など）も、流れていれば数える
                flows[L["name"]] = max(_steps([v[0] * W for v in at]), default=0.0)
            if not L.get("solid") and (not _whole_picture(p) if p.is_file() else Path(f).stem not in said):
                if not p.is_file():
                    notes.append(f"{n} の {L['name']}: 絵がまだないので、背景かどうかが分かりません。横に流す背景なら、層に \"solid\": true を書いてください")
                continue
            if L.get("pivot"):
                notes.append(f"{n} の {L['name']}: 支点（pivot）で回す広い層は、描く範囲に数えられません。絵のはしが画面に入らないかは、film --only {n} --frames 0-47 などで見てください")
                continue
            rec = by.setdefault(f, {"file": f, "win": [], "size": (W, H), "fps": int(F.get("fps", 24)), "cuts": [], "uses": []})
            rec["cuts"] += [] if n in rec["cuts"] else [n]
            rec["uses"].append((w0, (0.5, 0.5), len(rec["win"]), len(count)))
            zx, zy = C.get("zoom_at", [0.5, 0.5])
            for i in count:     # 層の絵の真ん中を 0 とした、映る枠。回した絵では、画面の四すみを絵の側へ戻した範囲
                ax, ay, wi, ang = at[i]
                z, k = _keys(C["zoom"], i, ease=True)[0] if C.get("zoom") else 1.0, wi / w0
                cx, cy = (zx + (0.5 - zx) / z - ax) * W, (zy + (0.5 - zy) / z - ay) * H
                c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
                cx, cy, hw, hh = cx * c + cy * s, cy * c - cx * s, (W * abs(c) + H * abs(s)) / 2 / z, (H * abs(c) + W * abs(s)) / 2 / z
                rec["win"].append(((cx - hw) / k, (cy - hh) / k, (cx + hw) / k, (cy + hh) / k, z * k))
            clear = False
            if p.is_file():
                try:                                      # 奥が見える所があるかは、撮る所が重ねるのと同じ絵で見る（透明度・決めた透明な色・抜いた緑）
                    seen = pics.cel(f, bool(L.get("solid")))
                    clear = seen.getchannel("A").getextrema()[0] <= 250
                except SystemExit:                        # 抜く緑のない 1 枚の景色（下で、solid を書いてもらう）
                    seen = pics.rgb(f)
                tall = seen.height / seen.width
                always = cut is None or all(x == "" or x in COVER for x in cut.shown(L["name"]))        # 反転で消える所があれば、そこは奥が見える
                if always and not clear and not grow and not _over([-w0 * W / 2, -w0 * W * tall / 2, w0 * W, w0 * W * tall], rec["win"][-len(count):]):
                    hidden.add(n)
            rec.setdefault("layers", []).append((n, L["name"], not clear or bool(L.get("solid"))))      # 3 つ目: solid と書いてもらうか（緑の窓を抜いて奥を見せる絵には、書かない）
            if grow:
                notes.append(f"{n} の {L['name']}: 幅 0 から広がる（0 へ縮む）層です。画面より小さい間は、絵のはしが見えるのが狙いとみて、描く範囲に数えていません")
            if max(v[0] for v in at) - min(v[0] for v in at) > 0.1:
                notes.append(f"{n} の {L['name']}: 横に流す背景は、真横から見た景色で描いてください。奥へ続く道や線路の絵を横に流すと、人の足もとと合いません")
            notes += _still_people(n, C, L, at, W, num, _keys, cut)
        if len(flows) > 1 and max(flows.values()) > 1.1 * min(flows.values()):
            fast = max(flows, key=flows.get)
            notes.append(f"{n}: 横に流す背景が {len(flows)} 層あり、速さが違います（{'・'.join(f'{k} 1 コマ {v:.0f} px' for k, v in flows.items())}）。人が立つ地面は、"
                         f"奥まで続いて見える所も全部、足もとの速さの 1 層（いちばん速い {fast} など）に描いてください。ほかの層にも地面を描くと、地面のさかいがすべって見えます")
    for n, C in F["cuts"].items():
        b = C.get("bg")
        f, w = (b.get("file"), float(b.get("width", 1.0))) if isinstance(b, dict) else (b, 1.0)
        if n in hidden:
            continue
        if not f or "{" in f:
            if f:
                notes.append(f"{n}: 背景が 1 コマずつ替わるので、数えていません")
            continue
        f = Path(f).as_posix()
        zx, zy = C.get("zoom_at", [0.5, 0.5])
        num = cut_frames(C) or max([48] + [int(k[0]) + 1 for k in C.get("zoom") or []])
        rec = by.setdefault(f, {"file": f, "win": [], "size": (W, H), "fps": int(F.get("fps", 24)), "cuts": [], "uses": []})
        rec["cuts"] += [] if n in rec["cuts"] else [n]
        rec["uses"].append((w, b.get("at", (0.5, 0.5)) if isinstance(b, dict) else (0.5, 0.5), len(rec["win"]), num))
        for i in range(num):
            z = _keys(C["zoom"], i, ease=True)[0] if C.get("zoom") else 1.0
            cx, cy = (zx + (0.5 - zx) / z - 0.5) * W, (zy + (0.5 - zy) / z - 0.5) * H
            rec["win"].append((cx - W / 2 / z, cy - H / 2 / z, cx + W / 2 / z, cy + H / 2 / z, z))
    names = _names(list(by))
    if any(names[f] != Path(f).stem for f in by):
        notes.append("同じ名前の背景があるので、分けて呼びます: " + "・".join(f"{names[f]}（{f}）" for f in by if names[f] != Path(f).stem)
                     + "。bgs.layers と --only・--redo にも、この名前で書いてください")
    return [{"id": names[f], **r} for f, r in by.items()], notes


def _list(v):
    return [] if unset(v) else v if isinstance(v, list) else [v]


# ---------------------------------------------------------------- 描く範囲
def plan(rec: dict, margin: float, centered: bool = False, aspect: str | None = None) -> dict:
    """映る枠の全部に余りを足し、頼める縦横比（aspect があればそれ）のうち、いちばん少なく広げればよいものに合わせる。"""
    from .nb3 import ASPECTS
    W, H = rec["size"]
    win = rec["win"]
    x0, y0 = min(w[0] for w in win) - margin * W, min(w[1] for w in win) - margin * H
    x1, y1 = max(w[2] for w in win) + margin * W, max(w[3] for w in win) + margin * H
    if centered:                                     # film の背景は、画面の真ん中に置く
        x1 = max(x1, -x0)
        y1 = max(y1, -y0)
        x0, y0 = -x1, -y1
    w, h = x1 - x0, y1 - y0
    best = None
    for a in [aspect] if aspect else ASPECTS:
        p, q = map(int, a.split(":"))
        ww, hh = max(w, h * p / q), max(h, w * q / p)
        if best is None or ww * hh < best[0] - 1e-6:
            best = (ww * hh, a, ww, hh)
    _, asp, ww, hh = best
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    near = max(v[4] for v in win)                    # いちばん寄った所で、層の 1 px が画面の何 px になるか
    p, q = map(int, asp.split(":"))
    return {"rect": [round(cx - ww / 2, 1), round(cy - hh / 2, 1), round(ww, 1), round(hh, 1)], "aspect": asp,
            "need": round(ww * near), "near": round(near, 3), "long4k": round(math.sqrt(LONG_4K * p / q)),
            "wide": round((x1 - x0) / W, 2), "tall": round((y1 - y0) / H, 2)}


def _size(P: dict) -> str:
    """描かせる大きさ: 2K（4K の半分の横幅）で足りるなら 2K"""
    return "2K" if P["need"] <= P["long4k"] / 2 * 0.95 else "4K"


def _pct(rect, win) -> str:
    x, y, w, h = rect
    a = [max(0, min(100, round(100 * v))) for v in ((win[0] - x) / w, (win[2] - x) / w, (win[1] - y) / h, (win[3] - y) / h)]
    return f"{a[0]}% to {a[1]}% of the width and from {a[2]}% to {a[3]}% of the height"


def moves(rec: dict) -> bool:
    a = rec["win"][0]
    W = rec["size"][0]
    return any(max(abs(p - q) for p, q in zip(a[:4], b[:4])) > 0.02 * W for b in rec["win"])


def prompt(rec: dict, P: dict, B: dict, S: dict, imgs: list[str]) -> str:
    """Nano Banana 3 に渡す文（英語）"""
    s = "Paint ONE finished background painting for a hand-drawn Japanese TV anime (cel animation). "
    for n, kind in enumerate(imgs, 1):
        if kind == "rough":
            s += (f"Image {n} is a rough layout sketch of exactly this painting. Keep every object at the same position, size and perspective "
                  "as in the sketch, and repaint it as the finished background. ")
        else:
            s += (f"Image {n} shows the look to follow: the colors, the light and the hand-painted background style. Use only its look; "
                  "do not copy its composition or its objects. ")
    if B.get("say"):
        s += B["say"].strip() + " "
    if S.get("say"):
        s += S["say"].strip() + " "
    a, b = rec["win"][0], rec["win"][-1]
    if moves(rec):
        s += (f"CAMERA: the film camera moves over this single painting, so the painting is larger than what is seen at any one moment. The shot starts on the "
              f"part from {_pct(P['rect'], a)}, and ends on the part from {_pct(P['rect'], b)}. Compose both views well, and make everything between them one "
              "continuous place: the same horizon height, the same scale, the same light, no seams and no repeated objects. ")
        if P["near"] > 1.25:
            s += "The closest view is a small part of the painting, so paint that part with extra fine detail. "
    s += "Paint every part of the picture up to all four edges with the same care. "
    if S.get("ground"):
        s += (f"This is one transparent layer of the shot. Paint ONLY the things described above. Everything else is one flat solid color {GROUND[S['ground']]} "
              "with no shadows, no gradient and no texture on it, and that color appears nowhere in the painted things. ")
    return s + ("No people, no animals, no moving vehicles: they are drawn on other layers. "
                "Do not draw any frame, border, arrow, line or mark that shows the camera. No text, no letters, no logos.")


def _font(px: int):
    for f in ("YuGothB.ttc", "meiryob.ttc", "ヒラギノ角ゴシック W6.ttc", "NotoSansCJK-Bold.ttc"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_frames(rec: dict, P: dict, under: Path | None, out: Path) -> None:
    """描く範囲の図: 赤 = はじめの画面、青 = 終わりの画面、灰 = 0.5 秒ごと。描いた絵か下絵があれば、その上に重ねる。"""
    x, y, w, h = P["rect"]
    k = 1600 / max(w, h)
    size = (max(1, round(w * k)), max(1, round(h * k)))
    im = Image.open(under).convert("RGB").resize(size, Image.LANCZOS) if under else Image.new("RGB", size, "#f3efe6")
    g = ImageDraw.Draw(im)
    box = lambda v: [(v[0] - x) * k, (v[1] - y) * k, (v[2] - x) * k - 1, (v[3] - y) * k - 1]
    for v in rec["win"][:: max(1, rec["fps"] // 2)]:
        g.rectangle(box(v), outline="#9a9488", width=2)
    ft = _font(26)
    for v, c, name, dy in ((rec["win"][-1], "#2456c4", "終わり", 44), (rec["win"][0], "#d2331f", "はじめ", 10)):
        b = box(v)
        g.rectangle(b, outline=c, width=6)
        g.text((b[0] + 14, b[1] + dy), name, fill=c, font=ft, stroke_width=3, stroke_fill="white")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)


def _old_size(was: dict, P: dict, W: int, H: int) -> list | None:
    """size のない控え（前の版）の、描いたときの画面の大きさ。カメラが同じなら、範囲の比が、そのまま画面の大きさの比になる（1/2・2/3・1・3/2・2 倍など）"""
    f = was["rect"][2] / P["rect"][2]
    q = Fraction(f).limit_denominator(4)
    same = was.get("near") == P["near"] and abs(f - q) < 5e-4 and all(abs(a - b * f) < 0.5 for a, b in zip(was["rect"], P["rect"]))
    w, h = W * q, H * q
    return [int(w), int(h)] if same and w.denominator == h.denominator == 1 else None


def _over(rect, win) -> dict:
    """映る枠が、絵の外へ何 px 出るか（左右上下）"""
    x, y, w, h = rect
    o = {"左": x - min(v[0] for v in win), "右": max(v[2] for v in win) - x - w,
         "上": y - min(v[1] for v in win), "下": max(v[3] for v in win) - y - h}
    return {k: v for k, v in o.items() if v > 0.5}


def now(rec: dict, art: Path, cfg: dict, frame_fit: str | None) -> tuple[Path, dict | None] | None:
    """いま層に使っている絵で足りるか → (絵, はしの見える側と px)。絵のふちまで描いてある側だけを見る（透明な地・抜く色の地の側は見ない）。
    絵はあるが、つないで流す絵や、元の絵が手元にない（art/cels だけがある）ときは (絵, None)。絵がまだなければ None"""
    L = rec["layer"]
    c = next((c for k in ("copies", "cels") for c in cfg.get(k) or [] if c.get("name") == L.get("cel")), None)
    p = art / c["src"] if c and c.get("src") else None
    if p is None or not p.exists():
        idx = art / "cels" / "index.json"
        e = (read_json(idx).get("cels") or {}).get(L.get("cel")) if idx.is_file() else None
        return (art / e["file"], None) if e and e.get("file") and (art / e["file"]).exists() else None
    if c.get("mirror") or c.get("seamless"):
        return p, None
    with Image.open(p) as im:
        pw, ph = im.size
        touch = {"左": (0, 0, 1, ph), "右": (pw - 1, 0, pw, ph), "上": (0, 0, pw, 1), "下": (0, ph - 1, pw, ph)}
        clear = im.mode in ("RGBA", "LA", "PA") or alpha_of(im) is not None
        edge = {k: np.asarray(im.crop(b).convert("RGBA")).reshape(-1, 4).astype(int) for k, b in touch.items()}
    ground = None
    if clear:
        full = {k: bool((e[:, 3] > 8).any()) for k, e in edge.items()}
    elif c in (cfg.get("cels") or []):               # 抜く前の絵: 四すみの色を地の色として、それと違う所がふちにあるか
        ground = np.median(np.concatenate([e[[0, -1], :3] for e in edge.values()]), axis=0)
        full = {k: float((np.abs(e[:, :3] - ground).max(axis=1) > 60).mean()) > 0.02 for k, e in edge.items()}
    else:
        full = dict.fromkeys(edge, True)
    if not any(full.values()):                       # 人物など、まわりが抜ける絵: 見えるはしがない
        return p, {}
    box = (0, 0, pw, ph)
    if float(L.get("scale") or 1) != 1 and c in (cfg.get("cels") or []):     # scale は、scaleAt か、描いてある所の真ん中を基準に広がる（stage.js の mapper）
        with Image.open(p) as im:
            a = np.asarray(im.convert("RGBA")).astype(int)
        on = a[..., 3] > 8 if clear else np.abs(a[..., :3] - ground).max(axis=2) > 60
        xs, ys = np.flatnonzero(on.any(axis=0)), np.flatnonzero(on.any(axis=1))
        box = (xs[0], ys[0], xs[-1] + 1, ys[-1] + 1) if len(xs) else box
    W, H = rec["size"]
    r = _rect(L, cfg, W, H, frame_fit, (0, 0, pw, ph), (box[0], box[1], box[2] - box[0], box[3] - box[1]))
    return p, {k: v for k, v in _over(r, rec["win"]).items() if full[k]}


def _rect(L: dict, cfg: dict, W: int, H: int, frame_fit: str | None, part, box=None) -> list[float]:
    """元の絵の part [x, y, 幅, 高さ]（px）が、画面のどこに置かれるか（画面の真ん中が 0）。box は、描いてある所（scale の基準。stage.js の mapper と同じ式）"""
    x, y, w, h = part
    bx, by, bw, bh = box or part
    S, ox, oy = _fit(cfg, W, H, frame_fit, w, h)
    ov, sc, mv = float(L.get("overscan") or 1), float(L.get("scale") or 1), L.get("move") or [0, 0]
    ax, ay = L.get("scaleAt") or (bx + bw / 2, by + bh / 2)
    at = lambda a, v, o, half, m: (a * S + o - half) * ov + m + (v - a) * S * ov * sc
    return [at(ax, x, ox, W / 2, mv[0]), at(ay, y, oy, H / 2, mv[1]), w * S * ov * sc, h * S * ov * sc]


def now_lights(rec: dict, art: Path, cfg: dict, frame_fit: str | None) -> tuple[Path, dict, float, float] | None:
    """灯りの層（type: "lights"）の元の絵で足りるか → (絵, はしの見える側と px, 収まる overscan, いちばん寄る所で絵を何倍に引きのばすか)。絵がまだなければ None"""
    L = rec["layer"]
    S = (cfg.get("lights") or {}).get(L.get("set") or L["id"]) or {}
    p = art / S["base"] if S.get("base") else None
    if p is None or not p.is_file():
        return None
    with Image.open(p) as im:
        px = im.width
    w, h = S.get("size") or Image.open(p).size
    W, H = rec["size"]
    win, (mx, my) = rec["win"], L.get("move") or [0, 0]
    x, y, rw, rh = r = _rect(L, cfg, W, H, frame_fit, (0, 0, w, h))
    need = lambda out, has: out / has if has > 0 else math.inf
    g = max(need(mx - min(v[0] for v in win), mx - x), need(max(v[2] for v in win) - mx, x + rw - mx),
            need(my - min(v[1] for v in win), my - y), need(max(v[3] for v in win) - my, y + rh - my))
    return p, _over(r, win), float(L.get("overscan") or 1) * g, max(v[4] for v in win) * rw / px


def now_film(rec: dict, img: Path) -> dict:
    """film のカットに書いてある width・at のままで足りるか → はしの見える側と px（いちばん大きい所）"""
    W, H = rec["size"]
    with Image.open(img) as im:
        tall = im.height / im.width
    out: dict = {}
    for w, (ax, ay), i, n in rec["uses"]:
        for k, v in _over([(ax - 0.5 - w / 2) * W, (ay - 0.5) * H - w * W * tall / 2, w * W, w * W * tall], rec["win"][i:i + n]).items():
            out[k] = max(out.get(k, 0), v)
    return out


def _files(art: Path, rec: dict) -> list[Path]:
    """この層の、描いた絵を置く場所にある絵の全部。新しい順"""
    ps = [art / rec["file"]] if rec.get("file") else [art / "src" / "bg" / f"{rec['id']}.{e}" for e in ("png", "jpg", "jpeg", "webp")]
    return sorted((p for p in ps if p.exists()), key=lambda p: -p.stat().st_mtime_ns)


def _painted(art: Path, rec: dict, old: list[str]) -> tuple[Path | None, bool]:
    """描けた絵と、それが描き直したあとの新しい絵か。old = 描き直す前にあった絵の印（.png を残して .jpg を置いても、新しい方を取る）"""
    ps = _files(art, rec)
    new = [p for p in ps if not any(_same_file(s, p) for s in old)]
    return (new or ps or [None])[0], bool(new)


def _previz(art: Path, rec: dict, was: dict) -> dict | None:
    """film の背景 1 枚が、previz --bg が下絵を写した背景なら、その下絵のカメラ（<カット>_paint.json）。
    ここで数えた範囲で描くと決めた背景（own）と、縦横比がちがう絵は、ちがう"""
    if not rec.get("file"):
        return None
    p = art / rec["file"]
    J = p.parent.parent / "previz" / "bg" / f"{p.stem}_paint.json"
    if was.get("own") or not J.is_file():
        return None
    P = read_json(J)
    if not is_num(P.get("over")) or not P.get("size") or not P.get("frames"):
        return None
    for q in _files(art, rec)[:1]:
        with Image.open(q) as im:
            if abs(off_by(im.size, P["size"])) > 0.02:
                return None
    return P


# ---------------------------------------------------------------- 置き方
def _fit(cfg: dict, W: int, H: int, frame_fit: str | None, pw: int, ph: int) -> tuple[float, float, float]:
    """元の絵の 1 px → 出力の px と、紙の左上の場所（stage.js の S・OX・OY）"""
    V = cfg.get("view") or [0, 0, *cfg.get("frame", [W, H])]
    S = H / V[3] if frame_fit == "height" else W / V[2]
    if frame_fit:
        return S, W / 2 - (V[0] + V[2] / 2) * S, H / 2 - (V[1] + V[3] / 2) * S
    return S, -V[0] * S, -V[1] * S


def place(rec: dict, P: dict, img: Path, art_cfg: dict, frame_fit: str | None) -> dict:
    """描いた絵を P の範囲に置く overscan と move（stage.js の mapper と同じ式）"""
    W, H = rec["size"]
    with Image.open(img) as im:
        pw, ph = im.size
    x, y, w, h = P["rect"]
    S, ox, oy = _fit(art_cfg, W, H, frame_fit, pw, ph)
    k = max(w / (pw * S), h / (ph * S))   # 返ってくる絵の縦横比は、頼んだ比と 1% ほど違う（16:9 で 2752×1536 など）。足りない側に合わせる
    return {"overscan": round(k, 5), "move": [round(x + w / 2 - (pw / 2 * S + ox - W / 2) * k, 1), round(y + h / 2 - (ph / 2 * S + oy - H / 2) * k, 1)],
            "off": off_by((pw, ph), (w, h)), "px": pw, "blur": P["need"] / pw}


def run(scene: Path, only=None, redo=None, nb3: bool = False) -> None:
    from .nb3 import ASPECTS
    scene = Path(scene).resolve()
    art = scene / "art"
    cfg = read_json(art / "art.json") if (art / "art.json").is_file() else {}
    B = cfg.get("bgs") or {}
    has = (scene / "scene.json").is_file()
    cuts = bool((cfg.get("film") or {}).get("cuts"))
    layers = has and bool(read_json(scene / "scene.json").get("layers"))
    film = not layers and (cuts or not has)          # 撮るのは film だけで、scene.json は空（{}）の場面もある
    if film and not cuts:
        raise SystemExit(f"{scene} に、scene.json も、art.json の \"film\" のカットもありません。カメラの動きを先に書いてください"
                         + ("。プリビズから作る場面の背景は celkit previz --bg です" if cfg.get("previz") else ""))
    if film:
        recs, notes = film_windows(scene, cfg)
        data = {}
    else:
        sc = Scene(scene)
        data = sc.data
        recs, notes = scene_windows(sc)
        notes += feet(sc, art, cfg, recs) if not only else []
    LS = B.get("layers") or {}
    if not isinstance(LS, dict) or not all(isinstance(S, dict) for S in LS.values()):
        raise SystemExit('art.json の bgs の layers は、[ ] の並びでなく、層の名前を付けて書きます: "layers": {"town": {"say": "..."}}')
    for i, S in LS.items():
        if S.get("ground") and S["ground"] not in GROUND:
            raise SystemExit(f'bgs.layers.{i} の ground は green か magenta です')
        if S.get("aspect") and S["aspect"] not in ASPECTS:
            raise SystemExit(f'bgs.layers.{i} の aspect は次のどれかです: {", ".join(ASPECTS)}')
    unknown = [n for n in [*(only or []), *(redo or []), *LS] if n not in {r["id"] for r in recs}]
    if unknown:
        print(f"  ⚠ 数えられる背景の層にない名前: {'・'.join(dict.fromkeys(unknown))}（あるのは {'・'.join(r['id'] for r in recs) or 'なし'}）")
    recs = [r for r in recs if not only or r["id"] in only]
    kept_p = art / "src" / "bg" / "bgguide.json"
    kept = read_json(kept_p) if kept_p.exists() else {}
    kept = {v.get("file") or k: v for k, v in kept.items()}      # film の控えは、絵の場所で引く（同じ名前の絵が増えると、呼び名は変わる）。前の版は呼び名で控えていた（重なれば、後の方が新しい）
    key = lambda r: r.get("file") or r["id"]
    margin = float(B.get("margin", 0.03))
    total, todo, wait, small, add = 0.0, [], [], False, False
    print(f"[bgguide] {scene.name}: カメラに映る所から、背景を描く範囲を決める（まわりの余り {margin:.0%}）")
    if layers and cuts:
        print("  scene.json の層を数えます。art.json の film のカットは数えていません")
    if not recs and not only:
        print("  描く範囲を数えられる背景がありません（" + ("film のカットに bg がないか、1 コマずつ替わる背景です" if film else "scene.json に、絵の層がありません") + "）")
    for r in recs:
        S = LS.get(r["id"]) or {}
        kit = art / "src" / "draw" / "nb3" / f"bgguide_{r['id']}"      # previz --bg の渡す物は bg_<カット>（同じ名前の背景でも、上書きしない）
        gone = ("" if not r.get("through") else f"    ⚠ {r['through']}。" + ("通りぬける前後は、近づくほど細かい絵が要り、描く大きさが決まらないので、" if r["win"] else "")
                + "渡す文は作りません。\n      depth を大きくする（カメラから離す）か、zoom を小さくして、もう一度"
                + (f"\n      前に出した渡す文（{kit}）は、前のカメラのものです。使わないでください" if (kit / "prompt.txt").exists() else ""))
        if not r["win"]:
            print(f"\n  {r['id']}\n{gone}")
            continue
        if (r.get("layer") or {}).get("type") == "lights":        # 灯りの層: 元の絵と、灯りを消した絵を、同じ範囲で描く。ここでは足りるかだけを見る
            got = now_lights(r, art, cfg, data.get("frameFit"))
            P = plan(r, float(S.get("margin", margin)), aspect=S.get("aspect"))
            area = f"画面の 横 {P['wide']:g} 倍 × 縦 {P['tall']:g} 倍、縦横比 {P['aspect']}、横幅 約 {P['need']} px"
            if r.get("through"):
                notes.append(f"{r['id']}: {r['through']}")
            if not got:
                print(f"  {r['id']}（灯りの層）: 元の絵がまだありません。描く範囲は、{area}。灯りを消した絵も、同じ範囲で描いてください")
            elif got[1]:
                print(f"  ⚠ {r['id']}（灯りの層）: いまの絵（{got[0].name}）では、はしが黒く見えます（{'・'.join(f'{k}に {v:.0f} px' for k, v in got[1].items())}）。"
                      + ("" if got[2] == math.inf else f"\n    層に \"overscan\": {math.ceil(got[2] * 1000) / 1000:g} と書けば収まります（絵を {got[3] * got[2] / float(r['layer'].get('overscan') or 1):.2f} 倍に引きのばします）。")
                      + f"\n    描き直すなら、元の絵と灯りを消した絵を、全部この範囲で: {area}")
            else:
                print(f"  {r['id']}（灯りの層）: いまの絵（{got[0].name}）で足りています" + (f"。いちばん寄る所で {got[3]:.2f} 倍に引きのばします" if got[3] > 1.3 else ""))
            continue
        P = plan(r, float(S.get("margin", margin)), centered=film, aspect=S.get("aspect"))
        was = kept.get(key(r)) or {}
        old_sigs = [was["old"]] if isinstance(was.get("old"), str) else was.get("old") or []        # old: 描き直す前の絵の印
        img, fresh = _painted(art, r, old_sigs)
        W, H = r["size"]
        guess = None if not was or was.get("size") else _old_size(was, P, W, H)       # 前の版の控えには size がない
        if guess:                                      # guessed: 割り出した大きさ。あとからも、わけと直し方を見られるように残す
            was["size"], was["guessed"], add = guess, guess, True
        if was.get("guessed"):
            guess = was["guessed"]
            if was["size"] == guess != [W, H]:         # size を手で直したら、もう出さない
                print(f"  {r['id']}: 前の版の控えに画面の大きさがないので、範囲の比から {guess[0]}×{guess[1]} で描いた絵とみました。ちがうときは、{kept_p} の \"{key(r)}\" の size を直して、もう一度")
        w0, h0 = was.get("size") or (W, H)            # 範囲（rect）は、決めたときの画面の px。size だけを替えたら、いまの px に直す
        again = r["id"] in (redo or []) or (bool(was.get("wait")) and not (img and fresh))            # wait: 描き直しの途中で、下絵を待っている
        if again:
            old_sigs, img = [_file_sig(p) for p in _files(art, r)] if r["id"] in (redo or []) else old_sigs, None
        ours = bool(was) and img is not None and fresh
        J = None if again else _previz(art, r, was)
        if J:                                         # previz --bg の下絵から描く背景: 範囲は、下絵のカメラが決めている
            cut, over, k = Path(r["file"]).stem, float(J["over"]), len(r.get("layers") or [])
            write = f'"bg": {{"file": "{r["file"]}", "width": {over:g}}}'
            redo_it = f"下絵を使わず、ここで数えた範囲に描くなら --redo {r['id']}"
            if len(J["frames"]) > 1:
                rows = (Path(r["file"]).parent.parent / "previz" / "bg" / cut).as_posix()
                print(f"\n  {r['id']}: celkit previz --bg の下絵がある背景で、カメラが動くカットです。1 枚のまま置かず、previz --bg が 1 コマずつ映した写し"
                      f"（{rows}/{{i:04d}}.png）を bg にしてください\n    {redo_it}")
            elif img is None:
                print(f"\n  {r['id']}: celkit previz --bg の下絵がある背景です。渡す文は、ここでは作りません（previz --bg --nb3 --dry が、下絵つきで src/draw/nb3/bg_{cut} に出します）"
                      f"\n    描けたら、カットに書く: {write}（下絵は、画面の {over:g} 倍の広さ）。{redo_it}")
            else:
                wide = [(over, (0.5, 0.5), *u[2:]) for u in r["uses"][k:]]
                same = all(abs(w - over) < 0.003 and tuple(at) == (0.5, 0.5) for w, at, *_ in r["uses"][k:])
                bad = now_film({**r, "uses": [*r["uses"][:k], *wide]}, img)
                print(f"  {r['id']}: celkit previz --bg の下絵から描いた絵です（{img.name}）。下絵は、画面の {over:g} 倍の広さ。"
                      + ("そのとおりに置いてあります" if same and wide else f"\n    下絵のカメラと同じに見せるには、カットに書く: {write}" if wide else ""))
                for n, L, _ in r.get("layers") or []:
                    print(f"    {n} の層 {L}: 下絵のカメラと同じに見えるのは、\"width\": {over:g} のときです")
                if bad:
                    print(f"    ⚠ はしが見えます（{'・'.join(f'{a}に {v:.0f} px' for a, v in bad.items())}）。カメラの引きや動きを小さくしてください。{redo_it}")
                if was:
                    print(f"    （下絵からでなく、ここで数えた範囲で描いた絵なら、{kept_p} の \"{key(r)}\" に \"own\": true を書き足して、もう一度）")
            continue
        if ours:                                      # 描いたときの範囲で置く。いまのカメラで、はしが見えないか
            f = H / h0 if data.get("frameFit") == "height" else W / w0
            was = {**was, "rect": [v * f for v in was["rect"]]}
            over = _over(was["rect"], r["win"])
            P = {**was, "need": round(was["rect"][2] * P["near"]), "near": P["near"]}
        got = None if ours or again or old_sigs else ((img, now_film(r, img)) if img else None) if film else now(r, art, cfg, data.get("frameFit"))
        if got:                                       # もう絵のある層: 足りているかだけを見る（bgs.layers に書いた層は、描く文も続けて出す）
            how = "描き直すなら、下の文で" if not film and r["id"] in LS else f"描き直すなら --redo {r['id']}"
            print(f"  {r['id']}: もう絵があります（{got[0].name}）。足りるかは見ていません。{how}" if got[1] is None else
                  f"  {r['id']}: いまの絵（{got[0].name}）で" + ("足りています" if not got[1] else
                  f"は、はしが見えます（{'・'.join(f'{k}に {v:.0f} px' for k, v in got[1].items())}）。{how}"))
            if r.get("through"):
                notes.append(f"{r['id']}: {r['through']}")
            if film or r["id"] not in LS:
                continue
        print(f"\n  {r['id']}" + (f"（カット {'・'.join(r['cuts'])}）" if r.get("cuts") else ""))
        if r.get("through") and not ours:             # 通りぬける直前は、映る枠がどこまでも小さくなる。頼む大きさが決まらない
            print(gone)
            continue
        if not ours:
            print(f"    映る所: 画面の 横 {P['wide']:g} 倍 × 縦 {P['tall']:g} 倍 → 縦横比 {P['aspect']} で 1 枚。いちばん寄る所は {P['near']:g} 倍")
            enough = P["long4k"] / P["need"]
            print(f"    要る横幅: 約 {P['need']} px" + (f"（{P['aspect']} の {_size(P)} は 約 {round(P['long4k'] / (2 if _size(P) == '2K' else 1))} px。足ります）" if enough >= 1 else
                  f"。{P['aspect']} の 4K（約 {P['long4k']} px）では足りず、いちばん寄る所で {1 / enough:.2f} 倍に引きのばします"))
            if enough < 0.77:
                print("    ⚠ ぼけて見えます。カメラの動きを短くするか、カットを割るか、流す背景なら loop（くり返す絵）を使ってください")
        frames = scene / "build" / "bgguide" / f"{r['id']}_frames.png"
        rough = art / S["rough"] if S.get("rough") else None
        no_rough = rough is not None and not rough.exists()
        if no_rough:                                  # 下絵は、図を見てから描く物。図と範囲を先に出す
            rough = None
        draw_frames(r, P, img if ours else rough, frames)
        print(f"    図（赤 = はじめ、青 = 終わり）: {frames}")
        if ours:
            G = place(r, P, img, cfg, data.get("frameFit"))
            if abs(G["off"]) > 0.02:
                print(f"    ⚠ {img.name} の縦横比が、頼んだ {P['aspect']} と {abs(G['off']):.0%} 違います。のばさずに、描き直してください（--redo {r['id']}）")
                continue
            bad = [f"{k}に {v:.0f} px" for k, v in over.items()]
            shape = abs(W / H / (w0 / h0) - 1) > 0.005
            if bad:
                print(f"    ⚠ 描いたあとに{'画面の縦横比' if shape else 'カメラ'}が変わり、絵のはしが見えます（{'・'.join(bad)}）。{'画面' if shape else 'カメラ'}を戻すか、描き直してください（--redo {r['id']}）")
            elif shape:
                print(f"    ⚠ 描いたあとに画面の縦横比が変わりました（{w0}×{h0} → {W}×{H}）。はしは見えませんが、物の置き場所が合うかを、上の図で見てください")
            if not was.get("size"):
                print(f"    ⚠ 前の版の控えなので、描いたときの画面の大きさが分かりません。いまの {W}×{H} とみて数えました。ちがうときは、{kept_p} の \"{key(r)}\" に"
                      f' "size": [横, 縦] を書き足して、もう一度')
            write = "このまま置くなら（はしが見えます）、" if bad else ""
            if r.get("through"):
                print(f"    ⚠ {r['through']}")
            if G["blur"] > 1.02:
                print(f"    絵の横幅 {G['px']} px。いちばん寄る所で {G['blur']:.2f} 倍に引きのばします" + ("（4K で落とせるなら 4K に）" if G["blur"] > 1.3 else ""))
            if film:
                with Image.open(img) as im:
                    wide = max(P["rect"][2], P["rect"][3] * im.width / im.height)
                if len(r["uses"]) > len(r.get("layers") or []):
                    print(f'    {write}カットに書く: "bg": {{"file": "{r["file"]}", "width": {wide / r["size"][0]:.4f}}}')
                for n, L, solid in r.get("layers") or []:
                    print(f'    {write}{n} の層 {L} に書く: "width": {wide / r["size"][0]:.4f}{", " + chr(34) + "solid" + chr(34) + ": true" if solid else ""}   （path は、いまのまま）')
            else:
                rel = img.relative_to(art).as_posix()
                with Image.open(img) as im:           # 透明な地の絵は、色を抜かない
                    clear = alpha_of(im) is not None
                if not cfg.get("frame"):
                    print(f'    art.json に書く:   "frame": [{r["size"][0]}, {r["size"][1]}]   （置き場所の基準の大きさ。まだないので、この大きさで計算しました）')
                print(f"    {write}art.json に書く:   " + (f'"cels":   [{{"name": "{r["layer"]["cel"]}", "src": "{rel}"' + (', "key": "nb3"' if S["ground"] != "green" and not clear else "") + "}]"
                                                   if S.get("ground") else f'"copies": [{{"name": "{r["layer"]["cel"]}", "src": "{rel}"}}]'))
                print(f'    {write}層 {r["id"]} に書く:  "overscan": {G["overscan"]}, "move": {json.dumps(G["move"])}   （scale は消す）')
                small = small or G["overscan"] < 1
            continue
        if img is not None:
            print(f"    まだ描き直す前の絵のままです。描けた絵を {img} と入れかえて" + ("" if film else "（.jpg なら、同じ名前で横に置いて）") + "、もう一度" if old_sigs else
                  f"    もう絵があります（{img}）。この範囲で描き直すなら --redo {r['id']}")
            continue
        rec = {**{k: P[k] for k in ("rect", "aspect", "need", "near")}, "size": [W, H], **({"file": r["file"]} if film else {}), **({"old": old_sigs} if again and old_sigs else {}),
               **({"own": True} if was.get("own") or r["id"] in (redo or []) else {})}
        if no_rough:
            kept[key(r)] = {**rec, "wait": True}
            wait.append(r["id"])
            print(f"    下絵がまだありません。この図を下に敷いて、縦横比 {P['aspect']} で物の置き場所を描き、{art / S['rough']} に置いて、もう一度")
            continue
        imgs = [(k, p) for k, p in (("rough", rough), ("style", art / B["style"] if B.get("style") else None)) if p]
        for k, p in imgs:
            if not p.exists():
                raise SystemExit(f"bgs の {k} の {p} がありません")
        if rough:
            with Image.open(rough) as im:
                off = off_by(im.size, P["rect"][2:])
            if abs(off) > 0.02:
                print(f"    ⚠ 下絵 {rough.name} の縦横比が {P['aspect']} と {abs(off):.0%} 違います。図に合わせて描き直してください")
        text = prompt(r, P, B, S, [k for k, _ in imgs])
        kit.mkdir(parents=True, exist_ok=True)
        for old_f in kit.glob("image*.png"):
            old_f.unlink()
        for i, (_, p) in enumerate(imgs, 1):
            Image.open(p).convert("RGB").save(kit / f"image{i}.png")
        (kit / "prompt.txt").write_text(text, encoding="utf-8")
        dst = art / r["file"] if film else art / "src" / "bg" / f"{r['id']}.png"
        print(f"    渡す文" + ("と絵" if imgs else "") + f": {kit}（{in_order(kit)}。縦横比 {P['aspect']}、{_size(P)}）")
        if not (B.get("say") or S.get("say")):
            print(f'    ⚠ 何の絵かがまだ書かれていません。art.json の "bgs" に "say" と "layers": {{"{r["id"]}": {{"say": "..."}}}} を英語で書いて、もう一度')
        kept[key(r)] = rec
        todo.append((r, P, S, text, imgs, dst))
    if todo or wait or add:
        kept_p.parent.mkdir(parents=True, exist_ok=True)
        write_json(kept_p, kept)
    if small:
        print("\n  overscan は、描いた絵の元の大きさから何倍にするかの数です。1 より小さくても、絵は画面より広く置かれます")
    if notes:
        print("\n" + "\n".join(f"  {n}" for n in dict.fromkeys(notes)))
    if todo and not nb3:
        print("\n  次: 渡す文（と絵）を Google Flow の Nano Banana 3 に渡して描かせ、下の名前で置いて、もう一度 bgguide を動かしてください（層に書く数字が出ます）。"
              "\n      Flow はプランによってはお金をかけずに描けます。API で描かせるなら --nb3（お金がかかります）。")
        for r, _, _, _, _, dst in todo:
            print(f"      {r['id']} → {dst}（JPG のままなら .jpg で）" if not film else f"      {r['id']} → {dst}")
    if todo and nb3:
        from . import nb3 as N
        before, mute = Before(art), []
        for r, P, S, text, imgs, dst in todo:
            if not (B.get("say") or S.get("say")):
                print(f"  {r['id']}: 何の絵かが書かれていないので、描かせません")
                mute.append(r["id"])
                continue
            print(f"  {r['id']}: Nano Banana 3 に描かせています（{P['aspect']}・{_size(P)}）")
            ims, u = N.generate(text, [N.png_bytes(Image.open(p).convert("RGB")) for _, p in imgs], size=_size(P), aspect=P["aspect"], thinking="high")
            before.image(ims[-1].convert("RGB"), dst)
            total += u.get("dollars") or 0.0
            print(f"    → {dst}（{u.get('seconds')} 秒、約 {u.get('dollars')} ドル）")
        print(f"  この回でかかったお金 およそ {total:.2f} ドル。もう一度 bgguide を動かすと、層に書く数字が出ます")
        if mute:                                       # 頼まれた絵がそろっていないので、失敗で終わる
            raise SystemExit(f'描かせていない絵があります: {"・".join(mute)}（何の絵かを、art.json の "bgs" の say に英語で書いてください）')
