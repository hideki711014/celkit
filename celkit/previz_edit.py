"""撮影と編集（`celkit previz <場面> --edit`）

描いた絵（原画・中割り）を「露出の表」（どの絵を何コマ見せるか）で並べ、背景の写し（previz --bg）に重ねて、
画面動・心の中・白コマ・光の輪・提灯の灯り・手前の物を入れ、カットをつないだ 1 本にする。お金はかからない（コードだけ）。
同じ絵で時間の組み方を変えた案（try）を、並べて見比べる動画も作る（技術①: 時間の伸び縮みを編集で決める）。

art.json の previz.edit:
  "film": ["c1", "c2", "c3", "c4"],             つなぐ順。previz の cuts の名前か、層を流すカット（下の follow）
  "cuts": {
    "c1": {"follow": "c1_paint"},                層を流すカット（bg/<名前>_follow.json）を等倍・ブレつきで書き出す
    "c3": {
      "sheet": "k01 3, f003 3, obake 1, 白 1, k05 7, tA/tB 2 54",
          露出の表。「絵 コマ数」をカンマで並べる。絵はカットの名前を省いた名前（k01 = c3k01、f003 = c3f003、obake = c3obake）。
          「白 1」は白コマ、「黒 1」は黒コマ。「tA/tB 2 54」は 2 枚を 2 コマずつ交互に、合わせて 54 コマ。コマ数の合計がカットの長さになる
      "src": {"obake": 22},
          描いたプリビズのコマが名前から分からない絵の、元のコマ。書かなければ、名前の頭が同じ原画（k02tA → k02）のコマ。
          カメラが動くカットでは、絵を止めても、元のコマのカメラから今のカメラへ、人形の写り方に合わせて動かす（大きさと位置）
      "finish": false,
          人物の色・ふちの光・床の影。previz.finish（celkit/previz_finish.py の先頭）を書いた場面では、2 人目からの人も入れて、どのカットにも入る。
          false ならこのカットには入れない。{"tint": {"amount": 0.4}} のように書けば、このカットだけ、そこを替える。true なら、previz.finish がなくても入れる
      "motion": "src/previz/motion_old.json",
          書けば、絵を動かす人形の関節を、その動きの数から取る（art/ からの場所）。プリビズの人形をあとで直したとき、
          直す前の人形から描いたカットの絵を、描いたときの関節のまま置くため（書かなければ src/previz/motion.json）
      "fx": [...],                                撮影の効果（下）
      "sfx": [{"at": "k05", "file": "builtin:taiko", "gain": 1.0}],  音（celkit/sfx.py の builtin か、場面フォルダの音声）
          音声ファイルには start・dur・fade_in・fade_out・gain_db・env [[秒, dB]]・lowpass [[秒, Hz]] も書ける（48 kHz のステレオで混ぜる。_sfx_clip）。
          {"at": "steps", "file": "builtin:step", "gain": 0.8} は足音。previz の steps で歩かせた人の、足の着くコマごとに鳴る（強く着く足ほど大きく）
          "align": "voice" は声の立ち上がりを at のコマの頭に合わせる。"level": -20 は鳴っている所の大きさをそろえる。"loop": true は dur までくり返す
      "book": {"image": "src/draw/c3_desk.png", "at": 0, "arms": "src/draw/{}_arm.png", "arms_for": ["k01", "k02"]},
          主の人より手前にある机など（0〜255 の濃さか、1 色の地に「机だけ残して」描かせた絵。絵の台紙と同じ大きさ、at のコマのカメラ）。人はその後ろに入る。
          arms は、机の上に出す腕・手・持つ物の型（{} は人とカットのついた絵の名前。例 dancer_c3k01）。1 色の地に「腕だけ残して」描かせた絵でよい。
          arms_for は型のある絵（書かなければ全部の絵に要る）。体 → 机 → 腕 の順に重なる（celkit/film.py の先頭）
      "others": [{                                2 人目からの人。主の人（draw.name）の絵の上に重ねる
        "name": "adult",                          絵は art/src/draw/<name>_<カット><絵>.png（緑の上）
        "sheet": "k01 91, f091 2, f093 2, k02 5", その人の露出の表（主の表と同じコマ数）
        "src": {"k01": 84, "f091": 91},           どの絵も、描いたプリビズのコマ（カメラが動くカットでは、そのコマのカメラから今のカメラへ動かす）
        "keys": "src/previz/adult/k_c4/keys/keys.json",   絵の台紙の大きさとずれ（size・offset。2 倍の台紙でもよい）
        "motion": "src/previz/adult/motion.json",         その人の人形の関節（カメラの動きに合わせて動かすため）
        "book": {"image": "src/draw/adult_c4_book.png", "at": 84}
            その人より手前の背景（手すり・綱など。0〜255 の濃さ）。絵と同じ台紙の、at のコマのカメラで作る。その人の絵の濃さから引く。
            背景の写しはそのまま見えるので、手前の物は背景の絵のまま。arms・arms_for は上の book と同じ
      }]
          主の人より手前（カメラに近い）の人だけ。心の中（sink）・光の輪（ring）はこの人を見ない
    }
  },
  "light": {"at": [1.05, -0.2]}, "bloom": true,
      撮影の仕上げ（差し込む光・にじみ）。書いたときだけ入る。ここに書けば全部のカットに、cuts の中のカットに書けばそのカットに入り、
      カットに false と書けば、そのカットには入れない。try の案ごとにも書ける。書き方は celkit/optics.py の先頭
  "try": {"c3 組み方": {"cut": "c3", "variants": {"A 台本どおり": {}, "B タメを長く": {"sheet": "..."}}}}
      見比べる案。variants の中身で、カットの sheet・fx・sfx・src・finish・light・bloom を替える（"shake": "hand" は画面動の種類だけ替える）。
      try_<組>.mp4 に 2〜3 案と露出の表を 1 画面に並べ、案ごとの等倍 try_<組>_<案>.mp4（音つき）も作る

fx の at はカットの中のコマ番号か、露出の表の絵の名前（その絵が最初に出るコマ）。"k05+2" のように足せる。
  {"shake": "v" | "vh" | "hand", "at": "k05", "amp": 28, "frames": 12}
      画面動。最初のコマは下へ大きく、だんだん小さく。v は縦だけ、vh は縦が主で横を少し、hand は手ブレ風（縦横ふぞろい）。amp は 1920 幅の px
  {"lines": ["src/fx/lines_0.png", "src/fx/lines_1.png"], "center": [0.44, 0.4], "at": 2, "frames": 12, "every": 2}
      集中線。白の上に黒い線の絵（中心は絵の真ん中）を、center（見せたい所。画面の横・縦 0〜1）に合わせてかけ合わせ、every コマずつ替える
  {"nudge": true, "at": "k05", "dy": [0, 3, 5, 6, 6, 6, 3], "who": ["dancer", "adult"]}
      ずらし。そのコマから 1 コマずつ、人の絵だけを動かす（1920 幅の px、下が正。dx もある）。当たって沈む・溜める。who を書かなければ主の人
  {"invert": true, "at": 9, "frames": 8}
      反転（ネガ）
  {"sink": "#1b2240", "at": 24, "to": 36, "low": "#10152c"}
      心の中: 背景（写しと手前の層の提灯など）を一色に沈める。at から to までで変わり、あとは沈んだまま。low を書くと下へ向かってその色へ。
      "keep": 0.0〜1 で手前の層（太鼓）を残す割合（1 = 沈めない）。ともした提灯（lanterns）は背景の側なので、keep でも残らずに沈む
  {"ring": {"center": [x, y, z], "normal": [0, 1, 0], "r": [0.27, 1.4]}, "at": "k05", "frames": 9, "count": 2, "color": "#fff1cf"}
      光の輪: 場所の中の円（太鼓の面など）を写して広げ、消す。真ん中は数コマ光る。
      "style": "dust" で、線ではなく細かい光の粒を同じ速さで広げる（"n": 1 輪の粒の数、"size": [小, 大] px、"spread": 輪からの散らばり（半径の割合））。
      ring の { } の中に書くのは center・normal・r だけ。style・n・size・spread なども、at と同じ並び（外）に書く:
      {"ring": {"center": [x, y, z], "r": [0.27, 1.4]}, "at": "k05", "style": "dust", "n": 220, "size": [1, 2.6], "spread": 0.06}
      粒は、カメラから見て場所の形（"occluders": 名前のリスト、既定は太鼓と台）の陰になる所と、人物の絵より奥になる所では見せない
      "flash_at": [x, y] で、真ん中の光を、描いた絵の当たる所（画面の px、art.json の size の大きさで）に置く。カメラが止まったカットだけ。
      書かなければ輪の真ん中（3D）を写した所。3D の面の真ん中がカメラから太鼓の陰になるときや、描いた太鼓が 3D とずれるときに
     （光が太鼓の面より向こうから出ているように見えた）
  {"lift": ["yagura_cloth_1"], "raise": [[0, 0.18], [48, 0.18], [62, 0]]}
      場所の形の壁（wall）のうち、カメラと人物の間にあるときだけ、背景の写しのその所を人物の上に重ねる（足が幕の上に浮かないように）。
      raise は [コマ, m] の折れ線で、重ねる所の上のふちを上げる。描いた背景の壁が 3D より高いコマ（入れ子の寄りの絵など）で、絵の壁の上のふちに合わせる
  {"lanterns": {"center": [0, -0.6], "hits": ["k02", "k04"], "radius": [3, 6], "speed": 18, "rest_after": 30, "extra": ["nest_lant_r"]}}
      提灯をともす。場所の綱の玉（rope の beads）と、extra に書いた名前の円柱を提灯とし、center（m）からの近さの順に、
      hits の打つコマごとに radius[k] m までを、speed m/秒で外へ広げてともす。最後の打ちのあと rest_after コマで残りを全部ともす。
      カメラから見て場所の形（箱・壁・円柱）に隠れた提灯は光らせない
"""
from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import checks, effects as EF, optics
from .previz import cam_u, load_cfg, motion_index, shot_frames
from .previz_bg import _file_sig, douga_seq, follow_frames, front_path, need_plates, plate_path, push_start
from .render import Frames
from .util import (Steps, alpha_of, drop, hands, has_made, hex_rgb, in_turn, is_num, load_made, must_have, must_know, once, open_image, picked, print_of, read_kept,
                   save_made, unmark, write_json)
from .previz_finish import DEF, Look, cam_pose, cam_tb, finish_of, follow_add, tell_floor
from .previz_keys import tell_off, tell_sheets
from .previz_room import baked_ropes, rope_fix

WHITE, BLACK, COVER = EF.WHITE, EF.BLACK, EF.COVER


