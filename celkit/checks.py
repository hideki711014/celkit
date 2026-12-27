"""動かすときに出す知らせ（お金はかからない。どれも止めない。画面に出すだけ）

1. 名前の書きまちがい（names）: scene.json と art.json に、celkit が読まない名前があれば知らせる。読まない名前は、何も起きないまま無視されるので、
   書いたつもりの動きや大きさが効いていないことに気づきにくい。どのコマンドも、始めに 1 回だけ見る（__main__.py）
2. 粗いコマ打ち（coarse）: 絵が続けて替わる所で、1 枚を見せる時間が長すぎる所。枚数が足りないまま尺をのばすと、こうなる
3. 回り込みで、同じ絵のままカメラが回りすぎる所（held_turns）。previz --bg の rooms で写した背景の前で、人の絵が足りないとき
4. 尺の目安（timing）: 描いた枚数で、何秒の動きになるか
"""
from __future__ import annotations

import difflib
import json
import math
import re
from pathlib import Path

from .util import strip_comments

HOLD = 0.5            # 秒。同じ絵がこれより長く続けば「止め」とみる（24 コマなら 12 コマ）
ROUGH = 4 / 24        # 秒。動く間の 1 枚の平均がこれより長ければ粗い（24 コマなら 4 コマ打ちより粗い）
TURN = 10.0           # 度。同じ絵を見せている間に、カメラが人のまわりをこれより回れば、床や壁と合わなくなる
TURN_OK = 5.0         # 度。1 枚で回ってよい目安


# ---------------------------------------------------------------- 1. 名前
def _w(s: str) -> frozenset:
    return frozenset(s.split())


# celkit が読む名前。新しい設定を足したら、ここにも足す（足し忘れると、正しい設定に知らせが出る）
KNOWN = {
    "scene": _w("""title size fps tail lines cast voices layers camera anim look lights lighting focusDepth fov frameFit cameraBounds backdrop times views
        subtitles telops sfx sound fx hud labels lang alpha after spread spreadGap lipsync ttsModel moods live"""),
    "layer": _w("""id label cel depth drawAt type blur overscan move scale scaleAt opacity loop poses pose parts rig yawPoses faceAt at size color colors
        cover frameLine glow tag set props propMirror casters train edges
        area count speed sway swayPeriod wind soft step seed mode from life rise spread grow drift swing rings amount
        emit balls r0 r1 lift jitter gap tau fade lw light vp h f side even start end keys text y height i who inner subtitle base cycleStep betweenStep bone walk
        dur hold meshes"""),
    "camera": _w("t x y zoom orbit tilt roll ease"),
    "anim": _w("layer layers prop keys wave bumps swing"),
    "art": _w("""frame view cels copies cutouts faces mouths poses sheets splits lights bgs film previz draw puppet parts"""),
    "poses": _w("name base cels parts faceBox faceAt noFace draw anchor files grade key rgb search whole rims puppet"),
    "draw": _w("who size pronoun lock crop say keys between ease moves movePrompt cycles model clean head color"),
    "draw.keys": _w("from say prompt face"),
    "draw.moves": _w("guide grid names say prompt align ends ref refs clean head marks copy"),
    "draw.cycles": _w("count perSheet sheets facing guide prompt from head swing step holds glue puppet details names ease size quality move foot_y head_top head_x height"),
    "draw.between": _w("from to n at names moves hint ease blink mid head lock"),
    "film": _w("size fps order cuts sound"),
    "film.cut": _w("frames bg bg_gain layers zoom zoom_at fx sfx"),
    "film.layer": _w("name file sheet width at arms arms_for book path angle solid"),
    "film.fx": _w("at white black lines center frames every nudge dx dy over by shake amp seed invert bg hide"),
    "lights": _w("base off normal wet size camera at foot split splitPower fill props residual neutral"),
    "previz": _w("""size fps set props show_set motion motion_loop character doll cuts beats floor grid keys inbetween sheet_every
        overscan draw bg finish edit light_yaw"""),
    "previz.cut": _w("name from to camera to_camera camera_until hold"),
    "previz.camera": _w("yaw dist height aim lens roll oval tb follow"),
    "previz.bg": _w("say style size rooms cuts set first layers layout_size margins nest fg paint pans"),
    "previz.draw": _w("""name who pronoun model trails prompt action notes trail_at camera_words size aspects clean_prompt"""),
    "previz.props": _w("bone length radius grip tilt grip_at palm color axis say"),
    "previz.edit": _w("film cuts try tried"),
    "previz.edit.cut": _w("sheet src finish motion fx sfx book others mix_key follow push layer_files"),
    "previz.edit.others": _w("name sheet src keys motion book"),
    "previz.edit.book": _w("image at arms arms_for"),
    "previz.edit.push": _w("at keys ease"),
    "previz.edit.sfx": _w("at file gain gain_db start dur fade_in fade_out env lowpass align level loop"),
    "previz.edit.try": _w("cut variants"),
    "previz.edit.variant": _w("sheet src fx sfx finish shake amp"),
    "previz.finish": _w("tint rim shadow"),
    "previz.finish.tint": _w("light shadow amount"),
    "previz.finish.rim": _w("color width line strength"),
    "previz.finish.shadow": _w("color soft painted"),
    "bgs": _w("say style margin layers"),
    "bgs.layer": _w("say rough ground aspect margin"),
}

