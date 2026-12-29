"""プリビズから原画を描かせる（python -m celkit previz <場面> --keys）。

全身で踊るような動きや、カメラが人のまわりを回る場面は、3D の人形（celkit previz。Mixamo の人か、celkit のマネキン）で
動きとカメラを決めてから、原画を描かせる（celkit/CLAUDE.md の作る順番）。
art.json の "previz" に、原画を置く時刻（keys）と、描かせ方（draw）を足す:

    "keys": {"c1": [0.0, 0.375, 0.875], "c2": [...]},   カットごとの、原画を置く動きの時刻（秒。動きの FBX の時刻）
            "c3@2": [12.875, 13.25]},                  あとから足す原画は「カット@2」の別の紙に書く（カットをのばしたときなど）。
                                                        了承した 1 枚目の紙は描き直さず、足した原画だけを描かせる。名前は 1 枚目の続き（c3k08 …）
    "draw": {"name": "dancer",                          原画の絵の名前の頭（art/src/draw/dancer_c1k01.png …）
             "who": "a 17-year-old girl with ...",     描かせる人（英語。設定画の見た目を短く）
             "pronoun": "her",                          渡す文で使う代名詞（her / his / its / their。既定 their）
             "model": "src/design/design_A.png",       設定画（緑の背景。前・横・後ろの絵。後ろ姿が写るなら、後ろの絵も要る）
             "trails": "her ponytail",                  人形にない、後から追う物（英語。既定は髪と服）
             "prompt": "",                              どの紙にも足す文（英語）
             "action": "a dance",                       何の動きか（英語。渡す文の「3D previz of …」に入る、a で始まる名詞の形。太鼓を打つ動きなど）
                                                        カットごとに違うなら {"c1": "a girl running", "c2": "a girl waving"}
             "notes": {"c2k01": "..."},                 その原画だけに足す文（英語。表情・汗など、人形にない所）
             "trail_at": {"c3k05": "..."},              その原画の「後から追う物」の文を、頭の動きからの文の代わりに書く（英語）。
                                                        頭がほとんど動かない強い動き（太鼓の一打など）で、髪や鉢巻きの端の残しを決めるとき
             "camera_words": {"c4@2": "..."},           その紙のカメラの言い方を替える（英語。カメラが大きく動くカットで、紙ごとに違うとき）
             "aspects": ["1:1", "4:3", "3:2", "16:9"],  描かせる道具で選べる縦横比。下絵の紙（原画・中割り）を、この中で組む（既定は 21:9 まで。
                                                        21:9 を選べない道具なら書く。描いたあとで変えると、紙の並びが変わって、描き直しになる）
             "size": "2K"}                              下書きの大きさ（清書は 4K）

手順（決まり: 原画を複数枚描くときも、Nano Banana 3 で 1 回出してから作る。OK なら 4K で清書する）:
1. --keys             原画を置くコマを、体の所ごとに色分けした人形で写し、カットごとに 1 枚の下絵の紙にする（お金はかからない）。
                      art/src/previz/keys/<カット>_sheet.png（渡す紙）・<カット>_sheet_label.png（人が見る、名前と時刻の入った紙）・.json。
2. --keys --nb3 --dry 渡す絵と文だけを art/src/draw/nb3/keys_<カット>/ に出す（お金はかからない）。
   --keys --place     Google Flow などで描かせた紙を art/src/draw/raw/<name>_<カット>_keys.png に置いて動かすと、描かずに、切り分けて置く
                      （お金はかからない。3 の API を使わないときの道）。
3. --keys --nb3       下絵の紙と設定画を Nano Banana 3 に渡して原画の紙を描かせ（下書き）、1 枚ずつ切り分けて、プリビズの枠に戻して置く。
                      お金がかかる（2K で 1 枚およそ 0.1 ドル）。使えないとき（残高切れなど）は、ほかの道具に替えずに止まる。
                      置いた原画: art/src/draw/<name>_<カット>k01.png …（プリビズの絵をまわりへ広げた大きさの台紙、緑の背景。
                      プリビズの枠は keys.json の offset から size の大きさ）。
                      見直し: art/src/previz/keys/<カット>_check.png（描けた絵に人形のふちを重ねた紙）と genga.mp4（原画だけで動かした下見。拍の音つき）。
4. --keys --nb3 --clean  了承した下書きを、Nano Banana 3 に 4K でなぞらせ（1 枚およそ 0.16 ドル）、清書から切り分け直す。
                      下書きと清書をます目ごとに比べて、形が変わった絵（重なり 0.85 より小さい・重心が背の 3% よりずれた）に注意を出す。
--redo c1 で、そのカットの紙を描き直す（--clean と使うと清書だけ描き直す）。--only c1 で、そのカットだけ。

人形の色の読み方（渡す文にも書く）: 頭の前のはだ色が顔、こげ茶が頭の後ろと上（髪）。赤が右腕、青が左腕、だいだいが右脚、むらさきが左脚、灰色が胴。
ポニーテールなど人形にない、後から追う物は、直前 8 コマの頭の通り道から、どちらへ流すかを 1 枚ずつ文で書く
（速く動いている間は動きと逆へ、止まった直後はそれまでの向きへはね続ける。チカダンス・ダンダダン OP のコマで確かめた、2〜3 枚遅れて追う動き）。
"""
from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .previz import shot_frames
from .util import Before, Steps, in_order, is_num, lacking, must_have, must_know, off_by, open_image, print_of, read_kept, tell_once, tell_small, write_json

SHEET_ASPECTS = ["1:1", "4:3", "3:2", "16:9", "21:9"]
SHEET_LONG = 2560      # 渡す下絵の紙の長い辺（px）
GUTTER = 0.08          # 絵と絵のすき間（ます目の幅に対して）
FAST = 0.35            # 頭がこれより速い（背の高さ / 秒）と、後から追う物が流れる
NB3_THINKING = "high"
PRONOUNS = {"her": "her", "his": "him", "its": "it", "their": "them"}   # 「〜の」→「〜を」
JPG_NOTE = "JPG は、名前の終わりを .png に変えるだけで読めます"


def draw_of(cfg: dict) -> dict:
    """描かせ方（previz.draw）。書いていない所は既定のことばにする"""
    from .previz_doll import BUILTIN
    D = {"name": "dancer", "who": "the character", "pronoun": "their", "size": "2K",
         "action": "a character acting on the spot" if cfg.get("character") == BUILTIN else "a dance", **(cfg.get("draw") or {})}
    if D["pronoun"] not in PRONOUNS:
        raise SystemExit(f"previz の draw.pronoun は、{' / '.join(PRONOUNS)} のどれかで書いてください（いまは {json.dumps(D['pronoun'], ensure_ascii=False)}）")
    al = D.get("aspects")
    if al is not None and not (isinstance(al, list) and al and all(isinstance(a, str) and re.fullmatch("[1-9][0-9]*:[1-9][0-9]*", a) for a in al)):
        raise SystemExit("previz の draw.aspects（描かせる道具で選べる縦横比）は、[\"1:1\", \"4:3\", \"3:2\", \"16:9\"] のように並べて書いてください"
                         f"（いまは {json.dumps(al, ensure_ascii=False)}）")
    act, cuts = D["action"], [c["name"] for c in cfg.get("cuts") or []]
    if isinstance(act, dict):                          # カットごとの言葉。書いていないカットは、既定のことば
        must_know(act, cuts, "previz の draw.action", "カット")
    if not all(isinstance(a, str) and a.strip() for a in (act.values() if isinstance(act, dict) else [act])):
        raise SystemExit('previz の draw.action（何の動きか、英語）は、"a girl running" のような文か、カットごとの {"c1": "a girl running", "c2": "a girl waving"} で書いてください'
                         f"（いまは {json.dumps(act, ensure_ascii=False)[:120]}）")
    D["them"] = PRONOUNS[D["pronoun"]]
    D.setdefault("trails", f"{D['pronoun']} hair and clothes")
    D["held"] = held_words(cfg, D)
    return D


def act_of(D: dict, cut: str) -> str:
    """カット cut の、何の動きか（draw.action）"""
    a = D["action"]
    return a.get(cut, "a character acting on the spot") if isinstance(a, dict) else a


def held_words(cfg: dict, D: dict) -> str:
    """手に持つ物（previz.props の say）を、描かせる文に入れる言葉。say のない棒は書かない"""
    out, their = [], D["pronoun"]
    for p in cfg.get("props") or []:
        if not p.get("say"):
            continue
        side = next((s for s in ("Right", "Left") if p["bone"].startswith(s + "Hand")), "")
        what = p["say"].strip().rstrip(".")
        if side:
            out.append(f"The thin stick in the hand of the {'RED' if side == 'Right' else 'BLUE'} arm is {what}: draw {D['them']} holding it in {their} {side.upper()} hand "
                       "in every drawing, with the fingers closed around it, at exactly the angle, the length and the place of the stick. ")
        else:
            out.append(f"The thin stick attached to the mannequin ({p['bone']}) is {what}: draw it in every drawing at exactly the angle, the length and the place of the stick. ")
    return "".join(out) + "Where the mannequin hides a part of the stick, hide the same part." if out else ""


def tell_held(cfg: dict) -> None:
    """手に持つ棒があるのに、何の棒かが書いていないときの知らせ"""
    no = [p["bone"] for p in cfg.get("props") or [] if not p.get("say")]
    if no:
        print(f"  手に持つ棒（props の {'・'.join(no)}）に say がないので、何の棒かは、渡す文に入りません（例 \"say\": \"a wooden drumstick\"。draw の who か prompt に書いてあれば、そのままでよい）")


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def name_tag(d: ImageDraw.ImageDraw, x: float, y: float, text: str, room: float, size: int) -> None:
    """人が見る紙の名札。となりの絵の名札に重ならない大きさの字で書く（room: 使える幅、size: いちばん大きい字）"""
    font = _font(size)
    w = d.textlength(text, font=font)
    d.text((x, y), text, fill=(0, 0, 0), font=font if w <= room else _font(max(12, int(size * room / w))))


def sheet_names(cfg: dict) -> list[str]:
    """keys に書いてある紙の名前（c3・c3@2 …）を、カットと番号の順に"""
    def order(k):
        cut, at, part = k.partition("@")
        if at and not re.fullmatch(r"[0-9]+", part):
            raise SystemExit(f"keys の {k}: あとから足す紙は「カット@2」のように番号で書く")
        return (cut, int(part or 1))
    return sorted(cfg.get("keys") or {}, key=order)


