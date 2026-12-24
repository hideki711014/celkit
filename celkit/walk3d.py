"""歩きのプリビズ（3D の人形）。足の着く所と時刻（足運び）から、腰・ひざ・足首・足・腕・頭・傘の 3D の位置をコマごとに出し、
場面のカメラ（art.json の lights の camera と同じ形: 高さ・地平線・焦点距離・cx。水平に向いたピンホール）で写す。

使い方（場面のスクリプトから）:
    W = Walk(cam, x0=-1.63, z0=9.49, start=12.5, steps=[...])   # steps: [{"foot": "R", "off": 0.32, "strike": 0.67, "z": 0.40}, ...]
    J = W.pose(t)                     # その時刻の 3D の関節（m。x は右、y は上、z はカメラからの奥行き）
    W.hip_d(t)                        # 腰が立っていた所から進んだ m
    draw(img, J, cam, ...)            # 人形を描く（下絵の色。手前の物ほどあとに描く）

- 下絵の紙は、カメラを人物と一緒に奥へ動かして写す（follow=True。腰がいつも同じ奥行き）。その場で足踏みしているのと同じ見え方になり、
  1 枚ずつ並べて描かせられる。場面では、この絵を、腰の進んだ分だけ消える点（cx, 地平線）のまわりに縮めて置く。
- 足の決まり: 着いた足（かかと）は地面から動かない。かかとから着き（つま先が上がっている）、足の裏が地面につき、
  かかとが上がってつま先で地面を押し、つま先が離れて振り出す。後ろ姿では、かかとが上がった足の裏が見える。
- 腰の高さは、地面についている足が届く高さまでに下げる（足が前後に開くと腰が下がり、1 歩ごとに上下する）。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

BODY = dict(thigh=0.38, shin=0.38, ankle=0.065, heel_ankle=0.05, foot=0.23, foot_w=0.085, foot_h=0.07, hip_w=0.085,
            hip_y=0.824, sh_w=0.17, sh_dy=0.455, head_dy=0.655, head_r=0.105, ua=0.28, fa=0.24, hand=0.07,
            hem_dy=-0.31, coat_w=0.22, umb=0.72, foot_x=0.065, sway=0.02, ball=0.68)
# ball: かかとから指の付け根までの長さ（足の長さに対して）。かかとが上がるときは指の付け根で曲がり、指は地面についたまま
STRIKE_ROLL, TOEOFF_PITCH, LOAD = 17.0, 55.0, 0.08   # かかとから着くときのつま先の上がり（度）・離れるときの足の傾き（度）・足の裏がつくまでの秒
HEEL_RISE = 0.15   # かかとが上がり始めるのは、つま先が離れる「1 回りの 15%」前（1 回りの 45%）

# 人の歩きの関節の角度（1 回り = かかとが着いてから次に着くまでの 5% ごと。度。Winter の目安をまるめた値）。
# 太ももは鉛直から測った向き（前が +。骨盤の傾きを含まない）、ひざは曲げが +、足首はつま先が上がる向きが +。
# 踏んでいる足のひざ（0〜45%）は腰の高さを、振り出す足（60〜100%）は足の通り道を決める。
GAIT_HIP = [20, 20, 18, 15, 11, 7, 3, -1, -5, -8, -10, -10, -7, -1, 6, 13, 18, 21, 22, 21]
GAIT_KNEE = [3, 9, 14, 16, 14, 10, 7, 5, 5, 7, 12, 22, 36, 50, 59, 61, 54, 40, 22, 8]
GAIT_ANKLE = [0, -4, -2, 2, 5, 7, 8, 9, 10, 9, 5, -4, -15, -18, -12, -6, -2, 0, 1, 1]


def _gait(table, ph):
    """1 回りの表を、なめらかに（Catmull-Rom、くり返し）読む。ph は 0〜1"""
    n = len(table)
    x = (ph % 1.0) * n
    i = int(math.floor(x))
    f = x - i
    p0, p1, p2, p3 = (table[(i + k) % n] for k in (-1, 0, 1, 2))
    return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3)


def gait_heel(ph, B=None, kscale=1.0):
    """人の歩きの角度で、腰の関節から見た かかとの位置（z 前・y 上、m）と、足の傾き（度。+ はかかとが上がる）。
    kscale: 振り出しのひざの曲がりを何倍にするか（立った所からの 1 歩目は小さく）"""
    B = B or BODY
    H, K, A = (math.radians(_gait(t, ph)) for t in (GAIT_HIP, GAIT_KNEE, GAIT_ANKLE))
    K *= kscale
    ts = H - K                                     # すねの傾き（足首がひざより前で +）
    knee = np.array([math.sin(H), -math.cos(H)]) * B["thigh"]
    ank = knee + np.array([math.sin(ts), -math.cos(ts)]) * B["shin"]
    pitch = -A - ts                                # 足の傾き: 足首の曲がりとすねの傾きから
    r = pitch
    fwd = np.array([math.cos(r), -math.sin(r)])
    up = np.array([math.sin(r), math.cos(r)])
    heel = ank - fwd * B["heel_ankle"] - up * B["ankle"]
    return heel, math.degrees(pitch)


def _smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def _hermite(t, t0, t1, p0, p1, v0, v1):
    h = t1 - t0
    s = (t - t0) / h
    return ((2 * s ** 3 - 3 * s ** 2 + 1) * p0 + (s ** 3 - 2 * s ** 2 + s) * h * v0
            + (-2 * s ** 3 + 3 * s ** 2) * p1 + (s ** 3 - s ** 2) * h * v1)


class Walk:
    """steps: 1 歩ずつ {"foot": "R"|"L", "off": つま先が離れる秒, "strike": かかとが着く秒, "z": 着く所（立っていた所からの m）}。
    秒は start からの秒。hip: 腰の進み [(秒, m, m/秒), ...]（Hermite でつなぐ。最後の点からあとは、その速さで一定）。
    umb_lift: [(秒, ひじの曲げ（度）), ...]（傘を持つ右手。曲げるほど傘の先が上がる）
    toeoff: つま先が離れるときの足の傾き（度。大きいほど後ろ足の裏が見える）。swing: 振り出しのひざの曲がりを何倍にするか。
      人の歩きの目安（55°・1.0）では、後ろ足のかかとが地面から 約 20 cm 上がり、足の裏がほぼ全部見える。コートで静かに歩く人には
      高すぎた（後ろ足が跳ね、足の裏が見えすぎた。走るのでなければ、地面から足までは半分以下にする）"""

    def __init__(self, cam, x0, z0, start, steps, hip, umb_lift=((0.0, 12.0), (0.3, 40.0)), body=None, first_pitch=30.0,
                 toeoff=TOEOFF_PITCH, swing=1.0):
        self.cam, self.x0, self.z0, self.start = cam, x0, z0, start
        self.B = dict(BODY, **(body or {}))
        self.hip = sorted(hip)
        self.umb = list(umb_lift)
        self.swing = swing
        fx = self.B["foot_x"]
        self.contacts = {"L": [dict(strike=-1e9, z=0.0, x=-fx)], "R": [dict(strike=-1e9, z=0.0, x=fx)]}
        for s in sorted(steps, key=lambda s: s["strike"]):
            C = self.contacts[s["foot"]]
            C[-1]["off"] = s["off"]
            C.append(dict(strike=s["strike"], z=s["z"], x=fx if s["foot"] == "R" else -fx))
        S = sorted(c["strike"] for c in self.contacts["R"] + self.contacts["L"] if c["strike"] > -1e8)
        self.cycle = 2 * float(np.median(np.diff(S))) if len(S) > 2 else 1.0    # 1 回り（2 歩）の秒
        Z = sorted(c["z"] for c in self.contacts["R"] + self.contacts["L"] if c["strike"] > -1e8)
        self.step_l = float(np.median(np.diff(Z))) if len(Z) > 2 else 0.6       # 1 歩の長さ（m）
        for C in self.contacts.values():
            C[-1]["off"] = 1e9
            for i, c in enumerate(C):
                c["cyc"] = (C[i + 1]["strike"] - c["strike"]) if i + 1 < len(C) and c["strike"] > -1e8 else self.cycle
                c["pitch"] = first_pitch if c["strike"] < -1e8 else toeoff   # 立った所からの 1 歩目は、かかとを上げすぎない
                # かかとが上がり始める秒: つま先が離れる「1 回りの 15%」前（足の裏がついてからあと）
                c["heel"] = max(c["strike"] + LOAD + 0.02, c["off"] - HEEL_RISE * c["cyc"])
        self.v = self.step_l * 2 / self.cycle    # ふつうに歩く速さ（m/秒）
        self._hip_height_table()

    def _reach(self):
        return self.B["thigh"] + self.B["shin"] - 0.0008   # 踏んでいる足が届くいちばん遠く（ひざ 約 4°）

    def _hip_height_table(self, step=1 / 240, w=0.04):
        """腰の高さ: 地面についている足が届く高さ（hip_y が上限）を細かい時刻で出し、窓 w 秒で「いちばん低い値」をとってから、
        同じ幅でならす（ならした値は、どの時刻でも届く高さを超えない。着く前の宙の足には引っぱられない）"""
        B = self.B
        T = np.arange(-0.5, self._last() + 1.0, step)
        y = np.empty(len(T))
        Lmax = self._reach()
        l1, l2 = B["thigh"], B["shin"]
        for i, u in enumerate(T):
            d = self.hip_d(self.start + u)
            hx = B["sway"] * self.weight(u)
            v = B["hip_y"]
            for f, sg in (("L", -1), ("R", 1)):
                heel, th, on = self.foot(f, u)
                if not on:
                    continue
                c = self._stance(f, u)
                L = Lmax
                if th <= 2.0 and c is not None:   # かかとがついている間: ひざは人の歩きの曲がり（着いたあと少し沈み、まん中で伸びる）
                    ph = (u - c["strike"]) / c["cyc"] if c["strike"] > -1e8 else 0.35
                    kn = math.radians(_gait(GAIT_KNEE, min(0.45, max(0.0, ph))))
                    L = min(Lmax, math.sqrt(l1 * l1 + l2 * l2 + 2 * l1 * l2 * math.cos(kn)))
                fwd, up = self._foot_frame(heel, th)
                ank = heel + fwd * B["heel_ankle"] + up * B["ankle"]
                dd = (ank[0] - (hx + sg * B["hip_w"])) ** 2 + (ank[2] - d) ** 2
                if dd < L * L:
                    v = min(v, ank[1] + math.sqrt(L * L - dd))
            y[i] = v
        n = int(round(w / step))
        er = np.array([y[max(0, i - n): i + n + 1].min() for i in range(len(y))])
        k = np.exp(-0.5 * (np.arange(-n, n + 1) / (n / 2.0)) ** 2)
        k /= k.sum()
        pad = np.pad(er, n, mode="edge")
        self._hy_t, self._hy = T, np.convolve(pad, k, mode="valid")

    def _stance(self, f, u):
        for c in self.contacts[f]:
            if c["strike"] <= u < c["off"]:
                return c
        return None

    def _last(self):
        return max(c["strike"] for C in self.contacts.values() for c in C if c["strike"] < 1e8)

    def hip_height(self, t):
        return float(np.interp(t - self.start, self._hy_t, self._hy))

    # ---------- 腰 ----------
    def hip_d(self, t):
        H = self.hip
        u = t - self.start
        if u <= H[0][0]:
            return H[0][1]
        for (t0, p0, v0), (t1, p1, v1) in zip(H, H[1:]):
            if u <= t1:
                return _hermite(u, t0, t1, p0, p1, v0, v1)
        t1, p1, v1 = H[-1]
        return p1 + v1 * (u - t1)

    def speed(self, t):
        return (self.hip_d(t + 0.01) - self.hip_d(t - 0.01)) / 0.02

    def weight(self, u):
        """体重がどちらの足に乗っているか（−1 左 … +1 右）。足が着いたら 0.25 秒で移る。歩き出しは左へ移してから右足を出す"""
        ev = [(c["strike"], 1 if f == "R" else -1) for f in "LR" for c in self.contacts[f] if c["strike"] > -1e8]
        first_off = min(c["off"] for c in self.contacts["R"][:1])
        w = -_smooth(u / max(0.05, first_off))   # 歩き出し: 右足が離れるまでに左へ
        for t0, sg in sorted(ev):
            if u >= t0:
                k = _smooth((u - t0) / 0.25)
                w = w + (sg - w) * k
        return w

    # ---------- 足 ----------
    def foot(self, f, u):
        """足の かかと (x, y, z) と傾き（度。+ はかかとが上がる）と、地面についているか。z は立っていた所からの m"""
        B, C = self.B, self.contacts[f]
        for i, c in enumerate(C):
            if c["strike"] <= u < c["off"]:
                if u < c["strike"] + LOAD:          # かかとから着いて、つま先が下りる
                    th = -STRIKE_ROLL * (1 - _smooth((u - c["strike"]) / LOAD))
                    return np.array([c["x"], 0.0, c["z"]]), th, True
                if u < c["heel"]:
                    return np.array([c["x"], 0.0, c["z"]]), 0.0, True
                k = (u - c["heel"]) / max(1e-3, c["off"] - c["heel"])   # 指の付け根を支点にかかとが上がる（指は地面に）
                th = c["pitch"] * k ** 1.2
                r = math.radians(th)
                bl = B["foot"] * B["ball"]
                return np.array([c["x"], bl * math.sin(r), c["z"] + bl - bl * math.cos(r)]), th, True
            if i + 1 < len(C) and c["off"] <= u < C[i + 1]["strike"]:   # 振り出し
                # 人の歩きの腰とひざの角度（1 回りの 60〜100%）で、腰から見た かかとの通り道を出す。
                # 離れる所と着く所が、地面の上の決まった点に合うように、ずれを両はしから割り振る（着いた足はすべらない）
                n = C[i + 1]
                r0 = math.radians(c["pitch"])
                bl = B["foot"] * B["ball"]
                h0 = np.array([c["x"], bl * math.sin(r0), c["z"] + bl - bl * math.cos(r0)])
                ks = 0.6 if c["strike"] < -1e8 else self.swing   # 立った所からの 1 歩目は、ひざを上げすぎない
                h1 = np.array([n["x"], 0.0, n["z"]])
                k = (u - c["off"]) / (n["strike"] - c["off"])
                s = _smooth(k)
                if c["strike"] < -1e8:   # 立った所からの 1 歩目: 足は体の下から出るので、低く前へ（人の歩きの表は使わない）
                    p = h0 + (h1 - h0) * s
                    p[1] = h0[1] * (1 - k) ** 1.5 + 0.045 * math.sin(math.pi * k)
                    th = c["pitch"] + (-STRIKE_ROLL - c["pitch"]) * _smooth(min(1.0, k * 1.15))
                    return p, th, False

                def pred(uu, ph):
                    rel, pt = gait_heel(ph, B, ks)
                    return np.array([0.0, B["hip_y"] + rel[1], self.hip_d(self.start + uu) + rel[0]]), pt
                q0, pt0 = pred(c["off"], 0.6)
                q1, pt1 = pred(n["strike"], 1.0)
                q, pt = pred(u, 0.6 + 0.4 * k)
                p = q + (1 - s) * (h0 - q0) + s * (h1 - q1)
                p[0] = h0[0] + (h1[0] - h0[0]) * s
                th = pt + (1 - s) * (c["pitch"] - pt0) + s * (-STRIKE_ROLL - pt1)
                ball_y = p[1] - bl * math.sin(math.radians(th))
                toe_y = ball_y - (B["foot"] - bl) * math.sin(math.radians(th * (0.5 if th > 0 else 1.0)))
                if 0.02 < k < 0.98 and min(p[1], ball_y, toe_y) < 0.012:   # 地面にこすらない
                    p[1] += 0.012 - min(p[1], ball_y, toe_y)
                return p, th, False
        c = C[-1]
        return np.array([c["x"], 0.0, c["z"]]), 0.0, True

    def _ahead(self, u, lag, win):
        """右足が左足より前にある度合い（−1〜+1。1 歩の長さで割る）を、±win 秒でならした値"""
        vals = []
        for dt in np.linspace(-win, win, 9):
            zR, zL = self.foot("R", u - lag + dt)[0][2], self.foot("L", u - lag + dt)[0][2]
            vals.append(max(-1.0, min(1.0, (zR - zL) / self.step_l)))
        return float(np.mean(vals))

    def _foot_frame(self, heel, th):
        r = math.radians(th)
        fwd = np.array([0.0, -math.sin(r), math.cos(r)])
        up = np.array([0.0, math.cos(r), math.sin(r)])
        return fwd, up

    # ---------- 全身 ----------
    def pose(self, t, follow=False):
        """t（場面の秒）の関節。follow=True は、腰の進みを引いた（その場で足踏みしている）位置。"""
        B = self.B
        u = t - self.start
        d = self.hip_d(t)
        shift = d if follow else 0.0
        J = {}
        feet = {}
        for f in "LR":
            heel, th, on = self.foot(f, u)
            fwd, up = self._foot_frame(heel, th)
            ankle = heel + fwd * B["heel_ankle"] + up * B["ankle"]
            feet[f] = (heel, th, on, fwd, up, ankle)
        w = self.weight(u)
        ahead = self._ahead(u, 0.0, 0.08)                     # + は右足が前（なめらかにした値）
        arm = self._ahead(u - 0.08, 0.0, 0.14)                # 腕は足より少し遅れて振れる
        yaw = math.radians(5.0) * ahead
        hx = B["sway"] * w
        # 腰の高さ: 地面についている足が届く高さ（前もって出してならした値。_hip_height_table）
        L = self._reach()
        y = self.hip_height(t)
        J["hip"] = np.array([hx, y, d])
        lean = math.radians(2.5) * min(1.0, self.speed(t) / self.v)
        for f, sg in (("L", -1), ("R", 1)):
            hp = np.array([hx + sg * B["hip_w"] * math.cos(yaw), y, d + sg * B["hip_w"] * math.sin(yaw)])
            heel, th, on, fwd, up, ankle = feet[f]
            v = ankle - hp
            n = np.linalg.norm(v)
            if n > L:   # 届かない（振り出しの終わり）: 足首を腰の方へ寄せる
                ankle = hp + v / n * L
                heel = heel + (ankle - feet[f][5])
            knee = _knee(hp, ankle, B["thigh"], B["shin"])
            J[f + "hip"], J[f + "knee"], J[f + "ankle"], J[f + "heel"] = hp, knee, ankle, heel
            bl = B["foot"] * B["ball"]
            ball = heel + fwd * bl
            if th > 0:   # かかとが上がっている: 指は地面に（宙では半分まで曲がる。地面より下には行かない）
                tt = 0.0
                if not on:
                    room = (ball[1] - 0.004) / (B["foot"] - bl)
                    tt = min(math.radians(th * 0.5), math.asin(min(1.0, max(0.0, room))))
                tdir = np.array([0.0, -math.sin(tt), math.cos(tt)])
            else:
                tdir = fwd
            tup = np.array([0.0, tdir[2], -tdir[1]])
            J[f + "ball"], J[f + "toe"] = ball, ball + tdir * (B["foot"] - bl)
            J[f + "fwd"], J[f + "up"], J[f + "on"], J[f + "tdir"], J[f + "tup"] = fwd, up, on, tdir, tup
        # 上体: 肩は腰と逆にねじる。ゆれは腰の 6 割
        sy = -0.6 * yaw
        shc = np.array([0.6 * hx, y + B["sh_dy"], d + B["sh_dy"] * math.sin(lean)])
        J["neck"] = shc + np.array([0, 0.05, 0.01])
        J["head"] = shc + np.array([0, B["head_dy"] - B["sh_dy"], 0.03 + 0.2 * math.sin(lean)])
        lift = np.interp(u, [a for a, _ in self.umb], [b for _, b in self.umb])
        for f, sg in (("L", -1), ("R", 1)):
            sh = shc + np.array([sg * B["sh_w"] * math.cos(sy), 0, sg * B["sh_w"] * math.sin(sy)])
            if f == "L":   # かばん側の腕: 前へ 12°・後ろへ 9°。前で ひじが曲がる
                a = math.radians(12.0 * arm if arm > 0 else 9.0 * arm)
                b = math.radians(8.0 + 14.0 * max(arm, 0))
            else:          # 傘を持つ腕: 小さく振る
                a, b = math.radians(-6.0 * arm), math.radians(lift)
            out = math.radians(7.0)
            d1 = np.array([sg * math.sin(out), -math.cos(a) * math.cos(out), math.sin(a) * math.cos(out)])
            el = sh + d1 * B["ua"]
            d2 = np.array([sg * math.sin(out * 0.6), -math.cos(a + b), math.sin(a + b)])
            wr = el + d2 * B["fa"]
            J[f + "sh"], J[f + "el"], J[f + "wr"], J[f + "hand"] = sh, el, wr, wr + d2 * B["hand"]
        # 傘: 右手から、ほぼまっすぐ下に下がる（腕の振りより少しおくれてゆれる）
        grip = J["Rwr"] + (J["Rhand"] - J["Rwr"]) * 0.5
        lag = math.radians(-3.0 + 5.0 * self._ahead(u - 0.16, 0.0, 0.14))   # 腕より遅れて、ふりこのように
        dv = np.array([0.03, -math.cos(lag), math.sin(lag)])
        J["umb0"], J["umb1"] = grip + np.array([0, 0.06, 0]), grip + dv / np.linalg.norm(dv) * B["umb"]
        # 地面の上の位置にする（x0・z0 を足す。follow では腰の進みを引く）
        off = np.array([self.x0, 0.0, self.z0 - shift])
        for k, v in list(J.items()):
            if isinstance(v, np.ndarray) and k not in ("Lfwd", "Rfwd", "Lup", "Rup", "Ltdir", "Rtdir", "Ltup", "Rtup"):
                J[k] = v + off
        J["d"], J["u"] = d, u
        return J


def _knee(hp, ankle, l1, l2):
    """ひざ: 腰と足首を結ぶ線から、前（+z）へ出る方"""
    v = ankle - hp
    dist = max(1e-6, np.linalg.norm(v))
    dist_c = min(dist, l1 + l2 - 1e-6)
    a = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    e = v / dist
    fwd = np.array([0.0, 0.0, 1.0])
    perp = fwd - e * float(fwd @ e)
    if np.linalg.norm(perp) < 1e-6:
        perp = np.array([0.0, 1.0, 0.0])
    perp /= np.linalg.norm(perp)
    return hp + e * a + perp * h


# ---------- 写す・描く ----------

def project(p, cam, cam_z=0.0):
    """場面のカメラ（水平に向いたピンホール。元の絵の px）で写す"""
    Z = p[2] - cam_z
    return (cam["cx"] + cam["focal"] * p[0] / Z, cam["horizon"] - cam["focal"] * (p[1] - cam["height"]) / Z), Z


COL = dict(L=(95, 125, 205), R=(215, 120, 70), Larm=(140, 160, 220), Rarm=(230, 160, 120), shoe=(70, 45, 28),
           sole=(232, 196, 140), coat=(150, 150, 150), head=(120, 120, 120), scarf=(40, 50, 110), bag=(45, 45, 45),
           umb=(150, 70, 185))


def draw(img, J, cam, scale=1.0, origin=(0.0, 0.0), ss=1.0, col=COL):
    """人形を img（RGB/RGBA）に描く。写した px を scale 倍して origin を足す（紙のます目に置くとき）。
    描く順: 脚（奥から）→ コート → 腕・かばん（コートより手前の物はあと）→ 頭 → マフラー → 傘"""
    g = ImageDraw.Draw(img)
    B = BODY

    def P(p):
        (x, y), Z = project(p, cam)
        return (origin[0] + x * scale * ss, origin[1] + y * scale * ss), Z

    def px_per_m(p):
        return cam["focal"] / (p[2]) * scale * ss

    def seg(a, b, r, c):
        (pa, za), (pb, zb) = P(a), P(b)
        wd = max(1, int(2 * r * px_per_m((a + b) / 2)))
        g.line([pa, pb], fill=c, width=wd)
        for q in (pa, pb):
            g.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=c)

    def foot(f):
        side = np.array([1.0, 0, 0]) * B["foot_w"] / 2
        H_ = B["foot_h"]
        camp = np.array([0.0, cam["height"], 0.0])
        vis = []
        # かかと → 指の付け根の箱と、指の付け根 → つま先の箱（かかとが上がると、指の所で折れる）
        for o, fw, up, ln, h0, h1 in ((J[f + "heel"], J[f + "fwd"], J[f + "up"], B["foot"] * B["ball"], 1.0, 0.8),
                                      (J[f + "ball"], J[f + "tdir"], J[f + "tup"], B["foot"] * (1 - B["ball"]), 0.8, 0.6)):
            c = {}
            for i, (a, s, h) in enumerate([(0, -1, 0), (0, 1, 0), (1, 1, 0), (1, -1, 0), (0, -1, 1), (0, 1, 1), (1, 1, 1), (1, -1, 1)]):
                c[i] = o + fw * (a * ln) + side * s + up * (h * H_ * (h1 if a else h0))
            faces = [((0, 1, 2, 3), -up, col["sole"]), ((4, 5, 6, 7), up, col["shoe"]), ((0, 1, 5, 4), -fw, col["shoe"]),
                     ((3, 2, 6, 7), fw, col["shoe"]), ((0, 3, 7, 4), -side, col["shoe"]), ((1, 2, 6, 5), side, col["shoe"])]
            for idx, nrm, cc in faces:
                ctr = sum(c[i] for i in idx) / 4
                if float(nrm @ (camp - ctr)) > 0:
                    vis.append((float(np.linalg.norm(ctr - camp)), [P(c[i])[0] for i in idx], cc))
        for _, poly, cc in sorted(vis, key=lambda v: -v[0]):
            g.polygon(poly, fill=cc)

    # 脚（奥の脚から）
    legs = sorted("LR", key=lambda f: -(J[f + "knee"][2] + J[f + "ankle"][2]))
    for f in legs:
        seg(J[f + "hip"], J[f + "knee"], 0.062, col[f])
        seg(J[f + "knee"], J[f + "ankle"], 0.045, col[f])
        foot(f)
    def arm(f):
        a, e, w_, h = J[f + "sh"], J[f + "el"], J[f + "wr"], J[f + "hand"]
        seg(a, e, 0.045, col[f + "arm"])
        seg(e, w_, 0.035, col[f + "arm"])
        seg(w_, h, 0.03, col[f + "arm"])

    # 左腕（かばんの側。見本の絵では体とかばんに隠れて見えない）→ コート → かばん → 右腕（傘を持つ。コートの外に下がる）
    arm("L")
    hip, sh = J["hip"], (J["Lsh"] + J["Rsh"]) / 2
    zb = hip[2] - 0.12
    hem = hip[1] + B["hem_dy"]
    poly3 = [(-0.155, sh[1] + 0.01, sh[0]), (0.155, sh[1] + 0.01, sh[0]), (0.145, hip[1] + 0.12, hip[0]),
             (B["coat_w"] - 0.02, hem, hip[0]), (0.0, hem - 0.015, hip[0]), (-(B["coat_w"] - 0.02), hem, hip[0]),
             (-0.145, hip[1] + 0.12, hip[0])]
    g.polygon([P(np.array([cx + x, y, zb]))[0] for x, y, cx in poly3], fill=col["coat"])
    bag = J["Lsh"] + np.array([-0.01, -0.40, -0.02])
    (bx, by), _ = P(bag)
    k = px_per_m(bag)
    g.rectangle([bx - 0.055 * k, by - 0.08 * k, bx + 0.055 * k, by + 0.11 * k], fill=col["bag"])
    arm("R")
    # 頭・マフラー
    (hx, hy), _ = P(J["head"])
    r = B["head_r"] * px_per_m(J["head"])
    g.ellipse([hx - r, hy - r, hx + r, hy + r], fill=col["head"])
    seg(J["Lsh"] * 0.55 + J["Rsh"] * 0.45 + np.array([0, 0.05, 0]), J["Rsh"] * 0.6 + J["Lsh"] * 0.4 + np.array([0, 0.05, 0]), 0.045, col["scarf"])
    # 傘
    seg(J["umb0"], J["umb1"], 0.016, col["umb"])


def marks(J, cam, scale=1.0, origin=(0.0, 0.0)):
    """紙の上の目じるし: 頭のまん中の x・頭のてっぺんの y・いちばん下の靴の底の y（手前の足ほど下に写る）。
    描かせた絵を、この 3 つで下絵の場所に重ねる（celkit draw の align "guide"）"""
    def P(p):
        (x, y), _ = project(p, cam)
        return origin[0] + x * scale, origin[1] + y * scale
    hx, hy = P(J["head"])
    r = BODY["head_r"] * cam["focal"] / J["head"][2] * scale
    low = -1e9
    for f in "LR":
        for q in (J[f + "heel"], J[f + "ball"], J[f + "toe"]):
            for s in (-1, 1):
                low = max(low, P(q + np.array([s * BODY["foot_w"] / 2, 0, 0]))[1])
    return {"head_x": round(hx, 2), "head_top": round(hy - r, 2), "foot_y": round(low, 2)}


def side_view(J, scale, origin, img, col=COL):
    """横（右）から見た棒人間（確かめ用。z を横、y を上に）"""
    g = ImageDraw.Draw(img)
    P = lambda p: (origin[0] + (p[2] - J["hip"][2]) * scale, origin[1] - p[1] * scale)
    for f in "LR":
        g.line([P(J[f + "hip"]), P(J[f + "knee"]), P(J[f + "ankle"])], fill=col[f], width=3)
        g.line([P(J[f + "heel"]), P(J[f + "ball"]), P(J[f + "toe"])], fill=col["shoe"], width=4)
        g.line([P(J[f + "sh"]), P(J[f + "el"]), P(J[f + "wr"])], fill=col[f + "arm"], width=2)
    g.line([P(J["hip"]), P(J["neck"])], fill=(120, 120, 120), width=3)
    hx, hy = P(J["head"])
    r = BODY["head_r"] * scale
    g.ellipse([hx - r, hy - r, hx + r, hy + r], outline=(120, 120, 120), width=2)
    g.line([P(J["umb0"]), P(J["umb1"])], fill=col["umb"], width=2)
