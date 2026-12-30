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
import unicodedata
from pathlib import Path
from typing import Callable, NamedTuple

from .util import is_num, strip_comments

HOLD = 0.5            # 秒。同じ絵がこれより長く続けば「止め」とみる（24 コマなら 12 コマ）
ROUGH = 4 / 24        # 秒。動く間の 1 枚の平均がこれ以上なら粗い（24 コマなら 4 コマ打ちから）
SLOW = 6 / 24         # 秒。動きのはじめと終わりで、ゆっくり見せる絵の長さ（溜めと、収まり）
RUSH = 2.5 / 24       # 秒。走り・跳びは、1 枚の平均がこれより長ければ知らせる（24 コマなら 3 コマ打ち）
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
    "film": _w("size fps order cuts sound loudness light bloom"),
    "film.cut": _w("frames bg bg_gain layers zoom zoom_at fx sfx light bloom"),
    "film.layer": _w("name file sheet width at arms arms_for book path angle alpha blend pivot solid on tip follow limb bend loop blur mix_key"),
    "film.layer.blur": _w("r shine area"),
    "film.bg": _w("file width at blur"),
    "light": _w("at color strength size rays sway"),
    "bloom": _w("amount size start"),
    "film.layer.loop": _w("every times delay carry"),
    "film.fx": _w("at white black lines center frames every nudge dx dy over by shake amp seed invert bg hide"),
    "lights": _w("base off normal wet size camera at foot split splitPower fill props residual neutral"),
    "previz": _w("""size fps set props show_set motion motion_loop character doll steps cuts beats floor grid keys inbetween sheet_every
        overscan draw bg finish edit light_yaw"""),
    "previz.cut": _w("name from to camera to_camera camera_until hold"),
    "previz.camera": _w("yaw dist height aim lens roll oval tb follow"),
    "previz.bg": _w("say style size rooms cuts set first layers layout_size margins nest fg paint pans"),
    "previz.draw": _w("""name who pronoun model trails prompt action notes trail_at camera_words size aspects clean_prompt"""),
    "previz.props": _w("bone length radius grip tilt grip_at palm color axis say"),
    "previz.edit": _w("film cuts try tried loudness light bloom"),
    "previz.edit.cut": _w("sheet src finish motion fx sfx book others mix_key follow push layer_files light bloom"),
    "previz.edit.others": _w("name sheet src keys motion book"),
    "previz.edit.book": _w("image at arms arms_for"),
    "previz.edit.push": _w("at keys ease"),
    "previz.edit.sfx": _w("at file gain gain_db start dur fade_in fade_out env lowpass align level loop"),
    "previz.edit.try": _w("cut variants"),
    "previz.edit.variant": _w("sheet src fx sfx finish shake amp light bloom"),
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
    "film.cut": {"camera": "zoom・zoom_at", "duration": "frames", "length": "frames", "background": "bg", "sound": "sfx", "effects": "fx", "glow": "bloom", "diffusion": "bloom", "flare": "light", "rays": "light", "blur": "層（か、{ } で書いた bg）の blur"},
    "film.layer": {"size": "width", "scale": "width", "pos": "at", "position": "at", "x": "at", "y": "at", "image": "file", "src": "file", "cel": "file",
                   "id": "name", "frames": "sheet", "poses": "sheet", "rotation": "angle", "rot": "angle", "move": "path", "keys": "path", "ease": '動き方は、path・angle・alpha のキーの終わりに書く（[12, 0.5, 0.2, "out"]）', "easing": '動き方は、path・angle・alpha のキーの終わりに書く（[12, 0.5, 0.2, "out"]）', "key": "mix_key", "color": "mix_key（半分すけた絵の、もとの色）",
                   "anchor": "pivot", "origin": "pivot", "center": "pivot（回す支点）か at（置く所）", "axis": "pivot",
                   "parent": "on", "attach": "on", "attach_to": "on", "bone": "on", "joint": "tip", "end": "tip", "ik": "limb", "chain": "limb", "knee": "bend", "elbow": "bend",
                   "defocus": "blur", "bokeh": "blur", "focus": "blur",
                   "opacity": "alpha", "fade": "alpha", "fade_in": "alpha", "fade_out": "alpha", "transparency": "alpha（濃さ。0 で見えない、1 でそのまま）",
                   "blend_mode": "blend", "mode": "blend", "composite": "blend", "additive": 'blend（"add"）', "glow": 'blend（"add" で光を足す）', "light": 'blend（"add" で光を足す）',
                   "repeat": "loop", "cycle": "loop", "period": "loop", "every": 'loop（"loop": 16）', "delay": 'loop の delay（"loop": {"every": 16, "delay": 8}）'},
    "film.layer.loop": {"period": "every", "cycle": "every", "length": "every", "frames": "every", "count": "times", "repeat": "times", "n": "times",
                        "offset": "delay（遅らせるコマ）か carry（進んだ分を足す）", "shift": "delay", "phase": "delay", "start": "delay", "add": "carry", "accumulate": "carry"},
    "film": {"scenes": "cuts", "frame": "size", "volume": "loudness（全体の音の大きさ）", "lufs": "loudness", "gain_db": "loudness（全体の音の大きさ）"},
    "film.layer.blur": {"radius": "r", "size": "r", "px": "r", "strength": "r", "amount": "r", "gain": "shine", "bokeh": "shine", "sparkle": "shine", "box": "area", "region": "area"},
    "light": {"from": "at", "pos": "at", "position": "at", "dir": "at（光の元の場所）", "amount": "strength", "gain": "strength", "radius": "size", "beams": "rays"},
    "bloom": {"strength": "amount", "gain": "amount", "radius": "size", "blur": "size", "threshold": "start"},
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