def _font(size: int):
    for f in ("C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc",
              "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _rgb(h: str) -> np.ndarray:
    return np.array(hex_rgb(h, "previz.edit の色"), np.float32) / 255


def _smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- 露出の表

HEAD_FIX = "寄りのつもりでなければ、プリビズのカメラの aim の高さを上げるか、dist を大きくして、原画の下絵（--keys）から作り直してください"


def parse_sheet(text: str, cut: str) -> list[str]:
    """露出の表の文 → コマごとの絵の名前（カットの名前つき。白コマは "白"、黒コマは "黒"）"""
    out = []
    for tok in [t.strip() for t in re.split(r"[,、\n]", text) if t.strip()]:
        p = tok.split()
        if not all(x.isdecimal() for x in p[1:]) or len(p) > (3 if "/" in p[0] else 2) or "/" in p[0] and (len(p) < 2 or int(p[1]) < 1 or "" in p[0].split("/")):
            raise SystemExit(f'{cut + ": " if cut else ""}露出の表の「{tok}」が読めません。"k01 6"（絵の名前とコマ数）か、"k01/k02 2 12"（2 コマずつ交互に、合わせて 12 コマ）のように書いてください')
        if "/" in p[0]:
            names = [_full(x, cut) for x in p[0].split("/")]
            each, total = int(p[1]), int(p[2]) if len(p) > 2 else int(p[1]) * len(names)
            out += [names[(k // each) % len(names)] for k in range(total)]
        else:
            n = int(p[1]) if len(p) > 1 else 1
            out += [_full(p[0], cut)] * n
    return out


def _full(name: str, cut: str) -> str:
    if name in WHITE:
        return "白"
    if name in BLACK:
        return "黒"
    return name if name.startswith(cut) else cut + name


def resolve_at(at, frames: list[str], cut: str, what: str = "fx の at") -> int:
    """fx の at（コマ番号か、絵の名前 + 足すコマ）→ カットの中のコマ番号。what: 知らせに書く、設定の名前"""
    if is_num(at):
        return int(at)
    m = re.fullmatch(r"\s*([^+\-\s]+)\s*([+\-]\s*\d+)?\s*", str(at))
    if not m:
        raise SystemExit(f"{cut}: {what} が読めません: {at}")
    nm, off = _full(m.group(1), cut), int(m.group(2).replace(" ", "")) if m.group(2) else 0
    if nm not in frames:
        raise SystemExit(f"{cut}: {what} の絵 {nm} が露出の表にありません")
    return frames.index(nm) + off


# ---------------------------------------------------------------- カメラと人形

class Cam:
    def __init__(self, cut: dict, i: int, fps: int, W: int, H: int, add=None):
        """add: 人を追うカメラ（follow）で、見る所に足す量"""
        u = cam_u(cut, i, fps)
        self.set = self.pos, self.fw, self.rt, self.up, self.lens = cam_pose(cut["camera"], cut.get("to_camera"), u, add)
        self.f = self.lens / 36.0 * W
        self.W, self.H = W, H
        _, sx, sy = cam_tb(cut["camera"], cut.get("to_camera"), u)   # 撮影台の T.B. の枠のずれ（tb がなければ 0）
        self.c0x, self.c0y = W / 2 - sx * W, H / 2 + sy * W   # カメラの向きの先が写る所（px。tb がなければ画面のまん中）

    def proj(self, P):
        q = np.asarray(P, float) - self.pos
        z = q @ self.fw
        z = np.where(np.abs(z) < 1e-6, 1e-6, z)
        return np.stack([(q @ self.rt) / z * self.f + self.c0x, self.c0y - (q @ self.up) / z * self.f], -1), z


def fit_sim(a: np.ndarray, b: np.ndarray):
    """b ≈ s·a + t（回さない）の s と t"""
    ma, mb = a.mean(0), b.mean(0)
    da, db = a - ma, b - mb
    s = float((da * db).sum() / max(1e-9, (da * da).sum()))
    return s, mb - s * ma


# ---------------------------------------------------------------- 場所の形（隠れの調べ・壁）

def _seg_box(p0, p1, lo, hi):
    """線分 p0→p1 が箱に入る所の割合 t（0〜1）。入らなければ None"""
    d = p1 - p0
    t0, t1 = 0.0, 1.0
    for k in range(3):
        if abs(d[k]) < 1e-9:
            if p0[k] < lo[k] or p0[k] > hi[k]:
                return None
            continue
        a, b = (lo[k] - p0[k]) / d[k], (hi[k] - p0[k]) / d[k]
        a, b = min(a, b), max(a, b)
        t0, t1 = max(t0, a), min(t1, b)
        if t0 > t1:
            return None
    return t0


def _seg_cyl(p0, p1, A, B, r):
    """線分と円柱（A→B、半径 r）が交わる最初の t（だいたい。側面と蓋）"""
    ax = B - A
    L = float(np.linalg.norm(ax))
    if L < 1e-9:
        return None
    ax = ax / L
    ts = np.linspace(0.0, 1.0, 64)
    q = p0[None, :] + (p1 - p0)[None, :] * ts[:, None] - A[None, :]
    h = q @ ax
    hit = (h >= 0) & (h <= L) & (np.linalg.norm(q - h[:, None] * ax[None, :], axis=1) <= r)
    return float(ts[hit][0]) if hit.any() else None


class Occluders:
    """カメラから提灯までの間に、場所の形（箱・壁・円柱）があるかを調べる。人と綱と柵は数えない"""

    def __init__(self, items: list[dict], skip: set):
        self.boxes, self.cyls = [], []
        for it in items:
            if it.get("cel") or it.get("name") in skip:
                continue
            t = it.get("type")
            if t == "box":
                self.boxes.append((np.array([it["x"][0], it["y"][0], it["z"][0]], float), np.array([it["x"][1], it["y"][1], it["z"][1]], float)))
            elif t == "wall":
                a, b = np.array(it["from"], float), np.array(it["to"], float)
                th = float(it.get("thick", 0.02)) / 2 + 0.01
                lo = np.minimum(a, b) - th
                hi = np.maximum(a, b) + th
                self.boxes.append((np.array([lo[0], lo[1], it["z"][0]]), np.array([hi[0], hi[1], it["z"][1]])))
            elif t == "cylinder":
                if "from" in it:
                    A, B = np.array(it["from"], float), np.array(it["to"], float)
                else:
                    A = np.array([*it["at"], it["z"][0]], float)
                    B = np.array([*it["at"], it["z"][1]], float)
                r = float(it.get("radius", 0.1))
                if r >= 0.05:
                    self.cyls.append((A, B, r))

    def hidden(self, cam_pos, P, margin: float = 0.25) -> bool:
        d = P - cam_pos
        L = float(np.linalg.norm(d))
        p1 = cam_pos + d * max(0.0, (L - margin) / L)      # 提灯そのものの近くは数えない
        for lo, hi in self.boxes:
            if _seg_box(cam_pos, p1, lo, hi) is not None:
                return True
        for A, B, r in self.cyls:
            if _seg_cyl(cam_pos, p1, A, B, r) is not None:
                return True
        return False


def set_items(cfg: dict) -> list[dict]:
    """場所の形（previz.set の items）。背景の絵だけで、形を書いていない場面では空"""
    return list((cfg.get("set") or {}).get("items") or [])


def cut_items(cfg: dict, cut: str) -> list[dict]:
    """そのカットだけに足した物（previz.bg.fg の <カット> の extra）"""
    return list((((cfg.get("bg") or {}).get("fg") or {}).get(cut) or {}).get("extra") or [])


def lanterns_of(cfg: dict, cut: str, extra_names: list[str]) -> list[dict]:
    """場所の綱の玉と、extra の名前の円柱（提灯）→ [{"c": 真ん中, "r": 半径, "h": 長さ}]"""
    out = []
    for k, it in enumerate(set_items(cfg) + cut_items(cfg, cut)):
        if it.get("type") == "rope" and it.get("beads"):
            A, B = np.array(it["from"], float), np.array(it["to"], float)
            sag, bd = float(it.get("sag", 0.0)), it["beads"]
            m = max(1, int(np.linalg.norm(B - A) / float(bd.get("every", 1.5))))
            ln, rope = float(bd.get("length", 0.3)), it.get("name", f"rope{k}")
            for i in range(1, m + 1):      # celkit/tools/previz_bg_blender.py の玉と同じ置き方
                u = i / (m + 0.5)
                p = A + (B - A) * u - np.array([0, 0, sag * 4 * u * (1 - u)])
                out.append({"c": p - np.array([0, 0, 0.02 + ln / 2]), "r": float(bd.get("radius", 0.12)), "h": ln,
                            "name": f"{rope}_b{i}", "rope": rope})
        elif it.get("type") == "cylinder" and it.get("name") in extra_names and "at" in it and float(it.get("radius", 0)) >= 0.05:
            z0, z1 = it["z"]
            out.append({"c": np.array([*it["at"], (z0 + z1) / 2], float), "r": float(it["radius"]), "h": z1 - z0, "name": it["name"], "rope": it["name"]})
    return out


def lit_lanterns(cfg: dict, cut: str, L: dict) -> list[dict]:
    """撮影の効果 lanterns（の中身 L）で光らせる提灯。only でしぼり、skip を除く（どちらも、玉の名前か、綱の名前）"""
    lan, only, skip = lanterns_of(cfg, cut, L.get("extra", [])), L.get("only"), L.get("skip") or []
    return [q for q in lan if (only is None or q["name"] in only or q["rope"] in only) and q["name"] not in skip and q["rope"] not in skip]


# ---------------------------------------------------------------- 効果

def shake_offsets(kind: str, amp: float, frames: int, seed: int = 7) -> list[tuple[float, float]]:
    """画面動のずれ（px、1920 幅）。最初のコマは下へ大きく"""
    out = []
    rng = np.random.default_rng(seed)
    for k in range(frames):
        env = (1 - k / frames) ** 1.3
        if kind == "hand":
            if k == 0:
                dx, dy = 0.25 * amp, amp
            else:
                dx, dy = rng.uniform(-0.75, 0.75) * amp * env, rng.uniform(-0.8, 0.8) * amp * env
        else:
            dy = amp * (-0.72) ** k * env
            dx = 0.0 if kind == "v" else 0.35 * amp * math.sin(1.9 * k + 0.5) * 0.72 ** k * env
        out.append((dx, dy))
    return out


def _shift(fr: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """絵全体をずらす。はみ出た所は端の色を伸ばす（数コマで動くので目立たない）"""
    ix, iy = int(round(dx)), int(round(dy))
    if ix == 0 and iy == 0:
        return fr
    H, W = fr.shape[:2]
    p = max(abs(ix), abs(iy)) + 1
    pad = np.pad(fr, ((p, p), (p, p), (0, 0)), mode="edge")
    return pad[p - iy:p - iy + H, p - ix:p - ix + W]


def sink_target(W: int, H: int, top: str, low: str | None) -> np.ndarray:
    a, b = _rgb(top), _rgb(low or top)
    g = np.linspace(0, 1, H, dtype=np.float32)[:, None, None] ** 1.2
    return np.broadcast_to(a * (1 - g) + b * g, (H, W, 3)).astype(np.float32)


def _blur(x: np.ndarray, r: float, down: int = 4) -> np.ndarray:
    """(H, W) か (H, W, 3) を、縮めてぼかして戻す（光のにじみ）"""
    H, W = x.shape[:2]
    ch = x if x.ndim == 3 else x[..., None]
    outs = []
    for c in range(ch.shape[2]):
        im = Image.fromarray((np.clip(ch[..., c], 0, 1) * 255).astype(np.uint8))
        im = im.resize((max(1, W // down), max(1, H // down)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(max(0.5, r / down)))
        outs.append(np.asarray(im.resize((W, H), Image.BILINEAR), np.float32) / 255)
    y = np.stack(outs, -1)
    return y if x.ndim == 3 else y[..., 0]


def ring_layer(cam: Cam, R: dict, p: float, W: int, H: int, width: float) -> np.ndarray:
    """場所の中の円（R: center・normal・r）を、広がりの割合 p（0〜1）で写した線（0〜1）"""
    C, N = np.array(R["center"], float), np.array(R.get("normal", [0, 1, 0]), float)
    N /= np.linalg.norm(N)
    u = np.cross(N, [0, 0, 1.0]) if abs(N[2]) < 0.9 else np.cross(N, [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(N, u)
    r0, r1 = R.get("r", [0.27, 1.2])
    r = r0 + (r1 - r0) * (1 - (1 - p) ** 2.2)
    th = np.linspace(0, 2 * np.pi, 180)
    P = C[None, :] + r * (np.cos(th)[:, None] * u[None, :] + np.sin(th)[:, None] * v[None, :])
    xy, z = cam.proj(P)
    im = Image.new("L", (W * 2, H * 2), 0)
    d = ImageDraw.Draw(im)
    pts = [(float(x) * 2, float(y) * 2) for (x, y), zz in zip(xy, z) if zz > 0.05]
    if len(pts) > 2:
        d.line(pts + [pts[0]], fill=255, width=max(2, int(round(width * 2))), joint="curve")
    return np.asarray(im.resize((W, H), Image.BILINEAR), np.float32) / 255


def dust_parts(n: int, seed: int, size=(1.0, 2.6), spread: float = 0.06) -> dict:
    """光の粒（1 輪ぶん）: 角度・輪からのずれ・大きさ・明るさ・消える時・またたきの位相"""
    rng = np.random.default_rng(seed)
    big = rng.random(n) < 0.08
    return {"th": rng.uniform(0, 2 * np.pi, n), "j": rng.normal(0, spread, n),
            "sz": np.where(big, size[1] * rng.uniform(1.0, 1.4, n), rng.uniform(size[0], size[1], n)),
            "b": rng.uniform(0.45, 1.0, n) * np.where(big, 1.25, 1.0), "die": rng.uniform(0.5, 1.05, n),
            "ph": rng.uniform(0, 2 * np.pi, n), "lag": rng.uniform(-0.05, 0.05, n)}


def dust_layer(cam: Cam, R: dict, p: float, parts: dict, W: int, H: int, rel: int, vis=None) -> np.ndarray:
    """光の粒を、輪と同じ広がり（p）で写した明るさ（0〜）。粒ごとに少し遅れ・先行し、輪の外と内へ散り、ばらばらに消える"""
    C, N = np.array(R["center"], float), np.array(R.get("normal", [0, 1, 0]), float)
    N /= np.linalg.norm(N)
    u = np.cross(N, [0, 0, 1.0]) if abs(N[2]) < 0.9 else np.cross(N, [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(N, u)
    r0, r1 = R.get("r", [0.27, 1.2])
    pp = np.clip(p + parts["lag"], 0, 1)
    r = r0 + (r1 - r0) * (1 - (1 - pp) ** 2.2)
    rr = r * (1 + parts["j"] * (0.35 + pp))                    # 広がるほど散る
    P = C[None, :] + rr[:, None] * (np.cos(parts["th"])[:, None] * u[None, :] + np.sin(parts["th"])[:, None] * v[None, :])
    xy, z = cam.proj(P)
    live = np.clip((parts["die"] - p) / 0.12, 0, 1)            # 消える時の少し前から薄く
    if vis is not None:
        live = live * vis(P, xy, z)
    tw = 0.65 + 0.35 * np.sin(parts["ph"] + 2.3 * rel)         # またたき
    val = parts["b"] * live * tw
    im = Image.new("L", (W * 2, H * 2), 0)
    d = ImageDraw.Draw(im)
    for (x, y), zz, sz, a in zip(xy, z, parts["sz"] * (1 - 0.35 * p), val):
        if zz <= 0.05 or a < 0.02:
            continue
        q = max(0.6, float(sz)) * 2
        d.ellipse((x * 2 - q, y * 2 - q, x * 2 + q, y * 2 + q), fill=int(min(255, 255 * a)))
    return np.asarray(im.resize((W, H), Image.BILINEAR), np.float32) / 255


def mix_key(rgb: np.ndarray, color: str):
    """半分すけた物（オバケのばちの尾）の抜き: 緑みのある所を「その物の色と緑の混ざり」とみて、混ざり具合を透明度にし、緑を引いて元の色に戻す。
    ふつうの抜き（key_green）は、うすく緑の混ざった尾を絵として残し、黄緑の尾になってしまう。
    書いた色とは色合いのちがう緑の物（緑の服・目）は、ふつうの抜きのまま残す（own_green）"""
    im = rgb.astype(np.float32)
    G = np.array([0, 255, 0], np.float32)
    Wd = _rgb(color) * 255
    ex = im[..., 1] - np.maximum(im[..., 0], im[..., 2])
    mix = np.clip(((im - G) @ (Wd - G)) / float((Wd - G) @ (Wd - G)), 0, 1)
    a = np.where(ex > 8, mix, 1.0)
    fg = (im - (1 - a)[..., None] * G) / np.maximum(a, 1e-3)[..., None]
    fg[..., 1] = np.minimum(fg[..., 1], np.maximum(fg[..., 0], fg[..., 2]))
    own = own_green(im, ex, Wd)
    if own.any():                                        # 残す所のまわりだけを抜く（ふちの色は 8 px 先まで見るので、16 px の余白）
        from .greenkey import _ground, key_green
        ys, xs = np.nonzero(own.any(1))[0], np.nonzero(own.any(0))[0]
        s = np.s_[max(0, ys[0] - 16):ys[-1] + 17, max(0, xs[0] - 16):xs[-1] + 17]
        fk, ak, _ = key_green(rgb[s], bg=_ground(im, ex))
        fg[s], a[s] = np.where(own[s][..., None], fk, fg[s]), np.where(own[s], ak, a[s])
    return np.clip(fg, 0, 255), a


HUE = 0.17        # 赤と青の割合が、書いた色とこれより離れていれば（角度の sin）、書いた物ではない


def own_green(im: np.ndarray, ex: np.ndarray, Wd: np.ndarray) -> np.ndarray:
    """mix_key で抜かない所: もともと緑みのある物（緑の服・目）と、そのまわりの線。2 つの見方で見つける。
    - 色合い: 赤と青の割合は、緑とどれだけまじっても、影で暗くなっても変わらない。書いた色 Wd と割合のちがう所は、すけた尾ではなく、その色で描いた物。
      服は、ふちの線も緑みの黒で、線ごしに地の緑とつながるので、つながりでは見分けられない
    - つながり: 地の緑とも尾ともはなれて、体の中に囲まれた所（目・飾り）。色合いが書いた色に近くても、尾ではない
    im: 絵（float）、ex: 緑みの強さ（緑 − 赤と青の大きい方）"""
    from scipy import ndimage

    from .greenkey import T0, T1
    r, b = im[..., 0], im[..., 2]
    long = np.hypot(r, b)
    tint = (ex > 8) & (ex < T1) & (long > 60)            # 暗い所は割合が当てにならないので、線は、下で物のまわりとして取る
    near = np.abs(r * Wd[2] - b * Wd[0]) <= HUE * long * np.hypot(Wd[0], Wd[2])
    q, k = np.ones((3, 3), bool), max(1, round(im.shape[1] / 1500))
    out = ndimage.binary_dilation(ndimage.binary_propagation(ex >= T1, q, mask=ex > 8), q, iterations=8 * k)      # 地の緑・尾と、そのまわり
    inside = (ex > 8) & ~out
    core = ndimage.binary_erosion(tint & ~near & (ex <= T0), q, iterations=k)      # ふつうの抜きで絵として残る緑の、まとまった所（ふちの細い筋は数えない）
    body = ndimage.binary_propagation(core, q, mask=tint & ~near)
    if not (inside.any() or body.any()):
        return inside
    tail = tint & near & (long > 0.5 * np.hypot(Wd[0], Wd[2]) * (1 - ex / 255))    # まざり方のわりに暗い所は、尾ではなく線
    around = ndimage.binary_dilation(body, q, iterations=4 * k + 2) | ndimage.binary_dilation(inside, q, iterations=k + 1)      # まわりの線とふち
    return inside | body | around & (ex < T1) & ~tail


def mix_how(mix: str | None) -> str:
    """抜いた絵の控えに残す、抜き方の印（抜き方を変えたら、前の版で抜いた控えを使わない）"""
    from .greenkey import HOW
    return f"{mix} 色合い {HOW}" if mix else HOW


# ---------------------------------------------------------------- 1 カット

def cel_job(ed, nm: str, who: str | None = None) -> tuple:
    """カット ed（CutEditor）の絵 nm を cut_cel に渡す物: (元の絵, 抜いた絵の控え, mix_key の色か None)。who: 2 人目からの人の名前"""
    mix = None if who else (ed.spec.get("mix_key") or {}).get(nm[len(ed.cut["name"]):]) or None
    made = f"{who}_{nm}" if who else f"{nm}{'_mix' if mix else ''}"
    return ed.art / "src" / "draw" / f"{who or ed.person}_{nm}.png", ed.out / "edit" / "_cels" / f"{made}.png", mix


def cut_cel(src: Path, made: Path, mix: str | None = None) -> Image.Image:
    """緑を抜いた絵（RGBA、台紙の大きさ）。抜いた絵は made に残し、元の絵の中身（と mix_key の色）が変わるまで使い回す。
    台紙の多くは緑だけなので、人物のまわりだけを抜く（見える所は、全体を抜いたときと同じ）"""
    im = load_made(made, [src], mix_how(mix))
    if im is None:
        from .greenkey import cut_green, key_green, to_rgba
        pic = open_image(src).convert("RGB")
        im = None if mix else cut_green(pic)
        if im is None:                                   # 半分すけた物の抜き方（mix_key）か、緑の地のない絵
            rgb = np.asarray(pic)
            fg, a = mix_key(rgb, mix) if mix else key_green(rgb)[:2]
            im = to_rgba(fg, a)                          # 透明な所の色は近くの絵の色で埋める（動かすときの補間で縁がにごらない）
        made.parent.mkdir(parents=True, exist_ok=True)
        save_made(im, made, [src], how=mix_how(mix))
    return im.convert("RGBA")


def look_of(cfg: dict, sp: dict, at: str) -> Look | None:
    """カット（sp）に入れる、人物の色・ふちの光・床の影（入れないなら None）。at: sp の "finish" の場所（知らせに使う）"""
    base, own = cfg.get("finish"), sp.get("finish")
    if base is not None:
        finish_of(cfg)                                 # 場面の設定の書きまちがいを、カットのせいにしない
    odd = [k for k in DEF if isinstance(own, dict) and not isinstance(own.get(k), (dict, type(None)))]
    if own is not None and not isinstance(own, (bool, dict)) or odd:
        raise SystemExit(f'{at} は、入れないなら false、このカットだけ替えるなら {{"tint": {{"amount": 0.4}}, "rim": {{"strength": 0.5}}}} のように、'
                         f"名前を付けて書いてください（いまは {json.dumps(own, ensure_ascii=False)}）")
    if own is False or own is None and base is None:
        return None
    base, own = base or {}, own if isinstance(own, dict) else {}
    F = {k: {**(base.get(k) or {}), **{a: v for a, v in (own.get(k) or {}).items() if v is not None}} for k in DEF}
    return Look({**cfg, "finish": F}, at if own else "previz の finish")


def shine_of(cfg: dict, sp: dict, at: str) -> dict:
    """カット（sp）に入れる、撮影の仕上げ（差し込む光・にじみ）"""
    return optics.settings(cfg.get("edit") or {}, sp, at, "previz の edit")


def _turns(runs: list, src: dict) -> list[list]:
    """露出の表（runs）を、動きが先へ進む間（1 周）ごとに: [[[元のコマ, 表のコマ, その絵のコマ数, 次の絵までのコマ数], ...], ...]。
    白・黒のコマは、前の絵の続き（同じ絵へ戻れば、止めた 1 枚と同じ）"""
    out = []
    for nm, i, n in runs:
        j = None if nm in COVER else src[nm]
        if j is None:
            if out:
                out[-1][-1][3] += n
        elif out and j == out[-1][-1][0]:
            out[-1][-1][2:] = [i + n - out[-1][-1][1]] * 2
        else:
            if not out or j < out[-1][-1][0]:
                out.append([])
            out[-1].append([j, i, n, n])
    return out


class CutEditor:
    """1 カットぶんの撮影。frame(i) は、いくつかのコマを同時に作れる（作った物を取っておく所は、どれも once を通す）"""

    def __init__(self, scene: Path, cfg: dict, cut: dict, spec: dict, seq: dict, keyed_cache: dict):
        self.scene, self.cfg, self.cut, self.spec = scene, cfg, cut, spec
        self.art = scene / "art"
        self.out = self.art / "src" / "previz"
        self.bgd = self.out / "bg"
        self.fps = int(cfg.get("fps", 24))
        self.W, self.H = cfg.get("size", [1920, 1080])
        self.person = (cfg.get("draw") or {}).get("name", "dancer")
        meta = read_kept(self.out / "keys" / "keys.json", "先に python -m celkit previz <場面> --keys を動かしてください", need=("cuts", "over", "offset"))
        self.ox, self.oy = meta["offset"]
        mp = (self.art / spec["motion"]) if spec.get("motion") else (self.out / "motion.json")   # 描いたときの人形の関節（上の "motion"）
        moved = read_kept(mp, "先に python -m celkit previz <場面> を動かしてください", need=("joints",))
        self.mot, self.steps = moved["joints"], moved.get("steps")                    # steps: 足の着く所（previz.steps で歩かせたとき）
        cn = cut["name"]
        checks.cut_values(spec, cn)
        self.n_prev = shot_frames(cut, self.fps)
        self.drawn = seq.get(cn, [])
        src = {nm: i for i, nm in self.drawn}
        self.frames = parse_sheet(spec["sheet"], cn) if spec.get("sheet") else self._default_sheet(seq.get(cn, []))
        self.n = len(self.frames)
        self.src = {}
        for nm in set(self.frames):
            if nm in COVER:
                continue
            short = nm[len(cn):]
            if short in (spec.get("src") or {}):
                v = spec["src"][short]
                if isinstance(v, str) and _full(v, cn) not in src:
                    raise SystemExit(f"previz の edit.cuts.{cn}.src の {short} の {v} は、このカットの絵にありません（ある絵: {'・'.join(k[len(cn):] for k in src)}）")
                self.src[nm] = src[_full(v, cn)] if isinstance(v, str) else int(v)
            elif nm in src:
                self.src[nm] = src[nm]
            else:
                base = [k for k in src if nm.startswith(k)]
                if not base:
                    raise SystemExit(f"{nm} の元のコマが分かりません（edit.cuts.{cn}.src に書く）")
                self.src[nm] = src[max(base, key=len)]
            if not (self.art / "src" / "draw" / f"{self.person}_{nm}.png").exists():
                raise SystemExit(f"絵がありません: art/src/draw/{self.person}_{nm}.png")
        self.cache = keyed_cache
        self.look = look_of(cfg, spec, f"previz の edit.cuts.{cn}.finish")      # 人物の色・ふちの光・床の影
        self.shine = shine_of(cfg, spec, f"previz の edit.cuts.{cn}")            # 差し込む光・にじみ
        self._tints, self._casts, self._lit = {}, {}, {}
        self.fx = checks.fx_list(spec.get("fx"), cn)
        self._prep_fx()
        self.others = [self._other(o) for o in spec.get("others") or []]   # 2 人目からの人
        for _, who, _e in self.nudges:
            for w in who - {self.person} - {O["name"] for O in self.others}:
                raise SystemExit(f"edit.cuts.{cn} の nudge の who の {w} は、このカットにいません")
        self.book, self._arms = None, {}
        if spec.get("book"):                        # 主の人より手前の机など
            b = spec["book"]
            self.book = {"im": self._book_image(b["image"]), "at": resolve_at(b.get("at", 0), self.frames, cn, "book の at"), "arms": b.get("arms"), "for": b.get("arms_for")}

    def _default_sheet(self, have):
        fr = []
        for k in range(self.n_prev):
            ks = [nm for i, nm in have if i <= k]
            fr.append(ks[-1] if ks else have[0][1])
        return fr

    # カメラのコマ: 表がプリビズと同じ長さならそのまま、違えば割合で
    def cam_index(self, i: int) -> int:
        was = max(1, round((self.cut["to"] - self.cut["from"]) * self.fps))       # 前の版の数え方の長さで書いた表（秒が小数のカットで 1 コマちがう）
        if self.n in (self.n_prev, was) or self.n <= 1:
            return min(i, self.n_prev - 1)
        return round(i * (self.n_prev - 1) / (self.n - 1))

    def _prep_fx(self):
        cn = self.cut["name"]
        self.shake = {}
        self.lines, self.nudges, self.inverts = [], [], []
        self.sinks, self.rings, self.lifts, self.lant = [], [], [], None
        self.lift_raise = []
        for e in self.fx:
            checks.fx_values(e, cn)
            if "shake" in e:
                a = resolve_at(e["at"], self.frames, cn)
                for k, d in enumerate(shake_offsets(e["shake"], float(e.get("amp", 28)), int(e.get("frames", 12)), int(e.get("seed", 7)))):
                    if a + k < self.n:
                        ox, oy = self.shake.get(a + k, (0.0, 0.0))
                        self.shake[a + k] = (ox + d[0], oy + d[1])
            elif "lines" in e:
                a = resolve_at(e["at"], self.frames, cn)
                fs, every = EF.lines_of(e, cn)
                b = a + int(e.get("frames", self.n - a))
                used = {EF.turn(i, a, b, every, len(fs)) for i, nm in enumerate(self.frames) if nm not in COVER}      # 画面に出る絵だけを開く
                maps = [EF.lines_map(open_image(self.art / f), e.get("center", (0.5, 0.5)), self.W, self.H, e.get("spread", 1.35)) if k in used else None
                        for k, f in enumerate(fs)]
                self.lines.append((a, b, every, maps))
            elif "nudge" in e:
                who = e.get("who") or [self.person]
                self.nudges.append((resolve_at(e["at"], self.frames, cn), {who} if isinstance(who, str) else set(who), e))
            elif "invert" in e:
                a = resolve_at(e["at"], self.frames, cn)
                self.inverts.append((a, a + int(e.get("frames", 1))))
            elif "sink" in e:
                self.sinks.append((resolve_at(e["at"], self.frames, cn), resolve_at(e.get("to", e["at"]), self.frames, cn, "fx の sink の to"),
                                   sink_target(self.W, self.H, e["sink"], e.get("low")), float(e.get("keep", 0.0))))
            elif "ring" in e:
                if e.get("style") == "dust":
                    names = set(e.get("occluders", ["drum", "drum_stand"]))
                    e = {**e, "_occ": Occluders([it for it in set_items(self.cfg) if it.get("name") in names], set()), "_parts": [dust_parts(int(e.get("n", 220)) if q == 0 else int(int(e.get("n", 220)) * 0.6), int(e.get("seed", 11)) + q,
                                                    tuple(e.get("size", (1.0, 2.6))), float(e.get("spread", 0.06)))
                                         for q in range(int(e.get("count", 2)))]}
                self.rings.append((resolve_at(e["at"], self.frames, cn), e))
            elif "lift" in e:
                names = set(e["lift"])
                self.lifts += [it for it in set_items(self.cfg) if it.get("name") in names and it.get("type") == "wall"]
                if e.get("raise"):
                    self.lift_raise = [(resolve_at(a, self.frames, cn, "fx の lift の raise"), float(dz)) for a, dz in e["raise"]]
            elif "lanterns" in e:
                L = e["lanterns"]
                lan = lit_lanterns(self.cfg, cn, L)
                ctr = np.array(L.get("center", [0, 0]), float)
                hits = [resolve_at(h, self.frames, cn, "fx の lanterns の hits") for h in L.get("hits", [])]
                rad = list(L.get("radius", []))
                sp = float(L.get("speed", 18.0)) / self.fps          # m/コマ
                for q in lan:
                    d = float(np.linalg.norm(q["c"][:2] - ctr))
                    q["d"] = d
                    on = None
                    prev = 0.0
                    for h, R in zip(hits, rad):
                        if d < R:
                            on = h + (d - prev) / sp
                            break
                        prev = R
                    if on is None and hits:
                        on = hits[-1] + int(L.get("rest_after", 0)) + (d - prev) / sp
                    q["on"] = on
                    if L.get("from_start"):  # はじめから光らせる（打つたびにともさない）
                        q["on"] = -1e9
                self.lant = (lan, Occluders(set_items(self.cfg) + cut_items(self.cfg, cn), skip=set(L.get("extra", []))), L)

    # ------------------------------------------------ 絵
    def cel(self, nm: str):
        """緑を抜いた、主の人の絵（RGBA、台紙の大きさ）"""
        return once(self.cache, nm, lambda: cut_cel(*cel_job(self, nm)), 24)

    def uncut(self, frames) -> dict:
        """コマ frames に出る絵のうち、まだ緑を抜いていない物: {抜いた絵の控え: cut_cel に渡す物}"""
        pics = [(None, self.frames)] + [(O["name"], O["frames"]) for O in self.others]
        jobs = {j[1]: j for who, fr in pics for i in frames if self.frames[i] not in COVER for j in [cel_job(self, fr[i], who)]}
        return {made: j for made, j in jobs.items() if not has_made(made, [j[0]], mix_how(j[2]))}

    def ends(self) -> tuple[int, int] | None:
        """つなぎ目で見る、はじめと終わりのコマ（白コマ・黒コマは飛ばす。それしかないカットは None）"""
        ks = [i for i, nm in enumerate(self.frames) if nm not in COVER]
        return (ks[0], ks[-1]) if ks else None

    def stills(self) -> list[int]:
        """決めるためのコマ（--dry）: はじめ・真ん中・終わりと、画面動のコマ"""
        return sorted({0, self.n // 2, self.n - 1} | set(self.shake))

    def pose(self, mot: list, j: int) -> dict:
        """元のコマ j の、人形の関節 {名前: [x, y, z]}"""
        return mot[motion_index(self.cfg, round(self.cut["from"] * self.fps) + j, len(mot))]

    def joints(self, j: int) -> np.ndarray:
        J = self.pose(self.mot, j)
        return np.array([J[k] for k in J], float)

    # ------------------------------------------------ 人物の色・ふちの光・床の影（previz.finish）
    def _tint(self, key: str, im: Image.Image) -> Image.Image:
        """緑を抜いた絵に、人物の色を掛ける（絵ごとに 1 回）"""
        if not self.look or self.look.amount <= 0 or not (box := im.getchannel("A").getbbox()):
            return im

        def make():
            px = np.asarray(im.crop(box), np.float32) / 255
            px = np.concatenate([self.look.color(px[..., :3], px[..., 3]), px[..., 3:]], -1)
            out = im.copy()
            out.paste(Image.fromarray((px * 255 + 0.5).astype(np.uint8), "RGBA"), box[:2])
            return out
        return once(self._tints, key, make, 12)

    def _whole(self, box: tuple, v: np.ndarray) -> np.ndarray:
        """画面の枠 box の所だけの v を、画面の大きさに広げる（まわりは 0）"""
        X0, Y0, X1, Y1 = box
        out = np.zeros((self.H, self.W, v.shape[2]), np.float32)
        out[Y0:Y1, X0:X1] = v
        return out

    def _shade(self, plate: np.ndarray, src: Path, cam: Cam, k: int, who: list, over: list) -> np.ndarray:
        """背景に、人物の影を落とす。who: [(名前, 絵, ずらし, 画面に置いた濃さ, 関節, 元のコマ)]。over: 人物より手前の物の濃さ（影を乗せない）。
        影が重なっても、二重に暗くしない。絵もカメラも動かないコマは、前の影を使い回す"""
        moves = self.cut.get("to_camera") or self.cut["camera"].get("tb")
        walks = self.cut["camera"].get("follow")         # 人を追うカメラでは、絵は描いたコマのまま画面に置くので、影もそのコマのカメラで落とす
        sm = np.zeros((self.H, self.W), np.float32)
        for name, nm, by, a, J, j in who:
            c = self.cam(k if moves else j, j) if walks else cam
            sm = np.maximum(sm, once(self._casts, (name, nm, by, k if moves else 0), lambda: self.look.cast(a, c.set, J, (c.c0x, c.c0y)), 8))
        for m in over:
            sm = sm * (1 - m)
        return self.look.ground(plate, sm, once(self._lit, str(src), lambda: self.look.lit(plate, cam.set, (cam.c0x, cam.c0y)), 8))

    def place(self, nm: str, k: int):
        """絵 nm（元のコマ j）を、カメラのコマ k の画面に置いた (色 0〜1, 透明度)"""
        a = self._place(self.cel(nm), self.src[nm], k)
        return a[..., :3], a[..., 3:4]

    def _sim(self, j: int, k: int) -> tuple:
        """元のコマ j の絵を、カメラのコマ k の画面に合わせる (倍, ずらし)"""
        if not (self.cut.get("to_camera") or self.cut["camera"].get("tb")) or j == k:   # カメラが動くか、枠が変わる（tb）ときだけ
            return 1.0, np.zeros(2)
        P = self.joints(j)
        return fit_sim(self.cam(j).proj(P)[0], self.cam(k, j).proj(P)[0])

    def cam(self, i: int, by: int | None = None) -> Cam:
        """カットの i コマ目のカメラ。人を追うカメラ（follow）なら、by コマ目（書かなければ i）の人の所で写す"""
        return Cam(self.cut, i, self.fps, self.W, self.H, follow_add(self.cut, i if by is None else by, self.fps, self.cfg, self.mot))

    def head_tops(self) -> list[tuple]:
        """コマごとの [(コマ, 描いた頭の上の y（画面の px）, 頭の大きさ（px）)]。頭のまわりだけを見る（上げた手は数えない）"""
        tops, out = {}, []
        for i, nm in enumerate(self.frames):
            if nm in COVER:
                continue
            j, k = self.src[nm], self.cam_index(i)
            if nm not in tops:
                J = self.pose(self.mot, j)
                tops[nm] = None
                if {"HeadTop_End", "Head"} <= set(J):
                    p, _ = self.cam(j).proj(np.array([J["HeadTop_End"], J["Head"]], float))
                    h = float(np.hypot(*(p[0] - p[1])))
                    al = np.asarray(self.cel(nm).getchannel("A"))
                    x0, x1 = (int(np.clip(p[0][0] + self.ox + e * h, 0, al.shape[1])) for e in (-0.7, 0.7))
                    y = np.flatnonzero((al[:, x0:x1] > 127).any(1)) if x1 > x0 else []
                    if len(y) and h > 0:
                        tops[nm] = (float(y[0]) - self.oy, h)
            if tops[nm]:
                s, t = self._sim(j, k)
                out.append((i, tops[nm][0] * s + float(t[1]) + self._nudge(self.person, i)[1], tops[nm][1] * s))
        return out

    def _place(self, im: Image.Image, j: int, k: int, d=(0.0, 0.0)) -> np.ndarray:
        """台紙の絵 im（元のコマ j）を、カメラのコマ k の画面に置く。d は画面の px のずらし"""
        s, t = self._sim(j, k)
        t = t + np.asarray(d, float)
        if abs(s - 1) < 1e-4 and np.abs(t).max() < 0.05:
            w = im.crop((round(self.ox), round(self.oy), round(self.ox) + self.W, round(self.oy) + self.H))
        else:
            w = im.transform((self.W, self.H), Image.AFFINE,
                             (1 / s, 0, -t[0] / s + self.ox, 0, 1 / s, -t[1] / s + self.oy), resample=Image.BICUBIC)
        return np.asarray(w, np.float32) / 255

    def _nudge(self, who: str, i: int) -> tuple[float, float]:
        x = y = 0.0
        for a, names, e in self.nudges:
            if who in names:
                dx, dy = EF.nudge_at(e, a, i, self.W / 1920)
                x, y = x + dx, y + dy
        return x, y

    # ------------------------------------------------ 手前の机と、机の上に出す腕（"book" と "arms"）
    def _book_image(self, f: str) -> Image.Image:
        """手前の物の濃さ（L）。白黒の濃さの絵か透明度つきの絵はそのまま。1 色の地に「机だけ残して」描かせた絵は型にする"""
        im = open_image(self.art / f)
        a = alpha_of(im)
        if a is not None:
            return a
        rgb = np.asarray(im.convert("RGB")).astype(int)
        if (rgb.max(-1) - rgb.min(-1)).max() < 24:      # 色がない = 濃さの絵
            return im.convert("L")
        return Image.fromarray((EF.flat_keep(rgb) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))

    def _arm(self, pattern: str, names, full: str, short: str, cel: Image.Image) -> Image.Image | None:
        """絵 full の、机の上に出す所（L、台紙の大きさ）"""
        if names and short not in names:
            return None
        f = pattern.replace("{}", full)

        def make():
            p = self.art / f
            if not p.exists():
                raise SystemExit(f"腕の型がありません: {p}（腕が机にかからない絵なら、arms_for に型のある絵だけを書く）")
            im = open_image(p)
            m = alpha_of(im)
            if m is not None:
                m = m if m.size == cel.size else m.resize(cel.size, Image.LANCZOS)
            else:
                m, sh, d = EF.part_mask(im, cel, what=f)
                print(EF.part_note(f, sh, d))
            return m
        return once(self._arms, f, make)

    # ------------------------------------------------ 2 人目からの人（"others"）
    def _other(self, o: dict) -> dict:
        cn = self.cut["name"]
        frames = parse_sheet(o["sheet"], cn)
        if len(frames) != self.n:
            raise SystemExit(f"edit.cuts.{cn}.others の {o['name']} の露出の表は {len(frames)} コマ（主の表の {self.n} コマにそろえる）")
        meta = read_kept(self.art / o["keys"], f"edit.cuts.{cn}.others の keys（人形の一覧）を確かめてください", need=("cuts", "over", "offset"))
        mot = read_kept(self.art / o["motion"], f"edit.cuts.{cn}.others の motion（人形の関節）を確かめてください", need=("joints",))["joints"]
        src = {}
        for nm in {f for f, main in zip(frames, self.frames) if main not in COVER}:      # 画面ぜんぶが白・黒のコマの裏の絵は、要らない
            short = nm[len(cn):]
            if short not in (o.get("src") or {}):
                raise SystemExit(f"edit.cuts.{cn}.others の {o['name']} の src に {short} を描いたコマがありません")
            src[nm] = int(o["src"][short])
            if not (self.art / "src" / "draw" / f"{o['name']}_{nm}.png").exists():
                raise SystemExit(f"絵がありません: art/src/draw/{o['name']}_{nm}.png")
        book = None
        if o.get("book"):
            book = (self._book_image(o["book"]["image"]), int(o["book"]["at"]))
        return {"name": o["name"], "frames": frames, "src": src, "q": float(meta["size"][0]) / self.W,
                "off": (float(meta["offset"][0]), float(meta["offset"][1])), "mot": mot, "book": book, "cels": {},
                "arms": (o.get("book") or {}).get("arms"), "for": (o.get("book") or {}).get("arms_for")}

    def _ocel(self, O: dict, nm: str):
        """緑を抜いた、2 人目からの人の絵 (RGBA の台紙, 絵のある所の枠。何も描いていなければ None)"""
        def make():
            job = cel_job(self, nm, O["name"])
            im = cut_cel(*job)
            box = im.getchannel("A").getbbox()
            if not box:
                print(f"  {self.cut['name']}: {job[0].name} は緑だけで、何も描いてありません（このコマでは、{O['name']} を出しません）")
            return im, box
        return once(O["cels"], nm, make, 24)

    def _osim(self, O: dict, j: int, k: int):
        """元のコマ j のカメラ → コマ k のカメラ（その人の人形の関節の写りから。p_k = s·p_j + t）"""
        if (self.cut.get("to_camera") or self.cut["camera"].get("tb")) and j != k:
            P = np.array(list(self.pose(O["mot"], j).values()), float)
            return fit_sim(self.cam(j).proj(P)[0], self.cam(k, j).proj(P)[0])
        return 1.0, np.zeros(2)

    def _otile(self, O: dict, i: int, k: int):
        """コマ i（カメラのコマ k）に重ねる、その人の絵: (その人, 画面の枠, 色, 濃さ, その人より手前の背景（book）の濃さか None)。画面の外か、何も描いていない絵なら None"""
        nm = O["frames"][i]
        full, box = self._ocel(O, nm)
        if not box:
            return None
        bx0, by0, bx1, by1 = box
        full = self._tint(f"{O['name']}_{nm}", full)
        s, t = self._osim(O, O["src"][nm], k)
        t = t + np.asarray(self._nudge(O["name"], i), float)
        q, (ox, oy) = O["q"], O["off"]
        f = s / q                                  # 台紙の 1 px → 画面の px（台紙 c = q·p_j + o、p_k = s·p_j + t）
        m = math.ceil(1 / f) + 4                   # 画面の枠を整数に広げた分（台紙で 1/f px）より広く切る
        cx0, cy0 = max(0, bx0 - m), max(0, by0 - m)
        im = full.crop((cx0, cy0, min(full.width, bx1 + m), min(full.height, by1 + m)))
        X0 = max(0, math.floor((bx0 - ox) * f + t[0]))
        Y0 = max(0, math.floor((by0 - oy) * f + t[1]))
        X1 = min(self.W, math.ceil((bx1 - ox) * f + t[0]))
        Y1 = min(self.H, math.ceil((by1 - oy) * f + t[1]))
        if X1 <= X0 or Y1 <= Y0:
            return None
        to_c = lambda X, Y: ((X - t[0]) / f + ox, (Y - t[1]) / f + oy)   # 画面の px の角 → 台紙
        (u0, v0), (u1, v1) = to_c(X0, Y0), to_c(X1, Y1)
        tile = im.resize((X1 - X0, Y1 - Y0), Image.LANCZOS, box=(u0 - cx0, v0 - cy0, u1 - cx0, v1 - cy0))
        T = np.asarray(tile, np.float32) / 255
        bk = None
        if O["book"]:
            bim, at = O["book"]
            sb, tb = self._osim(O, at, k)
            fb = sb / q
            c0 = ((X0 - tb[0]) / fb + ox, (Y0 - tb[1]) / fb + oy)
            c1 = ((X1 - tb[0]) / fb + ox, (Y1 - tb[1]) / fb + oy)
            bk = np.asarray(bim.resize((X1 - X0, Y1 - Y0), Image.LANCZOS, box=(*c0, *c1)), np.float32)[..., None] / 255
            if O["arms"]:                          # 机の上に出す腕の所は、机に穴をあける
                am = self._arm(O["arms"], O["for"], f"{O['name']}_{nm}", nm[len(self.cut["name"]):], full)
                if am is not None:
                    at_ = am.crop((cx0, cy0, cx0 + im.width, cy0 + im.height))
                    at_ = at_.resize((X1 - X0, Y1 - Y0), Image.LANCZOS, box=(u0 - cx0, v0 - cy0, u1 - cx0, v1 - cy0))
                    bk = bk * (1 - np.asarray(at_, np.float32)[..., None] / 255)
        return O, (X0, Y0, X1, Y1), T[..., :3], T[..., 3:4], bk

    # ------------------------------------------------ 1 コマ
    def frame(self, i: int) -> np.ndarray:
        W, H, cn = self.W, self.H, self.cut["name"]
        nm = self.frames[i]
        if nm in COVER:
            return EF.solid(W, H, COVER[nm])
        k = self.cam_index(i)
        cam = self.cam(k)
        pp = plate_path(self.bgd, cn, k)
        plate = np.asarray(Image.open(pp).convert("RGB").resize((W, H)), np.float32) / 255
        fp = front_path(self.bgd, cn, k)
        front = np.asarray(Image.open(fp).convert("RGBA").resize((W, H)), np.float32) / 255 if fp else None
        by = self._nudge(self.person, i)
        w = self._place(self._tint(nm, self.cel(nm)), self.src[nm], k, by)
        rgb, al = w[..., :3], w[..., 3:4]
        bk = None
        if self.book:                  # 手前の机の後ろに入れる。腕の所だけ机の上に出す
            bk = self._place(Image.merge("RGBA", [self.book["im"]] * 4), self.src_at(self.book["at"]), k)[..., 3:4]
            if self.book["arms"]:
                am = self._arm(self.book["arms"], self.book["for"], f"{self.person}_{nm}", nm[len(cn):], self.cel(nm))
                if am is not None:
                    bk = bk * (1 - self._place(Image.merge("RGBA", [am] * 4), self.src[nm], k, by)[..., 3:4])
        wall = self._lift_mask(cam, self.joints(self.src[nm])[0], self._raise_at(i)) if self.lifts else None      # 手前の壁（幕）
        tiles = [t for O in self.others if (t := self._otile(O, i, k))]       # 2 人目からの人（主の人より手前）
        if self.look:
            who = [(self.person, nm, by, al[..., 0], self.pose(self.mot, self.src[nm]), self.src[nm])]
            over = [m[..., 0] for m in (bk, None if wall is None else wall[..., None]) if m is not None]
            for n, (O, box, c, a, b) in enumerate(tiles):
                a_, c_ = self._whole(box, a)[..., 0], self._whole(box, c)
                who.append((O["name"], O["frames"][i], self._nudge(O["name"], i), a_, self.pose(O["mot"], O["src"][O["frames"][i]]), O["src"][O["frames"][i]]))
                over += [] if b is None else [self._whole(box, b)[..., 0]]
                tiles[n] = (O, box, self.look.rim(c_, a_, cam.set)[box[1]:box[3], box[0]:box[2]], a, b)
            rgb = self.look.rim(rgb, al[..., 0], cam.set)
            if self.look.casts:        # 影は、提灯の光と心の中より先に、背景へ落とす
                plate = self._shade(plate, pp, cam, k, who, over)
        # 提灯
        if self.lant:
            plate = self._lanterns(plate, cam, i)
        # 心の中
        for a, b, tgt, keep in self.sinks:
            u = _smooth((i - a) / max(1, b - a)) if i >= a else 0.0
            if u > 0:
                plate = plate * (1 - u) + tgt * u
                if front is not None and keep < 1:
                    front = front.copy()
                    front[..., :3] = front[..., :3] * (1 - u * (1 - keep)) + tgt * u * (1 - keep)
        if bk is not None:
            al = al * (1 - bk)
        fr = plate * (1 - al) + rgb * al
        if wall is not None:
            fr = fr * (1 - wall[..., None]) + plate * wall[..., None]
        for _, (X0, Y0, X1, Y1), c, a, b in tiles:
            a = a if b is None else a * (1 - b)
            fr[Y0:Y1, X0:X1] = fr[Y0:Y1, X0:X1] * (1 - a) + c * a
        if front is not None:
            fr = fr * (1 - front[..., 3:]) + front[..., :3] * front[..., 3:]
        # 光の輪
        for a, e in self.rings:
            fr = self._ring(fr, cam, i - a, e, (al[..., 0], self.joints(self.src[nm])))
        if not any(a <= i < b for a, b in self.inverts):          # 光は、集中線より先に（線の黒をうすめない）。反転（ネガ）の間は入れない
            fr = optics.shine(fr, self.shine, i, self.fps)
        for a, b, every, maps in self.lines:
            q = EF.turn(i, a, b, every, len(maps))
            if q is not None:
                fr = fr * maps[q]
        if any(a <= i < b for a, b in self.inverts):
            fr = 1 - np.clip(fr, 0, 1)
        if i in self.shake:
            fr = _shift(fr, *self.shake[i])
        return np.clip(fr, 0, 1)

    def src_at(self, i: int) -> int:
        """カットのコマ i のカメラのコマ（手前の机を取ったコマ）"""
        return self.cam_index(i)

    def _raise_at(self, i: int) -> float:
        R = self.lift_raise
        if not R:
            return 0.0
        xs = [a for a, _ in R]
        return float(np.interp(i, xs, [dz for _, dz in R]))

    def _lift_mask(self, cam: Cam, hips: np.ndarray, dz: float = 0.0):
        im = Image.new("L", (self.W * 2, self.H * 2), 0)
        d = ImageDraw.Draw(im)
        any_ = False
        for it in self.lifts:
            a, b = np.array(it["from"], float), np.array(it["to"], float)
            z0, z1 = it["z"]
            n = np.array([-(b - a)[1], (b - a)[0]])
            sc = float(n @ (cam.pos[:2] - a))
            sh = float(n @ (hips[:2] - a))
            if sc * sh >= 0:            # カメラと人物が壁の同じ側 → 手前ではない
                continue
            Q = np.array([[*a, z0], [*b, z0], [*b, z1 + 0.03 + dz], [*a, z1 + 0.03 + dz]])
            xy, z = cam.proj(Q)
            if (z < 0.3).any():
                continue
            d.polygon([(float(x) * 2, float(y) * 2) for x, y in xy], fill=255)
            any_ = True
        if not any_:
            return None
        im = im.resize((self.W, self.H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.8))
        return np.asarray(im, np.float32) / 255

    def _ring(self, fr, cam, rel: int, e: dict, cel=None):
        frames = int(e.get("frames", 9))
        col = _rgb(e.get("color", "#fff1cf"))
        out = fr
        R = e["ring"]
        # 真ん中の光（当たった所）
        if 0 <= rel < 4:
            if e.get("flash_at"):   # 描いた絵の当たる所（画面の px）
                cx, cy = float(e["flash_at"][0]), float(e["flash_at"][1])
            else:
                c, _ = cam.proj(np.array(R["center"], float)[None, :])
                cx, cy = c[0]
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / float(e.get("flash_px", 320))
            g = np.exp(-rr * rr * 2.2) * (0.85 * (1 - rel / 4) ** 1.5)
            out = 1 - (1 - out) * (1 - g[..., None] * col)
        for q in range(int(e.get("count", 2))):
            r_ = rel - q * int(e.get("gap", 2))
            if 0 <= r_ < frames and e.get("_parts"):
                p = r_ / max(1, frames - 1)
                dots = dust_layer(cam, R, p, e["_parts"][q], self.W, self.H, rel, vis=self._dust_vis(cam, e, cel))
                glow = _blur(dots, 5)
                k = (1 - p) ** 0.9 * (1.0 if q == 0 else 0.7) * float(e.get("gain", 1.0))
                out = out + (dots * 1.1 + glow * 1.4)[..., None] * col * k
            elif 0 <= r_ < frames:
                p = r_ / max(1, frames - 1)
                line = ring_layer(cam, R, p, self.W, self.H, width=float(e.get("width", 7)) * (1 - 0.6 * p))
                glow = _blur(line, 14)
                k = (1 - p) ** 1.3 * (1.0 if q == 0 else 0.6)
                out = out + (line * 0.95 + glow * 1.6)[..., None] * col * k
        return out

    def _dust_vis(self, cam: Cam, e: dict, cel):
        """光の粒が見えるか（粒ごとに 0 か 1）: カメラから粒までの間に太鼓・台（e["occluders"]）があれば隠す。
        人物の絵の上に来る粒は、近くの関節より奥なら隠す（人物の前を通る粒は見せる）"""
        occ, W, H = e["_occ"], self.W, self.H

        def vis(P, xy, z):
            ok = np.array([0.0 if occ.hidden(cam.pos, q, margin=0.01) else 1.0 for q in P])
            if cel is not None:
                alpha, J = cel
                jxy, jz = cam.proj(J)
                inside = (xy[:, 0] >= 0) & (xy[:, 0] < W) & (xy[:, 1] >= 0) & (xy[:, 1] < H)
                xi = np.clip(np.round(xy[:, 0]).astype(int), 0, W - 1)
                yi = np.clip(np.round(xy[:, 1]).astype(int), 0, H - 1)
                a = np.where(inside, alpha[yi, xi], 0.0)
                d2 = ((xy[:, None, :] - jxy[None, :, :]) ** 2).sum(-1)
                behind = z > jz[d2.argmin(1)] - 0.03
                ok = ok * (1 - ((a > 0.4) & behind))
            return ok
        return vis

    def _lanterns(self, plate, cam: Cam, i: int):
        lan, occ, L = self.lant
        W, H = self.W, self.H
        warm = _rgb(L.get("color", "#ffd089"))
        emit = np.zeros((H, W), np.float32)
        out = plate.copy()
        for q in lan:
            if q["on"] is None or i < q["on"]:
                continue
            u = min(1.0, (i - q["on"]) / 3.0 + 0.34)
            c, z = cam.proj(q["c"][None, :])
            z = float(z[0])
            if z < 0.3:
                continue
            cx, cy = c[0]
            rx = q["r"] / z * cam.f * 1.18
            ry = q["h"] / 2 / z * cam.f * 1.12
            if cx + rx < 0 or cx - rx > W or cy + ry < 0 or cy - ry > H or rx < 0.8:
                continue
            if occ.hidden(cam.pos, q["c"]):
                continue
            x0, x1 = max(0, int(cx - rx - 2)), min(W, int(cx + rx + 3))
            y0, y1 = max(0, int(cy - ry - 2)), min(H, int(cy + ry + 3))
            yy, xx = np.mgrid[y0:y1, x0:x1]
            e = ((xx + 0.5 - cx) / rx) ** 2 + ((yy + 0.5 - cy) / ry) ** 2
            m = np.clip((1.0 - e) / 0.35, 0, 1) * u
            base = out[y0:y1, x0:x1]
            mx = base.max(-1)
            w_ = np.clip((mx - 0.28) / 0.45, 0, 1) * m       # 明るい紙と赤い所ほど光る。黒い口金は光らない
            lit = np.clip(warm * (0.5 + 0.62 * base), 0, 1)
            out[y0:y1, x0:x1] = base * (1 - w_[..., None]) + lit * w_[..., None]
            emit[y0:y1, x0:x1] = np.maximum(emit[y0:y1, x0:x1], w_ * min(1.0, rx / 6))
        sc = W / 1920.0
        for mk in L.get("marks", []):   # 3D の玉のない描いた提灯（画面の px、1920 幅。いつも光る）
            # [cx, cy, rx, ry] は止まった楕円。{"keys": [[コマ, cx, cy, rx, ry], ...], "p": 4} はコマの間をつなぎ（カメラが動くカット）、
            # p は形（2 が楕円、大きいほど角ばる。たる形の大きな提灯に）
            p = 2.0
            if isinstance(mk, dict):
                p = float(mk.get("p", 2.0))
                ks = sorted(mk["keys"], key=lambda r: r[0])
                if i <= ks[0][0]:
                    cx, cy, rx, ry = ks[0][1:5]
                elif i >= ks[-1][0]:
                    cx, cy, rx, ry = ks[-1][1:5]
                else:
                    j = next(n for n in range(1, len(ks)) if ks[n][0] >= i)
                    t = (i - ks[j - 1][0]) / max(1e-9, ks[j][0] - ks[j - 1][0])
                    cx, cy, rx, ry = [a + (b - a) * t for a, b in zip(ks[j - 1][1:5], ks[j][1:5])]
            else:
                cx, cy, rx, ry = mk[:4]
            cx, cy, rx, ry = cx * sc, cy * sc, rx * sc, ry * sc
            x0, x1 = max(0, int(cx - rx - 2)), min(W, int(cx + rx + 3))
            y0, y1 = max(0, int(cy - ry - 2)), min(H, int(cy + ry + 3))
            if x1 <= x0 or y1 <= y0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            e = np.abs((xx + 0.5 - cx) / rx) ** p + np.abs((yy + 0.5 - cy) / ry) ** p
            m = np.clip((1.0 - e) / 0.35, 0, 1)
            base = out[y0:y1, x0:x1]
            w_ = np.clip((base.max(-1) - 0.28) / 0.45, 0, 1) * m
            lit = np.clip(warm * (0.5 + 0.62 * base), 0, 1)
            out[y0:y1, x0:x1] = base * (1 - w_[..., None]) + lit * w_[..., None]
            emit[y0:y1, x0:x1] = np.maximum(emit[y0:y1, x0:x1], w_ * min(1.0, rx / 6))
        if emit.max() > 0:
            g = _blur(emit, float(L.get("glow_px", 26)), down=2) * float(L.get("glow", 0.55))
            out = 1 - (1 - out) * (1 - np.clip(g[..., None] * warm, 0, 1))
        return out

    def runs(self) -> list[list]:
        """露出の表を、同じ絵が続く所ごとに: [[絵の名前, はじめのコマ, コマ数]]"""
        out = []
        for i, nm in enumerate(self.frames):
            if out and out[-1][0] == nm:
                out[-1][2] += 1
            else:
                out.append([nm, i, 1])
        return out

    def tell_rush(self, but=()) -> None:
        """走り・跳びを、3 コマ打ちより粗い絵で見せている所を知らせる"""
        from .previz_between import hot_pics
        at = sorted(set(self.src.values()) | {i for i, _ in self.drawn})
        hot = hot_pics(self.cfg, self.cut, at, self.mot)
        checks.tell_rushes(self.cut["name"], [(a, math.inf if nm in COVER else k, hot.get(self.src.get(nm), False)) for nm, a, k in self.runs()], self.fps,
                           f"露出の表（sheet）で 1 枚を {max(1, round(self.fps / 12))} コマにするか、絵が足りなければ中割りを足します（previz の inbetween の step か frames）", but)

    def footfalls(self) -> list[dict]:
        """足の着くコマ [{"i", "foot", "gain"}]（previz.steps の足運びから）。露出の表で動きの速さを変えたら、その絵の出るコマに合わせる。
        走りの絵をくり返す表では、くり返しのたびに着く。止めた絵の間は着かない（着いた絵を止めたなら、その絵の出るコマ。
        着く前の絵を止めたなら、止めが終わって次の絵が出るコマ。次の絵がなければ、着いていない）"""
        from .previz_steps import in_cut
        got = in_cut(self.steps, self.cut, self.fps)
        if not got:
            raise SystemExit(f"{self.cut['name']}: sfx の at の \"steps\"（1 歩ごとの足音）は、previz の steps（足運び）で歩かせた動きで使います。"
                             + ("このカットの間に、着く足がありません" if self.steps else "art.json の previz に steps を書いて、python -m celkit previz <場面> から動かしてください"))
        turns = _turns(self.runs(), self.src)
        gaps = [(b[0] - a[0], a[3]) for T in turns for a, b in zip(T, T[1:])]
        step = float(np.median([d for d, _ in gaps])) if gaps else 1.0                 # 1 枚の絵が受け持つ、元の動きのコマ数（最後の絵のため）
        pace = float(np.median([n / d for d, n in gaps for _ in range(max(1, round(d)))])) if gaps else 1.0      # 元の 1 コマに、表で何コマ使うか
        out = []
        for T in turns:
            for (j, i, own, n), after in zip(T, [*T[1:], None]):
                d = after[0] - j if after else step
                held = own > 2 * min(d, 2 * step) * min(1.0, pace) + 1      # 元の動きの 2 倍の遅さより、さらに長く見せた絵は、止めた絵（動きが何枚分も先へ飛ぶ所も）
                rate = n / d if after and n == own else pace
                on = [(k, 0.0 if k["i"] - j < 0.5 else own if held else (k["i"] - j) * rate) for k in got if j <= k["i"] < j + d]
                if held:                                      # 止めの間に動きが進んで、足が何度か着いていても、見えるのは次の絵で着いている足だけ
                    on = [x for x in on if not x[1]] + ([x for x in on if x[1]][-1:] if after else [])
                out += [{**k, "i": min(self.n - 1, int(round(i + min(x, n))))} for k, x in on if after or x < n]
        return out

    def sfx_frames(self, s: dict) -> list[tuple]:
        """音 s を鳴らすコマと、大きさの倍: [(コマ, 倍)]。at が "steps" なら、足の着くコマごと（強く着く足ほど大きく）"""
        if s["at"] == "steps":
            return [(k["i"], k["gain"]) for k in self.footfalls()]
        return [(resolve_at(s["at"], self.frames, self.cut["name"], "sfx の at"), 1.0)]

    def tell_again(self) -> None:
        """足音を置いたコマを出す。sfx の at に書いた絵が、露出の表に何度も出るとき、鳴るのは 1 回目だけだと知らせる"""
        for s in self.spec.get("sfx") or []:
            if s["at"] == "steps":
                got = self.footfalls()
                print(f"  ・{self.cut['name']} の足音（{s['file']}）: {len(got)} 歩" + (f"（{'・'.join(k['foot'] + ' ' + str(k['i']) for k in got)} コマ目）" if got else "（足の着く絵が、露出の表にありません）"))
            m = isinstance(s["at"], str) and re.fullmatch(r"\s*([^+\-\s]+)\s*(?:([+\-])\s*(\d+))?\s*", s["at"])
            if m and s["at"] != "steps":
                off = int((m.group(2) or "+") + (m.group(3) or "0"))
                at = [i + off for nm, i, _ in self.runs() if nm == _full(m.group(1), self.cut["name"])]
                if len(at) > 1:
                    print(f"  ・{self.cut['name']} の sfx の at の {s['at']}（{s['file']}）: この絵は、露出の表に {len(at)} 回出ます。鳴らすのは 1 回目の {at[0]} コマ目だけです。"
                          f"ほかの回も鳴らすなら、\"at\": {at[1]} のように、コマ番号で足してください（2 回目から: {'・'.join(map(str, at[1:9]))}{' …' if len(at) > 9 else ''}）")

    def sfx_events(self, t0: float) -> list[dict]:
        self.tell_again()
        ev = []
        for s in self.spec.get("sfx", []):
            for a, g in self.sfx_frames(s):
                ev.append({**s, "t": t0 + a / self.fps, "cut_end": t0 + self.n / self.fps, "label": f"{self.cut['name']}+{a}",
                           **({"gain": float(s.get("gain", 1.0)) * g} if s["at"] == "steps" else {})})
        return ev


# ---------------------------------------------------------------- 書き出し

SR_OUT = 48000   # 編集の音は 48 kHz のステレオ（声の場面は 24 kHz の 1 ch）


def _curve(pts, n: int, sr: int, default: float) -> np.ndarray:
    """[[秒, 値], ...]（音の頭からの秒）→ 1 サンプルごとの値（間はまっすぐつなぐ。前後は端の値のまま）"""
    if not pts:
        return np.full(n, default, np.float64)
    t = np.arange(n) / sr
    xs = [float(a) for a, _ in pts]
    ys = [float(b) for _, b in pts]
    return np.interp(t, xs, ys)


def _sfx_clip(e: dict, scene: Path, k: int) -> np.ndarray:
    """1 つの音（events の 1 つ）→ (サンプル数, 2) の 48 kHz。
    file（builtin:名前 か 場面フォルダからの場所）・start（ファイルの何秒目から）・dur（長さ）・fade_in / fade_out（秒）・
    gain（倍）と gain_db・env（[[秒, dB], ...] 音の頭からの秒で大きさを変える）・lowpass（[[秒, Hz], ...] こもらせる。遠のく音）・
    level（鳴っている所の大きさを、この dB にそろえる。そのあとに gain を掛ける）・loop（dur の長さまでくり返す）"""
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly, lfilter
    from .sfx import SR, load
    src, start, dur = e["file"], float(e.get("start", 0)), float(e.get("dur") or 0)
    if src.startswith("builtin:"):
        y = load(src, scene, seed=k % 4, dur=start + dur if dur else None)
        y = resample_poly(y.astype(np.float64), SR_OUT // gcd(SR_OUT, SR), SR // gcd(SR_OUT, SR))
        y = np.stack([y, y], 1)
    else:
        y, sr = sf.read(scene / src, dtype="float64", always_2d=True)
        y = np.repeat(y, 2, 1) if y.shape[1] == 1 else y[:, :2]
        if sr != SR_OUT:
            g = gcd(SR_OUT, sr)
            y = resample_poly(y, SR_OUT // g, sr // g, axis=0)
    y = y[int(start * SR_OUT):]
    if e.get("loop") and dur and len(y):
        y = np.tile(y, (math.ceil(dur * SR_OUT / len(y)), 1))
    if dur:
        y = y[: int(dur * SR_OUT)]
    y = y.copy()
    n = len(y)
    if not n:
        return y
    if e.get("level") is not None:
        r = active_rms(y)
        if r > 0:
            y *= 10 ** (float(e["level"]) / 20) / r
    for key, head in (("fade_in", True), ("fade_out", False)):
        f = min(n, int(float(e.get(key, 0)) * SR_OUT))
        if f > 0:
            w = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f))
            if head:
                y[:f] *= w[:, None]
            else:
                y[n - f:] *= w[::-1, None]
    if e.get("lowpass"):   # こもらせる（1 次のローパスを 256 サンプルごとに切りかえる）
        hz = _curve(e["lowpass"], n, SR_OUT, 20000.0)
        zi = np.zeros((1, 2))
        for a in range(0, n, 256):
            b = min(n, a + 256)
            c = np.exp(-2 * np.pi * min(float(hz[a]), SR_OUT * 0.45) / SR_OUT)
            for ch in range(2):
                y[a:b, ch], zi[:, ch] = lfilter([1 - c], [1, -c], y[a:b, ch], zi=zi[:, ch])
    g = float(e.get("gain", 1.0)) * 10 ** (float(e.get("gain_db", 0.0)) / 20)
    if e.get("env"):
        g = g * 10 ** (_curve(e["env"], n, SR_OUT, 0.0) / 20)
        return y * g[:, None]
    return y * g


def _loud(y: np.ndarray, w: int) -> np.ndarray:
    """w サンプルごとの大きさ（RMS）"""
    m = y.mean(1) if y.ndim == 2 else y
    n = len(m) // w
    return np.sqrt((m[: n * w].reshape(n, w) ** 2).mean(1)) if n else np.zeros(1)


def active_rms(y: np.ndarray, sr: int = SR_OUT) -> float:
    """鳴っている所（いちばん大きい所の 2 割より大きい所）だけの大きさ。間や余韻の長さに左右されない"""
    r = _loud(y, sr // 50)
    return float(np.sqrt((r[r > r.max() * 0.2] ** 2).mean())) if r.max() > 0 else 0.0


def onset(y: np.ndarray, sr: int = SR_OUT) -> int:
    """声の立ち上がり（いちばん大きい所より 18 dB 小さい大きさを、初めて越える所）のサンプル番号。5 ms きざみ"""
    w = sr // 200
    r = _loud(y, w)
    return int(np.argmax(r > r.max() * 10 ** (-18 / 20))) * w if r.max() > 0 else 0


def _chopped(s: np.ndarray, at: int) -> bool:
    """音 s を at サンプル目で切ると、聞こえる音が切れるか（切る所の大きさが、いちばん大きい所から 30 dB 小さい所までか、
    切ったあとに、14 dB 小さい所までの音が残っている）"""
    w = SR_OUT // 100
    if at >= len(s) - w or at <= 0:
        return False
    r = _loud(s, w)
    return bool(r.max() > 0 and (r[min(len(r) - 1, at // w)] > r.max() * 10 ** (-30 / 20) or r[at // w:].max(initial=0) > r.max() * 10 ** (-14 / 20)))


def _mux(video: Path, events: list[dict], dur: float, scene: Path, out: Path, whole: bool = True, loud: float | None = None) -> Path:
    """音（events）を混ぜて動画に付ける（48 kHz のステレオ）。events がなければ無音を付ける。video は途中の動画で、済んだら消す。
    align が "voice" の音は、声の立ち上がりを時刻に合わせ、置いた所を表示する（カットの終わりを越えたら知らせる）。
    whole: 作品の全部か。一部だけ（--only・見比べの案）なら、終わりで音が切れても、終わりより後に始まっても知らせない
    （全部をつなげば、次のカットで鳴る音なので）。loud: 全体の音の大きさ（LUFS）。書いてあれば、そろえる（celkit/loudness.py）"""
    import soundfile as sf
    from . import loudness
    from .render import write_movie
    from .sfx import lost
    out.parent.mkdir(parents=True, exist_ok=True)
    y = np.zeros((int(dur * SR_OUT) + SR_OUT, 2), np.float64)
    for k, e in enumerate(events):
        s = _sfx_clip(e, scene, k)
        a = int(round(e["t"] * SR_OUT))
        early = 0.0 if e.get("align") == "voice" else e["t"]                    # 声は、始まりより前にはみ出しても、残りを鳴らす（下）
        gone = lost(max(e["t"], early), dur, len(s) / SR_OUT, float(e.get("start", 0))) if whole or not len(s) else ""
        if gone:
            print(f"  ⚠ 音 {e.get('name') or e['file']}（{e.get('label', '')} コマ目から）は、{gone}")
            continue
        if e.get("align") == "voice" and len(s):
            on = onset(s)
            end = e["t"] + (len(s) - on) / SR_OUT
            over = end - e.get("cut_end", 1e9)
            print(f"  声 {e.get('name') or Path(e['file']).name}: {e.get('label', '')} コマ目、{e['t']:.2f}〜{end:.2f} 秒"
                  + (f"（カットの終わりを {over:.2f} 秒 越えている）" if over > 0.005 else ""))
            a -= on
            if a < 0:
                s, a = s[-a:], 0
        elif whole and len(s) and _chopped(s, int(round(dur * SR_OUT)) - a):
            print(f"  ・音 {e.get('name') or e['file']}（{e.get('label', '')} コマ目から）は、まだ鳴っているうちに動画が終わり、残りが切れます"
                  f"（音の終わりは {a / SR_OUT + len(s) / SR_OUT:.2f} 秒、動画は {dur:.2f} 秒）。dur を {max(0.05, dur - a / SR_OUT):.2f} にして fade_out を付けるか、始まりを早めてください")
        if 0 <= a < len(y) and len(s):
            b = min(len(y), a + len(s))
            y[a:b] += s[: b - a]
    y = y[: int(round(dur * SR_OUT))]
    y = loudness.finish(y, loud, whole)
    wav = out.with_name(f"_{out.stem}_{os.getpid()}.wav")      # 途中の音。同じ名前の音のファイルを消さないように
    try:
        sf.write(wav, y.astype(np.float32), SR_OUT, subtype="PCM_24")
        return write_movie(["-i", video, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "256k"], out)      # 音はもう動画の長さ（write_movie の説明）
    finally:
        drop(wav)
        drop(video)


def _spec_for(E: dict, name: str, variant: dict | None = None) -> dict:
    sp = dict((E.get("cuts") or {}).get(name) or {})
    if variant:
        for k in ("sheet", "fx", "sfx", "src", "finish", "light", "bloom"):
            if k in variant:
                sp[k] = variant[k]
        if "shake" in variant:
            sp["fx"] = [{**e, "shake": variant["shake"], **({"amp": variant["amp"]} if "amp" in variant else {})}
                        if "shake" in e else e for e in checks.fx_list(sp.get("fx"), name)]
    return sp


def file_word(s: str) -> str:
    """見比べの組・案の名前 → ファイル名に使う形（ファイル名に使えない記号と空白は _ にする）"""
    return re.sub(r"[\\/:*?\"<>| ]+", "_", s)


def tries_of(E: dict, cuts, only=None) -> dict:
    """見比べ（edit.try）の組。覚え書きの名前（note など）は除く。
    形のまちがいと、ちがう組・案の動画が同じファイル名になって上書きされる書き方は、書き出す前に止める（--only で選んだ組が、ほかの組の動画を消すときも）"""
    out, files = {}, {}
    for g, G in (E.get("try") or {}).items():
        if checks.memo_of(g, G):
            continue
        G = G or {}
        eg = f'"{g}": {{"cut": "c1", "variants": {{"A": {{}}, "B": {{"sheet": "..."}}}}}}'
        V = {v: x or {} for v, x in (G.get("variants") or {}).items() if not checks.memo_of(v, x)}
        if not isinstance(G.get("cut"), str) or G["cut"] not in cuts:
            raise SystemExit(f"previz の edit.try の「{g}」に、見比べるカット（cut）を、previz の cuts にある名前で書いてください（例 {eg}。いまは {json.dumps(G.get('cut'), ensure_ascii=False)}）")
        if not V:
            raise SystemExit(f"previz の edit.try の「{g}」に、案（variants）がありません。1 つ以上書いてください（例 {eg}）")
        out[g], on = {**G, "variants": V}, not only or G["cut"] in only
        for who, f in [(f"組「{g}」の並べた画面", f"try_{file_word(g)}.mp4"), *((f"組「{g}」の案「{v}」", f"try_{file_word(g)}_{file_word(v)}.mp4") for v in V)]:
            was = files.setdefault(unicodedata.normalize("NFC", f).casefold(), (who, on))
            if was[0] != who and (on or was[1]):
                raise SystemExit(f"previz の edit.try: {was[0]}と、{who}は、動画の名前がどちらも {f} になり、片方が上書きされて消えます。どちらかの名前を変えてください"
                                 "\n（動画の名前は try_<組>_<案>.mp4。空白と、: や / などの記号は _ になります。大文字と小文字の違いだけでは、分かれません）")
    return out


def tell_look(cfg: dict, E: dict, shown: list, only=None, plain: bool = False) -> None:
    """人物の色・ふちの光・床の影（finish）と、撮影の仕上げ（light・bloom）を、どのカットに入れるかを知らせる。書きまちがいは、書き出す前に止める"""
    looks = {n: None if (sp := _spec_for(E, n)).get("follow") else look_of(cfg, sp, f"previz の edit.cuts.{n}.finish") for n in shown}
    tries = [look_of(cfg, _spec_for(E, G["cut"], V), f"previz の edit.try.{g}.variants.{v}.finish")
             for g, G in (E.get("try") or {}).items() if not only or G["cut"] in only for v, V in G["variants"].items()]
    on = [n for n, L in looks.items() if L]
    flow = [n for n in shown if _spec_for(E, n).get("follow")]
    off = [n for n in shown if n not in on and n not in flow]
    if on or cfg.get("finish") is not None:
        print(f"  finish（人物の色・ふちの光・床の影）を入れるカット: {'・'.join(on) or 'なし'}" + (f"。入れないカット: {'・'.join(off)}" if off else "")
              + (f"。層を流すカット（{'・'.join(flow)}）には入りません" if flow else ""))
    tell_floor([*looks.values(), *tries])
    glow = {n: shine_of(cfg, _spec_for(E, n), f"previz の edit.cuts.{n}") for n in shown}
    glow |= {f"見比べ {g} の {v}": shine_of(cfg, _spec_for(E, G["cut"], V), f"previz の edit.try.{g}.variants.{v}")
             for g, G in (E.get("try") or {}).items() if not only or G["cut"] in only for v, V in G["variants"].items() if "light" in V or "bloom" in V}
    optics.tell({n: [w for k, w in (("light", "差し込む光"), ("bloom", "にじみ")) if S[k]] for n, S in glow.items()}, plain)
    if plain:
        for d in [cfg["edit"], E, *(E.get("cuts") or {}).values(), *(V for G in (E.get("try") or {}).values() for V in G["variants"].values())]:
            for k in ("light", "bloom") if isinstance(d, dict) else ():
                d.pop(k, None)


def tell_lanterns(cfg: dict, bgd: Path, fx: dict) -> None:
    """lanterns で光らせる提灯が、部屋の絵に描き込まれていて、二重に見えるときの知らせ。fx: {カット: そのカットの fx（案の分も）}"""
    lit = {}
    for c, ls in fx.items():
        for e in [e for e in ls if "lanterns" in e]:
            checks.fx_values(e, c)
            lit.setdefault(c, set()).update(q["rope"] for q in lit_lanterns(cfg, c, e["lanterns"]))
    for r, R in ((cfg.get("bg") or {}).get("rooms") or {}).items():
        if not any(lit.get(c) for c in R["cuts"]):
            continue
        ropes = {it: {c for c in cs if it in lit.get(c, ())} for it, cs in baked_ropes(read_kept(bgd / f"{r}_plan.json"), R, cfg.get("set") or {}).items()}
        ropes = {it: cs for it, cs in ropes.items() if cs}
        if ropes:
            print(f"  ⚠ {'・'.join(sorted(set().union(*ropes.values())))}: 光らせる提灯（{'・'.join(sorted(ropes))}）が、部屋の絵にも描き込まれているので、光る提灯の後ろに、消えた提灯がずれて見えます。"
                  f"previz.bg.rooms の {r} の {rope_fix(ropes, R)}、--bg からやり直して、綱と提灯を丸ごと別の絵にしてください")


def sheet_chart(rows: list[tuple[str, list[str]]], cut: str, W: int, H: int, playhead: int | None = None,
                marks: list[dict] | None = None) -> Image.Image:
    """露出の表を帯で描く（行 = 案、横 = コマ）。原画は濃く、中割りはうすく、白コマは白、黒コマは黒、うその絵は橙"""
    im = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(im)
    n = max(len(r[1]) for r in rows)
    left, right, top, foot, sec = int(W * 0.03), int(W * 0.97), min(110, int(H * 0.12)), min(56, int(H * 0.06)), min(47, int(H * 0.05))
    rh = (H - top - foot) / len(rows)
    s1 = max(12, min(H // 22, int((rh * 0.38 - 2) / 1.3)))                                    # 行が多く、紙が高くても、字は 1 行の高さに収める（行の名前が、下の帯に隠れないように）
    f1, f2 = _font(s1), _font(max(10, H // 34 if s1 >= H // 22 else s1 * 22 // 34))
    cw = (right - left) / n
    title, s0 = f"露出の表 {cut}（横 = コマ、1 マス = 1/24 秒）", s1
    while s0 > 12 and d.textlength(title, font=_font(s0)) > right - left:                      # 幅のせまい紙（縦長の動画の、並べた画面）
        s0 -= 1
    d.text((left, int(top * 0.21)), title, fill=(230, 230, 230), font=_font(s0))
    for ri, (lab, fr) in enumerate(rows):
        y0 = top + ri * rh
        d.text((left, y0 + 2), lab, fill=(240, 240, 240), font=f1)
        by0, by1 = y0 + rh * 0.38, y0 + rh * 0.92
        k = 0
        while k < len(fr):
            e = k
            while e + 1 < len(fr) and fr[e + 1] == fr[k]:
                e += 1
            nm = fr[k]
            short = nm[len(cut):] if nm.startswith(cut) else nm
            col = ((250, 250, 250) if nm == "白" else (0, 0, 0) if nm == "黒" else (52, 52, 58) if nm in ("-", "なし") else (235, 140, 40) if re.search(r"obake|オバケ", nm)
                   else (60, 110, 190) if re.fullmatch(r"k\d+", short) else (140, 170, 210) if re.fullmatch(r"k\d+t\w+", short)
                   else (175, 195, 215))
            x0, x1 = left + k * cw, left + (e + 1) * cw
            d.rectangle([x0 + 1, by0, x1 - 1, by1], fill=col)
            tw = d.textlength(short, font=f2)
            if tw + 6 <= x1 - x0:
                d.text((x0 + 3, by0 + 2), short, fill=(10, 10, 10), font=f2)
            elif nm not in ("-", "なし", "黒") and x1 - x0 >= 6:   # 幅が足りない（1〜3 コマの絵）ときは、名前を縦に寝かせて書く
                t = Image.new("L", (int(tw) + 2, int(f2.size * 1.3)), 0)
                ImageDraw.Draw(t).text((0, 0), short, fill=255, font=f2)
                t = t.rotate(-90, expand=True)
                t = t.crop((0, 0, min(t.width, int(x1 - x0)), min(t.height, max(1, int(by1 - by0) - 2))))
                im.paste((10, 10, 10), (int(x0 + max(0, (x1 - x0 - t.width) / 2)), int(by0) + 2), t)
            k = e + 1
        for mk in (marks or []):
            if mk.get("row") == ri:
                x = left + mk["at"] * cw
                d.polygon([(x, by1 + 2), (x - 6, by1 + 12), (x + 6, by1 + 12)], fill=mk.get("color", (255, 210, 60)))
    for s in range(0, n + 1, 24):
        x = left + s * cw
        d.line([x, top - 6, x, H - sec], fill=(90, 90, 100), width=1)
        d.text((x + 2, H - sec), f"{s // 24}秒", fill=(150, 150, 160), font=f2)
    if playhead is not None:
        x = left + (playhead + 0.5) * cw
        d.line([x, top - 8, x, H - foot], fill=(255, 70, 70), width=2)
    return im


def _length(cfg: dict, E: dict, cuts: dict, bgd: Path, name: str, rough: bool = False) -> int:
    """つなぐカットの長さ（コマ）: 露出の表（なければプリビズのカット）、層を流すカットは流すコマの数。rough: 作りかけのカットなら 0（番号を数えるだけのとき）"""
    sp = _spec_for(E, name)
    try:
        if sp.get("follow"):
            return len(read_kept(bgd / f"{sp['follow']}_follow.json", "先に python -m celkit previz <場面> --bg を動かしてください", need=("travel",))["travel"])
        return len(parse_sheet(sp["sheet"], name)) if sp.get("sheet") else shot_frames(cuts[name], int(cfg.get("fps", 24)))
    except SystemExit:
        if rough:
            return 0
        raise


def run(scene: Path, only=None, dry: bool = False, frames: str | None = None, out_to=None, plain: bool = False) -> None:
    """frames（"40-60"）: 動画は書き出さずに、そのコマだけを 1 枚に並べる（out_to: 書き出す先のファイル）
    plain: 撮影の仕上げ（light・bloom）を入れずに撮る。いつもの版を消さないように、名前に .plain を付ける"""
    tail = ".plain" if plain else ""
    scene = Path(scene)
    cfg = load_cfg(scene)
    E = cfg.get("edit")
    if not E:
        raise SystemExit("art.json の previz に \"edit\"（露出の表と撮影の効果）がありません（書き方は celkit/previz_edit.py の先頭）")
    checks.values(E, {"loudness": checks.LOUDNESS}, "previz の edit")
    art = scene / "art"
    out = art / "src" / "previz"
    ed = out / "edit"
    ed.mkdir(parents=True, exist_ok=True)
    fps = int(cfg.get("fps", 24))
    W, H = cfg.get("size", [1920, 1080])
    cuts = {c["name"]: c for c in cfg["cuts"]}
    cache: dict = {}
    film = [c["name"] for c in cfg["cuts"]] if E.get("film") in (None, [], "") else E["film"]
    if not isinstance(film, list):
        raise SystemExit(f'previz の edit.film は、["c1", "c2"] のように、つなぐカットの名前を [ ] に並べて書いてください（いまは {json.dumps(film, ensure_ascii=False)}）')
    if frames is None:
        tell_sheets(cfg, out, only)
        seq = douga_seq(cfg, out, only)
    E = {**E, "try": tries_of(E, cuts, only) if frames is None else {}}
    lost = [n for n in film if not isinstance(n, str) or n not in cuts and not _spec_for(E, n).get("follow")]
    if lost:
        raise SystemExit(f"previz の edit.film の {'・'.join(map(str, lost))} が、previz の cuts にありません（ある名前: {'・'.join(cuts)}。film は [\"c1\", \"c2\"] のように、つなぐ順に書きます）")
    must_know(only, [*film, *(G["cut"] for G in (E.get("try") or {}).values())], what="previz.edit の film と try ")
    shots, tag, span = [], "", []
    if frames is not None:                      # 選んだコマのあるカットだけを組む
        from . import contact
        shots, tag, span = contact.chosen(frames, [(n, _length(cfg, E, cuts, out / "bg", n, bool(only) and n not in only)) for n in film], only)
        only = list(dict.fromkeys(film[q] for q, *_ in span))
        tell_sheets(cfg, out, only)
        seq = douga_seq(cfg, out, only)
    shown = [n for n in dict.fromkeys([*film, *(G["cut"] for G in E["try"].values())]) if not only or n in only]
    tries = {g: G for g, G in E["try"].items() if not only or G["cut"] in only}
    for n, V in [*((n, None) for n in shown), *((G["cut"], V) for G in tries.values() for V in G["variants"].values())]:
        checks.cut_values(_spec_for(E, n, V), n)
    from . import sfx
    used = [sp for n, sp in (E.get("cuts") or {}).items() if n in film and (not only or n in only)]
    used += [v for G in (E.get("try") or {}).values() if not only or G["cut"] in only for v in G["variants"].values()]
    for sp in used:
        sfx.check_list(sp.get("sfx"), "previz.edit の sfx", '{"at": "k05", "file": "builtin:taiko"}')
    sfx.check([s["file"] for sp in used for s in sp.get("sfx") or []], scene, "previz.edit の ")
    need_plates(out / "bg", cfg, [cuts[n] for n in shown if n in cuts and not (sp := _spec_for(E, n)).get("follow")
                                  and not (sp.get("sheet") and set(parse_sheet(sp["sheet"], n)) <= set(COVER))])      # 白コマ・黒コマだけのカットは、背景が要らない
    print(f"[previz --edit --frames] {len(shots)} コマを 1 枚に並べます（動画は書き出しません）" if shots else
          f"[previz --edit] {len(film)} カット" + ("（--dry: 決めるためのコマだけ）" if dry else ""))
    tell_look(cfg, E, shown, only, plain)
    slow = {}
    for n, sp in ((n, _spec_for(E, n)) for n in shown):          # 絵の枚数が足りないまま、尺をのばしていないか
        for who, s in [("", sp.get("sheet")), *((f" の {o.get('name')}", o.get("sheet")) for o in sp.get("others") or [])]:
            if s:
                slow[n + who] = checks.tell_coarse(n + who, parse_sheet(s, n), fps, COVER)

    names = [nm for nm in film if not only or nm in only]
    tell_lanterns(cfg, out / "bg", {n: [e for sp in [_spec_for(E, n), *(_spec_for(E, n, V) for G in tries.values() if G["cut"] == n for V in G["variants"].values())]
                                        for e in checks.fx_list(sp.get("fx"), n)] for n in shown})
    many = hands(W, H)

    def editor(name, variant=None):
        return CutEditor(scene, cfg, cuts[name], _spec_for(E, name, variant), seq, cache)

    def shoot(e, what):
        """1 カットを、コマの順に: (明るさ, 0〜255 の画面)。いくつかのコマを同時に作る"""
        def one(i):
            fr = e.frame(i)
            return EF.luma(fr), (fr * 255 + 0.5).astype(np.uint8)
        step = Steps(what, e.n)
        for i, got in enumerate(in_turn(one, range(e.n), many)):
            step(i)
            yield got

    # 書き出す前に、どのカットと案も一度組み立てる（書きまちがいや足りない絵を、長い書き出しのとちゅうで知らせない）。そのとき、まだの絵の緑をまとめて抜く
    raw, used = {}, set()
    for n, V in [*((G["cut"], V) for G in tries.values() for V in G["variants"].values()), *((n, None) for n in dict.fromkeys(names))]:
        if _spec_for(E, n).get("follow"):
            continue
        e = editor(n, V)
        if V is None:                                            # 走り・跳びの絵の枚数と、置いたときに人形とずれていた絵
            e.tell_rush(slow.get(n, ()))
            used |= set(e.frames)
        raw |= e.uncut(sorted({i for q, i, _ in shots if film[q] == n}) if shots else e.stills() if dry and V is None else [] if dry else range(e.n))
    tell_off(scene / "art", out, (cfg.get("draw") or {}).get("name", "dancer"), used)
    if raw:
        step = Steps("緑を抜く", len(raw), "枚")
        for i, _ in enumerate(in_turn(lambda j: bool(cut_cel(*j)), raw.values(), many)):
            step(i)
        print(f"  緑を抜いた絵 {len(raw)} 枚 → {ed / '_cels'}（絵を描き直すまで使い回すので、次からは抜きません）")

    def follow_iter(name):
        sp = (E.get("cuts") or {}).get(name) or {}
        plan_p = out / "bg" / f"{sp['follow']}_follow.json"
        again = "先に python -m celkit previz <場面> --bg を動かしてください"
        plan = read_kept(plan_p, again, need=("travel", "layers"))
        cdir = ed / f"_{name}_frames"
        cdir.mkdir(exist_ok=True)
        n = len(plan["travel"])
        push = sp.get("push")
        for L in plan["layers"]:         # 層の絵の差しかえ（"layer_files": {"yagura": "<ファイル>"}。舞台に人を描き足した層など）
            if L["name"] in (sp.get("layer_files") or {}):
                L["file"] = sp["layer_files"][L["name"]]
        pics = {L["name"]: out / "bg" / L["file"] for L in plan["layers"]}
        must_have(pics.values(), f"{name} の流す層の絵", again)
        fine = {k: q for k, p in pics.items() if push and (q := p.with_name(p.stem + "@2x.png")).exists()}     # 寄るコマに使う、細かい絵
        now = {"push": push, "plan": print_of([plan_p]), "files": {k: [p.name, _file_sig(p)] for k, p in pics.items()}, "fine": {k: _file_sig(p) for k, p in fine.items()}}
        frame = lambda i: cdir / f"{i:04d}.png"
        have = 0                         # 前に作ったコマの続きから作る
        while have < n and frame(have).exists():
            have += 1
        sig_p = cdir / "_push.json"      # 寄り（push）を変えたら寄りにかかるコマから、層の絵や流し方を変えたら頭から作り直す
        old = read_kept(sig_p)
        if "plan" in old:
            same = old["plan"] == now["plan"] and old["files"] == now["files"]
        else:                            # 前の版の控え（層の絵は時刻、流し方はコマの時刻で見ていた）
            same = old.get("files") == {k: [p.name, round(p.stat().st_mtime, 1)] for k, p in pics.items()} and \
                all(frame(i).stat().st_mtime >= plan_p.stat().st_mtime for i in range(have))
        if not same:
            have = 0
        if old.get("push") != push or old.get("fine", now["fine"]) != now["fine"]:
            have = min([have] + [x for x in (push_start(old.get("push")), push_start(push)) if x is not None])
        for i in range(have, n):         # 前の絵で作ったコマを先に消し、印を書いてから作る（とちゅうで止まっても、残っているコマは印のとおり）
            if frame(i).exists():
                unmark(frame(i))
        write_json(sig_p, now, indent=None)
        if have < n:
            print(f"  {name}: 層を等倍で流す（{have} コマ目から {n} コマまで。作ったコマは次からも使う）")
            for i, acc in enumerate(follow_frames(out / "bg", plan, scale=1.0, start=have, push=push), start=have):
                im = Image.fromarray((np.clip(acc, 0, 1) * 255).astype(np.uint8))
                if im.size != (W, H):
                    im = im.resize((W, H), Image.LANCZOS)
                im.save(cdir / f"_{i:04d}.png")
                (cdir / f"_{i:04d}.png").replace(cdir / f"{i:04d}.png")   # 書きかけのコマを残さない
        glow = shine_of(cfg, sp, f"previz の edit.cuts.{name}")
        for i in range(n):
            yield optics.shine(np.asarray(Image.open(cdir / f"{i:04d}.png").convert("RGB"), np.float32) / 255, glow, i, fps)

    if shots:                                   # ---- 選んだコマを 1 枚に並べる
        eds = {n: editor(n) for n in only if not _spec_for(E, n).get("follow")}

        def pictures():
            for q in dict.fromkeys(q for q, *_ in shots):
                n, ks = film[q], [i for p, i, _ in shots if p == q]
                if n in eds:
                    yield from in_turn(lambda i: (eds[n].frame(i) * 255 + 0.5).astype(np.uint8), ks, many)
                    continue
                for i, fr in enumerate(follow_iter(n)):          # 層を流すカットは、頭から順に作る（作ったコマは次からも使う）
                    if i in ks:
                        yield (fr * 255 + 0.5).astype(np.uint8)
                    if i >= ks[-1]:
                        break

        sounds = []
        for q in dict.fromkeys(q for q, *_ in span):
            at = next(0 if g is None else g - i for p, i, g in span if p == q)      # カットの始まりの、通しのコマ
            n = film[q]
            for s in _spec_for(E, n).get("sfx") or []:
                ks = [a for a, _ in eds[n].sfx_frames(s)] if n in eds else [int(s["at"])] if is_num(s["at"]) else []
                sounds += [(at + a, Path(s["file"].split(":")[-1]).stem) for a in ks]
        contact.lay(shots, film, pictures(), sounds, fps, Path(out_to) if out_to else ed / f"frames_{tag}{tail}.jpg", span)
        return

    # ---- 見比べる案
    for gname, G in tries.items():
        cn, vs = G["cut"], list(G["variants"].items())
        eds = [(lab, editor(cn, v)) for lab, v in vs]
        n = max(e.n for _, e in eds)
        safe = file_word(gname)
        print(f"  見比べ「{gname}」: " + " / ".join(f"{lab}（{e.n} コマ）" for lab, e in eds)
              + (f"。並べた画面に入るのは、はじめの 3 案です（{'・'.join(lab for lab, _ in eds[3:])} は、案ごとの動画だけ）" if len(eds) > 3 else ""))
        rows = [(lab, e.frames) for lab, e in eds]
        marks = []
        for ri, (_, e) in enumerate(eds):
            for s in e.spec.get("sfx") or []:
                marks += [{"row": ri, "at": a} for a, _ in e.sfx_frames(s)]
        sheet_chart(rows, cn, 1920, 540, marks=marks).save(ed / f"try_{safe}_sheet.png")
        if dry:
            continue
        # 案ごとの等倍（音つき）。コマは並べた画面にも使うので、半分の大きさで取っておく
        small = {}
        for lab, e in eds:
            sl = file_word(lab)
            tmp = ed / f"_try_{safe}_{sl}.mp4"
            small[lab] = []
            with Frames(tmp, W, H, fps) as pr:
                for _, px in shoot(e, f"{gname} の {lab}"):
                    pr.add(px)
                    small[lab].append(Image.fromarray(px).resize((W // 2, H // 2), Image.LANCZOS))
            _mux(tmp, e.sfx_events(0.0), e.n / fps, scene, ed / f"try_{safe}_{sl}{tail}.mp4", whole=False)
        # 並べた 1 画面（左上・右上・左下 = 案、右下 = 露出の表）。音なし。最後のコマで止めて 0.5 秒
        f_lab = _font(30)
        hold = fps // 2
        step = Steps(f"{gname} の並べた画面", n + hold)
        with Frames(ed / f"try_{safe}{tail}.mp4", W, H, fps) as pr:
            for i in range(n + hold):
                step(i)
                ii = min(i, n - 1)
                canvas = Image.new("RGB", (W, H), (12, 12, 14))
                for pi, (lab, e) in enumerate(eds[:3]):
                    fr = small[lab][min(ii, e.n - 1)].copy()
                    dd = ImageDraw.Draw(fr)
                    dd.rectangle([0, 0, 16 + 17 * len(lab) + 60, 44], fill=(0, 0, 0))
                    dd.text((10, 4), f"{lab}  {min(ii, e.n - 1):02d}", fill=(255, 255, 255), font=f_lab)
                    canvas.paste(fr, ((pi % 2) * (W // 2), (pi // 2) * (H // 2)))
                canvas.paste(sheet_chart(rows, cn, W // 2, H // 2, playhead=ii, marks=marks), (W // 2, H // 2))
                pr.add(np.asarray(canvas))
        print(f"    → {ed / f'try_{safe}{tail}.mp4'}（並べた画面）と try_{safe}_<案>{tail}.mp4（等倍・音つき）")

    # ---- つないだ 1 本
    if not names:
        print(f"  {'・'.join(only)} は edit の film に入れていないので、つないだ 1 本は作りません")
        return
    from . import contact
    pos, ends, blank = [i for i, nm in enumerate(film) if not only or nm in only], [], set()      # つなぎ目の一覧（contact.joins）に並べる、カットごとの始まりと終わり
    lone = f"{picked(names) if only else ''}{tail}"
    if dry:
        at, away = 0, []
        for q, nm in zip(pos, names):
            if (E.get("cuts") or {}).get(nm, {}).get("follow"):
                away.append(nm)
                at += _length(cfg, E, cuts, out / "bg", nm, True)
                continue
            e = editor(nm)
            checks.tell_head(nm, e.head_tops(), "描いた", HEAD_FIX)
            see, got = e.ends(), {}
            for i in sorted({*e.stills(), *(see or ())}):
                px = (e.frame(i) * 255 + 0.5).astype(np.uint8)
                Image.fromarray(px).save(ed / f"still_{nm}_{i:03d}{tail}.png")
                if i in (see or ()):
                    got[i] = (i, at + i, contact.small(px))
            if see:
                ends.append((q, nm, got[see[0]], got[see[1]]))
            else:
                blank.add(q)
            sheet_chart([(nm, e.frames)], nm, 1920, 300).save(ed / f"sheet_{nm}.png")
            at += e.n
        contact.joins(contact.pair_up(ends, blank), fps, ed / f"joins{lone}.jpg")
        if away and len(names) > 1:
            print(f"    （層を流すカット {'・'.join(dict.fromkeys(away))} の前後は、--dry を付けずに書き出したときに並べます）")
        print(f"  決めるためのコマ → {ed}")
        return
    tmp = ed / "_edit.mp4"
    t0, events, total, lum = 0.0, [], 0, []
    with Frames(tmp, W, H, fps) as pr:
        for q, nm in zip(pos, names):
            sp = (E.get("cuts") or {}).get(nm) or {}
            if sp.get("follow"):
                k, step, first, px = 0, Steps(nm, len(read_kept(out / "bg" / f"{sp['follow']}_follow.json").get("travel") or [])), None, None
                for fr in follow_iter(nm):
                    step(k)
                    lum.append(EF.luma(fr))
                    px = (fr * 255 + 0.5).astype(np.uint8)
                    first = px if first is None else first
                    pr.add(px)
                    k += 1
                if k:
                    ends.append((q, nm, (0, total, contact.small(first)), (k - 1, total + k - 1, contact.small(px))))
                for s in sp.get("sfx", []):
                    if not is_num(s["at"]):
                        raise SystemExit(f"{nm}: 層を流すカットの sfx の at は、コマ番号（数）で書いてください（いまは {s['at']}）")
                    events.append({**s, "t": t0 + float(s.get("at", 0)) / fps, "cut_end": t0 + k / fps, "label": f"{nm}+{s.get('at', 0)}"})
                print(f"  {nm}: {k} コマ（層を流す）")
            else:
                e = editor(nm)
                checks.tell_head(nm, e.head_tops(), "描いた", HEAD_FIX)
                see, got = e.ends(), {}
                for i, (light, px) in enumerate(shoot(e, nm)):
                    lum.append(light)
                    pr.add(px)
                    if i in (see or ()):
                        got[i] = (i, total + i, contact.small(px))
                if see:
                    ends.append((q, nm, got[see[0]], got[see[1]]))
                else:
                    blank.add(q)
                events += e.sfx_events(t0)
                sheet_chart([(nm, e.frames)], nm, 1920, 300).save(ed / f"sheet_{nm}.png")
                k = e.n
                print(f"  {nm}: {k} コマ")
            t0 += k / fps
            total += k
    EF.print_flashes(lum, fps)
    contact.joins(contact.pair_up(ends, blank), fps, ed / f"joins{lone}.jpg")
    final = _mux(tmp, events, total / fps, scene, ed / f"edit{lone}.mp4", whole=not only, loud=E.get("loudness"))        # 選んだカットだけの動画で、つないだ 1 本を消さない
    print(f"  つないだ 1 本 → {final}（{total} コマ、{total / fps:.2f} 秒）")