def sheet_groups(cfg: dict, fps: int) -> dict:
    """原画の紙ごとの、カットとコマ: {紙: {"cut": カット, "idx": [カットの中のコマ…], "first": 最初の原画の番号}}。
    keys の "c3@2" は、カット c3 にあとから足した原画の 2 枚目の紙（了承した 1 枚目の紙を描き直さずに足すため）"""
    cuts = {c["name"]: c for c in cfg["cuts"]}
    out, used = {}, {}
    for k in sheet_names(cfg):
        cut, ts = k.partition("@")[0], cfg["keys"][k]
        if cut not in cuts:
            raise SystemExit(f"keys の {k}: カット {cut} がありません")
        if not isinstance(ts, list) or not ts or not all(map(is_num, ts)):
            raise SystemExit(f"keys の {k}: 原画を置く時刻（秒）を、[0.0, 0.5] のように数で並べて書いてください（いまは {json.dumps(ts, ensure_ascii=False)}）")
        c = cuts[cut]
        # 人形を写すコマ（tools/previz_blender.py の cut_span）と同じく、動きの頭から数えたコマ番号で数える。秒の差をまるめると、秒が小数のカットで 1 コマずれる
        n, first = shot_frames(c, fps), round(c["from"] * fps)
        at = [round(t * fps) - first for t in ts]
        idx = sorted({min(n - 1, max(0, i)) for i in at})
        off = [t for t, i in zip(ts, at) if i < -1 or i > n]
        few = f"（原画 {len(ts)} 枚のうち、{len(ts) - len(idx)} 枚が、ほかの原画と同じコマになって減ります）" if len(idx) < len(ts) else ""
        if off:
            tell_once(f"  ⚠ keys の {k}: {'・'.join(f'{t:g}' for t in off)} 秒は、カット {cut}（{c['from']:g}〜{c['to']:g} 秒）の外なので、カットのはしのコマに寄せます{few}。"
                      + "keys は、カットの頭からでなく、動き（プリビズ）の頭からの秒で書きます"
                      + (f"。カットの頭からの秒で書いたのなら、{json.dumps([round(t + c['from'], 4) for t in ts])} です" if all(0 <= t <= c["to"] - c["from"] for t in ts) else ""))
        elif few:
            tell_once(f"  ⚠ keys の {k}: 同じコマになる時刻があります{few}。1 コマは {1 / fps:.3f} 秒です")
        dup = set(idx) & used.get(cut, set())
        if dup:
            raise SystemExit(f"keys の {k}: 同じカットのほかの紙と同じコマがあります（{sorted(dup)}）")
        out[k] = {"cut": cut, "idx": idx, "first": sum(len(v["idx"]) for v in out.values() if v["cut"] == cut) + 1}
        used.setdefault(cut, set()).update(idx)
    return out


def key_indices(cfg: dict, fps: int) -> dict:
    """カットごとの、原画を置くコマ（足した紙も合わせる。人形はカットごとに写す）"""
    out = {}
    for g in sheet_groups(cfg, fps).values():
        out[g["cut"]] = sorted(set(out.get(g["cut"], [])) | set(g["idx"]))
    return out


REMAKE = "python -m celkit previz <場面> --keys を動かすと、作り直します"
KEYS_FIRST = "先に python -m celkit previz <場面> --keys を動かしてください"


def key_sheet(out: Path, sheet: str, box: bool = False) -> dict:
    """原画の下絵の紙の控え（keys/<紙>_sheet.json）。読めないか、中の 1 枚ごとの記録が欠けていれば、作り直し方を知らせて止まる。
    box: 紙の中の場所（紙の size と、ます目の x・y・w・h）も使うとき"""
    p = out / "keys" / f"{sheet}_sheet.json"
    S = read_kept(p, REMAKE, need=("size", "cells"))
    plus = lambda *v: all(is_num(x) and x > 0 for x in v)
    whole = lambda c: isinstance(c, dict) and is_num(c.get("i")) and isinstance(c.get("name"), str) and (
        not box or is_num(c.get("x")) and is_num(c.get("y")) and plus(c.get("w"), c.get("h")))
    if not isinstance(S["cells"], list) or not all(map(whole, S["cells"])) or box and not (isinstance(S["size"], list) and len(S["size"]) == 2 and plus(*S["size"])):
        raise SystemExit(f"{p} が読めません（絵 1 枚ごとの記録が、欠けているか、こわれています）。{REMAKE}")
    return S


def cell_frames(S: dict) -> list:
    """紙の控え S の、絵のコマの並び。作り直す前の控えはこわれていることもあるので、読める分だけ"""
    cells = S.get("cells")
    return [c["i"] for c in cells if isinstance(c, dict) and is_num(c.get("i"))] if isinstance(cells, list) else []


def cuts_of(cfg: dict, only) -> set | None:
    """--only に書いたカットか、原画の間の名前（c1k01-c1k02）が指すカット。--only がなければ None（全部）"""
    if not only:
        return None
    return {c["name"] for c in cfg["cuts"] if any(o == c["name"] or gap_in(o, c["name"]) for o in only)}


def gap_in(gap: str, cut: str) -> bool:
    """gap が、カット cut の原画の間の名前（<カット>k01-<カット>k02）か"""
    return bool(re.fullmatch(f"{re.escape(cut)}k[0-9]+-{re.escape(cut)}k[0-9]+", gap))


def each_cut(cfg: dict, read, only=None) -> tuple:
    """カットごとに read({カット}) → {カット: …} を読んで合わせる → (設定, 合わせた物)。
    only（名指ししたカット）があるとき、ほかのカットの控えがこわれていても止めず、1 行知らせて、下見から外す"""
    got, lost = {}, []
    for c in cfg["cuts"]:
        try:
            got.update(read({c["name"]}))
        except SystemExit as e:
            if only is None or c["name"] in only:
                raise
            lost.append(c["name"])
            print(f"  {c['name']}: 下見に入れません（{str(e).splitlines()[0]}）")
    return {**cfg, "cuts": [c for c in cfg["cuts"] if c["name"] not in lost]} if lost else cfg, got


def sheet_trouble(cfg: dict, out: Path, cuts=None) -> dict:
    """下絵の紙が、いまの keys（原画の時刻）と合わない紙: {紙: (カット, わけ)}。わけが空なら、紙がまだない。
    ここを見ないと、時刻を変えても、中割りや撮影が前の時刻のまま、何も言わずにできてしまう。cuts があれば、そのカットの紙だけを読む"""
    here = {c["name"] for c in cfg["cuts"] if cuts is None or c["name"] in cuts}
    cfg = {**cfg, "keys": {k: v for k, v in (cfg.get("keys") or {}).items() if k.partition("@")[0] in here}}
    frames = lambda v: "・".join(map(str, v))
    bad = {}
    for k, g in sheet_groups(cfg, int(cfg.get("fps", 24))).items():
        if not (out / "keys" / f"{k}_sheet.json").exists():
            bad[k] = (g["cut"], "")
            continue
        cells = sorted(key_sheet(out, k)["cells"], key=lambda c: c["i"])
        got, names = [c["i"] for c in cells], [f"{g['cut']}k{g['first'] + j:02d}" for j in range(len(g["idx"]))]
        if got != g["idx"]:
            bad[k] = (g["cut"], f"下絵の紙はコマ {frames(got)}、いまの時刻はコマ {frames(g['idx'])}")
        elif [c["name"] for c in cells] != names:
            bad[k] = (g["cut"], f"下絵の紙の原画は {frames(c['name'] for c in cells)}、いまの設定は {frames(names)}")
    return bad


def tell_sheets(cfg: dict, out: Path, cuts=None) -> None:
    """原画の時刻や中割りの設定を変えたのに、下絵の紙が前のままなら、1 行ずつ知らせる（作り直すまでは、前のままで続ける）"""
    bad = sheet_trouble(cfg, out, cuts)
    have = {k.partition("@")[0] for k in sheet_names(cfg) if (out / "keys" / f"{k}_sheet.json").exists()}
    for k, (cut, why) in bad.items():
        if why or cut in have:                         # 1 枚もないカットは、まだ始めていない
            print(f"  ⚠ {k}: {why or '下絵の紙がまだありません'}。いまの設定に合わせるなら、--keys で下絵の紙を作り直してください（それまでは、前のコマのままで続けます）")
    from .previz_between import gaps_of
    sheets, frames = load_key_sheets(cfg, out, cuts), lambda v: "・".join(map(str, v))
    try:
        gaps = gaps_of(cfg, sheets, (cfg.get("inbetween") or {}).get("step", 3)) if sheets else []
    except SystemExit:                                 # 中割りの設定の書き間違いは、中割りを使う所で知らせて止まる
        gaps = []
    for G in gaps:                                     # 原画の紙だけを作り直して、中割りが前のままの間
        p = out / "inbetween" / f"{G['name']}_sheet.json"
        got, now = cell_frames(read_kept(p)), [G["a"]["i"], *G["ib"], G["b"]["i"]]
        if got and got != now:
            print(f"  ⚠ {G['name']}: 中割りの下絵の紙はコマ {frames(got)}、いまの設定はコマ {frames(now)}。描いてある中割りは、前のコマの物です。--inbetween で下絵の紙を作り直して、描き直してください")


def drawn_at(raws: list, was: dict, idx: list) -> dict:
    """描けた紙が、どのコマの下絵で描いた物か: {紙の印: [コマ, ...]}。was: 作り直す前の下絵の紙の控え。
    はじめて見る紙は、作り直す前の下絵で描いた物とみる"""
    got, old = was.get("drawn"), cell_frames(was) or idx
    got = got if isinstance(got, dict) else {}
    return {q: got.get(q, old) for q in (print_of([p]) for p in raws if p.exists())}


def old_times(S: dict, raw: Path) -> str:
    """描けた紙が、いまと違うコマの下絵で描いた物なら、わけの文"""
    at, now = (S.get("drawn") or {}).get(print_of([raw])), [c["i"] for c in S["cells"]]
    if not at or at == now:
        return ""
    return (f"描けた紙 {raw.name} は、前の時刻の下絵（コマ {'・'.join(map(str, at))}）で描いた物です。いまの下絵は、コマ {'・'.join(map(str, now))} です。"
            "いまの下絵で描き直してください")


def tell_up(S: dict, raw: Path, more: str, **k) -> str:
    """描けた紙が小さくて、画面で大きく引きのばすなら、知らせの文"""
    with Image.open(raw) as im:
        rx, ry = im.width / S["size"][0], im.height / S["size"][1]
    each = f"（1 枚ぶん 約 {round(S['cells'][0]['w'] * rx)}×{round(S['cells'][0]['h'] * ry)} px）"
    return tell_small(raw, 1 / (rx * S["scale"]), each, more=more, **k)


def load_key_sheets(cfg: dict, out: Path, cuts=None) -> dict:
    """カットごとの原画（足した紙 c3@2 などもまとめて、コマの順）: {カット: {"cut", "cells": [...（"sheet" つき）]}}。
    原画の並びを読む所（中割り・下見・原画撮）は、これを使う。keys から消した紙は、フォルダに残っていても使わない。
    cuts があれば、そのカットの紙だけを読む（--only のとき、関係のないカットのこわれた控えで止まらないように）"""
    res = {}
    for c in cfg["cuts"]:
        cells = []
        for k in sheet_names(cfg) if cuts is None or c["name"] in cuts else ():
            if k.partition("@")[0] == c["name"] and (out / "keys" / f"{k}_sheet.json").exists():
                cells += [{**x, "sheet": k} for x in key_sheet(out, k)["cells"]]
        if cells:
            res[c["name"]] = {"cut": c["name"], "cells": sorted(cells, key=lambda x: x["i"])}
    return res


