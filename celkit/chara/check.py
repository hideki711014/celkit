"""キャラの部品を、場面で起きるいちばん大きな動きの所に置いて、絵がこわれる所を探す（python -m celkit chara check）。

先生のキャラの作り直しでは、首を傾けたときの不具合（すきまの白い線・こめかみの赤・前髪の出っぱり）が、
Gemini Live で録画するたびに 1 つずつ見つかった。録画して人が見つける前に、部品の作りの欠けを道具が見つけるためのもの。

  python -m celkit chara check <箱> [--out フォルダ] [--tilt 度] [--lag 度] [--set 値] [--use 絵]

- 描き方は場面と同じ: 箱から調べるための場面を作業用のフォルダに作り（箱と chara.json には書かない）、撮影台（player/stage.js）で描く。
  撮影台の調べる口（?check=1。stage.js の makeCheck）で、骨の値と見せる絵を外から決め、部品の番号を色にして描く。
  外から入れた骨の値で描いた絵は、同じ値になる場面のコマと 1 画素まで同じ。
- 置くポーズ（顔の部品のある絵ごと。正面・14 度）:
  - 首の傾き: 気持ちの辞書（celkit/moods.json と cast の acting）から計算した、いちばん大きい角度まで、左右とも steps 段。
    辞書の値には体の動きの大きさ（cast.body.scale、既定 1.5）が掛かる。気持ちの姿勢とその体の型、動き（_beats）が重なった所の和（強さ 1）
  - 髪の遅れ: ばねの骨（後ろ髪・耳の前の髪・前髪）を ±（lag 度と、下の「向きを変えはじめ」の動きで測った遅れの大きい方）。
    3 つとも同じ向きと、前髪だけ逆の向き
  - うつむき・見上げ・首を横に振る（辞書にあれば）
  - 耳の前の髪と後ろ髪の follow などは chara.json の値のまま（--set で替えられる）
  - 向きを変えはじめ: 顔の向きがいちばん大きい気持ち（照れ）と、首の傾きがいちばん大きい動きを同時に入れ、本物の気持ちの仕組み（mood.py）
    で書いたタイムシートを、ばねの揺れも入れて流す。描いた絵が替わる前（正面の部品を回している所）と戻る所の、2 コマごとの全部
- 見つけるもの（まっすぐのときの絵と比べる）:
  1. すきま: まっすぐのときは隠れていた所が、上の部品に囲まれて見える（白い線・肌色の帯・背景がのぞく。のぞくのが奥の髪なら数えない）。
     まわりの上の部品と色が近くても、のぞく所の色がその部品のまわりの見えていた所と続いていなければ出す
  2. ふちの線がない: 部品のふちが新しく見え、その部品の側に描いた線がない（輪郭の外への出っぱり・切り口・のっぺりした帯）。
     まっすぐのときは隠れていた所のふちは、短くても出す（先生の前髪の帯）
  3. すき通る所の色が変わる: すき通る所（影など）の下の部品が替わるか、下が隠れていた所になって、色が変わる
     （先生では、耳の前の髪の影が、体と頭の部品の隠れていた所に残った髪の色に重なって、こめかみが赤く出た）
  絵で確かめる欄（まとめの絵の最後。終わりの値には数えない）: 髪の部品ごとに、隠れていた所がいちばん幅広く見えるポーズを拡大して見せる。
  塗っただけの帯・切り口は、描いたふさと数では分けられなかった（先生の前髪）ので、人が目で見る
- 出すもの（--out。既定は 箱/checks/chara_check）: まとめの絵 summary.png、見つかったポーズごとの絵 poses/*.png、report.json。
  終わりの値は、見つからなければ 0、見つかれば 1
- --set poses.front.hang.sideL.follow=0 … chara.json の値を、調べる場面の中だけで替える（null で消す）
- --use parts/front_v2/bangs.png=D:/old/bangs.png … 箱の絵を、調べる場面の中だけで別の絵にする。
  --use chara.json=D:/old/chara.json で、chara.json そのものを前の写しにもできる（--set はそのあとに当てる）
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import copy
import io
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from . import Box, build, save_json, template

LAG = 3.0          # 髪の遅れ（度）
STEPS = 3          # 首の傾きの段の数（片側）
BACKDROP = (128, 128, 128)
THR_OPAQUE, THR_ANY = 0.5, 0.02    # 部品が「見える」アルファ、「少しでもかかる」アルファ
# 見つけ方の数（画面の px。紙の 1 px と同じ大きさで描く）
SLIT_ENCLOSED = 0.75   # すきま: まわりのうち、上の部品の割合
SLIT_AREA, SLIT_WIDTH = 15, 2.0
SLIT_CONTRAST = 30     # すきま: のぞく所と、まわりの上の部品の色の差（RGB の距離）。これより小さいと見えない（髪の下の髪など）
EDGE_R = 3             # ふちの線: 部品の側の、ふちから何 px までに線があればよいか
EDGE_CONTRAST = 60     # ふちの両がわの色の差（RGB の距離）。これより小さいふちは目立たないので見ない（髪と髪など）
EDGE_MIN = 30          # ふちの線がない所の大きさ（画素）
EDGE_MIN_HIDDEN = 10   # そのうち、まっすぐのときは隠れていた所のふち（切り口・塗っただけの帯。先生の前髪の帯は 10〜20 px だった）
COLOR_DE = 30          # すき通る所の色の差（RGB の距離）
COLOR_AREA = 20
BREAK_DE = 45          # 隠れていた所の色と、その部品のまわりの見えていた所の色の差（RGB の距離）。これより大きいと「続いていない」
MERGE = 30             # 同じ所としてまとめる近さ（部品の絵の中の px。絵の中の場所がないときは画面の px）
RIM = 2.5              # 部品の絵の、すき通る所のうち、透明な所から RIM px までは、ふちのにじみ（見ない）
FACE = {"headbody", "brow", "eyes", "mouth", "cheek"}   # 顔の面（髪の下で、すき通る所の下が顔の中で替わるのは自然: 前髪のすきまの眉）

NAMES = {"back": "後ろ髪", "outerL": "左の房", "outerR": "右の房", "headbody": "頭と体", "sideL": "左の耳の前の髪",
         "sideR": "右の耳の前の髪", "bangs": "前髪", "brow": "眉", "eyes": "目", "mouth": "口", "cheek": "頬"}
PALETTE = {"back": (70, 110, 230), "outerL": (60, 170, 200), "outerR": (40, 140, 170), "headbody": (60, 175, 75),
           "brow": (240, 210, 40), "eyes": (250, 150, 30), "mouth": (230, 70, 140), "cheek": (250, 120, 160),
           "sideL": (220, 50, 50), "sideR": (170, 60, 200), "bangs": (40, 210, 220)}
NAMES_BONE = {"hair_back": "後ろ髪", "hair_side": "耳の前の髪", "hair_bangs": "前髪"}
KIND_JA = {"gap": "すきま", "edge": "ふちの線がない", "color": "すき通る所の色が変わる"}
KIND_COL = {"gap": (255, 40, 40), "edge": (255, 200, 0), "color": (0, 230, 255), "reveal": (255, 255, 255)}
REVEAL_MIN = 300       # 隠れていた所が見える所を、絵で確かめる欄に出す大きさ（画素。幅 4 px より細い所は数えない）。いちばん幅の広い所を見せる


# ---------- 調べる場面を作る ----------

def _set_path(d: dict, path: str, value) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    if value is None:
        d.pop(keys[-1], None)
    else:
        d[keys[-1]] = value


def apply_sets(c: dict, sets: list[str]) -> list[str]:
    """--set a.b.c=値（JSON で読めれば JSON、読めなければ文字）を chara.json の中身（写し）に当てる。"""
    out = []
    for s in sets or []:
        if "=" not in s:
            raise SystemExit(f"--set は 名前.名前=値 の形です: {s}")
        k, v = s.split("=", 1)
        try:
            val = json.loads(v)
        except json.JSONDecodeError:
            val = v
        _set_path(c, k.strip(), val)
        out.append(f"{k.strip()} = {v}")
    return out


def parse_uses(uses: list[str], box: Path) -> dict:
    out = {}
    for s in uses or []:
        if "=" not in s:
            raise SystemExit(f"--use は 箱の中の名前=ファイル の形です: {s}")
        k, v = s.split("=", 1)
        k = k.strip().replace("\\", "/")
        f = Path(v.strip())
        if not f.is_file():
            raise SystemExit(f"--use のファイルがありません: {f}")
        if not (box / k).is_file():
            raise SystemExit(f"--use の {k} は箱にありません（箱の中の名前を、拡張子まで書く）")
        out[k] = f.resolve()
    return out


def _quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def make_scene(B: Box, S: Path, uses: dict, motion: dict | None) -> dict:
    """箱から、調べるための場面を作る（絵を写し、art.json・scene.json を書き、celkit art と lipsync を流す）。"""
    from .. import art as art_mod
    from .. import lipsync as lip_mod
    if S.exists():
        shutil.rmtree(S)
    art = S / "art"
    (art / "src").mkdir(parents=True)
    paper = B.c.get("paper") or template()["frame"]
    view = B.c.get("view") or [0, 0, paper[0], paper[1]]
    dest = f"src/chara/{B.who}"
    used = set()

    def rel(f):
        used.add(f)
        return f"{dest}/{f}"

    got = build(B, rel)
    for name in sorted(used):
        src = uses.get(name) or (B.dir / name)
        o = art / dest / name
        o.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, o)
    save_json(art / "art.json", {"frame": paper, "view": view, "cels": got["cels"], "poses": got["poses"],
                                 "cutouts": got["cutouts"], "faces": got["faces"]})
    lid = f"{B.who}_up"
    layer = {"id": lid, "cel": lid, "depth": 8, "drawAt": 7.84, **got["layer"]}
    # その場で動かすときと同じく、顔の向きは顔の部品のある絵だけで替える（部品のない中割りは調べない）
    faces = set(B.face_poses())
    layer["yawPoses"]["poses"] = [p for p in layer["yawPoses"]["poses"] if p[1] in faces]
    cast = dict(got["cast"])
    tail = 1.0
    if motion:
        cast["mood"], cast["acts"], tail = motion["mood"], motion["acts"], motion["tail"]
    else:
        cast["mood"], cast["acts"] = [[0, "ふつう"]], []
    cast["eyes"] = [[0, "o"]]
    sc = {"title": f"{B.c.get('display', B.who)} の部品を調べる（python -m celkit chara check が作った作業用の場面）",
          "fps": 24, "size": [view[2], view[3]], "fov": 30, "focusDepth": 8, "frameFit": "height", "backdrop": "#%02x%02x%02x" % BACKDROP,
          "subtitles": False, "look": {"vignette": 0, "grain": 0}, "lipsync": {"mode": "level"},
          "cast": {B.who: cast}, "lines": [], "layers": [layer], "tail": tail}
    save_json(S / "scene.json", sc)
    _, log = _quiet(art_mod.run, str(S))
    (S / "build").mkdir(exist_ok=True)
    save_json(S / "build" / "lines.json", {"duration": tail, "lines": []})
    _, log2 = _quiet(lip_mod.run, str(S))
    # 顔の差し替え（目・口・眉・頬・黒目）は、まっすぐのときと同じ絵にそろえる（調べるのは部品の形と動き。表情の絵ではない）
    tsf = S / "build" / "timesheet.json"
    ts = json.loads(tsf.read_text(encoding="utf-8"))
    tr = ts["tracks"][B.who]
    n = ts["frames"]
    rest = {"eyes": "o", "mouth": "X"}
    for k, K in (cast.get("tracks") or {}).items():
        rest[k] = (K or {}).get("default", "_")
    for k, v in rest.items():
        if k in tr:
            tr[k] = v * n
    save_json(tsf, ts)
    (S / "build" / "_log.txt").write_text(log + "\n" + log2, encoding="utf-8")
    return {"paper": paper, "view": view, "layer": layer, "cast": cast, "size": sc["size"]}


# ---------- 気持ちの辞書から、動きの大きさを決める ----------

class _Sc:
    def __init__(self, who, cast):
        self.data = {"cast": {who: cast}}


def motion_range(who: str, cast: dict) -> dict:
    """気持ちの辞書（その人の acting も重ねる）から、首の傾き・うつむき・首振りのいちばん大きい所（強さ 1）を求める。"""
    from .. import mood as M
    moods = M.load(_Sc(who, cast), who)
    cfg = cast.get("body") or {}
    k = cfg.get("scale", M.SCALE)
    K = {"pose": M.SCALE, "beat": M.SCALE, "breath": M.SCALE, **k} if isinstance(k, dict) else {"pose": k, "beat": k, "breath": k}

    def peaks(bd, c):
        v = [x[1] for x in bd.get(c, [])] or [0.0]
        return max(0.0, max(v)), min(0.0, min(v))

    rows = {"tilt": [], "nod": [], "turn": []}
    yaw = (0.0, None)
    for name in moods:
        if name.startswith("_"):
            continue
        e = M.entry(moods, name)
        b = M.body_of(e, 1.0)
        bd = M.beat_def(moods, e["beat"]) if e.get("beat") else {}
        for c in ("tilt", "nod"):
            hi, lo = peaks(bd, c)
            rows[c].append(("mood", name, b[c] * K["pose"] + hi * K["beat"], b[c] * K["pose"] + lo * K["beat"], e.get("beat")))
        if abs(b["yaw"]) > abs(yaw[0]):
            yaw = (b["yaw"], name)
    acts = []
    for name in moods.get("_beats", {}):
        if name.startswith("_"):
            continue
        bd = M.beat_def(moods, name)
        acts.append(name)
        for c in ("tilt", "nod", "turn"):
            hi, lo = peaks(bd, c)
            rows[c].append(("act", name, hi * K["beat"], lo * K["beat"], None))

    def best(c, kind, side):
        r = [x for x in rows[c] if x[0] == kind]
        if not r:
            return 0.0, ""
        x = max(r, key=lambda x: x[2]) if side > 0 else min(r, key=lambda x: x[3])
        return (x[2] if side > 0 else x[3]), x[1] + (f"（体の型 {x[4]}）" if x[4] else "")

    out = {"scale": K}
    for c in ("tilt", "nod"):
        for side, key in ((1, "pos"), (-1, "neg")):
            m, mn = best(c, "mood", side)
            a, an = best(c, "act", side)
            out[f"{c}_{key}"] = (m + a, f"{mn} {m:+.2f} ＋ {an} {a:+.2f}")
    ta, tn = best("turn", "act", 1)
    tb, tbn = best("turn", "act", -1)
    out["turn"] = (max(ta, -tb), tn if ta >= -tb else tbn)
    out["yaw"] = yaw
    # 首の傾きがいちばん大きい動き（向きを変えはじめで、気持ちと一緒に入れる）
    tilt_acts = [x for x in rows["tilt"] if x[0] == "act"]
    out["tilt_act"] = max(tilt_acts, key=lambda x: max(abs(x[2]), abs(x[3])))[1] if tilt_acts else None
    return out


def head_of(cast: dict, nod=0.0, tilt=0.0, turn=0.0) -> dict:
    from .. import mood as M
    cfg = cast.get("body") or {}
    hb = M.head_body(nod, 0.0, tilt, 0.0, 0.005, cfg, turn)
    return {"rot": hb[("head", "rot")], "x": hb[("head", "x")], "y": hb[("head", "y")]}


# ---------- 撮影台を開く ----------

class Stage:
    def __init__(self, scene: Path, size, pw):
        from .. import render
        self.srv, port = render.serve(scene=scene)
        self.browser, self.page = render._open(pw, render.page_url(port) + "&check=1", size[0], size[1], 1.0)
        self.parts = self.page.evaluate("stage.check.parts()")
        self.W, self.H = size

    def close(self):
        try:
            self.browser.close()
        finally:
            self.srv.shutdown()

    def pose(self, p):
        self.page.evaluate("(p) => stage.check.pose(p)", p)

    def seek(self, t):
        self.page.evaluate(f"stage.seek({t})")

    def visible(self):
        return self.page.evaluate("stage.check.visible()")

    def bones(self, t):
        return self.page.evaluate(f"stage.check.bones({t})")

    def color(self, crop):
        url = self.page.evaluate("document.getElementById('gl').toDataURL('image/png')")
        im = np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGB"))
        x, y, w, h = crop
        return im[y:y + h, x:x + w].copy()

    def codes(self, thr, crop):
        x, y, w, h = crop
        b = base64.b64decode(self.page.evaluate("([t, c]) => stage.check.codes(t, c)", [thr, list(crop)]))
        a = np.frombuffer(b, np.uint8).reshape(h, w, 4)[::-1]
        ids = a[..., 0].copy()
        u = a[..., 1].astype(np.int32) + (a[..., 3].astype(np.int32) >> 4) * 256
        v = a[..., 2].astype(np.int32) + (a[..., 3].astype(np.int32) & 15) * 256
        return ids, u, v

    def frame(self, crop):
        c = self.color(crop)
        return {"C": c, "o": self.codes(THR_OPAQUE, crop), "a": self.codes(THR_ANY, crop)}


# ---------- 見つける ----------

def _lum(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


class Rest:
    """まっすぐのときの絵から、部品の絵の画素ごとに「見えていたか」「その色」「線のないふちだったか」を覚える。"""

    def __init__(self, fr: dict, sizes: dict, slot: dict, inner: dict, tex: dict | None = None):
        ids, u, v = fr["o"]
        self.sizes = sizes
        self.tex = tex or {}
        self.slot = slot      # 番号 → 部品の名前（back・bangs など）
        self.inner = inner    # 番号 → 部品の絵の、すき通る所のうち、ふちのにじみでない所（影・房のすきま）
        self.vis = {}
        for k in np.unique(ids):
            if k == 0:
                continue
            w, h = sizes[int(k)]
            m = ids == k
            a = np.zeros((h, w), bool)
            a[np.clip(v[m], 0, h - 1), np.clip(u[m], 0, w - 1)] = True
            self.vis[int(k)] = ndimage.binary_dilation(a, iterations=2)
        # 部品の絵の画素ごとの、まわりの見えていた所の色（隠れていた所が見えたとき、まわりと続いているかを見る）
        self.local = {}
        for k, t in self.tex.items():
            if k not in self.vis:
                continue
            w = (self.vis[k] & (t[..., 3] > 128)).astype(np.float32)
            den = ndimage.gaussian_filter(w, 6)
            num = np.stack([ndimage.gaussian_filter(t[..., i].astype(np.float32) * w, 6) for i in range(3)], -1)
            self.local[k] = (num / np.maximum(den, 1e-4)[..., None], den)
        ida, ua, va = fr["a"]
        self.col, self.under = {}, {}
        for k in np.unique(ida):
            if k == 0:
                continue
            w, h = sizes[int(k)]
            m = ida == k
            c = np.full((h, w, 3), np.nan, np.float32)
            c[va[m], ua[m]] = fr["C"][m]
            un = np.full((h, w), -1, np.int16)
            un[va[m], ua[m]] = ids[m]
            self.col[int(k)], self.under[int(k)] = c, un
        ll = edge_lineless(fr)
        self.ll = {}
        for k in np.unique(ids[ll]):
            w, h = sizes[int(k)]
            m = ll & (ids == k)
            a = np.zeros((h, w), bool)
            a[v[m], u[m]] = True
            self.ll[int(k)] = ndimage.binary_dilation(a, iterations=3)
        self.ids = ids


def _texel_lookup(table: dict, ids, u, v, default=False):
    out = np.full(ids.shape, default, dtype=(next(iter(table.values())).dtype if table else bool))
    for k, a in table.items():
        m = ids == k
        if m.any():
            h, w = a.shape[:2]
            out[m] = a[np.clip(v[m], 0, h - 1), np.clip(u[m], 0, w - 1)]
    return out


def _line_max(fill):
    """塗りの明るさ fill に対して、これより暗ければ線と見る明るさ。黒に近い髪や服（35〜55）では、黒い線（25 前後）との差が小さい"""
    return np.maximum(np.minimum(0.62 * fill, fill - 25), np.minimum(30, fill - 8))


def _fill_lum(lum: np.ndarray, part: np.ndarray, ys: np.ndarray, xs: np.ndarray, r: int = 7) -> np.ndarray:
    """(ys, xs) のまわり r px の、同じ部品の画素の明るさを、明るい方から 1/4 の所で取る（線を除いた、塗りの明るさ）"""
    dy, dx = (a.ravel() for a in np.mgrid[-r:r + 1, -r:r + 1])
    L = np.pad(np.where(part, lum, np.nan), r, constant_values=np.nan)
    return np.nanpercentile(L[ys[:, None] + dy + r, xs[:, None] + dx + r], 75, axis=1)


def edge_lineless(fr: dict) -> np.ndarray:
    """見えている部品のふちのうち、下（奥の部品か背景）との色の差が大きいのに、その部品の側に線がない画素。"""
    ids = fr["o"][0].astype(np.int32)
    C = fr["C"].astype(np.float32)
    lum = _lum(C)
    H, W = ids.shape
    lower = np.full((H, W), -1, np.int32)   # となりのうち、いちばん奥の番号（自分より奥のときだけ）
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        nb = np.full((H, W), 10 ** 6, np.int32)
        ys, yd = (slice(0, H - dy), slice(dy, H)) if dy >= 0 else (slice(-dy, H), slice(0, H + dy))
        xs, xd = (slice(0, W - dx), slice(dx, W)) if dx >= 0 else (slice(-dx, W), slice(0, W + dx))
        nb[ys, xs] = ids[yd, xd]
        m = (nb < ids) & ((lower < 0) | (nb < lower))
        lower[m] = nb[m]
    edge = lower >= 0
    if not edge.any():
        return edge
    out = np.zeros((H, W), bool)
    present = np.unique(np.concatenate([ids[edge], lower[edge]]))
    mean = {}
    for k in present:
        mk = (ids == k).astype(np.float32)
        den = ndimage.gaussian_filter(mk, 4)
        num = np.stack([ndimage.gaussian_filter(C[..., i] * mk, 4) for i in range(3)], -1)
        mean[int(k)] = num / np.maximum(den, 1e-4)[..., None]
    for a in np.unique(ids[edge]):
        ma = ids == a
        minl = ndimage.minimum_filter(np.where(ma, lum, 255.0), size=2 * EDGE_R + 1)
        la = _lum(mean[int(a)])
        has_line = minl < _line_max(la)
        # 部品が細い所（ふちから EDGE_R px より内側がない、2〜5 px の帯）は見ない: 上の部品のきわからはみ出たにじみで、線を描く幅がない
        thick = ndimage.maximum_filter(ndimage.distance_transform_edt(ma), size=2 * EDGE_R + 5) > EDGE_R + 0.5
        sel = edge & ma & thick
        for b in np.unique(lower[sel]):
            s = sel & (lower == b)
            d = np.linalg.norm(mean[int(a)][s] - mean[int(b)][s], axis=1)
            hit = (d > EDGE_CONTRAST) & ~has_line[s]
            if hit.any():                    # 線が太い・見えている幅がせまいと、まわりの平均に線の色が混ざる。塗りの色（明るい方から 1/4）と比べ直す
                ys, xs = np.nonzero(s)
                hit[hit] = ~(minl[s][hit] < _line_max(_fill_lum(lum, ma, ys[hit], xs[hit])))
            if hit.any():                    # 6〜9 px の太い線は、広めに見た塗りと比べる（明るい筋に引っぱられるので、はっきり暗いときだけ線と見る）
                fill = _fill_lum(lum, ma, ys[hit], xs[hit], 12)   # 黒に近い塗り（35〜55）は、割合だと黒い線（25 前後）が外れるので、差で見る
                hit[hit] = ~(minl[s][hit] < np.maximum(0.52 * fill, np.minimum(30, fill - 8)))
            t = np.zeros_like(s)
            t[s] = hit
            out |= t
    return out


def _surface(ids: np.ndarray, slot: dict) -> np.ndarray:
    """番号を面に: 0 は背景、顔の面（頭と体・顔の部品）は 1、ほかは部品の番号 + 10。"""
    out = np.where(ids > 0, ids.astype(np.int32) + 10, 0)
    for k, s in slot.items():
        if s in FACE:
            out[ids == k] = 1
    return out


def _semi_change(fr: dict, R: Rest, m: np.ndarray):
    """すき通る部品がいちばん上の画素（m）で、いまの色と、まっすぐのときのその部品の画素の色（まわり 3×3 でいちばん近いもの）の差、
    まっすぐのときの下の部品の番号。比べられない所は差 inf、下 -1。"""
    ids = fr["o"][0]
    ida, ua, va = fr["a"]
    C = fr["C"].astype(np.float32)
    best = np.full(ids.shape, np.inf, np.float32)
    before = np.full(ids.shape, -1, np.int32)
    for k in np.unique(ida[m]):
        k = int(k)
        if k not in R.col:
            continue
        mm = m & (ida == k)
        col = R.col[k]
        h, w = col.shape[:2]
        yy, xx = va[mm], ua[mm]
        bb = np.full(len(yy), np.inf, np.float32)
        bu = np.full(len(yy), -1, np.int32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                y2, x2 = np.clip(yy + dy, 0, h - 1), np.clip(xx + dx, 0, w - 1)
                d = np.linalg.norm(col[y2, x2] - C[mm], axis=1)
                d = np.where(np.isnan(d), np.inf, d)
                better = d < bb
                bb[better] = d[better]
                bu[better] = R.under[k][y2, x2][better]
        best[mm] = bb
        before[mm] = bu
    return best, before


def _texbox(m: np.ndarray, I: np.ndarray, U: np.ndarray, V: np.ndarray):
    """見つかった所の、部品の絵の中の場所 [部品の番号, u0, v0, u1, v1]（いちばん多い部品で）。首を傾けても同じ所は同じ値になる。"""
    k = I[m]
    k = k[k > 0]
    if not len(k):
        return None
    ks, kc = np.unique(k, return_counts=True)
    k = int(ks[np.argmax(kc)])
    sel = m & (I == k)
    return [k, int(U[sel].min()), int(V[sel].min()), int(U[sel].max()) + 1, int(V[sel].max()) + 1]


def find(fr: dict, R: Rest, names: dict) -> list[dict]:
    """1 つのポーズの絵を、まっすぐのときと比べて、すきま・ふちの線がない所・すき通る所の色の変わりを探す。"""
    ids, u, v = fr["o"]
    ida, ua, va = fr["a"]
    C = fr["C"].astype(np.float32)
    surf = _surface(ids, R.slot)
    out = []
    gaps = np.zeros(ids.shape, bool)   # すきまとして出した所（すき通る所の色の変わりでは数えない）
    # すき通る部品がいちばん上の画素: いまの色と、まっすぐのときの色の差と、下の面が替わったか
    semi = (ida > 0) & (ida != ids)
    de, before = _semi_change(fr, R, semi) if semi.any() else (np.full(ids.shape, np.inf, np.float32), np.full(ids.shape, -1, np.int32))
    surf_before = _surface(np.maximum(before, 0), R.slot)
    surf_changed = (before >= 0) & (surf_before != surf)
    # 1. すきま: 隠れていた所が見えて、まわりの大部分が上の部品。すき通る部品の下なら、見た目が替わって、下の面も替わった所だけ
    vis = _texel_lookup(R.vis, ids, u, v, False)
    hidden = (ids > 0) & ~vis   # まっすぐのときは隠れていた部品の画素が見えている所
    # 隠れていた所の色が、その部品のまわりの見えていた所と続いていない（体と頭の部品の、耳の前の髪の下に残った髪の赤など）
    brk = np.zeros(ids.shape, bool)
    for k, (lm, den) in R.local.items():
        m = hidden & (ids == k)
        if not m.any():
            continue
        t = R.tex[k]
        yy, xx = np.clip(v[m], 0, t.shape[0] - 1), np.clip(u[m], 0, t.shape[1] - 1)
        d = np.linalg.norm(t[yy, xx, :3].astype(np.float32) - lm[yy, xx], axis=1)
        brk[m] = (d > BREAK_DE) & (den[yy, xx] > 0.05)
    rev = hidden | ((ids == 0) & (R.ids > 0))
    #   （すき通る部品のその画素が、まっすぐのときは隠れていて比べられないときは、見えるものとして残す）
    #   下の面が替わらなくても、下が隠れていた所（眉・目・口・頬はすきまから見えるように描くので除く）なら残す（先生のこめかみの赤:
    #   耳の前の髪の影が、体と頭の部品の隠れていた所に塗り残った髪の色に重なって赤く出た）
    feat = np.isin(ids, [k for k, sl in R.slot.items() if sl in FACE - {"headbody"}])
    sus = brk | (hidden & ~feat)
    rev &= ~semi | ~np.isfinite(de) | ((de > COLOR_DE) & (surf_changed | sus))
    #   見えた物の面ごとに分けて数える（前髪がどいて見えた耳の前の髪と、そのとなりの額のすきまを、1 つのかたまりにしない）
    lab = np.zeros(ids.shape, np.int32)
    n = 0
    for sv in np.unique(surf[rev]):
        l2, n2 = ndimage.label(rev & (surf == sv), structure=np.ones((3, 3)))
        lab[l2 > 0] = l2[l2 > 0] + n
        n += n2
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is None:
            continue
        y0, y1 = max(0, sl[0].start - 2), min(ids.shape[0], sl[0].stop + 2)
        x0, x1 = max(0, sl[1].start - 2), min(ids.shape[1], sl[1].stop + 2)
        comp = lab[y0:y1, x0:x1] == i
        area = int(comp.sum())
        if area < SLIT_AREA:
            continue
        sub = ids[y0:y1, x0:x1].astype(np.int32)
        shown = sub[comp]
        top = int(shown.max())
        sv = int(surf[y0:y1, x0:x1][comp][0])
        if sv not in (0, 1):   # のぞくのが奥の髪なら、髪の下に髪があるだけ（あかりの房・後ろ髪）。肌（顔の面）か背景のときだけ
            continue
        ring = ndimage.binary_dilation(comp, structure=np.ones((3, 3))) & ~comp
        own = sub[ring]
        if not len(own):
            continue
        upper = (own > top) & (surf[y0:y1, x0:x1][ring] != sv)   # まわりのうち、上の、別の面の部品
        enc = float(upper.mean())
        width = 2.0 * float(ndimage.distance_transform_edt(np.pad(comp, 1))[1:-1, 1:-1].max())
        if enc < SLIT_ENCLOSED or width < SLIT_WIDTH:
            continue
        sub_c = C[y0:y1, x0:x1]
        contrast = float(np.linalg.norm(sub_c[comp].mean(0) - sub_c[ring][upper].mean(0)))
        broken = float(brk[y0:y1, x0:x1][comp].mean())
        if contrast < SLIT_CONTRAST and broken < 0.3:
            continue
        ks, cnt = np.unique(shown, return_counts=True)
        ups, ucnt = np.unique(own[upper], return_counts=True)
        gaps |= lab == i
        out.append({"kind": "gap", "box": [x0, y0, x1 - x0, y1 - y0], "mask": (lab == i), "area": area, "width": round(width, 1),
                    "enclosed": round(enc, 2), "contrast": round(contrast, 1), "broken": broken >= 0.3, "shows": [names.get(int(k), str(k)) for k in ks[np.argsort(-cnt)]],
                    "between": [names.get(int(k), str(k)) for k in ups[np.argsort(-ucnt)]], "tex": _texbox(lab == i, ids, u, v),
                    "parts": sorted({int(k) for k in ups})})
    # 2. ふちの線がない: 線のないふちのうち、まっすぐのときは線のないふちでなかった所
    ll = edge_lineless(fr)
    if ll.any():
        was = _texel_lookup(R.ll, ids, u, v, False)
        new = ll & ~was
        grown = ndimage.binary_dilation(new, iterations=2)
        lab, n = ndimage.label(grown, structure=np.ones((3, 3)))
        for i, sl in enumerate(ndimage.find_objects(lab), 1):
            if sl is None:
                continue
            m = (lab == i) & new
            cnt = int(m.sum())
            hid = int((m & hidden).sum())
            if cnt < (EDGE_MIN_HIDDEN if hid * 2 >= cnt else EDGE_MIN):
                continue
            ks, kc = np.unique(ids[m], return_counts=True)
            # となり（下）の部品
            dil = ndimage.binary_dilation(m, iterations=2) & ~np.isin(ids, ks)
            below = ids[dil & (ids < ks.max())]
            bs, bc = np.unique(below, return_counts=True) if len(below) else (np.array([], int), np.array([], int))
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            bl = dil & (ids < ks.max())
            con = float(np.linalg.norm(C[m].mean(0) - C[bl].mean(0))) if bl.any() else 0.0
            out.append({"kind": "edge", "box": [x0, y0, x1 - x0, y1 - y0], "mask": m, "area": cnt, "hidden": hid * 2 >= cnt,
                        "contrast": round(con, 1), "tex": _texbox(m, ids, u, v),
                        "of": [names.get(int(k), str(k)) for k in ks[np.argsort(-kc)]],
                        "next": [names.get(int(k), str(k)) for k in bs[np.argsort(-bc)]], "parts": sorted(int(k) for k in ks)})
    # 3. すき通る所の色の変わり: 部品の絵のすき通る所（影・房のすきま。ふちのにじみは見ない）の下の面が替わって、色が変わる
    if semi.any():
        inner = _texel_lookup(R.inner, ida, ua, va, False) if R.inner else np.zeros(ids.shape, bool)
        hit = semi & inner & np.isfinite(de) & (de > COLOR_DE) & (surf_changed | sus) & ~gaps
        hit = ndimage.binary_opening(hit, structure=np.ones((2, 2)))
        lab, n = ndimage.label(hit, structure=np.ones((3, 3)))
        for i, sl in enumerate(ndimage.find_objects(lab), 1):
            if sl is None:
                continue
            m = lab == i
            area = int(m.sum())
            if area < COLOR_AREA:
                continue
            ks, kc = np.unique(ida[m], return_counts=True)
            now, nc = np.unique(ids[m], return_counts=True)
            was = before[m]
            ws, wc = np.unique(was[was >= 0], return_counts=True) if (was >= 0).any() else (np.array([], int), np.array([], int))
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            out.append({"kind": "color", "box": [x0, y0, x1 - x0, y1 - y0], "mask": m, "area": area,
                        "de": round(float(de[m].max()), 1), "of": [names.get(int(k), str(k)) for k in ks[np.argsort(-kc)]],
                        "tex": _texbox(m, ida, ua, va),
                        "under_now": [names.get(int(k), str(k)) for k in now[np.argsort(-nc)]],
                        "under_rest": [names.get(int(k), str(k)) for k in ws[np.argsort(-wc)]], "parts": sorted(int(k) for k in ks)})
    return out


def _near(a, b, d) -> bool:
    return a[0] < b[2] + d and b[0] < a[2] + d and a[1] < b[3] + d and b[1] < a[3] + d


def merge_spots(findings: list[dict]) -> list[dict]:
    """場所ごとにまとめる。同じ種類で、部品の絵の中の同じ所（同じ部品の MERGE px 以内）。絵の中の場所がなければ、同じ部品で画面の MERGE px 以内。
    ポーズで首の傾きが違うと画面の場所は動くが、絵の中の場所は動かない。"""
    n = len(findings)
    up = list(range(n))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i

    def scr(f):
        x, y, w, h = f["box"]
        return [x, y, x + w, y + h]

    for i in range(n):
        a = findings[i]
        for j in range(i + 1, n):
            b = findings[j]
            if a["kind"] != b["kind"]:
                continue
            ta, tb = a.get("tex"), b.get("tex")
            same = (ta[0] == tb[0] and _near(ta[1:], tb[1:], MERGE)) if (ta and tb) else \
                (bool(set(a["parts"]) & set(b["parts"])) and _near(scr(a), scr(b), MERGE))
            if same:
                up[root(i)] = root(j)
    groups = {}
    for i, f in enumerate(findings):
        groups.setdefault(root(i), []).append(f)
    spots = []
    for fs in groups.values():
        w = max(fs, key=severity)
        spots.append({"kind": w["kind"], "parts": sorted({p for f in fs for p in f["parts"]}), "n": len(fs),
                      "poses": [f["pose"] for f in fs], "worst": w})
    return spots


def revealed(fr: dict, R: "Rest") -> np.ndarray:
    """まっすぐのときは隠れていた部品の画素が見えている所（幅 4 px より細いふちのずれは除く）。"""
    ids, u, v = fr["o"]
    hid = (ids > 0) & ~_texel_lookup(R.vis, ids, u, v, False)
    return ndimage.binary_opening(hid, iterations=2)


def severity(f: dict) -> float:
    """並べる順（大きいほど先）。ふちの線は、隠れていた所のふちを先に、両がわの色の差 × 長さで。"""
    if f["kind"] == "edge":
        return (1000 if f.get("hidden") else 0) + f["area"] * f.get("contrast", 60) / 100
    return f["area"]


def describe(f: dict) -> str:
    if f["kind"] == "reveal":
        return (f"隠れていた所が見える: {f['of'][0]} の、まっすぐのときは隠れていた所（幅 {f['width']:g} px、全部で {f['area']} 画素）。"
                "線・筋・形が見えている所から続いているかを、絵で確かめる")
    if f["kind"] == "gap":
        b = "・".join(f["between"][:3])
        bk = "。のぞく所は、隠れていた所の色がまわりと続いていない" if f.get("broken") else ""
        return f"すきま: {b} のあいだから {'・'.join(f['shows'][:2])} がのぞく（幅 {f['width']:g} px、{f['area']} 画素{bk}）"
    if f["kind"] == "edge":
        nx = "・".join(f["next"][:2]) or "？"
        hd = "、まっすぐのときは隠れていた所" if f.get("hidden") else ""
        return f"ふちの線がない: {'・'.join(f['of'][:2])} のふち（となりは {nx}{hd}）{f['area']} 画素"
    ur = "・".join(f["under_rest"][:2]) or "？"
    un = "・".join(f["under_now"][:2]) or "？"
    return f"すき通る所の色が変わる: {'・'.join(f['of'][:2])} の下が {ur} → {un}（色の差 最大 {f['de']:g}、{f['area']} 画素）"


# ---------- 絵にする ----------

def _font(size):
    for f in ("C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothM.ttc", "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc",
              "/System/Library/Fonts/Hiragino Sans GB.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"):
        if Path(f).is_file():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


FT, FS, FB = _font(26), _font(21), _font(34)


def part_colors(fr: dict, slot_of: dict) -> np.ndarray:
    """部品ごとに色を分けた写し（絵の明るさを残す。すき通る所は上の部品の色を半分重ねる）。"""
    ids = fr["o"][0]
    ida = fr["a"][0]
    lum = _lum(fr["C"].astype(np.float32))[..., None] / 255.0
    out = np.full(fr["C"].shape, 245.0, np.float32)
    k_all = set(np.unique(ids)) | set(np.unique(ida))
    for k in k_all:
        if k == 0:
            continue
        col = np.array(PALETTE.get(slot_of.get(int(k)), (150, 150, 150)), np.float32)
        m = ids == k
        out[m] = (col * (0.35 + 0.65 * lum[m]))
    semi = (ida > 0) & (ida != ids)
    for k in np.unique(ida[semi]):
        col = np.array(PALETTE.get(slot_of.get(int(k)), (150, 150, 150)), np.float32)
        m = semi & (ida == k)
        out[m] = out[m] * 0.5 + col * 0.5
    return out.clip(0, 255).astype(np.uint8)


def _outline(mask):
    return mask & ~ndimage.binary_erosion(mask, iterations=1)


def spot_panels(fr, colors, f, scale_to=520, pad=40):
    x, y, w, h = f["box"]
    s = max(w, h) + 2 * pad
    s = max(s, 120)
    cx, cy = x + w // 2, y + h // 2
    H, W = fr["C"].shape[:2]
    x0, y0 = int(np.clip(cx - s // 2, 0, max(0, W - s))), int(np.clip(cy - s // 2, 0, max(0, H - s)))
    x1, y1 = min(W, x0 + s), min(H, y0 + s)
    k = scale_to / max(x1 - x0, y1 - y0)
    tiles = []
    for img in (fr["C"], colors):
        t = Image.fromarray(img[y0:y1, x0:x1]).resize((round((x1 - x0) * k), round((y1 - y0) * k)), Image.NEAREST)
        m = Image.fromarray((_outline(ndimage.binary_dilation(f["mask"][y0:y1, x0:x1], iterations=2)) * 255).astype(np.uint8))
        m = m.resize(t.size, Image.NEAREST)
        m = Image.fromarray(ndimage.binary_dilation(np.asarray(m) > 0, iterations=max(1, round(k / 2))).astype(np.uint8) * 255)
        t.paste(Image.new("RGB", t.size, KIND_COL[f["kind"]]), (0, 0), m)
        tiles.append(t)
    return tiles, k


def _wrap(d, text, font, width):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) > width:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def pose_sheet(fr, finds, label, colors, origin, out: Path, maxspots=6):
    """1 つのポーズの絵（スマホで見られる縦長）。上に全体と枠、下に見つかった所を 2 枚ずつ大きく、最後に一覧。"""
    Wd = 1080
    full = Image.fromarray(fr["C"])
    k = min(Wd / full.width, 900 / full.height)
    full = full.resize((round(full.width * k), round(full.height * k)), Image.LANCZOS)
    d = ImageDraw.Draw(full)
    for i, f in enumerate(finds, 1):
        x, y, w, h = f["box"]
        d.rectangle([x * k - 6, y * k - 6, (x + w) * k + 6, (y + h) * k + 6], outline=KIND_COL[f["kind"]], width=3)
        d.text((x * k - 6, y * k - 34), str(i), font=FB, fill=KIND_COL[f["kind"]], stroke_width=3, stroke_fill=(0, 0, 0))
    blocks = []
    for i, f in enumerate(finds[:maxspots], 1):
        (a, b), kk = spot_panels(fr, colors, f)
        blk = Image.new("RGB", (Wd, a.height + 70), (24, 24, 28))
        dd = ImageDraw.Draw(blk)
        x, y = f["box"][0] + origin[0], f["box"][1] + origin[1]
        dd.text((12, 6), f"{i}. {KIND_JA[f['kind']]}（紙の {x},{y} あたり、{kk:.1f} 倍）", font=FT, fill=KIND_COL[f["kind"]])
        dd.text((12, 38), "左: 描いた絵　右: 部品ごとの色", font=FS, fill=(190, 190, 190))
        blk.paste(a, (12, 66))
        blk.paste(b, (Wd - 12 - b.width, 66))
        blocks.append(blk)
    tmp = Image.new("RGB", (Wd, 10))
    dd = ImageDraw.Draw(tmp)
    lines = []
    for i, f in enumerate(finds, 1):
        lines += _wrap(dd, f"{i}. {describe(f)}", FS, Wd - 30)
    head = _wrap(dd, label, FT, Wd - 30)
    Hh = 20 + 34 * len(head) + 10 + full.height + 10 + sum(b.height + 10 for b in blocks) + 30 * len(lines) + 30
    S = Image.new("RGB", (Wd, Hh), (24, 24, 28))
    dd = ImageDraw.Draw(S)
    y = 14
    for L in head:
        dd.text((15, y), L, font=FT, fill=(255, 255, 255))
        y += 34
    y += 10
    S.paste(full, ((Wd - full.width) // 2, y))
    y += full.height + 10
    for b in blocks:
        S.paste(b, (0, y))
        y += b.height + 10
    for L in lines:
        dd.text((15, y), L, font=FS, fill=(230, 230, 230))
        y += 30
    out.parent.mkdir(parents=True, exist_ok=True)
    S.save(out)


# ---------- 走らせる ----------

def part_info(S: Path, parts: list, who: str):
    """撮影台の部品の一覧から、番号ごとの表示の名前・型の部品の名前（slot）・絵の大きさ・すき通る所（inner_semi）。"""
    pre = f"{who}_"
    names, slot = {0: "背景"}, {}
    for p in parts:
        if p["base"]:
            names[p["id"]] = "セル（部品の外）"
            continue
        nm = p["name"][len(pre):] if p["name"].startswith(pre) else p["name"]
        sl = nm.split("_", 1)[1] if nm.startswith("t") and "_" in nm and nm.split("_", 1)[1] in NAMES else nm
        slot[p["id"]] = sl
        names[p["id"]] = NAMES.get(sl, sl)
    sizes = {p["id"]: (max(1, p["w"]), max(1, p["h"])) for p in parts}
    tex = {}
    for p in parts:   # 部品の絵（差し替えのある顔の部品は 1 枚に決まらないので読まない）
        f = S / "art" / "cels" / f"{p['name']}.png"
        if not p["base"] and f.is_file():
            a = np.asarray(Image.open(f).convert("RGBA"))
            if a.shape[:2] == (p["h"], p["w"]):
                tex[p["id"]] = a
    return names, slot, sizes, inner_semi(S, parts, slot), tex


def inner_semi(S: Path, parts: list, slot: dict) -> dict:
    """部品の絵（場面の art/cels）の、すき通る所のうち、透明な所から RIM px より内側（影・房のすきま。ふちのにじみでない所）。
    顔の部品は見ない（差し替えの絵の、どれが出ているかが分からないので）。"""
    out = {}
    for p in parts:
        if p["base"] or slot.get(p["id"]) in FACE:
            continue
        f = S / "art" / "cels" / f"{p['name']}.png"
        if not f.is_file():
            continue
        a = np.asarray(Image.open(f).convert("RGBA"))[..., 3]
        if a.shape != (p["h"], p["w"]):
            continue
        semi = (a >= 5) & (a < 235)
        if not semi.any():
            continue
        far = ndimage.distance_transform_edt(a >= 5) > RIM
        out[p["id"]] = semi & far
    return out


def plan_poses(cels, R, cast, lag, steps, springs, tilt_over=None):
    """置くポーズの並び: (名前, pose（stage.check.pose に渡す）)。"""
    tmax = tilt_over if tilt_over is not None else max(abs(R["tilt_pos"][0]), abs(R["tilt_neg"][0]))
    L = lag   # ばねの骨ごとの遅れ（度）
    lags = [("遅れなし", {})]
    if springs and any(L.get(s) for s in springs):
        lags += [("髪の遅れ 全部 +", {s: {"rot": L[s]} for s in springs}),
                 ("髪の遅れ 全部 -", {s: {"rot": -L[s]} for s in springs})]
        bang = [s for s in springs if "bang" in s]
        if bang and len(springs) > 1:
            lags += [("髪の遅れ 前髪 +・ほか -", {s: {"rot": L[s] if s in bang else -L[s]} for s in springs}),
                     ("髪の遅れ 前髪 -・ほか +", {s: {"rot": -L[s] if s in bang else L[s]} for s in springs})]
    out = []
    for cel in cels:
        for i in range(1, steps + 1):
            for sgn in (1, -1):
                t = sgn * tmax * i / steps
                for ln, lg in lags:
                    out.append((cel, f"首を{'右' if sgn > 0 else '左'}へ {abs(t):.1f} 度・{ln}", {"tilt": t}, lg))
        for key, nm in (("nod_pos", "うつむき"), ("nod_neg", "見上げ")):
            nv = R[key][0]
            if abs(nv) > 0.05:
                for ln, lg in lags[:3]:
                    out.append((cel, f"{nm}（{nv:+.2f}）・{ln}", {"nod": nv}, lg))
        tv = R["turn"][0]
        if tv > 0.05:
            for sgn in (1, -1):
                for ln, lg in lags[:3]:
                    out.append((cel, f"首を横に振る（{'右' if sgn > 0 else '左'}へ {tv:.2f}）・{ln}", {"turn": sgn * tv}, lg))
    return out, tmax


def run(box: str, out: str | None = None, sets=None, uses=None, lag: float = LAG, steps: int = STEPS,
        tilt: float | None = None, turn: bool = True, keep: bool = False) -> int:
    from playwright.sync_api import sync_playwright
    t_start = time.time()
    B = Box(box)
    use = parse_uses(uses, B.dir)
    if "chara.json" in use:   # chara.json そのものを、前の写しなどにする（調べる場面の中だけ）
        B.c = json.loads(use["chara.json"].read_text(encoding="utf-8"))
        B.who = B.c["who"]
    B.c = copy.deepcopy(B.c)
    changed = apply_sets(B.c, sets)
    O = Path(out).resolve() if out else B.dir / "checks" / "chara_check"
    O.mkdir(parents=True, exist_ok=True)
    for f in list(O.glob("poses/*.png")) + [O / "summary.png", O / "report.json"]:   # 前の結果を消す（このコマンドが書いたものだけ）
        if f.is_file():
            f.unlink()
    who = B.who
    print(f"  {B.c.get('display', who)}（{B.dir}）を調べます → {O}")
    for c in changed:
        print(f"    値を替えた（調べる場面の中だけ）: {c}")
    for k, v in use.items():
        print(f"    絵を替えた（調べる場面の中だけ）: {k} ← {v}")
    # 動きの大きさ
    cast0 = build(B, lambda f: f)["cast"]
    R = motion_range(who, cast0)
    K = R["scale"]
    print(f"    首の傾きのいちばん大きい所: 右へ {R['tilt_pos'][0]:.2f} 度（{R['tilt_pos'][1]}）、左へ {R['tilt_neg'][0]:.2f} 度"
          f"（体の動きの大きさ 姿勢 {K['pose']:g} 倍・体の型 {K['beat']:g} 倍、強さ 1）")
    motion = None
    if turn and R["yaw"][1] and B.c.get("poses", {}).get("turnL2") is not None:
        m, a = R["yaw"][1], R["tilt_act"]
        motion = {"mood": [[0, "ふつう"], [0.6, m], [3.4, "ふつう"]], "acts": [[0.6, a]] if a else [], "tail": 5.6, "name": f"{m}＋{a}"}
    S = O / "_scene"
    print("    調べる場面を作っています（celkit art）…", flush=True)
    info = make_scene(B, S, use, motion)
    view = info["view"]
    springs = [b["name"] for b in info["layer"]["rig"]["bones"] if b.get("spring") or b.get("follow")]
    plain = [b["name"] for b in info["layer"]["rig"]["bones"] if not (b.get("spring") or b.get("follow"))]
    head_bone = next((b["name"] for b in info["layer"]["rig"]["bones"] if str(b.get("sheet", "")).endswith(".head")), "mood_head")
    follow_of = {}   # ばねの骨 → 1 つ目のついていく骨（調べる口の lag を足す骨）
    for b in info["layer"]["rig"]["bones"]:
        L = b.get("spring") or b.get("follow")
        if L:
            fb = L.get("bone")
            follow_of[b["name"]] = fb if isinstance(fb, str) else (fb or [None])[0]
    cels = [p for _, p in sorted((abs(B.T["poses"][p]["yaw"]), p) for p in B.face_poses())]
    lags = {s: lag for s in springs}
    poses, tmax = plan_poses(cels, R, info["cast"], lags, steps, springs, tilt)
    report = {"box": str(B.dir), "who": who, "sets": changed, "uses": {k: str(v) for k, v in use.items()},
              "tiltMax": tmax, "range": {k: v for k, v in R.items() if k != "scale"}, "scale": K, "lag": lag,
              "poses": [], "motion": None}
    findings = []
    reveals = {}   # 型の部品の名前 → 隠れていた所がいちばん大きく見えるポーズ（絵で確かめる欄）
    with sync_playwright() as pw:
        st = Stage(S, info["size"], pw)
        try:
            pid = {p["id"]: p for p in st.parts}
            names, slot, sizes, inner, tex = part_info(S, st.parts, who)
            base_bones = {b: {} for b in plain}
            # まっすぐのときの絵と、見る範囲（部品のある所 + まわり 80 px）
            rests, crop = {}, None
            full = [0, 0, st.W, st.H]
            for cel in cels:
                st.pose({"bones": dict(base_bones), "lag": {}, "cel": cel})
                st.seek(0)
                ids, _, _ = st.codes(THR_ANY, full)
                m = np.isin(ids, [k for k, p in pid.items() if not p["base"]])
                ys, xs = np.nonzero(m)
                bb = [xs.min(), ys.min(), xs.max(), ys.max()] if len(xs) else [0, 0, st.W - 1, st.H - 1]
                crop = bb if crop is None else [min(crop[0], bb[0]), min(crop[1], bb[1]), max(crop[2], bb[2]), max(crop[3], bb[3])]
            x0, y0 = max(0, int(crop[0]) - 80), max(0, int(crop[1]) - 80)
            x1, y1 = min(st.W, int(crop[2]) + 81), min(st.H, int(crop[3]) + 81)
            crop = [x0, y0, x1 - x0, y1 - y0]
            origin = (x0 + view[0], y0 + view[1])
            for cel in cels:
                st.pose({"bones": dict(base_bones), "lag": {}, "cel": cel})
                st.seek(0)
                fr = st.frame(crop)
                rests[cel] = (fr, Rest(fr, sizes, slot, inner, tex))
            # 向きを変えはじめ（本物の動きのタイムシート）
            if motion:
                st.pose(None)
                fps = 24
                ts = [round(f / fps, 4) for f in range(int(0.5 * fps), int(motion["tail"] * fps), 2)]
                mrec = {"name": motion["name"], "frames": [], "lagMax": 0.0, "lagBones": {}}
                prev_cel = None
                print(f"    向きを変えはじめ（{motion['name']}、本物の動き、{len(ts)} コマ）", flush=True)
                for t in ts:
                    st.seek(t)
                    vis = st.visible()
                    cel = next((v.split(":", 1)[1] for v in vis if ":" in v and v.split(":", 1)[1] in rests), cels[0])
                    bs = st.bones(t)
                    lagmax = 0.0
                    for bn in springs:   # ばねの骨の遅れ（1 つ目のついていく骨との回りの差。調べる口の lag と同じ量）
                        v = bs.get(bn) or {}
                        x = v.get(follow_of[bn])
                        if x and "P0" in x:
                            d = abs(x["P1"]["rot"] - x["P0"]["rot"])
                            mrec["lagBones"][bn] = round(max(mrec["lagBones"].get(bn, 0.0), d), 2)
                            lagmax = max(lagmax, d)
                    mrec["lagMax"] = max(mrec["lagMax"], lagmax)
                    fr = st.frame(crop)
                    fs = find(fr, rests[cel][1], names)
                    hb = bs.get(head_bone, {})
                    lab = (f"向きを変えはじめ {t:.2f} 秒（{motion['name']}）・絵 {'正面' if cel == 'front' else cel}・首 {hb.get('rot', 0):+.1f} 度"
                           f"・髪の遅れ 最大 {lagmax:.1f} 度")
                    mrec["frames"].append({"t": t, "cel": cel, "head": hb, "lagMax": round(lagmax, 2), "found": len(fs)})
                    if fs:
                        fs.sort(key=lambda f: ({"gap": 0, "color": 1, "edge": 2}[f["kind"]], -severity(f)))
                        sheet = O / "poses" / f"turn_{t:05.2f}.png"
                        pose_sheet(fr, fs, lab, part_colors(fr, slot), origin, sheet)
                        mrec["frames"][-1]["sheet"] = str(sheet.relative_to(O))
                        mrec["frames"][-1]["finds"] = [describe(f) for f in fs]
                        for f in fs:
                            findings.append({**f, "pose": lab, "pose_i": f"turn {t:.2f}", "sheet": str(sheet.relative_to(O)), "fr": fr})
                    if cel != prev_cel:
                        print(f"      {t:.2f} 秒 から 絵 {cel}", flush=True)
                        prev_cel = cel
                lb = "・".join(f"{NAMES_BONE.get(k, k)} {v:.1f}" for k, v in mrec["lagBones"].items())
                print(f"      見つかったコマ {sum(1 for x in mrec['frames'] if x['found'])}/{len(ts)}、髪の遅れ（本物のばね）は最大 {lb} 度", flush=True)
                report["motion"] = mrec
                for k, v in mrec["lagBones"].items():   # 置くポーズの髪の遅れは、本物の動きで測った遅れまで広げる
                    lags[k] = max(lags.get(k, lag), round(v, 1))
            poses, tmax = plan_poses(cels, R, info["cast"], lags, steps, springs, tilt)
            report["poses_planned"] = len(poses)
            report["lags"] = lags

            lgs = "・".join(f"{NAMES_BONE.get(k, k)} {v:g}" for k, v in lags.items())
            print(f"    置くポーズ {len(poses)}（絵 {'・'.join(cels)}、首は左右 {tmax:.1f} 度まで {steps} 段、髪の遅れ ±（{lgs}）度）", flush=True)
            for i, (cel, label, hv, lg) in enumerate(poses, 1):
                bones = dict(base_bones)
                bones[head_bone] = head_of(info["cast"], **hv)
                st.pose({"bones": bones, "lag": lg, "cel": cel})
                st.seek(0)
                fr = st.frame(crop)
                fs = find(fr, rests[cel][1], names)
                lab = f"{'正面' if cel == 'front' else cel}・{label}"
                rec = {"i": i, "cel": cel, "label": lab, "head": bones[head_bone], "lag": lg, "found": len(fs)}
                hid = revealed(fr, rests[cel][1])
                ids_now = fr["o"][0]
                for k, sl in slot.items():
                    if sl in FACE:
                        continue
                    m = hid & (ids_now == k)
                    a_ = int(m.sum())
                    if a_ < REVEAL_MIN:
                        continue
                    # いちばん幅の広い所（塗っただけの帯や切り口は、幅のある所で目立つ。ふちに沿った細い所は、すきまとふちの線で見る）
                    dt = ndimage.distance_transform_edt(m)
                    wd = 2.0 * float(dt.max())
                    if wd > reveals.get(sl, {"width": 0})["width"]:
                        cy, cx = np.unravel_index(int(np.argmax(dt)), dt.shape)
                        r = max(50, int(wd * 2))
                        reveals[sl] = {"kind": "reveal", "box": [int(cx) - r, int(cy) - r, 2 * r, 2 * r], "mask": m, "area": a_,
                                       "width": round(wd, 1), "of": [names.get(k, sl)], "parts": [k], "pose": lab, "fr": fr}
                report["poses"].append(rec)
                if fs:
                    fs.sort(key=lambda f: ({"gap": 0, "color": 1, "edge": 2}[f["kind"]], -severity(f)))
                    sheet = O / "poses" / f"{i:03d}_{cel}.png"
                    pose_sheet(fr, fs, lab, part_colors(fr, slot), origin, sheet)
                    rec["sheet"] = str(sheet.relative_to(O))
                    rec["finds"] = [describe(f) for f in fs]
                    for f in fs:
                        findings.append({**f, "pose": lab, "pose_i": i, "sheet": rec["sheet"], "fr": fr})
                print(f"    {i:3d}/{len(poses)} {lab}: {len(fs) or 'なし'}", flush=True)
        finally:
            st.close()
    spots = merge_spots(findings)
    reveals = sorted(reveals.values(), key=lambda f: -f["width"])
    report["reveals"] = [{"part": f["of"][0], "width": f["width"], "area": f["area"], "pose": f["pose"],
                          "where": [f["box"][0] + origin[0], f["box"][1] + origin[1]]} for f in reveals]
    spots.sort(key=lambda s: ({"gap": 0, "color": 1, "edge": 2}[s["kind"]], -severity(s["worst"])))
    report["spots"] = [{"kind": KIND_JA[s["kind"]], "what": describe(s["worst"]), "where": [s["worst"]["box"][0] + origin[0], s["worst"]["box"][1] + origin[1]],
                        "poses": s["n"], "worst": s["worst"]["pose"], "sheet": s["worst"]["sheet"], "all": s["poses"]} for s in spots]
    report["seconds"] = round(time.time() - t_start, 1)
    summary_sheet(B, report, spots, slot, O / "summary.png", origin, tmax, lag, steps, len(poses), reveals)
    save_json(O / "report.json", report)
    if not keep:
        shutil.rmtree(S, ignore_errors=True)
    cnt = "・".join(f"{KIND_JA[k]} {sum(1 for s in spots if s['kind'] == k)}" for k in KIND_JA)
    print(f"  場所 {len(spots)} か所（{cnt}）"
          f" → {O / 'summary.png'}（{report['seconds']:.0f} 秒）")
    return 1 if spots else 0


def summary_sheet(B, report, spots, slot, out: Path, origin, tmax, lag, steps, npose, reveals=()):
    """まとめの絵: 調べた動きの大きさ、見つかった場所ごとに、いちばんひどいポーズの所を大きく。"""
    Wd = 1080
    tmp = ImageDraw.Draw(Image.new("RGB", (Wd, 10)))
    head = [f"{B.c.get('display', B.who)} の部品の点検（python -m celkit chara check）"]
    info = [f"首の傾き: 左右 {tmax:.1f} 度まで {steps} 段（辞書から: 右 {report['range']['tilt_pos'][0]:.1f} 度 = {report['range']['tilt_pos'][1]}）",
            "髪の遅れ: ±（" + "・".join(f"{NAMES_BONE.get(k, k)} {v:g}" for k, v in (report.get("lags") or {}).items()) + f"）度。ポーズ {npose}" + (f"、向きを変えはじめ {len(report['motion']['frames'])} コマ（{report['motion']['name']}、本物のばねの遅れは最大 {report['motion']['lagMax']:.1f} 度）" if report.get("motion") else "")]
    for c in report["sets"]:
        info.append(f"値を替えた: {c}")
    for k, v in report["uses"].items():
        info.append(f"絵を替えた: {k}")
    if not spots:
        info.append("見つかった所: なし")
    else:
        info.append("見つかった所: " + "、".join(f"{KIND_JA[k]} {sum(1 for s in spots if s['kind'] == k)} か所" for k in KIND_JA if any(s['kind'] == k for s in spots))
                    + "（種類ごとに大きい順に 5 つまで。全部は report.json と poses/）")
    lines = []
    for L in info:
        lines += _wrap(tmp, L, FS, Wd - 30)
    blocks = []
    shown = [s for k in KIND_JA for s in [x for x in spots if x["kind"] == k][:5]]
    for i, s in enumerate(shown, 1):
        f = s["worst"]
        fr = f["fr"]
        (a, b), kk = spot_panels(fr, part_colors(fr, slot), f, scale_to=500)
        txt = _wrap(tmp, f"{i}. {describe(f)}", FS, Wd - 30) + _wrap(tmp, f"出たポーズ {s['n']}。いちばん大きいのは: {f['pose']}（{f['sheet']}）", FS, Wd - 30)
        blk = Image.new("RGB", (Wd, a.height + 20 + 30 * len(txt) + 10), (24, 24, 28))
        dd = ImageDraw.Draw(blk)
        y = 6
        for L in txt:
            dd.text((12, y), L, font=FS, fill=KIND_COL[f["kind"]] if L.startswith(f"{i}.") else (220, 220, 220))
            y += 30
        blk.paste(a, (12, y + 6))
        blk.paste(b, (Wd - 12 - b.width, y + 6))
        blocks.append(blk)
    # 絵で確かめる欄: 部品ごとに、隠れていた所がいちばん大きく見えるポーズ（こわれているかは道具では決めない。終わりの値には数えない）
    if reveals:
        cap = _wrap(tmp, "絵で確かめる所: 部品ごとに、まっすぐのときは隠れていた所がいちばん大きく見えるポーズ（白い線の中）。"
                         "塗っただけの帯・切り口・形の続かない所がないかを目で見る。終わりの値には数えない", FS, Wd - 30)
        blk = Image.new("RGB", (Wd, 30 * len(cap) + 16), (24, 24, 28))
        dd = ImageDraw.Draw(blk)
        for j, L in enumerate(cap):
            dd.text((12, 8 + 30 * j), L, font=FS, fill=(255, 255, 255))
        blocks.append(blk)
    for j, f in enumerate(reveals, 1):
        fr = f["fr"]
        (a, b), kk = spot_panels(fr, part_colors(fr, slot), f, scale_to=500)
        txt = _wrap(tmp, f"見{j}. {describe(f)}", FS, Wd - 30) + _wrap(tmp, f"ポーズ: {f['pose']}", FS, Wd - 30)
        blk = Image.new("RGB", (Wd, a.height + 20 + 30 * len(txt) + 10), (24, 24, 28))
        dd = ImageDraw.Draw(blk)
        y = 6
        for L in txt:
            dd.text((12, y), L, font=FS, fill=(255, 255, 255) if L.startswith(f"見{j}.") else (220, 220, 220))
            y += 30
        blk.paste(a, (12, y + 6))
        blk.paste(b, (Wd - 12 - b.width, y + 6))
        blocks.append(blk)
    legend_h = 40
    Hh = 20 + 40 * len(head) + 30 * len(lines) + legend_h + 20 + sum(b.height + 12 for b in blocks) + 20
    S = Image.new("RGB", (Wd, Hh), (24, 24, 28))
    d = ImageDraw.Draw(S)
    y = 14
    for L in head:
        d.text((15, y), L, font=FB, fill=(255, 255, 255))
        y += 40
    for L in lines:
        d.text((15, y), L, font=FS, fill=(230, 230, 230))
        y += 30
    x = 15
    for sl, nm in NAMES.items():
        if sl not in set(slot.values()):
            continue
        d.rectangle([x, y + 8, x + 22, y + 30], fill=PALETTE[sl])
        d.text((x + 28, y + 4), nm, font=FS, fill=(230, 230, 230))
        x += 40 + int(d.textlength(nm, font=FS))
        if x > Wd - 150:
            x = 15
            y += 32
    y += legend_h
    for b in blocks:
        S.paste(b, (0, y))
        y += b.height + 12
    S = S.crop((0, 0, Wd, min(Hh, y + 20)))
    S.save(out)


def main(a) -> None:
    sys.exit(run(a.box, out=a.out, sets=a.set, uses=a.use, lag=a.lag, steps=a.steps, tilt=a.tilt, turn=not a.no_turn, keep=a.keep))
