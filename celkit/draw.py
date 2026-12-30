"""絵を描かせる（原画と中割り）。

art.json の poses[] に "draw" を書くと、`python -m celkit draw <場面フォルダ>` が、まだない絵だけを画像 AI に描かせ、
変わっていない所（体など）の対応点で元の絵に重ねてから、src/draw/ に置く。途中で止まっても、同じコマンドで続きから描く。

"poses": [{
  "name": "neko", "base": "sit", "faceBox": [...],
  "cels": {"sit": "src/f2/cat_sit.png"},            // 今までどおり（手で用意した絵）
  "draw": {
    "who":  "a plump brown tabby cat sitting on a kotatsu quilt",   // 誰の絵か（指示に入る。英語）
    "crop": [x, y, w, h],          // 描かせる範囲（元の絵の px）。人物が小さい絵は、ここを大きくして描かせる。省くと全体
    "lock": [[x, y, w, h], ...],   // 重ねるときに使う、動かない所（元の絵の px）。省くと人物の全体
    "say":  {"sit": "sitting upright, looking up to the right"},   // 手で用意した絵の説明（中割りの指示に使う）
    "keys": {                      // 原画: 名前 → どう変えるか
      "look": {"from": "sit", "say": "head turned to the left, looking at the grandmother", "prompt": "（足す指示）", "face": false}
    },
    "between": [                   // 中割り: [前のポーズ, 次のポーズ, 枚数, 動く所の説明（省略可）] か {…}
      ["sit", "look", 5],
      {"from": "sit", "to": "yawn", "n": 5, "ease": "both", "blink": false, "moves": "the mouth opens halfway"}
    ]
  }
}]

中割りの置き方（アニメの「詰め」。ゆっくり動き出して、途中は速く、ゆっくり止まる）:
  ease "both"（既定）… 真ん中（1/2）→ 原画との間（1/4・3/4）→ もっと原画寄り（1/8・7/8）と、半分ずつ割って原画の近くに詰める。
                       5 枚なら 1/8・1/4・1/2・3/4・7/8。間の広さが 1:1:2:2:1:1 になり、両端がゆっくり、途中が速い。
                       偶数の枚数（2・4）は、真ん中（1/2）も描くが見せない（そこがいちばん速い所になる）。2 枚なら 1/4・3/4。
  ease "start" … ゆっくり動き出して、速いまま止まる（先詰め）: 1/8・1/4・1/2 のように前の原画の近くに詰める。
  ease "end"   … 速く動き出して、ゆっくり止まる（後詰め）: 1/2・3/4・7/8。
  ease "even"  … 等しい間で割る（2 枚なら 1/3・2/3）。
  at [0.2, 0.5, …] … 位置をじかに書く。
  blink true … 真ん中の絵で目をつむらせる（振り向きの途中の目パチ。目の向きが変わるのが自然に見える）。

中割りの名前は "前~次@位置"（位置は 1/1000。例 "sit~look@500" が真ん中、"sit~look@125" が 1/8）。
同じ位置の絵は、枚数や詰め方を変えても描き直さずに使う。
描く順: いつも、すでにある 2 枚の「真ん中」として描かせる（真ん中の指示のほうが、形がそろいやすい）。
真ん中にならない位置（"even" の 1/3 など）だけは、「1/3 の所」と指示して描かせる。

動きの紙（draw.moves）: 棒人間の下絵（場面のスクリプトで描く）どおりに、動きの絵を 1 枚の紙に並べて 1 回で描かせ、切り分けて置く。
同じ紙の絵は細部と大きさがそろう。書き方は _move_specs と docs/reference.ja.md の「動きの紙」。

描く道具は、環境変数 CELKIT_GEN（`<出力.png> "<指示>" [見本.png ...]` で 1 枚描くスクリプト）。
省くと codex-image スキルの gen.sh（Codex CLI の画像生成。ChatGPT の契約の枠で描く）を使う。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from .checks import timing
from .util import Before, art_first, half, in_order, is_num, must_know, open_image, print_of, read_json, save_image, swap_in, tell_small, write_json

GREEN = "Background: perfectly flat solid pure green #00FF00 everywhere else, no shadows on the background, no gradient, no floor, no furniture."
STYLE = ("Redraw this exact same picture of {who}: identical art style, line weight, colors, lighting and character design, "
         "the same image size and framing, and the character at exactly the same position and size.")
KEEP = "Everything that is not mentioned stays EXACTLY the same and in the same place."
EASES = ("both", "start", "end", "even")   # 中割りの詰め方
SIZE = 1536  # 描かせる絵の長い辺（px）


# ---------- 描く絵の一覧 ----------

def chart(n: int, ease: str = "both") -> tuple[list[float], list[float]]:
    """中割りの位置（見せる絵）と、描くが見せない絵（下書きの真ん中）。"""
    n = int(n)
    if n <= 0:
        return [], []
    if ease == "even":
        return [(i + 1) / (n + 1) for i in range(n)], []
    if ease == "start":
        return sorted(1 / 2 ** k for k in range(1, n + 1)), []
    if ease == "end":
        return sorted(1 - 1 / 2 ** k for k in range(1, n + 1)), []
    pos, k = [0.5], 2
    while len(pos) < n:
        pos += [1 / 2 ** k, 1 - 1 / 2 ** k]
        k += 1
    pos.sort()
    if len(pos) > n:  # 偶数の枚数: 真ん中は描くが見せない
        pos.remove(0.5)
        return pos, [0.5]
    return pos, []


def _tag(f: float) -> str:
    """中割りの位置の名前（まん中なら @500）。はしにごく近くて @000 や @1000 になる位置は、けたを足す（"start" で 11 枚から先など）"""
    for k in range(3, 16):
        n, far = round(f * 10 ** k), 1 if k == 3 else 10
        if far <= n <= 10 ** k - far:
            return f"@{n:0{k}d}"
    return f"@{f}"


def _between_specs(D: dict) -> list[dict]:
    out = []
    for b in D.get("between") or []:
        if isinstance(b, dict):
            B = dict(b)
        else:
            B = {"from": b[0], "to": b[1], "n": b[2] if len(b) > 2 else 1, "moves": b[3] if len(b) > 3 else ""}
        a, z = B["from"], B["to"]
        if "at" in B:
            shown, helpers = sorted(float(x) for x in B["at"]), []
        else:
            shown, helpers = chart(B.get("n", 1), B.get("ease", D.get("ease", "both")))
        allpos = sorted(set(shown) | set(helpers))
        out.append({"a": a, "b": z, "at": allpos, "names": [f"{a}~{z}{_tag(f)}" for f in allpos],
                    "shown": [f"{a}~{z}{_tag(f)}" for f in shown], "hint": B.get("moves", ""), "blink": bool(B.get("blink")),
                    "mid": B.get("mid", "")})
    return out


def check_draw(P: dict) -> None:
    """poses[].draw の書きまちがいを、描いたり消したりする前に知らせる"""
    D, text = P.get("draw") or {}, lambda v: isinstance(v, str) and v != ""
    texts = lambda v, n=None: isinstance(v, list) and all(map(text, v)) and n in (None, len(v))
    count = lambda v: not isinstance(v, bool) and str(v).isdigit()

    def need(ok, what, eg, v):
        if not ok:
            raise SystemExit(f"art.json の poses の {P.get('name')}: {what}は、{eg} のように書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
    need(isinstance(D, dict), "draw ", '{"keys": {...}, "between": [...]}', D)
    for k, eg in (("keys", '{"look": {"from": "sit", "say": "head turned to the left"}}'), ("say", '{"sit": "sitting upright"}'),
                  ("moves", '{"stand": {"guide": "src/stand_guide.png", "grid": [6, 2], "say": ["1 枚目の文", ...]}}'), ("cycles", '{"walk": {"count": 8, "guide": "walk"}}')):
        need(D.get(k) is None or isinstance(D[k], dict), f"draw.{k} ", eg, D.get(k))
        for n, v in (D.get(k) or {}).items() if k != "say" else ():
            need(isinstance(v, dict), f"draw.{k} の {n} ", eg, {n: v})
    eg = '["sit", "look", 5] か {"from": "sit", "to": "look", "n": 5}'
    need(D.get("between") is None or isinstance(D["between"], list) and all(isinstance(b, (list, dict)) for b in D["between"]), "draw.between ", f'[["sit", "look", 5], ...]（中割りの組を並べる。1 組だけでも、外の [ ] が要ります）', D.get("between"))
    links = []                                         # (どこに, 絵の名前)
    for i, b in enumerate(D.get("between") or [], 1):
        w = f"draw.between の {i} つ目"
        B = b if isinstance(b, dict) else dict(zip(("from", "to", "n", "moves"), b)) if len(b) <= 4 else {}
        need(text(B.get("from")) and text(B.get("to")) and (count(B.get("n", 1)) or "at" in B), w, f"{eg}（5 は枚数）", b)
        need("at" not in B or isinstance(B["at"], list) and B["at"] and all(is_num(x) and 0 < x < 1 for x in B["at"]), f"{w}の at（中割りの位置）", "[0.25, 0.5, 0.75]", B.get("at"))
        need(isinstance(B.get("moves", ""), str), f"{w}の moves（動く所の説明）", '"the mouth opens halfway"', B.get("moves"))
        need(B.get("ease", "both") in EASES, f"{w}の ease ", "・".join(EASES), B.get("ease"))
        links += [(w, B["from"]), (w, B["to"])]
    need(D.get("ease", "both") in EASES, "draw.ease ", "・".join(EASES), D.get("ease"))
    for n, M in (D.get("moves") or {}).items():
        w = f"draw.moves の {n} の "
        need(texts(M.get("say")) and M["say"], f"{w}say（1 枚ずつの文）", '["head turned right", "facing front"]', M.get("say"))
        need(M.get("names") is None or texts(M["names"]), f"{w}names ", '["look_r", "look_f"]', M.get("names"))
        need("grid" not in M or isinstance(M["grid"], list) and len(M["grid"]) == 2 and all(type(v) is int and v > 0 for v in M["grid"]), f"{w}grid（紙の、横と縦のます目の数）", "[6, 2]", M.get("grid"))
        need(M.get("ends") is None or texts(M["ends"], 2), f"{w}ends（両はしの原画）", '["keyA", "keyB"]', M.get("ends"))
        links += [(f"{w}ends ", e) for e in M.get("ends") or []] + [(f"{w}ref ", M.get("ref"))]
    for n, C in (D.get("cycles") or {}).items():
        w = f"draw.cycles の {n} の "
        for k in ("count", "perSheet"):
            need(k not in C or type(C[k]) is int and C[k] > 0, f"{w}{k} ", "8", C.get(k))
        need(not C.get("sheets") or isinstance(C["sheets"], list) and all(map(texts, C["sheets"])), f"{w}sheets（紙ごとの、1 枚ずつの文）", '[["1 枚目の文", "2 枚目の文"], ["3 枚目の文", ...]]', C.get("sheets"))
        links.append((f"{w}from ", C.get("from")))
    links += [(f"draw.keys の {n} の from ", K.get("from")) for n, K in (D.get("keys") or {}).items()]
    have = [*P["cels"], *_drawn_names(D)]
    for w, n in links:
        if n and n not in have:
            raise SystemExit(f"art.json の poses の {P.get('name')}: {w}に書いた「{n}」という絵がありません（あるのは {'・'.join(x for x in have if '~' not in x)}）。cels に入れるか、draw.keys で描かせる原画にしてください")
    B, whose = _between_specs(D), {}                   # 同じ名前の絵が 2 つあると、あとの絵が前の絵を消してしまう
    for w, S in [("draw.keys", {"names": list(D.get("keys") or {})}), *((f"draw.between の {i} つ目", b) for i, b in enumerate(B, 1)),
                 *((f"draw.cycles の {c['name']}", c) for c in _cycle_specs(D)), *((f"draw.moves の {m['name']}", m) for m in _move_specs(D))]:
        for i, n in enumerate(S["names"]):
            if whose.setdefault(n, w) != w:
                raise SystemExit(f"art.json の poses の {P.get('name')}: 「{n}」という名前の絵が、{whose[n]} と {w} の両方にあります。" + ("同じ組の中割りは、1 つにまとめてください" if "at" in S else "片方の名前を変えてください"))
            if n in S["names"][:i]:
                near = f"（中割りの位置 {S['at'][S['names'].index(n)]:g} と {S['at'][i]:g} が近すぎます。0.001 より離してください）" if "at" in S else "。1 枚ずつ、ちがう名前にしてください"
                raise SystemExit(f"art.json の poses の {P.get('name')}: {w}に、「{n}」という名前の絵が 2 枚あります{near}")


def _drawn_names(D: dict) -> list[str]:
    return [*(D.get("keys") or {}), *(n for S in (_between_specs(D), _cycle_specs(D), _move_specs(D)) for s in S for n in s["names"])]


def _needs(P: dict) -> dict[str, set]:
    """draw で描く絵ごとの、先にないと描けない絵（見本と、両はしの原画）"""
    D, base = P.get("draw") or {}, P["base"]
    out = {n: {K.get("from") or base} for n, K in (D.get("keys") or {}).items()}
    for B in _between_specs(D):
        out.update({n: {B["a"], B["b"]} for n in B["names"]})
    for M in _move_specs(D):
        out.update({n: {M["ref"] or base, *(M["ends"] or [])} for n in M["names"]})
    for C in _cycle_specs(D):
        if not C.get("puppet"):                        # puppet の絵は、celkit puppet が描く
            out.update({n: {C.get("from") or base} for n in C["names"]})
    return out


def _can(P: dict, have: set, only: set | None = None) -> set:
    """いまある絵 have から、描き進めていくと、そろう絵"""
    need, have = _needs(P), set(have)
    while new := {n for n, s in need.items() if n not in have and s <= have and (only is None or n in only)}:
        have |= new
    return have


def _why_not(P: dict, names: list[str], can: set) -> str:
    """描けない絵と、足りない見本"""
    need = _needs(P)
    return "、".join(f"{P['name']}_{n}（見本の {'・'.join(sorted(need[n] - can)) or '絵'} がない）" for n in names if n in need)


def _wanted(P: dict, only: set | None) -> set | None:
    """--only に書いた名前（ポーズか、紙・繰り返しの名前）→ 描くポーズ。1 枚の紙に描く絵は、紙ごと"""
    if only is None:
        return None
    D = P.get("draw") or {}
    out = {n for n in _drawn_names(D) if n in only}
    for M in _move_specs(D):
        out |= set(M["names"]) if M["name"] in only or set(M["names"]) & only else set()
    for C in _cycle_specs(D):
        for si in range(len(C["sheets"])):
            mine = {n for n, k in zip(C["names"], C["sheet_of"]) if k == si}
            out |= mine if C["name"] in only or mine & only else set()
        out |= set(C["names"]) if C["name"] in only else set()
    return out


def _redo_poses(P: dict, pose: str) -> tuple[list[str], str]:
    """--redo に書いた名前（人の名前を外したもの）→ (描き直すポーズ, その絵を描く紙の名前。1 枚ずつ描く絵なら "")。この人の絵でなければ ([], "")"""
    D = P["draw"]
    for M in _move_specs(D):
        if pose == f"{M['name']}_sheet":
            return list(M["names"]), ""
        if pose in M["names"]:
            return [pose], f"{M['name']}_sheet"
    for C in _cycle_specs(D):
        for si in range(len(C["sheets"])):
            mine = [n for n, k in zip(C["names"], C["sheet_of"]) if k == si]
            if pose == f"{C['name']}_s{si + 1}":
                return mine, ""
            if pose in mine:
                return [pose], f"{C['name']}_s{si + 1}"
        if pose in C["names"] and C.get("puppet"):
            raise SystemExit(f"{P['name']}_{pose} は、部品を動かして描く絵です。描き直すなら python -m celkit puppet を使ってください")
    return ([pose], "") if pose in _drawn_names(D) else ([], "")


def drawn_poses(P: dict) -> tuple[list[str], dict, set]:
    """draw に書いた原画と中割りの名前（描く順ではない。見せない下書きも含む）、中割りの組 {"前>次": [見せる名前, ...]}、見せない絵。"""
    check_draw(P)
    D = P.get("draw") or {}
    keys = list(D.get("keys") or {})
    pairs, hidden = {}, set()
    for B in _between_specs(D):
        keys += B["names"]
        pairs[f"{B['a']}>{B['b']}"] = B["shown"]
        hidden |= set(B["names"]) - set(B["shown"])
    for C in _cycle_specs(D):
        keys += C["names"]
    for M in _move_specs(D):
        keys += M["names"]
    return keys, pairs, hidden


def _cycle_specs(D: dict) -> list[dict]:
    """繰り返しの絵（歩き・走りなど。draw.cycles）。1 回の描かせで 1 枚の紙（sheet）に何枚かを横に並べて描かせ、切り分ける。
    同じ紙の絵は、細かい所（服のしわ・髪の房）までそろいやすい。前の紙は見本に渡さない（手足の前後まで写してしまう）。
    名前は <繰り返しの名前><番号>（walk1, walk2, ...）。"""
    out = []
    for name, C in (D.get("cycles") or {}).items():
        G = C.get("guide")
        if G is not None:
            G = dict(G) if isinstance(G, dict) else {"type": G}
            G.setdefault("type", "walk")
            G.setdefault("stride", 0.42)
            G.setdefault("bob", 0.035)
            G.setdefault("lift", 0.16)
        if C.get("swing") is not None:  # 腰から上の歩き: 体は 1 枚の絵（from）のまま、腕の振りだけを 1 枚ずつ描かせる
            n = int(C.get("count", 8))
            out.append({"name": name, "sheets": [], "names": [f"{name}{i + 1}" for i in range(n)], "sheet_of": [],
                        "facing": C.get("facing", "right"), "prompt": C.get("prompt", ""), "step": C.get("step", 3),
                        "holds": C.get("holds"), "height": 1.0, "guide": None, "glue": 1.0, "head": C.get("head"),
                        "swing": C["swing"], "from": C.get("from")})
            continue
        if C.get("puppet"):  # 部品をコードで動かして描く（celkit/puppet.py）。絵の AI には描かせない
            n = int(C.get("count", 36))
            out.append({"name": name, "sheets": [], "names": [f"{name}{i + 1}" for i in range(n)], "sheet_of": [],
                        "facing": C.get("facing", "right"), "prompt": "", "step": C.get("step", 1), "height": 1.0,
                        "guide": None, "glue": 1.0, "head": None, "puppet": C["puppet"]})
            continue
        sheets = C.get("sheets")
        if not sheets:  # 1 枚ずつの文を書かないときは、下絵（足の運び・手前と奥の重なり・体の高さ）から作る
            if not G:
                raise SystemExit(f"cycles.{name}: sheets（1 枚ずつの文）か guide を書いてください")
            from .guide import walk_says
            n, per = C.get("count", 8), C.get("perSheet", 4)
            says = [walk_says(k, n, G["stride"], G["bob"], D.get("pronoun", "their"), G["lift"]) for k in range(n)]
            sheets = [says[i: i + per] for i in range(0, n, per)]
        names, sheet_of = [], []
        for si, says in enumerate(sheets):
            for _ in says:
                names.append(f"{name}{len(names) + 1}")
                sheet_of.append(si)
        out.append({"name": name, "sheets": sheets, "names": names, "sheet_of": sheet_of,
                    "facing": C.get("facing", "right"), "prompt": C.get("prompt", ""), "step": C.get("step", 3),
                    "height": C.get("height", 1.0), "guide": G, "glue": C.get("glue", 1.0),
                    "head": C.get("head"), "move": C.get("move")})
    return out


def _move_specs(D: dict) -> list[dict]:
    """動きの紙（draw.moves）。棒人間の下絵（紙と同じ並び）どおりに、1 回の描かせで 1 枚の紙に何枚も並べて描かせ、切り分ける
    （同じ紙の絵は、顔・髪・服の細部と大きさがそろい、割りは下絵どおりになる）。
    "moves": {"stand": {"guide": "src/.../stand_guide.png", "grid": [6, 2], "names": ["look_r", ...],
                        "say": ["1 枚ずつの文", ...], "prompt": "紙ぜんたいに足す文", "align": "feet", "ref": "wait"}}
    align: "feet"（足が動かない動き。1 枚ずつ靴を ref の靴に重ねる）か "head"（歩き出しなど。1 枚目を ref に靴で重ね、
    残りは 1 枚目に頭で重ねる）。大きさは、1 枚目の背を ref の背にそろえる（紙の中は同じ倍率）。
    "guide"（プリビズの下絵。celkit/walk3d.py で作った紙の .json に、ます目ごとの置き場と、頭・靴の目じるしがある）:
    1 枚ずつ、頭の横の位置と、いちばん下の靴の底を、下絵の人形の所に重ねる（頭の上下のゆれと、着いた足の位置が、プリビズのとおりになる）。
    大きさは、描けた背と人形の背の比（紙の全部のまん中の値）で決める。
    "clean": false にすると、--clean（4K の清書）をこの紙ではしない。
    "refs": ["src/draw/raw/..._4k.png", ...] … 見本に足す絵（image 3 から。原画の紙など）。描かせるときと清書のときに渡す。
    何の絵かは prompt に書く（清書の頼み方には「image 3 からは、同じ人物の仕上がった原画」と入る）。
    "head": "keyR1" … 切り分けた絵の頭を、描けたポーズ（ここでは原画 keyR1）の頭に貼りかえる（歩きの絵の "head" と同じ _lock_head）。
    "ends": ["keyR1", "keyR6"] … 原画と原画の間の中割りの紙（原画と原画の間ごとに 1 枚）。
    紙のはしの 2 つのます目は、了承した原画（描けたポーズ）。下絵のはしの棒人間の所に原画をそのまま貼って渡し、間の棒人間の所だけを描かせる。
    切り分けて置くのは間の絵（names・say はその枚数）だけで、原画は描き直さない（映像には了承した原画を使う）。
    清書には、描けた紙のはしの所に原画を 4K のまま貼った紙を見本に渡す。色の直しは、紙のはしの絵と原画の差で決める（原画の色にそろう）。
    はしの原画には、手で用意した絵（cels）も使える（例 ["front", "turnL"]）。
    胸から上の絵の顔の向き:
    "align": "lock" … 体が動かない動き。切り分けた絵を 1 枚ずつ、いちばん下で置いてから、draw.lock（動かない所）の絵がいちばん重なる所へずらす
    （回転・拡大はしない。紙の中の絵は同じ倍率。対応点で合わせると、点が少なく 1〜3 度回ったり、つぶれたりした）。
    "marks": "gray silhouettes with marks" … 下絵の間のます目に何があるか（既定 "simple stick figures"）。
    "copy": "…" … 下絵の読み方の文（既定は棒人間の足・頭・腕を写す文）。顔の向きの印（顔のまん中の線・目の線）などを書く。"""
    out = []
    for name, M in (D.get("moves") or {}).items():
        says = M["say"]
        names = M.get("names") or [f"{name}{i + 1}" for i in range(len(says))]
        if len(names) != len(says):
            raise SystemExit(f"moves.{name}: names（{len(names)}）と say（{len(says)}）の数が違います")
        ends = M.get("ends")
        if ends is not None and len(ends) != 2:
            raise SystemExit(f"moves.{name}: ends は [前の原画, 次の原画] の 2 つです")
        cells = len(says) + (2 if ends else 0)
        cols, rows = M.get("grid", [cells, 1])
        if cols * rows < cells:
            raise SystemExit(f"moves.{name}: grid {cols}×{rows} に {cells} 枚は入りません")
        out.append({"name": name, "names": names, "says": says, "guide": M.get("guide"), "grid": [int(cols), int(rows)],
                    "prompt": M.get("prompt", ""), "align": M.get("align", "feet"), "ref": M.get("ref"),
                    "clean": M.get("clean", True), "refs": list(M.get("refs") or []), "head": M.get("head"),
                    "ends": list(ends) if ends else None, "marks": M.get("marks"), "copy": M.get("copy")})
    return out


def _move_cells(M: dict) -> list[str]:
    """紙のます目の順の名前（ends があれば、はしの原画も入る）"""
    return [M["ends"][0], *M["names"], M["ends"][1]] if M.get("ends") else list(M["names"])


def drawn_file(art: Path, P: dict, pose: str) -> Path:
    return art / "src" / "draw" / f"{P['name']}_{pose}.png"


def pose_cels(art: Path, P: dict) -> tuple[dict, set, dict, list]:
    """ポーズの絵の一覧（手で用意した絵＋描けた絵）、顔の部品を出さないポーズ、使える中割りの組、まだない絵。"""
    cels = dict(P["cels"])
    noface = set(P.get("noFace", []))
    D = P.get("draw") or {}
    missing = []
    names, pairs, hidden = drawn_poses(P)
    # 頭を基準のポーズの頭に貼りかえた繰り返しの絵（腰から上の歩きなど）は、顔の部品（まばたきの目・口）を重ねられる
    same_head = {n for C in _cycle_specs(D) if C.get("head") and C.get("swing") is not None for n in C["names"]}
    for pose in names:
        f = drawn_file(art, P, pose)
        if pose in hidden:  # 見せない下書き（偶数の枚数の真ん中）はセルにしない
            if not f.exists():
                missing.append(pose)
            continue
        if f.exists():
            cels[pose] = str(f.relative_to(art)).replace("\\", "/")
        else:
            missing.append(pose)
        spec = (D.get("keys") or {}).get(pose)
        if pose in same_head:
            continue
        if spec is None or spec.get("face") is False:  # 中割りと、顔の向きが変わる原画には、口や目の部品を重ねない
            noface.add(pose)
    usable = {k: v for k, v in pairs.items() if all(n in cels for n in v) and all(p in cels for p in k.split(">"))}
    return cels, noface, usable, missing


# ---------- 描かせる絵の下ごしらえ（切り出して大きくする） ----------

def _check_base(art: Path, P: dict) -> None:
    """どの絵の見本にもなる、基準の絵（手で用意する）があるか。描かせる前に確かめる"""
    f = P["cels"].get(P["base"])
    if f and not (art / f).is_file():
        raise SystemExit(f"{P['name']} の基準の絵がありません: {art / f}" + (art_first(art.parent) or "\n  この絵は、draw では描きません。先に用意して、この場所に置いてください"))


def _crop_box(art: Path, P: dict) -> tuple[list[int], float]:
    D = P["draw"]
    base = Image.open(art / P["cels"][P["base"]])
    x, y, w, h = D.get("crop") or [0, 0, base.width, base.height]
    s = D.get("size", SIZE) / max(w, h)
    return [int(x), int(y), int(w), int(h)], s


_PREPPED, _PREPPING = {}, threading.Lock()


def _prep(art: Path, src: Path, box: list[int], s: float, out: Path) -> Path:
    """元の絵（台紙の大きさ）から crop の所を切り出し、s 倍にして、描かせる見本にする。
    前の回に作った見本は使わない（crop を変えたときや、前の絵に戻したときに、古い見本を渡してしまうため）。"""
    with _PREPPING:                                    # 同じ見本を使う絵を、何枚か並べて描かせる
        now = (print_of([src]), tuple(box), s)
        if _PREPPED.get(out) != now or not out.exists():
            _prep_now(src, box, s, out)
            _PREPPED[out] = now
    return out


def _prep_now(src: Path, box: list[int], s: float, out: Path) -> None:
    x, y, w, h = box
    im = open_image(src)
    from .art import bare_alpha
    if bare_alpha(im):   # 背景が透明な PNG は、緑の上に置いてから渡す（そのままだと、背景がまっ黒になる）
        im = Image.alpha_composite(Image.new("RGBA", im.size, (0, 255, 0, 255)), im.convert("RGBA"))
    im = im.convert("RGB")
    canvas = Image.new("RGB", (w, h), (0, 255, 0))  # 台紙の外にはみ出した所は緑
    canvas.paste(im.crop((max(0, x), max(0, y), min(im.width, x + w), min(im.height, y + h))), (max(0, -x), max(0, -y)))
    canvas = canvas.resize((round(w * s), round(h * s)), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    save_image(canvas, out)


# ---------- 重ねる（SIFT の対応点で、新しい絵 → 見本） ----------

def _imread(p: Path) -> np.ndarray:
    import cv2
    open_image(p).close()                              # こわれた絵は、ここで知らせる（cv2 は、とちゅうまでの絵を返すことがある）
    buf = np.fromfile(str(p), np.uint8)
    if buf[:4].tobytes() == b"\x89PNG" and len(buf) > 25 and buf[25] in (4, 6):   # 透明度を持った PNG: 背景が透明なら、緑の上に置いた形で読む
        from .art import bare_alpha
        im = Image.open(p)
        if bare_alpha(im):
            on = Image.alpha_composite(Image.new("RGBA", im.size, (0, 255, 0, 255)), im.convert("RGBA"))
            return np.asarray(on)[..., 2::-1].copy()
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def _not_green(img: np.ndarray) -> np.ndarray:
    g = img.astype(int)
    return ((g[..., 1] - np.maximum(g[..., 0], g[..., 2])) < 40).astype(np.uint8) * 255


def register(new: np.ndarray, ref: np.ndarray, lock: np.ndarray | None = None) -> dict:
    """new を ref に重ねる変換（回転・拡大・移動だけ）。lock（ref と同じ大きさの 0/255）の所の点だけで合わせる。"""
    import cv2
    sift = cv2.SIFT_create(6000)
    mref = _not_green(ref)
    if lock is not None:
        mref = cv2.bitwise_and(mref, lock)
    ka, da = sift.detectAndCompute(cv2.cvtColor(new, cv2.COLOR_BGR2GRAY), _not_green(new))
    kb, db = sift.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), mref)
    if da is None or db is None or len(ka) < 8 or len(kb) < 8:
        return {"ok": False, "matches": 0, "inliers": 0}
    m = cv2.BFMatcher().knnMatch(da, db, k=2)
    good = [p[0] for p in m if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 8:
        return {"ok": False, "matches": len(good), "inliers": 0}
    src = np.float32([ka[p.queryIdx].pt for p in good])
    dst = np.float32([kb[p.trainIdx].pt for p in good])
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0)
    if M is None:
        return {"ok": False, "matches": len(good), "inliers": 0}
    s = float(np.hypot(M[0, 0], M[1, 0]))
    if not np.isfinite(M).all() or s * new.shape[1] / ref.shape[1] < 0.1:   # 合う点が足りず、絵が点につぶれた
        return {"ok": False, "matches": len(good), "inliers": int(inl.sum())}
    rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    # size: 絵の中の人物の大きさの変わり方（描けた絵と見本の画素数の違いは除く。描ける大きさは道具が決めるため）
    size = s * new.shape[1] / ref.shape[1]
    return {"ok": True, "M": M, "matches": len(good), "inliers": int(inl.sum()), "scale": s, "size": size, "rot": rot}


def _small(art: Path, raw: Path, s: float, each: str = "", **k) -> dict:
    """描けた紙 raw を s 倍して台紙に置くとき、画面で大きく引きのばすなら {"small": 知らせ}。足りていれば {}。
    台紙の 1 px が画面の何 px かは、scene.json の size と、art.json の view か frame で決まる"""
    A, sc = (read_json(p) if p.is_file() else {} for p in (art / "art.json", art.parent / "scene.json"))
    (W, H), V = sc.get("size") or [1920, 1080], A.get("view") or [0, 0, *(A.get("frame") or [0, 0])]
    if V[2] and V[3]:
        s *= H / V[3] if sc.get("frameFit") == "height" else W / V[2]
    t = tell_small(raw, s, each, **k)
    return {"small": t} if t else {}


def _each(sizes: list) -> str:
    """紙の中の 1 枚ぶんの大きさ（まん中の値）。sizes: [(横, 縦), ...]"""
    w, h = (sorted(v)[len(v) // 2] for v in zip(*sizes))
    return f"（1 枚ぶん 約 {w}×{h} px）"


def _place(art: Path, P: dict, raw: Path, ref_in: Path, out: Path, head=None, head_from: str | None = None) -> dict:
    """描けた絵（raw）を、描かせた見本（ref_in。切り出して s 倍にしたもの）に重ね、台紙の大きさの絵にして out に置く。
    head（true か {"cut": 首の y}）を渡すと、頭を head_from のポーズ（省くと基準のポーズ）の頭に貼りかえる。"""
    import cv2
    box, s = _crop_box(art, P)
    new, ref = _imread(raw), _imread(ref_in)
    lock = None
    if P["draw"].get("lock"):
        lock = np.zeros(ref.shape[:2], np.uint8)
        for lx, ly, lw, lh in P["draw"]["lock"]:
            x0, y0 = round((lx - box[0]) * s), round((ly - box[1]) * s)
            lock[max(0, y0) : max(0, y0 + round(lh * s)), max(0, x0) : max(0, x0 + round(lw * s))] = 255
    R = register(new, ref, lock)
    if not R["ok"]:
        return R
    # raw → 見本（R.M）→ 台紙: 見本の px を 1/s して crop の左上を足す
    C = np.array([[1 / s, 0, box[0]], [0, 1 / s, box[1]], [0, 0, 1]])
    T = (C @ np.vstack([R["M"], [0, 0, 1]]))[:3]
    d = float(np.hypot(T[0, 0], T[1, 0]))
    R.update(_small(art, raw, d))
    if d < 1:  # 縮めるときは、先に面積で縮めてから回す（細い線がちらつかないように）
        new = cv2.resize(new, (max(1, round(new.shape[1] * d)), max(1, round(new.shape[0] * d))), interpolation=cv2.INTER_AREA)
        T = T @ np.diag([1 / d, 1 / d, 1])
    base_im = _imread(art / P["cels"][P["base"]])
    H, W = base_im.shape[:2]
    img = cv2.warpAffine(new, T[:2], (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 255, 0))
    if P["draw"].get("color", True):
        R["color"] = _match_color(img, base_im, P["draw"].get("lock"))
    if head:
        hb = _imread(art / P["cels"][head_from]) if head_from and head_from in P["cels"] else base_im
        R["head"] = _lock_head(img, hb, head)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".png", img)[1].tofile(str(out))
    return R


def _match_color(img: np.ndarray, base: np.ndarray, lock: list | None) -> list:
    """描けた絵の色を、基準のポーズの絵にそろえる（img を書き換える）。動かない所（lock。なければ両方に描いてある所）で、
    色ごとの明るさの平均とばらつきを比べて、描けた絵の全体に同じ直しをかける。描かせるたびに色が少し変わり、
    2 コマずつ替えるとちらつくため。"""
    a, b = _not_green(img) > 0, _not_green(base) > 0
    m = a & b
    if lock:
        L = np.zeros(m.shape, bool)
        for x, y, w, h in lock:
            L[max(0, y) : y + h, max(0, x) : x + w] = True
        m &= L
    if m.sum() < 500:
        return []
    src, dst = img[m].astype(np.float32), base[m].astype(np.float32)
    mu_s, sd_s = src.mean(0), src.std(0) + 1e-3
    mu_d, sd_d = dst.mean(0), dst.std(0) + 1e-3
    k = np.clip(sd_d / sd_s, 0.8, 1.25)
    px = img[a].astype(np.float32)
    img[a] = np.clip((px - mu_s) * k + mu_d, 0, 255).astype(np.uint8)
    return [round(float(v), 1) for v in (mu_d - mu_s)[::-1]]  # RGB の順で、どれだけ直したか


def _color_fix(img: np.ndarray, base: np.ndarray, lock: list | None):
    """_match_color と同じ測り方で、直し（平均・ばらつきの比）だけを返す。"""
    a, b = _not_green(img) > 0, _not_green(base) > 0
    m = a & b
    if lock:
        L = np.zeros(m.shape, bool)
        for x, y, w, h in lock:
            L[max(0, y) : y + h, max(0, x) : x + w] = True
        m &= L
    if m.sum() < 500:
        return None
    src, dst = img[m].astype(np.float32), base[m].astype(np.float32)
    return src.mean(0), np.clip((dst.std(0) + 1e-3) / (src.std(0) + 1e-3), 0.8, 1.25), dst.mean(0)


def _apply_fix(img: np.ndarray, fix) -> list:
    mu_s, k, mu_d = fix
    a = _not_green(img) > 0
    img[a] = np.clip((img[a].astype(np.float32) - mu_s) * k + mu_d, 0, 255).astype(np.uint8)
    return [round(float(v), 1) for v in (mu_d - mu_s)[::-1]]


def _head_cut(m: np.ndarray, B: dict) -> int:
    """首の高さ（頭と胴の境）: 頭のてっぺんから背の 10〜30% の間で、人物の幅がいちばん細い行。"""
    best = None
    for r in range(B["top"] + int(B["h"] * 0.10), B["top"] + int(B["h"] * 0.30)):
        xs = np.nonzero(m[r])[0]
        if len(xs) and (best is None or xs[-1] - xs[0] < best[0]):
            best = (xs[-1] - xs[0], r)
    return best[1]


def _lock_head(img: np.ndarray, base: np.ndarray, opt) -> dict:
    """繰り返しの絵の頭を、基準のポーズの頭に貼りかえる（img を書き換える）。描かせるたびに、肌の色と、体に対する頭の
    大きさが少しずつ変わり、くり返すと顔がちらつく。歩きのあいだ頭の形は変わらないので、アニメでも同じ頭をなぞる。
    描けた絵の頭の形（緑でない所の形）に、基準の頭を大きさを変えながら重ねて、いちばん合う所を探し、首の位置を合わせて貼る
    （頭の大きさは基準のまま。上下のゆれは描いた絵のまま残る）。opt: true（首は自動で探す）か {"cut": 首の y（台紙の px）}。"""
    import cv2
    mb = _not_green(base) > 0
    B = _figure(mb)
    yc = int(opt["cut"]) if isinstance(opt, dict) and opt.get("cut") else _head_cut(mb, B)
    ys0 = max(0, B["top"] - 2)
    cols = np.nonzero(mb[ys0:yc].any(0))[0]
    x0, x1 = int(cols[0]) - 2, int(cols[-1]) + 3
    tm = mb[ys0:yc, x0:x1].astype(np.float32)
    mi = _not_green(img) > 0
    F = _figure(mi)
    # 探す範囲: 頭のてっぺんから、背の 45% か、基準の頭の高さの 1.35 倍の深いほう（腰から上の絵では頭が背の 4 割ほどある）
    sy0, sy1 = max(0, F["top"] - 40), min(img.shape[0], F["top"] + max(int(F["h"] * 0.45), int((yc - ys0) * 1.35) + 40))
    sx0, sx1 = max(0, x0 - 150), min(img.shape[1], x1 + 150)
    region = mi[sy0:sy1, sx0:sx1].astype(np.float32)
    best = None
    for k in np.arange(0.80, 1.26, 0.01):  # 描けた頭 ÷ 基準の頭（基準の頭をコードで大きく・小さくしたときは 0.87〜1.12 ほどになった）
        t = cv2.resize(tm, (max(1, round(tm.shape[1] * k)), max(1, round(tm.shape[0] * k))), interpolation=cv2.INTER_AREA)
        if t.shape[0] >= region.shape[0] or t.shape[1] >= region.shape[1]:
            continue
        mn, _, loc, _ = cv2.minMaxLoc(cv2.matchTemplate(region, t, cv2.TM_SQDIFF))
        score = mn / t.size  # 形の合わない所の割合
        if best is None or score < best[0]:
            best = (score, float(k), loc)
    score, k, (lx, ly) = best
    row = np.nonzero(mb[yc, x0:x1])[0]
    nbx = x0 + float(row.mean()) if len(row) else (x0 + x1) / 2
    ndx, ndy = sx0 + lx + k * (nbx - x0), sy0 + ly + k * (yc - ys0)  # 描けた絵の首
    dx, dy = round(ndx - nbx), round(ndy - yc)
    img[: max(0, yc + dy)][mi[: max(0, yc + dy)]] = (0, 255, 0)  # 描けた頭を消す
    ys, xs = np.nonzero(mb[ys0:yc])
    ys, xs = ys + ys0, xs
    # 首より下に垂れた髪（後ろ髪の先）: 髪と、首の下の服の色がはっきり違うときだけ、首の下の帯で「髪の色の所」も入れかえる
    # （首の高さで横一直線に切ると、描けた絵の髪の先が下に残って、ぎざぎざになる）
    band = int(B["h"] * 0.05)
    hair = np.median(base[ys0 : ys0 + max(3, int(B["h"] * 0.04))][mb[ys0 : ys0 + max(3, int(B["h"] * 0.04))]], 0)
    below = base[yc + 6 : yc + 6 + band][mb[yc + 6 : yc + 6 + band]]
    hair_px = 0
    if len(below) and np.linalg.norm(np.median(below, 0) - hair) > 70:
        def near_hair(px):
            return np.linalg.norm(px.astype(float) - hair, axis=-1) < 60
        r0, r1 = yc + dy, min(img.shape[0], yc + dy + band)
        sub = img[r0:r1]
        sub[near_hair(sub) & (_not_green(sub) > 0)] = (0, 255, 0)
        hy, hx = np.nonzero(mb[yc : yc + band] & near_hair(base[yc : yc + band]))
        hair_px = len(hy)
        ys, xs = np.concatenate([ys, hy + yc]), np.concatenate([xs, hx])
    ty, tx = ys + dy, xs + dx
    ok = (ty >= 0) & (ty < img.shape[0]) & (tx >= 0) & (tx < img.shape[1])
    img[ty[ok], tx[ok]] = base[ys[ok], xs[ok]]
    # 首より上で、貼った頭の形（1 px ふくらませた所）の外は緑に戻す。描けた頭のふちの、緑とまざった点が残ると、
    # 髪のまわりに黒い点がぎざぎざに出て、絵ごとに替わってちらつく（歩きの中割りで見えた）
    keep = np.zeros(img.shape[:2], np.uint8)
    keep[ty[ok], tx[ok]] = 1
    keep = cv2.dilate(keep, np.ones((3, 3), np.uint8)) > 0
    r1 = max(0, yc + dy)
    top = img[:r1]
    top[~keep[:r1] & ((np.abs(top.astype(int) - (0, 255, 0)).sum(-1)) > 0)] = (0, 255, 0)
    return {"cut": int(yc), "size": round(k, 3), "fit": round(float(score), 3), "dx": int(dx), "dy": int(dy), "hair": hair_px}


def _warn(R: dict) -> str:
    if not R.get("ok"):
        return "重ねられなかった（合う点が足りない。模様の少ない平らな絵で起きやすい）"
    bad = []
    if R["inliers"] < 25:
        bad.append(f"合う点が少ない（{R['inliers']}）")
    if abs(R["size"] - 1) > 0.08:
        bad.append(f"人物の大きさが {R['size']:.2f} 倍")
    if abs(R["rot"]) > 4:
        bad.append(f"{R['rot']:.1f}° 回っている")
    if R.get("split") is not None and R.get("want") is not None and abs(R["split"] - R["want"]) > SPLIT_TOL:
        bad.append(f"割りの位置が {R['split']:.2f}（ねらい {R['want']:.2f}）")
    return "、".join(bad)


# ---------- 割りの点検（中割りが、ねらった位置にいるか） ----------

SPLIT_TOL = 0.2  # ねらった位置からのずれの許し（前後の絵の間を 1 として）
SHEET_TOL = 0.0125  # 繰り返しの絵の背の高さが、下絵からこれよりずれたら知らせる（いちばん高い絵を 1 として）


def split_of(L: np.ndarray, X: np.ndarray, R: np.ndarray, box: list[int]) -> float | None:
    """絵 X が、L から R への変化の何割の所にいるか（0 = L、1 = R）。L と R で違う所（動く所）だけを見て、
    X − L を R − L の向きに映した長さで測る。描かせるたびの線の小さな揺れは、この向きにはほとんど乗らないので消える。
    口の開き・目の閉じ・手の上げ下げのような変化はよく測れる。首振りの真ん中（正面の顔）のように、前後のどちらにも
    似ていない絵は、目安にとどまる。"""
    import cv2
    x, y, w, h = box
    x0, y0 = max(0, x), max(0, y)
    a, b, c = (cv2.GaussianBlur(im[y0 : y + h, x0 : x + w].astype(np.float32), (0, 0), 4) for im in (L, X, R))
    D = c - a
    m = np.abs(D).sum(2) > 40
    if m.sum() < 200:
        return None
    m = cv2.dilate(m.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    d = D[m].ravel()
    return float((b - a)[m].ravel() @ d / (d @ d))


def jumps(ims: list[np.ndarray], box: list[int]) -> list[float]:
    """続けて見せる絵どうしの跳びの大きさ（動く所だけ。合計を 1 として）。ゆっくり→速く→ゆっくり なら 小→大→小。"""
    import cv2
    x, y, w, h = box
    x0, y0 = max(0, x), max(0, y)
    bl = [cv2.GaussianBlur(im[y0 : y + h, x0 : x + w].astype(np.float32), (0, 0), 4) for im in ims]
    m = np.abs(bl[-1] - bl[0]).sum(2) > 40
    m = cv2.dilate(m.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    if m.sum() < 200:
        return []
    j = [float(np.abs(bl[i + 1] - bl[i])[m].mean()) for i in range(len(bl) - 1)]
    return [v / sum(j) for v in j]


# ---------- 指示文 ----------

def _frac_words(f: float) -> str:
    for v, w in ((1 / 8, "one eighth"), (1 / 4, "one quarter"), (1 / 3, "one third"), (1 / 2, "exactly halfway"), (2 / 3, "two thirds"),
                 (3 / 4, "three quarters"), (7 / 8, "seven eighths")):
        if abs(f - v) < 0.01:
            return w if v == 0.5 else f"{w} of the way"
    return f"{round(f * 100)}% of the way"


def _say(P: dict, pose: str) -> str:
    D = P["draw"]
    if pose in (D.get("keys") or {}):
        return D["keys"][pose].get("say", "")
    if "~" in pose:
        a, rest = pose.split("~", 1)
        for B in _between_specs(D):
            if pose in B["names"]:
                f = B["at"][B["names"].index(pose)]
                mid = abs(f - 0.5) < 1e-6
                eyes = " (both eyes closed in a blink)" if B["blink"] and mid else ""
                look = f": {B['mid']}" if mid and B["mid"] else ""
                return f"an in-between drawing {_frac_words(f)} from ({_say(P, B['a'])}) to ({_say(P, B['b'])}){eyes}{look}"
    return (D.get("say") or {}).get(pose, "")


def key_prompt(P: dict, pose: str) -> str:
    D = P["draw"]
    K = D["keys"][pose]
    who = D.get("who", "the character")
    parts = [STYLE.format(who=who), f"Change ONLY the pose and expression: {K['say']}." if K.get("say") else "", K.get("prompt", ""), KEEP, GREEN]
    return " ".join(p for p in parts if p)


ARC = ("Moving parts travel along a natural curved path (an arc), not a straight line, the way an animator draws them "
       "(for example, in a head turn the head dips slightly lower in the middle of the turn).")
BLINK = "In this drawing both eyes are closed (a blink in the middle of the motion), drawn as simple closed-eye lines."


def fix_note(got: float, want: float, blink: bool = False) -> str:
    """描けた中割りが、ねらった位置からずれていたときに、描き直しの指示に足す一言。blink: 目をつむらせる絵（目は閉じたままにする）"""
    where = _frac_words(want)
    if got > want:
        side, how = "END", ("LESS: a mouth that is opening is open less wide, " + ("" if blink else "eyes that are closing are less closed, ")
                            + "a head that is turning is turned less")
    else:
        side, how = "START", ("MORE: a mouth that is opening is open wider, " + ("" if blink else "eyes that are closing are more closed, ")
                              + "a head that is turning is turned more")
    return (f"IMPORTANT: a previous try of this drawing came out too close to the {side} drawing (the moving parts had moved "
            f"about {round(got * 100)}% of the way from START to END). This time move every moving part clearly {how}, "
            f"so that it is really {where}." + (" Both eyes stay fully closed." if blink else ""))


# 目をつむる絵の割りの読み方。実際の振り向きの絵で、目の所を除いて測ると 1.02 が 1.03（頭の向きそのものが行きすぎていた）。
# 頭を 6〜40 px 動かした絵の真ん中（0.50）で目だけを閉じると 0.50〜0.54、頭を止めて目だけを 6〜10 px 動かすと 0.16〜0.24
BLINK_NOTE = ("目をつむる絵ですが、頭も動く組なら、目の分はこの数にほとんど入りません。頭の向きが前後のどちらかに寄っていないかを、絵を並べて見てください。"
              "頭が止まって目だけが動く組では、この数は当てになりません")


def between_prompt(P: dict, left: str, right: str, f: float, hint: str, blink: bool = False, mid: str = "") -> str:
    D = P["draw"]
    who = D.get("who", "the character")
    where = _frac_words(f)
    if where == "exactly halfway":
        how = ("Draw the single IN-BETWEEN drawing exactly halfway between the two, as an animator would: every part that moves "
               "between them (for example the head, eyes, mouth, ears, arms, hands, hair, tail) is drawn halfway between its "
               "START and END position and shape.")
    else:
        how = (f"Draw the single IN-BETWEEN drawing {where} from the START drawing to the END drawing, as an animator would: "
               f"every part that moves between them is drawn {where} from its START position and shape to its END position and shape "
               f"({'closer to the START' if f < 0.5 else 'closer to the END'}).")
    parts = [
        f"These two images are two drawings of the same hand-drawn cel animation of {who}.",
        f"Image 1 is the START drawing: {_say(P, left) or 'see image 1'}.",
        f"Image 2 is the END drawing: {_say(P, right) or 'see image 2'}.",
        how, f"In this middle drawing: {mid}." if mid else "", ARC, hint, BLINK if blink else "",
        "Parts that do not move stay exactly the same. Keep EXACTLY the same art style, line weight, colors, character design, "
        "body position and size, and the same image size and framing as the two drawings.",
        GREEN,
    ]
    return " ".join(p for p in parts if p)


def swing_prompt(P: dict, C: dict, i: int, body=None) -> str:
    """腰から上の歩きの i 枚目（腕の振りだけを変える）を描かせる文。見本は 1 枚目が体の絵（from）、2 枚目が腕の下絵。
    body は体の絵（緑を抜いた RGBA）。あれば、手が画面に入るか・奥の腕が見えるかを下絵から数えて書く。"""
    from .guide import swing_says, swing_seen
    D = P["draw"]
    who, pr = D.get("who", "the character"), D.get("pronoun", "their")
    Sw = C["swing"]
    u = i / len(C["names"])
    seen = swing_seen(body, Sw["arm"], u, Sw, C["facing"], Sw.get("width")) if body is not None else None
    says = swing_says(u, Sw["arm"], Sw, C["facing"], pr, seen)
    parts = [
        STYLE.format(who=who),
        f"This is one drawing of a waist-up walk cycle: {pr} body and head stay exactly as in image 1, only the arms swing.",
        f"Image 2 is a guide for the ARMS only: the gray shape is {pr} body, the RED shape shows exactly where {pr} NEAR arm "
        f"must be (shoulder, upper arm, elbow, forearm, wrist, hand), the BLUE shape shows {pr} FAR arm, which is behind {pr} body. "
        f"Draw both arms exactly in the positions and angles of the guide, as real sleeves and relaxed hands in the style of "
        f"image 1. Red, blue and gray are only marks: do not draw any red, blue or gray shapes or lines on the character.",
        f"Change ONLY the arms and the folds of the sleeves: {says}",
        f"Where the near sleeve lies over {pr} body, keep it clearly separated from the body behind it, as in image 1: "
        f"a crisp outline all around the sleeve and the same light and shadow tones along its edge.",
        C.get("prompt", ""),
        f"{pr.capitalize()} head, face, hair, collar, chest, waist and everything else stay EXACTLY as in image 1, "
        f"at the same position and size.",
        GREEN,
    ]
    return " ".join(p for p in parts if p)


# ---------- 描く道具 ----------

def sheet_prompt(P: dict, C: dict, si: int) -> str:
    D = P["draw"]
    who = D.get("who", "the character")
    says = C["sheets"][si]
    g = 1 if C.get("guide") else 0
    pr = D.get("pronoun", "their")
    # 前の紙は見本に渡さない: 渡すと、手足の前後（どちらの腕が体の前に出ているか）まで写してしまい、
    # 2 歩目が 1 歩目と同じ絵になった（同じ腕・同じ脚がずっと前に出て、1 回りごとに腕が入れ替わって見えた）。
    parts = [
        f"Image 1 shows {who}.",
        ("Image 2 is a pose guide of simple stick figures drawn by the animator. Draw the character in exactly the poses of these "
         "stick figures, in the same order, at the same places and at the same size: copy each figure's leg angles, knee bends, "
         "foot positions (which foot touches the ground, which foot is lifted, and how far apart the feet are), head height "
         f"and arm swing exactly. The red arm and leg are {pr} near arm and leg (closer to the viewer), the blue arm and leg are {pr} "
         f"far arm and leg. The gray shape is {pr} body: the blue (far) arm and leg are BEHIND {pr} body, so the parts that cross "
         f"the gray shape are hidden; the red (near) arm and leg are drawn ON TOP of {pr} body. Draw these overlaps exactly as in "
         f"the guide: which arm is in front of {pr} body and fully visible, and which arm is partly hidden behind {pr} body. "
         "Do not draw the stick figures or the gray shape themselves. The red and blue colors are only marks in the guide: "
         "never paint any red or blue lines or edges on the character or the clothes." if g else ""),
        f"Draw a wide 16:9 landscape pose sheet for a hand-drawn cel animation: {len(says)} separate drawings of exactly this same character in ONE "
        "single row from left to right, like an animator's model sheet. All drawings are the same size and scale and evenly spaced, "
        "and each one is fully separated from the next by wide empty space (they never touch or overlap). Every drawing shows the "
        "whole body from head to feet, nothing cut off, all standing on the same horizontal ground line near the bottom of the "
        f"image, all in exact side view facing {C['facing']}.",
        C["prompt"],
        " ".join(f"Drawing {i + 1}{' (leftmost)' if i == 0 else ''}: {x.rstrip('.')}." for i, x in enumerate(says)),
        "Keep EXACTLY the same character design, face, hair, clothes, colors, line weight and art style as image 1. "
        "No text, no numbers, no ground line, no shadows.",
        GREEN,
    ]
    return " ".join(x for x in parts if x)


# ---------- 繰り返しの絵を切り分けて置く ----------

def _figure(m: np.ndarray) -> dict | None:
    """人物の形（緑でない所）から、上下のはし・頭の横の位置（上 15% の重心）。"""
    ys = np.where(m.any(1))[0]
    if len(ys) == 0:
        return None
    top, bot = int(ys[0]), int(ys[-1])
    head = m[top : top + max(1, int((bot - top) * 0.15))]
    cx = float(np.nonzero(head)[1].mean())
    return {"top": top, "bot": bot, "h": bot - top, "head": cx}


def _figures(img: np.ndarray, k: int) -> list | str:
    """紙に横に並んだ k 人を、左から順に切り分ける（緑のすき間で）。うまく分けられないときは理由の文を返す。"""
    import cv2
    m = (_not_green(img) > 0).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m, 8)
    total = int(m.sum())
    spans = sorted([int(st[i, 0]), int(st[i, 0] + st[i, 2]), int(st[i, 1]), int(st[i, 1] + st[i, 3])]
                   for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > total * 0.002)
    merged = []
    for x0, x1, y0, y1 in spans:  # 横の範囲が重なる塊（髪の房・はなれた手など）は 1 人にまとめる
        if merged and x0 <= merged[-1][1] + img.shape[1] * 0.005:
            M = merged[-1]
            M[1], M[2], M[3] = max(M[1], x1), min(M[2], y0), max(M[3], y1)
        else:
            merged.append([x0, x1, y0, y1])
    if not merged:
        return "人物が見つからない"
    hmax = max(M[3] - M[2] for M in merged)
    merged = [M for M in merged if M[3] - M[2] > hmax * 0.5]
    if len(merged) != k:
        return f"{k} 人のはずが {len(merged)} 人に分かれた（となりと重なっているかもしれない）"
    return [(x0, y0, x1 - x0, y1 - y0) for x0, x1, y0, y1 in merged]


def place_sheet(art: Path, P: dict, C: dict, raw: Path, names: list[str]) -> dict:
    """描かせた紙を切り分け、1 枚ずつ台紙の大きさの絵にする（"ims"。src/draw/ に置くのは run）。基準のポーズの絵と、
    頭の横の位置と、足の裏（いちばん下）の高さをそろえる（上下のゆれは絵のまま残る）。紙の中でいちばん背の高い絵を、
    基準のポーズの背の高さ × height にそろえる（同じ紙の絵は同じ倍率）。"""
    import cv2
    img = _imread(raw)
    figs = _figures(img, len(names))
    if isinstance(figs, str):
        return {"ok": False, "why": figs}
    base = _imread(art / P["cels"][P["base"]])
    B = _figure(_not_green(base) > 0)
    H, W = base.shape[:2]
    s = B["h"] * C["height"] / max(h for _, _, _, h in figs)
    G = C.get("guide")
    if G:  # 紙の中でいちばん高い絵を、下絵のその絵の高さ（1 回り全体のいちばん高い絵を 1 として）にそろえる
        from .guide import walk_height
        first = C["names"].index(names[0])
        allh = [walk_height(k, len(C["names"]), G["bob"]) for k in range(len(C["names"]))]
        i_top = max(range(len(figs)), key=lambda i: figs[i][3])
        s *= allh[first + i_top] / max(allh)
    target = s * max(h for _, _, _, h in figs)  # 紙の中でいちばん高い絵の、ねらいの背の高さ（台紙の px）

    def put(s):
        placed = []
        for (x, y, w, h), name in zip(figs, names):
            pad = 4
            x0, y0 = max(0, x - pad), max(0, y - pad)
            crop = img[y0 : y + h + pad, x0 : x + w + pad]
            crop = cv2.resize(crop, (max(1, round(crop.shape[1] * s)), max(1, round(crop.shape[0] * s))),
                              interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LANCZOS4)
            F = _figure(_not_green(crop) > 0)
            dx, dy = round(B["head"] - F["head"]), round(B["bot"] - F["bot"])
            canvas = np.zeros_like(base)
            canvas[:] = (0, 255, 0)
            ch, cw = crop.shape[:2]
            X0, Y0 = max(0, dx), max(0, dy)
            X1, Y1 = min(W, dx + cw), min(H, dy + ch)
            if X1 <= X0 or Y1 <= Y0:
                return f"{name} が台紙の外に出た"
            canvas[Y0:Y1, X0:X1] = crop[Y0 - dy : Y1 - dy, X0 - dx : X1 - dx]
            color = _match_color(canvas, base, P["draw"].get("lock")) if P["draw"].get("color", True) else []
            head = _lock_head(canvas, base, C["head"]) if C.get("head") else None  # 頭を基準のポーズの頭にする
            fh = _figure(_not_green(canvas) > 0)["h"] if head else F["h"]  # 頭を貼りかえると背が少し変わる
            placed.append((name, canvas, fh, color, head))
        return placed

    # 頭を貼りかえると、描けた頭の大きさの分だけ背が変わる（紙ごとに違う）。貼ったあとの背で倍率を決め直す
    for _ in range(3):
        placed = put(s)
        if isinstance(placed, str):
            return {"ok": False, "why": placed}
        tallest = max(p[2] for p in placed)
        if not C.get("head") or abs(tallest / target - 1) < 0.002:
            break
        s *= target / tallest
    out = [{"name": name, "h": round(fh / B["h"], 3), "color": color, "head": head} for name, _, fh, color, head in placed]
    if C.get("guide"):  # 下絵と比べる: 背の高さ（頭の上下のゆれ）。紙の中でいちばん高い絵を 1 として
        from .guide import walk_height
        first = C["names"].index(names[0])
        hs = [walk_height(first + i, len(C["names"]), C["guide"]["bob"]) for i in range(len(names))]
        top = max(f["h"] for f in out)
        for f, gh in zip(out, hs):
            f["want"] = round(gh / max(hs), 3)
            f["h_rel"] = round(f["h"] / top, 3)
    return {"ok": True, "scale": round(s, 3), "figs": out, "ims": [p[:2] for p in placed],
            **_small(art, raw, s, _each([f[2:] for f in figs]), more="1 枚の紙の絵を減らしてください")}


# ---------- 動きの紙（draw.moves） ----------

def move_prompt(P: dict, M: dict) -> str:
    D = P["draw"]
    who = D.get("who", "the character")
    E = M.get("ends")
    n, (cols, rows) = len(M["says"]) + (2 if E else 0), M["grid"]
    per = [min(cols, n - r * cols) for r in range(rows) if n - r * cols > 0]
    what = "figures" if E else "stick figures"
    rows_say = (f"There are {n} {what} in {len(per)} rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per))
                + "), read left to right, top row first." if len(per) > 1 else f"There are {n} {what} in one row, read left to right.")
    copy = ("Draw the SAME character once in the place of each stick figure, in the same order and at the same size, with the feet exactly "
            "where the stick figure's feet are. Copy from each stick figure where the feet are, which way the head and the body turn, "
            "and the arms and anything the character holds. Do NOT draw the stick figures themselves, nor any line, grid, frame, number or text.")
    copy = M.get("copy") or copy
    marks = M.get("marks") or "simple stick figures"
    if E:   # 原画と原画の間の紙: はしの 2 枚は貼った原画のまま、間の棒人間だけを描く
        guide = ("Image 2 is the sheet to complete, made by the animator, with exactly the layout of the sheet to draw. "
                 f"Its FIRST and its LAST figure are the finished, approved KEY drawings of this animation: keep those two exactly as they are "
                 "in image 2, in the same place, with the same pose, size and every detail, without changing anything. "
                 f"Between them are {n - 2} {marks}: these are the in-betweens, to draw now. " + copy
                 + " Each in-between has exactly the design of the two key drawings (the same head size, hair, clothes, props, line weight "
                 "and colors) and its pose lies between the two keys, as its "
                 + ("guide in image 2 shows." if M.get("marks") else "stick figure shows."))
        says = ("Drawing 1 is the first key drawing: keep it exactly as in image 2. "
                + " ".join(f"Drawing {i + 2}: {x.rstrip('.')}." for i, x in enumerate(M["says"]))
                + f" Drawing {n} is the last key drawing: keep it exactly as in image 2.")
    else:
        guide = ("Image 2 is a layout guide of simple stick figures drawn by the animator, on a sheet with exactly the layout of the sheet to draw. "
                 + copy) if M.get("guide") else ""
        says = " ".join(f"Drawing {i + 1}: {x.rstrip('.')}." for i, x in enumerate(M["says"]))
    parts = [
        f"Image 1 shows {who}.",
        guide,
        f"All {n} drawings are frames of ONE short hand-drawn cel animation of this same character: the same size, design, face, hair, "
        "clothes, line weight and colors in every drawing; only what is described below changes, gradually from one drawing to the next. "
        "Keep a clear empty gap between the drawings (they never touch or overlap).",
        D.get("movePrompt", ""),   # どの紙にも足す文（下絵の記号の読み方・光の決まりなど）
        M["prompt"],
        rows_say,
        says,
        "The sheet has the same landscape proportions and layout as image 2." if M.get("guide") else "",
        "No ground line, no shadows. " + GREEN,
    ]
    return " ".join(x for x in parts if x)


def _grid_figures(img: np.ndarray, cols: int, rows: int, n: int) -> list | str:
    """紙を下絵と同じます目に分け、緑でない塊を、重心のあるます目の絵にまとめる（はなれた髪の房・風で飛ぶマフラーの端も入る）。
    絵ごとの型（紙と同じ大きさの 0/1）を返す。"""
    import cv2
    m = (_not_green(img) > 0).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    k, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    H, W = m.shape
    total = int(m.sum())
    masks = [np.zeros((H, W), bool) for _ in range(n)]
    for i in range(1, k):
        if st[i, cv2.CC_STAT_AREA] < max(12, total * 0.00005):
            continue
        c, r = int(cen[i][0] // (W / cols)), int(cen[i][1] // (H / rows))
        j = min(r, rows - 1) * cols + min(c, cols - 1)
        if j < n:
            masks[j] |= lab == i
    hs = [np.ptp(np.nonzero(mm.any(1))[0]) if mm.any() else 0 for mm in masks]
    if not max(hs):
        return "人物が見つからない（緑の地だけの絵）"
    if min(hs) < 0.5 * max(hs):
        return f"{n} 枚のうち {sum(1 for h in hs if h < 0.5 * max(hs))} 枚が見つからない（下絵のます目からはみ出したかもしれない）"
    return masks


def _lock_shift(img: np.ndarray, ref: np.ndarray, lock: list, r: int = 48) -> tuple[int, int, float] | None:
    """img（台紙の大きさ）を、ref の動かない所（lock の四角）の絵にいちばん重なるようにずらす量（dx, dy, 重なりの良さ）。
    胸から上の絵で、体（襟・リボン・ブレザー）が同じ絵の中割りを置くのに使う（対応点で合わせると、点が少なく回ってしまった）。"""
    import cv2
    best = None
    ga, gb = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    H, W = ga.shape
    for lx, ly, lw, lh in lock:
        x0, y0, x1, y1 = max(0, lx), max(0, ly), min(W, lx + lw), min(H, ly + lh)
        t = gb[y0:y1, x0:x1]
        sx0, sy0, sx1, sy1 = max(0, x0 - r), max(0, y0 - r), min(W, x1 + r), min(H, y1 + r)
        res = cv2.matchTemplate(ga[sy0:sy1, sx0:sx1], t, cv2.TM_CCOEFF_NORMED)
        _, v, _, (mx, my) = cv2.minMaxLoc(res)
        if best is None or v > best[2]:
            best = ((x0 - sx0) - mx, (y0 - sy0) - my, round(float(v), 3))
    return best


def _feet_anchor(m: np.ndarray) -> tuple[float, float] | None:
    """靴の所（いちばん下の 7% の帯から、細い物＝傘の先・杖を除く）の横のまん中と、いちばん下の行。"""
    import cv2
    ys = np.where(m.any(1))[0]
    if len(ys) == 0:
        return None
    top, bot = int(ys[0]), int(ys[-1])
    h = bot - top
    band = np.zeros_like(m, np.uint8)
    y0 = bot - max(2, int(h * 0.07))
    band[y0 : bot + 1] = m[y0 : bot + 1]
    k = max(3, int(h * 0.025))
    shoes = cv2.morphologyEx(band, cv2.MORPH_OPEN, np.ones((1, k), np.uint8))
    if shoes.sum() < 10:
        shoes = band
    yy, xx = np.nonzero(shoes)
    return float(xx.mean()), float(yy.max())


def _head_anchor(m: np.ndarray) -> tuple[float, float] | None:
    F = _figure(m)
    return None if F is None else (F["head"], float(F["top"]))


CLEAN_ENDPOINT, CLEAN_SIZE = "openai/gpt-image-2/edit", [3504, 2336]   # 3:2、16 の倍数、約 820 万画素（上限の内）。1 回 約 0.5 ドル


def clean_prompt(P: dict, M: dict) -> str:
    """4K の清書の頼み方: 描けた紙をなぞらせ、線と細部だけよくする"""
    D = P["draw"]
    C = D.get("clean") or {}
    n, (cols, rows) = len(_move_cells(M)), M["grid"]
    per = [min(cols, n - r * cols) for r in range(rows) if n - r * cols > 0]
    lay = (f"in {len(per)} rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per)) + "), read left to right, top row first"
           if len(per) > 1 else "in one row, read left to right")
    if M.get("ends"):   # 見本 image 3 は、はしの 2 枚の所に原画を 4K のまま貼った紙（_ends_4k）
        img3 = (" Image 3 shows the FIRST and the LAST drawing of this sheet, the approved KEY drawings, at full quality and in exactly "
                "their places on the sheet: draw those two exactly as in image 3, without changing anything. Every drawing between them "
                "(the in-betweens) must have exactly their design and details (the same head size, hair, clothes and props), "
                "keeping the poses of image 1.")
    else:
        img3 = (" Image 3 shows the finished key drawings of the same character in this animation: match their design and details exactly "
                "(the same head size, hair, clothes and props), but keep the poses of image 1." if M.get("refs") else "")
    return " ".join(x for x in [
        f"Image 1 is a finished sheet of {n} drawings of ONE short hand-drawn cel animation of {D.get('who', 'a character')}, {lay}. "
        "Image 2 is the character reference of the same character." + img3,
        f"Make the clean high-resolution final version of image 1. Trace it exactly: the same {n} drawings in exactly the same places on the sheet, "
        "with the same poses, the same angle of the head and the body, the same head positions, the same positions of the arms, hands, legs and feet, "
        "the same sizes, and the shoes exactly where they are in image 1. Do not move, resize, re-pose or re-space any drawing: "
        "the small differences between the drawings are the timing of the animation and must not change.",
        "Only improve the drawing quality: crisp clean thin even ink lines" + (f", {C['details']}" if C.get("details") else "")
        + ", using the same colors as image 1. "
        f"All {n} drawings are the same character at the same size with the same design, details, line weight and colors.",
        C.get("prompt", ""),
        f"Pure flat green background (#00FF00) everywhere, the same as image 1. Draw ONLY the {n} drawings: no grid lines, frames, numbers, text "
        "or shadows on the ground, and keep the clear green gaps between the drawings. The sheet has the same landscape proportions and layout as image 1.",
    ] if x)


# ---------- Nano Banana 3 で中割りの紙を描く・なぞらせる（--nb3） ----------
# 中割りは gpt-image では描かず、Nano Banana 3 で描く。
# gpt-image（Codex の紙・fal の清書）は、原画にある細部（客車の戸・煙のふちの光など）を間の絵で落とし、清書は割りを原画に寄せた。
# Nano Banana 3 は、原画をゆがめた灰色の下書きをなぞらせると割りを保った（手前の目 0.19・0.38・0.55・0.79）。
NB3_SIZE, NB3_THINKING = "4K", "high"
NB3_LONG = 3504   # なぞらせるときに渡す紙の長い辺（fal の清書と同じ大きさ）
NO_GPT_INBETWEEN = ("中割りの紙（ends のある動きの紙）は、Nano Banana 3 で描く決まり（gpt-image では描かない。コードで描いた絵でも代わりにしない）。"
                    "鍵がなければ --dry --nb3 で渡す絵と文を作り、Google Flow の画面で描かせて --place（プランによってはお金をかけずに描ける）。"
                    "API で描くなら --nb3（お金がかかる。鍵は GEMINI_API_KEY）")


def _png(img: np.ndarray) -> bytes:
    import cv2
    return cv2.imencode(".png", img)[1].tobytes()


def nb3_move_prompt(P: dict, M: dict, k0: int) -> str:
    """Nano Banana 3 に動きの紙を描かせる文: 動きの紙の文（move_prompt）に、原画を細かいまま渡した絵（image k0・k0+1）の読み方を足す"""
    s = move_prompt(P, M)
    if M.get("ends"):
        s += (f" Image {k0} and image {k0 + 1} are the same first and last key drawings at full quality: keep them exactly in the first "
              "and the last place of the sheet, and give every in-between exactly their design and details (the same head size, face, hair, "
              "clothes, props, line weight and colors). Clean crisp ink lines at full resolution.")
    return s


def nb3_clean_prompt(P: dict, M: dict) -> str:
    """Nano Banana 3 に、描けた紙を 4K でなぞらせる文（ある場面で使った形を、どの紙にも使えるようにした）"""
    D = P["draw"]
    C = D.get("clean") or {}
    n, (cols, rows) = len(_move_cells(M)), M["grid"]
    per = [min(cols, n - r * cols) for r in range(rows) if n - r * cols > 0]
    lay = (f"in {len(per)} rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per)) + "), read left to right, top row first"
           if len(per) > 1 else "in one row, read left to right")
    who = D.get("who", "a character")
    if M.get("ends"):
        head = (f"Image 1 is a finished in-between sheet of ONE short hand-drawn cel animation of {who}: {n} drawings {lay}. "
                f"Drawing 1 and drawing {n} are the approved KEY drawings at full quality; image 2 and image 3 are the same two key drawings. "
                f"Drawings 2 to {n - 1} are the approved in-betweens, but they are low resolution and a little blurry.")
        keep, mid = f" Keep drawings 1 and {n} exactly as they are.", f"drawings 2 to {n - 1}"
        like = f", and do not make any in-between more like drawing 1 or more like drawing {n}"
        crisp = "exactly as crisp as the two key drawings: the same clean ink line weight, the same colors and cel shading as the keys"
    else:
        head = (f"Image 1 is a finished sheet of {n} drawings of ONE short hand-drawn cel animation of {who}, {lay}; it is low resolution "
                "and a little blurry. Image 2 is the character reference of the same character.")
        keep, mid, like = "", "every drawing", ""
        crisp = "crisp: clean thin even ink lines, with the same design, details and colors as image 2"
    return " ".join(x for x in [
        head,
        f"Make the clean high-resolution final version of image 1. TRACE it exactly: the same {n} drawings in exactly the same places "
        "on the sheet, at exactly the same size." + keep,
        f"In {mid} keep exactly the same pose as in image 1: the head and its turn, the face, the hair, the body, the arms, the hands, "
        "the legs, the feet and every prop stay at exactly the same position, size and angle as in image 1.",
        f"Do not turn, move or resize anything{like}: the small differences between the drawings are the timing of the animation "
        "and must not change.",
        f"Only improve the drawing quality of {mid} so that they look {crisp}" + (f", {C['details']}" if C.get("details") else "") + ".",
        C.get("prompt", ""),
        "Pure flat green #00FF00 background everywhere between the drawings, no text, no frames, no grid lines, no shadows on the ground, "
        "and keep the clear green gaps between the drawings. The sheet has the same proportions and layout as image 1.",
    ] if x)


def _nb3_aspect(imgs: list[np.ndarray], n_in: int, sheet: bool = False) -> str:
    """Nano Banana 3 に頼む縦横比: 下絵（image 2）に合わせる。下絵がなければ image 1。下絵のない歩きの紙は、文で頼む横長（16:9）"""
    from . import nb3
    if sheet and n_in < 2:
        return "16:9"
    gh, gw = imgs[1 if n_in > 1 else 0].shape[:2]
    return nb3.nearest_aspect(gw, gh)


def _generate_nb3(out: Path, prompt: str, ins: list[Path], keys: list[np.ndarray] = (), sheet: bool = False) -> tuple[bool, str, dict]:
    """Nano Banana 3 で 1 回で描かせ、out に置く。見本の絵は ins の順（image 1 から）、そのあとに原画の細かい絵（keys）。
    使えないとき（鍵がない・残高切れ・断られた）は、gpt-image に替えずに、しくじりとして返す。"""
    from . import nb3
    imgs = [_imread(p) for p in ins] + list(keys)
    aspect = _nb3_aspect(imgs, len(ins), sheet)
    try:
        ims, usage = nb3.generate(prompt, [_png(i) for i in imgs], size=NB3_SIZE, aspect=aspect, thinking=NB3_THINKING)
    except SystemExit as e:   # nb3.generate は、鍵がない・断られたときに SystemExit を出す
        return False, f"Nano Banana 3 が使えない: {e}", {}
    except Exception as e:
        return False, f"Nano Banana 3 が使えない: {type(e).__name__}: {e}", {}
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.png")
    ims[0].convert("RGB").save(tmp)
    swap_in(tmp, out)
    out.with_suffix(".prompt.txt").write_text(
        prompt + "\n\nimages: " + " | ".join(str(p) for p in ins) + "".join(f" | 原画 {i + 1}（細かい絵）" for i in range(len(keys)))
        + f"\nmodel: {nb3.MODEL}, image_size {NB3_SIZE}, aspect {aspect}, thinking {NB3_THINKING}\n"
        + f"usage: {json.dumps(usage, ensure_ascii=False)}\n", encoding="utf-8")
    return True, "", usage


def _clean_nb3(art: Path, P: dict, M: dict, raw: Path, out: Path) -> dict:
    """--clean --nb3: 描けた紙を NB3_LONG にのばし、はしの 2 つのます目を、了承した原画を細かいまま貼った紙（_ends_4k）に替えて、
    Nano Banana 3 に 4K でなぞらせる（原画は image 2・3 にも細かいまま渡す）。"""
    import cv2
    from . import nb3
    img = _imread(raw)
    h, w = img.shape[:2]
    size = (NB3_LONG, round(NB3_LONG * h / w)) if w >= h else (round(NB3_LONG * w / h), NB3_LONG)
    big = cv2.resize(img, size, interpolation=cv2.INTER_LANCZOS4)
    if M.get("ends"):
        e4 = _imread(_ends_4k(art, P, M, raw, size))
        cols, rows = M["grid"]
        n = len(_move_cells(M))
        cw, ch = size[0] / cols, size[1] / rows
        for i in (0, n - 1):   # 紙の中で描き直された原画を消して、了承した原画を貼る
            c, r = i % cols, i // cols
            ys, xs = slice(int(r * ch), int((r + 1) * ch)), slice(int(c * cw), int((c + 1) * cw))
            big[ys, xs] = e4[ys, xs]
        refs = [_hires_figure(art, P, e) for e in M["ends"]]
    else:
        D = P["draw"]
        refs = [_imread(art / D["model"] if D.get("model") else art / P["cels"][P["base"]])]
    prompt = nb3_clean_prompt(P, M)
    sheet_in = raw.with_name(raw.stem + "_nb3in.png")
    cv2.imencode(".png", big)[1].tofile(str(sheet_in))
    try:
        ims, usage = nb3.generate(prompt, [_png(big)] + [_png(r) for r in refs], size=NB3_SIZE,
                                  aspect=nb3.nearest_aspect(*size), thinking=NB3_THINKING)
    except SystemExit as e:
        raise NB3Down(f"Nano Banana 3 が使えない: {e}")
    save_image(ims[0].convert("RGB"), out)
    out.with_suffix(".prompt.txt").write_text(
        prompt + f"\n\nimages: {sheet_in.relative_to(art)}" + "".join(f" | 原画 {i + 1}（細かい絵）" for i in range(len(refs)))
        + f"\nmodel: {nb3.MODEL}, image_size {NB3_SIZE}, aspect {nb3.nearest_aspect(*size)}, thinking {NB3_THINKING}\n"
        + f"usage: {json.dumps(usage, ensure_ascii=False)}\n", encoding="utf-8")
    return usage


class NB3Down(RuntimeError):
    """Nano Banana 3 が使えない（鍵がない・残高切れ・断られた）"""


def clean_moves(art: Path, people: list, only: set | None, dry: bool = False, nb3: bool = False, skip=(),
                bad: list | None = None) -> list[tuple]:
    """--clean: 描けた動きの紙（raw/<人>_<動き>_sheet.png）を 4K に清書して raw/<人>_<動き>_sheet_4k.png に置く。
    清書があれば、切り分けはそちらから行う。お金がかかるので、--clean のときだけ。
    --nb3 なし: fal の gpt-image-2（1 枚 約 0.5 ドル）。中割りの紙（ends のある紙）は、gpt-image で清書しない。
    --nb3 あり: Nano Banana 3 になぞらせる（1 枚 約 0.2 ドル）。もう 4K の紙（Nano Banana 3 で描いた紙）は清書しない。
    skip: これから描き直す紙（前の紙を清書しても、むだになる）。bad: 清書できなかった紙の名前を足す所。"""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image
    from . import fal
    todo = []
    for P in people:
        D = P.get("draw") or {}
        for M in _move_specs(D):
            raw = art / "src" / "draw" / "raw" / f"{P['name']}_{M['name']}_sheet.png"
            out = raw.with_name(raw.stem + "_4k.png")
            if not M["clean"] or not raw.exists() or out.exists() or raw in skip or (only and M["name"] not in only):
                continue
            if M.get("ends") and not nb3:
                print(f"  {out.name}: 中割りの紙は gpt-image で清書しない。--clean --nb3 で Nano Banana 3 になぞらせる")
                continue
            if nb3:
                with Image.open(raw) as im:
                    if max(im.size) >= NB3_LONG - 100:
                        print(f"  {raw.name}: もう 4K（{im.size[0]}×{im.size[1]}）なので清書しない")
                        continue
            todo.append((P, M, raw, out))
    if not todo:
        print("  4K の清書: することはない（清書がもうあるか、描けた紙がない）")
        return []
    if nb3:
        print(f"  4K の清書: {len(todo)} 枚（Nano Banana 3 になぞらせる。1 枚 約 0.2 ドル、合わせて 約 {0.2 * len(todo):.1f} ドル）")
    else:
        print(f"  4K の清書: {len(todo)} 枚（fal {CLEAN_ENDPOINT}、1 枚 約 0.5 ドル、合わせて 約 {0.5 * len(todo):.1f} ドル）")
    if dry:
        for P, M, raw, out in todo:
            print(f"    {out.name}: {nb3_clean_prompt(P, M) if nb3 else clean_prompt(P, M)}")
        return []

    down = {"why": ""}           # Nano Banana 3 が使えなかったら、残りの紙も頼まない

    def one(t):
        if down["why"]:
            return None, f"頼まない（{down['why']}）"
        try:
            return _one(t)
        except NB3Down as e:
            down["why"] = str(e)
            return None, str(e)
        except Exception as e:   # 1 枚がしくじっても（fal の 500 など）、ほかの紙は続ける
            return None, f"{type(e).__name__}: {e}"

    def _one(t):
        P, M, raw, out = t
        if nb3:
            t0 = time.time()
            u = _clean_nb3(art, P, M, raw, out)
            return out, f"{round(time.time() - t0)} 秒、約 {u.get('dollars')} ドル"
        D = P["draw"]
        C = D.get("clean") or {}
        model = art / D["model"] if D.get("model") else art / P["cels"][P["base"]]
        prompt = clean_prompt(P, M)
        size = C.get("size", CLEAN_SIZE)
        t0 = time.time()
        if M.get("ends"):   # 原画と原画の間の紙: 描けた紙のはしの所に、原画を 4K のまま貼った紙
            e4 = _ends_4k(art, P, M, raw, size)
            refs, extra = [str(e4.relative_to(art))], [fal.data_uri(e4)]
        else:
            refs = M["refs"][:1]
            extra = [fal.data_uri(art / r, 2048) for r in refs]   # 原画の紙（1 枚まで）
        R = fal.run(CLEAN_ENDPOINT, {"prompt": prompt, "image_urls": [fal.data_uri(raw), fal.data_uri(model, 1536)] + extra,
                                     "image_size": {"width": size[0], "height": size[1]}, "quality": C.get("quality", "high"),
                                     "background": "opaque", "output_format": "png", "num_images": 1})
        fal.download(R["images"][0]["url"], out)
        out.with_suffix(".prompt.txt").write_text(
            prompt + f"\n\nrefs: {raw.relative_to(art)} | {model.relative_to(art)}" + "".join(f" | {r}" for r in refs)
            + f"\nmodel: fal {CLEAN_ENDPOINT}, image_size {size[0]}x{size[1]}, "
            f"quality {C.get('quality', 'high')}, background opaque, png\n", encoding="utf-8")
        return out, f"{round(time.time() - t0)} 秒"

    done = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for (P, M, raw, out), r in zip(todo, ex.map(one, todo)):
            if r[0] is None:
                print(f"  ✗ {out.name}: 清書できなかった（{r[1]}）。同じコマンドで、もう一度清書する")
                if bad is not None:
                    bad.append(out.name)
                continue
            print(f"  ✓ {out.name}（{r[1]}）")
            done.append((P, M))
    return done


def place_moves(art: Path, P: dict, M: dict, raw: Path, ref_img: np.ndarray) -> dict:
    """動きの紙を切り分け、1 枚ずつ台紙の大きさの絵（緑の背景）にする（"ims"。src/draw/ に置くのは run）。"""
    import cv2
    img = _imread(raw)
    cols, rows = M["grid"]
    cells = _move_cells(M)
    E = M.get("ends")
    masks = _grid_figures(img, cols, rows, len(cells))
    if isinstance(masks, str):
        return {"ok": False, "why": masks}
    H, W = ref_img.shape[:2]
    rm = _not_green(ref_img) > 0
    RF = _figure(rm)
    ra = _feet_anchor(rm)
    figs0 = [_figure(mm) for mm in masks]
    s = RF["h"] / figs0[0]["h"]   # 1 枚目の背を ref の背に
    G = None
    if M["align"] == "guide":   # プリビズの下絵の .json（ます目ごとの置き場と、頭・靴の目じるし）
        G = read_json((art / M["guide"]).with_suffix(".json"))
        ry = img.shape[0] / G["size"][1]   # 描けた紙（4K の清書も）と下絵の紙の大きさの比
        ks = []
        for mm, c in zip(masks, G["cells"]):
            fa = _feet_anchor(mm)
            ks.append((c["foot_y"] - c["head_top"]) * ry / max(1.0, fa[1] - _figure(mm)["top"]))
        s = float(np.median(ks)) / (G["scale"] * ry)
    green = np.zeros_like(img); green[:] = (0, 255, 0)
    lockm = None
    if M["align"] == "lock" and P["draw"].get("lock"):   # 動かない所（台紙の px）の対応点で重ねる
        lockm = np.zeros((H, W), np.uint8)
        for lx, ly, lw, lh in P["draw"]["lock"]:
            lockm[max(0, ly) : max(0, ly + lh), max(0, lx) : max(0, lx + lw)] = 255
    out, first, fix = [], None, None
    canv = []   # ます目の順の (名前, 台紙の大きさの絵)
    regs = {}
    every = np.logical_or.reduce(masks)
    for i, (name, mm) in enumerate(zip(cells, masks)):
        ys, xs = np.nonzero(mm)
        pad = 6
        y0, y1, x0, x1 = max(0, ys.min() - pad), min(img.shape[0], ys.max() + pad + 1), max(0, xs.min() - pad), min(img.shape[1], xs.max() + pad + 1)
        keep = (_with_edge(mm) & ~(every & ~mm))[y0:y1, x0:x1, None]   # ふちの線は残し、となりの絵は入れない
        crop = np.where(keep, img[y0:y1, x0:x1], green[y0:y1, x0:x1])
        crop = cv2.resize(crop, (max(1, round(crop.shape[1] * s)), max(1, round(crop.shape[0] * s))),
                          interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LANCZOS4)
        cm = _not_green(crop) > 0
        if G is not None:
            c = G["cells"][i]
            a = (_figure(cm)["head"], _feet_anchor(cm)[1])
            want = ((c["head_x"] - c["anchor"][0]) / G["scale"] + G["foot"][0], (c["foot_y"] - c["anchor"][1]) / G["scale"] + G["foot"][1])
        elif M["align"] == "head" and first is not None:
            a, want = _head_anchor(cm), first
        else:
            a, want = _feet_anchor(cm), ra
        dx, dy = round(want[0] - a[0]), round(want[1] - a[1])
        canvas = np.zeros((H, W, 3), np.uint8); canvas[:] = (0, 255, 0)
        ch, cw = crop.shape[:2]
        X0, Y0, X1, Y1 = max(0, dx), max(0, dy), min(W, dx + cw), min(H, dy + ch)
        if X1 <= X0 or Y1 <= Y0:
            return {"ok": False, "why": f"{name} が台紙の外に出た"}
        canvas[Y0:Y1, X0:X1] = crop[Y0 - dy : Y1 - dy, X0 - dx : X1 - dx]
        if lockm is not None:   # いちばん下で置いたあと、動かない所（lock）の絵がいちばん重なる所へずらす（回転・拡大はしない）
            sh = _lock_shift(canvas, ref_img, P["draw"]["lock"])
            if sh is not None:
                canvas = cv2.warpAffine(canvas, np.float32([[1, 0, sh[0]], [0, 1, sh[1]]]), (W, H), flags=cv2.INTER_NEAREST,
                                        borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 255, 0))
                regs[name] = {"dx": sh[0], "dy": sh[1], "score": sh[2]}
        if M["align"] == "head" and first is None:   # 1 枚目の頭の所を、残りを重ねる基準にする
            first = _head_anchor(_not_green(canvas) > 0)
        canv.append((name, canvas))
    checks = []
    if E:   # はしの 2 枚（紙の中で描き直された原画）を、了承した原画と比べる。置くのは間の絵だけ
        keys = [_imread(art / P["cels"][e] if e in P.get("cels", {}) else drawn_file(art, P, e)) for e in E]   # 手で用意した絵も原画にできる
        for (e, c), k in zip((canv[0], canv[-1]), keys):
            a, b = _not_green(c) > 0, _not_green(k) > 0
            Fa, Fb = _figure(a), _figure(b)
            checks.append({"name": e, "iou": round(float((a & b).sum() / max(1, (a | b).sum())), 3),
                           "dx": round(Fa["head"] - Fb["head"], 1), "dtop": Fa["top"] - Fb["top"], "h": round(Fa["h"] / Fb["h"], 3)})
        if P["draw"].get("color", True):
            # 色の直しは、はしの 2 枚と原画の差で決める（間の絵が原画の色にそろう）
            fix = _color_fix(np.hstack([canv[0][1], canv[-1][1]]), np.hstack(keys), None) or False
        canv = canv[1:-1]
    for name, canvas in canv:
        color = []
        if P["draw"].get("color", True):
            # 色の直しは 1 枚目と ref の重なりで決め、紙の全部の絵に同じ直しをかける（絵ごとに決めると、形の違いで直しが変わってちらつく）
            if fix is None:
                fix = _color_fix(canvas, ref_img, P["draw"].get("lock")) or False
            if fix:
                color = _apply_fix(canvas, fix)
        hd = None
        if M.get("head"):   # 頭を、描けたポーズ（原画など）の頭に貼りかえる
            hf = drawn_file(art, P, M["head"])
            if hf.exists() and M["head"] != name:
                hd = _lock_head(canvas, _imread(hf), True)
        F = _figure(_not_green(canvas) > 0)
        out.append({"name": name, "h": round(F["h"] / RF["h"], 3), "color": color, **({"head": hd} if hd else {})})
    return {"ok": True, "scale": round(s, 3), "figs": out, "ims": canv, **({"ends": checks} if E else {}), **({"lock": regs} if regs else {}),
            **_small(art, raw, s, _each([tuple(int(np.ptp(np.nonzero(mm.any(a))[0])) + 1 for a in (0, 1)) for mm in masks]), more="1 枚の紙の絵を減らしてください")}


def _with_edge(m: np.ndarray) -> np.ndarray:
    """人物の型を、背の高さの 1/400（2〜6 px）だけ外へ広げる。いちばん外の細い線は緑とまざっていて、_not_green では背景に
    見える。型のとおりに切ると、その線が消える（髪・顔のふち）。広げた所は描けた色のまま残り、緑はあとの抜き（greenkey）で抜ける"""
    import cv2
    ys = np.nonzero(m.any(1))[0]
    r = int(np.clip(round((ys[-1] - ys[0]) / 400), 2, 6)) if len(ys) else 2
    return cv2.dilate(m.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0


def _crop_fig(img: np.ndarray, m: np.ndarray, pad: int = 6) -> np.ndarray:
    """型 m の人物だけを、まわりを緑にして切り出す"""
    ys, xs = np.nonzero(m)
    y0, y1 = max(0, ys.min() - pad), min(img.shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(img.shape[1], xs.max() + pad + 1)
    out = img[y0:y1, x0:x1].copy()
    out[~_with_edge(m)[y0:y1, x0:x1]] = (0, 255, 0)
    return out


def _hires_figure(art: Path, P: dict, pose: str) -> np.ndarray | None:
    """描けたポーズの、いちばん細かい絵（緑の背景）。動きの紙の絵なら、その紙（4K の清書があればそれ）から切り出す。
    ほかは src/draw の絵（台紙の大きさ）"""
    for M in _move_specs(P.get("draw") or {}):
        if pose not in M["names"]:
            continue
        raw = art / "src" / "draw" / "raw" / f"{P['name']}_{M['name']}_sheet.png"
        big = raw.with_name(raw.stem + "_4k.png")
        src = big if (M["clean"] and big.exists()) else raw
        if src.exists():
            img = _imread(src)
            cells = _move_cells(M)
            masks = _grid_figures(img, *M["grid"], len(cells))
            if not isinstance(masks, str):
                return _crop_fig(img, masks[cells.index(pose)])
        break
    f = drawn_file(art, P, pose)
    if not f.exists():
        f = art / P["cels"][pose] if pose in P.get("cels", {}) else None
    if f is None or not f.exists():
        return None
    img = _imread(f)
    return _crop_fig(img, _not_green(img) > 0)


def _paste_fig(canvas: np.ndarray, fig: np.ndarray, head_x: float, top: float, foot_y: float) -> None:
    """緑の背景の人物の絵 fig を、頭の横の位置 head_x・頭のてっぺん top・いちばん下の靴の底 foot_y に合わせて canvas に貼る
    （大きさは、てっぺんから靴の底までで合わせる。ふちは緑の濃さで透かし、緑のにじみを抜く）"""
    import cv2
    m = _not_green(fig) > 0
    F, fa = _figure(m), _feet_anchor(m)
    s = (foot_y - top) / max(1.0, fa[1] - F["top"])
    f2 = cv2.resize(fig, (max(1, round(fig.shape[1] * s)), max(1, round(fig.shape[0] * s))),
                    interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LANCZOS4)
    dx, dy = round(head_x - F["head"] * s), round(foot_y - fa[1] * s)
    g = f2.astype(np.float32)
    gn = g[..., 1] - np.maximum(g[..., 0], g[..., 2])          # 緑の濃さ（人物は 40 より小さい）
    a = np.clip((70.0 - gn) / 50.0, 0.0, 1.0)[..., None]
    g[..., 1] = np.minimum(g[..., 1], np.maximum(g[..., 0], g[..., 2]))   # 緑のにじみを抜く
    H, W = canvas.shape[:2]
    X0, Y0, X1, Y1 = max(0, dx), max(0, dy), min(W, dx + f2.shape[1]), min(H, dy + f2.shape[0])
    if X1 <= X0 or Y1 <= Y0:
        return
    src, al = g[Y0 - dy : Y1 - dy, X0 - dx : X1 - dx], a[Y0 - dy : Y1 - dy, X0 - dx : X1 - dx]
    dst = canvas[Y0:Y1, X0:X1].astype(np.float32)
    canvas[Y0:Y1, X0:X1] = np.clip(src * al + dst * (1 - al), 0, 255).astype(np.uint8)


def _placed(art: Path, P: dict, pose: str) -> np.ndarray:
    """台紙の大きさに置いたポーズの絵。描けた絵がなければ、手で用意した絵（cels）"""
    f = drawn_file(art, P, pose)
    return _imread(f if f.exists() else art / P["cels"][pose])


def _ends_guide(art: Path, P: dict, M: dict) -> Path:
    """原画と原画の間の紙の下絵: 棒人間の下絵の、はしの 2 つのます目を白くして、描けた原画を、下絵の人形の目じるし
    （頭の横の位置・靴の底）に合わせて貼る。art/src/draw/in/<人>_<動き>_guide_ends.png

    大きさは、2 枚とも同じ倍率にする（はじめの原画を人形の背に合わせた倍率。プリビズの下絵は、その縮尺）。
    1 枚ずつ人形の頭の高さに合わせると、原画の背が人形と少し違うだけで原画がのび縮みし、間の絵から原画へ移る所で背が変わる"""
    G = read_json((art / M["guide"]).with_suffix(".json"))
    img = _imread(art / M["guide"])
    cols, rows = M["grid"]
    H, W = img.shape[:2]
    cw, ch = W / cols, H / rows
    cells = _move_cells(M)
    unit = G["scale"] if M["align"] == "guide" else None   # 下絵の紙の px ÷ 台紙の px
    for i in (0, len(cells) - 1):
        fig = _hires_figure(art, P, cells[i])
        if fig is None:
            raise SystemExit(f"moves.{M['name']}: 原画 {cells[i]} の絵がない（先に描く）")
        c, r = i % cols, i // cols
        img[int(r * ch) : int((r + 1) * ch), int(c * cw) : int((c + 1) * cw)] = 255
        C = G["cells"][i]
        m = _not_green(_placed(art, P, cells[i])) > 0
        tall = _feet_anchor(m)[1] - _figure(m)["top"]      # 台紙に置いた原画の、てっぺんから靴の底まで
        unit = unit or (C["foot_y"] - C["head_top"]) / tall
        _paste_fig(img, fig, C["head_x"], C["foot_y"] - tall * unit, C["foot_y"])
    out = art / "src" / "draw" / "in" / f"{P['name']}_{M['name']}_guide_ends.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    import cv2
    cv2.imencode(".png", img)[1].tofile(str(out))
    return out


def _ends_4k(art: Path, P: dict, M: dict, raw: Path, size) -> Path:
    """清書の見本（image 3）: 清書と同じ大きさの緑の紙に、描けた紙（raw）のはしの 2 枚の所へ、原画をいちばん細かい絵のまま貼ったもの。
    raw/<人>_<動き>_sheet_ends4k.png"""
    import cv2
    img = _imread(raw)
    cells = _move_cells(M)
    masks = _grid_figures(img, *M["grid"], len(cells))
    if isinstance(masks, str):
        raise RuntimeError(f"描けた紙を切り分けられない: {masks}")
    kx, ky = size[0] / img.shape[1], size[1] / img.shape[0]
    canvas = np.zeros((size[1], size[0], 3), np.uint8); canvas[:] = (0, 255, 0)
    for i in (0, len(cells) - 1):
        F, fa = _figure(masks[i]), _feet_anchor(masks[i])
        _paste_fig(canvas, _hires_figure(art, P, cells[i]), F["head"] * kx, F["top"] * ky, fa[1] * ky)
    out = raw.with_name(raw.stem + "_ends4k.png")
    cv2.imencode(".png", canvas)[1].tofile(str(out))
    return out


def _stance_fit(feet: list, N: int, H: float, G: dict, sign: int, c: float) -> dict | None:
    """踏んでいる足のかかとの並びに直線を当てて、背景を流す速さと、1 枚ずつのずらし量を決める（下絵があるとき）。
    1 枚ずつの差（次の絵との足の動き）で測ると、1 歩 9 枚では 1 枚の動き（約 24px）より測りのぶれ（約 10px）が目立ち、
    踏む足が入れかわる所と、足が重なって 1 つの塊になる所で、ほかの足を拾った（1 回りの長さが 15% 短く出た）。
    そこで、1 歩ごとに、かかとが地面についている間（着いてから、かかとが上がる前まで）のかかとだけを使い、
    2 歩で同じ傾き（1 枚あたりの動き）の直線を当てる。足が重なって幅の広い塊になった絵と、下絵の足から離れすぎた足は使わない。
    ずらし量は、かかとを直線の上に乗せる量（使えなかった絵は、前後の絵から割り振る）。"""
    from .guide import walk_pose
    per = N // 2
    ws = [abs(f["front"] - f["back"]) for fs in feet for f in fs]
    if not ws:
        return None
    wmax, tol = 1.15 * float(np.median(ws)), 0.05 * H
    obs = {}  # 絵の番号 → (何歩目, 歩の中の番号, かかとの x)
    for k in range(N):
        W = walk_pose(k, N, H, G["stride"], G["bob"])
        for s, side in enumerate(("near", "far")):
            j = W[side]["j"]
            if j > per - 2:  # かかとが上がった足は使わない
                continue
            want = c - sign * (W[side]["ankle"][0] - 0.02 * H)  # 下絵のかかと（台紙の x）
            cand = [f for f in feet[k] if f["back_on"] and abs(f["front"] - f["back"]) <= wmax]
            if cand:
                f = min(cand, key=lambda f: abs(f["back"] - want))
                if abs(f["back"] - want) <= tol:
                    obs[k] = (s, j, float(f["back"]))
    groups = {}
    for k, (s, j, x) in obs.items():
        groups.setdefault(s, []).append((j, x))
    groups = {s: np.array(g, float) for s, g in groups.items() if len(g) >= 3}
    num = sum(((g[:, 0] - g[:, 0].mean()) * (g[:, 1] - g[:, 1].mean())).sum() for g in groups.values())
    den = sum(((g[:, 0] - g[:, 0].mean()) ** 2).sum() for g in groups.values())
    if den == 0:
        return None
    v = num / den
    a = {s: g[:, 1].mean() - v * g[:, 0].mean() for s, g in groups.items()}
    steps = [round(float(np.polyfit(g[:, 0], g[:, 1], 1)[0]), 1) for s, g in sorted(groups.items())]
    raw = []
    for k in range(N):
        s, j, x = obs.get(k, (None, 0, 0))
        raw.append(a[s] + v * j - x if s in a else None)  # かかとを直線に乗せるために、絵をずらす量
    known = [k for k in range(N) if raw[k] is not None]
    if not known:
        return None
    for k in range(N):  # 使えなかった絵: 前後の使えた絵から割り振る（1 回りはつながっている）
        if raw[k] is None:
            p = max((q for q in known if q < k), default=known[-1] - N)
            q = min((q for q in known if q > k), default=known[0] + N)
            t = (k - p) / (q - p)
            raw[k] = (1 - t) * raw[p % N] + t * raw[q % N]
    m = sum(raw) / N
    return {"even": round(float(v), 2), "offsets": [round(float(r - m), 1) for r in raw], "steps": steps,
            "used": sorted(obs)}


def cycle_moves(art: Path, P: dict, C: dict) -> dict | None:
    """繰り返しの絵で、地面を踏んでいる足が、絵が 1 枚進むごとに横へどれだけ動くか（台紙の px。右向きに歩けば負）。
    背景（地面）をこの量だけ動かすと、踏んでいる足が地面に止まって見える（足がすべらない）。
    足は、足の裏の高さ（基準のポーズのいちばん下）から上 5% の帯の中で、地面に届いている塊。
    足は地面の上で転がる（かかとで着く → 足の裏全体 → かかとが上がってつま先だけ）ので、靴の真ん中ではなく、
    前後 2 枚でどちらも地面に触れている端（かかと＝後ろの端か、つま先＝前の端）で測る。"""
    import cv2
    ims = []
    for n in C["names"]:
        f = drawn_file(art, P, n)
        if not f.exists():
            return None
        ims.append(_imread(f))
    B = _figure(_not_green(_imread(art / P["cels"][P["base"]])) > 0)
    y0, H = B["bot"], B["h"]
    band = max(6, int(H * 0.05))
    near = max(5, int(H * 0.012)) + 3  # 地面から少し浮いていても（かかとで着く足など）、踏んでいる足とみる
    touch = max(3, int(H * 0.01))  # 端が地面に触れているとみる高さ
    sign = -1 if C["facing"] == "right" else 1  # 地面が動く向き（右向きに歩けば、踏んでいる足は左へ）
    feet = []
    for im in ims:
        top = max(0, y0 - band)
        sub = (_not_green(im)[top : y0 + 3] > 0).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(sub, 8)
        fs = []
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] < band * 2 or st[i, 1] + st[i, 3] < sub.shape[0] - near:
                continue
            ys, xs = np.nonzero(lab == i)
            x0, x1 = int(xs.min()), int(xs.max())
            w = max(1, x1 - x0)
            low = ys.max() - touch  # この塊のいちばん下から touch の中が、地面に触れている所
            lo_l = ys[xs <= x0 + 0.3 * w].max() >= low  # 左の端が地面に触れている
            lo_r = ys[xs >= x1 - 0.3 * w].max() >= low
            back, front = (x0, x1) if sign < 0 else (x1, x0)
            fs.append({"cx": float(cen[i][0]), "back": back, "front": front,
                       "back_on": bool(lo_l if sign < 0 else lo_r), "front_on": bool(lo_r if sign < 0 else lo_l)})
        feet.append(fs)
    N = len(ims)
    cands = []
    for i in range(N):
        ds = []
        for fa in feet[i]:
            for fb in feet[(i + 1) % N]:
                if fa["back_on"] and fb["back_on"]:
                    d = fb["back"] - fa["back"]  # かかとが地面についたまま
                elif fa["front_on"] and fb["front_on"]:
                    d = fb["front"] - fa["front"]  # つま先が地面についたまま
                else:
                    d = fb["cx"] - fa["cx"]
                if sign * d >= -H * 0.02 and abs(d) < H * 0.3:
                    ds.append(d)
        cands.append(ds)
    every = [d for ds in cands for d in ds]
    if not every:
        return {"moves": None, "feet": [[round(f["cx"]) for f in fs] for fs in feet]}
    med = float(np.median(every))
    moves = [min(ds, key=lambda d: abs(d - med)) if ds else med for ds in cands]
    # 下絵とのずれ: 地面についている足の端（かかと・つま先）が、下絵の足からどれだけずれて描かれたか（頭の位置をそろえた上で。
    # 全部の足のずれの真ん中を 0 とする）。大きい絵は、背景を一定に流すと、足がすべるか体が前後にゆれる元になる
    dev = fit = None
    if C.get("guide"):
        from .guide import walk_pose
        G = C["guide"] if isinstance(C["guide"], dict) else {}
        per, rows = N // 2, []
        for k in range(N):
            W = walk_pose(k, N, H, G["stride"], G["bob"])
            gs = []
            for side in ("near", "far"):
                L = W[side]
                ax, j = L["ankle"][0], L["j"]
                if j == 0:
                    gs.append(("back", ax - 0.02 * H))
                elif j in (per - 1, per):
                    gs.append(("front", ax + 0.07 * H))
                elif j < per:
                    gs.append(("back", ax - 0.02 * H))
            gs.sort(key=lambda g: -sign * g[1])  # 描けた足と同じ並び（後ろから前へ）
            fs = sorted(feet[k], key=lambda f: -sign * f["cx"])
            rows.append([(f[g[0]] + sign * g[1], k) for f, g in zip(fs, gs)] if len(fs) == len(gs) else [])
        allv = [v for r in rows for v, _ in r]
        if allv:
            c = float(np.median(allv))
            dev = [round(max((v - c for v, _ in r), key=abs), 1) if r else None for r in rows]
            fit = _stance_fit(feet, N, H, G, sign, c)
    return {"moves": [round(float(m), 1) for m in moves], "dev": dev, "fit": fit,
            "feet": [[(f["back"], f["front"], ("か" if f["back_on"] else "") + ("つ" if f["front_on"] else "")) for f in fs]
                     for fs in feet],
            "guessed": [i for i, ds in enumerate(cands) if not ds]}


def _bash() -> str:
    for p in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe",
              Path(r"C:\Program Files\Git\usr\bin\bash.exe"),
              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "bin" / "bash.exe"):   # 自分だけに入れた Git for Windows
        if p.exists():
            return str(p)
    b = shutil.which("bash")
    if b and "system32" not in b.lower():  # Windows の bash.exe（WSL）は使わない
        return b
    raise SystemExit("bash が見つかりません（Windows は Git for Windows を入れてください）")


def _gen_script() -> Path:
    """1 枚描くスクリプト: 環境変数 CELKIT_GEN → Claude Code の codex-image スキル → 同梱の celkit/tools/gen-codex.sh の順に探す"""
    skill = Path.home() / ".claude" / "skills" / "codex-image" / "gen.sh"
    bundled = Path(__file__).resolve().parent / "tools" / "gen-codex.sh"
    g = Path(os.environ["CELKIT_GEN"]) if os.environ.get("CELKIT_GEN") else skill if skill.exists() else bundled
    if not g.exists():
        raise SystemExit(f"描く道具が見つかりません: {g}\n  環境変数 CELKIT_GEN に、`<出力.png> \"<指示>\" [見本.png ...]` で 1 枚描くスクリプトを指定してください。")
    return g


def _generate(out: Path, prompt: str, refs: list[Path]) -> tuple[bool, str]:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.png")
    cmd = [_bash(), _gen_script().as_posix(), tmp.as_posix(), prompt, *[r.as_posix() for r in refs]]
    try:
        r = subprocess.run(cmd, cwd=tempfile.gettempdir(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
    except subprocess.TimeoutExpired:
        return False, "時間切れ（20 分）"
    if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
        swap_in(tmp, out)
        return True, ""
    tmp.unlink(missing_ok=True)
    tail = " ".join((r.stderr or "").strip().splitlines()[-3:])
    return False, tail[-300:]


# ---------- 描く ----------

class Job:
    def __init__(self, P, pose, kind, refs, prompt, rel=None):
        self.P, self.pose, self.kind, self.refs, self.prompt, self.rel, self.blink = P, pose, kind, refs, prompt, rel, False


def _ready_jobs(art: Path, P: dict, have: set, only: set | None) -> list[Job]:
    """いま描ける絵（見本が全部そろっている絵）。"""
    D = P["draw"]
    jobs = []
    for pose, K in (D.get("keys") or {}).items():
        if pose in have or (only and pose not in only):
            continue
        src = K.get("from") or P["base"]
        if src in have:
            jobs.append(Job(P, pose, "原画", [src], key_prompt(P, pose)))
    for B in _between_specs(D):
        if B["a"] not in have or B["b"] not in have:
            continue
        pos = {0.0: B["a"], 1.0: B["b"]}
        for f, n in zip(B["at"], B["names"]):
            if n in have:
                pos[f] = n
        cands = []
        for f, n in zip(B["at"], B["names"]):
            if n in have or (only and n not in only):
                continue
            L = max(p for p in pos if p < f)
            R = min(p for p in pos if p > f)
            rel = (f - L) / (R - L)
            cands.append((round(abs(rel - 0.5), 6), rel, n, pos[L], pos[R], f))
        if not cands:
            continue
        cands.sort()
        best = cands[0][0]
        for d, rel, n, l, r, f in cands:
            # 真ん中の絵から描く（真ん中どうしは並べて描く）。真ん中でない絵（2 枚のときの 1/3）は 1 枚だけ描き、
            # 残りはそれと次の絵の「真ん中」として描く（真ん中の指示のほうが、形がそろいやすい）
            if d <= best + 0.01 and (d < 0.01 or n == cands[0][2]):
                mid = abs(f - 0.5) < 1e-6
                blink = B["blink"] and mid  # 目パチは真ん中の絵だけ（そのまわりの絵は、真ん中から割るので半目になる）
                prompt = between_prompt(P, l, r, rel, B["hint"], blink, B["mid"] if mid else "")
                jobs.append(Job(P, n, "中割り", [l, r], prompt, rel))
                jobs[-1].blink = blink
    for M in _move_specs(D):  # 動きの紙: 見本（model か基準のポーズ）と下絵で、紙ごと 1 回で描かせる
        ref = M["ref"] or P["base"]
        if ref not in have or all(n in have for n in M["names"]):
            continue
        if M["ends"] and any(e not in have for e in M["ends"]):   # 原画と原画の間の紙は、両はしの原画が描けてから
            continue
        if only and not (set(M["names"]) & only) and M["name"] not in only:
            continue
        j = Job(P, f"{M['name']}_sheet", "動きの紙", [ref], move_prompt(P, M))
        j.move = M
        jobs.append(j)
    for C in _cycle_specs(D):
        if C.get("swing") is not None:  # 腰から上の歩き: 1 枚ずつ、体の絵（from）と腕の下絵から描かせる（互いには見本にしない）
            src = C.get("from") or P["base"]
            if src not in have:
                continue
            from .art import cut
            body = cut(art / P["cels"][src] if src in P["cels"] else drawn_file(art, P, src), "green")
            for i, n in enumerate(C["names"]):
                if n in have or (only and n not in only and C["name"] not in only):
                    continue
                j = Job(P, n, "腕の振り", [src], swing_prompt(P, C, i, body))
                j.cycle, j.index = C, i
                jobs.append(j)
            continue
        if P["base"] not in have:
            continue
        for si in range(len(C["sheets"])):
            mine = [n for n, k in zip(C["names"], C["sheet_of"]) if k == si]
            if all(n in have for n in mine):
                continue
            if only and not (set(mine) & only) and C["name"] not in only:
                continue
            j = Job(P, f"{C['name']}_s{si + 1}", "繰り返し", [P["base"]], sheet_prompt(P, C, si))
            j.cycle, j.sheet, j.names = C, si, mine
            jobs.append(j)  # 紙どうしは見本にしないので、並べて描ける
    return jobs


def run(scene_dir: str, only: list[str] | None = None, jobs: int = 2, dry: bool = False, redo: list[str] | None = None,
        place: bool = False, retry: int = 1, clean: bool = False, nb3: bool = False) -> None:
    """nb3: どの絵も Nano Banana 3 で描く（中割りの紙は nb3 でしか描かない。--clean と使うと Nano Banana 3 でなぞらせる）。
    place: 描かずに、もう描けた絵（src/draw/raw/）だけを置き直す・切り分ける。"""
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    logp = art / "src" / "draw" / "draw.json"
    log = read_json(logp) if logp.exists() else {}
    people = [P for P in spec.get("poses", []) if P.get("draw")]
    if not people:
        print("  art.json の poses に draw がありません")
        return
    for P in people:
        check_draw(P)
        _check_base(art, P)
    # 描き直す・置き直す絵は、先に消さない。gone（人, ポーズ）は、新しい絵ができるまで「まだない絵」として扱うだけで、前の絵は残しておく。
    # 入れかえるときは、前の絵を src/before/ に写す。again は、描き直す元の絵（raw）
    gone, again, asked, before = set(), set(), {}, Before(art)
    want = set(only) if only else None
    can_ask = [n for P in people for n in [*_drawn_names(P["draw"]), *(S["name"] for S in [*_move_specs(P["draw"]), *_cycle_specs(P["draw"])])]]
    short = [n[len(P["name"]) + 1:] for n in only or [] if n not in can_ask for P in people if n.startswith(P["name"] + "_") and n[len(P["name"]) + 1:] in can_ask]
    must_know([n for n in only or [] if not any(n in P["cels"] for P in people)], can_ask, what="draw で描く絵",
              more=f"。--only には、人の名前を付けずに書きます: {'・'.join(dict.fromkeys(short))}" if short else "")
    for name in redo or []:  # 描き直す（"neko_look" のように 人_ポーズ。紙は woman_stand_sheet・hikari_walk_s1）
        hit = False
        for P in people:
            pose = name[len(P["name"]) + 1 :] if name.startswith(P["name"] + "_") else ""
            poses, sheet = _redo_poses(P, pose)
            if not poses:
                continue
            hit = True
            asked.setdefault(name, set()).update(f"{P['name']}_{q}" for q in poses)
            if pose in P["cels"]:
                raise SystemExit(f"{name} は、cels に手で用意した絵（{P['cels'][pose]}）があるので、描き直しません。描かせるなら、cels から外してください")
            gone |= {(P["name"], q) for q in poses}
            if want is not None:
                want |= set(poses)
            raw = art / "src" / "draw" / "raw" / f"{name}.png"
            if sheet and (raw.with_name(f"{P['name']}_{sheet}.png")).exists():
                print(f"  {name}: 紙 {P['name']}_{sheet} から切り分け直す（描き直すなら --redo {P['name']}_{sheet}）")
            elif not place:                            # --place は描かない: いまある元の絵（raw）から置き直す
                again.add(raw)
                print(f"  {name}: 描き直す")
        if not hit:
            raise SystemExit(f"--redo に書いた「{name}」という絵がありません（人の名前から書きます。あるのは "
                             + "・".join([f"{P['name']}_{n}" for P in people for D in (P["draw"],) for n in
                                         [*(f"{M['name']}_sheet" for M in _move_specs(D)), *(f"{C['name']}_s{i + 1}" for C in _cycle_specs(D) for i in range(len(C["sheets"]))),
                                          *(D.get("keys") or {}), *(x for B in _between_specs(D) for x in B["names"])]][:40]) + "）")

    def file_of(P, pose):
        return art / P["cels"][pose] if pose in P["cels"] else drawn_file(art, P, pose)

    def have_of(P):
        return {p for p in P["cels"]} | {p for p in drawn_poses(P)[0]
                                         if drawn_file(art, P, p).exists() and (P["name"], p) not in gone}

    if gone and not place:                             # 描き直すと決めた絵が、残りの絵から描けるか（何も描かないうちに）
        for P in people:
            can = _can(P, have_of(P), _wanted(P, want))
            stuck = sorted(q for n, q in gone if n == P["name"] and q not in can)
            if stuck:
                raise SystemExit(f"描き直せません: {_why_not(P, stuck, can)}。おたがいを見本にしていたり、見本もいっしょに描き直す絵だったりすると、描く順が決まりません。\n"
                                 "    前の絵は、そのまま残しています。art.json の draw の from（見本）を、cels の絵か、先に描ける絵に直してください"
                                 + ("（--only に入れていない絵は描かないので、見本に使えません）" if want is not None else ""))
    if place and not dry:  # 描き直さずに、描けた絵（raw）から置き直す（lock や色の直しを変えたとき）
        for P in people:
            for C in _cycle_specs(P.get("draw") or {}):  # 繰り返しの紙: 描けた紙があれば、切り分け直す
                for si in range(len(C["sheets"])):
                    if (art / "src" / "draw" / "raw" / f"{P['name']}_{C['name']}_s{si + 1}.png").exists():
                        gone |= {(P["name"], n) for n, k in zip(C["names"], C["sheet_of"]) if k == si and (not only or n in only or C["name"] in only)}
            for M in _move_specs(P.get("draw") or {}):
                if (art / "src" / "draw" / "raw" / f"{P['name']}_{M['name']}_sheet.png").exists() and (not only or M["name"] in only):
                    gone |= {(P["name"], n) for n in M["names"]}
            for pose in drawn_poses(P)[0]:
                f = drawn_file(art, P, pose)
                if (f.parent / "raw" / f.name).exists() and (not only or pose in only):
                    gone.add((P["name"], pose))
    unclean = []                                       # 清書できなかった紙
    if clean:   # 4K の清書（お金がかかる）。清書した紙の絵は、清書から切り分け直す
        gone |= {(P["name"], n) for P, M in clean_moves(art, people, set(only) if only else None, dry, nb3, again, unclean) for n in M["names"]}

    def raw_of(job: Job) -> Path:
        return art / "src" / "draw" / "raw" / f"{job.P['name']}_{job.pose}.png"

    def to_draw(job: Job) -> bool:
        """描かせる絵か（元の絵 raw がないか、描き直すと決めた絵）"""
        return not raw_of(job).exists() or raw_of(job) in again

    def settle(new: Path, dst: Path, keep: bool = True) -> None:
        """描けた絵 new（と、頼んだ文）を dst と入れかえる。前の絵は控えへ写す（keep=False: 同じ回の描き直しなので、写さない）"""
        put = before.put if keep else swap_in
        put(new, dst)
        a, b = new.with_suffix(".prompt.txt"), dst.with_suffix(".prompt.txt")
        if a.exists():
            put(a, b)
        elif b.exists() and keep:                      # 前の絵の頼んだ文を、新しい絵の横に残さない
            before.away(b)

    def draw_raw(job: Job, prompt: str, ins: list[Path], keys: list[np.ndarray] = ()) -> tuple[bool, str]:
        """1 枚描かせて raw に置く。前の raw は、描けてから入れかえる"""
        raw = raw_of(job)
        new = raw.with_name(raw.stem + ".new.png")
        ok, err = generate(job, new, prompt, ins, keys)
        if ok:
            settle(new, raw)
            again.discard(raw)
            big = raw.with_name(raw.stem + "_4k.png")
            if job.kind == "動きの紙" and big.exists():   # 4K の清書は、前の紙のもの。残すと、描き直した紙でなく、前の清書から切り分けてしまう
                before.away(big)
                before.away(big.with_suffix(".prompt.txt"))
                print(f"      {big.name} は、前の紙の清書なので、控えへ移した（この紙も清書するなら --clean）")
        return ok, err

    def put_poses(P: dict, ims, keep: bool = True) -> None:
        """切り分けた絵を、みな書き終えてから、前の絵と入れかえる"""
        import cv2
        new = []
        for n, im in ims:
            f = drawn_file(art, P, n)
            f.parent.mkdir(parents=True, exist_ok=True)
            cv2.imencode(".png", im)[1].tofile(str(half(f)))
            new.append((n, f))
        for n, f in new:
            (before.put if keep else swap_in)(half(f), f)
            gone.discard((P["name"], n))

    nb3_down = {"why": ""}   # Nano Banana 3 が使えなかったら、この回はもう頼まない（gpt-image にも替えない）

    def generate(job: Job, raw: Path, prompt: str, ins: list[Path], keys: list[np.ndarray] = ()) -> tuple[bool, str]:
        """1 枚描かせて raw に置く。--nb3 なら、どの絵も Nano Banana 3 で（使えなければ、ほかの道具に替えずに止まる）。"""
        if not nb3:
            return _generate(raw, prompt, ins)
        if nb3_down["why"]:
            return False, f"描かない（{nb3_down['why']}）"
        ok, err, u = _generate_nb3(raw, prompt, ins, keys, sheet=job.kind == "繰り返し")
        if not ok:
            nb3_down["why"] = err
            return False, err
        was = getattr(job, "nb3", None) or {}
        job.nb3 = {k: round((was.get(k) or 0) + (u.get(k) or 0), 3) for k in ("seconds", "dollars")}
        return True, ""

    def sheet_inputs(job: Job) -> list[Path]:
        """歩きの紙に渡す見本: 基準の絵と、棒人間の下絵"""
        P, C, si = job.P, job.cycle, job.sheet
        box, s = _crop_box(art, P)
        ins = [_prep(art, file_of(P, P["base"]), box, s, art / "src" / "draw" / "in" / f"{P['name']}_{P['base']}.png")]
        G = C.get("guide")
        if G:  # 棒人間の下絵（足の運びをコードで決める。celkit/guide.py）
            from .guide import draw_walk_sheet
            if G["type"] != "walk":
                raise SystemExit(f"guide の type は walk だけです: {G}")
            gp = art / "src" / "draw" / "in" / f"{P['name']}_{C['name']}_guide{si + 1}.png"
            gp.parent.mkdir(parents=True, exist_ok=True)
            first = sum(len(x) for x in C["sheets"][:si])
            hh, ww = _imread(file_of(P, P["base"])).shape[:2]
            draw_walk_sheet(gp, first, len(C["sheets"][si]), len(C["names"]), (ww, hh), stride=G["stride"],
                            facing=C["facing"], bob=G["bob"], lift=G["lift"])
            ins.append(gp)
        return ins

    def do_sheet(job: Job):
        P, C, raw = job.P, job.cycle, raw_of(job)
        ins = sheet_inputs(job)
        t0 = time.time()
        job.fresh = to_draw(job)
        if job.fresh:
            ok, err = draw_raw(job, job.prompt, ins)
            if not ok:
                return job, None, err
        R = place_sheet(art, P, C, raw, job.names)
        put_poses(P, R.pop("ims", ()))

        def worst(R):  # 下絵と背の高さ（上下のゆれ）がいちばん違う絵のずれ
            return max((abs(f["h_rel"] - f["want"]) for f in R.get("figs", []) if "want" in f), default=0.0) if R.get("ok") else 9.0

        n = 0
        while job.fresh and n < retry and worst(R) > SHEET_TOL:
            # 描き直す: 沈みすぎ（はずむ）・伸びすぎの絵を、文で知らせる
            n += 1
            notes = []
            for f in R.get("figs", []):
                if "want" not in f or abs(f["h_rel"] - f["want"]) <= SHEET_TOL:
                    continue
                i = job.names.index(f["name"]) + 1
                if f["h_rel"] < f["want"]:
                    notes.append(f"In drawing {i} the character is too low (the knees are bent too much): draw the character "
                                 f"almost as tall as in the tallest drawing, the knees only very slightly bent.")
                else:
                    notes.append(f"In drawing {i} the character is too tall: bend the knees a little more.")
            if not R.get("ok"):
                notes.append(f"Last time the drawings touched or overlapped: keep wide empty space between them.")
            new = raw.with_name(raw.stem + ".new.png")   # よかったときだけ入れかえる
            ok, err = generate(job, new, job.prompt + " " + " ".join(notes), ins)
            if not ok:
                break
            R2 = place_sheet(art, P, C, new, job.names)
            R2["first"], ims = round(worst(R), 3), R2.pop("ims", ())
            if worst(R2) <= worst(R):
                settle(new, raw, keep=False)
                put_poses(P, ims, keep=False)
                R = R2
                R["redrawn"] = True
            else:
                new.unlink()
                new.with_suffix(".prompt.txt").unlink(missing_ok=True)
                R["first"] = R2["first"]
        R["sec"] = round(time.time() - t0)
        return job, R, ""

    def move_inputs(job: Job):
        """動きの紙に渡す見本の絵（image 1 から順に）。足りないときは (None, わけ)"""
        P, M = job.P, job.move
        D = P["draw"]
        if D.get("model"):   # 人物の見本の絵（高い解像度の 1 人の絵）。省くと基準のポーズの crop
            ins = [art / D["model"]]
        else:
            box, s = _crop_box(art, P)
            ins = [_prep(art, file_of(P, job.refs[0]), box, s, art / "src" / "draw" / "in" / f"{P['name']}_{job.refs[0]}.png")]
        if M.get("guide"):
            g = art / M["guide"]
            if not g.exists():
                return None, f"下絵がない: {g}"
            if M.get("ends") and (dry or to_draw(job)):
                if g.with_suffix(".json").exists():
                    g = _ends_guide(art, P, M)   # はしのます目に、了承した原画を貼った下絵
                else:   # .json のない下絵（顔の向きの、原画をゆがめた下書きなど）は、はしの原画をもう貼ってあるものとして、そのまま渡す
                    print(f"      {P['name']}_{job.pose}: 下絵の {g.with_suffix('.json').name} がないので、はしの原画は貼らずに渡します"
                          f"（{g.name} の最初と最後のます目に、原画 {'・'.join(M['ends'])} を自分で貼っておく）")
            ins.append(g)
        for r in M["refs"]:   # 見本に足す絵（原画の紙など）
            if not (art / r).exists():
                return None, f"見本がない: {art / r}"
            ins.append(art / r)
        return ins, ""

    def end_keys(job: Job):
        """中割りの紙のはしの原画の、いちばん細かい絵（Nano Banana 3 に、下絵とは別に細かいまま渡す）"""
        M = job.move
        return [_hires_figure(art, job.P, e) for e in M["ends"]] if M.get("ends") else []

    def do_move(job: Job):
        P, M = job.P, job.move
        ins, err = move_inputs(job)
        if ins is None:
            return job, None, err
        raw = raw_of(job)
        t0 = time.time()
        job.fresh = to_draw(job)
        if job.fresh:
            keys = []
            if nb3:
                keys = end_keys(job)
                if any(k is None for k in keys):
                    return job, None, "はしの原画の絵がない"
                job.prompt = nb3_move_prompt(P, M, len(ins) + 1)
            elif M.get("ends"):   # 中割りの紙は gpt-image（Codex）で描かない
                return job, None, NO_GPT_INBETWEEN
            ok, err = draw_raw(job, job.prompt, ins, keys)
            if not ok:
                return job, None, err
        big = raw.with_name(raw.stem + "_4k.png")   # 4K の清書（--clean）があれば、そちらから切り分ける
        R = place_moves(art, P, M, big if (M["clean"] and big.exists()) else raw, _imread(file_of(P, job.refs[0])))
        put_poses(P, R.pop("ims", ()))
        R["sec"] = round(time.time() - t0)
        R["src"] = (big if (M["clean"] and big.exists()) else raw).name
        if not R["ok"] and R["src"] == big.name:
            R["why"] += f"。切り分けたのは 4K の清書 {big.name} です。清書がくずれているなら、消してから --place で、清書の前の紙から切り分けます"
        return job, R, ""

    def one_inputs(job: Job) -> tuple[list[Path], list[Path]]:
        """原画・中割り・腕の振りに渡す見本: 元の絵（中割りは前後の 2 枚）と、腕の振りなら腕の下絵"""
        P = job.P
        box, s = _crop_box(art, P)
        ins = [_prep(art, file_of(P, r), box, s, art / "src" / "draw" / "in" / f"{P['name']}_{r}.png") for r in job.refs]
        extra = []
        if job.kind == "腕の振り":  # 腕の下絵（手前の腕は赤、奥は青、体は灰色の板）を 2 枚目の見本にする
            from .art import cut
            from .guide import draw_swing_guide
            C, Sw = job.cycle, job.cycle["swing"]
            gp = art / "src" / "draw" / "in" / f"{P['name']}_{job.pose}_guide.png"
            gp.parent.mkdir(parents=True, exist_ok=True)
            draw_swing_guide(gp, cut(file_of(P, job.refs[0]), "green"), Sw["arm"], job.index / len(C["names"]), Sw,
                             C["facing"], Sw.get("width"), Sw.get("erase"))
            extra = [_prep(art, gp, box, s, gp.with_name(gp.stem + "_in.png"))]
        return ins, extra

    def do(job: Job):
        if job.kind == "繰り返し":
            return do_sheet(job)
        if job.kind == "動きの紙":
            return do_move(job)
        P, raw = job.P, raw_of(job)
        box, _ = _crop_box(art, P)
        ins, extra = one_inputs(job)
        head, head_from = P["draw"].get("head"), None
        if job.kind == "腕の振り":
            head, head_from = job.cycle.get("head"), job.refs[0]
        t0 = time.time()
        job.fresh = to_draw(job)
        if job.fresh:
            ok, err = draw_raw(job, job.prompt, ins + extra)
            if not ok:
                return job, None, err
        out = drawn_file(art, P, job.pose)

        def place_best(src: Path):
            """描けた絵 src を重ねる（中割りは、前後の見本のうち、よく合うほうに）→ (合い方, 重ねた絵)。前の絵は、まだそのまま"""
            tries = []
            for i, ref_in in enumerate(ins):
                tmp = out.with_name(f"{out.stem}.try{i}.png")
                tries.append((_place(art, P, src, ref_in, tmp, head, head_from), tmp))
            good = [i for i, t in enumerate(tries) if t[0].get("ok")]
            bi = max(good, key=lambda i: tries[i][0]["inliers"]) if good else None
            for i, (_, tmp) in enumerate(tries):
                if i != bi:
                    tmp.unlink(missing_ok=True)
            if bi is None:
                return None, None
            R, tmp = dict(tries[bi][0]), tries[bi][1]
            R["on"] = job.refs[bi]
            if job.kind == "中割り":  # 割りの点検
                sp = split_of(_imread(file_of(P, job.refs[0])), _imread(tmp), _imread(file_of(P, job.refs[1])), box)
                if sp is not None:
                    R["split"], R["want"] = round(sp, 3), round(job.rel, 3)
            return R, tmp

        R, tmp = place_best(raw)
        if R is None:
            return job, {"ok": False}, ""
        before.put(tmp, out)
        gone.discard((P["name"], job.pose))
        n = 0
        while job.fresh and n < retry and "split" in R and abs(R["split"] - R["want"]) > SPLIT_TOL:
            # ねらった位置からずれていたら、どちらにずれたかを書き足して描き直し、近いほうを残す
            n += 1
            new = raw.with_name(raw.stem + ".new.png")
            prompt = job.prompt + " " + fix_note(R["split"], R["want"], job.blink)
            ok, err = generate(job, new, prompt, ins)
            R2, tmp = place_best(new) if ok else (None, None)
            if R2 is not None and abs(R2.get("split", 9) - R2.get("want", 0)) < abs(R["split"] - R["want"]):
                settle(new, raw, keep=False)
                swap_in(tmp, out)
                R2["first"] = R["split"]
                R, job.prompt = R2, prompt
            else:
                for f in (new, new.with_suffix(".prompt.txt"), *([tmp] if tmp else [])):
                    f.unlink(missing_ok=True)
                R["retry"] = "描き直しても近づかなかった" if ok else f"描き直せなかった {err}"
                break
        R["redrawn"] = n
        R["sec"] = round(time.time() - t0)
        return job, R, ""

    total_new, new, failed = 0, set(), []              # new: この回に置けた絵（人, 絵の名前）。failed: 描けない・置けないまま終わった絵
    while True:
        batch = []
        for P in people:
            batch += _ready_jobs(art, P, have_of(P), want)
        if place and not dry:   # 置き直すだけ: 描けた絵（raw）のないものは、描かずに残す
            yet = [j for j in batch if not raw_of(j).exists()]
            batch = [j for j in batch if raw_of(j).exists()]
            if not batch and yet and not total_new:
                print("  置く絵がありません（--place は描きません）。描けた絵を、この名前で置いてください:\n"
                      + "\n".join(f"    {raw_of(j)}（{j.kind}）" for j in yet))
        if not batch:
            break
        if dry:
            for j in batch:
                if nb3:   # Nano Banana 3 に渡す絵と文を、そのまま 1 つのフォルダに出す（Google Flow で描かせるときにも使う）
                    keys, err = [], ""
                    if j.kind == "動きの紙":
                        ins, err = move_inputs(j)
                        keys = end_keys(j) if ins is not None else []
                    elif j.kind == "繰り返し":
                        ins = sheet_inputs(j)
                    else:
                        ins = [q for part in one_inputs(j) for q in part]
                    if ins is None or any(k is None for k in keys):
                        print(f"\n  [{j.kind}] {j.P['name']}_{j.pose}: {err or 'はしの原画の絵がない'}")
                        continue
                    if j.kind == "動きの紙":
                        j.prompt = nb3_move_prompt(j.P, j.move, len(ins) + 1)
                    kit = art / "src" / "draw" / "nb3" / f"{j.P['name']}_{j.pose}"
                    kit.mkdir(parents=True, exist_ok=True)
                    import cv2
                    imgs = [_imread(p) for p in ins] + keys
                    for old in kit.glob("image*.png"):
                        old.unlink()
                    for i, im in enumerate(imgs):
                        cv2.imencode(".png", im)[1].tofile(str(kit / f"image{i + 1}.png"))
                    (kit / "prompt.txt").write_text(j.prompt + "\n", encoding="utf-8")
                    print(f"\n  [{j.kind}・Nano Banana 3] {j.P['name']}_{j.pose}\n    {j.prompt}\n"
                          f"    渡す絵と文: {kit}（{in_order(kit)}。縦横比は {_nb3_aspect(imgs, len(ins), j.kind == '繰り返し')}）\n"
                          f"    Google Flow で描かせたら、出た絵を {raw_of(j)} に置いて、--place で"
                          + ("切り分ける" if j.kind in ("動きの紙", "繰り返し") else "元の絵に重ねる"))
                    continue
                print(f"\n  [{j.kind}] {j.P['name']}_{j.pose}  見本: {', '.join(j.refs)}\n    {j.prompt}")
                if j.kind == "繰り返し" and j.cycle.get("guide") and file_of(j.P, j.P["base"]).is_file():
                    print(f"    棒人間の下絵: {sheet_inputs(j)[-1]}")   # 足の運びを、絵を描く前に見られるように
                if j.kind == "動きの紙" and j.move.get("ends") and not nb3:
                    print(f"    ⚠ {NO_GPT_INBETWEEN}")
            print("\n  （--dry: 描かずに、最初に描く絵の指示だけ出しました。中割りは、前の絵ができてから順に描きます）")
            return
        print(f"  {len(batch)} 枚を{'置き直す' if place else '描く'}: " + "、".join(f"{j.P['name']}_{j.pose}（{j.kind}）" for j in batch)
              + ("。Nano Banana 3 で描く（お金がかかる。4K の絵 1 枚 約 0.2 ドル。描き直しも同じだけかかる。--retry 0 で描き直さない）"
                 if nb3 and any(to_draw(j) for j in batch) else ""))
        fails, tried = 0, [f"{j.P['name']}_{j.pose}" for j in batch]
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
            for job, R, err in ex.map(do, batch):
                key = f"{job.P['name']}_{job.pose}"
                if R is None:
                    fails += 1
                    print(f"  ✗ {key}: 描けなかった {err}")
                    continue
                u = getattr(job, "nb3", None)
                tool = {"tool": "nb3", "nb3": {"sec": u["seconds"], "dollars": u["dollars"]}} if u else {}
                if u:
                    print(f"      Nano Banana 3（{NB3_SIZE}）: {u['seconds']} 秒、約 {u['dollars']} ドル")
                if job.kind == "動きの紙":
                    if R.get("ok"):
                        total_new += len(R["figs"])
                        new |= {(job.P["name"], f["name"]) for f in R["figs"]}
                        print(f"  ✓ {key}: {len(R['figs'])} 枚に切り分けた（倍率 {R['scale']}）。背の高さ "
                              + " ".join(f"{f['name']} {f['h']:.3f}" for f in R["figs"])
                              + (f"  色の直し RGB {R['figs'][0]['color']}" if R["figs"][0]["color"] else ""))
                        if R.get("small"):
                            print(f"      {R['small']}")
                        for e in R.get("ends", []):   # 紙のはしの絵（描き直された原画）と、了承した原画の重なり
                            print(f"      はしの {e['name']}: 原画との重なり {e['iou']:.2f}、頭の横 {e['dx']:+.0f} px、"
                                  f"てっぺん {e['dtop']:+d} px、背 {e['h']:.3f} 倍"
                                  + (f'  ⚠ 大きさが原画と違う。この紙に "ref": "{job.move["ends"][0]}" を書いて --redo {key} --place'
                                     if abs(e["h"] - 1) > 0.04 and job.move.get("ref") != job.move["ends"][0] else ""))
                    else:
                        fails += 1
                        print(f"  ✗ {key}: {R['why']}（src/draw/raw/ に描けた紙はある。--redo {key} で描き直す）")
                    old = log.get(key, {}) if not getattr(job, "fresh", True) else {}
                    log[key] = {"kind": job.kind, "refs": job.refs, "prompt": old.get("prompt", job.prompt),
                                **R, **tool, "at": time.strftime("%Y-%m-%d %H:%M")}
                    logp.parent.mkdir(parents=True, exist_ok=True)
                    write_json(logp, log)
                    continue
                if job.kind == "繰り返し":
                    if R.get("ok"):
                        total_new += len(R["figs"])
                        new |= {(job.P["name"], f["name"]) for f in R["figs"]}
                        print(f"  ✓ {key}: {len(R['figs'])} 枚に切り分けた（倍率 {R['scale']}）。背の高さ "
                              + " ".join(f"{f['name']} {f['h']:.3f}" for f in R["figs"])
                              + (f"（1 回目は下絵とのずれ {R['first']}、描き直した）" if R.get("redrawn") else
                                 f"（描き直しも下絵とのずれ {R['first']} で、1 回目のほうがよかった）" if R.get("first") is not None else ""))
                        if R.get("small"):
                            print(f"      {R['small']}")
                        hd = [f for f in R["figs"] if f.get("head")]
                        if hd:  # 頭を基準のポーズの頭に貼りかえた: 描けた頭の大きさ（基準を 1）と、形の合わない所の割合
                            print("    頭を貼りかえた（描けた頭の大きさ・形の合わない割合）: " + "、".join(
                                f"{f['name']} {f['head']['size']:.2f}・{f['head']['fit']:.2f}" for f in hd))
                        bob = [f for f in R["figs"] if "want" in f and abs(f["h_rel"] - f["want"]) > SHEET_TOL]
                        if bob:  # 上下のゆれが下絵より大きい（小さい）絵。ゆれが大きいと、はずむように見える
                            print("    ⚠ 下絵と背の高さが違う: " + "、".join(
                                f"{f['name']} {f['h_rel']:.3f}（下絵 {f['want']:.3f}）" for f in bob)
                                + f"。--redo {key} で描き直せる")
                    else:
                        fails += 1
                        print(f"  ✗ {key}: {R['why']}（src/draw/raw/ に描けた紙はある。--redo {key} で描き直す）")
                    old = log.get(key, {}) if not getattr(job, "fresh", True) else {}
                    log[key] = {"kind": job.kind, "refs": job.refs, "prompt": old.get("prompt", job.prompt),
                                **R, **tool, "at": time.strftime("%Y-%m-%d %H:%M")}
                    logp.parent.mkdir(parents=True, exist_ok=True)
                    write_json(logp, log)
                    continue
                w = _warn(R)
                if R.get("ok"):
                    total_new += 1
                    new.add((job.P["name"], job.pose))
                    sp = ""
                    if "split" in R:
                        sp = f" 割り {R['split']:.2f}（ねらい {R['want']:.2f}" + (
                            f"、1 回目 {R['first']:.2f} から描き直した）" if R.get("first") is not None else "）")
                    print(f"  ✓ {key}: 大きさ {R['size']:.3f} 回転 {R['rot']:+.2f}° 合う点 {R['inliers']}{sp}"
                          + (f" 色の直し RGB {R['color']}" if R.get("color") else "") + (f"  ⚠ {w}" if w else ""))
                    if R.get("small"):
                        print(f"      {R['small']}")
                    if job.blink and "割りの位置" in w:
                        print(f"      {BLINK_NOTE}")
                else:
                    fails += 1
                    print(f"  ✗ {key}: {w}（src/draw/raw/ に描けた絵はある）\n"
                          "      lock（動かない所）を広げるか、足もとで合わせる「動きの紙」（draw.moves の align: \"feet\"。合う点を使わない）で描く。"
                          "描かせた絵なら --redo で描き直す")
                old = log.get(key, {}) if not getattr(job, "fresh", True) else {}  # 置き直しだけなら、描かせた時の指示を残す
                log[key] = {"kind": job.kind, "refs": old.get("refs", job.refs), "prompt": old.get("prompt", job.prompt),
                            **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in R.items() if k != "M"},
                            **tool, "warn": w, "at": time.strftime("%Y-%m-%d %H:%M")}
                logp.parent.mkdir(parents=True, exist_ok=True)
                write_json(logp, log)
        if fails == len(batch):
            failed = tried
            if place:
                print("  この回は 1 枚も置けなかったので止めます（上のわけを直してから、もう一度 --place）。")
            else:
                print("  この回は 1 枚も描けなかったので止めます（画像の枠が尽きたときなど）。同じコマンドで続きから描けます。")
            break
    left = [f"{P['name']}_{p}" for P in people for p in pose_cels(art, P)[3]]
    stay = [f"{P['name']}_{p}" for P in people for p in drawn_poses(P)[0] if (P["name"], p) in gone and drawn_file(art, P, p).exists()]
    print(f"  {'置いた' if place else '描いた'}絵 {total_new} 枚。" + (f"まだない絵: {'、'.join(left)}" if left else "" if stay else "全部そろいました。次は python -m celkit art（film で撮るなら、src/draw/ の絵をそのまま film の層に書けます）"))
    for P in people:                                   # 枚数が足りないまま尺をのばさないように、動きごとの目安を出す
        D = P["draw"]
        for what, names, more in [*((f"動き {M['name']}", M["names"], len(M["ends"] or [])) for M in _move_specs(D)), *((f"繰り返し {C['name']}", C["names"], 0) for C in _cycle_specs(D)),
                                  *((f"{B['a']} → {B['b']}", B["shown"], 2) for B in _between_specs(D) if not B["blink"])]:
            if any((P["name"], n) in new for n in names) and len(names) + more > 2:
                print(f"    {P['name']} の{what}: {timing(len(names) + more)}")
    for P in people:                                   # 待っていても、描く順が来ない絵
        can = _can(P, have_of(P) | {q for n, q in gone if n == P["name"]})
        no = [n for n in pose_cels(art, P)[3] if n not in can]
        if _why_not(P, no, can):
            print(f"  ⚠ 見本がそろわないので、このままでは描けません: {_why_not(P, no, can)}。art.json の draw の from（見本）を、cels の絵か、先に描ける絵に直してください")
    if stay:
        more = [] if place else [n for n, q in asked.items() if q & set(stay)]
        print(f"  ⚠ {'描き直せ' if more else '置き直せ'}なかった絵 {len(stay)} 枚は、前の絵のまま残しています: {'、'.join(stay)}"
              + (f"\n    もう一度描かせるなら --redo {' '.join(more)}" if more else ""))
    if failed or unclean:                              # 続けて動かす台本や自動の点検が、できたと思って先へ進まないように、失敗で終わる
        raise SystemExit("。".join(f"{what}があります: {'、'.join(names)}（上の ✗）" for what, names in
                                  ((f"{'置けなかった' if place else '描けなかった'}絵", failed), ("清書できなかった紙", unclean)) if names))


def check(scene_dir: str) -> None:
    """描けた中割りの割りを測って出す（描かない）。中割りごとに、前後の絵（描かせた見本）の間のどこにいるか（割り）と、
    はじめから終わりまでのどこにいるか（位置）。組ごとに、続けて見せる絵どうしの跳びの大きさ。
    動きの紙（draw.moves）は、割りのねらいが下絵にあるので、続けて見せる絵どうしの跳びだけを出す。"""
    said = False
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    logp = art / "src" / "draw" / "draw.json"
    log = read_json(logp) if logp.exists() else {}
    for P in [P for P in spec.get("poses", []) if P.get("draw")]:
        _check_base(art, P)
        box, _ = _crop_box(art, P)

        def img(pose):
            f = art / P["cels"][pose] if pose in P["cels"] else drawn_file(art, P, pose)
            return _imread(f) if f.exists() else None

        for M in _move_specs(P["draw"]):
            said = True
            names = _move_cells(M)
            ims = [img(n) for n in names]
            yet = [n for n, i in zip(names, ims) if i is None]
            if yet:
                print(f"  {P['name']}: 動きの紙 {M['name']} はまだそろっていない（{'、'.join(yet)}）")
                continue
            print(f"  {P['name']}: 動きの紙 {M['name']}（{' → '.join(names)}）")
            j = jumps(ims, box) if len(ims) > 2 else []
            print("    跳び   " + (" ".join(f"{v * 100:3.0f}%" for v in j) + "（となりの絵との変わり方。合わせて 100%）" if j else "測れるほど変わっていない" if len(ims) > 2 else "絵が 2 枚だけなので、比べる跳びがない"))
        for C in _cycle_specs(P["draw"]):
            said = True
            mv = cycle_moves(art, P, C)
            if mv is None:
                print(f"  {P['name']}: {C['name']} はまだ全部そろっていない")
                continue
            print(f"  {P['name']}: {C['name']}（{len(C['names'])} 枚、{C['step']} コマずつ）")
            for i, n in enumerate(C["names"]):
                nxt = C["names"][(i + 1) % len(C["names"])]
                m = f"{mv['moves'][i]:+.1f} px" if mv["moves"] else "?"
                print(f"    {n}: 地面に届いている足 {mv['feet'][i]}  → {nxt} で踏んでいる足が {m}"
                      + ("（測れず平均）" if mv["moves"] and i in mv["guessed"] else ""))
        for B in _between_specs(P["draw"]):
            said = True
            A, Z = img(B["a"]), img(B["b"])
            if A is None or Z is None:
                continue
            print(f"  {P['name']}: {B['a']} → {B['b']}")
            where, split, bad, frm = {B["a"]: 0.0, B["b"]: 1.0, **dict(zip(B["names"], B["at"]))}, {}, [], {}      # frm: もとにした 2 枚（割りが測れなくても分かる）
            for f, n in zip(B["at"], B["names"]):          # 割り: もとにした 2 枚の間のどこにいるか（もとの絵に ⚠ が付くかを、先に全部見る）
                refs = log.get(f"{P['name']}_{n}", {}).get("refs") or []
                if len(refs) == 2 and all(r in where for r in refs) and all(img(r) is not None for r in (n, *refs)):
                    frm[n] = refs
                    sp, (l, r) = split_of(img(refs[0]), img(n), img(refs[1]), box), (where[r] for r in refs)
                    if sp is not None:
                        split[n] = (sp, (f - l) / (r - l), refs)
                        bad += [n] if abs(sp - split[n][1]) > SPLIT_TOL else []
            for f, n in zip(B["at"], B["names"]):
                X = img(n)
                if X is None:
                    print(f"    {n}: まだない")
                    continue
                pos = split_of(A, X, Z, box)
                line = f"    {_tag(f)}  位置 {pos:.2f}（ねらい {f:.2f}）" if pos is not None else f"    {_tag(f)}"
                if n in split:
                    sp, want, refs = split[n]
                    line += f"  割り {sp:.2f}（{refs[0]} と {refs[1]} の間で、ねらい {want:.2f}）" + ("  ⚠" if n in bad else "")
                elif n in frm:
                    line += f"  割りは測れない（{frm[n][0]} と {frm[n][1]} が、ほとんど同じ絵）"
                if any(r in bad for r in frm.get(n, [])):
                    line += f"  ← もとにした {'・'.join(r for r in frm[n] if r in bad)} に ⚠ があるので、先にそちらを見る"
                if n not in B["shown"]:
                    line += "  （見せない下書き）"
                print(line)
            if bad:
                again, grow = list(bad), True
                while grow:                                # ずれた絵と、それをもとに割った絵
                    more = [n for n, refs in frm.items() if n not in again and any(r in again for r in refs)]
                    again, grow = again + more, bool(more)
                print("    ⚠ ねらいから 0.2 より離れています。前後の絵と並べて、顔の向き・髪の先・手の位置がどちらかに寄っていないかを見てください"
                      "（首振りの真ん中の正面の顔のように、前後のどちらにも似ない絵では、合っていても離れることがあります）。\n"
                      f"      寄っていたら、そこから割った絵も一緒に描き直します: --redo {' '.join(P['name'] + '_' + n for n in again)}")
                if B["blink"] and any(where[n] == 0.5 for n in bad):
                    print(f"      {BLINK_NOTE}")
            seq = [B["a"]] + B["shown"] + [B["b"]]
            ims = [img(s) for s in seq]
            if all(i is not None for i in ims):
                j = jumps(ims, box)
                if j:
                    pos = dict(zip(B["names"], B["at"]))
                    want = np.diff([0.0] + [pos[s] for s in B["shown"]] + [1.0])
                    print("    跳び   " + " ".join(f"{v * 100:3.0f}%" for v in j))
                    print("    ねらい " + " ".join(f"{v * 100:3.0f}%" for v in want))
    if not said:
        print("  測る物がありません（poses[].draw に between・moves・cycles がない）")