def _layout(n: int, cw: float, ch: float, aspects: list | None = None):
    """紙の並び: 渡せる縦横比（draw の aspects）のうち、すき間を足した紙がいちばん小さくなる（＝描ける絵がいちばん大きい）段の数"""
    best = None
    for r in range(1, min(n, 4) + 1):
        c = math.ceil(n / r)
        if (r - 1) * c >= n:
            continue
        g = GUTTER * cw
        w, h = c * cw + (c + 1) * g, r * ch + (r + 1) * g
        for a in aspects or SHEET_ASPECTS:
            aw, ah = map(int, a.split(":"))
            W2, H2 = (w, w * ah / aw) if w / h > aw / ah else (h * aw / ah, h)
            if best is None or W2 * H2 < best[0]:
                best = (W2 * H2, r, c, a, W2, H2, w, h, g)
    return best[1:]


def _dir(v) -> str:
    dx, dy = float(v[0]), float(v[1])
    ax, ay = abs(dx), abs(dy)
    hx = "left" if dx < 0 else "right"
    if ax > 2 * ay:
        return f"toward the {hx} of the picture"
    if ay > 2 * ax:
        return "upward" if dy < 0 else "downward"
    return f"toward the {'upper' if dy < 0 else 'lower'} {hx} of the picture"


def view_words(a: float, D: dict) -> str:
    side, b, them, their = ("left" if a > 0 else "right"), abs(a), D["them"], D["pronoun"]
    if b < 30:
        return f"We see {them} from the front."
    if b < 65:
        return f"We see {them} from {their} {side} front (three-quarter view)."
    if b < 115:
        return f"We see {them} from {their} {side} side."
    if b < 150:
        return f"We see {them} from behind, a little from {their} {side} (three-quarter back view)."
    return f"We see {them} from behind."


def motion_of(row: dict, fps: int) -> dict:
    """直前 8 コマの頭の通り道から、頭の速さ（背の高さ / 秒、絵の上で）"""
    tr = np.array(row["trail"], float)
    j = row["j"]
    feet = max(j[n][1] for n in ("LeftToe_End", "RightToe_End", "LeftFoot", "RightFoot") if n in j)
    body = max(1.0, feet - j["HeadTop_End"][1])
    v_now = (tr[-1] - tr[-4]) / 3 * fps / body
    v_bef = (tr[-4] - tr[-9]) / 5 * fps / body
    return {"now": v_now, "before": v_bef, "s_now": float(np.hypot(*v_now)), "s_before": float(np.hypot(*v_bef))}


def trail_words(row: dict, fps: int, D: dict) -> str:
    m, things, Their = motion_of(row, fps), D["trails"], D["pronoun"].capitalize()
    if m["s_now"] > FAST:
        return f"{Their} head is moving quickly {_dir(m['now'])}, so {things} fly out {_dir(-m['now'])}, trailing behind."
    if m["s_before"] > FAST:
        return (f"{Their} head has just stopped after moving {_dir(m['before'])}, so {things} still swing on {_dir(m['before'])} "
                "(follow-through).")
    return f"{things[0].upper() + things[1:]} hang down calmly."


def camera_words(cut: dict, cfg: dict, D: dict) -> str:
    from .previz_doll import BUILTIN
    cam = {**cut["camera"], **(cut.get("to_camera") or {})}
    h, lens, them = float(cam.get("height", 1.0)), float(cam.get("lens", 35)), D["them"]
    if cfg.get("character") == BUILTIN:            # マネキンは背の高さが分かる。小さい子の胸の高さのカメラを「床の近く」と書かない（下の 0.5・1.4 は、背 1.7 m の人の値）
        h *= 1.7 / float((cfg.get("doll") or {}).get("height", 1.6))
    s = (f"The camera is low near the floor and looks up at {them}" if h < 0.5 else
         f"The camera is above {them} and looks down a little" if h > 1.4 else f"The camera is at about {D['pronoun']} waist or chest height")
    if abs(float(cam.get("yaw", 0)) - float(cut["camera"].get("yaw", 0))) >= 30:
        s += f", and it circles around {them} during the shot, so the drawings show {them} from different sides"
    if lens <= 28:
        s += ", through a wide-angle lens (strong perspective: the parts nearer to the camera look bigger)"
    return s + f"; draw {them} with exactly the perspective of the mannequins."


def tb_fix(cfg: dict, meta: dict, cname: str, row: dict) -> list[int]:
    """撮影台の T.B.（camera の tb）のカットを、枠のずれを直す前に写した原画の下絵は、まわりを広げた枠で tb の枠のずれが
    Wo/W 倍になり、人形が正しい所から (dx, dy) px ずれて写っている（形は同じ。ずれは平行移動だけ）。
    その下絵から描いた原画を置くときに、この分だけ動かして、プリビズ（と背景の写し）の人形の所に置く。
    直したあとの写し（row の "shift": "frame"）と、tb のないカットは [0, 0]"""
    if row.get("shift") == "frame":
        return [0, 0]
    cut = next((c for c in cfg["cuts"] if c["name"] == cname), None)
    if not cut or not (cut.get("camera") or {}).get("tb"):
        return [0, 0]
    from .previz import cam_u
    from .previz_finish import cam_tb
    _, sx, sy = cam_tb(cut["camera"], cut.get("to_camera"), cam_u(cut, row["i"], int(cfg.get("fps", 24))))
    extra = meta["over"][0] - meta["size"][0]
    return [round(sx * extra), round(-sy * extra)]


def shift_canvas(img: np.ndarray, dx: int, dy: int, fill) -> np.ndarray:
    """台紙の絵を (dx, dy) px だけ平行に動かす（はみ出た所は捨て、空いた所は fill。拡大・縮小はしない）"""
    if not dx and not dy:
        return img
    h, w = img.shape[:2]
    res = np.empty_like(img)
    res[:] = fill
    xs0, xs1, ys0, ys1 = max(0, -dx), min(w, w - dx), max(0, -dy), min(h, h - dy)
    if xs1 > xs0 and ys1 > ys0:
        res[ys0 + dy : ys1 + dy, xs0 + dx : xs1 + dx] = img[ys0:ys1, xs0:xs1]
    return res