# previz.edit の fx: 効果ごとに、{ } に並べて書く名前と、効果の値の { } の中に書く名前
EDIT_FX = {"shake": _w("at amp frames seed"), "lines": _w("at frames every center spread"), "nudge": _w("at dx dy who"), "invert": _w("at frames"),
           "sink": _w("at to low keep"), "lift": _w("raise"), "lanterns": _w(""),
           "ring": _w("at frames count gap color gain width style n size spread seed occluders flash_at flash_px")}
EDIT_FX_IN = {"ring": _w("center normal r"),
              "lanterns": _w("center hits radius speed rest_after from_start extra only skip marks color glow glow_px")}

# よくある思いちがい（場所 → 書いた名前 → 正しい名前）。つづりの近い名前は、difflib で探す
MEANT = {
    "layer": {"image": "cel", "src": "cel", "file": "cel", "picture": "cel", "z": "depth", "distance": "depth", "width": "scale", "offset": "move", "position": "move",
              "breathe": 'anim の wave（prop は "scale" か "y"）か rig', "breath": 'anim の wave（prop は "scale" か "y"）か rig', "mesh": "rig", "vx": "wind", "vy": "speed"},
    "camera": {"scale": "zoom", "time": "t", "at": "t", "yaw": "orbit", "pitch": "tilt"},
    "anim": {"target": "layer", "id": "layer", "property": "prop"},
    "draw.moves": {"cols": 'grid（[横, 縦]）', "rows": 'grid（[横, 縦]）', "columns": 'grid（[横, 縦]）', "anchor": "align", "poses": "say", "count": "say（1 枚に 1 つの文）"},
    "draw.between": {"count": "n", "moves_hint": "moves"},
    "film.cut": {"camera": "zoom・zoom_at", "duration": "frames", "length": "frames", "background": "bg", "sound": "sfx", "effects": "fx"},
    "film.layer": {"size": "width", "scale": "width", "pos": "at", "position": "at", "x": "at", "y": "at", "image": "file", "src": "file", "cel": "file",
                   "id": "name", "frames": "sheet", "poses": "sheet", "rotation": "angle", "rot": "angle", "move": "path", "keys": "path"},
    "film": {"scenes": "cuts", "frame": "size"},
    "previz.draw": {"max_aspect": "aspects（選べる縦横比を並べる）", "aspect": "aspects（選べる縦横比を並べる）", "ratio": "aspects（選べる縦横比を並べる）"},
    "previz.finish.tint": {"strength": "amount", "color": "light・shadow"},
    "previz.finish.rim": {"amount": "strength"},
    "previz.finish.shadow": {"blur": "soft"},
    "previz.props": {"name": "say", "what": "say", "prompt": "say", "hand": "bone", "size": "length・radius"},
    "previz.edit.cut": {"effects": "fx", "sound": "sfx", "frames": "sheet", "background": "book"},
    "previz.camera": {"distance": "dist", "fov": "lens", "target": "aim", "look": "aim", "focal": "lens"},
}


def _memo(k) -> bool:
    """人の覚え書きの名前。知らせない: note・memo の入った名前、_ や // で始まる名前、前の版の控え（sayV1）、使った道具（drawnWith）、
    ほかの言葉の名札（label_en）"""
    return bool(re.search(r"note|memo|comment|^(_|//|\$)|^label_", str(k), re.I) or re.search(r"V\d+$|With$", str(k)))


