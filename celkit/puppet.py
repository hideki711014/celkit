"""部品をコードで動かして、くり返しの絵（歩き）を 1 コマずつ描く（切り絵のアニメ、カットアウト）。

絵の AI に歩きを 1 枚ずつ描かせると、髪の先・ひだ・しわ・手足の長さが 1 枚ごとに少しずつ変わり、紙の変わり目では体がとぶ。
全身が動き続ける歩きでは、それが 1 秒に何回もちらつく（紙の変わり目でスカーフが 7〜20px とんだ）。
手描きの中割りは前後の絵をなぞるので線が続くが、絵の AI にはそれができない。
ここでは、腕のない体・腕・脚を描かせ、網をかぶせて骨で曲げ、毎コマ動かす。どのコマも同じ線なのでちらつかない。
地面を踏んでいる足は背景と同じ速さで下がるので、すべらない。

1 枚の手足を棒のように振るだけだと、ロボットのように見える。そこで:
  - 手足は、ポーズ違いの絵を何枚か描かせておき（ひじを曲げた腕、ひざを曲げた脚、かかとを上げて靴が折れた脚など）、
    その時のひじ・ひざ・足首・つま先の曲がりにいちばん近い絵を選んで、骨に合わせて曲げる。
    ポーズ違いの絵は、長さや太さが元の絵と少しずつ違って描かれる。骨ごとに、元の絵の長さと太さにそろえてから重ねる。
  - 体は、速さの緩急（高い所で遅く、低い所で速い）、前への傾きのゆれ、頭の小さなうなずき、
    髪の先・スカーフ・スカートのすそが体の動きに遅れてついてくる動き（follow）を入れる。
  - 腕は、上腕 → 前腕 → 手の順に少しずつ遅れて振れ、前へ振るとひじが大きく曲がり、肩も前へ出る。
  - 靴は足の付け根（ball）で折れ、つま先で地面を押す間は、つま先が地面にぺたりとついたまま、かかとが上がる。

art.json（poses[].draw.cycles.<名前>）:
  "walk": {"facing": "right", "step": 2, "count": 18,
    "puppet": {
      "body": {"src": "src/parts/body.png", "at": [x, y], "scale": s,      // 部品の絵の (0,0) を台紙の (x, y) に、s 倍で置く
               "shoulder": [x, y], "hip": [x, y], "waist": y, "hem": y,    // 部品の絵の中の位置
               "over": [[x, y], ...],                                      // 手前の腕より上に重ねる所（襟など。なくてよい）
               "neck": [x, y],                                             // 頭がうなずく軸（これより上が頭。なくてよい）
               "follow": [{"poly": [[x, y], ...], "root": y, "tip": y,     // 体の動きに遅れてついてくる所（髪の先・スカーフ・スカート）
                           "lag": 0.07, "gain": 0.8, "pow": 1}]},          //   root で 0、tip で 1 の重み。lag は 1 回りに対する遅れ
      "arm":  {"src": "...", "scale": s, "joints": [肩, ひじ, 手首], "hand": [x, y],   // まっすぐ下げた腕。hand は指先（なくてよい）
               "variants": [{"src": "...", "joints": [...], "hand": [...]}, ...]},     // ポーズ違い（なくてよい）
      "leg":  {"src": "...", "scale": s, "joints": [股, ひざ, 足首, つま先], "heel": [x, y], "ball": [x, y],  // ball は靴の付け根の底
               "variants": [{"src": "...", "joints": [...], "heel": [...], "ball": [...], "phase": [0.6, 0.92]}, ...]},
                                                                              // phase: 使ってよい時（その脚の 1 回り。0 = かかとが着く）
      "walk": {"stride": 0.33, ...}                                          // WALK の値を上書き
    }}
  ポーズ違いの絵は、元の絵と同じ骨の数で（hand・ball を元の絵に書いたら、ポーズ違いにも書く）。scale は元の絵と同じでよい。
  腕と脚は 1 本ずつ描かせ、手前と奥の両方に使う（奥は少し暗くして、体のうしろに置く）。
  python -m celkit puppet <場面フォルダ> が art/src/draw/<人>_<名前><番号>.png（透明度つき）と <人>_<名前>.json
  （1 枚あたりに地面が動く量。背景の速さ）を書く。そのあと python -m celkit art。

座標: 歩きの計算は、地面を y = 0、上を +y、腰の真下を x = 0、進む向きを +x とする（guide.py と同じ考え。上下だけ逆）。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from .util import must_know, read_json

# 歩き方の既定。長さは背の高さ H に対して、角度は度、時間は 1 回り（2 歩）に対して
WALK = {
    "stride": 0.33,    # 1 歩の長さ（前の足のかかとから、うしろの足のかかとまで）
    "stance": 0.6,     # 1 回りのうち、足が地面についている割合（人は 6 割。両足がつく時間が 1 歩に 1 割ずつある）
    "heel": 0.08,      # かかとで着いてから、足の裏が地面にぺたりとつくまで
    "roll": 0.38,      # かかとが上がりはじめる所（ここから、靴の付け根（なければつま先）を軸に足が回る）
    "toeUp": 14,       # かかとで着くときの、つま先の上がり方
    "toeOff": 32,      # つま先で地面を押すときの、かかとの上がり方
    "bend": 30,        # 靴が付け根で折れる限り（脚の絵に ball があるとき。これより上がると、つま先の先を軸に回る）
    "lift": 0.035,     # 振り出す足の上がる高さ（脚の長さに対して）
    "kick": 0.0,       # 振り出しのはじめに、すねがうしろへはね上がる高さ（ひざが深く曲がる。背の高さに対して）
    "round": 2.0,      # 体がいちばん低い所（両足がつく所）の丸み。大きいほど短く鋭く沈む
    "pelvis": 0.02,    # 腰のひねり（前に出た脚の付け根が前へ出る量）。歩幅のわりに体が沈みすぎないように
    "ahead": 0.01,     # 踏んでいる足を、腰の真下から前へずらす量
    "surge": 0.0,      # 体の速さの緩急（高い所で遅く、低い所で速い。前後にずれる量、背の高さに対して）
    "arm": 17,         # 腕を振る大きさ（前後それぞれ）
    "elbow": [5, 17],  # ひじの曲がり（腕がいちばん後ろのとき、いちばん前のとき）
    "lag": 0.04,       # 腕が脚より遅れる時間
    "lagHand": 0.05,   # 前腕が上腕より遅れる時間（腕がむちのようにしなる）
    "lagWrist": 0.0,   # 手が前腕より遅れる時間（腕の絵に hand があるとき）
    "shoulder": 0.0,   # 腕を前へ振ると、肩が前へ出る量（背の高さに対して）
    "lean": 1.2,       # 体の前への傾き
    "leanVar": 0.0,    # 傾きのゆれ（体がいちばん低い所で前へ）
    "nod": 0.0,        # 頭のうなずき（度。body の neck があるとき）
    "lagHead": 0.04,   # うなずきが、体のいちばん低い所から遅れる時間
    "skirt": 0.05,     # スカートのすそが脚に押されて広がる割合
    "far": 0.9,        # 奥の手足の明るさ
    "grid": 6,         # 網の目の大きさ（台紙の px）
}


# ---------- 網をかぶせて曲げる ----------

def _premul(im: Image.Image) -> np.ndarray:
    a = np.asarray(im.convert("RGBA")).astype(np.float32) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a


def _scaled(path: Path, s: float) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    if abs(s - 1) > 1e-3:
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    return _premul(im)


class Mesh:
    """部品の絵にかぶせる網（台紙の大きさに直した絵の px）。"""

    def __init__(self, img: np.ndarray, grid: int):
        self.img = img
        h, w = img.shape[:2]
        solid = img[..., 3] > 0.004
        xs = np.arange(0, w + grid, grid, dtype=np.float32)
        ys = np.arange(0, h + grid, grid, dtype=np.float32)
        X, Y = np.meshgrid(xs, ys)
        self.v = np.stack([X.ravel(), Y.ravel()], 1)
        nx, ny = len(xs), len(ys)
        tris = []
        for j in range(ny - 1):
            for i in range(nx - 1):
                x0, y0 = int(xs[i]), int(ys[j])
                if not solid[max(0, y0 - 1): y0 + grid + 1, max(0, x0 - 1): x0 + grid + 1].any():
                    continue
                a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1
                tris += [(a, b, d), (a, d, c)]
        self.t = np.array(tris, np.int32)
        self.used = np.unique(self.t)


def _rot(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s], [s, c]], np.float64)


def _unit(d) -> np.ndarray:
    d = np.asarray(d, np.float64)
    return d / max(1e-9, float(np.linalg.norm(d)))


def _ang(u, v) -> float:
    """u から v への向きの変わり（度）。"""
    return math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))


def _bone_tf(r0, r1, p0, p1, across: float = 1.0):
    """休んだ形の骨 r0→r1 を、動かした骨 p0→p1 に重ねる。骨の向きには p の長さに合うまで伸び縮みさせ、
    骨に直角の向きには across 倍にする（ポーズ違いの絵を、元の絵の長さと太さにそろえる）。台紙の px（y は下向き）。"""
    r0, r1, p0, p1 = (np.asarray(x, np.float64) for x in (r0, r1, p0, p1))
    ur, up = _unit(r1 - r0), _unit(p1 - p0)
    ka = float(np.linalg.norm(p1 - p0)) / max(1e-9, float(np.linalg.norm(r1 - r0)))
    Br = np.array([[ur[0], -ur[1]], [ur[1], ur[0]]])
    Bp = np.array([[up[0], -up[1]], [up[1], up[0]]])
    M = Bp @ np.diag([ka, across]) @ Br.T
    return M, p0 - M @ r0


def _render(mesh: Mesh, posed: np.ndarray, canvas: np.ndarray, tint: float = 1.0) -> None:
    """網の頂点を posed（台紙の px）に動かした絵を、canvas（台紙の大きさ、透明度をかけた RGBA）に重ねる。
    三角形ごとに、出口の画素から入口の画素への逆の写し方を書き込み、最後に 1 回だけ引き写す（三角形の境に継ぎ目が出ない）。"""
    import cv2

    posed = posed.astype(np.float32)
    H, W = canvas.shape[:2]
    pu = posed[mesh.used]
    lo = np.floor(pu.min(0)).astype(int) - 2
    hi = np.ceil(pu.max(0)).astype(int) + 3
    x0, y0 = max(0, lo[0]), max(0, lo[1])
    x1, y1 = min(W, hi[0]), min(H, hi[1])
    if x1 <= x0 or y1 <= y0:
        return
    mx = np.full((y1 - y0, x1 - x0), -10.0, np.float32)
    my = np.full_like(mx, -10.0)
    src, dst = mesh.v, posed - np.array([x0, y0], np.float32)
    for tri in mesh.t:
        d = dst[tri]
        bx0, by0 = np.floor(d.min(0)).astype(int) - 1
        bx1, by1 = np.ceil(d.max(0)).astype(int) + 2
        bx0, by0 = max(bx0, 0), max(by0, 0)
        bx1, by1 = min(bx1, x1 - x0), min(by1, y1 - y0)
        if bx1 <= bx0 or by1 <= by0:
            continue
        m = np.zeros((by1 - by0, bx1 - bx0), np.uint8)
        cv2.fillConvexPoly(m, np.round((d - [bx0, by0]) * 16).astype(np.int32), 1, lineType=cv2.LINE_8, shift=4)
        # 三角形の境の画素が、どちらの三角形にも入らずに抜けることがある（細い線のすき間になる）。1 画素ふくらませて塗る。
        # 境のあたりでは、となりの三角形の写し方とほとんど同じ値になるので、継ぎ目は出ない
        m = cv2.dilate(m, np.ones((3, 3), np.uint8))
        yy, xx = np.nonzero(m)
        if not len(yy):
            continue
        A = cv2.getAffineTransform(d.astype(np.float32), src[tri].astype(np.float32))
        px, py = xx + bx0, yy + by0
        mx[py, px] = A[0, 0] * px + A[0, 1] * py + A[0, 2]
        my[py, px] = A[1, 0] * px + A[1, 1] * py + A[1, 2]
    part = cv2.remap(mesh.img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    if tint != 1.0:
        part[..., :3] *= tint
    dst_c = canvas[y0:y1, x0:x1]
    dst_c[:] = part + dst_c * (1 - part[..., 3:4])


def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _cut_weights(v: np.ndarray, J: list, kinds: list[str], widths: list[float], shifts: list[float]) -> np.ndarray:
    """手足の網の重み（頂点 × 骨）。関節ごとに切れ目の線を引き、widths の幅でなめらかに次の骨へ移す。
    切れ目の向き: mid = 前後の骨の間（ひじ・ひざ）、prev = 前の骨に直角（足首・手首）、next = 次の骨に直角（靴の付け根）。"""
    n = len(J) - 1
    w = np.zeros((len(v), n), np.float32)
    rest = np.ones(len(v), np.float32)
    for k in range(1, n):
        dp, dn = _unit(J[k] - J[k - 1]), _unit(J[k + 1] - J[k])
        nr = {"mid": _unit(dp + dn), "prev": dp, "next": dn}[kinds[k - 1]]
        s = (v - (J[k] + nr * shifts[k - 1])) @ nr
        b = widths[k - 1]
        t = np.clip((s + b) / (2 * b), 0, 1)
        t = t * t * (3 - 2 * t)
        w[:, k - 1] = rest * (1 - t)
        rest = rest * t
    w[:, -1] = rest
    return w


def _skin(mesh: Mesh, W: np.ndarray, tfs: list) -> np.ndarray:
    out = np.zeros(mesh.v.shape, np.float64)
    for i, (M, t) in enumerate(tfs):
        out += W[:, i: i + 1] * (mesh.v @ M.T + t)
    return out


def _width(alpha: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """骨 a→b の真ん中あたりの太さ（骨に直角に、絵の端まで測る）。"""
    h, w = alpha.shape
    d = _unit(b - a)
    nrm = np.array([-d[1], d[0]])
    L = float(np.linalg.norm(b - a))
    ws = []
    for t in np.linspace(0.3, 0.7, 9):
        c = a + (b - a) * t
        tot = 0
        for sg in (1, -1):
            r = 0
            while r < L:
                x, y = c + sg * nrm * (r + 1)
                xi, yi = int(round(x)), int(round(y))
                if not (0 <= xi < w and 0 <= yi < h) or alpha[yi, xi] < 0.5:
                    break
                r += 1
            tot += r
        ws.append(tot)
    return float(np.median(ws))


class Limb:
    """手か足 1 本の絵（ポーズ違いの 1 枚）。骨の並び J（台紙の大きさに直した絵の px）と、網の重み。
    腕: 肩・ひじ・手首（・指先）。脚: 股・ひざ・足首（・靴の付け根）・つま先。"""

    def __init__(self, art: Path, d: dict, kind: str, grid: int, scale: float):
        s = float(d.get("scale", scale))
        self.src = d["src"]
        self.mesh = Mesh(_scaled(art / d["src"], s), grid)
        f = lambda p: np.array(p, np.float64) * s
        js = d["joints"]
        if kind == "arm":
            self.J = [f(js[0]), f(js[1]), f(js[2])] + ([f(d["hand"])] if d.get("hand") else [])
            kinds = ["mid", "prev"]
        else:
            self.J = [f(js[0]), f(js[1]), f(js[2])] + ([f(d["ball"])] if d.get("ball") else []) + [f(js[3])]
            kinds = ["mid", "prev", "next"]
        self.heel = f(d["heel"]) if d.get("heel") else None
        L0 = float(np.linalg.norm(self.J[1] - self.J[0]))
        if kind == "arm":
            widths, shifts = [0.16 * L0, 0.04 * L0], [0.0, 0.0]
        else:
            widths, shifts = [0.14 * L0, 0.05 * L0, 0.03 * L0], [0.0, 0.02 * L0, 0.0]
        n = len(self.J) - 1
        self.W = _cut_weights(self.mesh.v, self.J, kinds[: n - 1], widths[: n - 1], shifts[: n - 1])
        a = self.mesh.img[..., 3]
        self.widths = [_width(a, self.J[i], self.J[i + 1]) for i in range(2)]   # 上腕・前腕（ふともも・すね）の太さ
        # 手・靴の大きさを測る長さ（手首 → 指先、かかと → つま先）
        if kind == "arm":
            self.tip = float(np.linalg.norm(self.J[3] - self.J[2])) if len(self.J) > 3 else 1.0
        else:
            self.tip = float(np.linalg.norm(self.J[-1] - self.heel)) if self.heel is not None else 1.0
        self.kind = kind
        self.phase = d.get("phase")   # 使ってよい時（脚: その脚の 1 回りの中の位置 [から, まで]）。なければいつでも
        self.feat = self.features(self.J, self.heel)

    def allowed(self, q: float | None) -> bool:
        if self.phase is None or q is None:
            return True
        a, b = self.phase
        q, a, b = q % 1.0, a % 1.0, b % 1.0
        return a <= q < b if a <= b else (q >= a or q < b)

    def features(self, J, heel=None) -> list[float]:
        """選ぶときに比べる角度（度）。腕: 上腕の振れ・ひじ・手首。脚: ひざ・足首（すねと靴の底）・靴の折れ。"""
        d = [J[i + 1] - J[i] for i in range(len(J) - 1)]
        if self.kind == "arm":
            return [_ang((0.0, 1.0), d[0]), _ang(d[0], d[1]), _ang(d[1], d[2]) if len(d) > 2 else 0.0]
        ball = len(J) == 5
        sole = (J[3] if ball else J[-1]) - heel
        return [_ang(d[0], d[1]), _ang(d[1], sole), _ang(sole, d[-1]) if ball else 0.0]

    def pose(self, master: "Limb", pts: list) -> np.ndarray:
        """骨を pts（台紙の px）に合わせて曲げた網の頂点。長い骨 2 本は元の絵の太さに、手・靴は元の絵の大きさにそろえる。"""
        k_tip = master.tip / self.tip
        tfs = []
        for i in range(len(pts) - 1):
            across = master.widths[i] / self.widths[i] if i < 2 else k_tip
            tfs.append(_bone_tf(self.J[i], self.J[i + 1], pts[i], pts[i + 1], across))
        return _skin(self.mesh, self.W, tfs)


def _pick(limbs: list[Limb], feat: list[float], wts: list[float], q: float | None = None) -> Limb:
    """いまの曲がりに、いちばん近い絵（使ってよい時の絵の中から。元の絵はいつでも使える）。"""
    ok = [L for i, L in enumerate(limbs) if i == 0 or L.allowed(q)]
    return min(ok, key=lambda L: sum(w * abs(a - b) for w, a, b in zip(wts, L.feat, feat)))


ARM_WTS = [0.5, 1.0, 0.3]   # 上腕の振れ・ひじ・手首
LEG_WTS = [1.0, 0.7, 0.5]   # ひざ・足首・靴の折れ


# ---------- 歩きの動き（地面 y = 0、上が +y、進む向きが +x） ----------

def _knee(hip, ankle, L1, L2):
    """股と足首から、ひざ（2 本の骨。ひざは進む向きに曲がる）。届かないときは、まっすぐ伸ばして足首を引き寄せる。"""
    dx, dy = ankle[0] - hip[0], ankle[1] - hip[1]
    d = math.hypot(dx, dy)
    if d > L1 + L2 - 1e-3:
        k = (L1 + L2 - 1e-3) / d
        ankle = (hip[0] + dx * k, hip[1] + dy * k)
        dx, dy, d = dx * k, dy * k, L1 + L2 - 1e-3
    a = math.atan2(dy, dx)
    b = math.acos(max(-1.0, min(1.0, (L1 ** 2 + d ** 2 - L2 ** 2) / (2 * L1 * d))))
    return (hip[0] + L1 * math.cos(a + b), hip[1] + L1 * math.sin(a + b)), ankle


class Walk:
    """足の運び。1 回りの中の位置 q（0 = かかとが地面に着く）で、足首の位置・足の角度（つま先が上がる向きが +）・
    靴の折れ（つま先が上がる向きが +）。踏んでいる間は、地面に着いている点（かかと → 足の裏 → 靴の付け根かつま先）が、
    地面と同じ速さ v（1 回りあたり）で後ろへ下がる。"""

    def __init__(self, P: dict, H: float, heel: tuple, toe: tuple, ball: tuple | None = None):
        self.P, self.H = P, H
        self.S = P["stride"] * H
        self.v = 2 * self.S                         # 1 回り（2 歩）で、地面が下がる量
        self.heel, self.toe = np.array(heel), np.array(toe)   # 足首から見たかかと・つま先（地面の高さの点）
        self.ball = None if ball is None else np.array(ball)
        b = P["stance"]
        self.xc = self.v * b / 2 + self.heel[0] + P["ahead"] * H  # かかとが着く所（踏んでいる間の足首が、腰の下を中心に動く）

    def _stance(self, q: float):
        P, b = self.P, self.P["stance"]
        th0, th1 = math.radians(P["toeUp"]), math.radians(P["toeOff"])
        if q < P["heel"]:  # かかとを軸に、足の裏が下りる
            th = th0 * (1 - _smooth(q / P["heel"]))
            return np.array([self.xc - self.v * q, 0.0]) - _rot(th) @ self.heel, th, 0.0
        if q < P["roll"]:  # 足の裏が地面にぺたり
            return np.array([self.xc - self.v * q, 0.0]) - self.heel, 0.0, 0.0
        th = -th1 * _smooth((q - P["roll"]) / (b - P["roll"]))
        if self.ball is not None:
            bmax = math.radians(P["bend"])
            if -th <= bmax:  # 靴の付け根を軸に、かかとが上がる（つま先は地面についたまま。靴が折れる）
                piv = np.array([self.xc + self.ball[0] - self.heel[0] - self.v * q, 0.0])
                return piv - _rot(th) @ self.ball, th, -th
            # 靴がそれ以上は折れないので、つま先の先を軸に、付け根も浮く
            T = np.array([self.xc + self.toe[0] - self.heel[0] - self.v * q, 0.0])
            return T - _rot(th) @ self.ball - _rot(th + bmax) @ (self.toe - self.ball), th, bmax
        piv = np.array([self.xc + self.toe[0] - self.heel[0] - self.v * q, 0.0])  # つま先を軸に
        return piv - _rot(th) @ self.toe, th, 0.0

    def points(self, A, th, tb):
        """足首・角度・折れから、かかと・つま先（地面の座標）。"""
        heel = A + _rot(th) @ self.heel
        if self.ball is None:
            return heel, A + _rot(th) @ self.toe
        ball = A + _rot(th) @ self.ball
        return heel, ball + _rot(th + tb) @ (self.toe - self.ball)

    def foot(self, q: float):
        """足首 (x, y)、足の角度、靴の折れ（ラジアン）。"""
        q %= 1.0
        b = self.P["stance"]
        if q < b:
            return self._stance(q)
        # 浮いて前へ振り出す: 地面を離れる所と次に着く所を、その前後の速さのままなめらかにつなぐ（Hermite）
        e = 1e-3
        A0, t0, tb0 = self._stance(b - e)
        A0m, _, _ = self._stance(b - 2 * e)
        A1, t1, _ = self._stance(0.0)
        A1p, _, _ = self._stance(e)
        V0, V1 = (A0 - A0m) / e, (A1p - A1) / e
        T = 1 - b
        u = (q - b) / T
        h00, h10, h01, h11 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
        A = h00 * A0 + h10 * T * V0 + h01 * A1 + h11 * T * V1
        A[1] += self.P["lift"] * 0.5 * self.H * math.sin(math.pi * u) ** 2
        # 振り出しのはじめは、すねがうしろへはね上がる（ひざが深く曲がる）。早く上がって、着く前には消える
        A[1] += self.P["kick"] * self.H * math.sin(math.pi * min(1.0, u / 0.7)) ** 2 * (1 - _smooth(u / 0.9))
        th = t0 + (t1 - t0) * _smooth(u)
        tb = tb0 * (1 - _smooth(u / 0.35))   # 靴の折れは、浮いたらすぐ戻る
        # つま先・かかとが地面にめりこまないように
        heel, toe = self.points(A, th, tb)
        low = min(heel[1], toe[1], (A + _rot(th) @ self.ball)[1] if self.ball is not None else 1e9)
        if low < 0:
            A[1] -= low
        return A, th, tb


def _hips(walk: Walk, L: float, Hh: float, surge=None, n: int = 240) -> np.ndarray:
    """1 回りの腰の高さ。踏んでいる足に脚が届く高さまで下げ、なめらかにならす（体の上下のゆれは、ここから決まる）。
    届く高さ c は、両足がつく所で V の字に落ちこむ。全体をぼかしてから一律に下げると、いちばん高い所まで下がって
    踏んでいる脚のひざがずっと曲がったままになる。そこで、V の底だけを放物線で丸める（c より上には出ない）。
    丸め方は WALK の round（いちばん低い所の曲がり。背の高さ × 1 回りあたり）。"""
    from scipy.ndimage import gaussian_filter1d

    P, H = walk.P, walk.H
    c = np.full(n, Hh, np.float64)
    for i in range(n):
        p = i / n
        sx = surge(p) if surge else 0.0
        for q in (p, p + 0.5):
            q %= 1.0
            if q >= P["stance"] + 0.02 and q <= 0.98:
                continue
            A = walk.foot(q)[0]
            dx = A[0] - P["pelvis"] * H * math.cos(2 * math.pi * q) - sx
            c[i] = min(c[i], A[1] + math.sqrt(max(L * L - dx * dx, 0)))
    k = P["round"] * H / (2 * n * n)
    d = np.abs(np.arange(n)[:, None] - np.arange(n)[None, :])
    d = np.minimum(d, n - d).astype(np.float64)
    s = (c[None, :] + k * d * d).min(1)
    s2 = gaussian_filter1d(s, n * 0.01, mode="wrap")
    return s2 - max(0.0, float((s2 - c).max()))


# ---------- 1 コマを描く ----------

class Puppet:
    def __init__(self, art: Path, spec: dict, frame: tuple[int, int]):
        from PIL import ImageDraw
        from scipy.ndimage import gaussian_filter

        self.W, self.Hf = frame
        Wk = dict(WALK)
        Wk.update(spec.get("walk", {}))
        self.P = Wk
        B, A, Lg = spec["body"], spec["arm"], spec["leg"]
        g = int(Wk["grid"])
        # 体: 部品の絵を台紙の大きさに直して置く
        sb = float(B.get("scale", 1.0))
        self.body = Mesh(_scaled(art / B["src"], sb), g)
        bh, bw = self.body.img.shape[:2]

        def poly_mask(pts, blur):
            mk = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(mk).polygon([(x * sb, y * sb) for x, y in pts], fill=255)
            return gaussian_filter(np.asarray(mk, np.float32) / 255, blur)

        def at_vertices(m):
            vi = np.clip(np.round(self.body.v).astype(int), 0, [bw - 1, bh - 1])
            return m[vi[:, 1], vi[:, 0]]

        # over: 体のうち、手前の腕より上に重ねる所（セーラー服の襟など。腕の付け根が襟の下から出るように）。部品の絵の中の多角形
        self.over = None
        if B.get("over"):
            self.over = Mesh(self.body.img * poly_mask(B["over"], 0.7)[..., None], g)
        at = np.array(B.get("at", [0, 0]), np.float64)
        self.body_at = at
        f = lambda p: at + np.array(p, np.float64) * sb  # 体の絵の中の位置 → 台紙
        self.shoulder, self.hipJ = f(B["shoulder"]), f(B["hip"])
        self.waist, self.hem = float(f([0, B["waist"]])[1]), float(f([0, B["hem"]])[1])
        # 頭（neck より上）。うなずきの重み
        self.neck, self.headW = None, None
        if B.get("neck"):
            self.neck = f(B["neck"])
            y = self.body.v[:, 1] + at[1]
            bwid = 14 * sb / 0.45
            self.headW = np.clip((self.neck[1] + bwid - y) / (2 * bwid), 0, 1)
            self.headW = self.headW * self.headW * (3 - 2 * self.headW)
        # 体の動きに遅れてついてくる所
        self.follows = []
        for F in B.get("follow", []):
            m = at_vertices(poly_mask(F["poly"], 6 * sb / 0.45))
            y = self.body.v[:, 1] / sb
            r = np.clip((y - F["root"]) / max(1.0, F["tip"] - F["root"]), 0, 1)
            r = (r * r * (3 - 2 * r)) ** float(F.get("pow", 1.0))
            self.follows.append((m * r, float(F.get("lag", 0.07)), float(F.get("gain", 0.8))))
        # 腕と脚（はじめの 1 枚が元の絵。長さと太さは、この絵にそろえる）
        sa, sl = float(A.get("scale", 1.0)), float(Lg.get("scale", 1.0))
        self.arms = [Limb(art, A, "arm", g, sa)] + [Limb(art, v, "arm", g, sa) for v in A.get("variants", [])]
        self.legs = [Limb(art, Lg, "leg", g, sl)] + [Limb(art, v, "leg", g, sl) for v in Lg.get("variants", [])]
        for L in self.arms[1:] + self.legs[1:]:
            ref = self.arms[0] if L.kind == "arm" else self.legs[0]
            if len(L.J) != len(ref.J):
                raise ValueError(f"{L.src}: 骨の数が元の絵と違います（hand・ball を元の絵と同じように書く）")
        ma, ml = self.arms[0], self.legs[0]
        self.aj, self.lj = ma.J, ml.J
        heel = ml.heel
        # 地面と背の高さ（台紙の px）
        sole = float(heel[1])
        self.ground = float(self.hipJ[1] + (sole - self.lj[0][1]))
        top = np.nonzero(self.body.img[..., 3].max(1) > 0.1)[0][0]
        self.H = self.ground - float(at[1] + top)
        # 歩きの計算は、地面を 0・上を + にした座標で
        up = lambda p: np.array([p[0] - self.lj[0][0], sole - p[1]], np.float64)
        self.L1 = float(np.linalg.norm(self.lj[1] - self.lj[0]))
        self.L2 = float(np.linalg.norm(self.lj[2] - self.lj[1]))
        ank = up(self.lj[2])
        hasball = len(self.lj) == 5
        self.walk = Walk(Wk, self.H, tuple(up(heel) - ank), tuple(up(self.lj[-1]) - ank),
                         tuple(up(self.lj[3]) - ank) if hasball else None)
        self.Hh = float(up(self.lj[0])[1])
        L = (self.L1 + self.L2) * 0.997
        self.hips = _hips(self.walk, L, self.Hh)
        self.p_high = float(np.argmax(self.hips[: len(self.hips) // 2])) / len(self.hips)
        self.p_low = float(np.argmin(self.hips[: len(self.hips) // 2])) / len(self.hips)
        if Wk["surge"]:  # 速さの緩急を入れて、腰の高さを測り直す
            self.hips = _hips(self.walk, L, self.Hh, self.surge)
        self.picks = {}  # 選んだ絵の記録（確かめ用）

    def dip(self) -> float:
        """体の上下のゆれ（背の高さに対して）。"""
        return float(self.hips.max() - self.hips.min()) / self.H

    def surge(self, p: float) -> float:
        """体の前後のずれ（台紙の px）。いちばん高い所で遅く、低い所で速い。"""
        return -self.P["surge"] * self.H * math.sin(4 * math.pi * (p - self.p_high))

    def drop(self, p: float) -> float:
        n = len(self.hips)
        hy = float(np.interp((p % 1.0) * n, np.arange(n + 1), np.r_[self.hips, self.hips[0]]))
        return self.Hh - hy

    def frame(self, p: float) -> np.ndarray:
        """1 回りの中の位置 p（0 = 手前の足のかかとが着く）の絵（台紙の大きさ、透明度をかけた RGBA）。"""
        P, H = self.P, self.H
        drop = self.drop(p)                  # 体が下がる量（台紙の px、下が +）
        hy = self.Hh - drop
        sx = self.surge(p)
        hx = float(self.hipJ[0])
        to_px = lambda q: np.array([hx + q[0], self.ground - q[1]], np.float64)
        canvas = np.zeros((self.Hf, self.W, 4), np.float32)
        lean = math.radians(P["lean"] + P["leanVar"] * math.cos(4 * math.pi * (p - self.p_low)))

        # 体（傾きは股の点を中心に）
        Rb = _rot(lean)  # 台紙の座標（y 下向き）で、正の角度は時計回り＝前へ傾く
        pivot = self.hipJ
        move = np.array([sx, drop])

        def body_pt(q):
            return Rb @ (np.asarray(q, np.float64) - pivot) + pivot + move

        # 脚（奥 → 手前の順に、あとで重ねる）
        ml = self.legs[0]
        J = ml.J
        legs = {}
        for side, q in (("near", p), ("far", p + 0.5)):
            A, th, tb = self.walk.foot(q)
            hipq = (P["pelvis"] * H * math.cos(2 * math.pi * q) + sx, hy)
            K, A2 = _knee(hipq, (A[0], A[1]), self.L1, self.L2)
            if A2 != (A[0], A[1]):
                A = np.array(A2)
            hip_p, K_p, A_p = to_px(hipq), to_px(K), to_px(A)
            # 足の骨: 休んだ形の足首→付け根（→つま先）の向きを、th だけ回す（つま先が上がる向きが +。台紙では反時計回り）
            if len(J) == 5:
                ball_p = A_p + _rot(-th) @ (J[3] - J[2])
                pts = [hip_p, K_p, A_p, ball_p, ball_p + _rot(-(th + tb)) @ (J[4] - J[3])]
            else:
                pts = [hip_p, K_p, A_p, A_p + _rot(-th) @ (J[3] - J[2])]
            heel_p = A_p + _rot(-th) @ (ml.heel - J[2])
            V = _pick(self.legs, ml.features(pts, heel_p), LEG_WTS, q)
            self.picks.setdefault(side + "_leg", []).append(V.src)
            legs[side] = (V, V.pose(ml, pts))

        # 腕（肩は体といっしょに動く）。上腕 → 前腕 → 手の順に、少しずつ遅れて振れる
        ma = self.arms[0]
        arms = {}
        sh0 = body_pt(self.shoulder)
        r = [ma.J[i + 1] - ma.J[i] for i in range(len(ma.J) - 1)]
        amp = math.radians(P["arm"])
        e0, e1 = (math.radians(x) for x in P["elbow"])
        for side, sgn in (("near", -1), ("far", 1)):
            swing = lambda t: sgn * amp * math.cos(2 * math.pi * (p - t))
            bend = lambda x: e0 + (e1 - e0) * (1 + x / amp) / 2
            a = swing(P["lag"])
            fa = a + bend(swing(P["lag"] + P["lagHand"]))          # 前腕の向き（ひじの曲がりは、上腕より遅れる）
            lw = P["lag"] + P["lagWrist"]
            ha = swing(lw) + bend(swing(lw + P["lagHand"]))       # 手の向き（前腕より、さらに遅れる）
            # 前へ振る（a > 0）と、手が進む向き（+x）へ出る。台紙では反時計回り＝負の角度
            sh = sh0 + np.array([P["shoulder"] * H * a / amp, 0.0])
            el = sh + _rot(-a) @ r[0]
            wr = el + _rot(-fa) @ r[1]
            pts = [sh, el, wr] + ([wr + _rot(-ha) @ r[2]] if len(r) > 2 else [])
            V = _pick(self.arms, ma.features(pts), ARM_WTS)
            self.picks.setdefault(side + "_arm", []).append(V.src)
            arms[side] = (V, V.pose(ma, pts))

        # 体の網: スカートが脚に押されて広がる → 遅れてついてくる所 → 頭のうなずき → 体の傾きと上下・前後
        Vf = self.body.v.astype(np.float64) + self.body_at  # 台紙の px
        k_s = np.clip((Vf[:, 1] - self.waist) / max(1.0, self.hem - self.waist), 0, 1) ** 1.5
        pl = p - 0.04
        kn = [self.walk.foot(q)[0][0] for q in (pl, pl + 0.5)]
        spread = abs(kn[0] - kn[1]) / max(1.0, self.walk.S)
        mid = (kn[0] + kn[1]) / 2
        cx = float(self.hipJ[0])
        Vf[:, 0] += k_s * ((Vf[:, 0] - cx) * P["skirt"] * (spread - 0.6) + 0.06 * mid)
        D = lambda t: np.array([self.surge(t), self.drop(t)])
        for w, lag, gain in self.follows:
            Vf += (w * gain)[:, None] * (D(p - lag) - D(p))[None, :]
        if self.headW is not None and P["nod"]:
            nod = math.radians(P["nod"] * math.cos(4 * math.pi * (p - self.p_low - P["lagHead"])))
            Rn = _rot(nod)
            Vf += self.headW[:, None] * ((Vf - self.neck) @ Rn.T + self.neck - Vf)
        body_pts = (Vf - pivot) @ Rb.T + pivot + move

        far = P["far"]
        _render(arms["far"][0].mesh, arms["far"][1], canvas, far)
        _render(legs["far"][0].mesh, legs["far"][1], canvas, far)
        _render(legs["near"][0].mesh, legs["near"][1], canvas)
        _render(self.body, body_pts, canvas)
        _render(arms["near"][0].mesh, arms["near"][1], canvas)
        if self.over is not None:  # 網の頂点は体と同じ並び（同じ大きさの絵・同じ目）なので、体の動かし方をそのまま使う
            _render(self.over, body_pts, canvas)
        return canvas


def _save(canvas: np.ndarray, path: Path, facing: str, hx: float) -> None:
    a = canvas.copy()
    al = a[..., 3:4]
    rgb = np.where(al > 1e-4, a[..., :3] / np.maximum(al, 1e-4), 0)
    out = np.dstack([rgb, al]).clip(0, 1)
    im = Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA")
    if facing == "left":  # 腰の縦の線で左右を返す
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
        sh = round(2 * hx - (im.width - 1))
        im2 = Image.new("RGBA", im.size)
        im2.paste(im, (sh, 0))
        im = im2
    im.save(path)


def cycles(D: dict) -> list[tuple[str, dict]]:
    return [(n, C) for n, C in (D.get("cycles") or {}).items() if C.get("puppet")]


def run(scene_dir: str, only: list[str] | None = None) -> None:
    scene = Path(scene_dir).resolve()
    art = scene / "art"
    spec = read_json(art / "art.json")
    frame = tuple(spec["frame"])
    out = art / "src" / "draw"
    out.mkdir(parents=True, exist_ok=True)
    must_know(only, [n for Pz in spec.get("poses", []) for name, _ in cycles(Pz.get("draw") or {}) for n in (Pz["name"], f"{Pz['name']}_{name}")], what="部品で動かす絵（draw.cycles の puppet）")
    for Pz in spec.get("poses", []):
        for name, C in cycles(Pz.get("draw") or {}):
            if only and f"{Pz['name']}_{name}" not in only and Pz["name"] not in only:
                continue
            pup = Puppet(art, C["puppet"], frame)
            n, facing = int(C.get("count", 36)), C.get("facing", "right")
            for k in range(n):
                _save(pup.frame(k / n), out / f"{Pz['name']}_{name}{k + 1}.png", facing, float(pup.hipJ[0]))
            even = -pup.walk.v / n * (1 if facing == "right" else -1)
            info = {"even": round(even, 3), "count": n, "dip": round(pup.dip(), 4), "height": round(pup.H, 1)}
            (out / f"{Pz['name']}_{name}.json").write_text(json.dumps(info), encoding="utf-8")
            print(f"  {Pz['name']}_{name}: 部品を動かして {n} 枚。地面は 1 枚あたり {even:.2f} px、"
                  f"体の上下のゆれ {pup.dip() * 100:.1f}%（背の高さ {pup.H:.0f} px）")
            for k, v in pup.picks.items():
                if len({*v}) > 1:
                    print(f"    {k}: " + " ".join(Path(s).stem for s in v))