def build_sheets(out: Path, meta: dict, cfg: dict, beats: dict | None, only=None) -> dict:
    """カットごとに、原画を置くコマの人形を 1 枚の紙に並べる（紙の中は同じ倍率。ます目は、カットの全部の人形が入る同じ窓）"""
    kd = out / "keys"
    Wo, Ho = meta["over"]
    fps = int(cfg.get("fps", 24))
    cuts = {c["name"]: c for c in cfg["cuts"]}
    D = draw_of(cfg)
    sheets = {}
    for sname, grp in sheet_groups(cfg, fps).items():
        cname = grp["cut"]
        if only and sname not in only and cname not in only or cname not in meta["cuts"]:
            continue
        rows = [r for r in meta["cuts"][cname] if r["i"] in grp["idx"]]
        if [r["i"] for r in rows] != grp["idx"]:
            raise SystemExit(f"{sname}: 原画の人形が写っていないコマがあります（--keys で写し直す）")
        ims = [Image.open(kd / f"{cname}_{r['i']:04d}.png").convert("RGBA") for r in rows]
        bbs = [im.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox() for im in ims]
        if any(b is None for b in bbs):
            raise SystemExit(f"{cname}: 人形が写っていない絵があります（カメラを見直す）")
        x0, y0 = min(b[0] for b in bbs), min(b[1] for b in bbs)
        x1, y1 = max(b[2] for b in bbs), max(b[3] for b in bbs)
        cut_off = [e for e, hit in (("bottom", y1 >= Ho - 1), ("top", y0 <= 0), ("left", x0 <= 0), ("right", x1 >= Wo - 1)) if hit]
        pad = round(0.04 * (y1 - y0))
        x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(Wo, x1 + pad), min(Ho, y1 + pad)
        cw, ch = x1 - x0, y1 - y0
        n = len(rows)
        r, c, aspect, W2, H2, w, h, g = _layout(n, cw, ch, D.get("aspects"))
        s = SHEET_LONG / max(W2, H2)
        SW, SH = round(W2 * s), round(H2 * s)
        sheet = Image.new("RGB", (SW, SH), "white")
        label = Image.new("RGB", (SW, SH), "white")
        dl = ImageDraw.Draw(label)
        bt = (beats or {}).get("times") or []
        per_row = [c if k < r - 1 else n - c * (r - 1) for k in range(r)]
        top = (H2 - h) / 2
        cells, says = [], []
        for k, (row, im) in enumerate(zip(rows, ims)):
            rr, cc = divmod(k, c)
            m = per_row[rr]
            left = (W2 - (m * cw + (m + 1) * g)) / 2
            X, Y = round((left + g + cc * (cw + g)) * s), round((top + g + rr * (ch + g)) * s)
            cell = im.crop((x0, y0, x1, y1)).resize((round(cw * s), round(ch * s)), Image.LANCZOS)
            sheet.paste(cell, (X, Y), cell)
            label.paste(cell, (X, Y), cell)
            name = f"{cname}k{grp['first'] + k:02d}"
            beat = ""
            tc = cuts[cname]["from"] + row["i"] / fps   # カットの時刻（motion_loop で頭に戻ったあとは、動きの時刻と違う）
            ts = tc if abs(tc - row["t"]) > 0.5 else row["t"]
            if bt:
                b = min(range(len(bt)), key=lambda q: abs(bt[q] - ts))
                beat = f"  beat {b + 1} {round((ts - bt[b]) * fps):+d}f"
            name_tag(dl, X + 4, Y + 2, f"{name}  {ts:.2f}s{beat}", (cw + g * 0.7) * s, max(14, SH // 40))
            mo = motion_of(row, fps)
            fix = tb_fix(cfg, meta, cname, row)
            cells.append({"name": name, "i": row["i"], "t": row["t"], **({"tc": round(ts, 4)} if ts != row["t"] else {}),
                          "x": X, "y": Y, "w": cell.width, "h": cell.height, **({"fix": fix} if any(fix) else {}),
                          "facing": row.get("facing", 0.0), "head_speed": round(mo["s_now"], 2), "head_speed_before": round(mo["s_before"], 2)})
            ta = (D.get("trail_at") or {}).get(name)
            says.append(view_words(row.get("facing", 0.0), D) + " " + (ta or trail_words(row, fps, D)))
        sheet.save(kd / f"{sname}_sheet.png")
        label.save(kd / f"{sname}_sheet_label.png")
        raws = [raw_sheet(out.parents[1], D["name"], f"{sname}_keys{e}") for e in ("", "_4k")]
        S = {"cut": cname, "sheet": sname, "size": [SW, SH], "aspect": aspect, "scale": s, "box": [x0, y0, x1, y1], "over": [Wo, Ho],
             "offset": meta["offset"], "frame": meta["size"], "per_row": per_row, "camera": camera_words(cuts[cname], cfg, D),
             "cells": cells, "says": says, "cut_off": cut_off, "drawn": drawn_at(raws, read_kept(kd / f"{sname}_sheet.json"), grp["idx"])}
        (kd / f"{sname}_sheet.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
        sheets[sname] = S
        print(f"  {sname}: 原画 {n} 枚（{cells[0]['name']}〜{cells[-1]['name']}）の下絵の紙 {SW}×{SH}（{aspect}、{len(per_row)} 段）→ {kd / (sname + '_sheet.png')}\n"
              f"    体の向き {' / '.join(format(round(c['facing']), 'd') for c in cells)} 度（0 = 正面、+ = その人の左手の側が見える、±180 = 真後ろ）")
    return sheets


def need_model(art: Path, D: dict) -> Path:
    """設定画。ないときは、書き方を知らせて止まる"""
    if not D.get("model") or not (art / D["model"]).is_file():
        raise SystemExit("previz の draw.model（設定画。人の前・横・後ろを 1 枚に並べた、緑の背景の絵）がありません"
                         + (f": {art / D['model']}" if D.get("model") else "。art.json の previz の draw に \"model\": \"src/design/<絵>.png\" と書いてください"))
    return art / D["model"]


def earlier_raw(art: Path, name: str, S: dict, cfg: dict) -> Path | None:
    """足した紙（c3@2）のとき、同じカットの前の紙の描けた原画（4K の清書があればそれ）。絵柄と大きさをそろえるために渡す。
    前の紙は、いまの keys にあるものから選ぶ（消した紙の絵は、見本にしない）"""
    same = [k for k in sheet_names(cfg) if k.partition("@")[0] == S["cut"]]
    n = same.index(S.get("sheet", S["cut"]))
    if not n:
        return None
    prev = same[n - 1]
    raw = art / "src" / "draw" / "raw" / f"{name}_{prev}_keys_4k.png"
    if not raw.exists():
        raw = raw.with_name(f"{name}_{prev}_keys.png")
    return raw if raw.exists() else None


def key_prompt(D: dict, S: dict, earlier: bool = False) -> str:
    from .draw import GREEN
    n, per = len(S["cells"]), S["per_row"]
    rows_say = (f"There are {n} mannequins in {len(per)} rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per))
                + "), read left to right, top row first." if len(per) > 1 else f"There are {n} mannequins in one row, read left to right.")
    who, act, them, their = D["who"], act_of(D, S["cut"]), D["them"], D["pronoun"]
    parts = [
        f"Image 1 is the model sheet of the character: {who} (front, side and back views).",
        f"Image 2 is a layout sheet made by the animator from a 3D previz of {act}, seen through the camera of one shot: "
        "colour-coded mannequins on white. " + rows_say,
        "Draw this same character once in the place of each mannequin. These are the KEY DRAWINGS of a hand-drawn anime cel animation "
        f"of {act}. Copy each mannequin's pose exactly: the angle of every limb, where the hands and the feet are, how much the knees "
        "and the elbows bend, the lean and the twist of the body and which way the head faces, at the same height and in the same place. "
        + ((D.get("camera_words") or {}).get(S.get("sheet", S["cut"])) or S["camera"]),
        f"How to read the mannequins: the skin-coloured front of the head is {their} FACE, the dark brown part is the back and the top of {their} head. "
        f"The RED arm is {their} RIGHT arm, the BLUE arm {their} LEFT arm, the ORANGE leg {their} RIGHT leg, the PURPLE leg {their} LEFT leg; the grey "
        f"torso is {their} body. Never draw the mannequins themselves or their colours, and no lines, grid, frame, numbers or text.",
        D.get("held", ""),
        "Every drawing is the same character with exactly the design of image 1 (the same face, hair, clothes, shoes and colours), "
        "with the same line weight: clean anime cel line art, flat colours with one shadow tone, simple clear anime hands.",
        D.get("prompt", ""),
        ("Image 3 shows the finished key drawings of the earlier part of this same shot. Match them exactly in drawing style, line weight, "
         "colours, shading and the size and proportions of the character, so the new drawings continue them seamlessly; "
         "take the poses only from image 2." if earlier else ""),
        (f"Some mannequins are cut off by the {' and '.join(S['cut_off'])} edge of their box because the shot is framed close: "
         f"draw {them} cut off at exactly the same place. Do not shrink {them} or move {them} to show the whole body." if S.get("cut_off") else ""),
        f"The mannequins have no hair: draw {their} hair as described for each drawing.",
        " ".join(f"Drawing {k + 1}: {x}" + (" " + (D.get("notes") or {}).get(c["name"], "")).rstrip()
                 for k, (x, c) in enumerate(zip(S["says"], S["cells"]))),
        "Keep a clear empty gap between the drawings (they never touch or overlap). The sheet has the same proportions and layout as image 2.",
        "No ground line, no shadows. " + GREEN,
    ]
    return " ".join(x for x in parts if x)


CLEAN_LONG = 3504   # なぞらせるときに渡す下書きの紙の長い辺（celkit/draw.py の NB3_LONG と同じ）


def clean_prompt(D: dict, S: dict) -> str:
    """Nano Banana 3 に、了承した下書きの紙を 4K でなぞらせる文（celkit/draw.py の nb3_clean_prompt と同じ考え: 割りを変えない）"""
    n, per = len(S["cells"]), S["per_row"]
    lay = ("in " + str(len(per)) + " rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per)) + "), read left to right, top row first"
           if len(per) > 1 else "in one row, read left to right")
    return " ".join(x for x in [
        f"Image 1 is a finished sheet of {n} KEY DRAWINGS of ONE hand-drawn anime cel animation of {D['who']} ({act_of(D, S['cut'])}), {lay}; "
        "it is low resolution and a little blurry. Image 2 is the model sheet of the same character.",
        f"Make the clean high-resolution final version of image 1. TRACE it exactly: the same {n} drawings in exactly the same places "
        "on the sheet, at exactly the same size.",
        "In every drawing keep exactly the same pose as in image 1: the head and its turn, the face and its expression, the hair, "
        "the clothes and everything that trails, the arms, the hands and the fingers, the legs and the shoes stay at exactly the same "
        "position, size and angle as in image 1.",
        f"Do not turn, move or resize anything: the differences between the drawings are the poses of {act_of(D, S['cut'])} "
        "and must not change.",
        "Only improve the drawing quality so that every drawing is crisp: clean thin even ink lines, flat cel colours with one shadow tone, "
        "well-drawn faces and hands, with exactly the design, details and colours of image 2.",
        D.get("clean_prompt", ""),
        "Pure flat green #00FF00 background everywhere between the drawings, no text, no frames, no grid lines, no shadows on the ground, "
        "and keep the clear green gaps between the drawings. The sheet has the same proportions and layout as image 1.",
    ] if x)


def clean_sheet(art: Path, D: dict, S: dict, raw: Path, big_out: Path, before: Before) -> dict:
    """了承した下書き（raw）を CLEAN_LONG にのばして、設定画と一緒に Nano Banana 3 に渡し、4K でなぞらせる"""
    from . import nb3 as NB3
    im = Image.open(raw).convert("RGB")
    w, h = im.size
    size = (CLEAN_LONG, round(CLEAN_LONG * h / w)) if w >= h else (round(CLEAN_LONG * w / h), CLEAN_LONG)
    big = im.resize(size, Image.LANCZOS)
    sheet_in = raw.with_name(raw.stem + "_nb3in.png")
    big.save(sheet_in)
    prompt = clean_prompt(D, S)
    ims, usage = NB3.generate(prompt, [NB3.png_bytes(big), (art / D["model"]).read_bytes()], size="4K", aspect=S["aspect"],
                              thinking=NB3_THINKING)
    before.image(ims[0].convert("RGB"), big_out,
                 prompt + f"\n\nimages: {sheet_in.relative_to(art)} | {D['model']}\nmodel: {NB3.MODEL}, image_size 4K, aspect {S['aspect']}, "
                 f"thinking {NB3_THINKING}\nusage: {json.dumps(usage, ensure_ascii=False)}\n")
    return usage


def compare_sheets(S: dict, a: Path, b: Path) -> list[dict]:
    """下書きと清書の紙を、ます目ごとに比べる（絵の形の重なりと、重心のずれ。背の高さに対して）。清書で割りが変わっていないかを見る"""
    from .draw import _not_green
    SW, SH = S["size"]
    ms = []
    for p in (a, b):
        im = np.array(Image.open(p).convert("RGB").resize((SW, SH), Image.LANCZOS))
        ms.append(_not_green(im) > 0)
    out = []
    for c in S["cells"]:
        ys, xs = slice(c["y"], c["y"] + c["h"]), slice(c["x"], c["x"] + c["w"])
        A, B = ms[0][ys, xs], ms[1][ys, xs]
        if not A.any() or not B.any():
            out.append({"name": c["name"], "iou": 0.0})
            continue
        ay, ax = np.nonzero(A)
        by, bx = np.nonzero(B)
        hgt = max(1, ay.max() - ay.min())
        out.append({"name": c["name"], "iou": round(float((A & B).sum() / (A | B).sum()), 3),
                    "dx": round(float(bx.mean() - ax.mean()) / hgt, 3), "dy": round(float(by.mean() - ay.mean()) / hgt, 3),
                    "h": round(float((by.max() - by.min()) / hgt), 3)})
    return out


def raw_sheet(art: Path, name: str, what: str) -> Path:
    """描けた紙の置き場所。what は 原画なら「<紙>_keys」、中割りなら「<原画>-<原画>_ib_4k」"""
    return art / "src" / "draw" / "raw" / f"{name}_{what}.png"


def misfit(S: dict, raw: Path) -> str:
    """描けた紙の縦横比が、下絵の紙と違うか（違えば、わけの文）。違う紙を下絵の大きさにのばすと、絵がゆがみ、ます目からもずれる"""
    w, h = open_image(raw).size
    if abs(off_by((w, h), S["size"])) <= 0.03:
        return ""
    return (f"描けた紙 {raw} は {w}×{h} で、いまの下絵の紙（{S['aspect']}）と縦横比が違うので、置きませんでした"
            "（のばして合わせると、絵がゆがみます。もう置いてある絵は、そのままです）。\n"
            "    描いたあとでカメラや人形を変えて、下絵の紙の並びが変わったときも、こうなります。"
            f"置き直すなら、いまの下絵の紙を渡して、縦横比 {S['aspect']} で描き直してください。\n"
            f"    {S['aspect']} を選べない道具なら、{OTHER_ASPECTS}て、下絵の紙から作り直します（描けた紙に余白を足して縦横比だけを合わせると、ます目からずれます）")


def no_redo(redo) -> None:
    """--place と一緒に書いた --redo は使わない（名前は、先に確かめておく）"""
    if redo:
        print(f"  --redo は、描き直すときの指定です。--place は、置ける紙を全部置きます（{'・'.join(redo)} だけを置くなら --only {' '.join(redo)}）")


OTHER_ASPECTS = 'previz の draw に、選べる比を "aspects": ["1:1", "4:3", "3:2", "16:9"] のように書い'


def tell_wide(sheets: dict, D: dict) -> None:
    """21:9 の下絵の紙ができたとき、選べない道具のための書き方を 1 行"""
    wide = [k for k, S in sheets.items() if S["aspect"] == "21:9"]
    if wide and not D.get("aspects"):
        print(f"  {'・'.join(wide)} の紙は 21:9 です。描かせる道具で 21:9 を選べないときは、{OTHER_ASPECTS}て、もう一度動かすと、その中で組み直します")


STRETCH = 0.06         # 絵と絵の間の幅が、下絵の紙とこれより違えば、並びがずれた紙とみる（仕上がった作品の 71 枚は、どれも 0.015 まで）


def out_of_step(S: dict, info: dict) -> str:
    """描けた紙の絵の並びが下絵の紙とずれて、1 つのます目に 2 人入り、ほかのます目が空か（そうなら、わけの文）。
    余白を足して縦横比だけを合わせた紙や、絵の数・間の幅が違う紙。そのまま置くと、1 コマに 2 人写る。info: cut_cells の返した物"""
    if not info["two"] or not info["none"]:
        return ""
    return (f"描けた紙の絵の並びが、下絵の紙とずれています（2 人ぶん入ったます目: {'・'.join(info['two'])}、空のます目: {'・'.join(info['none'])}）。"
            "置くと 1 コマに 2 人写るので、置きませんでした（もう置いてある絵は、そのままです）。\n" + _step_why(S))


def off_pitch(out: Path, S: dict, got: list) -> str:
    """はしのます目へ行くほど、絵が人形から横へずれていくか（そうなら、知らせの文。置くのは止めない）。got: cut_cells の返した物"""
    P = []
    for c, canvas, drawn in got:
        if canvas is not None:
            ax, bx = np.nonzero(doll_mask(out, S, c))[1], np.nonzero(drawn)[1]
            P.append((c["x"], (bx.mean() - ax.mean()) * S["scale"]))
    at, off = np.array(P, float).reshape(-1, 2).T
    cols = len(set(at))                                # 1 列では分からない。2 列なら、どの段でも同じ向きにずれているかで見る
    if cols < 2 or len(P) < (3 if cols > 2 else 4):
        return ""
    k = float(np.polyfit(at, off, 1)[0])
    if abs(k) <= STRETCH or np.ptp(off) < 0.2 * S["cells"][0]["w"] or abs(np.corrcoef(at, off)[0, 1]) < 0.9:
        return ""
    return f"描けた紙の絵の並びが、下絵の紙とずれています（絵と絵の間の幅が {1 + k:.2f} 倍）。置いた絵は、はしのます目ほど人形から横へずれています。\n" + _step_why(S)


def _step_why(S: dict) -> str:
    return ("    まわりに余白を足して縦横比だけを合わせた紙や、絵の数・間の幅が下絵と違う紙は、こうなります。"
            f"いまの下絵の紙と同じ並びで、縦横比 {S['aspect']} で描き直してください。{S['aspect']} を選べない道具なら、{OTHER_ASPECTS}て、下絵の紙から作り直します")


def tell_yet(yet: list, how: str) -> None:
    """まだない紙と、その置き場所を知らせる（--place は描かない）。yet: [(紙の名前, 縦横比, 置き場所)]"""
    if yet:
        print(f"  描けた紙がまだありません（--place は描きません）。渡す絵と文は {how} --nb3 --dry で出ます。描けた紙を、この名前で置いてください（{JPG_NOTE}）:\n"
              + "\n".join(f"    {p}（{n}、縦横比 {a}）" for n, a, p in yet))


def sheet_text(rows: list, n: int) -> str:
    """露出の表の文。rows: [(コマ, 絵の名前)]（コマの順）、n: カットの長さ（コマ）"""
    out = [f"- {rows[0][0]}"] if rows[0][0] > 0 else []
    return ", ".join(out + [f"{nm} {b - a}" for (a, nm), (b, _) in zip(rows, [*rows[1:], (n, "")])])


def film_layers(cfg: dict, over: list, seq: dict, file: str, name: str, path: Path) -> dict:
    """`celkit film` で背景に重ねるときの層を path に書く: {カット: {"frames", "layers": [{name, file, width, sheet}]}}。
    描いた絵の台紙は、プリビズの枠よりまわりへ広いので（overscan）、その倍率を層の幅にすると、プリビズと同じ所・同じ大きさに出る"""
    fps, W = int(cfg.get("fps", 24)), cfg.get("size", [1920, 1080])[0]
    res = {}
    for c in cfg["cuts"]:
        rows = seq.get(c["name"])
        if rows:
            n = shot_frames(c, fps) + int(round(float(c.get("hold", 0)) * fps))
            res[c["name"]] = {"frames": n, "layers": [{"name": name, "file": file.replace("<カット>", c["name"]), "width": round(over[0] / W, 4),
                                                       "sheet": sheet_text(sorted(rows), n)}]}
    if res:
        write_json(path, res)
    return res


def undrawn(art: Path, out: Path, name: str, rows: list) -> list:
    """絵の並び rows（douga_seq の 1 カット分）のうち、まだない絵: [(コマ, 名前), …]。
    中割りは、下絵の紙を作った間だけを数える（中割りを描かない作品もある）"""
    ends = [nm for _, nm in rows if re.search(r"k\d+$", nm)]
    begun, a = set(), None
    for _, nm in rows:
        if nm in ends:
            a = nm
        elif a and a != ends[-1] and (out / "inbetween" / f"{a}-{ends[ends.index(a) + 1]}_sheet.json").exists():
            begun.add(nm)
    return [(i, nm) for i, nm in rows if (nm in ends or nm in begun) and not (art / "src" / "draw" / f"{name}_{nm}.png").exists()]


def tell_undrawn(art: Path, out: Path, name: str, cut: str, rows: list, n: int, first: str = "背景だけ") -> str:
    """まだない絵があるまま、カット cut（n コマ）を書き出すときの知らせ（そろっていれば空）。first: 1 枚目の絵が出るまでに写る物"""
    lost = undrawn(art, out, name, rows)
    if not lost:
        return ""
    head = min((i for i, nm in rows if (art / "src" / "draw" / f"{name}_{nm}.png").exists()), default=n)      # 絵が出はじめるコマ
    keys_first = sorted(lost, key=lambda r: not re.search(r"k\d+$", r[1]))      # 先に要るのは原画。中割りの名前にうもれさせない
    names = "・".join(f"{name}_{nm}.png" for _, nm in keys_first[:6]) + ("、ほか" if len(lost) > 6 else "")
    late = head > lost[0][0]                           # いちばん前の絵がない
    return (f"{cut}: まだない絵が {len(lost)} 枚あります（art/src/draw/ の {names}）。"
            + (f"コマ {lost[0][0]}〜{head - 1} は{first}になります" if late else "")
            + ("" if late and all(i < head for i, _ in lost) else ("。ほかは、" if late else "") + "次の絵が出るまで、前の絵のまま写します"))


def tell_film(art: Path, out: Path, cfg: dict, name: str, seq: dict | None = None) -> None:
    """描いて置いた絵（原画と中割り。seq は douga_seq の並び）を film で重ねる層を書いて、知らせる（previz --edit でつなぐ場面では、要らない）"""
    from .previz_bg import douga_seq
    if cfg.get("edit"):
        return
    seq = {k: [r for r in v if (art / "src" / "draw" / f"{name}_{r[1]}.png").exists()] for k, v in (douga_seq(cfg, out) if seq is None else seq).items()}
    over = read_kept(out / "keys" / "keys.json", KEYS_FIRST, need=("over",))["over"]
    p = out / "film_layer.json"
    got = film_layers(cfg, over, seq, f"src/draw/{name}_{{}}.png", name, p)
    if got:
        print(f"  背景に重ねるとき（celkit film）は、art.json の film のカットの layers に、次の層を足す（{p} にも書いた）:")
        for k, v in got.items():
            print(f"    {k}（{v['frames']} コマ）: {json.dumps(v['layers'][0], ensure_ascii=False)}")


RIM = 8           # 線の外がわを見る幅（描けた紙の px）。4K の紙の線は、6 px ほどかけて地の緑にとける


def soft_rim(img: np.ndarray, m0: np.ndarray, mk: np.ndarray, bg: np.ndarray, box: tuple, size: tuple) -> tuple[np.ndarray, int]:
    """絵 mk（紙 img の中の box）を、まわり P px ぶん広く、線が緑にとけていくふちごと写した絵と、P。box が size（台紙の px）になる倍率で写す。
    mk（緑みの弱い所）で切っただけでは、線のふちの半分まざった画素が落ちて、等倍で見せるとふちが階段になる。
    - ふちに入れるのは、RIM px 以内に地の緑がある所と、髪の房の間のような狭いすきまだけ（足もとに描かれた影や、くすんだ緑の広がりは入れない）。ほかの絵とごみ（m0 の残り）のまわりも入れない
    - 地の緑 bg が #00FF00 からずれている紙は、まざっている分だけ #00FF00 へ寄せる（寄せないと、ふちに色の薄い輪が残る）"""
    import cv2
    bx0, by0, bx1, by1 = box
    ux, uy = (bx1 - bx0) / size[0], (by1 - by0) / size[1]             # 台紙の 1 px が、紙の何 px か
    P = math.ceil(RIM / min(ux, uy)) + 1
    mx, my = math.ceil(P * ux) + 2, math.ceil(P * uy) + 2
    H, W = by1 - by0 + 2 * my, bx1 - bx0 + 2 * mx
    a0, b0, a1, b1 = max(0, bx0 - mx), max(0, by0 - my), min(img.shape[1], bx1 + mx), min(img.shape[0], by1 + my)
    on = np.s_[b0 - by0 + my : b1 - by0 + my, a0 - bx0 + mx : a1 - bx0 + mx]
    green = np.array([0, 255, 0], np.float32)
    f, me, other = np.full((H, W, 3), green, np.float32), np.zeros((H, W), np.uint8), np.zeros((H, W), np.uint8)
    f[on], me[on] = img[b0:b1, a0:a1], mk[b0:b1, a0:a1]
    other[on] = (m0[b0:b1, a0:a1] > 0) & ~mk[b0:b1, a0:a1]
    mix = np.clip((f[..., 1] - np.maximum(f[..., 0], f[..., 2])) / max(1.0, float(bg[1] - max(bg[0], bg[2]))), 0, 1)
    q = np.ones((2 * RIM + 1,) * 2, np.uint8)
    slit = cv2.morphologyEx(me, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, q.shape)) > 0      # 狭いすきま: 両側の線がまざって、地の緑まで明るくならない
    rim = (cv2.dilate(me, q) > 0) & ((cv2.dilate((mix > 0.85).astype(np.uint8), q) > 0) | slit) & (cv2.dilate(other, np.ones((5, 5), np.uint8)) == 0)
    f = np.where((me > 0)[..., None], f, np.where(rim[..., None], f + mix[..., None] * (green - bg), green))
    wide = Image.fromarray(np.clip(f, 0, 255).round().astype(np.uint8)).resize(
        (size[0] + 2 * P, size[1] + 2 * P), Image.HAMMING if ux > 1 else Image.LANCZOS,
        box=(mx - P * ux, my - P * uy, W - mx + P * ux, H - my + P * uy))
    return np.asarray(wide), P


def cut_cells(S: dict, raw: Path, info: dict | None = None) -> list:
    """描けた紙を 1 枚ずつ切り分け、プリビズの枠（まわりを広げた台紙）の窓の位置に戻す。[(ます目, 台紙の絵 か None, 描けた所)]。
    info に、2 人ぶん入ったます目（two）と、空のます目（none）の名前を入れて返す"""
    import cv2
    from .draw import _not_green
    img = np.array(open_image(raw).convert("RGB"))
    hd, wd = img.shape[:2]
    rx, ry = wd / S["size"][0], hd / S["size"][1]
    m0 = (_not_green(img) > 0).astype(np.uint8)
    m = cv2.morphologyEx(m0, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))   # 小さなごみと、絵どうしの細いつながりを切る
    nlab, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    cells = S["cells"]
    rects = [(c["x"] * rx, c["y"] * ry, (c["x"] + c["w"]) * rx, (c["y"] + c["h"]) * ry) for c in cells]
    owner = np.full(nlab, -1)
    for L in range(1, nlab):
        if st[L, cv2.CC_STAT_AREA] < 0.00002 * wd * hd:
            continue
        x, y = cen[L]
        inside = [k for k, (a, b, c2, d) in enumerate(rects) if a <= x < c2 and b <= y < d]
        owner[L] = inside[0] if inside else int(np.argmin([math.hypot(x - (a + c2) / 2, y - (b + d) / 2) for a, b, c2, d in rects]))
    if info is not None:                               # 人ひとりぶんの大きさのかたまりが、ます目ごとにいくつあるか
        area = [sorted((int(st[L, cv2.CC_STAT_AREA]) for L in np.nonzero(owner == k)[0]), reverse=True) for k in range(len(cells))]
        one = float(np.median([a[0] for a in area if a] or [0]))
        info.update(two=[c["name"] for c, a in zip(cells, area) if sum(v >= 0.4 * one for v in a) >= 2], none=[c["name"] for c, a in zip(cells, area) if not a])
    # 開いたときに消えた細い所（ひも・髪の先・ふち）と、ごみとして外した小さなかけら。絵につながっていれば戻す
    thin = (m0 > 0) & ~np.isin(lab, np.nonzero(owner >= 0)[0])
    Wo, Ho = S["over"]
    x0, y0, s = S["box"][0], S["box"][1], S["scale"]
    few = img[::4, ::4].reshape(-1, 3).astype(np.float32)
    few = few[few[:, 1] - np.maximum(few[:, 0], few[:, 2]) > 100]
    bg = np.median(few, axis=0) if len(few) else np.array([0, 255, 0], np.float32)       # この紙の、地の緑
    res = []
    for k, c in enumerate(cells):
        mk = np.isin(lab, np.nonzero(owner == k)[0]) if (owner == k).any() else np.zeros_like(m, bool)
        if not mk.any():
            res.append((c, None, None))
            continue
        # 細い所を戻す: 「この絵 ＋ 消えた細い所」のうち、この絵につながる所だけ。ほかの絵の太い所には入らない
        _, lab2 = cv2.connectedComponents((mk | thin).astype(np.uint8), connectivity=8)
        mk = np.isin(lab2, np.unique(lab2[mk]))
        ys, xs = np.nonzero(mk)
        bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        crop, cm = img[by0:by1, bx0:bx1].copy(), mk[by0:by1, bx0:bx1]
        kx, ky = 1 / (rx * s), 1 / (ry * s)
        nw, nh = max(1, round((bx1 - bx0) * kx)), max(1, round((by1 - by0) * ky))
        crop = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA if kx < 1 else cv2.INTER_LANCZOS4)
        # 拡大で 1 画素幅の斜めのつながり（ひもの先など）が切れないよう、しきい値は半分より低くする
        cmr = cv2.resize(cm.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_LINEAR) > 63
        X0, Y0 = round(x0 + (bx0 / rx - c["x"]) / s), round(y0 + (by0 / ry - c["y"]) / s)
        canvas = np.zeros((Ho, Wo, 3), np.uint8)
        canvas[:] = (0, 255, 0)
        drawn = np.zeros((Ho, Wo), bool)
        wide, P = soft_rim(img, m0, mk, bg, (bx0, by0, bx1, by1), (nw, nh))
        a0, b0, a1, b1 = max(0, X0 - P), max(0, Y0 - P), min(Wo, X0 + nw + P), min(Ho, Y0 + nh + P)
        if a1 > a0 and b1 > b0:
            canvas[b0:b1, a0:a1] = wide[b0 - Y0 + P : b1 - Y0 + P, a0 - X0 + P : a1 - X0 + P]
        # 絵の中（型の内がわ）は、紙からじかに写す
        a0, b0, a1, b1 = max(0, X0), max(0, Y0), min(Wo, X0 + nw), min(Ho, Y0 + nh)
        sub_m = cmr[b0 - Y0 : b1 - Y0, a0 - X0 : a1 - X0]
        canvas[b0:b1, a0:a1][sub_m] = crop[b0 - Y0 : b1 - Y0, a0 - X0 : a1 - X0][sub_m]
        drawn[b0:b1, a0:a1] = sub_m
        res.append((c, canvas, drawn))
    return res


