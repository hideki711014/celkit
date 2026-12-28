"""歩き・走りの足運び（previz の "steps"）。1 歩ずつ、歩幅と、足の着く時刻を決める。

足の着く所と時刻から、腰の進み・上下・体の傾き・脚・腕を計算で出す。着いた足は、離れるまで床の同じ所から動かない（足すべりがない）。
立った形から始まり、書いた歩を全部歩くと、もう片方の足をそろえて止まる。走り出しは前へ傾き、止まるときは足を前に着いて腰を落とす。

    "previz": {
      "character": "builtin:doll", "doll": {"height": 1.5},
      "steps": {
        "at": 0.5,                          歩き出す時刻（動きの秒。cuts の from・to と同じ数え方）
        "first": "R",                       1 歩目の足（R か L。既定 R）
        "gait": "run",                      run（走る）か walk（歩く）。書かなければ、いちばん速い所の速さで決める
        "list": [
          {"len": 0.6, "sec": 0.42},                        1 歩: len = 歩幅（m。前の足が着いた所から、この足が着く所まで）
          {"len": 1.0, "sec": 0.36},                              sec = 前の足が着いてから、この足が着くまでの秒（1 歩目は at から）
          {"len": 1.3, "sec": 0.33, "times": 6},                  times = 同じ歩を何歩くり返すか
          {"len": 0.9, "sec": 0.36, "sink": 0.10},                sink = この足が着いたあと、腰をどれだけ落とすか（m。書かなければ速さの変わり方から決まる）
          {"len": 0.4, "sec": 0.42, "sink": 0.14},
          {"stand": 0.8},                                   止まって、足をそろえて立つ秒（また歩き出すとき）
          {"len": 0, "sec": 0.4, "turn": 45, "times": 2}          turn = この 1 歩で体の向きを何度変えるか（+ は、その人の左手の側へ。len 0 なら、その場で足を踏みかえて回る）
        ]
      },
      ...
    }

- 歩き出す所と向きは、マネキンなら、その時刻の doll の poses の move と face。歩いたあとは、着いた所と向きが次の形に引きつがれる。
- 腕は、脚と逆に振る。poses に腕の形（wave など）や look を書けば、その時刻の腕と顔はそちらになる（走りながら手をのばす、など）。
- 走りの途中から見せるカットは、at を from より前にする。走ったまま画面を出るカットは、to のあとまで歩を書いておく。
- 跳ぶ 1 歩は、sec を長くする（足が床を離れている時間から、跳ぶ高さが決まる）。

この台本は Blender の中（tools/previz_blender.py）からも読むので、numpy のほかは使わない。
座標: 人物の正面が -y、左手の側が +x、上が z。向き（度）は + が左手の側（カメラの yaw・doll の face と同じ）。
"""
from __future__ import annotations

import math

import numpy as np

G = 9.8
HZ = 240                 # 計算の細かさ（1 秒に何回）
BRAKE, PUSH = -13.0, 20.0       # 体の傾きの限り（度。後ろ・前）
LOWEST = 0.62            # 足を前後に開いたとき、腰をここまで下げてよい（脚の長さの何倍か）。これより下がる歩幅は、届かないとみる
RUN_SPEED = 2.0          # 脚の長さ 0.84 m の人が、歩きから走りに変わる速さ（m/秒。脚の長さの平方根で変わる）
SAME = 1e-6              # 同じ時刻とみる差（秒）。1 歩ずつ足していった時刻と、コマ番号 ÷ 24 は、計算の丸めでわずかに食い違う


# ------------------------------------------------ 小さな道具
def _fwd(a):
    return np.array([math.sin(a), -math.cos(a)])


def _left(a):
    return np.array([math.cos(a), math.sin(a)])


def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


def _ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def _pchip(x, y, t):
    """点を通る、行きすぎないなめらかな線（はしは止まる）。y は (n,) か (n, 次元)"""
    x, y, t = np.asarray(x, float), np.asarray(y, float), np.asarray(t, float)
    one = y.ndim == 1
    y = y[:, None] if one else y
    h, d = np.diff(x)[:, None], np.diff(y, axis=0) / np.diff(x)[:, None]
    m = np.zeros_like(y)
    a, b = d[:-1], d[1:]
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    ok = a * b > 0
    m[1:-1] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, a, 1) + w2 / np.where(ok, b, 1), 1), 0)
    out = _hermite(x, y, m, t)
    return out[:, 0] if one else out


