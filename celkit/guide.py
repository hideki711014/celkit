"""繰り返しの絵の下絵（棒人間）をコードで描く。描かせるときの見本にして、足の運び（間隔と、どちらの足が地面に
ついているか）を、絵の AI に任せずにコードで決める。

歩き（walk）: 1 歩を contact（足を開いて着く）→ down（いちばん沈む）→ passing（足がすれ違う）→ up（いちばん伸び上がる）
の 4 枚で描く、アニメの歩きの描き方（Richard Williams『The Animator's Survival Kit』の 4 つの形）。1 歩 6 枚のときは、
down と passing の間（rising）と、up と次の contact の間（reaching）が入る。
地面を踏んでいる足は、1 枚ごとに同じだけ後ろへ下がる（体が同じ速さで進む）。手前の手足は赤、奥の手足は青。
座標は、地面を y = 0、上を負（画像と同じ向き）、腰の真下を x = 0、進む向きを +x とする。
"""
import math

from PIL import Image, ImageDraw

NEAR, FAR, BODY, TORSO = (220, 40, 40), (40, 90, 230), (30, 30, 30), (150, 150, 150)


def bob_at(phase: float, bob: float) -> float:
    """1 歩の中の位置 phase（0 = contact、1 で次の contact）での腰の高さ（背の高さに対して。0 がいちばん高く、負が低い）。
    down（phase 0.2）でいちばん低く（-bob）、up（0.7）でいちばん高い。"""
    return -bob * (1 + math.cos(2 * math.pi * (phase - 0.2))) / 2


def _knee(hip, ankle, thigh, shin):
    """腰と足首から、ひざの位置（2 本の骨。ひざは進む向きに曲がる）。届かないときは、まっすぐ伸ばす。"""
    dx, dy = ankle[0] - hip[0], ankle[1] - hip[1]
    d = min(math.hypot(dx, dy), thigh + shin - 1e-3)
    a = math.atan2(dy, dx)
    b = math.acos(max(-1.0, min(1.0, (thigh**2 + d**2 - shin**2) / (2 * thigh * d))))
    return hip[0] + thigh * math.cos(a - b), hip[1] + thigh * math.sin(a - b)


def walk_pose(k: int, n: int = 8, H: float = 800, stride: float = 0.42, bob: float = 0.035, lift: float = 0.16) -> dict:
    """歩きの k 枚目（0 から。n 枚で 2 歩、1 歩 n/2 枚）の手足。H は背の高さ、stride は 1 歩の長さ、
    bob は上下のゆれ（いちばん高い所と低い所の差。どれも背の高さに対して）、lift は振り出す足の上がる高さ（脚の長さに対して。
    0.16 でふつうの歩き。ゆっくり静かに歩くなら 0.05 ほど。大きいと、ひざを上げる大げさな歩きになる）。"""
    per = n // 2
    leg, S = 0.50 * H, stride * H

    def foot(j):  # 片足の j 枚目（0 で前に着く）の足首 (x, y)
        if j == 0:
            return S / 2, -0.035 * leg  # かかとで着く（足首は少し上、つま先は上向き）
        # かかとが上がった足は、つま先が地面についたまま（つま先は踏んでいる足と同じだけ下がる）。
        # 足首からつま先までの横の長さが短くなる（0.09H → 0.07H）ので、足首はその分前に置く
        if j == per - 1:
            return S / 2 - S * j / per + 0.02 * H, -0.03 * leg  # up: 踏んでいる足のかかとが上がりはじめる
        if j < per:
            return S / 2 - S * j / per, 0.0  # 踏んでいる: 1 枚ごとに同じだけ後ろへ
        if j == per:
            return -S / 2 + 0.02 * H, -0.06 * leg  # つま先で地面を押す（かかとが上がる）
        u = (j - per) / per  # 浮いて前へ振り出す（後ろ → 腰の下 → 前）
        return -S / 2 + S * u * u * (3 - 2 * u), -math.sin(math.pi * u) * lift * leg

    hip = (0.0, -leg - bob_at((k % per) / per, bob) * H)
    out = {"hip": hip, "H": H, "leg": leg, "phase": (k % per) / per}
    for side, j in (("near", k % n), ("far", (k + per) % n)):
        ankle = foot(j)
        out[side] = {"j": j, "ankle": ankle, "knee": _knee(hip, ankle, leg / 2, leg / 2)}
    # 腕は脚と逆に振る: 手前の脚が前に着く contact で手前の腕がいちばん後ろ、passing で両腕が体の横、次の contact で前
    a = -math.cos(2 * math.pi * k / n) * math.radians(28)
    out["near"]["arm"], out["far"]["arm"] = a, -a
    return out