def doll_mask(out: Path, S: dict, c: dict) -> np.ndarray:
    """ます目の人形（色分けして写した絵）の形"""
    p = out / (c.get("doll") or f"keys/{S['cut']}_{c['i']:04d}.png")
    m = np.array(Image.open(p).getchannel("A")) > 16
    dx, dy = c.get("doll_fix", [0, 0])   # 中割りの紙のはしの原画: 直す前の下絵の人形を、置いた原画と同じだけ動かす（tb_fix）
    return shift_canvas(m, dx, dy, False)


def measure(doll: np.ndarray, drawn: np.ndarray) -> dict:
    """人形と描けた絵の比べ: cover（人形のうち描けた絵が重なる割合）、spill（描けた絵のうち人形から 5% より外。髪を含む）、
    dx・dy（重心のずれ）、h（背の高さの比）。どれも人形の背の高さに対して"""
    import cv2
    dy, dx = np.nonzero(doll)
    dh = max(1, dy.max() - dy.min())
    dil = cv2.dilate(doll.astype(np.uint8), np.ones((max(3, int(dh * 0.05)),) * 2, np.uint8)) > 0
    py, px = np.nonzero(drawn)
    return {"cover": round(float((doll & drawn).sum() / doll.sum()), 3),
            "spill": round(float((drawn & ~dil).sum() / max(1, drawn.sum())), 3),
            "dx": round(float(px.mean() - dx.mean()) / dh, 3), "dy": round(float(py.mean() - dy.mean()) / dh, 3),
            "h": round(float((py.max() - py.min()) / dh), 3)}


