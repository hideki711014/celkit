"""気持ちの辞書（celkit/moods.json）を、タイムシートの文字と骨のキーに書き出す。

気持ち 1 つの言葉で、顔の差し替え（目・口・頬など）・入り方（どの部分が何秒後に変わるか）・体（うつむき・しぼみ・かしげ）・
声の口調が決まる。`celkit lipsync` が、口とまばたきのタイムシートを作るときに一緒に書き出す（`--no-mood` で書き出さない）。

scene.json の書き方:
  "cast": {"mio": {
      "mood": [["L1.start-0.4", "ためらい"], ["L2.start", "決める", 0.8]],   // [時刻, 気持ち, 強さ 0〜1（書かなければ 1）]
      "face": {                                     // 辞書の組の名前 → この人の絵の文字（art.json の faces の variants の名前）
          "eyes":  {"half": "h", "down": "l", "firm": "d", "smile": "s"},
          "mouth": {"smile": "S"},
          "cheek": {"blush": "b"},
          "gaze":  {"at": "c", "away": "l", "other": "r", "away_small": "L", "other_small": "R", "down": "d", "up": "u"}},  // 黒目の向き
      "body": {"unit": 360, "facing": "right",      // 顔の高さ（元の絵の px。体の動きの大きさの基準）と、顔の向き
               "breath": {"amp": 0.005, "period": 3.6},   // ふだんの呼吸（sy の振れと周期の秒。shape の既定は "breath"）
               "scale": 1.5},                             // 体の動きの大きさ（既定 1.5。{"pose": 2, "beat": 1, "breath": 1.5} で別々にも）
      "acts": [["L1.end+0.3", "くすっと笑う"]],       // 動き: 気持ちと別に入れる体の型と顔（_beats の型。face があれば、そのあいだだけ顔も替える）
      "acting": {"outgoing": 0.8, "steady": 0.7,       // その人の演技のくせ（acting()。つまみ 2 つと、気持ち・体の型の上書き）
                 "moods": {"照れ": {"body": {"yaw": 0}}}, "beats": {"笑う": {...}}},
      "look": [[0, "front"], ["L2.start+1.2", "content"], ["L3.end", "front"]]   // 見る所（解説のナレーション。下の「見る所」）
  }},
  "lines": [{"who": "mio", "text": "……よし。", "mood": "決める", "act": "うなずく", "look": "content"}],   // mood は台詞の lead 秒前、act と look は台詞の始まり
  "moods": {"照れ": {"enter": {"mouth": 1.0}}}       // 辞書の上書き・追加（face・enter・body は中の名前ごとに）

組の文字は "s" と書くと、目は開いた目（o）を、口は閉じた口（X）を、黒目は真ん中（c）を、ほかの部分は既定の文字を、その文字に替える。
辞書の face の部分は、候補の並び（["down", "away"]）のほかに、[[秒, 候補], ...] と書くと、気持ちのキーからの秒ごとに替える（黒目の向きなど）。
{"o": "s", "h": "t"} と書くと、文字ごとに替える。その人の絵にない組は、候補の次の組を探し、どれもなければ替えない。

重ね方の決まり（Live2D と VRM の決まり、ほかのツールの失敗から）:
  - まばたき・口パク・目のキー（cast.eyes）は今までどおり動かし、気持ちは「どの絵の文字を使うか」だけを替える。
  - 口は、話しているあいだは口パクの口。黙っているあいだだけ、気持ちの口にする。
  - 目の組は、まばたきの閉じたコマで替える（switch: "pop" の気持ちはすぐ替える）。目を閉じた組のあいだと、
    blink: "none" の気持ちのあいだは、自動のまばたきを入れない。
  - 黒目の向き（face の gaze）は、黒目のタイムシート（tracks.<人>.gaze）の真ん中の所だけ替える（書いたキーが勝つ）。
    気持ちに入って黒目の向きが替わる時は、目が開いていれば直前にまばたきを入れる（アニメで多い入れ方）。ほかのまばたきから 0.6 秒以内なら
    入れず、目を開けたまま向きが替わる（2 回続くと目が震えて見えた）。中割りの文字は lipsync があとで挟む。
  - 体は、骨のキー（タイムシートの tracks.<人>.bones の head・body・breath）に書き出す。scene.json の骨に "sheet": "mio.head" と書くと、
    その骨が使う。呼吸は気持ちごとに速さと深さを変え（breath）、気持ちが変わったときは体の型（beat。ため息など）を一度だけ足す。
  - 動きを声の台詞（"file" の笑い声など）に付けると、型の voice に従い、肩のはずみを声の山に合わせる（act_shape）。
  - 型の hair（と voice.hair）で、髪のばねをはじく時を tracks.<人>.bones.hair.kick に書く（撮影台の spring の骨が sheet で読む）。
  - 演技のあいだ（体の型・動き・姿勢が移るあいだ・話しているあいだ）は、ふだんの呼吸を止める（body.breath の hold・during）。
    止めた息は、演技が終わると休んだ所から吸い直す。
見る所（cast.<人>.look と台詞の look。解説動画のナレーション役。ふだんは画面の中央を向き、ときどき正面を向く）:
  - "front"（見ている人。正面の顔で黒目は真ん中）と "content"（画面の中身。顔を body.yaw の away の側へ向け、黒目もそちらへ）。
    角度と黒目は cast.<人>.body.yaw.look で替えられる（既定 {"front": {"yaw": 0, "gaze": "at"}, "content": {"yaw": 14, "gaze": "away"}}）。
  - 黒目が先に替わり（目が開いていれば直前にまばたき。ほかのまばたきから 0.6 秒以内なら入れない）、0.1 秒おくれて顔が 0.4 秒で向く。
  - look を書いた人は、顔の向きを look だけで決める（気持ちの body.yaw は使わない）。黒目は、気持ちが真ん中（at）にしている所だけ look で替える
    （悲しみで下を向くなど、気持ちがそらした黒目はそのまま）。
同じ場面・同じ辞書なら、何度書き出しても同じになる（まばたきの乱数は人の名前から作る）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
from pathlib import Path

DICT = Path(__file__).with_name("moods.json")
EYES_OPEN, EYES_CLOSED, MOUTH_REST, GAZE_CENTER = "o", "c", "X", "c"
MERGE = ("face", "enter", "body", "axes", "breath")
SCALE = 1.5   # 体の動きの大きさの既定（cast.<人>.body.scale を書かないとき）
LOOK = {"front": {"yaw": 0, "gaze": "at"}, "content": {"yaw": 14, "gaze": "away"}}   # 見る所の既定（cast.<人>.body.yaw.look で上書き）
LOOK_JA = {"front": "正面", "content": "中身"}
LOOK_DELAY, LOOK_TIME = 0.1, 0.4   # 黒目から顔までのおくれと、顔が向く秒数


def _merge(base: dict, over: dict) -> dict:
    """気持ちの辞書の上書き（face・enter・body・axes・breath は中の名前ごと、ほかは置きかえ。_beats は型の名前ごとに置きかえ）。"""
    for name, ov in over.items():
        e = dict(base.get(name, {}))
        for k, v in ov.items():
            e[k] = {**e.get(k, {}), **v} if k in MERGE and isinstance(v, dict) else v
        base[name] = e
    return base


def load(sc, who: str | None = None) -> dict:
    """辞書を読み、場面の "moods" で上書き・追加する。who を渡すと、その人の演技のくせ（cast.<人>.acting）も重ねる。"""
    base = _merge(json.loads(DICT.read_text(encoding="utf-8")), sc.data.get("moods") or {})
    spec = ((sc.data.get("cast") or {}).get(who) or {}).get("acting") if who else None
    return acting(base, spec) if spec else base


def acting(base: dict, spec: dict) -> dict:
    """人ごとの演技のくせ（cast.<人>.acting。同じ辞書だと、性格のちがう人も同じ照れ方になるため。案。目で見て直す）。
    つまみ 2 つで辞書の全部の体の型と気持ちの体を変えてから、moods（気持ちごとの上書き。場面の "moods" と同じ決まり）と
    beats（体の型を名前ごとに置きかえ・足す。つまみはかけない）を重ねる。つまみは 0.5 で変えない。
      outgoing（外向き 0〜1）: 高いほど体の型が大きく速く、姿勢があご・胸を上げる側へ寄る。
      steady（落ち着き 0〜1）: 高いほど肩がすくまず（sink のマイナスが小さい）、黒目の動きの間が短い（早く見返す）。
    Smith & Neff 2017（同じ身ぶりでも、大きさ・前や上へ出る → 外向きに、肩の上がり・つかえ → 落ち着かない印象に見える）から。
    人の場面・ライブとも、mood.load(sc, who) がこれを通す（live.js は Python が重ねた辞書を受け取る）。"""
    o, s = float(spec.get("outgoing", 0.5)), float(spec.get("steady", 0.5))
    amp, tk = 1 + 0.8 * (o - 0.5), 1 - 0.4 * (o - 0.5)       # 大きさ・時間（小さいほど速い）
    sh = max(0.2, 1 - 0.8 * (s - 0.5))                        # 肩のすくみ（sink のマイナス）
    gz = tk * max(0.4, 1 - 0.6 * (s - 0.5))                    # 黒目の動きの間
    up = 0.3 * (o - 0.5)                                       # 姿勢をあご・胸の上へ寄せる量
    out = copy.deepcopy(base)
    mine = spec.get("beats") or {}
    for name, B in out.get("_beats", {}).items():
        if name.startswith("_") or name in mine:
            continue
        for c in list(B):
            if c in BEAT_CH:
                B[c] = [[k[0] * tk, k[1] * amp * (sh if c == "sink" and k[1] < 0 else 1), *k[2:]] for k in B[c]]
            elif c == "hair":
                B[c] = [[k[0] * tk, k[1]] for k in B[c]]
            elif c == "face":
                B[c] = {r: [[k[0] * tk, k[1]] for k in ks] for r, ks in B[c].items()}
            elif c == "voice":
                B[c] = {**B[c], "peak": B[c].get("peak", 0) * amp, "settle": B[c].get("settle", 0.5) * tk}
    if "_default" in out:
        out["_default"]["enter"] = {k: v * tk for k, v in out["_default"].get("enter", {}).items()}
    for name, e in out.items():
        if name.startswith("_"):
            continue
        b = body_of({"axes": e.get("axes", {}), "body": e.get("body", {}), "breath": e.get("breath", {})}, 1.0)
        e["body"] = {**e.get("body", {}), "nod": b["nod"] - up, "sink": (b["sink"] * (sh if b["sink"] < 0 else 1)) - up,
                     "tilt": b["tilt"], "time": b["time"] * tk}
        if e.get("enter"):
            e["enter"] = {k: v * tk for k, v in e["enter"].items()}
        g = (e.get("face") or {}).get("gaze")
        if _is_pattern(g):
            e["face"] = {**e["face"], "gaze": [[k[0] * gz, k[1]] for k in g]}
    out = _merge(out, spec.get("moods") or {})
    out["_beats"] = {**out.get("_beats", {}), **copy.deepcopy(mine)}
    return out


def entry(moods: dict, name: str) -> dict:
    if name not in moods or name.startswith("_"):
        names = "・".join(k for k in moods if not k.startswith("_"))
        raise SystemExit(f"気持ちの辞書に「{name}」がありません（ある気持ち: {names}。scene.json の \"moods\" で足せます）")
    d = moods["_default"]
    e = dict(moods[name])
    e["enter"] = {**d["enter"], **e.get("enter", {})}
    for k in ("switch", "blink", "lead"):
        e.setdefault(k, d[k])
    e.setdefault("axes", {})
    e.setdefault("face", {})
    return e


def _mood_of(v):
    return (v, 1.0) if isinstance(v, str) else (v[0], float(v[1]) if len(v) > 1 else 1.0)


def used(sc, who: str) -> bool:
    C = sc.cast.get(who, {})
    return bool(C.get("mood") or C.get("acts") or C.get("look")) \
        or any(L.get("who") == who and (L.get("mood") or L.get("act") or L.get("look")) for L in sc.lines)


def look_spec(C: dict) -> dict:
    """見る所ごとの顔の向き（度）と黒目の組。cast.<人>.body.yaw.look で上書き。"""
    over = ((C.get("body") or {}).get("yaw") or {}).get("look") or {}
    return {k: {**LOOK.get(k, {}), **over.get(k, {})} for k in {*LOOK, *over}}


def looks_of(sc, who: str, T) -> list[tuple[float, str]]:
    """その人の見る所のキー [(秒, "front" / "content")]。cast の look と、台詞に付けた look（台詞の始まり）。"""
    C = sc.cast.get(who, {})
    spec = look_spec(C)
    out = [(T(k[0]), k[1]) for k in C.get("look", [])]
    out += [(T(f"L{L.get('i', i)}.start"), L["look"]) for i, L in enumerate(sc.lines) if L.get("who") == who and L.get("look")]
    for _, k in out:
        if k not in spec:
            raise SystemExit(f"見る所「{k}」がありません（{who}）。front・content か、cast.{who}.body.yaw.look に書いた名前を使ってください")
    return sorted(out, key=lambda k: k[0])


def keys_of(sc, who: str, moods: dict, T) -> list[tuple[float, str, float]]:
    """その人の気持ちのキー [(秒, 気持ち, 強さ)]。cast の mood と、台詞に付けた mood（台詞の lead 秒前）。
    頭の台詞の mood が 0 秒より前から始まるときは、cast の「はじめの気持ち」に消されないように、そのすぐあとに始める。"""
    out = []
    for k in sc.cast.get(who, {}).get("mood", []):
        name, amt = _mood_of(k[1:])
        entry(moods, name)
        out.append((T(k[0]), name, amt))
    first = list(out)
    for i, L in enumerate(sc.lines):
        if L.get("who") == who and L.get("mood"):
            name, amt = _mood_of(L["mood"])
            t = T(f"L{L.get('i', i)}.start") - entry(moods, name)["lead"]
            if t < 0:
                t = max([t] + [k[0] for k in first if k[0] <= 0])
            out.append((t, name, amt))
    return sorted(out, key=lambda k: k[0])


def voice_style(sc, line: dict, actor: dict) -> str | None:
    """台詞の声の口調。台詞に style があればそれ。なければ人の style に、台詞の気持ちの口調（voice）を足す。"""
    if "style" in line or not line.get("mood"):
        return line.get("style", actor.get("style"))
    v = entry(load(sc, line.get("who")), _mood_of(line["mood"])[0]).get("voice")
    s = actor.get("style")
    return " ".join(x for x in (s, v) if x) or None


# ---------- 部分ごとの組 → この人の絵の文字 ----------
def _rest(sc, who: str, region: str) -> str:
    if region == "eyes":
        return EYES_OPEN
    if region == "mouth":
        return MOUTH_REST
    if region == "gaze":
        return sc.cast.get(who, {}).get("tracks", {}).get("gaze", {}).get("default", GAZE_CENTER)
    return sc.cast.get(who, {}).get("tracks", {}).get(region, {}).get("default", "_")


def _is_pattern(spec) -> bool:
    """face の部分が [[秒, 候補], ...]（秒ごとに替える）か。"""
    return isinstance(spec, list) and bool(spec) and isinstance(spec[0], list)


def resolve(sc, who: str, region: str, cands) -> tuple[str | None, dict]:
    """候補の組のうち、この人の絵にある最初の組と、その文字の替え方 {元の文字: 替える文字}。"""
    have = sc.cast.get(who, {}).get("face", {}).get(region, {})
    for c in [cands] if isinstance(cands, str) else cands:
        if c in have:
            m = have[c]
            return c, ({_rest(sc, who, region): m} if isinstance(m, str) else dict(m))
    return None, {}


# ---------- 骨のキー（player/stage.js の sample と同じ引き方） ----------
EASE = {
    "linear": lambda x: x,
    "in": lambda x: x ** 3,
    "out": lambda x: 1 - (1 - x) ** 3,
    "inOut": lambda x: 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2,
    "step": lambda x: 0.0,
}


def sample(keys: list, t: float) -> float:
    if t <= keys[0][0]:
        return keys[0][1]
    for a, b in zip(keys, keys[1:]):
        if t < b[0]:
            x = (t - a[0]) / max(1e-6, b[0] - a[0])
            return a[1] + (b[1] - a[1]) * EASE.get(b[2] if len(b) > 2 else "inOut", EASE["inOut"])(x)
    return keys[-1][1]


def body_of(e: dict, amt: float) -> dict:
    """体の値。辞書の body に書いてなければ、axes（高ぶり・張り・向き）から決める（案。目で見て直す）。
    nod: うつむき（張りが低い・相手から目をそらすほど下へ）、sink: 体がしぼむ（張りが低いほど。Wallbott 1998）、
    time: 移るのにかける秒（高ぶりが低いほどゆっくり。Lasseter の中割りの枚数: 0.25 秒 ≒ 2 コマ打ちで 2 枚、0.9 秒 ≒ 9 枚）。"""
    ax, b, br = e["axes"], e.get("body", {}), e.get("breath", {})
    ar, pw, tw = ax.get("arousal", 0), ax.get("power", 0), ax.get("toward", 0)
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    return {
        "nod": b.get("nod", clamp(-0.6 * pw - 0.4 * tw, -0.4, 1.0)) * amt,
        "sink": b.get("sink", clamp(-pw, -0.5, 1.0)) * amt,
        "tilt": b.get("tilt", 0) * amt,
        "yaw": b.get("yaw", 0) * amt,   # 顔の向き（度。相手・カメラからそらす向きがプラス。cast.<人>.body.yaw を書いた人だけ）
        "time": b.get("time", 0.9 - 0.65 * (ar + 1) / 2),
        "snap": ar > 0.5,   # 高ぶりが高いときは、少し行き過ぎて戻る
        "speed": 1 + (br.get("speed", 1 + 0.3 * ar) - 1) * amt,
        "depth": 1 + (br.get("depth", 1.0) - 1) * amt,
    }


def head_body(nod: float, sink: float, tilt: float, chest: float, amp: float, cfg: dict, turn: float = 0.0) -> dict:
    """体の値 → 骨の値。unit は顔の高さ（px）、facing は顔の向き（right / left / front）。うなずきは顔の向きへ回す（front は回さない）。
    chest（大きな息）は、肩から上をまとめて持ち上げる（呼吸の骨の sy で伸ばすと、首が伸びて見えた）。
    chest 1 で、ふだんの呼吸の振れ（amp）の 1.5 倍 × unit だけ上がる。
    turn（首を左右へ振る。1 で頭が右へ unit の 3%。首を横に振る のために足した）: 頭を横へずらし、正面の顔は
    振る向きへ 2 度だけ回す（あごを軸に振り子のように。ずらすだけでは、すべって見えるので）。描いた絵は 1 枚なので、顔の向きは変えない。"""
    u = float(cfg.get("unit", 300))
    facing = cfg.get("facing", "right")
    if facing == "front":   # 正面の顔: うなずきは上下だけ（絵の面の中で回すと、首をかしげて見える）。かしげはそのまま回す
        rot = tilt + turn * 2.0
    else:
        f = -1.0 if facing == "left" else 1.0
        rot = f * (nod * 3.0 + tilt)
    return {("head", "y"): nod * 0.05 * u, ("head", "rot"): rot, ("head", "x"): turn * 0.03 * u,
            ("body", "y"): (sink * 0.03 - chest * amp * 1.5) * u}


def breath_form(shape):
    """呼吸の形: 波の進み u（1 で 1 回）→ 0（休んだ所）〜 1（吸いきった所）。u = 0 は休んだ所から吸い始める。
    "breath" は 吸う 3 割・止める 1 割・吐く 5 割・休む 1 割（player/stage.js の waveShape と同じ形）。"""
    import math
    if shape in (None, "sin"):
        return lambda u: (1 - math.cos(u * 2 * math.pi)) / 2
    r = (3, 1, 5, 1) if shape == "breath" else shape
    tot = sum(r)
    a, b, c = r[0] / tot, (r[0] + r[1]) / tot, (r[0] + r[1] + r[2]) / tot
    sm = lambda x: 0.0 if x <= 0 else 1.0 if x >= 1 else x * x * (3 - 2 * x)

    def f(u):
        x = u - math.floor(u)
        if x < a:
            return sm(x / a)                                  # 吸う
        if x < b:
            return 1.0                                        # 止める
        if x < c:
            return 1 - sm(((x - b) / (c - b)) ** 0.7)         # 吐く（はじめが速く、だんだんゆっくり）
        return 0.0                                            # 休む
    return f


BEAT_CH = ("chest", "sink", "nod", "tilt", "turn")


def beat_def(moods: dict, name: str) -> dict:
    """体の型（_beats）。chest: 大きな息（肩から上が上がる。1 でふだんの呼吸の振れの 1.5 倍）、sink・nod・tilt: 姿勢と同じ値、
    turn: 首を左右へ振る（1 で頭が右へ unit の 3%。head_body）。
    どの列も 0 で始まり 0 で終わる（気持ちの姿勢の上に、一度だけ足す）。"""
    B = moods.get("_beats", {})
    if name not in B:
        raise SystemExit(f"体の型「{name}」が _beats にありません（ある型: {'・'.join(k for k in B if not k.startswith('_'))}）")
    d = {c: k for c, k in B[name].items() if c in BEAT_CH}
    for c, k in d.items():
        if abs(k[0][1]) > 1e-9 or abs(k[-1][1]) > 1e-9:
            raise SystemExit(f"体の型「{name}」の {c} は 0 で始まり 0 で終わってください")
    return d


def beat_len(bd: dict) -> float:
    return max(k[-1][0] for k in bd.values()) if bd else 0.0


def acts_of(sc, who: str, moods: dict, T) -> list[tuple[float, str, float, int | None]]:
    """その人の動きのキー [(秒, 動き, 強さ, 台詞の番号)]。cast の acts（台詞の番号は None）と、台詞に付けた act（台詞の始まり）。
    動きは _beats の型。"""
    out = []
    for k in sc.cast.get(who, {}).get("acts", []):
        name, amt = _mood_of(k[1:])
        beat_def(moods, name)
        out.append((T(k[0]), name, amt, None))
    for i, L in enumerate(sc.lines):
        if L.get("who") == who and L.get("act"):
            name, amt = _mood_of(L["act"])
            beat_def(moods, name)
            out.append((T(f"L{L.get('i', i)}.start"), name, amt, i))
    return sorted(out, key=lambda k: k[0])


def voice_bursts(path, rng: float = 14.0, gap: float = 0.1) -> list[tuple[float, float]]:
    """声の山（笑いの「は」など）[(秒, 強さ 0〜1)]。10 ms ごとの大きさの山のうち、いちばん大きい所から rng dB 以内のもの。
    gap 秒より近い山は、大きいほうだけ残す。"""
    import numpy as np
    import soundfile as sf
    from .util import SILENCE
    y, sr = sf.read(str(path), dtype="float32")
    if y.ndim > 1:
        y = y.mean(1)
    hop = sr // 100
    n = len(y) // hop
    if not n:
        return []
    db = np.array([20 * np.log10(np.sqrt((y[i * hop:(i + 1) * hop] ** 2).mean()) + 1e-9) for i in range(n)])
    top = db.max()
    if top < SILENCE:                                  # 無音なら、どこも「いちばん大きい所」と同じになる
        return []
    out: list[tuple[float, float]] = []
    for i in range(n):
        if db[i] > top - rng and db[i] >= db[max(0, i - 6):i + 7].max():
            t, v = (i + 0.5) / 100, float((db[i] - (top - rng)) / rng)
            if out and t - out[-1][0] < gap:
                if v > out[-1][1]:
                    out[-1] = (t, v)
                continue
            out.append((t, v))
    return out


def act_shape(sc, moods: dict, name: str, line: dict | None) -> tuple[dict, dict, str, list]:
    """動きの体のキーと顔のキーと、髪をはじく時（hair: [[秒, {y, x, rot}], ...]）。型に voice があり、動きを付けた台詞に声があれば、
    声に合わせて作り直す: voice.ch の列（笑うなら肩の sink）は、声の山ごとに 1 回はずむ（大きい山ほど大きく）。ほかの列と顔のキーと
    髪をはじく時は、型の最後のはずみが声の最後の山にそろうよう、時間を伸び縮みする（voice.hair があれば、髪は声の山ごとにはじく）。
    返す: (体のキー, 顔のキー, 見直し用の文, 髪をはじく時)"""
    B = moods["_beats"][name]
    bd, face, hair = beat_def(moods, name), B.get("face", {}), B.get("hair", [])
    V = B.get("voice")
    if not V or not line or not line.get("wav"):
        return bd, face, "", hair
    # gap: 笑いの「は」の間は 0.2 秒ほど（Provine 2000）。0.18 秒より近い山を別々にはずませると、2 コマで上下するふるえに見えた
    bursts = voice_bursts(sc.build / line["wav"], V.get("range", 14.0), V.get("gap", 0.18))
    if not bursts:
        return bd, face, "", hair
    ch, peak, back = V["ch"], float(V["peak"]), float(V.get("back", 0.0))
    fall, settle, lag = float(V.get("fall", 0.12)), float(V.get("settle", 0.6)), float(V.get("lag", 0.0))
    keys = [[0, 0]]
    for j, (tb, v) in enumerate(bursts):
        a = 0.25 + 0.75 * v
        tp = max(tb + lag, keys[-1][0] + 0.04)
        keys.append([round(tp, 3), round(peak * a, 3), "out"])
        tr = tp + fall
        if j + 1 < len(bursts):
            tr = min(tr, bursts[j + 1][0] + lag - 0.05)
        if tr > tp + 0.03:
            keys.append([round(tr, 3), round(back * a, 3), "inOut"])
    keys.append([round(keys[-1][0] + settle, 3), 0, "inOut"])
    # 型の最後のはずみ（いちばん大きい振れの 1 割より大きい最後のキー）を、声の最後の山へ
    big = max(abs(k[1]) for k in bd[ch])
    t_def = max(k[0] for k in bd[ch] if abs(k[1]) >= 0.1 * big)
    k_t = (bursts[-1][0] + lag + 0.35) / (t_def + 0.35)
    out = {c: ([[round(k[0] * k_t, 3), *k[1:]] for k in ks] if c != ch else keys) for c, ks in bd.items()}
    out[ch] = keys
    face2 = {r: [[round(k[0] * k_t, 3), *k[1:]] for k in ks] for r, ks in face.items()}
    if V.get("hair"):   # 髪は、声の山ごとに（大きい山ほど強く）はじく
        hair2 = [[round(max(tb + lag, 0.0), 3), {p: v * (0.25 + 0.75 * a) for p, v in V["hair"].items()}] for tb, a in bursts]
    else:
        hair2 = [[round(k[0] * k_t, 3), k[1]] for k in hair]
    note = f"声の山 {len(bursts)} 回（{' '.join(f'{t:.2f}' for t, _ in bursts)} 秒）にはずみを合わせ、ほかを {k_t:.2f} 倍の長さに"
    return out, face2, note, hair2


def simplify(ts: list, vs: list, tol: float, nd: int) -> list:
    """コマごとの値を、まっすぐな線でつないでも tol より離れない所だけのキーにする（撮影台は線でつなぐ）。"""
    out, i, n = [0], 0, len(ts)
    while i < n - 1:
        j = i + 1
        while j + 1 < n:
            a, b = (vs[i], ts[i]), (vs[j + 1], ts[j + 1])
            if any(abs(a[0] + (b[0] - a[0]) * (ts[k] - a[1]) / (b[1] - a[1]) - vs[k]) > tol for k in range(i + 1, j + 1)):
                break
            j += 1
        out.append(j)
        i = j
    keys = [[round(ts[k], 3), round(vs[k], nd), "linear"] for k in out]
    keys[0] = keys[0][:2]
    return keys


def _move(keys: list, t0: float, dur: float, target: float, snap: bool) -> None:
    """keys（[[t, v, ease], ...]）を、t0 から dur 秒かけて target へ移す（途中のキーは、その時の値から続ける）。"""
    if t0 <= 0:   # 場面の頭の気持ちは、はじめからその形
        keys[:] = [[0, round(target, 3)]]
        return
    prev = sample(keys, t0)
    if abs(target - prev) < 1e-4:
        return
    while keys and keys[-1][0] >= t0:
        keys.pop()
    keys.append([round(t0, 3), round(prev, 3), "linear" if not keys else "inOut"])
    if snap:
        keys.append([round(t0 + dur, 3), round(prev + (target - prev) * 1.15, 3), "out"])
        keys.append([round(t0 + dur + 0.3, 3), round(target, 3), "inOut"])
    else:
        keys.append([round(t0 + dur, 3), round(target, 3), "inOut"])


# ---------- 書き出し ----------
def apply(sc, who: str, tr: dict, frames: int, fps: int, T, lines: list, lead: int, key_track) -> list[str]:
    """tr（その人のタイムシート）の目・口・ほかの部分を気持ちで替え、骨のキーを足す。見直し用の文を返す。"""
    moods = load(sc, who)
    C = sc.cast.get(who, {})
    keys = keys_of(sc, who, moods, T)
    acts = acts_of(sc, who, moods, T)
    looks = looks_of(sc, who, T)
    by_i = {L["i"]: L for L in lines}
    shapes = [act_shape(sc, moods, name, by_i.get(i) if i is not None else None) for _, name, _, i in acts]
    F = lambda t: max(0, min(frames, int(round(t * fps))))
    notes = []

    # 部分ごとの「その時の替え方」を、コマごとに
    regions = {"eyes", "mouth"} | {r for _, n, _ in keys for r in entry(moods, n)["face"]}
    regions |= set(C.get("face", {}))
    regions |= {r for _, face, _, _ in shapes for r in face}
    if looks:
        regions |= {"gaze"}
    maps = {r: [{}] * frames for r in regions}
    blink_ok = [True] * frames
    switch = [None] * frames          # 目の組が替わったコマ → "blink" / "pop"
    gaze_in = []                      # 気持ちに入って黒目の向きを替えるコマ（直前にまばたき）
    for t, name, amt in keys:
        e = entry(moods, name)
        for f in range(F(t), frames):
            blink_ok[f] = e["blink"] != "none"
        got = []
        for r in regions:
            spec = e["face"].get(r, [])
            t_r = t if t <= 0 else t + e["enter"].get(r, e["enter"]["_other"])   # 場面の頭の気持ちは、はじめのコマからその顔
            segs = spec if _is_pattern(spec) else [[0, spec]]
            said = []
            for dt, cands in segs:
                sel, m = resolve(sc, who, r, cands)
                for f in range(F(t_r + dt), frames):
                    maps[r][f] = m
                said.append((dt, sel, m))
            if r == "eyes" and F(t_r) < frames:
                switch[F(t_r)] = e["switch"]
            if r == "gaze" and t > 0:
                gaze_in.append(F(t_r))
            if r in e["face"]:
                words = [(f"{dt:g} 秒 " if _is_pattern(spec) else "") + (f"{sel}（{'・'.join(f'{a}→{b}' for a, b in m.items())}）" if sel else "絵なし")
                         for dt, sel, m in said]
                got.append(f"{r} " + "、".join(words))
        notes.append(f"{t:6.2f} 秒 {name}（{amt:g}）: " + "、".join(sorted(got)) if got else f"{t:6.2f} 秒 {name}（{amt:g}）")

    # 動きの顔（_beats の face）: 気持ちの顔の上に、動きのあいだだけ替える。キー [[秒, 候補], ...] の候補が null なら気持ちの顔に戻す。
    #   目はすぐ替え（まばたきを待たない）、替えたあいだは自動のまばたきを入れない。口は、黙っているあいだだけ（気持ちの口と同じ）
    for (t0, name, amt, _), (bd, face, vnote, _) in zip(acts, shapes):
        end = t0 + beat_len(bd)
        got = []
        for r, ks in face.items():
            ks = sorted(ks, key=lambda k: k[0])
            for j, (dt, cands) in enumerate(ks):
                a = F(t0 + dt)
                b = F(t0 + ks[j + 1][0]) if j + 1 < len(ks) else F(end)
                if cands is None or a >= b:
                    continue
                sel, m = resolve(sc, who, r, cands)
                if not sel:
                    continue
                got.append(sel)
                for f in range(a, b):
                    maps[r][f] = m
                    if r == "eyes":
                        blink_ok[f] = False
                if r == "eyes" and a < frames:
                    switch[a] = "pop"
        notes.append(f"{t0:6.2f} 秒 動き {name}（{amt:g}）〜{end:.2f} 秒" + (f": {'・'.join(dict.fromkeys(got))}" if got else "")
                     + (f"。{vnote}" if vnote else ""))

    # 見る所の黒目: 気持ちの黒目が真ん中（at）の所だけ替える。替わるコマの直前にまばたき（気持ちの黒目と同じ）
    lmap, look_in = [{}] * frames, []
    if looks:
        LK = look_spec(C)
        for t, kind in looks:
            sel, m = resolve(sc, who, "gaze", LK[kind].get("gaze", "at"))
            for f in range(F(t), frames):
                lmap[f] = m
            if t > 0:
                look_in.append(F(t))
        notes.append("見る所: " + "、".join(f"{t:.2f} 秒 {LOOK_JA.get(k, k)}" for t, k in looks))

    # 目: 元の目（cast.eyes のキー）→ まばたき → 気持ちの文字
    base = key_track(frames, fps, C.get("eyes"), EYES_OPEN, T)
    eyes = list(base)
    em = maps["eyes"]
    closed = lambda f: em[f].get(EYES_OPEN, EYES_OPEN) == em[f].get(EYES_CLOSED, EYES_CLOSED)

    def put_blink(f0: int) -> bool:
        if f0 < 0 or not all(f0 + k < frames and base[f0 + k] == EYES_OPEN for k in range(4)):
            return False
        for k, v in enumerate("hcch"):
            eyes[f0 + k] = v
        return True

    forced = []
    for f in range(1, frames):
        if em[f].get(EYES_OPEN, EYES_OPEN) == em[f - 1].get(EYES_OPEN, EYES_OPEN):
            continue
        # 目の組が替わった: 閉じたコマ（2・3 コマ目）で替わるよう、2 コマ前からまばたき
        if (switch[f] or "blink") == "blink" and not closed(f) and not closed(f - 1) and put_blink(f - 2):
            forced.append(f - 2)
    # 気持ちに入って黒目の向きが替わる: 目の組が替わるときと同じく、閉じたコマで替わるようにまばたき
    #   （顔の向きや目線が替わる直前に、一瞬まばたきを入れるのはアニメで多い入れ方）
    #   ほかのまばたき（目の組が替わる所）から 0.6 秒以内なら入れない。驚き → 悲しみ で、目の組の所と、0.3 秒おくれて
    #   黒目が下へ向く所とで 2 回続き、目が震えて見えたので、1 回にまとめる。そのときは目を開けたまま
    #   中割りを通って向きが替わる
    near = int(0.6 * fps)
    gz = None
    if "gaze" in maps and (any(maps["gaze"]) or looks):
        rest = _rest(sc, who, "gaze")
        cur = tr.get("gaze") or rest * frames
        gz = [maps["gaze"][f].get(v, v) if v == rest else v for f, v in enumerate(cur)]
        gz = [lmap[f].get(v, v) if v == rest else v for f, v in enumerate(gz)]
        for f in (sorted(gaze_in + look_in) if looks else gaze_in):   # look のない場面は前と同じ順
            if 2 <= f < frames and gz[f] != gz[f - 1] and not closed(f) and not closed(f - 1) \
                    and all(abs(f - 2 - g) > near for g in forced) and put_blink(f - 2):
                forced.append(f - 2)
    rnd = random.Random(int(hashlib.md5(who.encode()).hexdigest(), 16))
    t = rnd.uniform(1.0, 3.0)
    while C.get("blink", True) and t < frames / fps:
        f = int(t * fps)
        if blink_ok[f] and not closed(f) and all(abs(f - g) > near for g in forced):
            put_blink(f)
        t += rnd.uniform(2.5, 5.0)
    tr["eyes"] = "".join(em[f].get(v, v) for f, v in enumerate(eyes))

    # 口: 話しているあいだは口パクのまま。黙っているあいだだけ、気持ちの口
    talk = [False] * frames
    for L in lines:
        if L["who"] == who and not L.get("inner"):
            for f in range(max(0, int(L["start"] * fps) - lead - 1), min(frames, int(L["end"] * fps) + lead + 3)):
                talk[f] = True
    mm = maps["mouth"]
    src = tr["mouth"]
    mouth = [v if talk[f] else mm[f].get(v, v) for f, v in enumerate(src)]
    # 話し出す前・話し終えたあとのすき間が短い（0.3 秒より短い）ときは、気持ちの口にしない（ちらつき止め）
    f, short = 0, int(0.3 * fps)
    while f < frames:
        if mouth[f] == src[f]:
            f += 1
            continue
        g = f
        while g < frames and mouth[g] != src[g]:
            g += 1
        if g - f < short:
            mouth[f:g] = src[f:g]
        f = g
    tr["mouth"] = "".join(mouth)

    # ほかの部分（頬など）: その部分の既定の文字の所を替える。タイムシートに列がなければ作る
    for r in sorted(regions - {"eyes", "mouth"}):
        lk = r == "gaze" and bool(looks)
        if not any(maps[r]) and not lk:
            continue
        rest = _rest(sc, who, r)
        cur = tr.get(r) or rest * frames
        vals = [maps[r][f].get(v, v) if v == rest else v for f, v in enumerate(cur)]
        if lk:
            vals = [lmap[f].get(v, v) if v == rest else v for f, v in enumerate(vals)]
        tr[r] = "".join(vals)

    # 体: 姿勢（うつむき・しぼみ・かしげ）と呼吸（速さ・深さ）を気持ちごとに移し、その上に体の型（ため息など）を一度だけ足す。
    #   骨のキー tracks.<人>.bones の head（y・rot）・body（y）・breath（sy の呼吸のゆれ）に書く
    cfg = C.get("body", {})
    # ふだんの呼吸。hold: 演技のあいだの呼吸の大きさ（0 で止める。0.3 なら 3 割に）、during: 演技に数えるもの
    #   （beat: 体の型と動き、pose: 姿勢が移るあいだ、talk: 話しているあいだ）。
    #   止める・3 割を見比べて、止めるにした（既定 0）
    brc = {"amp": 0.005, "period": 3.6, "shape": "breath", "hold": 0.0, "during": ["beat", "pose", "talk"], **cfg.get("breath", {})}
    # 大きさのつまみ（cast.<人>.body.scale）: 数 1 つで全部、{"pose", "beat", "breath"} で姿勢・体の型・ふだんの呼吸を別々に。
    #   書かなければ 1.5（1 倍・2 倍・3 倍を見比べて 1.5 倍にした）
    k = cfg.get("scale", SCALE)
    K = {"pose": SCALE, "beat": SCALE, "breath": SCALE, **k} if isinstance(k, dict) else {"pose": k, "beat": k, "breath": k}
    ch = {c: [[0, 0.0]] for c in ("nod", "sink", "tilt", "yaw")} | {"speed": [[0, 1.0]], "depth": [[0, 1.0]]}
    # 顔の向き（cast.<人>.body.yaw = {"away": "left", "gaze": {"l": -30, "L": -15, "c": 0, "R": 15, "r": 30}}）。
    #   照れに頭の向きを足した。気持ちの body.yaw（度）だけ、away の側（画面の left / right）へ顔を向ける。
    #   enter.yaw 秒（なければ enter.body）から動かす。黒目が先・顔があと（目をそらしてから、0.1 秒ほどおくれて顔が同じ側へ）。
    #   gaze（横の黒目の文字ごとの角度。画面の右がプラス）を書くと、顔が向いたぶんだけ黒目を戻す（見ている所は動かない）:
    #   そらした黒目（l）は顔が着くにつれて少し戻り（L）、顔を向けたまま相手を見る（c）ときは、黒目が反対へ寄る（R）。
    #   書いていない人は、顔の向きを書き出さない（前と同じタイムシート）。
    #   撮影台で顔の絵をメッシュで回す形は試してやめた（鼻の高さや、横顔が見えだすあたりが
    #   不自然だった）。向いた顔は描いた絵（セル）で差し替える
    yc = cfg.get("yaw")
    beats, acting = [], []          # 体の型 [(始め, 型, 強さ)]、演技の区間 [(始め, 終わり, 種類)]
    kicks = []                      # 髪をはじく時 [(秒, {y, x, rot}, 強さ)]（型の hair。気持ちの体の型と動き）
    for i, (t, name, amt) in enumerate(keys):
        e = entry(moods, name)
        b = body_of(e, amt)
        t_b = 0.0 if t <= 0 else t + e["enter"]["body"]   # 場面の頭の気持ちは、はじめからその形
        moved = False
        for c in ("nod", "sink", "tilt"):
            prev = sample(ch[c], t_b)
            _move(ch[c], t_b, b["time"], b[c] * K["pose"], b["snap"])
            moved |= t_b > 0 and abs(b[c] * K["pose"] - prev) > 0.02
        if moved:
            acting.append((t_b, t_b + b["time"] + (0.3 if b["snap"] else 0), "pose"))
        if yc and not looks:   # 見る所を書いた人は、顔の向きを見る所だけで決める（下）
            t_y = 0.0 if t <= 0 else t + e["enter"].get("yaw", e["enter"]["body"])
            prev = sample(ch["yaw"], t_y)
            _move(ch["yaw"], t_y, b["time"], b["yaw"], b["snap"])
            if t_y > 0 and abs(b["yaw"] - prev) > 0.5:
                acting.append((t_y, t_y + b["time"] + (0.3 if b["snap"] else 0), "pose"))
        for c in ("speed", "depth"):                     # 呼吸は、ひと息ぶんほどかけて移す
            _move(ch[c], t_b, max(b["time"], 1.2), b[c], False)
        extra = f"呼吸 {brc['period'] / b['speed']:.1f} 秒・深さ {b['depth']:g} 倍"
        if t > 0 and e.get("beat"):
            t0, bd = t + e["enter"].get("beat", e["enter"]["body"]), beat_def(moods, e["beat"])
            beats.append((t0, bd, amt * K["beat"]))
            acting.append((t0, t0 + beat_len(bd), "beat"))
            kicks += [(t0 + dt, d, amt * K["beat"]) for dt, d in moods["_beats"][e["beat"]].get("hair", [])]
            extra += f"、体の型 {e['beat']}"
        notes[i] += f"。{extra}"
    if yc and looks:   # 見る所の顔の向き: 黒目から LOOK_DELAY 秒おくれて、LOOK_TIME 秒で向く
        LK = look_spec(C)
        for t, kind in looks:
            y = float(LK[kind].get("yaw", 0))
            t_y = 0.0 if t <= 0 else t + LOOK_DELAY
            prev = sample(ch["yaw"], t_y)
            _move(ch["yaw"], t_y, LOOK_TIME, y, False)
            if t_y > 0 and abs(y - prev) > 0.5:
                acting.append((t_y, t_y + LOOK_TIME, "pose"))
    for (t0, name, amt, _), (bd, _, _, hair) in zip(acts, shapes):   # 動き（acts）の体は、体の型と同じに足す
        if bd:
            beats.append((t0, bd, amt * K["beat"]))
            acting.append((t0, t0 + beat_len(bd), "beat"))
        kicks += [(t0 + dt, d, amt * K["beat"]) for dt, d in hair]
    for L in lines:
        if L["who"] == who and not L.get("inner"):
            acting.append((L["start"], L["end"], "talk"))

    def at(c: str, t: float) -> float:
        v = sample(ch[c], t) if c in ch else 0.0
        return v + sum(a * sample(bk[c], t - t0) for t0, bk, a in beats if c in bk)

    # 演技のあいだは、ふだんの呼吸を止める（hold）。近い演技はつなぎ（あいだに短い息を入れない）、前後はなめらかに
    RIN, ROUT, GAP = 0.25, 0.4, 1.5   # GAP: これより短いすき間は、息を入れずにつなぐ（短い息はぴくっと見えた）
    held = []
    for a, b, _ in sorted(x for x in acting if x[2] in brc["during"]):
        if held and a - held[-1][1] < GAP:
            held[-1][1] = max(held[-1][1], b)
        else:
            held.append([a, b])
    sm = lambda x: 0.0 if x <= 0 else 1.0 if x >= 1 else x * x * (3 - 2 * x)

    def hold_w(t: float) -> float:
        w = 0.0
        for a, b in held:
            if a - RIN <= t <= b + ROUT:
                w = max(w, sm((t - (a - RIN)) / RIN) if t < a else 1.0 if t <= b else 1 - sm((t - b) / ROUT))
        return w

    ts = [k / fps for k in range(frames + 1)]
    hb = [head_body(at("nod", t), at("sink", t), at("tilt", t), at("chest", t), brc["amp"], cfg, at("turn", t)) for t in ts]
    bones = {"head": {}, "body": {}}
    for (bone, p), tol in ((("head", "y"), 0.05), (("head", "rot"), 0.01), (("head", "x"), 0.05), (("body", "y"), 0.05)):
        vals = [h[(bone, p)] for h in hb]
        if p == "x" and max(abs(v) for v in vals) < 1e-9:
            continue   # 首を振らない場面では書かない（前と同じタイムシートになるように）
        bones[bone][p] = simplify(ts, vals, tol, 3)
    if yc:   # 顔の向き（度。画面の右へ向くとプラス）。tracks.<人>.bones.head.yaw に書く（撮影台はまだ読まない。顔の向きはセルで描いて差し替える予定）
        sgn = -1.0 if yc.get("away", "left") == "left" else 1.0
        yaw = [sgn * at("yaw", t) for t in ts]
        if max(abs(v) for v in yaw) > 1e-9:
            bones["head"]["yaw"] = simplify(ts, yaw, 0.05, 3)
            notes.append("顔の向き（度）: " + "、".join(f"{k[0]:.2f} 秒 {k[1]:+g}" for k in bones["head"]["yaw"]))
        ang = yc.get("gaze")
        if ang and tr.get("gaze"):
            def back(v: str, y: float) -> str:   # 顔が y 度向いたとき、同じ所を見る黒目の文字
                if v not in ang:
                    return v
                want = ang[v] - y
                return min(ang, key=lambda k: (abs(ang[k] - want), abs(ang[k])))
            g0 = tr["gaze"]
            tr["gaze"] = "".join(back(v, yaw[f]) for f, v in enumerate(g0))
            if tr["gaze"] != g0:
                notes.append(f"顔の向きで黒目を戻した: {sum(a != b for a, b in zip(g0, tr['gaze']))} コマ")
    # 呼吸（breath の骨の sy）: 描いた絵（sy 1）が吐ききった所で、吸うと 1 + 2·振れ まで伸びる。止めると絵の形に戻る。
    #   止めていた息（hold 0）は、演技が終わったら休んだ所から吸い直す（途中の息から始めない）
    form, hold = breath_form(brc["shape"]), float(brc["hold"])
    ph, w0, sy = 0.0, 0.0, []
    for t in ts:
        w = hold_w(t)
        if hold <= 1e-6 and w0 >= 0.999 and w < 0.999:
            ph = 0.0
        A = brc["amp"] * K["breath"] * at("depth", t) * (1 - (1 - hold) * w)
        sy.append(1 + 2 * A * form(ph))
        ph += sample(ch["speed"], t) / (brc["period"] * fps)
        w0 = w
    bones["breath"] = {"sy": simplify(ts, sy, 2e-5, 5)}
    if held:
        notes.append(f"呼吸を{'止める' if hold <= 1e-6 else f'{hold:g} 倍にする'}演技（{'・'.join(brc['during'])}）: "
                     + "、".join(f"{a:.2f}〜{b:.2f}" for a, b in held))
    # 髪をはじく時（bones.hair.kick）: y・x は unit の何倍（下・右がプラス）、rot は度。撮影台の spring の骨が sheet: "<人>.hair" で読む
    if kicks:
        u = float(cfg.get("unit", 300))
        f = -1.0 if cfg.get("facing", "right") == "left" else 1.0
        conv = {"y": lambda v: v * u, "x": lambda v: f * v * u, "rot": lambda v: (1.0 if cfg.get("facing") == "front" else f) * v}
        bones["hair"] = {"kick": [[round(t, 3), {p: round(conv[p](v) * a, 2) for p, v in d.items() if p in conv}]
                                  for t, d, a in sorted(kicks, key=lambda k: k[0]) if 0 <= t]}
        notes.append("髪をはじく: " + "、".join(f"{k[0]:.2f}（" + "・".join(f"{p} {v:+g}" for p, v in k[1].items()) + "）"
                                               for k in bones["hair"]["kick"]))
    tr["bones"] = bones
    return notes