def draw_walk_sheet(path, first: int, count: int, n: int = 8, size=(1672, 941), H: float | None = None,
                    stride: float = 0.42, facing: str = "right", bob: float = 0.035, lift: float = 0.16):
    """歩きの first 枚目（0 から）から count 枚を、横に並べた下絵（緑の地）にする。"""
    W, Hh = size
    H = H or Hh * 0.82
    im = Image.new("RGB", size, (0, 255, 0))
    g = ImageDraw.Draw(im)
    ground, lw, cell, f = Hh - 50, max(6, int(H * 0.016)), W / count, (1 if facing == "right" else -1)
    for c in range(count):
        P = walk_pose(first + c, n, H, stride, bob, lift)
        cx = cell * (c + 0.5)

        def pt(x, y):
            return cx + f * x, ground + y

        hx, hy = P["hip"]
        hip, neck, r = pt(hx, hy), pt(hx + 0.02 * H, hy - 0.30 * H), 0.065 * H

        def leg(L, col):
            ax, ay = L["ankle"]
            g.line([hip, pt(*L["knee"]), pt(ax, ay)], fill=col, width=lw, joint="curve")
            if L["j"] == 0:
                toe = (ax + 0.08 * H, ay - 0.035 * H)
            elif L["j"] in (n // 2, n // 2 - 1):  # かかとが上がり、つま先が地面
                toe = (ax + 0.07 * H, 0.0)
            else:
                toe = (ax + 0.09 * H, ay)
            g.line([pt(ax - 0.02 * H, ay), pt(*toe)], fill=col, width=lw)

        def arm(L, col):
            a = L["arm"]
            ex, ey = hx + 0.02 * H + 0.17 * H * math.sin(a), hy - 0.28 * H + 0.17 * H * math.cos(a)
            g.line([neck, pt(ex, ey), pt(ex + 0.16 * H * math.sin(a + 0.35), ey + 0.16 * H * math.cos(a + 0.35))],
                   fill=col, width=lw, joint="curve")

        # 重なりの順: 奥の手足 → 胴（灰色の板。奥の腕の付け根を隠す）→ 手前の脚 → 手前の腕。
        #   手足の色だけでは、絵の AI は手前と奥を描き分けない（2 歩目が 1 歩目の写しになった）。どちらの腕が体の前に出て、
        #   どちらが体のかげに隠れるかを、形で見せる。
        arm(P["far"], FAR)
        leg(P["far"], FAR)
        tw = 0.065 * H
        g.polygon([(neck[0] - f * tw * 0.9, neck[1] + 0.02 * H), (neck[0] + f * tw * 1.1, neck[1] + 0.02 * H),
                   (hip[0] + f * tw * 0.9, hip[1]), (hip[0] - f * tw * 0.9, hip[1])], fill=TORSO)
        g.line([hip, neck], fill=BODY, width=int(lw * 1.6))
        g.ellipse([neck[0] - r, neck[1] - 2.1 * r, neck[0] + r, neck[1] - 0.1 * r], outline=BODY, width=lw)
        leg(P["near"], NEAR)
        arm(P["near"], NEAR)
    im.save(path)
    return path


def walk_height(k: int, n: int = 8, bob: float = 0.035) -> float:
    """歩きの k 枚目の、頭のてっぺんの高さ（背の高さ H に対して。地面から）。描けた絵の上下のゆれを、下絵と比べるのに使う。"""
    P = walk_pose(k, n, 1.0, 0.42, bob)
    return -(P["hip"][1] - 0.30 - 2.1 * 0.065)


def _arms(P: dict, pr: str) -> str:
    a, top = P["near"]["arm"], math.radians(28)
    lit = "a little " if abs(a) < 0.6 * top else ""
    if a > 0.2:
        return (f"{pr} NEAR arm swings {lit}forward and is drawn on top of {pr} body, the whole sleeve visible from the shoulder; "
                f"{pr} FAR arm swings {lit}back behind {pr} body and is mostly hidden by it, only its hand showing behind {pr} back")
    if a < -0.2:
        return (f"{pr} FAR arm swings {lit}forward: its shoulder and upper arm are hidden behind {pr} chest, only the forearm and "
                f"hand come out in front of {pr} chest; {pr} NEAR arm swings {lit}back and is drawn on top of {pr} body, the whole "
                f"sleeve visible")
    return (f"both arms hang close to {pr} sides: the near arm is drawn on top of {pr} side, the far arm is hidden behind {pr} body")


# ---------- 腰から上の歩き: 腕の振りだけを描かせる（draw.cycles の swing） ----------
# 足を映さない寄りの絵（腰から上）では、歩きは「腕の振り」と「体の上下のゆれ」で見せる。体と頭は 1 枚の絵（from）のまま、
# 腕だけを 1 枚ずつ描かせる。腕の形は、絵の AI に任せると左右が入れかわったり、振りの大きさが戻ったりするので、
# 1 枚ずつコードで決めた下絵（手前の腕は赤、奥の腕は青、体は灰色の板）を渡す。
# 腕は肩を支点の振り子: 上腕 → 前腕 → 手の順に少しずつ遅れてついてくる（前へ振るときは前腕が後ろに残ってひじが伸び、
# 前で止まるときに前腕が前へ追いついてひじが曲がる。手首も同じ）。ひじは後ろで少し、前で大きく曲がる。
# 角度は真下を 0、進む向きを正にする。振りは小さめが自然に見える（上腕が前 14°・後ろ 18°、ひじ 12〜40° では
# 大きすぎて不自然に見え、粗も目立ったので、前 10°・後ろ 13°、ひじ 10〜30° にした）。
# farWidth は奥の腕の太さ（手前の腕に対する比。0.92 では奥の腕が細く・小さく見えた）。
SWING = {"front": 10, "back": 13, "bend": [10, 30], "lag": 35, "wrist": 6, "relax": 4, "shoulder": 0.05,
         "far": [0, 0], "farWidth": 1.0}


def _pt(p, L, deg, f):
    a = math.radians(deg)
    return (p[0] + f * L * math.sin(a), p[1] + L * math.cos(a))


def _ang(p, q, f):
    """p から q への向き（真下を 0、進む向き f を正、度）。"""
    return math.degrees(math.atan2(f * (q[0] - p[0]), q[1] - p[1]))


def swing_pose(u: float, arm: dict, S: dict | None = None, facing: str = "right") -> dict:
    """腕の振りの 1 回り（2 歩）の位置 u（0〜1）での、手前と奥の腕の関節（台紙の px）。u = 0 で手前の腕がいちばん前、
    0.5 でいちばん後ろ（奥の腕はその逆）。arm は基準の絵の手前の腕 {"shoulder","elbow","wrist","tip"}（px）。"""
    S = {**SWING, **(S or {})}
    f = 1 if facing == "right" else -1
    sh, el, wr, tp = (arm[k] for k in ("shoulder", "elbow", "wrist", "tip"))
    Lu, Lf, Lh = math.dist(sh, el), math.dist(el, wr), math.dist(wr, tp)
    c, A = (S["front"] - S["back"]) / 2, (S["front"] + S["back"]) / 2
    b0, b1 = S["bend"]
    out = {}
    for side, ph in (("near", 2 * math.pi * u), ("far", 2 * math.pi * u + math.pi)):
        up = c + A * math.cos(ph)                                                   # 上腕
        bend = (b0 + b1) / 2 + (b1 - b0) / 2 * math.cos(ph - math.radians(S["lag"]))  # ひじ（上腕より遅れる）
        fore = up + bend
        hand = fore + S["relax"] + S["wrist"] * math.sin(ph)                         # 手（振る向きと逆に残る）
        s0 = (sh[0] + f * S["shoulder"] * Lu * math.cos(ph), sh[1])                  # 肩も少し前後に（体のひねり）
        if side == "far":
            s0 = (s0[0] + f * S["far"][0], s0[1] + S["far"][1])
        e = _pt(s0, Lu, up, f)
        w = _pt(e, Lf, fore, f)
        t = _pt(w, Lh, hand, f)
        out[side] = {"shoulder": s0, "elbow": e, "wrist": w, "tip": t, "up": up, "bend": bend, "hand": hand - fore,
                     "moving": "back" if math.sin(ph) > 0.2 else "forward" if math.sin(ph) < -0.2 else "turning"}
    return out


def _arm_width(arm: dict, width: float | None) -> float:
    return width or math.dist(arm["shoulder"], arm["elbow"]) * 0.32


def _limb_masks(size, L: dict, w: float):
    """下絵の腕の形（肩〜手首の袖と、手首〜指先の手）を、0/255 の絵 2 枚で返す。"""
    arm, hand = Image.new("L", size, 0), Image.new("L", size, 0)
    g = ImageDraw.Draw(arm)
    pts = [L["shoulder"], L["elbow"], L["wrist"]]
    g.line(pts, fill=255, width=int(w), joint="curve")
    for p in pts:
        g.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=255)
    hw = w * 0.75  # 手: 手首から指先へ、少し細い板
    h = ImageDraw.Draw(hand)
    h.line([L["wrist"], L["tip"]], fill=255, width=int(hw))
    t = L["tip"]
    h.ellipse([t[0] - hw / 2, t[1] - hw / 2, t[0] + hw / 2, t[1] + hw / 2], fill=255)
    return arm, hand