def off_doll(r: dict) -> str:
    """置いた絵の記録 r（measure の数）が、人形から大きくずれているときの、わけの文（ずれていなければ空）"""
    if not r["ok"]:
        return r.get("why", "")
    if r["cover"] < 0.7 or abs(r["dx"]) > 0.08 or abs(r["dy"]) > 0.08:
        return f"人形との重なり {r['cover']:.2f}、ずれ 横 {r['dx']:+.2f} 縦 {r['dy']:+.2f}（背の高さに対して）"
    return ""


def tell_off(art: Path, out: Path, name: str, used) -> None:
    """--edit: 画面に出る絵（used。<カット>k02 など）に、置いたとき人形から大きくずれていた絵があれば、もう一度知らせる。置いたあとに描き直した絵は言わない"""
    rows = {}
    for d in ("keys", "inbetween"):
        p = out / d / "placed.json"
        for v in read_kept(p).values():
            for r in v if isinstance(v, list) else (v.get("figs") or []) if isinstance(v, dict) else []:
                f = art / "src" / "draw" / f"{name}_{r.get('name')}.png"
                if r.get("ok") and r.get("name") in used and f.exists() and "cover" in r and off_doll(r) \
                        and (print_of([f]) == r["print"] if "print" in r else f.stat().st_mtime <= p.stat().st_mtime + 2):
                    rows[r["name"]] = r
    if rows:
        top = sorted(rows.values(), key=lambda r: r["cover"] - 2 * max(abs(r["dx"]), abs(r["dy"])))
        print(f"  ⚠ 置いたときに、人形から大きくずれていた絵を、{len(top)} 枚使っています（ずれは、背の高さに対して）:\n"
              + "\n".join(f"      {r['name']}: 重なり {r['cover']:.2f}、ずれ 横 {r['dx']:+.2f} 縦 {r['dy']:+.2f}" + (f"、絵の高さは人形の {r['h']:.2f} 倍" if abs(r.get("h", 1) - 1) > 0.1 else "") for r in top[:8])
              + (f"\n      ほか {len(top) - 8} 枚" if len(top) > 8 else "")
              + "\n    動かして、となりの絵と、人の大きさ・位置・足もとがそろっているかを見てください（髪や服で大きくなっただけなら、このままで構いません）。そろわなければ、その紙を描き直します")


def place(art: Path, out: Path, S: dict, raw: Path, name: str, before: Before | None = None) -> list[dict] | str:
    """描けた原画の紙を切り分けて、art/src/draw/<name>_<ます目>.png に置き、人形との重なりを測る。並びがずれた紙は置かずに、わけの文を返す"""
    before, info = before or Before(art), {}
    got = cut_cells(S, raw, info)
    why = out_of_step(S, info)
    if why:
        return why
    dd = art / "src" / "draw"
    dd.mkdir(parents=True, exist_ok=True)
    res = []
    for c, canvas, drawn in got:
        if canvas is None:
            res.append({"name": c["name"], "ok": False, "why": "描けていない"})
            continue
        f = dd / f"{name}_{c['name']}.png"
        dx, dy = c.get("fix", [0, 0])   # 下絵の写しのずれ（tb_fix）。人形と比べるのは動かす前（下絵と同じ所）
        before.image(Image.fromarray(shift_canvas(canvas, dx, dy, (0, 255, 0))), f)
        res.append({"name": c["name"], "ok": True, "file": f.name, "print": print_of([f]), **({"fix": [dx, dy]} if dx or dy else {}),
                    **measure(doll_mask(out, S, c), drawn)})
    slide = off_pitch(out, S, got)
    if slide:
        print(f"  ⚠ {S.get('sheet', S['cut'])}: {slide}")
    return res


