"""celkit のマネキン（previz の "character": "builtin:doll"）。Mixamo の人と動きがなくても、プリビズと原画・中割りの下絵を作れる。

立っている・顔を向ける・手を振る・すわる・おじぎくらいの動きと、その人のまわりをカメラが回る場面のための人形。
歩く・走る・跳ぶは、previz の "steps" に、1 歩ずつ歩幅と時刻を書く（celkit/gait.py の先頭）。
踊るなど、全身が続けて動くものは、Mixamo の人と動きを使う（celkit/previz.py の先頭）。

    "previz": {
      "character": "builtin:doll",
      "doll": {
        "height": 1.5,                                  背の高さ（m。既定 1.6）
        "heads": 5.5,                                   頭身（背の高さが、頭いくつ分か。既定 6.5。設定画のキャラに合わせる）
        "poses": [                                      形を置く時刻の順。間は、なめらかにつなぐ。書かなければ、ずっと立っている
          {"at": 0, "pose": "stand"},
          {"at": 1.0, "look": [30, 5]},
          {"at": 1.5, "pose": "wave"}, {"at": 1.75, "pose": "wave2"}, {"at": 2.0, "pose": "wave"}
        ]
      },
      "cuts": [...], "keys": {...}, "draw": {...}       あとは Mixamo の人のときと同じ（時刻も同じ数え方）
    }

形（poses）の 1 つに書けるもの。書かなかったものは、前の形のまま（pose を書き直すと、flip と bones は消える）:
  "at"     時刻（秒）
  "pose"   決まった形: stand（立つ）・wave と wave2（右手を上げて振る。交互に置く）・hands_up（両手を上げる）・point（右手で前を指す）・
           hands_on_hips（腰に手）・bow（おじぎ）・crouch（しゃがむ）・sit（いすにすわる）
  "flip"   true なら、pose と bones の左右を入れかえる（左手を振る、など）
  "look"   顔の向き [横, 上]（度）。横の + は、その人の左手の側（カメラの yaw と同じ向き）、上の + は見上げる。横は ±80 まで
  "face"   体ごとの向き（度）。0 は正面が yaw 0 のカメラ、+ は、その人の左手の側へ回る
  "move"   立つ所 [x, y]（m）。両足の真ん中。+x は（face 0 のとき）その人の左手の側、+y は後ろ
  "lift"   床から浮く高さ（m。とび上がるとき）
  "bones"  骨ごとの回し方 {"RightForeArm": {"z": 40}}。pose の、その骨の分と入れかわる。
           手を横に広げて立った形の軸（x = 左手の側、y = 後ろ、z = 上）のまわりの度。2 つ以上の軸は、書いた順に回す
足はいつも床に付ける（いちばん低い所を、床の高さにそろえる）。形が変わっても両足の所は動かない（脚を bones で動かした形では、腰の所を動かさない）。
"""
from __future__ import annotations

import json
import math

from .util import is_num

BUILTIN = "builtin:doll"
SIDED = ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")
BONES = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", *(s + n for s in ("Left", "Right") for n in SIDED))
LEGS = tuple(s + n for s in ("Left", "Right") for n in ("UpLeg", "Leg", "Foot", "ToeBase"))
MAX_LOOK = 80

STAND = {"LeftArm": {"y": 74}, "RightArm": {"y": -74}, "LeftForeArm": {"z": -12}, "RightForeArm": {"z": 12},
         "LeftUpLeg": {"y": -3}, "RightUpLeg": {"y": 3}, "LeftFoot": {"y": 3}, "RightFoot": {"y": -3}}
POSES = {
    "stand": STAND,
    "wave": {**STAND, "RightArm": {"y": 12}, "RightForeArm": {"y": 98}, "Spine1": {"y": -3}, "Neck": {"y": 4}},
    "wave2": {**STAND, "RightArm": {"y": 12}, "RightForeArm": {"y": 62}, "Spine1": {"y": -3}, "Neck": {"y": 4}},
    "hands_up": {**STAND, "LeftArm": {"y": -62}, "RightArm": {"y": 62}, "LeftForeArm": {"y": -12}, "RightForeArm": {"y": 12}},
    "point": {**STAND, "RightArm": {"y": -6, "z": 78}, "RightForeArm": {"z": 6}},
    "hands_on_hips": {**STAND, "LeftArm": {"y": 48, "z": 18}, "RightArm": {"y": -48, "z": -18},
                      "LeftForeArm": {"y": 92}, "RightForeArm": {"y": -92}},
    "bow": {**STAND, "Hips": {"x": 25}, "Spine": {"x": 12}, "Spine1": {"x": 8}, "Neck": {"x": 8}, "Head": {"x": 6},
            "LeftUpLeg": {"y": -3, "x": -25}, "RightUpLeg": {"y": 3, "x": -25},
            "LeftArm": {"y": 74, "x": -28}, "RightArm": {"y": -74, "x": -28}},
    "crouch": {**STAND, "Hips": {"x": 18}, "Spine": {"x": 14}, "Spine1": {"x": 8}, "Neck": {"x": -14}, "Head": {"x": -12},
               "LeftUpLeg": {"y": -10, "x": -118}, "RightUpLeg": {"y": 10, "x": -118}, "LeftLeg": {"x": 128}, "RightLeg": {"x": 128},
               "LeftFoot": {"x": -28, "y": 10}, "RightFoot": {"x": -28, "y": -10},
               "LeftArm": {"y": 70, "x": -62}, "RightArm": {"y": -70, "x": -62}, "LeftForeArm": {"z": -40}, "RightForeArm": {"z": 40}},
    "sit": {**STAND, "LeftUpLeg": {"y": -4, "x": -88}, "RightUpLeg": {"y": 4, "x": -88}, "LeftLeg": {"x": 88}, "RightLeg": {"x": 88},
            "LeftFoot": {"y": 4}, "RightFoot": {"y": -4}, "LeftArm": {"y": 80, "x": -22}, "RightArm": {"y": -80, "x": -22},
            "LeftForeArm": {"z": -26}, "RightForeArm": {"z": 26}},
}