def memo_of(k, v) -> bool:
    """名前を自由に付ける所（カット・見比べの組と案・部屋・部品）の、名前 k と中身 v が、人の覚え書きか。
    { } で書いた物は、名前に note や V1 が入っていても（keynote・V1 など）設定とみて、note・memo・comment そのものと、_ や // で始まる名前だけを飛ばす"""
    if v is None or isinstance(v, dict):
        return bool(re.match(r"(_|//|\$)|(note|memo|comment)s?$", str(k), re.I))
    return _memo(k)


def odd(kind: str, d, where: str) -> list[str]:
    """d のうち、celkit が読まない名前 → 知らせの文"""
    if not isinstance(d, dict):
        return []
    out = []
    for k in d:
        if k in KNOWN[kind] or _memo(k):
            continue
        near = MEANT.get(kind, {}).get(k) or next(iter(difflib.get_close_matches(k, sorted(KNOWN[kind]), 1, 0.7)), "")
        out.append(f"{where} の「{k}」" + (f"（{near} のことですか？）" if near else ""))
    return out


def _maps(v):
    """[{...}, ...] のうち、{ } の形のもの（番号つき。形のまちがいは、それぞれのコマンドが知らせる）"""
    return [(n, x) for n, x in enumerate(v, 1) if isinstance(x, dict)] if isinstance(v, list) else []


def _named(v):
    return [(n, x) for n, x in v.items() if isinstance(x, dict)] if isinstance(v, dict) else []


def edit_fx(ls, where: str) -> list[str]:
    """previz.edit の fx の並びのうち、読まない名前・書く所のちがう名前 → 知らせの文"""
    out = []
    for n, e in _maps(ls):
        at, kinds = f"{where} の fx の {n} つ目", [k for k in EDIT_FX if k in e]
        if not kinds:
            out.append(f"{at}（{'・'.join(map(str, e)) or '空'}）に、効果の名前（{'・'.join(EDIT_FX)}）がありません")
            continue
        k = kinds[0]
        v, inside = e[k], EDIT_FX_IN.get(k, frozenset())
        for names, own, other, move in ((e, EDIT_FX[k] | {k}, inside, f"{k} の {{ }} の中に書きます"),
                                        (v if inside and isinstance(v, dict) else {}, inside, EDIT_FX[k], f"{k} の {{ }} の外（{k} と同じ並び）に書きます")):
            for a in names:
                if a in own or _memo(a):
                    continue
                near = next(iter(difflib.get_close_matches(str(a), sorted(own), 1, 0.7)), "")
                tip = (move if a in other else "1 つの { } に、効果は 1 つ。別の { } に分けます" if names is e and a in EDIT_FX
                       else f"{near} のことですか？" if near else "")
                out.append(f"{at}（{k}）の「{a}」" + (f"（{tip}）" if tip else ""))
    return out


def edit_names(E) -> list[str]:
    """previz.edit（露出の表と撮影の効果）のうち、読まない名前"""
    out = odd("previz.edit", E, "previz の edit")
    if not isinstance(E, dict):
        return out
    specs = [("previz.edit.cut", f"previz の edit.cuts の {n}", C) for n, C in _named(E.get("cuts"))]
    for g, G in _named(E.get("try")):
        out += odd("previz.edit.try", G, f"previz の edit.try の {g}")
        specs += [("previz.edit.variant", f"previz の edit.try の {g} の {n}", V) for n, V in _named(G.get("variants"))]
    for kind, who, C in specs:
        out += odd(kind, C, who) + edit_fx(C.get("fx"), who)
        out += odd("previz.edit.push", C.get("push"), f"{who} の push") + odd("previz.edit.book", C.get("book"), f"{who} の book")
        for m, S in _maps(C.get("sfx")):
            out += odd("previz.edit.sfx", S, f"{who} の sfx の {m} つ目")
        for m, O in _maps(C.get("others")):
            out += odd("previz.edit.others", O, f"{who} の others の {O.get('name') or m}")
            out += odd("previz.edit.book", O.get("book"), f"{who} の others の {O.get('name') or m} の book")
    return out


def scene_names(D) -> list[str]:
    if not isinstance(D, dict):
        return []
    out = odd("scene", D, "scene.json")
    for at, V in [("", D), *((f"views の {n} の ", V) for n, V in _named(D.get("views")))]:
        if at:
            out += odd("scene", V, at.rstrip("の ").strip())
        for n, L in _maps(V.get("layers")):
            out += odd("layer", L, f"{at}層 {L.get('id') or n}")
        for n, C in _maps(V.get("camera")):
            out += odd("camera", C, f"{at}camera の {n} つ目")
        for n, A in _maps(V.get("anim")):
            out += odd("anim", A, f"{at}anim の {n} つ目")
    return out