def check_sheet(art: Path, out: Path, S: dict, name: str, path: Path | None = None) -> Path:
    """見直しの紙: 描けた絵に、人形のふち（赤）とプリビズの枠（灰色）を重ねて、下絵の紙と同じ並びに置く"""
    import cv2
    kd = out / "keys"
    x0, y0, x1, y1 = S["box"]
    ox, oy = S["offset"]
    W, H = S["frame"]
    s = S["scale"]
    SW, SH = S["size"]
    sheet = np.full((SH, SW, 3), 255, np.uint8)
    for c in S["cells"]:
        f = art / "src" / "draw" / f"{name}_{c['name']}.png"
        if not f.exists():
            continue
        dx, dy = c.get("fix", [0, 0])   # 置いた原画は下絵のずれの分だけ動かしてあるので、戻して人形のふちと重ねる
        im = shift_canvas(np.array(Image.open(f).convert("RGB")), -dx, -dy, (0, 255, 0))[y0:y1, x0:x1]
        g = (im[..., 1].astype(int) - np.maximum(im[..., 0], im[..., 2]).astype(int)) > 40
        im[g] = 255
        doll = doll_mask(out, S, c)[y0:y1, x0:x1].astype(np.uint8)
        cs, _ = cv2.findContours(doll, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(im, cs, -1, (230, 30, 60), max(2, (y1 - y0) // 300))
        cv2.rectangle(im, (round(ox - x0), round(oy - y0)), (round(ox + W - x0), round(oy + H - y0)), (150, 150, 150), max(2, (y1 - y0) // 400))
        im = cv2.resize(im, (c["w"], c["h"]), interpolation=cv2.INTER_AREA)
        sheet[c["y"] : c["y"] + c["h"], c["x"] : c["x"] + c["w"]] = im
    p = path or kd / f"{S.get('sheet', S['cut'])}_check.png"
    lab = Image.fromarray(sheet)
    d = ImageDraw.Draw(lab)
    for c in S["cells"]:
        name_tag(d, c["x"] + 4, c["y"] + 2, f"{c['name']}  {c.get('tc', c['t']):.2f}s", c["w"] * (1 + GUTTER * 0.7), max(14, SH // 40))
    lab.save(p)
    return p


def seq_movie(art: Path, out: Path, cfg: dict, seq: dict, name: str, mp4: Path, scale: float = 0.5,
              bg=None, fg=None, labels: bool = True, clicks_on: bool = True) -> Path | None:
    """描いた絵だけで動かした下見（次の絵までは前の絵のまま）。拍の点と音つき。絵のないカットは人形のまま。
    seq: {カット: [(カットの中のコマ, 絵の名前), …]}（絵は art/src/draw/<name>_<絵の名前>.png、まわりを広げた台紙）
    bg: (カット, コマ) → 背景の絵（Path か None）。あれば、絵の緑を抜いて背景に重ねる。labels・clicks_on で字と音を消せる
    fg: (カット, コマ) → 人物より手前の物の絵（透明度つきの Path か None）。あれば、描いた絵の上に重ねる"""
    from .previz import _beat_times, _clicks
    from .render import write_movie
    fps = int(cfg.get("fps", 24))
    ox, oy = read_kept(out / "keys" / "keys.json", KEYS_FIRST, need=("offset",))["offset"]
    beats = read_kept(out / "beats.json")
    tmp = mp4.with_name("_" + mp4.stem)
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    W, H = cfg.get("size", [1920, 1080])
    w, h = int(round(W * scale / 2) * 2), int(round(H * scale / 2) * 2)
    font = _font(max(12, h // 30))
    bt = beats.get("times") or []
    idx, clicks, t0 = 0, [], 0.0
    for cut in cfg["cuts"]:
        have = sorted((i, nm) for i, nm in seq.get(cut["name"], []) if (art / "src" / "draw" / f"{name}_{nm}.png").exists())
        n = shot_frames(cut, fps)
        hold = int(round(float(cut.get("hold", 0)) * fps))
        cache, pcache, fcache = {}, {}, {}
        if have and (note := tell_undrawn(art, out, name, cut["name"], seq[cut["name"]], n, "プリビズの人形")):
            print(f"  {note}")
        dolls = [out / cut["name"] / f"{i:04d}.png" for i in range(n)]
        if not have or have[0][0] > 0:                 # 描いた絵がまだない所は、プリビズの人形のコマを見せる
            must_have(dolls[: have[0][0]] if have else dolls, f"{cut['name']} のプリビズのコマ", "先に python -m celkit previz <場面> を動かしてください")
        step = Steps(cut["name"], n + hold)
        for i in range(n + hold):
            step(i)
            ii = min(i, n - 1)
            ks = [x for x in have if x[0] <= ii]
            if ks:
                nm = ks[-1][1]
                if nm not in cache:
                    im = np.array(Image.open(art / "src" / "draw" / f"{name}_{nm}.png").convert("RGB"))[round(oy) : round(oy) + H, round(ox) : round(ox) + W]
                    g = (im[..., 1].astype(int) - np.maximum(im[..., 0], im[..., 2]).astype(int)) > 40
                    if bg is None:
                        im[g] = 236
                        cache[nm] = Image.fromarray(im).resize((w, h), Image.LANCZOS)
                    else:   # 緑を抜く（ふちは、まざり具合で透かす）
                        from .greenkey import key_green
                        im, a, _ = key_green(im)
                        cache[nm] = (im, a[..., None])
                plate = bg(cut["name"], ii) if bg is not None else None
                if bg is not None and plate is not None:
                    im, a = cache[nm]
                    if plate not in pcache:
                        pcache.clear()
                        pcache[plate] = np.array(Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32)
                    comp = pcache[plate] * (1 - a) + im * a
                    fp = fg(cut["name"], ii) if fg is not None else None
                    if fp is not None:   # 人物より手前の物（太鼓など）を上に重ねる
                        if fp not in fcache:
                            fcache.clear()
                            f4 = np.array(Image.open(fp).convert("RGBA").resize((W, H), Image.LANCZOS)).astype(np.float32)
                            fcache[fp] = (f4[..., :3], f4[..., 3:] / 255)
                        frgb, fa = fcache[fp]
                        comp = comp * (1 - fa) + frgb * fa
                    fr = Image.fromarray(comp.astype(np.uint8)).resize((w, h), Image.LANCZOS)
                elif bg is not None:
                    im, a = cache[nm]
                    fr = Image.fromarray((236 * (1 - a) + im * a).astype(np.uint8)).resize((w, h), Image.LANCZOS)
                else:
                    fr = cache[nm].copy()
                lab = f"{cut['name']}  {nm}"
            else:
                fr = Image.open(dolls[min(ii, len(dolls) - 1)]).convert("RGB").resize((w, h), Image.LANCZOS)
                lab = f"{cut['name']}  previz"
            t = cut["from"] + ii / fps
            d = ImageDraw.Draw(fr)
            if labels:
                d.text((10, 8), lab + ("  hold" if i >= n else ""), fill=(0, 0, 0), font=font)
            if labels and i < n and any(abs(t - b) < 0.5 / fps for b in bt):
                d.ellipse((w - 40, 12, w - 16, 36), fill=(230, 40, 40))
            fr.save(tmp / f"{idx:05d}.png")
            idx += 1
        clicks += [t0 + b - cut["from"] for b in bt if cut["from"] - 1e-6 <= b < cut["to"] - 1e-6]
        t0 += (n + hold) / fps
    wav = tmp / "clicks.wav"
    _clicks(wav, clicks, t0)
    snd = ["-i", str(wav)] if clicks_on else []
    try:
        write_movie(["-framerate", fps, "-i", tmp / "%05d.png", *snd, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                     *(["-c:a", "aac"] if clicks_on else [])], mp4)
    except SystemExit as e:                            # 絵はできているので、下見が書けなくても止めない
        print(f"  下見の書き出しに失敗: {e}")
        return None
    shutil.rmtree(tmp)
    return mp4


def genga_movie(art: Path, out: Path, cfg: dict, sheets: dict, name: str) -> Path | None:
    """原画撮: 原画だけで動かした下見"""
    seq = {k: [(c["i"], c["name"]) for c in S["cells"]] for k, S in sheets.items()}
    return seq_movie(art, out, cfg, seq, name, out / "keys" / "genga.mp4")


def doll_files(kd: Path, cut: str, idx) -> list[Path]:
    """人形の写し（原画は keys/、中割りは inbetween/）のファイル"""
    return [kd / f"{cut}_{i:04d}.png" for i in idx]


def doll_sigs(art: Path, cfg: dict) -> dict:
    """人形の写しを決めるもの（カットごと。人と動きの FBX は中身も見る）。これが同じなら、前に写した人形を使う"""
    from .previz import person, props_of
    who = person(art, cfg)
    fbx = {k: print_of([who[k]]) for k in ("character", "motion") if who[k] and "doll" not in who}
    how = {k: cfg[k] for k in ("fps", "grid", "overscan", "motion_loop", "floor") if k in cfg}
    return {c["name"]: {"camera": c["camera"], "to_camera": c.get("to_camera"), "from": c["from"], "to": c["to"],
                        **({"camera_until": c["camera_until"]} if "camera_until" in c else {}),
                        **({"fbx": fbx} if fbx else {}), **({k: who[k] for k in ("doll", "steps") if k in who}), **({"props": props_of(cfg)} if cfg.get("props") else {}), "how": how} for c in cfg["cuts"]}


def same_doll(saved: dict | None, now: dict, unseen: tuple) -> bool:
    """控え saved の人形を、そのまま使えるか。前の版の控え（how がない）は、そのとき見ていなかった項目 unseen を比べない"""
    if saved and "how" not in saved:
        now = {k: v for k, v in now.items() if k not in (*unseen, "how")}
    return saved == now


def run(scene, only=None, redo=None, nb3: bool = False, dry: bool = False, clean: bool = False, put: bool = False) -> None:
    """put（--place）: 描かずに、描けた紙（src/draw/raw/）だけを切り分けて置く"""
    from .previz import load_cfg, person, props_of, run_blender
    if put:
        nb3, clean = False, False
    scene = Path(scene)
    art = scene / "art"
    cfg = load_cfg(scene)
    if not cfg.get("keys"):
        raise SystemExit("art.json の previz に \"keys\"（カットごとの、原画を置く時刻）がありません。書き方は celkit/previz_keys.py の先頭")
    out = art / "src" / "previz"
    fps = int(cfg.get("fps", 24))
    W, H = cfg.get("size", [1920, 1080])
    groups = sheet_groups(cfg, fps)
    must_know(only, [*(g["cut"] for g in groups.values()), *groups], what="previz の keys（原画を置く時刻）")
    must_know(redo, groups, "--redo", "previz の keys（原画の紙）")
    redo = no_redo(redo) if put else redo
    if only:
        groups = {k: v for k, v in groups.items() if k in only or v["cut"] in only}
    idx = {k: v for k, v in key_indices(cfg, fps).items() if k in {g["cut"] for g in groups.values()}}
    kp = out / "keys" / "keys.json"
    meta = {"cuts": {}, **read_kept(kp, need=("cuts", "over", "offset"))}
    sig, had = doll_sigs(art, cfg), meta.get("sig") or {}
    stale = [k for k, v in idx.items()
             if [r["i"] for r in meta["cuts"].get(k, [])] != v or lacking(doll_files(kp.parent, k, v)) or not same_doll(had.get(k), sig[k], ("props",)) or meta.get("size") != [W, H]]
    print(f"[previz --keys] 原画 {sum(len(g['idx']) for g in groups.values())} 枚（" + "、".join(f"{k} {len(g['idx'])} 枚" for k, g in groups.items()) + "）")
    if stale:
        if dry and not nb3 and not put:
            print(f"  写すカット: {', '.join(stale)}（--dry なので写さない）")
            return
        job = {**person(art, cfg), "fps": fps, "size": [W, H],
               "out": str(out), "only": None, "cuts": cfg["cuts"], "grid": cfg.get("grid", 0.5),
               "keys": {k: idx[k] for k in stale}, "overscan": cfg.get("overscan", 1.6), "motion_loop": bool(cfg.get("motion_loop")),
               "props": props_of(cfg), "floor": cfg.get("floor", True)}   # 手に持つ物は原画の下絵にも写す
        had = {k: v for k, v in had.items() if k not in stale}
        if kp.exists():                            # 写しているとちゅうで止まったら、次に写し直す
            write_json(kp, {**meta, "sig": had}, indent=None)
        run_blender(job, out, "job_keys.json")
        must_have([p for k in stale for p in doll_files(kp.parent, k, idx[k])], "原画の人形の写し")
        meta = read_kept(kp, "もう一度動かしてください", need=("cuts", "over", "offset"))
        meta["sig"] = {**had, **{k: sig[k] for k in stale}}
        write_json(kp, meta, indent=None)
    beats = read_kept(out / "beats.json") or None
    sheets = build_sheets(out, meta, cfg, beats, only=set(groups))
    D = draw_of(cfg)
    name, size = D["name"], D["size"]
    if not put:
        tell_wide(sheets, D)
    if not nb3 and not put:
        for k, S in sheets.items():                    # 時刻を変えたあと、まだ描き直していない紙
            src = next((p for p in (raw_sheet(art, name, f"{k}_keys_4k"), raw_sheet(art, name, f"{k}_keys")) if p.exists()), None)
            why = old_times(S, src) if src else ""
            if why:
                print(f"  ⚠ {k}: {why}（--keys --nb3 --dry で、渡す絵と文が出ます。API で描かせるなら --keys --nb3 --redo {k}）")
        lp = out / "keys" / "film_layer.json"
        film_layers(cfg, meta["over"], {k: [(r["i"], f"{r['i']:04d}") for r in meta["cuts"].get(k, [])] for k in key_indices(cfg, fps)},
                    "src/previz/keys/<カット>_{}.png", name, lp)
        print(f"  絵を描かせる前に、人形のまま背景に重ねて見るなら（celkit film）、{lp} の層を film のカットに入れる\n"
              "  次は、渡す絵と文を出す（--keys --nb3 --dry。お金はかからない）→ Google Flow の Nano Banana 3 で描かせて --keys --place。API で描かせるなら --keys --nb3（お金がかかる）")
        return
    if nb3:
        need_model(art, D)
        tell_held(cfg)
    report, before, yet, wrong, down = {}, Before(art), [], [], ""      # down: Nano Banana 3 が使えなかったわけ
    for cname, S in sheets.items():
        guide = out / "keys" / f"{cname}_sheet.png"
        prev = earlier_raw(art, name, S, cfg)
        prompt = key_prompt(D, S, earlier=prev is not None)
        raw = raw_sheet(art, name, f"{cname}_keys")
        if put and not raw.exists():
            yet.append((cname, S["aspect"], raw))
            continue
        if dry:
            kit = art / "src" / "draw" / "nb3" / f"keys_{cname}"
            kit.mkdir(parents=True, exist_ok=True)
            for old in kit.glob("image*"):
                old.unlink()
            shutil.copy(art / D["model"], kit / ("image1_model" + Path(D["model"]).suffix))
            shutil.copy(guide, kit / "image2_guide.png")
            if prev is not None:
                im3 = Image.open(prev).convert("RGB")
                im3.thumbnail((2560, 2560), Image.LANCZOS)
                im3.save(kit / "image3_earlier.png")
            (kit / "prompt.txt").write_text(prompt + "\n", encoding="utf-8")
            print(f"  {cname}: 渡す絵と文 → {kit}（{in_order(kit)}。縦横比は {S['aspect']}）\n"
                  f"    Google Flow の Nano Banana 3 で描かせたら、出た絵を {raw} に置いて、--keys --place で切り分ける（{JPG_NOTE}）")
            continue
        if clean and not raw.exists():
            print(f"  {cname}: 下書きがない（先に --keys --nb3 で下書きを描いて、見せて了承をもらう）")
            continue
        if not put and (not raw.exists() or (redo and cname in redo and not clean)):
            from . import nb3 as NB3
            try:
                ims, usage = NB3.generate(prompt, [(art / D["model"]).read_bytes(), guide.read_bytes()] + ([NB3.png_bytes(Image.open(prev).convert("RGB"))] if prev else []),
                                          size=size, aspect=S["aspect"], thinking=NB3_THINKING)
            except SystemExit as e:
                down = str(e)
                break
            before.image(ims[0].convert("RGB"), raw,
                         prompt + f"\n\nimages: {D['model']} | {guide.relative_to(art)}\nmodel: {NB3.MODEL}, image_size {size}, aspect {S['aspect']}, "
                         f"thinking {NB3_THINKING}\nusage: {json.dumps(usage, ensure_ascii=False)}\n")
            old_big = raw.with_name(raw.stem + "_4k.png")
            if old_big.exists():                       # 清書は、前の下書きのもの。残すと、描き直した下書きでなく、前の清書から切り分けてしまう
                before.away(old_big)
                before.away(old_big.with_suffix(".prompt.txt"))
                print(f"  {cname}: {old_big.name} は、前の下書きの清書なので、控えへ移した（この下書きも清書するなら --clean）")
            print(f"  {cname}: 描けた {ims[0].size[0]}×{ims[0].size[1]}（{usage.get('seconds')} 秒、およそ {usage.get('dollars')} ドル）→ {raw}")
        big = raw.with_name(raw.stem + "_4k.png")
        if clean:   # 了承した下書きを 4K でなぞらせる
            if not big.exists() or (redo and cname in redo):
                from . import nb3 as NB3
                try:
                    usage = clean_sheet(art, D, S, raw, big, before)
                except SystemExit as e:
                    down = str(e)
                    break
                print(f"  {cname}: 清書 {Image.open(big).size[0]}×{Image.open(big).size[1]}（{usage.get('seconds')} 秒、およそ {usage.get('dollars')} ドル）→ {big}")
            cmp = compare_sheets(S, raw, big)
            (out / "keys" / f"{cname}_clean_compare.json").write_text(json.dumps(cmp, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {cname}: 下書きと清書の重なり " + " ".join(f"{r['name'][-3:]} {r['iou']:.2f}" for r in cmp))
            for r in cmp:
                if r["iou"] < 0.85 or abs(r.get("dx", 0)) > 0.03 or abs(r.get("dy", 0)) > 0.03:
                    print(f"    注意 {r['name']}: 清書で形が変わった（重なり {r['iou']:.2f}、ずれ 横 {r.get('dx', 0):+.3f} 縦 {r.get('dy', 0):+.3f}）")
        src = big if big.exists() else raw
        why = misfit(S, src)
        if why:
            print(f"  ⚠ {cname}: {why}")
            wrong.append(cname)
            continue
        why = old_times(S, src)
        if why:
            print(f"  ⚠ {cname}: {why}" + (f"（API で描かせるなら --keys --nb3 --redo {cname}）" if not put else ""))
            if len((S.get("drawn") or {})[print_of([src])]) != len(S["cells"]):      # 枚数が違うと、ほかの絵がます目に入る
                print("    絵の枚数が違うので、置きませんでした（もう置いてある絵は、そのままです）")
                wrong.append(cname)
                continue
        if put and src == big:
            print(f"  {cname}: 4K の清書 {big.name} から切り分けます。描き直した {raw.name} を使うなら、{big.name} をほかの所へ移してから、もう一度 --place で動かしてください")
        res = place(art, out, S, src, name, before)
        if isinstance(res, str):
            print(f"  ⚠ {cname}: {res}")
            wrong.append(cname)
            continue
        report[cname] = res
        print(f"  {cname}: {'清書' if src == big else '下書き'}から置いた {sum(r['ok'] for r in res)} / {len(res)} 枚。人形との重なり "
              + " ".join(f"{r['name'][-3:]} {r['cover']:.2f}" if r["ok"] else f"{r['name'][-3:]} なし" for r in res))
        for r in res:
            if off_doll(r):
                print(f"    注意 {r['name']}: {off_doll(r)}")
        small = tell_up(S, src, f"原画を 2 枚の紙に分けて、1 枚の紙の絵を減らしてください（keys の \"{S['cut']}@2\"）",
                        **({"fix": "動きを見る下書きなら、このままで構いません。仕上げまでに、<4K>で描き直すか、--keys --nb3 --clean で清書してください（清書は、お金がかかります）"} if src == raw else {}))
        if small:
            print(f"    {small}")
        print(f"    見直しの紙 → {check_sheet(art, out, S, name)}")
    if report:
        pj = out / "keys" / "placed.json"   # --only で一部だけ置いたときも、ほかの紙の記録は残す
        write_json(pj, {**read_kept(pj), **report})
        from .previz_bg import douga_seq
        mine = {g["cut"] for g in groups.values()} if only else None
        tell_sheets(cfg, out, mine)
        cfg, seq = each_cut(cfg, lambda c: douga_seq(cfg, out, c), mine)
        tell_film(art, out, cfg, name, seq)
        mp4 = genga_movie(art, out, cfg, load_key_sheets(cfg, out), name)
        if mp4:
            print(f"  原画撮（原画だけで動かした下見）→ {mp4}")
    tell_yet(yet, "--keys")
    more = f"置いていない紙があります: {'・'.join(wrong)}（上の ⚠）" if wrong else ""
    if down:
        from .nb3 import stop
        stop(down, more)
    if more:
        raise SystemExit(more)