def swing_seen(body, arm: dict, u: float, S: dict | None = None, facing: str = "right", width: float | None = None) -> dict:
    """下絵の腕が、画面の中でどれだけ見えるか（0〜1）。near_hand: 手前の手のうち画面に入る割合。far: 奥の腕（袖と手）の
    うち、体に隠れず画面に入る割合。far_hand: 奥の手の同じ割合。描かせる文で「手は映らない」などをはっきり書くのに使う
    （書かないと、下絵では画面の下に隠れている手を、前に曲げて描き入れることがある）。"""
    import numpy as np
    S = {**SWING, **(S or {})}
    W, H = body.size
    J = swing_pose(u, arm, S, facing)
    lw = _arm_width(arm, width)
    m = np.asarray(body.convert("RGBA"))[..., 3] > 128
    m = np.vstack([m, np.zeros((H, W), bool)])  # 画面の下にも描けるよう、高さ 2 倍の紙で数える

    def part(a, hidden=None):
        a = np.asarray(a) > 0
        n = a.sum()
        if not n:
            return 0.0
        v = a.copy()
        v[H:] = False
        if hidden is not None:
            v &= ~hidden
        return float(v.sum() / n)

    na, nh = _limb_masks((W, 2 * H), J["near"], lw)
    fa, fh = _limb_masks((W, 2 * H), J["far"], lw * S["farWidth"])
    both = np.asarray(fa) > 0
    both |= np.asarray(fh) > 0
    return {"near_hand": part(nh), "far": part(Image.fromarray((both * 255).astype("uint8")), m),
            "far_hand": part(fh, m)}


