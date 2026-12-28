"""previz の "steps"（歩き・走りの足運び）の設定を確かめて、Blender と編集に渡す。書き方と動きの決まりは celkit/gait.py の先頭。

人は、celkit のマネキン（"character": "builtin:doll"）か、Mixamo の人（With Skin の FBX。motion は書かない）。
足の着くコマは、art/src/previz/motion.json の "steps" に残り、previz --edit の sfx の "at": "steps"（1 歩ごとに足音）が使う。
"""
from __future__ import annotations

import json

import numpy as np

from . import checks
from .gait import Gait, trouble
from .util import is_num

EG = '{"at": 0.5, "list": [{"len": 0.6, "sec": 0.42}, {"len": 1.2, "sec": 0.33, "times": 4}, {"len": 0.5, "sec": 0.4}]}'
STEP = {"len": ("歩幅、m", 0, 12), "sec": ("前の足が着いてから、この足が着くまでの秒", 0.12, 4), "sink": ("着いたあと、腰を落とす量、m", 0, 0.6),
        "turn": ("この 1 歩で変える体の向き、度", -120, 120), "times": ("くり返す歩数", 1, 200)}
ARMS = ("Shoulder", "Arm", "ForeArm", "Hand")
_said: set = set()                                # もう出した知らせ（1 回の仕事で、同じ知らせを何度も出さない）


def spec(cfg: dict) -> dict | None:
    """art.json の previz の steps を確かめる → {"at", "first", "gait", "list": [{"len", "sec", …} か {"stand"}]}。書いていなければ None"""
    S = cfg.get("steps")
    if S is None:
        return None
    say = lambda v: f"（いまは {json.dumps(v, ensure_ascii=False)[:120]}）"
    if not isinstance(S, dict) or not isinstance(S.get("list"), list) or not S["list"] or not all(isinstance(s, dict) for s in S["list"]):
        raise SystemExit(f"previz の steps（足運び）は、{EG} のように、1 歩ずつを list に並べて書いてください{say(S)}")
    odd = [k for k in S if k not in ("at", "first", "gait", "list") and not checks.memo_of(k, None)]
    if odd:
        raise SystemExit(f"previz の steps に、知らない名前があります: {', '.join(odd)}（使えるのは at・first・gait・list。歩幅は list の len、時刻は sec）")
    at = S.get("at", 0.5)
    if not is_num(at) or at < 0:
        raise SystemExit(f"previz の steps の at（歩き出す時刻、秒）は、0 以上の数で書いてください{say(at)}")
    if S.get("first", "R") not in ("R", "L"):
        raise SystemExit(f'previz の steps の first（1 歩目の足）は、"R" か "L" で書いてください{say(S["first"])}')
    if S.get("gait") not in (None, "run", "walk"):
        raise SystemExit(f'previz の steps の gait は、"run"（走る）か "walk"（歩く）で書いてください{say(S["gait"])}')
    if cfg.get("motion_loop"):
        raise SystemExit("previz の steps（足運び）と motion_loop（動きのくり返し）は、いっしょに使えません（くり返しの頭で、歩き出した所へ戻ってしまいます）。"
                         "歩を times で増やしてください")
    out = []
    for i, s in enumerate(S["list"], 1):
        w = f"previz の steps の list の {i} つ目"
        s = {k: v for k, v in s.items() if not checks.memo_of(k, None)}
        if "stand" in s:
            if len(s) > 1 or not is_num(s["stand"]) or not 0.5 <= s["stand"] <= 600:
                raise SystemExit(f'{w} の stand（止まって、足をそろえて立つ秒）は、0.5 以上の数で、{{"stand": 0.8}} のように、それだけで書いてください{say(s)}')
            out.append({"stand": s["stand"]})
            continue
        odd = [k for k in s if k not in STEP]
        if odd:
            raise SystemExit(f"{w} に、知らない名前があります: {', '.join(odd)}（使えるのは {'・'.join(STEP)}・stand）")
        for k in ("len", "sec"):
            if k not in s:
                raise SystemExit(f'{w} に、{k}（{STEP[k][0]}）がありません。{{"len": 0.6, "sec": 0.42}} のように書いてください{say(s)}')
        for k, v in s.items():
            what, lo, hi = STEP[k]
            if not is_num(v) or not lo <= v <= hi or k == "times" and v != int(v):
                raise SystemExit(f"{w} の {k}（{what}）は、{lo}〜{hi} の{'整数' if k == 'times' else '数'}で書いてください{say(v)}")
        out.append(s)
    if "stand" in out[0] or not any("len" in s for s in out):
        raise SystemExit(f"previz の steps の list は、歩から始めてください（歩き出す前に立っている時間は、at で決めます）{say(S['list'])}")
    return {"at": at, "first": S.get("first", "R"), "gait": S.get("gait"), "list": out}