def _hermite(x, y, m, t):
    """点 (x, y) と傾き m を通る 3 次の線。外側は、はしの値のまま"""
    t = np.clip(t, x[0], x[-1])
    i = np.clip(np.searchsorted(x, t, side="right") - 1, 0, len(x) - 2)
    h = (x[i + 1] - x[i])[:, None]
    s = (t - x[i])[:, None] / h
    return ((2 * s ** 3 - 3 * s ** 2 + 1) * y[i] + (s ** 3 - 2 * s ** 2 + s) * h * m[i]
            + (-2 * s ** 3 + 3 * s ** 2) * y[i + 1] + (s ** 3 - s ** 2) * h * m[i + 1])


def _soft(v, sec):
    """時間の方向に、sec（秒）のはばでならす"""
    r = max(1, round(3 * sec * HZ))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / (sec * HZ)) ** 2)
    k /= k.sum()
    v = np.asarray(v, float)
    p = np.pad(v, [(r, r)] + [(0, 0)] * (v.ndim - 1), mode="edge")
    return np.convolve(p, k, "valid") if v.ndim == 1 else np.stack([np.convolve(p[:, c], k, "valid") for c in range(v.shape[1])], 1)


def _angle(a, b, u):
    return a + (b - a) * u


# ------------------------------------------------ 足運び
class Gait:
    """spec: {"at", "first", "gait", "list": [歩…]}（celkit/previz_steps.py が確かめた形）。
    rest: 動かす前（手を横に広げた形）の、骨の頭の場所 {"Hips": [x, y, z], "LeftUpLeg": …}（m、床が 0）。place・face: 歩き出す所と向き"""

    def __init__(self, spec: dict, rest: dict, place=(0.0, 0.0), face: float = 0.0):
        R = {k: np.asarray(v, float) for k, v in rest.items()}
        self.hips0 = R["Hips"]
        self.side = {}
        for s, name in (("L", "Left"), ("R", "Right")):
            self.side[s] = {k: R[name + b] - [self.hips0[0], self.hips0[1], 0] for k, b in (("U", "UpLeg"), ("K", "Leg"), ("A", "Foot"), ("B", "ToeBase"))}
        U, K, A = (self.side["L"][k] for k in "UKA")
        self.l1, self.l2 = float(np.linalg.norm(K - U)), float(np.linalg.norm(A - K))
        self.leg = self.l1 + self.l2
        self.k = self.leg / 0.766                       # 体の大きさ（元の寸法のマネキンが 1）
        self.wide = abs(A[0]) + math.sin(math.radians(3)) * (U[2] - A[2])      # 立っているときの、真ん中から足首までの横の幅
        self.stand = float(self.hips0[2] - (U[2] - A[2]) + math.sqrt(max(1e-6, (U[2] - A[2]) ** 2 - (self.wide - abs(U[0])) ** 2)))
        early: dict = {}                                # 走りで、脚がのびきる前に離れるように早めた時刻 {何歩目（0 は、はじめに押す足）: 秒}
        for _ in range(6):
            self.plan(spec, np.asarray(place, float), math.radians(face), early)
            late = {n: t for n, (_, t, back, run) in self.short.items() if back and run and t < early.get(n, 1e9)}
            if not late:
                break
            early.update(late)

    # -------------------------------- 足の着く所・離れる時刻
    def plan(self, spec, C, a, early):
        self.contacts: list[dict] = []                  # 足の着く所: {"n": 何歩目, "t": 秒, "foot": R か L, "at": 床の [x, y], "speed": m/秒, "hard": 着く強さ}（止まるときにそろえる足には "close": True）
        self.spans: list[tuple] = []                    # 歩いている間（秒。歩き出しから、足をそろえて立つまで）
        self.short: dict = {}                           # 脚が届かない歩: {何歩目: (腰から足首までの、床の上での長さ（m）, 届かなくなる時刻, 足が後ろか, 走りか)}
        big = math.sqrt(self.leg / 0.84)
        t, foot, n = float(spec["at"]), spec.get("first", "R"), 0
        self.plants = {"L": [], "R": []}
        for f in "LR":
            self.plants[f].append(self._plant(C, a, f, -1e9, self.wide, 0, 0))
        groups, now = [], []
        for st in [*spec["list"], {"stand": 0.0}]:
            if "stand" in st:
                if now:
                    groups.append((now, float(st["stand"])))
                elif groups:
                    groups[-1] = (groups[-1][0], groups[-1][1] + float(st["stand"]))
                now = []
            else:
                now += [st] * int(st.get("times", 1))
        path_t, path_c, path_a, zk = [t - 1.0, t], [C, C], [a, a], [(t - 1.0, self.stand, 0.0), (t, self.stand, 0.0)]
        run_t, run_v = [t - 1.0, t], [0.0, 0.0]          # 走りらしさ（0〜1）
        for steps, rest in groups:
            m, start = len(steps), t
            T = [float(s["sec"]) for s in steps]
            V = [float(s["len"]) / x for s, x in zip(steps, T)]
            fast = max(abs(v) for v in V)
            run = spec["gait"] == "run" if spec.get("gait") else fast > RUN_SPEED * big
            close = min(0.5, max(0.3, 1.1 * T[-1]))      # 最後に、もう片方の足をそろえる
            T.append(close)
            V.append(0.0)
            c = [t + sum(T[: j + 1]) for j in range(m + 1)]
            acc = [(V[j + 1] - V[j]) / (0.5 * (T[j] + T[j + 1])) for j in range(m)]
            stance = []
            for j in range(m):
                v = abs(0.5 * (V[j] + V[j + 1])) / big
                r = float(np.interp(v, [0, 1.2, 2.5, 5], [1.18, 1.04, 0.74, 0.52])) if run else float(np.interp(v, [0, 1.5, 2.5], [1.32, 1.22, 1.1]))
                s_ = r * T[j + 1]
                if run and r < 1:
                    s_ = min(s_, 1.02 * self.leg / max(0.1, abs(0.5 * (V[j] + V[j + 1]))))
                    # 床にいる長さの上限（残りは宙に浮く）。止まる手前の遅い歩にそのまま当てると、速い歩より高く跳ねるので、速い歩と、跳ぶ歩（sec が長い）にだけ効かせる
                    fly = max(min(1.0, (1 - r) / 0.2599) ** 2, _ease((T[j + 1] / big - 0.45) / 0.15))
                    top = min(s_, 0.26 * big)
                    s_ = max(top if fly >= 1 else s_ + (top - s_) * fly, 0.09)
                stance.append(s_)
            for j in range(m):
                stance[j] = min(stance[j], max(0.06, early.get(n + j + 1, 1e9) - 0.004 - c[j]))
            # 立った形から: 1 歩目の足が離れる時刻と、押す足が離れる時刻
            up = c[0] - min(0.72 * T[0], 0.42)
            v0 = abs(V[0]) / big
            push = c[0] + (float(np.interp(v0, [0, 1.2, 2.5, 4], [0.2, 0.06, -0.1, -0.2])) if run else 0.2) * T[0]
            self.plants[foot][-1]["off"], self.plants[foot][-1]["slow"] = up, True
            other = "L" if foot == "R" else "R"
            lead = self.plants[other][-1]
            lead["off"] = min(push, early.get(-n, 1e9) - 0.004) if m > 1 else c[1] - min(0.72 * close, 0.42)
            lead.update(n=-n, run=run)
            off_prev, f = self.plants[other][-1]["off"], foot
            C0, zb = C, self.stand - (0.05 if run and fast / big > 1.5 else 0.012) * self.leg
            kt, kc, ka = [], [], []
            for j in range(m):
                a = a + math.radians(float(steps[j].get("turn", 0)))
                C = C + float(steps[j]["len"]) * _fwd(a)
                n += 1
                v = abs(0.5 * (V[j] + V[j + 1])) / big
                runny = min(1.0, v / 3.0) if run else 0.0
                p = self._plant(C, a, f, c[j], _angle(self.wide, (0.35 if run else 0.62) * self.wide, min(1.0, v / (2.5 if run else 1.0))),
                                runny, min(1.0, v / 1.2))
                last = j == m - 1
                if last:                                 # 最後の足は、そのまま立つ幅に置く（あとで横へずれない）
                    p["p"] = C + (1 if f == "L" else -1) * self.wide * _left(a)
                p["off"] = 1e9 if last else c[j] + stance[j]
                if not last and j == m - 2:             # そろえる足は、間に合うように早めに離れる
                    p["off"] = min(p["off"], c[m] - 0.55 * close)
                p.update(n=n, run=run)
                self.plants[f].append(p)
                # 腰: 足の真上を過ぎる時刻と所。速くなるときは足より前、遅くなるときは後ろ
                shift = max(-0.22 * self.leg, min(0.24 * self.leg, 0.35 * acc[j] * self.stand / G))
                fly_in, fly_out = max(0.0, c[j] - off_prev), 0.0 if last else max(0.0, c[j + 1] - p["off"])
                mid = c[j] + 0.5 * (stance[j] if not last else 1.0 * close)
                if last:
                    kt += [c[m] + 0.22]
                    kc += [C]
                    ka += [a]
                else:
                    kt.append(mid)
                    kc.append(C + (shift + (0.08 * stance[j] * 0.5 * (V[j] + V[j + 1]) if run else 0.0)) * _fwd(a))
                    ka.append(a)
                vin, vout = G * fly_in / 2, G * fly_out / 2
                sink = steps[j].get("sink")
                if sink is None:
                    sink = min(0.15, 0.016 * max(0.0, -acc[j]) + 0.006 * max(0.0, acc[j])) * self.k
                dip = (stance[j] if not last else 0.24) * (vin + vout) / 8 + float(sink)
                if fly_in > 0.004:
                    zk.append((c[j], zb, -vin))
                elif j or run:                           # 両足が着いている間がいちばん低い
                    lo = zb - (0.0 if run else self._bob(steps[j]["len"]))
                    zk.append((0.5 * (c[j] + max(c[j], off_prev)) + 0.01, lo, 0.0))
                zk.append((mid if not last else c[j] + 0.5 * close, zb - dip + (0 if run else 0.004), 0.0))
                if fly_out > 0.004:
                    zk.append((p["off"], zb, vout))
                self.contacts.append({"n": n, "t": c[j], "foot": f, "at": [float(x) for x in p["p"]], "speed": abs(V[j]), "hard": vin + 2.0 * float(sink)})
                run_t.append(c[j])
                run_v.append(runny)
                off_prev, f = p["off"] if not last else c[m], "L" if f == "R" else "R"
            # そろえて立つ（この足も床に着くので、足音と、着くコマの表に入れる。静かに置く足なので、着く強さは 0）
            p = self._plant(C, a, f, c[m], self.wide, 0, 0)
            self.plants[f].append(p)
            self.contacts.append({"n": n, "t": c[m], "foot": f, "at": [float(x) for x in p["p"]], "speed": 0.0, "hard": 0.0, "close": True})
            end = c[m] + 0.45
            zk.append((end, self.stand, 0.0))
            path_t += kt
            path_c += kc
            path_a += ka
            run_t.append(c[m])
            run_v.append(0.0)
            foot = f                                     # 次に歩き出すときは、そろえた足の反対から
            foot = "L" if f == "R" else "R"
            t = max(end, c[m] + rest)
            path_t.append(t + 1e-3)
            path_c.append(C)
            path_a.append(a)
            zk.append((t + 1e-3, self.stand, 0.0))
            run_t.append(t + 1e-3)
            run_v.append(0.0)
            self.spans.append((start, end))
        self.place, self.face = C, math.degrees(a)
        self._curves(path_t, path_c, path_a, zk, run_t, run_v)

    def _bob(self, length):
        """歩きで、両足が着いているときに腰が下がる量（脚を振り子とみた高さの差の、およそ半分）"""
        x = min(0.45 * self.leg, abs(float(length)) / 2)
        return 0.55 * (self.leg - math.sqrt(self.leg ** 2 - x ** 2))

    def _plant(self, C, a, foot, on, wide, runny, moving):
        """1 回の着地: 床の所（人の真ん中の真下から見た、腰の下の点）・向き・着く時刻と離れる時刻・足の傾き"""
        return {"p": C + (1 if foot == "L" else -1) * wide * _left(a), "a": a, "on": on, "off": 1e9,
                "strike": -math.radians(_angle(14, 5, runny)) * moving, "toe": math.radians(_angle(48, 62, runny)) * max(0.45, moving), "runny": runny}

    # -------------------------------- 腰の進み・上下
    def _curves(self, pt, pc, pa, zk, rt, rv):
        self.g0 = pt[0]
        n = int(math.ceil((pt[-1] + 1.0 - self.g0) * HZ)) + 1
        self.T = self.g0 + np.arange(n) / HZ
        pt = np.maximum.accumulate(np.asarray(pt) + np.arange(len(pt)) * 1e-6)
        self.xy = _soft(_pchip(pt, np.asarray(pc), self.T), 0.045)
        self.yaw = _soft(_pchip(pt, np.asarray(pa), self.T), 0.05)
        zk.sort(key=lambda r: r[0])
        z = [zk[0]]
        for r in zk[1:]:
            if r[0] > z[-1][0] + 0.004:
                z.append(r)
        tz, vz, mz = (np.asarray([r[i] for r in z], float) for i in range(3))
        self.z = _hermite(tz, vz[:, None], mz[:, None], self.T)[:, 0]
        vel = np.gradient(self.xy, 1 / HZ, axis=0)
        ahead = np.stack([np.sin(self.yaw), -np.cos(self.yaw)], 1)
        self.v = _soft((vel * ahead).sum(1), 0.03)
        ac = np.gradient(_soft(self.v, 0.11), 1 / HZ)
        self.runny = _soft(_pchip(rt, rv, self.T), 0.08)
        lean = np.degrees(np.arctan2(ac, G)) * 0.75 + 1.7 * np.abs(self.v) * np.clip(self.runny, 0, 1)
        self.lean = np.radians(_soft(np.clip(lean, BRAKE, PUSH), 0.05))
        # 脚の届く高さまで腰を下げる（足が前後に開くほど低くなる）
        over = np.zeros(n)
        for f in "LR":
            for p in self.plants[f]:
                i0, i1 = (int(np.clip(math.ceil((x - self.g0) * HZ), 0, n)) for x in (p["on"], p["off"]))
                for i in range(i0, i1, 2):
                    A = self._stance(f, p, self.T[i])[0]
                    U = self._hip_joint(f, i)
                    d2 = (A[0] - U[0]) ** 2 + (A[1] - U[1]) ** 2
                    reach = (0.992 * self.leg) ** 2 - d2
                    if reach <= (LOWEST * self.leg) ** 2:
                        was = self.short.get(p.get("n", 0), (0.0, self.T[i], (A[:2] - U[:2]) @ _fwd(self.yaw[i]) < 0, p.get("run", False)))
                        self.short[p.get("n", 0)] = (max(was[0], math.sqrt(d2)), *was[1:])
                        reach = (LOWEST * self.leg) ** 2
                    over[i:i + 2] = np.maximum(over[i:i + 2], U[2] - (A[2] + math.sqrt(reach)))
        r = round(0.05 * HZ)
        if over.max() > 0:
            wide = np.max(np.lib.stride_tricks.sliding_window_view(np.pad(over, r, mode="edge"), 2 * r + 1), 1)
            self.z = self.z - _soft(wide, 0.022)
        self._arms()

    def _i(self, t):
        return float(np.clip((t - self.g0) * HZ, 0, len(self.T) - 1))

    def _get(self, arr, t):
        x = self._i(t)
        i = min(len(arr) - 2, int(x))
        return arr[i] + (arr[i + 1] - arr[i]) * (x - i)

    def _hip_joint(self, f, i):
        U = self.side[f]["U"]
        c, s = math.cos(self.yaw[i]), math.sin(self.yaw[i])
        return np.array([self.xy[i, 0] + c * U[0] - s * U[1], self.xy[i, 1] + s * U[0] + c * U[1], self.z[i] - self.hips0[2] + U[2]])

    # -------------------------------- 着いている足・振り出す足
    def _foot(self, f, p2, a, phi):
        """床の点 p2（腰の真下にあたる点）に、向き a・傾き phi（+ はかかとが上がる）で置いた足の、足首の場所。
        かかとが上がるときは指の付け根で、つま先が上がるときはかかとで回る"""
        S = self.side[f]
        s, z = -S["A"][1], S["A"][2]                     # 足首（前が +）
        if phi >= 0:
            bs, bz = -S["B"][1], S["B"][2]
        else:
            bs, bz = s - 0.062 * self.k, 0.0
        ds, dz = s - bs, z - bz
        c, q = math.cos(phi), math.sin(phi)
        xy = p2 + (bs + ds * c + dz * q) * _fwd(a)
        return np.array([xy[0], xy[1], bz - ds * q + dz * c])

    def _stance(self, f, p, t):
        on, off = p["on"], p["off"]
        phi = 0.0
        if on > -1e8:
            span = off - on if off < 1e8 else 0.4
            flat = min(0.14 * span, 0.09)
            if t < on + flat:
                phi = p["strike"] * (1 - _ease((t - on) / flat))
        if off < 1e8:
            lift = 0.24 if on < -1e8 or off - on > 0.9 else (0.5 if p["runny"] < 0.4 else 0.56) * (off - on)      # かかとが上がり始めてから離れるまで
            u = (t - (off - lift)) / lift
            if u > 0:
                phi = p["toe"] * min(1.0, u) ** 1.7
        return self._foot(f, p["p"], p["a"], phi), phi, p["a"]

    def _swing(self, f, p, q, t):
        """離れてから次に着くまで。腰の関節から見た脚の向き（th）と長さ（r）で決める"""
        o, c = p["off"], q["on"]
        u = (t - o) / (c - o)
        A0, ph0, a0 = self._stance(f, p, o)
        A1, ph1, a1 = self._stance(f, q, c)

        def polar(A, tt):
            U, yaw = self._joint_at(f, tt), self._get(self.yaw, tt)
            d = A - U
            return math.atan2(d[:2] @ _fwd(yaw), -d[2]), math.hypot(d[:2] @ _fwd(yaw), d[2]), d[:2] @ _left(yaw)
        (h0, r0, w0), (h1, r1, w1) = polar(A0, o), polar(A1, c)
        run = max(p["runny"], q["runny"])
        far = min(1.0, math.hypot(*(q["p"] - p["p"])) / (0.9 * self.leg))      # 足を運ぶ距離（小さい 1 歩は、少しだけ上げる）
        rm = _angle(_angle(0.95, 0.86, far), _angle(0.8, 0.52, far), run) * self.leg
        rm = min(rm, r0 - 0.01, r1 - 0.01)
        back, high = math.radians(3 + 7 * run) * far, math.radians(4 + 13 * run) * far
        th = float(_pchip([0, 0.16, 0.74, 1], [h0, h0 - back, max(h1, h0) + high, h1], [u])[0])
        r = float(_pchip([0, 0.36, 0.7, 1], [r0, rm, _angle(rm, r1, 0.5), r1], [u])[0])
        yaw, U = self._get(self.yaw, t), self._joint_at(f, t)
        w = _angle(w0, w1, _ease(u))
        xy = U[:2] + r * math.sin(th) * _fwd(yaw) + w * _left(yaw)
        A = np.array([xy[0], xy[1], U[2] - r * math.cos(th)])
        a = _angle(a0, a1, _ease(u))
        # 足首の曲がり: 離れるときと着くときの、すねとの角度の間をつなぐ
        b0, b1 = (self._shin(f, x, tt, y) for x, tt, y in ((A0, o, a0), (A1, c, a1)))
        phi = self._shin(f, A, t, a) + float(_pchip([0, 0.4, 0.85, 1], [ph0 - b0, 0.35 * (ph0 - b0), ph1 - b1, ph1 - b1], [u])[0])
        low = self._lowest(f, A, a, phi)
        need = 0.022 * self.k * math.sin(math.pi * u) + (0.012 * self.k * math.sin(math.pi * u) if far > 0.2 else 0)
        if low < need:
            A[2] += need - low
        return A, phi, a, u

    def _lowest(self, f, A, a, phi):
        """足のいちばん低い所の高さ（かかと・指の付け根・つま先）"""
        S = self.side[f]
        c, q = math.cos(phi), math.sin(phi)
        out = []
        for ds, dz in ((-0.062 * self.k, -S["A"][2]), (-S["B"][1] + S["A"][1], -S["A"][2]), (-S["B"][1] + S["A"][1] + 0.06 * self.k, -S["A"][2])):
            out.append(A[2] - ds * q + dz * c)
        return min(out)

    def _joint_at(self, f, t):
        i = self._i(t)
        j = min(len(self.T) - 2, int(i))
        return self._hip_joint(f, j) * (1 - i + j) + self._hip_joint(f, j + 1) * (i - j)

    def _knee(self, U, A, a):
        d = A - U
        n = min(max(float(np.linalg.norm(d)), 0.3 * self.leg), 0.9995 * self.leg)
        e = d / np.linalg.norm(d)
        f = np.array([*_fwd(a), 0.0])
        p = f - (f @ e) * e
        p /= np.linalg.norm(p)
        ca = min(1.0, max(-1.0, (self.l1 ** 2 + n ** 2 - self.l2 ** 2) / (2 * self.l1 * n)))
        return U + self.l1 * (ca * e + math.sqrt(1 - ca * ca) * p), np.cross(e, p), U + n * e

    def _shin(self, f, A, t, a):
        """すねの傾き（ラジアン。+ は足首がひざより後ろ）"""
        K, _, A2 = self._knee(self._joint_at(f, t), A, a)
        d = A2 - K
        return math.atan2(-(d[:2] @ _fwd(a)), -d[2])

    def foot_at(self, f, t):
        """その時刻の (足首, 傾き, 向き, 指の付け根の曲がり, 床に着いているか)"""
        P = self.plants[f]
        j = max(i for i, p in enumerate(P) if p["on"] <= t + SAME)
        p = P[j]
        if t <= p["off"] or j + 1 >= len(P):
            A, phi, a = self._stance(f, p, t)
            return A, phi, a, -max(0.0, phi), True
        A, phi, a, u = self._swing(f, p, P[j + 1], t)
        return A, phi, a, -p["toe"] * (1 - _ease(u / 0.22)), False

    # -------------------------------- 腕と背中
    def _arms(self):
        s = []
        for i in range(0, len(self.T), 4):
            t = self.T[i]
            f = _fwd(self.yaw[i])
            s.append((self.foot_at("L", t)[0][:2] - self.foot_at("R", t)[0][:2]) @ f / (0.55 * self.leg))
        s = np.interp(np.arange(len(self.T)), np.arange(0, len(self.T), 4), s)
        self.swing = np.clip(_soft(s, 0.035), -1.6, 1.6)       # + は左足が前（右腕が前）

    def pose(self, t: float) -> dict:
        """その時刻の形: {"hips": 腰の場所, "rot": {骨の名前: 3×3。手を横に広げた形の軸での、親から見た回し方}, "w": 0〜1（0 なら立った形のまま）}"""
        sw, lean, yaw = self._get(self.swing, t), self._get(self.lean, t), self._get(self.yaw, t)
        rn = float(np.clip(self._get(self.runny, t), 0, 1))
        z, xy = self._get(self.z, t), self._get(self.xy, t)
        tw = math.radians(_angle(4, 6, rn)) * sw               # 前に出た脚の側の腰が、前へ出る
        H = _rz(yaw - tw) @ _rx(0.25 * lean)
        hips = np.array([xy[0], xy[1], z])
        rot = {"Hips": H}
        for f, name in (("L", "Left"), ("R", "Right")):
            S = self.side[f]
            A, phi, a, toe, _ = self.foot_at(f, t)
            U = hips + H @ (S["U"] - [0, 0, self.hips0[2]])
            K, h, A2 = self._knee(U, A, 0.5 * (a + yaw))
            R1 = self._turn(S["K"] - S["U"], K - U, h)
            R2 = self._turn(S["A"] - S["K"], A2 - K, h)
            R3 = _rz(a) @ _rx(phi)
            rot[name + "UpLeg"], rot[name + "Leg"], rot[name + "Foot"], rot[name + "ToeBase"] = H.T @ R1, R1.T @ R2, R2.T @ R3, _rx(toe)
            fore = sw if f == "R" else -sw                     # 反対の足が前のとき、この腕が前
            m = 1 if f == "L" else -1
            swing = _angle(24, 40, rn) * fore + 9 * rn * -1     # 走りは、後ろへ大きく引く
            down = math.radians(m * _angle(74, 78, rn))
            rot[name + "Arm"] = _rx(math.radians(-swing) - 0.55 * lean) @ _ry(down)
            rot[name + "ForeArm"] = _rz(math.radians(-m * (_angle(14, 94, rn) + _angle(8, 10, rn) * fore)))
        for b, y, x in (("Spine", 0.55, 0.25), ("Spine1", 0.6, 0.25), ("Spine2", 0.45, 0.25)):
            rot[b] = _rz(y * tw * 1.25) @ _rx(x * lean)
        rot["Neck"], rot["Head"] = _rz(-0.3 * tw) @ _rx(-0.35 * lean), _rz(-0.3 * tw) @ _rx(-0.4 * lean)
        w = max(_ease((t - a + 0.12) / 0.12) * (1 - _ease((t - b) / 0.15)) for a, b in self.spans)
        return {"hips": hips, "rot": rot, "w": w}

    def carry(self, t: float) -> tuple:
        """その時刻の、立っている所 [x, y]（腰の真下）と向き（度）。歩いたあとの形は、ここから続ける"""
        xy = self._get(self.xy, t)
        return [float(xy[0]), float(xy[1])], math.degrees(self._get(self.yaw, t))

    def slip(self, t0: float, t1: float) -> list:
        """床に着けたままの足の間: [(L か R, 着く時刻, かかとが上がりきる前までの時刻)]（点検に使う）"""
        return [(f, max(t0, p["on"]), min(t1, p["off"])) for f in "LR" for p in self.plants[f] if p["on"] < t1 and p["off"] > t0]

    @staticmethod
    def _turn(rest, now, hinge):
        """骨の向き rest を now に、ひざの軸（動かす前は -x）を hinge に回す 3×3"""
        def frame(d, h):
            d = d / np.linalg.norm(d)
            h = h - (h @ d) * d
            h /= np.linalg.norm(h)
            return np.stack([d, h, np.cross(d, h)], 1)
        return frame(now, hinge) @ frame(rest, np.array([-1.0, 0, 0])).T