def draw_swing_guide(path, body, arm: dict, u: float, S: dict | None = None, facing: str = "right",
                     width: float | None = None, erase: list | None = None):
    """腕の振りの下絵。body は基準の絵（RGBA、台紙の大きさ）。体を灰色の板にして、奥の腕（青）をそのかげに、
    手前の腕（赤）をその上に描く。erase は、基準の絵の手前の腕を板から消す多角形のリスト（台紙の px）。"""
    import numpy as np
    S = {**SWING, **(S or {})}
    a = np.asarray(body.convert("RGBA"))
    m = a[..., 3] > 128
    W, H = body.size
    im = Image.new("RGB", (W, H), (0, 255, 0))
    g = ImageDraw.Draw(im)
    J = swing_pose(u, arm, S, facing)
    lw = _arm_width(arm, width)

    def limb(L, col, scale=1.0):
        w = lw * scale
        a, h = _limb_masks((W, H), L, w)
        im.paste(col, mask=a)
        im.paste(col, mask=h)
        for p in (L["elbow"], L["wrist"]):  # 関節の印
            g.ellipse([p[0] - w * 0.16, p[1] - w * 0.16, p[0] + w * 0.16, p[1] + w * 0.16], fill=BODY)

    limb(J["far"], FAR, S["farWidth"])
    plate = Image.new("L", (W, H), 0)
    plate.paste(255, mask=Image.fromarray((m * 255).astype("uint8")))
    if erase:
        pd = ImageDraw.Draw(plate)
        for poly in erase:
            pd.polygon([tuple(p) for p in poly], fill=0)
    im.paste(TORSO, mask=plate)
    limb(J["near"], NEAR)
    im.save(path)
    return J


