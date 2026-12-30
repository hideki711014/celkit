"""仕上げ: 背景の写し（`--bg`）に、描いた絵（原画・中割り）を重ねて、1 本の動画にする（python -m celkit previz <場面> --finish）。

- 人物の色: 場面の光に合わせて、明るい所と影の所に別の色を掛ける（夕方なら、明るい所はだいだい、影は紫がかる）。
- ふちの光: 日のある側の、人物のふちに細い光を入れる（日の向きは previz.set.sun と、そのコマのカメラから決める）。
- 人物の影: 描いた絵の形を、日の向きに合わせて床へ倒す（人物の足もとに、カメラの方を向いた板を立てたと考えて、
  床の点から日の方へたどって板に当たる所が、絵の中で人物なら影）。3D の人形の影は使わない（形は描いた絵のまま）。
  影の色は、背景に描かれた影と同じにする（日なたの色に掛ける色）。影は床（set の floor）の上だけ。

    "previz": {
      "finish": {"tint": {"light": "#ffe4c8", "shadow": "#c4b4d8", "amount": 0.7},   人物に掛ける色（明るい所・影の所・掛ける強さ）
                 "rim": {"color": "#ffd49a", "width": 4, "line": 4, "strength": 0.85},   ふちの光（線の内側に width px。line は線の太さ。0 で消す）
                 "shadow": {"color": "#aba8ca", "soft": 1.0,              人物の影の色（日なたに掛ける）とぼかし（px）
                            "painted": true}}   背景にもう描かれた影の所を、二重に暗くしない（影の色 color に近い色みの暗さだけを、描かれた影とみなす。床の目地や模様は、ふつうに影の中に入る）。
                                                          影がとぎれるなら false
    }

同じ色・ふちの光・影は、撮影と編集（--edit。celkit/previz_edit.py）の動画にも入る（Look が、両方の入れ方）。

出すもの（art/src/previz/finish/）: finish.mp4（1920×1080、音なし）。`--dry` なら、カットごとのはじめ・まん中・終わりのコマだけを
stills/ に出す（色や影を決めるとき）。
"""
from __future__ import annotations

import contextlib
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from .previz import cam_u, load_cfg, motion_index, shot_frames
from .previz_bg import douga_seq, front_path, need_plates, plate_path
from .previz_keys import tell_sheets, tell_undrawn
from .util import Steps, hex_rgb, is_num, must_know, picked, read_kept

DEF = {"tint": {"light": "#ffe4c8", "shadow": "#c4b4d8", "amount": 0.7},
       "rim": {"color": "#ffd49a", "width": 4, "line": 4, "strength": 0.85},
       "shadow": {"color": "#aba8ca", "soft": 1.0, "painted": True}}