def art_names(D) -> list[str]:
    if not isinstance(D, dict):
        return []
    out = odd("art", D, "art.json")
    for n, P in _maps(D.get("poses")):
        who = f"poses の {P.get('name') or n}"
        out += odd("poses", P, who)
        R = P.get("draw") if isinstance(P.get("draw"), dict) else {}
        out += odd("draw", R, f"{who} の draw")
        for k in ("keys", "moves", "cycles"):
            for m, S in _named(R.get(k)):
                out += odd(f"draw.{k}", S, f"{who} の draw.{k} の {m}")
        for m, S in _maps(R.get("between")):
            out += odd("draw.between", S, f"{who} の draw.between の {m} つ目")
    F = D.get("film")
    out += odd("film", F, "film")
    for n, C in _named((F or {}).get("cuts") if isinstance(F, dict) else None):
        out += odd("film.cut", C, f"film の {n}")
        for m, L in _maps(C.get("layers")):
            out += odd("film.layer", L, f"film の {n} の層 {L.get('name') or m}")
        for m, E in _maps(C.get("fx")):
            out += odd("film.fx", E, f"film の {n} の fx の {m} つ目")
    for n, L in _named(D.get("lights")):
        out += odd("lights", L, f"lights の {n}")
    Z = D.get("previz")
    out += odd("previz", Z, "previz")
    if isinstance(Z, dict):
        for n, C in _maps(Z.get("cuts")):
            who = f"previz の cuts の {C.get('name') or n}"
            out += odd("previz.cut", C, who)
            for k in ("camera", "to_camera"):
                out += odd("previz.camera", C.get(k), f"{who} の {k}")
        out += odd("previz.bg", Z.get("bg"), "previz の bg")
        out += odd("previz.draw", Z.get("draw"), "previz の draw")
        for n, P in _maps(Z.get("props")):
            out += odd("previz.props", P, f"previz の props の {n} つ目")
        out += edit_names(Z.get("edit"))
        E = Z.get("edit") if isinstance(Z.get("edit"), dict) else {}
        looks = [("previz", Z), *((f"previz の edit.cuts の {n}", C) for n, C in _named(E.get("cuts")))]
        looks += [(f"previz の edit.try の {g} の {n}", V) for g, G in _named(E.get("try")) for n, V in _named(G.get("variants"))]
        for who, D_ in looks:
            out += odd("previz.finish", D_.get("finish"), f"{who} の finish")
            for n, F in _named(D_.get("finish")):
                if f"previz.finish.{n}" in KNOWN:
                    out += odd(f"previz.finish.{n}", F, f"{who} の finish の {n}")
    B = D.get("bgs")
    out += odd("bgs", B, "bgs")
    for n, S in _named((B or {}).get("layers") if isinstance(B, dict) else None):
        out += odd("bgs.layer", S, f"bgs.layers の {n}")
    return out


def tell_names(scene: Path) -> list[str]:
    """場面のフォルダの scene.json と art/art.json を見て、読まない名前を知らせる。読めないファイルは、それぞれのコマンドが知らせる"""
    out = []
    for f, look in ((Path(scene) / "scene.json", scene_names), (Path(scene) / "art" / "art.json", art_names)):
        try:
            out += look(json.loads(strip_comments(f.read_text(encoding="utf-8-sig"))))
        except (OSError, ValueError):
            pass
    if out:
        print(f"  ⚠ celkit が読まない名前が {len(out)} つあります。書きまちがいなら、効いていません:\n" + "\n".join(f"      {m}" for m in out[:12])
              + (f"\n      ほか {len(out) - 12} つ" if len(out) > 12 else "") + "\n    自分用の覚え書きなら、名前に note を入れるか、_ で始めると、知らせません")
    return out


# ---------------------------------------------------------------- 2. コマ打ち
def runs(frames: list, skip=()) -> list[tuple]:
    """コマごとの絵の並び → [(絵, 始まりのコマ, コマ数)]。skip の絵（白コマ・黒コマ・出さない）は None にする"""
    out: list = []
    for i, x in enumerate(frames):
        x = None if x in skip else x
        if out and out[-1][0] == x:
            out[-1][2] += 1
        else:
            out.append([x, i, 1])
    return [tuple(r) for r in out]