def swing_says(u: float, arm: dict, S: dict | None = None, facing: str = "right", pr: str = "her",
               seen: dict | None = None) -> str:
    """腕の振りの 1 枚を描かせる文（英語）。下絵の形を、見える形の言葉でも書く（色の印だけより外れにくい）。
    seen は swing_seen の結果（あれば、手が画面に入るか・奥の腕が見えるかもはっきり書く）。"""
    S = {**SWING, **(S or {})}
    J = swing_pose(u, arm, S, facing)
    n, fa = J["near"], J["far"]
    top_f, top_b = S["front"], S["back"]

    def how(deg):
        if deg > 0.75 * top_f:
            return "swung forward as far as it goes in this walk"
        if deg > 0.3 * top_f:
            return "swung a little forward"
        if deg < -0.75 * top_b:
            return "swung back as far as it goes in this walk"
        if deg < -0.3 * top_b:
            return "swung a little back"
        return "hanging almost straight down beside the body"

    moving = {"back": ", moving backward", "forward": ", moving forward", "turning": ", about to turn around"}
    near = (f"{pr} NEAR arm (on the viewer's side, drawn over {pr} body, the whole sleeve visible from the shoulder) is "
            f"{how(n['up'])}{moving[n['moving']]}: the upper arm is {abs(round(n['up']))} degrees "
            f"{'in front of' if n['up'] >= 0 else 'behind'} vertical, the elbow bent about {round(n['bend'])} degrees")
    big = (" and its hand is as large as the near hand" if seen is None or seen["far_hand"] >= 0.15 else "")
    thick = (f"; the far arm is exactly as thick as the near arm{big}: where its sleeve shows only as a strip, draw that "
             f"strip as the edge of a full-size arm whose rest is hidden by {pr} body (its outline disappears behind {pr} "
             f"body), never as a thin, small separate arm")
    gone = "is below the bottom edge of the picture and is NOT drawn"
    if seen is not None:
        if seen["near_hand"] < 0.15:
            near += f"; the near forearm runs straight on out of the bottom edge of the picture, so the near hand {gone}"
        elif seen["near_hand"] < 0.85:
            near += "; the near hand is only partly in the picture, cut off by the bottom edge"
    if seen is not None and seen["far"] < 0.03:
        far = (f"{pr} FAR arm is completely hidden behind {pr} body, and its hand {gone}: do not draw any part of the far "
               f"arm or the far hand")
    elif fa["up"] > 0.3 * top_f:
        if seen is not None and seen["far_hand"] < 0.15:
            far = (f"{pr} FAR arm is swung forward behind {pr} body: only a little of its forearm comes out in front of {pr} "
                   f"body just above the bottom edge, and its hand {gone}" + thick)
        else:
            far = (f"{pr} FAR arm is swung forward behind {pr} body: its shoulder and upper arm are hidden, only its forearm "
                   f"and hand come out in front of {pr} body (where they are inside the picture)" + thick)
    elif fa["up"] < -0.3 * top_b:
        hand = (f"; its hand {gone}" if seen is not None and seen["far_hand"] < 0.15
                else " (and its hand, where it is inside the picture)")
        far = f"{pr} FAR arm is swung back behind {pr} body: only part of its sleeve shows behind {pr} back{hand}" + thick
    else:
        far = f"{pr} FAR arm hangs behind {pr} body and is hidden by it"
    return near + "; " + far + "."


KEYS = [(0.0, "CONTACT"), (0.2, "DOWN"), (0.5, "PASSING"), (0.7, "UP"), (1.0, "the next CONTACT")]