def finish_of(cfg: dict, at: str = "previz の finish") -> dict:
    """仕上げの設定（previz.finish）。書いていない所は既定にして、色と数の書きまちがいを知らせて止まる"""
    F = cfg.get("finish") or {}
    out = {k: {**d, **{a: v for a, v in (F.get(k) or {}).items() if v is not None}} for k, d in DEF.items()}
    for k, d in DEF.items():
        for a, eg in d.items():
            where, v = f"{at}.{k}.{a}", out[k][a]
            if isinstance(eg, str):
                hex_rgb(v, where, eg)
            elif isinstance(eg, bool):
                if not isinstance(v, bool):
                    raise SystemExit(f"{where} は、true か false で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
            elif not is_num(v) or v < 0:
                raise SystemExit(f"{where} は、{eg} のように、0 以上の数で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
    return out


def sun_of(cfg: dict) -> tuple:
    """日の向き（previz.set.sun の azimuth・elevation。度）"""
    S = (cfg.get("set") or {}).get("sun") or {}
    out = []
    for k, d in (("azimuth", 150), ("elevation", 16)):
        v = d if S.get(k) is None else S[k]
        if not is_num(v):
            raise SystemExit(f"previz の set.sun の {k} は、{d} のように、度の数で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
        out.append(float(v))
    return tuple(out)


def _rgb(h: str) -> np.ndarray:
    return np.array(hex_rgb(h), np.float32) / 255


def _lin(c):
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def _srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, c * 12.92)


def _smooth(u):
    return u * u * (3 - 2 * u)


def follow_add(cut: dict, i: int, fps: int, cfg: dict, joints: list) -> np.ndarray | None:
    """人を追うカメラ（follow）の、カットの i コマ目で見る所に足す量（腰の、前後 0.5 秒の平均。tools/previz_blender.py の hips_avg と同じ）"""
    if not cut["camera"].get("follow"):
        return None
    f, w = motion_index(cfg, round(cut["from"] * fps) + i, len(joints)), fps // 2
    P = np.array([J["Hips"][:2] for J in joints[max(0, f - w): f + w + 1]], float)
    return np.array([*P.mean(0), 0.0])


def cam_pose(c0: dict, c1: dict | None, u: float, add=None):
    """celkit/tools/previz_cam.py と同じカメラ（位置・前・右・上・lens）。add は見る所に足す量（follow_add）。roll は使わないカット向け"""
    def get(k, d):
        a = c0.get(k, d)
        b = c1.get(k, a) if c1 else a
        if isinstance(a, list):
            return np.array([x + (y - x) * _smooth(u) for x, y in zip(a, b)], float)
        return a + (b - a) * _smooth(u)
    yaw, dist, h, lens = get("yaw", 0.0), get("dist", 5.0), get("height", 1.0), get("lens", 35.0)
    aim = get("aim", [0.0, 0.0, 1.0])
    aim = aim if add is None else np.asarray(aim, float) + add
    y = math.radians(yaw)
    ox, oy = get("oval", [1.0, 1.0])
    pos = aim + np.array([math.sin(y) * dist * ox, -math.cos(y) * dist * oy, 0.0])
    pos[2] = h
    fw = aim - pos
    fw /= np.linalg.norm(fw)
    rt = np.cross(fw, [0, 0, 1.0])
    rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    return pos, fw, rt, up, lens * cam_tb(c0, c1, u)[0]


def cam_tb(c0: dict, c1: dict | None, u: float):
    """撮影台の T.B.（celkit/tools/previz_cam.py の tb と同じ）: (lens にかける倍率, shift_x, shift_y)。
    shift は枠の横幅が 1。画面の点は、横 -shift_x·W、縦 +shift_y·W ずれる"""
    T = c0.get("tb")
    if not T:
        return 1.0, 0.0, 0.0
    if c1:
        raise SystemExit("camera の tb は to_camera と一緒に使えません（tb はカメラを動かさず、枠だけを広げる）")
    cx, cy, w = (float(x) for x in T["from"])
    s = _smooth(u)
    cx, cy, w = cx * (1 - s), cy * (1 - s), w + (1 - w) * s
    return 1.0 / w, cx / w, cy / w


def _cel(path: Path, ox: float, oy: float, W: int, H: int):
    """描いた絵（緑の台紙）を枠の大きさに切り、色（0〜1）と透明度（0〜1、ふちはなめらか）にする"""
    im = np.asarray(Image.open(path).convert("RGB"))[round(oy): round(oy) + H, round(ox): round(ox) + W].astype(np.float32) / 255
    mx = np.maximum(im[..., 0], im[..., 2])
    gd = im[..., 1] - mx
    a = np.clip(1 - (gd - 0.06) / 0.16, 0, 1)
    im[..., 1] = np.minimum(im[..., 1], mx + 0.02)   # ふちの緑みを落とす
    return im, a


def tint(rgb, a, light, shadow, amount=0.7):
    """明るい所に light、暗い所に shadow を掛ける（amount: 0 で元のまま、1 で全部）"""
    lin = _lin(rgb)
    L = lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    t = _smooth(np.clip((L - 0.03) / 0.32, 0, 1))[..., None]
    m = _lin(shadow) + (_lin(light) - _lin(shadow)) * t
    m = 1 + (m - 1) * amount
    return _srgb(lin * m)


def _shift(a, d: int):
    """a を横に d px ずらす（+ は右へ）。はみ出しは、はしの値をのばす（画面のはしで切れた人物の、はしの縦の線が光らないように）"""
    if d == 0:
        return a
    if d > 0:
        return np.pad(a, ((0, 0), (d, 0)), mode="edge")[:, :-d]
    return np.pad(a, ((0, 0), (0, -d)), mode="edge")[:, -d:]


def rim(rgb, a, side: int, R: dict):
    """日のある側（side: -1 = 左、+1 = 右）の、人物の線のすぐ内側に光を塗る（線の上には塗らない）"""
    w, gap = int(R.get("width", 4)), int(R.get("line", 4))
    if w <= 0 or side == 0:
        return rgb
    inside = a > 0.5
    # 日の側へ gap px（線の太さ）までは人物の中、gap + w px 進むと外 → 線の内側の帯
    band = inside & (_shift(a, -side * gap) > 0.5) & (_shift(a, -side * (gap + w)) < 0.5)
    L = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    band &= L > 0.18                                   # 黒い線そのものには塗らない
    # 短い切れはしは外す。暗い服のすその段の角などで、ふちの続きがないのに数 px だけ光り、白い点に見える
    import cv2
    _, lab, st, _ = cv2.connectedComponentsWithStats(band.astype(np.uint8), connectivity=8)
    long = np.maximum(st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT]) >= 2 * (gap + w)
    long[0] = False
    band = long[lab]
    m = np.asarray(Image.fromarray((band * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255
    m = (m * (L > 0.18))[..., None]
    k = m * float(R.get("strength", 0.85))
    c = _rgb(R.get("color", "#ffd49a"))
    return 1 - (1 - rgb) * (1 - c * k)


BONES = [("Hips", "Spine1"), ("Spine1", "Spine2"), ("Spine2", "Neck"), ("Neck", "Head"), ("Head", "HeadTop_End"),
         ("Spine2", "LeftShoulder"), ("LeftShoulder", "LeftArm"), ("LeftArm", "LeftForeArm"), ("LeftForeArm", "LeftHand"),
         ("Spine2", "RightShoulder"), ("RightShoulder", "RightArm"), ("RightArm", "RightForeArm"), ("RightForeArm", "RightHand"),
         ("Hips", "LeftUpLeg"), ("LeftUpLeg", "LeftLeg"), ("LeftLeg", "LeftFoot"), ("LeftFoot", "LeftToeBase"), ("LeftToeBase", "LeftToe_End"),
         ("Hips", "RightUpLeg"), ("RightUpLeg", "RightLeg"), ("RightLeg", "RightFoot"), ("RightFoot", "RightToeBase"), ("RightToeBase", "RightToe_End")]


def shadow_mask(a, pos, fw, rt, up, lens, W, H, J, sun, floors, mid=None):
    """人物の影（0〜1、画面の大きさ）。描いた絵の 1 点ずつに、いちばん近い人形の骨の奥行きを借りて 3D の点にし、
    日と反対の向きに床まで落として画面に写す（影の形は描いた絵のまま。人形からは奥行きだけを借りる）。
    J: そのコマの人形の関節 {名前: [x, y, z]}。sun: (方位, 高さ) 度。floors: [(x0, x1, y0, y1, z)]。
    mid: カメラの向きの先が写る所（px。撮影台の T.B. でずれる。書かなければ画面のまん中）"""
    out = np.zeros((H, W), np.float32)
    bones = [(np.array(J[p], float), np.array(J[c], float)) for p, c in BONES if p in J and c in J]
    if not bones or not floors:
        return out
    az, el = math.radians(sun[0]), math.radians(max(1.0, sun[1]))
    v = np.array([math.cos(az) / math.tan(el), math.sin(az) / math.tan(el), 1.0])   # 床から日の方へ 1 m 上がるごとの向き
    f = lens / 36.0 * W
    cx, cy = mid or (W / 2, H / 2)

    def proj(P):
        q = P - pos
        z = q @ fw
        return (q @ rt) / z * f + cx, cy - (q @ up) / z * f, z
    ys, xs = np.nonzero(a > 0.35)
    if len(xs) == 0:
        return out
    # 1 画素を 2×2 に分けて落とす（床で引き伸ばされても穴があかないように）
    dots = np.stack([(xs[:, None] + 0.5 + np.array([-0.25, 0.25, -0.25, 0.25])).ravel(),
                     (ys[:, None] + 0.5 + np.array([-0.25, -0.25, 0.25, 0.25])).ravel()], 1)
    seen = [(proj(A), proj(B)) for A, B in bones]

    def drop(px):
        """点のかたまり px の影が落ちる画面の (縦, 横)。床ごとに"""
        best = np.full(len(px), np.inf)
        depth = np.zeros(len(px))
        for (ax, ay, az_), (bx, by, bz) in seen:
            d = np.array([bx - ax, by - ay])
            L2 = max(1e-6, d @ d)
            t = np.clip(((px[:, 0] - ax) * d[0] + (px[:, 1] - ay) * d[1]) / L2, 0, 1)
            dist = (px[:, 0] - ax - t * d[0]) ** 2 + (px[:, 1] - ay - t * d[1]) ** 2
            k = dist < best
            best[k] = dist[k]
            depth[k] = (az_ + t * (bz - az_))[k]
        P = pos[None, :] + depth[:, None] * (fw[None, :] + ((px[:, 0] - cx) / f)[:, None] * rt[None, :]
                                              - ((px[:, 1] - cy) / f)[:, None] * up[None, :])
        hit = []
        for x0, x1, y0, y1, z in floors:
            h = np.maximum(P[:, 2] - z, 0)
            F = P - h[:, None] * v[None, :]
            F[:, 2] = z
            ok = (F[:, 0] >= x0) & (F[:, 0] <= x1) & (F[:, 1] >= y0) & (F[:, 1] <= y1)
            sx, sy, zf = proj(F[ok])
            k = (zf > 0.05) & (sx >= 0) & (sx < W) & (sy >= 0) & (sy < H)
            hit.append((sy[k].astype(int), sx[k].astype(int)))
        return hit

    with ThreadPoolExecutor(4) as pool:                # 小さなかたまりに分けると、大きく写る人物でも速い（結果は同じ）
        for hit in pool.map(drop, (dots[i:i + (1 << 15)] for i in range(0, len(dots), 1 << 15))):
            for at in hit:
                out[at] = 1.0
    return np.asarray(Image.fromarray((out * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)), np.float32) / 255


def lit_factor(bg, shade=None) -> np.ndarray:
    """背景の床で、もう影に描かれている所は 0、日なたは 1（影を二重に暗くしないため）。
    まわり（約 1/12 の幅）でいちばん明るい所とくらべて、0.72 倍より暗ければ影とみなす。
    shade（影の色。日なたに掛ける 0〜1 の 3 色）を渡すと、暗くなり方の色みが影の色に近い所だけを数える。床の目地・汚れ・模様は、
    暗くても影ではないので、影の中に明るく抜けて残らないように 1 のまま。影の色に色みがない（灰色）ときは見分けられないので、半分だけ弱める"""
    lum = np.array([0.2126, 0.7152, 0.0722], np.float32)
    L = bg @ lum
    H, W = L.shape

    def around(a):                                         # まわりでいちばん明るい所
        sm = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
        ref = sm.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
        return np.maximum(np.asarray(ref, np.float32) / 255, 1e-3)
    lit = np.clip((L / around(L) - 0.72) / 0.18, 0, 1)
    if shade is None or lit.min() >= 1:
        return lit
    c = np.asarray(shade, np.float32)
    c = c / max(float(c @ lum), 1e-3) - 1                  # 影の色みの、灰色からのずれ
    n = float(c @ c)
    like = np.full((H, W), 0.5, np.float32)
    if n > 0.06 ** 2:
        q = bg / around(bg)                                # 日なたに、どんな色が掛かって暗くなったか
        q = q / np.maximum(q @ lum, 1e-3)[..., None] - 1
        s = np.clip((q @ c / n - 0.1) / 0.5, 0, 1)
        like = np.asarray(Image.fromarray((s * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(W / 960)), np.float32) / 255
    return 1 - (1 - lit) * like


def solids_of(items: list[dict]) -> list[tuple]:
    """場所の形のうち、床に大きな影を落とす物（箱・壁・円柱）を、向きのある箱に: [(真ん中の x, y, 向き（rad）, 長さの半分, 厚みの半分, 下の z, 上の z)]"""
    out = []
    for it in items:
        t = it.get("type")
        if it.get("cel"):                                  # セルで描く物は、背景の絵に入らない
            continue
        if t == "box":
            (x0, x1), (y0, y1), (z0, z1) = it["x"], it["y"], it["z"]
            out.append(((x0 + x1) / 2, (y0 + y1) / 2, 0.0, abs(x1 - x0) / 2, abs(y1 - y0) / 2, min(z0, z1), max(z0, z1)))
        elif t == "wall" or t == "cylinder" and "from" in it:
            a, b = it["from"], it["to"]
            r = float(it.get("thick", 0.3)) / 2 if t == "wall" else float(it.get("radius", 0.2))
            z0, z1 = (it.get("z") or (0.0, float(it.get("height", 0.5)))) if t == "wall" else (min(a[2], b[2]) - r, max(a[2], b[2]) + r)
            out.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.atan2(b[1] - a[1], b[0] - a[0]), math.hypot(b[0] - a[0], b[1] - a[1]) / 2, r, z0, z1))
        elif t == "cylinder":
            r = float(it["radius"])
            out.append((*it["at"], 0.0, r, r, *it["z"]))
    return [tuple(float(v) for v in s) for s in out]


def _blocked(P: np.ndarray, D: np.ndarray, far: float, solids: list[tuple], grow: float = 0.0) -> np.ndarray:
    """点 P から D の向きへ、far（D の何倍）までの間に、solids のどれかがあるか。grow: 物を横へ広げる分（m）"""
    hit = np.zeros(len(P), bool)
    for cx, cy, turn, hx, hy, z0, z1 in solids:
        c, s = math.cos(turn), math.sin(turn)
        lo, hi = np.zeros(len(P)), np.full(len(P), far)
        x, y = P[:, 0] - cx, P[:, 1] - cy
        for p, d, a, b in ((c * x + s * y, c * D[:, 0] + s * D[:, 1], -hx - grow, hx + grow), (c * y - s * x, c * D[:, 1] - s * D[:, 0], -hy - grow, hy + grow),
                           (P[:, 2], D[:, 2], z0, z1)):
            d = np.where(np.abs(d) < 1e-9, 1e-9, d)
            u, v = (a - p) / d, (b - p) / d
            lo, hi = np.maximum(lo, np.minimum(u, v)), np.minimum(hi, np.maximum(u, v))
        hit |= lo <= hi
    return hit


def set_shade(bg, cam, sun, floors, solids, mid=None) -> np.ndarray | None:
    """建物など、場所の形（previz.set）が床に落とす広い影が、背景の絵にも描かれていれば、その影の所を 1 にした絵（0〜1）。なければ None。
    lit_factor は、まわりとくらべて影を見つけるので、画面の 1/12 より広い影の中ほどは、日なたとまちがえる。ここでは、形から影の落ちるはずの所を出し、
    そこの色が日なたの床より暗いかを、絵で確かめる（描かれていない影のために、人物の影を消さない）"""
    if not solids or not floors:
        return None
    H, W = bg.shape[:2]
    w = min(W, 240)
    h = max(1, round(H * w / W))
    pos, fw, rt, up, lens = cam
    f, (cx, cy) = lens / 36.0 * W, mid or (W / 2, H / 2)
    X, Y = np.meshgrid((np.arange(w) + 0.5) * W / w, (np.arange(h) + 0.5) * H / h)
    D = (fw + ((X - cx) / f)[..., None] * rt - ((Y - cy) / f)[..., None] * up).reshape(-1, 3)
    near = np.full(len(D), np.inf)
    for x0, x1, y0, y1, z in floors:                       # 画素ごとに、写っている床までの遠さ
        t = np.where(D[:, 2] < -1e-6, (z - pos[2]) / np.minimum(D[:, 2], -1e-6), np.inf)
        t = np.where(np.isfinite(t) & (t > 0.05), t, np.inf)
        p = pos[None, :2] + np.where(np.isfinite(t), t, 0)[:, None] * D[:, :2]
        ok = np.isfinite(t) & (p[:, 0] >= x0) & (p[:, 0] <= x1) & (p[:, 1] >= y0) & (p[:, 1] <= y1)
        near = np.where(ok & (t < near), t, near)
    k = np.nonzero(np.isfinite(near))[0]
    if len(k) == 0:
        return None
    P = pos[None, :] + near[k][:, None] * D[k]
    seen = ~_blocked(np.repeat(pos[None, :], len(k), 0), P - pos, 0.999, solids)      # 物にかくれていない床
    k, P = k[seen], P[seen]
    az, el = math.radians(sun[0]), math.radians(max(1.0, sun[1]))
    v = np.repeat(np.array([[math.cos(az) / math.tan(el), math.sin(az) / math.tan(el), 1.0]]), len(k), 0)
    top, Q = max(s[6] for s in solids), P + [0, 0, 0.01]
    dark, wide = _blocked(Q, v, top + 10, solids), _blocked(Q, v, top + 10, solids, grow=1.0)      # wide: 描いた影のふちは、形とぴったりは合わない
    L = np.asarray(Image.fromarray((np.clip(bg @ np.array([0.2126, 0.7152, 0.0722], np.float32), 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.BOX), np.float32).ravel()[k]
    if min(dark.sum(), (~wide).sum()) < 0.004 * w * h:     # 影か日なたが、ほとんど写っていない（くらべられない）
        return None
    d, b = float(np.median(L[dark])), float(np.median(L[~wide]))
    if d > 0.85 * b:                                       # 絵には、その影が描かれていない
        return None
    out, floor = np.zeros(w * h, np.float32), np.zeros(w * h, bool)
    out[k], floor[k] = np.where(wide, 1 - _smooth(np.clip(((L - d) / (b - d) - 0.35) / 0.3, 0, 1)), 0), True
    im = Image.fromarray((out.reshape(h, w) * 255).astype(np.uint8))
    im = Image.fromarray(np.where(floor.reshape(h, w), np.asarray(im), np.asarray(im.filter(ImageFilter.MaxFilter(3)))).astype(np.uint8))      # 物のきわで、ふちが細く残らないように
    im = im.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))                                                                  # 床の目地のような細い線は、影ではない
    core = im.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(15))                                                               # 床のよごれのような小さな暗い所も数えない（せまい影は lit_factor が見る）
    return np.asarray(ImageChops.darker(im, core).resize((W, H), Image.BILINEAR), np.float32) / 255


def sun_side(pos, fw, rt, sun) -> int:
    az = math.radians(sun[0])
    s = np.array([math.cos(az), math.sin(az), 0.0])
    return -1 if s @ rt < 0 else 1


def sun_seen(rot, sun) -> tuple[float, float]:
    """カメラ（rot: Blender の XYZ の回し方、rad）から見た (日の向き, カメラの向き)。度。
    日の向き: 0 は画面の奥（逆光）、+ は画面の右、±180 はカメラのうしろ。カメラの向き: 0 で +y を見て、左回りに増える。
    カメラの向きに rot の 3 つ目をそのまま使わない（同じ向きに 2 通りの書き方があり、上を向いたカメラでは 180 度ちがうことがある）"""
    (sx, sy, sz), (cx, cy, cz) = ([fn(float(v)) for v in rot] for fn in (math.sin, math.cos))
    right = cz * cy, sz * cy, -sy                                            # 画面の右の向き
    fx, fy = -(cz * sy * cx + sz * sx), -(sz * sy * cx - cz * sx)           # 見ている向きの、床にそった分
    if math.hypot(fx, fy) < 1e-3:                                           # 真上か真下を見ている。画面の右から決める
        fx, fy = -right[1], right[0]
    az, el = (math.radians(v) for v in sun)
    x = right[0] * math.cos(az) + right[1] * math.sin(az) + right[2] * math.tan(min(el, math.radians(80)))      # 横に倒した画面（roll）では、日の高さも左右に効く
    y = (fx * math.cos(az) + fy * math.sin(az)) / math.hypot(fx, fy)
    return math.degrees(math.atan2(x, y)), math.degrees(math.atan2(-fx, fy))


def sun_words(d: float) -> tuple[str, str]:
    """日の向き d（sun_seen）の言い方（知らせの日本語、渡す文の英語）"""
    a, (jp, en) = abs(d), ("右", "right") if d >= 0 else ("左", "left")
    if a < 10:
        return "画面の奥の、ほぼまん中", "from far behind the scene, near the center of the picture"
    if a < 70:
        return f"画面の{jp}の奥", f"from the {en}, from behind the scene"
    if a <= 110:
        return f"画面の真横の{jp}", f"from the {en} side"
    if a < 170:
        return f"画面の{jp}の手前（カメラの側）", f"from the {en}, from the camera's side"
    return "カメラのうしろ", "from behind the camera"


_SUN = r"\b(?:sun|sunlight|sunset|sunrise|sunbeams?|moon|moonlight)\b"
SUN_SAID = (_SUN + r"[^.;,]{0,30}?\b(?:from|at|in|to|toward)\b[^.;,]{0,20}?\b(left|right)\b(?!\s+(?:wall|building|house|face))",      # the sun from the far left
            r"\b(?:sun|moon)\s+(?:is\s+|sits\s+|hangs\s+)?(?:low\s+|high\s+)?on\s+the\s+(?:far\s+)?(left|right)\b(?!\s+(?:wall|building|house|face))",
            r"\b(left|right)(?:[- ](?:hand|side))?[- ](?:low\s+)?(?:sun|sunlight|moonlight)\b",
            r"(?:日|太陽|月)(?:の光|差し|ざし)?(?:は|が|を)[^。、,.]{0,6}?(左|右)")


def sun_said(say: str) -> set:
    """場所の説明の文が、日（月）を左右のどちらと書いているか: {"left", "right"} のうち書いてあるもの"""
    got = {m.lower() for p in SUN_SAID for m in re.findall(p, say or "", re.I)}
    return {{"左": "left", "右": "right"}.get(g, g) for g in got}


class Look:
    """人物の色・ふちの光・床の影の入れ方（--finish と --edit で同じ）。cam は、カメラの (pos, fw, rt, up, lens)"""

    def __init__(self, cfg: dict, at: str = "previz の finish"):
        F, self.sun = finish_of(cfg, at), sun_of(cfg)
        self.light, self.shade, self.amount = _rgb(F["tint"]["light"]), _rgb(F["tint"]["shadow"]), float(F["tint"]["amount"])
        self.edge, self.dark, self.soft = F["rim"], _rgb(F["shadow"]["color"]), float(F["shadow"]["soft"])
        self.painted = F["shadow"]["painted"]
        items = (cfg.get("set") or {}).get("items") or []
        self.floors, self.solids = [(*it["x"], *it["y"], float(it.get("z", 0))) for it in items if it.get("type") == "floor"], solids_of(items)
        self.casts = bool((self.dark < 1).any() and self.floors)

    def color(self, rgb, a):
        return tint(rgb, a, self.light, self.shade, self.amount)

    def rim(self, rgb, a, cam):
        return rim(rgb, a, sun_side(*cam[:3], self.sun), self.edge)

    def cast(self, a, cam, J, mid=None) -> np.ndarray:
        """人物 a（画面に置いた濃さ）が床に落とす影（0〜1）"""
        sm = shadow_mask(a, *cam, a.shape[1], a.shape[0], J, self.sun, self.floors, mid)
        if self.soft > 0:
            sm = np.asarray(Image.fromarray((sm * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(self.soft)), np.float32) / 255
        return sm

    def lit(self, bg, cam=None, mid=None):
        """影を落としてよい所（1）と、もう影が描かれている所（0）。painted が false なら、どこにも落とす。cam・mid: 背景を写したカメラ（cast と同じ。建物の広い影も見る）"""
        if not self.painted:
            return 1.0
        wide = set_shade(bg, cam, self.sun, self.floors, self.solids, mid) if cam is not None else None
        lit = lit_factor(bg, self.dark)
        return lit if wide is None else lit * (1 - wide)

    def ground(self, bg, sm, lit=None):
        """背景に影 sm を落とす（lit: self.lit(bg)）"""
        return bg * (1 - (sm * (self.lit(bg) if lit is None else lit))[..., None] * (1 - self.dark))


def tell_floor(looks: list) -> None:
    """影を入れたいのに、影を落とす床がないときの知らせ。looks: Look か None の並び"""
    if any(L and (L.dark < 1).any() and not L.floors for L in looks):
        print('  床の影は入りません（previz の set の items に、影を落とす床 {"type": "floor", "x": [-3, 3], "y": [-3, 3], "z": 0} がありません。'
              "箱で作った床なら、上の面より 0.001 低い z で足します）")


def run(scene: Path, only=None, dry: bool = False) -> None:
    from .render import Frames
    scene = Path(scene)
    art = scene / "art"
    cfg = load_cfg(scene)
    look = Look(cfg)
    out = art / "src" / "previz"
    bgd = out / "bg"
    fin = out / "finish"
    (fin / "stills").mkdir(parents=True, exist_ok=True)
    fps = int(cfg.get("fps", 24))
    W, H = cfg.get("size", [1920, 1080])
    name = (cfg.get("draw") or {}).get("name", "dancer")
    meta = read_kept(out / "keys" / "keys.json", "先に python -m celkit previz <場面> --keys を動かしてください", need=("cuts", "over", "offset"))
    ox, oy = meta["offset"]
    mot = read_kept(out / "motion.json", "先に python -m celkit previz <場面> を動かしてください", need=("joints",))
    must_know(only, [c["name"] for c in cfg["cuts"]], what="previz の cuts ")
    tell_sheets(cfg, out, only)
    seq = douga_seq(cfg, out, only)
    cuts = [c for c in cfg["cuts"] if not only or c["name"] in only]
    if not all(plate_path(bgd, c["name"], 0) for c in cuts):
        raise SystemExit("背景の写しがありません。先に celkit previz <場面> --bg で背景を作る")
    need_plates(bgd, cfg, cuts)
    for c in cuts:
        note = tell_undrawn(art, out, name, c["name"], seq.get(c["name"], []), shot_frames(c, fps))
        if note:
            print(f"  ⚠ {note}")
    print(f"[previz --finish] {len(cuts)} カット。人物の色・ふちの光・影を入れて重ねる" + ("（--dry: 決めるためのコマだけ）" if dry else ""))
    tell_floor([look])
    cache = {}
    mp4 = fin / f"finish{picked(c['name'] for c in cuts) if only else ''}.mp4"        # 選んだカットだけの動画で、全部の仕上げを消さない
    with contextlib.nullcontext() if dry else Frames(mp4, W, H, fps) as proc:
        for cut in cuts:
            cn = cut["name"]
            n = shot_frames(cut, fps)
            hold = int(round(float(cut.get("hold", 0)) * fps))
            have = [(i, nm) for i, nm in seq.get(cn, []) if (art / "src" / "draw" / f"{name}_{nm}.png").exists()]
            pick, step = {0, n // 2, n - 1} if dry else None, Steps(cn, n + hold)
            for i in range(n + hold):
                ii = min(i, n - 1)
                if pick is not None and (i >= n or ii not in pick):
                    continue
                if cut["camera"].get("tb"):
                    raise SystemExit(f"{cn}: tb（撮影台の T.B.）のカットは、この仕上げではまだ写せません（影の位置がずれる）。--edit を使う（色・ふちの光・影も入ります）")
                cam = cam_pose(cut["camera"], cut.get("to_camera"), cam_u(cut, ii, fps))
                bg = np.asarray(Image.open(plate_path(bgd, cn, ii)).convert("RGB").resize((W, H)), np.float32) / 255
                ks = [x for x in have if x[0] <= ii]
                if ks:
                    j, nm = ks[-1]
                    if nm not in cache:
                        cache.clear()
                        rgb, a = _cel(art / "src" / "draw" / f"{name}_{nm}.png", ox, oy, W, H)
                        cache[nm] = (look.color(rgb, a), a)
                    rgb, a = cache[nm]
                    rgb = look.rim(rgb, a, cam)
                    mf = motion_index(cfg, round(cut["from"] * fps) + j, len(mot["joints"]))
                    if look.casts:
                        near = follow_add(cut, j, fps, cfg, mot["joints"])       # 絵は、描いたコマのカメラで置いてある。影も、そのコマの足もとに合わせる
                        at = cam if near is None else cam_pose(cut["camera"], cut.get("to_camera"), cam_u(cut, j, fps), near)
                        back = cam if near is None else cam_pose(cut["camera"], cut.get("to_camera"), cam_u(cut, ii, fps), follow_add(cut, ii, fps, cfg, mot["joints"]))
                        bg = look.ground(bg, look.cast(a, at, mot["joints"][mf]), look.lit(bg, back))
                    fr = bg * (1 - a[..., None]) + rgb * a[..., None]
                else:
                    fr = bg
                fp = front_path(bgd, cn, ii)
                if fp is not None:   # 人物より手前の物（previz.bg.fg の "front"。太鼓など）を上に重ねる
                    f4 = np.asarray(Image.open(fp).convert("RGBA").resize((W, H)), np.float32) / 255
                    fr = fr * (1 - f4[..., 3:]) + f4[..., :3] * f4[..., 3:]
                px = (np.clip(fr, 0, 1) * 255 + 0.5).astype(np.uint8)
                if dry:
                    Image.fromarray(px).save(fin / "stills" / f"{cn}_{ii:04d}.png")
                else:
                    proc.add(px)
                step(i + 1)
            print(f"  {cn}: {'決めるためのコマ' if dry else str(n + hold) + ' コマ'}")
    print(f"  決めるためのコマ → {fin / 'stills'}" if dry else f"  仕上げ → {mp4}")