def rest_of(doll: dict) -> dict:
    """マネキンの、動かす前の骨の頭の場所（tools/previz_blender.py の build_doll と同じ寸法。脚の分だけ）"""
    k = (doll["height"] - doll["height"] / doll["heads"]) / 1.364
    P = {"Hips": (0, 0, .86)}
    for s, x in (("Left", 1), ("Right", -1)):
        P.update({s + n: (x * .085, y, z) for n, y, z in (("UpLeg", 0, .84), ("Leg", -.005, .46), ("Foot", .02, .075), ("ToeBase", -.11, .02))})
    return {n: [k * v for v in p] for n, p in P.items()}


def with_doll(st: dict, doll: dict) -> dict:
    """マネキンの形（poses）と足運びを合わせる: 歩いている間に合わない形を知らせ、腕を振ってよい形（腕が立った形のまま）かを足す"""
    from .previz_doll import LEGS, STAND
    G = Gait(st, rest_of(doll))
    why = trouble(G, st, rest_of(doll))
    if why:
        raise SystemExit(why)
    keys = doll["keys"]
    stand = {n: [[a, v] for a, v in r.items()] for n, r in STAND.items()}
    for a, b in zip(keys, keys[1:]):
        for t0, t1 in G.spans:
            k = next((k for k in ("face", "move", "lift") if a[k] != b[k]), None)
            if k and a["at"] < t1 - 1e-6 and b["at"] > t0 + 1e-6:
                raise SystemExit(f"previz の doll の poses の {k} が、歩いている間（{t0:g}〜{t1:.2f} 秒）に変わっています（{a['at']:g} 秒 → {b['at']:g} 秒）。"
                                 f"歩いている間の向きと進みは、steps の turn と len で書きます。歩いたあとに変えるなら、{t1 + 0.05:.2f} 秒に、前と同じ {k} の形を足してください")
    legs = lambda K: {n: K["bones"].get(n) for n in LEGS} != {n: stand.get(n) for n in LEGS} or bool(K["bones"].get("Hips"))
    for t0, t1 in G.spans:
        for t, what in ((t0, "歩き出す"), (t1, "歩き終わる")):
            j = max([i for i, K in enumerate(keys) if K["at"] <= t + 1e-9], default=0)
            if legs(keys[j]) or j + 1 < len(keys) and legs(keys[j + 1]) and keys[j]["at"] < t - 0.12 and what == "歩き出す":
                m = (f"  ・{what} {t:.2f} 秒のとき、doll の poses の脚か腰が、立った形（stand）ではありません。歩いている間の脚と腰は steps で決まるので、"
                     f"その前後で急に形が変わります。{t:.2f} 秒に stand の形を足すと、なめらかにつながります")
                if m not in _said:
                    _said.add(m)
                    print(m)
                break
    arm = lambda K, s: 0 if any(K["bones"].get(s + n) != stand.get(s + n) for n in ARMS) else 1
    return {**st, "arms": [[arm(K, "Left"), arm(K, "Right")] for K in keys]}


def levels(joints: list, steps: dict, fps: int) -> tuple[list, list]:
    """歩いている間の、腰がいちばん低いコマと、いちばん高いコマ（動きの頭からのコマ番号）。背の 0.4% より小さい揺れは数えない"""
    z = [float(J["Hips"][2]) for J in joints if "Hips" in J]
    lo, hi = [], []
    if len(z) != len(joints) or not z:
        return lo, hi
    least = 0.008 * max(z)
    for t0, t1 in steps.get("spans") or []:
        a, b = max(0, round(t0 * fps)), min(len(z) - 1, round(t1 * fps))
        way, best = 0, a                                      # way: いま探しているのが、低い所（-1）か高い所（+1）か
        for i in range(a, b + 1):
            if way >= 0 and z[best] - z[i] > least:            # 高い所から下がり始めた
                if way > 0:
                    hi.append(best)
                way, best = -1, i
            elif way <= 0 and z[i] - z[best] > least:          # 低い所から上がり始めた
                if way < 0:
                    lo.append(best)
                way, best = 1, i
            elif (z[i] - z[best]) * (way or 1) > 0:
                best = i
        if way < 0:
            lo.append(best)
    return lo, hi