def _phase_name(ph: float) -> str:
    """1 歩の中の位置の名前。4 つの形（contact・down・passing・up）に近ければその名前、そうでなければ「A と B の間」。
    1 歩 4 枚: contact・down・passing・up。6 枚: そこに rising・reaching が入る。9 枚: 形と形の間の絵が増える。"""
    for p, nm in KEYS:
        if abs(ph - p) <= 0.051:
            return nm
    a, b = next((KEYS[i], KEYS[i + 1]) for i in range(len(KEYS) - 1) if KEYS[i][0] < ph < KEYS[i + 1][0])
    if ph - a[0] < b[0] - ph - 0.05:
        return f"just after {a[1]}"
    if b[0] - ph < ph - a[0] - 0.05:
        return f"just before {b[1]}"
    alias = {"DOWN": "RISING ", "UP": "REACHING "}.get(a[1], "")
    return f"{alias}(halfway between {a[1]} and {b[1]})"


def walk_says(k: int, n: int = 8, stride: float = 0.42, bob: float = 0.035, pr: str = "her", lift: float = 0.16) -> str:
    """歩きの k 枚目を描かせる文（英語）。足の運び・手前と奥の手足の重なり・体の高さを、絵に見える形で書く。
    art.json の cycles に sheets（1 枚ずつの文）を書かないときに使う。"""
    per = n // 2
    P = walk_pose(k, n, 1.0, stride, bob, lift)
    S, ph = stride, P["phase"]
    low = lift < 0.1  # 足を低く運ぶ静かな歩き（ひざを上げない）
    me = {"her": "her", "his": "him", "their": "them"}.get(pr, pr)  # 「〜の後ろ」の形（behind her / him）
    name = _phase_name(ph)

    def leg(side):
        L = P[side]
        j, ax = L["j"], L["ankle"][0]
        who = f"{pr} {side.upper()} leg"
        if j == 0:
            return f"{who} is stretched forward with only its heel touching the ground (toes up)"
        if j < per - 1:
            if ax > 0.1 * S:
                return f"{who} is in front of {pr} hips with its foot flat on the ground, taking {pr} weight"
            if ax < -0.1 * S:
                return f"{who} is a little behind {pr} hips with its foot flat on the ground"
            return f"{who} is straight and upright under {pr} body with its foot flat on the ground"
        if j == per - 1:
            return f"{who} is behind {pr} body, straight, its heel lifting so that only its toes touch the ground"
        if j == per:
            return f"{who} is stretched far behind {me}, only its toes touching the ground"
        if j == n - 1:
            return (f"{who} reaches forward, almost straight, its heel just above the ground, about to land "
                    f"(it does NOT touch the ground yet)")
        # すれ違う所の前後（1 歩 9 枚など）: 振り出す足が、踏んでいる足の少し後ろか少し前か（文が同じだと、同じ絵に描かれる）
        rel = ("" if abs(ax) <= 0.03 * S else
               ", its foot a little BEHIND the standing foot" if ax < 0 else ", its foot a little AHEAD of the standing foot")
        if low:  # ひざを上げない: 足は地面のすぐ上を通る
            if ax < -0.1 * S:
                return (f"{who} is behind {me}, its toes just leaving the ground, the knee only slightly bent "
                        f"(the foot stays low, NOT kicked up behind)")
            if ax > 0.1 * S:
                return (f"{who} swings forward low, the knee only slightly bent, the foot just above the ground "
                        f"(it does NOT touch the ground; the knee is NOT raised)")
            return (f"{who} passes under {pr} body, the knee only slightly bent, the foot just clearing the ground{rel} "
                    f"(the knee is NOT raised)")
        if ax < -0.1 * S:
            return f"{who} has lifted off the ground behind {me} with the knee bent"
        if ax > 0.1 * S:
            return (f"{who} swings forward with the knee slightly bent and its foot clearly lifted above the ground "
                    f"(it does NOT touch the ground)")
        return f"{who} passes under {pr} body with the knee bent and the foot lifted a little above the ground{rel}"

    parts = [name + ":", leg("near") + ";", leg("far") + "."]
    if abs(P["near"]["ankle"][0] - P["far"]["ankle"][0]) < 0.25 * S:
        parts.append(f"Where the legs overlap, the near leg is drawn in front of the far leg.")
    parts.append("Arms: " + _arms(P, pr) + ".")
    b = bob_at(ph, bob)
    if b <= -0.9 * bob:
        parts.append(f"{pr.capitalize()} body is at its lowest here, but only very slightly lower than at its highest "
                     f"(the knees barely bent).")
    elif b >= -0.1 * bob:
        parts.append(f"{pr.capitalize()} body is at its highest here.")
    return " ".join(parts)