def coarse(frames: list, fps: float, skip=()) -> list[dict]:
    """絵が 3 枚以上続けて替わる所のうち、1 枚の平均が ROUGH より長い所。長い止め（HOLD 以上）と、白コマ・黒コマで区切る"""
    out, cur = [], []
    for r in [*runs(frames, skip), (None, len(frames), 0)]:
        if r[0] is not None and r[2] < HOLD * fps:
            cur.append(r)
            continue
        n = sum(k for *_, k in cur)
        if len(cur) >= 3 and n / len(cur) > ROUGH * fps + 1e-6:
            out.append({"from": cur[0][1], "to": cur[0][1] + n, "pics": len(cur), "each": n / len(cur)})
        cur = []
    return out


def tell_coarse(where: str, frames: list, fps: float, skip=()) -> list[dict]:
    bad = coarse(frames, fps, skip)
    for b in bad:
        two = max(1, round(fps / 12))                      # 1 枚に 1 コマは要る（1 秒のコマ数が少ない動画）
        three = max(two, round(fps / 8))
        print(f"  ⚠ {where}: {b['from']}〜{b['to'] - 1} コマ目は、絵 {b['pics']} 枚で平均 {b['each']:.1f} コマ打ち（1 秒に {fps / b['each']:.1f} 枚）です。動きがぎくしゃくして見えます。\n"
              f"    この枚数なら {b['pics'] * two}" + (f"〜{b['pics'] * three} コマ（1 秒 8〜12 枚）" if three > two else " コマ（1 コマに 1 枚）") + "が目安です。尺を短くするか、間の絵（中割り）を足してください。"
              f"止めて見せる絵なら、{math.ceil(HOLD * fps)} コマ以上にするか、このままでかまいません")
    return bad


# ---------------------------------------------------------------- 3. 回り込み
def cam_turn(cut: dict, n: int, fps: int) -> list[float] | None:
    """previz のカットのカメラが、見ている所のまわりを、はじめから何度回ったか（コマごと）。数えられないカメラなら None"""
    from .previz import cam_u
    from .previz_finish import cam_pose
    a, b = cut.get("camera") or {}, cut.get("to_camera")
    if a.get("follow") or not b:
        return None
    mid = [(p + q) / 2 for p, q in zip(a.get("aim", [0, 0, 1]), b.get("aim", a.get("aim", [0, 0, 1])))]     # 見る所が動くカメラは、その真ん中のまわり
    out, last = [], None
    for i in range(n):
        p = cam_pose(a, b, cam_u(cut, i, fps))[0]
        d = math.degrees(math.atan2(p[0] - mid[0], mid[1] - p[1]))
        last = d if last is None else last + (d - last + 180) % 360 - 180
        out.append(last)
    return [v - out[0] for v in out]


def held_turns(frames: list, turn: list[float], skip=()) -> list[dict]:
    """同じ絵を見せている間に、カメラが何度回るか"""
    return [{"pic": x, "from": a, "frames": k, "deg": abs(turn[min(a + k, len(turn)) - 1] - turn[a])}
            for x, a, k in runs(frames, skip) if x is not None and a < len(turn)]


def tell_turns(where: str, frames: list, turn: list[float], skip=()) -> dict | None:
    rows = held_turns(frames, turn, skip)
    top = max(rows, key=lambda r: r["deg"], default=None)
    if not top or top["deg"] <= TURN:
        return None
    whole = sum(r["deg"] for r in rows) + sum(abs(turn[r["from"]] - turn[r["from"] - 1]) for r in rows if r["from"])
    print(f"  ⚠ {where}: 同じ絵（{top['pic']}、{top['frames']} コマ）を見せている間に、カメラが {top['deg']:.0f} 度回ります"
          + (f"（{TURN:.0f} 度をこえる絵が {n} 枚）" if (n := sum(r["deg"] > TURN for r in rows)) > 1 else "") + "。人が床や壁と合わず、急に向きが変わって見えます。\n"
          f"    1 枚で {TURN_OK:.0f} 度くらいまでが目安です。このカメラ（{whole:.0f} 度）なら {math.ceil(whole / TURN_OK)} 枚ほど要ります。描き方は docs/making.ja.md「回り込む人の絵を描かせる」。"
          "枚数を減らすなら、カメラの回る角度を小さくしてください")
    return top


# ---------------------------------------------------------------- 4. 尺の目安
def timing(n: int, fps: int = 24) -> str:
    """描いた枚数 → 何秒の動きになるか"""
    sec = lambda k: f"{n * k / fps:.1f}"
    return f"{n} 枚の動きの尺の目安: 2 コマ打ちで {sec(2)} 秒、3 コマ打ちで {sec(3)} 秒。これより長く見せるなら、間の絵を足す"