def _swap(bones: dict) -> dict:
    """左右を入れかえた形（x のまわりはそのまま、y と z のまわりは逆）"""
    def other(n):
        return "Right" + n[4:] if n.startswith("Left") else "Left" + n[5:] if n.startswith("Right") else n
    return {other(n): {a: d if a == "x" else -d for a, d in r.items()} for n, r in bones.items()}


def _pair(where: str, v, eg: str) -> list:
    if not isinstance(v, list) or len(v) != 2 or not all(map(is_num, v)):
        raise SystemExit(f"{where} は、{eg} のように数 2 つで書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
    return v


def spec(cfg: dict) -> dict:
    """art.json の previz の doll を確かめて、Blender に渡す形にする: {"height", "heads", "keys": [{"at", "bones", "face", "move", "lift", "plant"}]}"""
    d = cfg.get("doll", {})
    if not isinstance(d, dict):
        raise SystemExit('previz の doll は、{"height": 1.5, "poses": [...]} のように書いてください（書き方は celkit/previz_doll.py の先頭）')
    odd = [k for k in d if k not in ("height", "heads", "poses")]
    if odd:
        raise SystemExit(f"previz の doll に、知らない名前があります: {', '.join(odd)}（使えるのは height・heads・poses）")
    height, heads = d.get("height", 1.6), d.get("heads", 6.5)
    if not is_num(height) or not 0.2 <= height <= 4:
        raise SystemExit(f"previz の doll の height（背の高さ、m）は、0.2〜4 の数で書いてください（いまは {json.dumps(height, ensure_ascii=False)}）")
    if not is_num(heads) or not 2 <= heads <= 9:
        raise SystemExit(f"previz の doll の heads（頭身）は、2〜9 の数で書いてください（いまは {json.dumps(heads, ensure_ascii=False)}）")
    poses = d.get("poses", [{"at": 0, "pose": "stand"}])
    if not isinstance(poses, list) or not poses or not all(isinstance(p, dict) for p in poses):
        raise SystemExit('previz の doll の poses は、[{"at": 0, "pose": "stand"}, {"at": 1.0, "look": [30, 0]}] のように、形を並べて書いてください')
    now = {"pose": "stand", "flip": False, "look": None, "face": 0, "move": [0, 0], "lift": 0, "bones": {}}
    keys, last = [], None
    for i, p in enumerate(poses):
        w = f"previz の doll の poses の {i + 1} つ目"
        odd = [k for k in p if k != "at" and k not in now]
        if odd:
            raise SystemExit(f"{w} に、知らない名前があります: {', '.join(odd)}（使えるのは at・{'・'.join(now)}）")
        at = p.get("at")
        if not is_num(at) or at < 0:
            raise SystemExit(f"{w} の at（時刻、秒）は、0 以上の数で書いてください（いまは {json.dumps(at, ensure_ascii=False)}）")
        if last is not None and at <= last:
            raise SystemExit(f"{w} の at（{at}）が、1 つ前（{last}）より後になっていません。時刻の順に並べてください")
        last = at
        if "pose" in p:
            now = {**now, "flip": False, "bones": {}}
        now = {**now, **{k: v for k, v in p.items() if k != "at"}}
        if not isinstance(now["pose"], str):
            raise SystemExit(f'{w} の pose は、"wave" のように、形の名前を 1 つ書いてください（いまは {json.dumps(now["pose"], ensure_ascii=False)}。使えるのは {"・".join(POSES)}）')
        if not isinstance(now["flip"], bool):
            raise SystemExit(f"{w} の flip は、引用符を付けずに true か false で書いてください（いまは {json.dumps(now['flip'], ensure_ascii=False)}）")
        if now["pose"] not in POSES:
            raise SystemExit(f"{w} の pose「{now['pose']}」はありません（使えるのは {'・'.join(POSES)}。ほかの形は bones で骨ごとに書きます）")
        if not isinstance(now["bones"], dict):
            raise SystemExit(f'{w} の bones は、{{"RightForeArm": {{"z": 40}}}} のように書いてください')
        for n, r in now["bones"].items():
            if n not in BONES:
                raise SystemExit(f"{w} の bones の「{n}」という骨はありません（使えるのは {'・'.join(BONES)}）")
            if not isinstance(r, dict) or not all(a in ("x", "y", "z") and is_num(v) for a, v in r.items()):
                raise SystemExit(f'{w} の bones の {n} は、{{"x": 10, "z": 40}} のように、軸（x・y・z）と度で書いてください（いまは {json.dumps(r, ensure_ascii=False)}）')
        bones = {**POSES[now["pose"]], **now["bones"]}
        if now["flip"]:
            bones = _swap(bones)
        if now["look"] is not None:                       # 顔の向き。首と頭で分けて回す（頭だけで回すと、首がねじ切れて見える）
            turn, up = _pair(f"{w} の look", now["look"], "[30, 5]")
            if abs(turn) > MAX_LOOK:
                raise SystemExit(f"{w} の look の横（{turn}）は、±{MAX_LOOK} 度までです。それより横や後ろを向かせるなら、face で体ごと回してください")
            bones = {**bones, "Neck": {"x": -0.3 * up, "z": 0.35 * turn}, "Head": {"x": -0.7 * up, "z": 0.65 * turn}}
        for k, what in (("face", "体の向き、度"), ("lift", "床から浮く高さ、m")):
            if not is_num(now[k]):
                raise SystemExit(f"{w} の {k}（{what}）は、数で書いてください（いまは {json.dumps(now[k], ensure_ascii=False)}）")
        keys.append({"at": at, "bones": {n: [[a, v] for a, v in r.items()] for n, r in bones.items()},
                     "face": now["face"], "move": list(_pair(f"{w} の move", now["move"], "[0.5, 0]")), "lift": now["lift"],
                     "plant": 0 if any(n in LEGS for n in now["bones"]) else 1})   # 脚を自分で曲げた形は、足の所にそろえない（片足を上げるなど）
    return {"height": height, "heads": heads, "keys": keys}


SPIN = 30        # 足を床に着けたまま、体がこれより大きく回ったら知らせる（度）


def spins(keys: list[dict], a: float, b: float) -> list[dict]:
    """a〜b 秒のあいだに、足を床に着けたまま、face で体が大きく回る所: [{"from", "to", "deg"（その中で見える分）, "whole", "at"（回り始める秒）}]。
    座った形・浮いている形・脚を自分で曲げた形（片足で回るなど）の間は数えない"""
    def stands(k):
        return not k["lift"] and k["plant"] and not all(any(x == "x" and abs(v) > 60 for x, v in k["bones"].get(s + "UpLeg", [])) for s in ("Left", "Right"))
    out = []
    for p, q in zip(keys, keys[1:]):
        d = q["face"] - p["face"]
        if not d or not (stands(p) and stands(q)):
            continue
        s, e = max(a, p["at"]), min(b, q["at"])
        if e <= s:
            continue
        ease = lambda t: (u := (t - p["at"]) / (q["at"] - p["at"])) * u * (3 - 2 * u)      # Blender 側の、形から形への変わり方と同じ
        r = {"from": s, "to": e, "deg": d * (ease(e) - ease(s)), "whole": d, "at": p["at"]}
        if out and out[-1]["to"] == s and out[-1]["whole"] * d > 0:                      # 同じ向きに回り続けている
            out[-1].update(to=e, deg=out[-1]["deg"] + r["deg"], whole=out[-1]["whole"] + d)
        else:
            out.append(r)
    return [r for r in out if abs(r["deg"]) >= SPIN]


def tell_spins(doll: dict | None, cuts: list[dict]) -> None:
    """その場で向きを変えるのに、足を踏みかえていないカットを知らせる"""
    for c in cuts:
        for r in spins((doll or {}).get("keys") or [], c["from"], c["to"]):
            n = math.ceil(abs(r["whole"]) / 45 - 0.01)
            step = json.dumps({"len": 0, "sec": 0.4, "turn": round(r["whole"] / n), **({"times": n} if n > 1 else {})})
            print(f"  ⚠ {c['name']}: {r['from']:.2f}〜{r['to']:.2f} 秒で、体が {abs(r['deg']):.0f} 度回りますが、足は床に着いたまますべります（回る台に乗ったように見えます）。\n"
                  f"    足を踏みかえて回すには、doll の poses の face は変えずに、steps に \"at\": {r['at']}, \"list\": [{step}, {{\"stand\": 0.5}}] と書きます。"
                  "続けて歩く・走るなら、stand の後ろに歩を並べます（gait は書かなくて構いません）。足もとが映らないカットや、わざとなら、このままで構いません")