def table(steps: dict, cuts: list, fps: int, joints: list | None = None) -> None:
    """足の着くコマと、腰のいちばん低いコマ・高いコマを、カットごとに出す（原画・足音・効果の時刻を決めるのに使う）"""
    lo, hi = levels(joints or [], steps, fps)
    print("  足の着くコマ（カットの中のコマ番号。L は左足、R は右足。previz --edit の sfx の \"at\": \"steps\" で、足音をここに置けます）")
    for c in cuts:
        got = in_cut(steps, c, fps)
        if got:
            print(f"    {c['name']}: " + "・".join(f"{k['foot']} {k['i']}" + ("（そろえる足）" if k.get("close") else "") for k in got))
        a, b = round(c["from"] * fps), max(round(c["from"] * fps) + 1, round(c["to"] * fps))
        at = [(w, [str(i - a) for i in L if a <= i < b]) for w, L in (("低い", lo), ("高い", hi))]
        if any(L for _, L in at):
            print("      腰がいちばん" + "、いちばん".join(f"{w}コマ {'・'.join(L)}" for w, L in at if L) + "（原画は、足の着くコマと、ここに置く）")


def flow(rows: list, joints: list, W: int) -> list:
    """人を横から追うカットで、足もとの地面が画面を流れる速さ [(カットの中のコマ, 1 コマに動く px（右が正）)]。床に着いて止まっている足が、画面で動いた量で測る。
    rows: <カット>.json の frames、joints: motion.json の joints"""
    out = []
    for a, b in zip(rows, rows[1:]):
        if a.get("hold") or b.get("hold") or not 0 <= a["f"] < len(joints) or b["f"] != a["f"] + 1 or b["f"] >= len(joints):
            continue
        p, q = joints[a["f"]], joints[b["f"]]
        far = lambda n: float(np.hypot(*np.subtract(q[n][:2], p[n][:2])))
        on = [n for n in ("LeftToeBase", "RightToeBase") if n in p and n in q and n in a["j"] and n in b["j"] and "Hips" in p and "Hips" in q
              and far(n) < 0.1 * far("Hips") and a["j"][n][2] > 0]
        if on:
            n = min(on, key=lambda n: p[n][2])
            dx, dy = np.subtract(b["j"][n][:2], a["j"][n][:2])
            if abs(dx) > 3 * abs(dy) and abs(dx) > W / 1000:
                out.append((a["i"], float(dx)))
    return out


def tell_flow(name: str, rows: list, joints: list, W: int) -> None:
    """人を横から追うカットの背景を、長い絵を横に流して作る（film の path）ときの速さを出す"""
    got, n = flow(rows, joints, W), sum(not r.get("hold") for r in rows)
    if len(got) < max(4, n * 0.2):                     # 歩き・走りでない動き（踊りなど）
        return
    v = np.array([d for _, d in got])
    run = float(np.interp(range(n - 1), [i for i, _ in got], v).sum()) if n > 1 else 0.0
    k = max(1, len(v) // 4)
    a, m, b = (float(np.median(q)) for q in (v[:k], v, v[-k:]))
    side = "左" if m < 0 else "右"
    print(f"    {name}: 横に流す背景（film の path）を使うなら、足もとの地面は {side}へ 1 コマ 約 {abs(m):.1f} px（カットの間に、path の横で {run / W:+.2f}）。"
          f"足もとから続いて見える地面は、全部この速さの 1 層に描きます（奥の絵に地面を入れると、さかいがずれて見えます）")
    if max(abs(a), abs(b)) > 1.15 * min(abs(a), abs(b)):
        print(f"      速さが変わるカットです（はじめ 約 {abs(a):.1f} px、終わり 約 {abs(b):.1f} px）。path のキーを途中に足すか、背景も同じカメラで写す previz --bg を使ってください")


def in_cut(steps: dict | None, cut: dict, fps: int) -> list:
    """カットの中で着く足: [{"i": カットの中のコマ番号, "foot", "gain": 音の大きさ（ふつうの 1 歩が 1）}]"""
    got = (steps or {}).get("contacts") or []
    if not got:
        return []
    mid = float(np.median([k["hard"] for k in got if not k.get("close")]))       # そろえる足（close）は静かなので、ふつうの 1 歩の強さには数えない
    a, b = round(cut["from"] * fps), max(round(cut["from"] * fps) + 1, round(cut["to"] * fps))
    out = []
    for k in got:
        f = round(k["t"] * fps)
        if a <= f < b:
            out.append({"i": f - a, "foot": k["foot"], "n": k["n"], "gain": round(min(1.9, max(0.5, (0.5 + k["hard"]) / (0.5 + mid))), 3),
                        **({"close": True} if k.get("close") else {})})
    return out