def trouble(G: Gait, spec: dict, rest: dict) -> str | None:
    """脚が届かない歩があれば、どの歩をどう直すかの文。なければ None"""
    if not G.short:
        return None
    steps = [dict(s, times=1) for s in spec["list"] for _ in range(int(s.get("times", 1)))]
    where = [i for i, s in enumerate(steps) if "len" in s]
    n = min(abs(k) or 1 for k in G.short)
    s, back = steps[where[n - 1]], next(v for k, v in G.short.items() if (abs(k) or 1) == n)[2]
    ok = None
    for f in range(19, 1, -1):                       # この歩だけを短くしたら届く長さ（0.05 倍ずつ）
        sh = Gait({**spec, "list": [dict(x, len=s["len"] * f / 20) if i == where[n - 1] else x for i, x in enumerate(steps)]}, rest).short
        if not any((abs(k) or 1) == n for k in sh):
            ok = s["len"] * f / 20
            break
    run = next(iter(G.short.values()))[3]
    last = where[n - 1] + 1 >= len(steps) or "stand" in steps[where[n - 1] + 1]
    return (f"previz の steps の {n} 歩目（len {s['len']:g} m・sec {s['sec']:g} 秒）は、脚の長さ（{G.leg:.2f} m）では届きません。"
            + (f"この歩の len を {ok:.2f} m くらいまで短くするか、" if ok else "前後の歩の len を短くするか、")
            + ("前の 2〜3 歩で、少しずつ歩幅を縮めてから止まってください" if run and last and not back else
               "sec を長くしてください" if run else '走り（"gait": "run"）にしてください'))