# ---------------------------------------------------------------- 値の書き方（previz.edit のカットと fx、film）
class Val(NamedTuple):
    """設定 1 つの値の決まり。ok: 値 → 合っているか、how: 「〜書いてください」につながる書き方、blank: 空（null・[]・""）なら書いていないのと同じとみる"""
    ok: Callable
    how: str
    blank: bool = False


def _num(lo=None, above=None, whole=False) -> Val:
    how = f"{above} より大きい数で" if above is not None else f"{lo} 以上の{'整数' if whole else '数'}で" if lo is not None else "数で"
    return Val(lambda v: is_num(v) and (lo is None or v >= lo) and (above is None or v > above) and (not whole or v == int(v)), how)


def _nums(v, n=None) -> bool:
    return isinstance(v, list) and (n is None or len(v) == n) and all(map(is_num, v))


def _word(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _when(v) -> bool:
    return is_num(v) or _word(v)


def _mark(v) -> bool:
    """lanterns の marks の 1 つ: [cx, cy, rx, ry] か、{"keys": [[コマ, cx, cy, rx, ry], ...], "p": 4}"""
    if isinstance(v, dict):
        ks = v.get("keys")
        return isinstance(ks, list) and bool(ks) and all(_nums(k) and len(k) >= 5 and min(k[3:5]) > 0 for k in ks) and is_num(v.get("p", 2)) and v.get("p", 2) > 0
    return _nums(v) and len(v) >= 4 and min(v[2:4]) > 0


_AT = Val(_when, 'コマ番号か、絵の名前（"k05"・"k05+2"）で')
_COLOR = Val(lambda v: isinstance(v, str) and bool(re.fullmatch("#?[0-9a-fA-F]{6}", v)), '"#ffe4c8" のように、# と 6 桁で')
_NAMES = Val(lambda v: isinstance(v, list) and all(map(_word, v)), '["名前", "名前"] のように、名前を [ ] に並べて')
_WHO = Val(lambda v: _word(v) or _NAMES.ok(v), '"名前" か ["名前", "名前"] の形で')
_STEPS = Val(_nums, "[0, 3, 5, 6] のように、1 コマごとの数（px）を [ ] に並べて", True)
_PATH = Val(_word, "絵の場所（art/ からの場所）を文字で")
_SHEET = Val(_word, '"k01 6, k02 6" のように、「絵の名前 コマ数」を , でつないで')
_WHOLE = Val(lambda v: is_num(v) and v >= 1 and v == int(v), "24 のような 1 以上の整数で（29.97 のような小数の fps では書き出せません）")
_SIZE = Val(lambda v: isinstance(v, list) and len(v) == 2 and all(type(x) is int and x >= 2 and x % 2 == 0 for x in v),
            "[1920, 1080] のように、画面の幅と高さ（px）を偶数 2 つで（mp4 は、奇数の大きさでは書き出せません）")
_XY = Val(lambda v: _nums(v, 2), "[0.5, 0.5] のように、画面の横と縦（0〜1）の数を 2 つ並べて")


def _numbered(v) -> bool:
    """絵の場所。1 コマずつ替わる絵の { } は、コマの番号 {i}・{i:04d} だけ"""
    try:
        return _word(v) and ("{" not in v or _word(v.format(i=0)))
    except Exception:
        return False


def same_name(ls, key: str = "name") -> str | None:
    """[{"name": ...}, ...] の中で、2 つ以上に付いている名前（なければ None）"""
    ns = [x.get(key) for x in ls or [] if isinstance(x, dict) and isinstance(x.get(key), str)]
    return next((n for n in ns if ns.count(n) > 1), None)


_NOT_FILE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def file_names(names, where: str, what: str = "カットの名前") -> None:
    """書き出すファイルやフォルダの名前になる名前（カットなど）の点検。空・ファイル名に使えない字・同じファイルになる 2 つの名前は、書き出す前に止める"""
    seen = {}
    for k, n in enumerate(names, 1):
        if not _word(n):
            raise SystemExit(f"{where} の {k} つ目に、{what} を文字で書いてください（空白だけの名前は使えません）" + _now(n))
        if (bad := _NOT_FILE.search(n)) or n != n.strip() or n.endswith("."):
            raise SystemExit(f"{where} の{what}「{n}」は、書き出すファイルの名前に使えません。" + (f"{bad[0]} を外してください" if bad else "はじめと終わりの空白と、終わりの . を外してください"))
        was = seen.setdefault(unicodedata.normalize("NFC", n).casefold(), (k, n))
        if was[0] != k:
            raise SystemExit(f"{where} に、同じ名前の {n} が 2 つあります。写した絵や動画の名前になるので、別の名前にしてください" if was[1] == n else
                             f"{where} の{what} {was[1]} と {n} は、大文字と小文字だけの違いなので、Windows と Mac では同じファイルになり、片方が消えます。別の名前にしてください")


def _each(ok, how: str, blank: bool = True) -> Val:
    """{名前: 値} の形の設定。覚え書きの名前は見ない"""
    return Val(lambda v: isinstance(v, dict) and all(ok(x) for k, x in v.items() if not _memo(k)), how, blank)


def _maps_of(how: str) -> Val:
    return Val(lambda v: isinstance(v, list) and all(isinstance(x, dict) for x in v), how, True)


def _push(v) -> bool:
    return isinstance(v, dict) and _nums(v.get("at"), 2) and isinstance(v.get("keys"), list) and bool(v["keys"]) and all(_nums(r, 2) for r in v["keys"]) and is_num(v.get("ease", 1))


BOOK_VALUES = {"image": _PATH, "at": _AT, "arms": _PATH._replace(blank=True), "arms_for": _NAMES._replace(blank=True)}
EDIT_CUT_VALUES = {
    "sheet": _SHEET._replace(blank=True), "motion": _PATH._replace(blank=True), "layer_files": _each(_word, '{"層の名前": "絵のファイル"} の形で'),
    "src": _each(_when, '{"obake": 12} のように、絵の名前ごとに、描いたコマ（番号か絵の名前）を'), "mix_key": _each(lambda x: _COLOR.ok(x), '{"obake": "#e1c38c"} のように、絵の名前ごとに、物の色を'),
    "book": Val(lambda v: isinstance(v, dict), '{"image": "src/draw/c3_desk.png", "at": 0} の形で', True),
    "others": _maps_of('[{"name": "adult", "sheet": "k01 6", "src": {"k01": 0}, "keys": "...", "motion": "..."}] のように、{ } を [ ] に並べて'),
    "push": Val(_push, '{"at": [960, 340], "keys": [[80, 0], [107, 6.0]], "ease": 1.5} の形で', True),
}
OTHER_VALUES = {"name": Val(_word, "人の名前（絵のファイル名の頭）で"), "sheet": _SHEET, "keys": _PATH, "motion": _PATH, "book": EDIT_CUT_VALUES["book"],
                "src": _each(is_num, '{"k01": 84} のように、絵の名前ごとに、描いたコマの番号を', False)}
_SEC = Val(is_num, "動きの何秒目かを、0.5 のような数で")
_CAM = Val(lambda v: isinstance(v, dict), '{"yaw": 0, "dist": 5.5, "height": 1.0, "aim": [0, 0, 0.9], "lens": 35} のように、{ } で')
CAMERA_VALUES = {
    "yaw": _num(), "dist": _num(above=0), "height": _num(), "lens": _num(above=0), "roll": _num(),
    "aim": Val(lambda v: _nums(v, 3), "[0, 0, 0.9] のように、見る所（m）の数を 3 つ並べて"),
    "oval": Val(lambda v: _nums(v, 2) and min(v) > 0, "[1.2, 0.8] のように、横と奥行きの倍率（0 より大きい数）を 2 つ並べて"),
    "follow": Val(lambda v: isinstance(v, bool), "true か false で"),
    "tb": Val(lambda v: isinstance(v, dict) and _nums(v.get("from"), 3) and v["from"][2] > 0, '{"from": [0, 0, 0.5]} のように、はじめの枠のまん中（横・縦）と横幅を', True)}
PREVIZ_CUT_VALUES = {"from": _SEC, "to": _SEC, "camera": _CAM, "to_camera": _CAM._replace(blank=True), "camera_until": _SEC, "hold": _num(0)}


def previz_cut(c: dict) -> None:
    """previz.cuts の 1 カットの、秒とカメラの書きまちがい（Blender を動かす前に止める）"""
    who = f"previz のカット {c['name']}"
    values(c, PREVIZ_CUT_VALUES, who, need=("from", "to", "camera"))
    for k in ("camera", "to_camera"):
        values(c.get(k) or {}, CAMERA_VALUES, f"{who} の {k}")
    if c["camera"].get("tb") and c.get("to_camera"):
        raise SystemExit(f"{who} の camera の tb は、to_camera と一緒に使えません（tb はカメラを動かさず、枠だけを広げる）")
    if c["to"] <= c["from"]:
        raise SystemExit(f"{who}: to（{c['to']} 秒）を、from（{c['from']} 秒）より後にしてください")


SHOW_VALUES = {"size": _SIZE, "fps": _WHOLE}        # film と previz の、画面の大きさと 1 秒のコマ数
LOUDNESS = Val(lambda v: is_num(v) and -40 <= v <= -5, "-14 のような、-40〜-5 の数で（全体の音の大きさ、LUFS。0 に近いほど大きい）")
_ROLL = '（1 コマずつ替わる絵は、番号の所だけを "src/bg/{i:04d}.png" のように {i:04d} にして）'
FILM_CUT_VALUES = {"frames": _num(0, whole=True)._replace(blank=True), "zoom_at": _XY, "layers": _maps_of('[{"name": "ko", "file": "src/ko_{}.png", "sheet": "a 6"}] のように、{ } を [ ] に並べて'),
                   "bg": Val(lambda v: _numbered(v) or isinstance(v, dict) and _numbered(v.get("file")) and _num(above=0).ok(v.get("width", 1)) and _nums(v.get("at", [0, 0]), 2),
                             '"src/bg.png" か {"file": "src/bg.png", "width": 1.1} の形で' + _ROLL, True)}
# 撮影の仕上げ（celkit/optics.py）
_PART = lambda hi=1: Val(lambda v: is_num(v) and 0 <= v <= hi, f"0〜{hi} の数で")
LIGHT_VALUES = {"at": Val(lambda v: _nums(v, 2) and all(-5 <= x <= 6 for x in v), "[1.05, -0.2] のように、光の元の場所を、画面の横と縦（0〜1。画面の外でもよい）の数 2 つで（px ではありません）"),
                "color": _COLOR, "strength": _PART(), "size": _num(above=0), "rays": _PART(), "sway": _num(0)}
BLOOM_VALUES = {"amount": _PART(), "size": _num(above=0), "start": Val(lambda v: is_num(v) and 0 <= v < 1, "0 以上 1 未満の数で（どの明るさから光を広げるか）")}


def _blur(v) -> bool:
    px = lambda x: is_num(x) and 0 <= x <= 200
    if not isinstance(v, dict):
        return px(v)
    a = v.get("area") or [0, 0, 1, 1]
    return px(v.get("r")) and is_num(v.get("shine") or 0) and (v.get("shine") or 0) >= 0 and _nums(a, 4) and 0 <= a[0] < a[2] <= 1 and 0 <= a[1] < a[3] <= 1


BLUR = Val(_blur, '6 のような数（レンズの丸の半径。1920 幅の画面の px、200 まで）か、{"r": 18, "shine": 14, "area": [0, 0.6, 1, 1]} の形で'
                  '（shine: きらめきを何倍に光らせるか、area: きらめきを探す所。絵の [左, 上, 右, 下] 0〜1）', True)


def _loop(v) -> bool:
    whole = lambda x, lo: is_num(x) and x >= lo and x == int(x)
    if not isinstance(v, dict):
        return whole(v, 1)
    return whole(v.get("every"), 1) and (v.get("times") is None or whole(v["times"], 1)) and whole(v.get("delay") or 0, 0) and isinstance(v.get("carry") or False, bool)


_IN_PICTURE = Val(lambda v: _nums(v, 2) and all(-3 <= x <= 4 for x in v),
                  "[0.9, 0.5] のように、絵の横と縦（0〜1。左上が 0, 0）の数を 2 つ並べて（px ではありません。px なら、絵の幅と高さで割って）", True)
FILM_LAYER_VALUES = {"file": _PATH, "book": Val(_numbered, _PATH.how + _ROLL), "sheet": _SHEET._replace(blank=True), "width": _num(above=0), "at": _XY,
                     "angle": Val(lambda v: is_num(v) or isinstance(v, list) and len(v) > 0 and all(isinstance(r, list) and _nums(r[:2], 2) and (len(r) == 2 or len(r) == 3 and isinstance(r[2], str)) for r in v),
                                  "15 のような数（度。右回りが正）か、[[0, -30], [8, 25]] のように、[コマ, 度] を並べて"),
                     "alpha": Val(lambda v: is_num(v) and 0 <= v <= 1 or isinstance(v, list) and len(v) > 0 and all(
                         isinstance(r, list) and _nums(r[:2], 2) and 0 <= r[1] <= 1 and (len(r) == 2 or len(r) == 3 and isinstance(r[2], str)) for r in v),
                                  "0.5 のような 0〜1 の数（濃さ。0 で見えない、1 でそのまま）か、[[0, 0], [12, 1]] のように、[コマ, 濃さ] を並べて"),
                     "blend": Val(lambda v: v in ("add", "screen", "normal"), '"add"（光を足す）か "screen"（光を足す。白くとびにくい）で', True),
                     "mix_key": Val(lambda v: _COLOR.ok(v) or isinstance(v, dict) and all(_COLOR.ok(x) for k, x in v.items() if not _memo(k)),
                                    '"#e1c38c" のような、物のもとの色か、{"obake": "#e1c38c"} のように、絵の名前ごとの色で', True),
                     "on": Val(_word, "つなぐ相手（親）の層の名前で", True), "tip": _IN_PICTURE,
                     "follow": Val(lambda v: is_num(v) and 0 <= v <= 1, "0〜1 の数で（1 は親と同じだけ回る、0 は親が回っても傾かない）"),
                     "limb": Val(lambda v: _NAMES.ok(v) and len(v) == 2 and v[0] != v[1], '["momo", "sune"] のように、曲げる 2 つの層の名前を、付け根の側から順に並べて', True),
                     "bend": Val(lambda v: v in ("left", "right"), '"right" か "left" で（足や手が付け根の真下にあるとき、ひざやひじが画面のどちらへ出るか）', True),
                     "pivot": _IN_PICTURE,
                     "loop": Val(_loop, '16 のような 1 周のコマ数（1 以上の整数）か、{"every": 16, "times": 3, "delay": 8, "carry": true} の形で'
                                        '（every: 1 周のコマ数、times: くり返す回数、delay: 遅らせるコマ数、carry: 進んだ分を 1 周ごとに足す）'),
                     "arms": _PATH._replace(blank=True), "arms_for": _NAMES._replace(blank=True), "blur": BLUR}

# 効果 → 設定 → 値の決まり。新しい設定を足したら、上の EDIT_FX と、ここにも足す（lines の絵と every は effects.lines_of が見る）
FX_VALUES = {
    "shake": {"at": _AT, "shake": Val(lambda v: v in ("v", "vh", "hand"), '"v"（縦）・"vh"（縦と横）・"hand"（手ブレ）のどれかで'),
              "amp": _num(), "frames": _num(0), "seed": _num(0, whole=True)},
    "lines": {"at": _AT, "frames": _num(), "spread": _num(above=0),
              "center": _XY},
    "nudge": {"at": _AT, "dx": _STEPS, "dy": _STEPS, "who": _WHO._replace(blank=True)},
    "invert": {"at": _AT, "frames": _num()},
    "sink": {"at": _AT, "to": _AT, "sink": _COLOR, "low": _COLOR._replace(blank=True), "keep": _num()},
    "lift": {"lift": _NAMES, "raise": Val(lambda v: isinstance(v, list) and all(isinstance(r, list) and len(r) == 2 and _when(r[0]) and is_num(r[1]) for r in v),
                                          "[[0, 0.18], [48, 0]] のように、[コマ, 上げる高さ（m）] を並べて", True)},
    "ring": {"at": _AT, "color": _COLOR, "frames": _num(), "count": _num(), "gap": _num(), "gain": _num(), "width": _num(), "n": _num(0), "seed": _num(0, whole=True),
             "spread": _num(0), "occluders": _NAMES, "flash_px": _num(above=0),
             "size": Val(lambda v: _nums(v, 2) and 0 <= v[0] <= v[1], "粒の小さい方と大きい方の px を、[1, 2.6] のように数 2 つで"),
             "flash_at": Val(lambda v: _nums(v, 2), "真ん中の光を置く画面の px を、[960, 540] のように数 2 つで", True)},
    "lanterns": {},
}
FX_VALUES_IN = {                                   # 効果の { } の中
    "ring": {"center": Val(lambda v: _nums(v, 3), "輪の真ん中の場所（m）を、[0, 0, 0.9] のように数 3 つで"),
             "normal": Val(lambda v: _nums(v, 3) and any(v), "輪の面の向きを、数 3 つで（床の上の輪は [0, 0, 1]、こちらを向いた輪は [0, 1, 0]。[0, 0, 0] では向きが決まりません）"),
             "r": Val(lambda v: _nums(v, 2), "はじめと終わりの半径（m）を、[0.27, 1.4] のように数 2 つで")},
    "lanterns": {"center": Val(lambda v: _nums(v, 2), "ともし始める真ん中を、床の [x, y]（m）の数 2 つで"),
                 "hits": Val(lambda v: isinstance(v, list) and all(map(_when, v)), '["k02", "k05"] のように、ともすコマ（番号か絵の名前）を [ ] に並べて'),
                 "radius": Val(_nums, "[2.5, 4.0] のように、hits の 1 回ごとに、ともす広さ（m）を [ ] に並べて"),
                 "speed": _num(above=0), "rest_after": _num(), "extra": _NAMES, "only": _NAMES, "skip": _NAMES._replace(blank=True), "color": _COLOR, "glow": _num(), "glow_px": _num(),
                 "marks": Val(lambda v: isinstance(v, list) and all(map(_mark, v)),
                              '[[cx, cy, rx, ry], {"keys": [[コマ, cx, cy, rx, ry], ...], "p": 4}] のように、描いた提灯の場所と大きさ（px。rx・ry は 0 より大きい数）を並べて')},
}
FX_FORM = {"ring": '{"ring": {"center": [0, 0, 0.9], "normal": [0, 1, 0], "r": [0.27, 1.4]}, "at": "k05"}', "lanterns": '{"lanterns": {"center": [0, 0], "hits": ["k02"], "radius": [2.5]}}'}
FX_NEED = {"ring": ("center",)}                    # { } の中に、必ず書く物
FX_WHEN = ("shake", "lines", "nudge", "invert", "sink", "ring")          # at を必ず書く効果
FILM_FX_VALUES = {                                 # celkit film の fx（at を書かなければ、カットの頭から）
    "white": {"at": _AT, "white": _num(0)}, "black": {"at": _AT, "black": _num(0)}, "lines": FX_VALUES["lines"],
    "nudge": {"at": _AT, "nudge": _WHO, "dx": _STEPS, "dy": _STEPS},
    "over": {"at": _AT, "over": Val(_word, "重なる相手の層の名前で"), "by": Val(_word, "手前に出す層の名前で"), "frames": _num()},
    "invert": {"at": _AT, "frames": _num(), "bg": _PATH._replace(blank=True), "hide": _NAMES}, "shake": FX_VALUES["shake"],
}


def _now(v) -> str:
    return f"（いまは {json.dumps(v, ensure_ascii=False)}）"


def values(d, rules: dict, where: str, need=()) -> None:
    """設定 d の値が、決まり rules（名前 → Val）どおりか。ちがえば、名前と書き方を知らせて止まる。need: 必ず書く名前"""
    for k in need:
        if k not in d:
            raise SystemExit(f"{where} に {k} がありません。{rules[k].how}書いてください" + _now(d))
    for k, rule in rules.items():
        if k in d and not (rule.blank and d[k] in (None, [], {}, "") or rule.ok(d[k])):
            raise SystemExit(f"{where} の {k} は、{rule.how}書いてください" + _now(d[k]))


def cut_values(spec: dict, cut: str) -> None:
    """previz.edit の 1 カット（か見比べの案）の、fx のほかの値の書きまちがい"""
    who = f"previz の edit.cuts.{cut}"
    values(spec, EDIT_CUT_VALUES, who)
    values(spec.get("book") or {}, BOOK_VALUES, f"{who} の book", need=("image",) if spec.get("book") else ())
    for o in spec.get("others") or []:
        values(o, OTHER_VALUES, f"{who} の others", need=("name", "sheet", "src", "keys", "motion"))
        if o.get("book"):
            values(o["book"], {**BOOK_VALUES, "at": _num()._replace(how="コマ番号で")}, f"{who} の others の {o['name']} の book", need=("image", "at"))


def fx_list(fx, where: str) -> list:
    """fx の並び（書いていなければ空）。{ } を並べた形でなければ、知らせて止まる"""
    if fx is None:
        return []
    if not isinstance(fx, list) or not all(isinstance(e, dict) for e in fx):
        raise SystemExit(f'{where}: fx は、[{{"shake": "vh", "at": "k05"}}] のように、{{ }} を [ ] に並べて書いてください' + _now(fx))
    return fx


def fx_values(e: dict, where: str, film: bool = False) -> None:
    """撮影の効果 1 つの、値の書きまちがいを、写す前に、設定の名前と書き方で知らせて止まる"""
    table = FILM_FX_VALUES if film else FX_VALUES
    kinds = [k for k in table if k in e]
    if len(kinds) > 1:
        raise SystemExit(f"{where}: fx の {'・'.join(kinds)} は、別の {{ }} に分けて書いてください。1 つの {{ }} に、効果は 1 つです" + _now(e))
    if not kinds:
        return
    kind = kinds[0]
    inside, need = {} if film else FX_VALUES_IN.get(kind, {}), () if film else FX_NEED.get(kind, ())
    if inside and (not isinstance(e[kind], dict) or any(k not in e[kind] for k in need)):
        raise SystemExit(f"{where}: fx の {kind} は、{FX_FORM[kind]} の形で書いてください" + (f"（{'・'.join(need)} は必ず書きます）" if need else "") + _now(e[kind]))
    values(e, table[kind], f"{where}: fx の {kind}", need=("by",) if film and kind == "over" else ("at",) if not film and kind in FX_WHEN else ())
    values(e[kind] if inside else {}, inside, f"{where}: fx の {kind}")


def _shine_names(D, where: str) -> list[str]:
    """撮影の仕上げ（light・bloom）の { } の中の、読まない名前"""
    return [m for k in ("light", "bloom") if isinstance(D, dict) for m in odd(k, D.get(k), f"{where} の {k}")]


def edit_names(E) -> list[str]:
    """previz.edit（露出の表と撮影の効果）のうち、読まない名前"""
    out = odd("previz.edit", E, "previz の edit") + _shine_names(E, "previz の edit")
    if not isinstance(E, dict):
        return out
    specs = [("previz.edit.cut", f"previz の edit.cuts の {n}", C) for n, C in _named(E.get("cuts"))]
    for g, G in _named(E.get("try")):
        out += odd("previz.edit.try", G, f"previz の edit.try の {g}")
        specs += [("previz.edit.variant", f"previz の edit.try の {g} の {n}", V) for n, V in _named(G.get("variants"))]
    for kind, who, C in specs:
        out += odd(kind, C, who) + edit_fx(C.get("fx"), who) + _shine_names(C, who)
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
    out += odd("film", F, "film") + _shine_names(F, "film")
    for n, C in _named((F or {}).get("cuts") if isinstance(F, dict) else None):
        out += odd("film.cut", C, f"film の {n}") + _shine_names(C, f"film の {n}") + odd("film.bg", C.get("bg"), f"film の {n} の bg")
        out += odd("film.layer.blur", C["bg"].get("blur") if isinstance(C.get("bg"), dict) else None, f"film の {n} の bg の blur")
        for m, L in _maps(C.get("layers")):
            out += odd("film.layer", L, f"film の {n} の層 {L.get('name') or m}")
            out += odd("film.layer.loop", L.get("loop"), f"film の {n} の層 {L.get('name') or m} の loop")
            out += odd("film.layer.blur", L.get("blur"), f"film の {n} の層 {L.get('name') or m} の blur")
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


def _pace(ks: list[int], fps: float) -> float:
    """1 枚の平均のコマ数。終わりの絵が、カットの終わりで短く切れているだけなら、その絵は数えない（4 コマ打ちのくり返しの、終わりの 3 コマなど）"""
    n = len(ks) - (len(ks) > 3 and ks[-1] < ROUGH * fps)
    return sum(ks[:n]) / n


def _rough(ks: list[int], fps: float) -> bool:
    """コマ数の並び ks が粗いか。溜めてから動く・動いてから収まって止まる表は、そのぶん平均が長くなるだけなので、粗いとみない"""
    if len(ks) < 3:
        return False
    top, each = ROUGH * fps - 1e-6, _pace(ks, fps)
    if each < top or each <= 1:                    # 1 コマに 1 枚より細かくは、できない
        return False
    if ks == sorted(ks) and ks[0] < top and sum(ks[:3]) <= 3 * top + 1e-3:      # だんだんゆっくり
        return False
    slow = lambda part: not part or min(part) >= top and max(part) >= SLOW * fps
    return not any(slow(ks[:a]) and slow(ks[len(ks) - b:]) and _pace(ks[a:len(ks) - b], fps) < top
                   for a in range(3) for b in range(4) if a + b and len(ks) - a - b >= 3)


def coarse(frames: list, fps: float, skip=()) -> list[dict]:
    """絵が 3 枚以上続けて替わる所のうち、1 枚の平均が ROUGH 以上の所。長い止め（HOLD 以上）と、白コマ・黒コマで区切る。
    3 枚までの同じ絵を、6 回以上続けて行き来している所は、分けて出す（swing: その絵の名前）"""
    out = []

    def look(part: list, swing=None) -> None:
        ks = [k for *_, k in part]
        if swing or _rough(ks, fps):
            out.append({"from": part[0][1], "to": part[0][1] + sum(ks), "pics": len(ks), "each": _pace(ks, fps), "swing": swing})

    def stretch(cur: list) -> None:
        i = done = 0
        while i <= len(cur) - 6:
            j, few = i, []
            while j < len(cur) and (cur[j][0] in few or len(few) < 3):
                few += [cur[j][0]] * (cur[j][0] not in few)
                j += 1
            each = _pace([k for *_, k in cur[i:j]], fps)
            if j - i >= 6 and each > 1 and each >= ROUGH * fps - 1e-6:
                look(cur[done:i])
                look(cur[i:j], few)
                i = done = j
            else:
                i += 1
        look(cur[done:])
    cur: list = []
    for r in [*runs(frames, skip), (None, len(frames), 0)]:
        if r[0] is not None and r[2] < HOLD * fps:
            cur.append(r)
        else:
            stretch(cur)
            cur = []
    return out


def tell_head(name: str, rows: list, stage: str, fix: str) -> None:
    """頭の上が、画面の上から少しだけ切れているカットを知らせる。rows: [(コマ, 頭の上の y（px。画面の上が 0）, 頭の大きさ（px）)]。
    大きく切れている（顔の寄り）カットは、ねらった構図とみて、何も言わない"""
    cut = [(i, -y, h) for i, y, h in rows if y < -1 and h > 0]
    if not cut or max(c / h for _, c, h in cut) > 0.35:
        return
    runs = []
    for i, _, _ in cut:
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    print(f"  ⚠ {name}: {stage}頭の上が、画面の上から少しだけ切れます（{'・'.join(f'{a}〜{b}' if b > a else str(a) for a, b in runs[:6])}{' …' if len(runs) > 6 else ''} コマ目、"
          f"いちばん大きい所で {max(c for _, c, _ in cut):.0f} px）。{fix}")


def tell_coarse(where: str, frames: list, fps: float, skip=()) -> list[dict]:
    bad = coarse(frames, fps, skip)
    for b in bad:
        two = max(1, round(fps / 12))                      # 1 枚に 1 コマは要る（1 秒のコマ数が少ない動画）
        three = max(two, round(fps / 8))
        if b["swing"]:
            a, z = b["swing"][0], b["swing"][-1]
            print(f"  ⚠ {where}: {b['from']}〜{b['to'] - 1} コマ目は、同じ絵 {len(b['swing'])} 枚（{'・'.join(map(str, b['swing']))}）の行き来が、平均 {b['each']:.1f} コマ打ちで続きます。パタパタして見えます。\n"
                  f"    揺れて止まる動きなら、1〜2 回で、だんだんゆっくりにして止めてください（{fps:g} コマなら、{a} {two}, {z} {three}, {a} {round(fps / 4)}, {z} {round(fps / 4)}, {a} {round(fps / 2)} のように）。"
                  f"続ける動きなら、間の絵（中割り）を足します。息・口・火のような小さい動きは、このままでかまいません")
            continue
        print(f"  ⚠ {where}: {b['from']}〜{b['to'] - 1} コマ目は、絵 {b['pics']} 枚で平均 {b['each']:.1f} コマ打ち（1 秒に {fps / b['each']:.1f} 枚）です。動きがぎくしゃくして見えます。\n"
              f"    この枚数なら {b['pics'] * two}" + (f"〜{b['pics'] * three} コマ（1 秒 8〜12 枚）" if three > two else " コマ（1 コマに 1 枚）") + "が目安です。尺を短くするか、間の絵（中割り）を足してください。"
              f"止めて見せる絵なら、{math.ceil(HOLD * fps)} コマ以上にするか、このままでかまいません")
    return bad


def off_floor(joints: list[dict], fps: float) -> list[bool]:
    """人形の関節（motion.json）のコマごとに、両足が床からはなれているか（走りと跳びの、宙にいる間）。
    前と後ろの 1 秒ずつで足のいちばん低い所をとり、その高い方より上なら、宙にいるとみる（階段や、台の上に乗ったあとは数えない）"""
    toe = ("LeftToeBase", "RightToeBase")
    if not joints or not all(k in joints[0] for k in (*toe, "HeadTop_End")):
        return []
    z, w = [min(j[k][2] for k in toe) for j in joints], max(1, round(fps))
    tall = max(j["HeadTop_End"][2] - q for j, q in zip(joints, z))
    return [q - max(min(z[max(0, i - w):i + 1]), min(z[i:i + w + 1])) > 0.03 * tall for i, q in enumerate(z)]


def rushes(shown: list[tuple], fps: float) -> list[dict]:
    """走り・跳びを、3 コマ打ちより粗い絵で見せている所。shown: コマの順の [(始まりのコマ, コマ数, 宙にいる間の絵か)]。長い止め（HOLD 以上）で区切る"""
    out, cur = [], []
    for r in [*shown, (0, math.inf, False)]:
        if r[1] < HOLD * fps:
            cur.append(r)
            continue
        hot = [k for k, q in enumerate(cur) if q[2]]
        while hot:
            n = 1
            while n < len(hot) and cur[hot[n]][0] - sum(cur[hot[n - 1]][:2]) <= HOLD * fps:      # 走りの、足が着いている間はつなげる
                n += 1
            part, hot = cur[max(0, hot[0] - 1):hot[n - 1] + 2], hot[n:]                         # ふみ切りと着地の絵まで
            frames = sum(q[1] for q in part)
            if len(part) >= 3 and frames / len(part) >= RUSH * fps - 1e-6:
                out.append({"from": part[0][0], "to": part[0][0] + frames, "pics": len(part), "each": frames / len(part)})
        cur = []
    return out


def tell_rushes(where: str, shown: list[tuple], fps: float, how: str, but=()) -> list[dict]:
    """but: もう tell_coarse で知らせた所（同じ所を 2 度言わない）"""
    bad = [r for r in rushes(shown, fps) if not any(b["from"] < r["to"] and r["from"] < b["to"] for b in but)]
    for r in bad:
        print(f"  注意 {where}: {r['from']}〜{r['to'] - 1} コマ目は、走るか跳ぶ所ですが、絵 {r['pics']} 枚で平均 {r['each']:.1f} コマ打ち（1 秒に {fps / r['each']:.0f} 枚）です。"
              f"速い動きは、{max(1, round(fps / 12))} コマ打ち（1 秒 12 枚）のほうが、なめらかに見えます。\n    {how}。わざと粗く見せるなら、このままで構いません")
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
