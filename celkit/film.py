"""描いた絵と背景だけで撮る（`celkit film <場面>`。Blender も Mixamo も要らない）

カットごとに、背景・人・机・小道具の絵を奥から順に重ね、露出の表（どの絵を何コマ見せるか）で差し替え、
溜め・おばけ・沈み・集中線・黒コマ・反転・画面の揺れ・寄り引きを入れてつなぎ、音をコマに合わせて混ぜる。
お金はかからない（コードだけ。絵の中身は変えない）。できるもの: build/<場面の名前>.mp4、build/film/（表と、確かめるためのコマ）
となり合うカットの「前の終わり」と「次の始まり」を並べた、つなぎ目の一覧（build/film/joins.jpg）も出す。
--frames 40-60 なら、動画は書き出さずに、続きのコマだけを 1 枚に並べる（build/film/frames_*.jpg。0-191:24 なら 24 コマおき。--only でカットを選べば、その中の番号）

art/art.json の "film":
  "size": [1920, 1080], "fps": 24,
  "order": ["c1", "c2"],                       つなぐ順（書かなければ cuts の順）。同じカットを、何度並べてもよい（["c1", "c2", "c1"]）
  "cuts": {
    "c1": {
      "frames": 32,                            カットの長さ（コマ）。書かなければ、いちばん長い露出の表の長さ
      "bg": "src/bg/c1.png",                   背景の 1 枚。毎コマ替わる背景は "src/bg/c1/{i:04d}.png"（i = カットの中のコマ）
                                               画面より広く描いた絵は {"file": "...", "width": 1.1}（画面の幅の何倍か。真ん中をそろえる）
      "bg_gain": [[0, 0.85], [40, 1.15]],      背景の明るさ [コマ, 倍]（間はなめらかに。稲妻をゆっくり光らせるときなど）
      "layers": [                              奥から手前の順
        {"name": "ko", "file": "src/cels/ko_{}.png",    {} に、表の絵の名前が入る。透明度つきの PNG か、緑（#00FF00）の上の絵
         "sheet": "wait 10, obake 1, hit 21",             露出の表。「絵 コマ数」。「a/b 2 16」は 2 枚を 2 コマずつ交互に 16 コマ。「- 5」は 5 コマ出さない。「白 1」「黒 1」は画面ぜんぶ
         "width": 1.3,                                    絵の幅が、画面の幅の何倍か（既定 1）
         "at": [0.5, 0.5],                                絵の真ん中を置く所（画面の横・縦 0〜1。既定は真ん中）
         "mix_key": {"obake": "#e1c38c"},                 半分すけた絵（速い動きの尾・煙・かすれた線）の、もとの色。緑のまじった所が、黄緑に残らない（下の「すけた絵」）
         "arms": "src/cels/ko_{}_arm.png",               机より手前に出す所（腕・手・持つ物）の型。下の「体 → 机 → 腕」
         "arms_for": ["wait", "hit"]},                    型のある絵（書かなければ全部の絵に型が要る。腕が机にかからない絵には要らない）
        {"name": "desk", "book": "src/bg/c1_desk.png"},   手前の物（机など）。背景と同じ所に重ねる。下の「体 → 机 → 腕」
                                                          毎コマ替わるなら "src/previz/bg/c1_front/{i:04d}.png"（透明度つきの PNG）
        {"name": "ball", "file": "src/cels/ball.png", "width": 0.05,
         "path": [[0, 0.5, 0.6], [21, 0.5, 0.6], [32, 0.5, -0.1, 0.05, 200]]},
                                               動かす小道具。[コマ, 横, 縦, 幅, 右回りの角度] をまっすぐつなぐ（横・縦は絵の真ん中。
                                               幅と角度は省ける。省くと前のキーと同じ、はじめのキーなら層の width と 0 度）。
                                               キーの終わりに動き方を書くと、前のキーからそのキーまでが変わる: [12, 0.5, 0.2, "out"]。
                                               linear（一定）・in（だんだん速く）・out（だんだんゆっくり）・inOut（両方）・step（そのコマまで止めて、急に替わる）。
                                               path・angle・alpha・zoom・bg_gain で同じ（書かなければ、path は一定、ほかはなめらか）
        {"name": "hane", "file": "src/cels/hane.png", "width": 0.1, "pivot": [0.9, 0.5],
         "path": [[0, 0.4, 0.6, 0.1, 0], [6, 0.4, 0.6, 0.1, -50], [12, 0.4, 0.6, 0.1, 20]]},
                                               支点（翼の付け根・振り子の釘・ドアの蝶番など）で回す小道具。pivot は、絵の中の場所（絵の横・縦 0〜1。左上が [0, 0]、
                                               書かなければ絵の真ん中）。at と path の横・縦はこの点を置く所になり、angle と path の角度はこの点のまわりに回す
        {"name": "ude", "file": "src/cels/ude.png", "on": "karada", "at": [0.7, 0.2], "width": 0.3, "pivot": [0.5, 0.1], "tip": [0.5, 0.9],
         "angle": [[0, -30], [8, 25], [16, -30]]},
                                               親につなぐ部品（腕・頭・尾など）。on: つなぐ相手の層。at・width・angle（と path）は、画面でなく**親の絵**の中で数える
                                               （at: 親の絵の横・縦 0〜1、width: 親の絵の幅の何倍か、angle: 親からの角度）。親が動く・回る・大きさが変わると、ついて動く。
                                               tip: 先の関節（ひじ・手首）の、絵の中の場所。これにつなぐ部品は、at を書かなければここにつながる。
                                               follow: 親が回った角度の何倍を受けるか（既定 1。0 なら、つながったまま、傾かない）
                                               angle の [コマ, 度] の並びは、間をなめらかにつなぐ（on のない層でも使える）
        {"name": "kutsu", "file": "src/cels/kutsu.png", "width": 0.05, "pivot": [0.3, 0.5], "limb": ["momo", "sune"], "bend": "right",
         "path": [[0, 0.4, 0.8], [8, 0.6, 0.8]]},
                                               足や手から決める動き。kutsu を置いた所へ届くように、もも（momo）とすね（sune。on は momo）の角度が決まる
                                               （2 つとも pivot と tip を書く）。bend: 足が付け根の真下にあるとき、ひざが画面の右（right）か左（left）のどちらへ出るか
        {"name": "hashiru", "file": "src/cels/hashiru_{}.png", "sheet": "1 2, 2 2, 3 2, 4 2", "loop": 8}
                                               1 周だけ書いて、カットの終わりまでくり返す（loop: 1 周のコマ数。sheet・path・angle・alpha の並びに効く。カットに frames が要る）。
                                               カットの終わりまで書いた並びは、くり返さずにそのまま使う（場所はカット全体の path で横切り、角度だけを 1 周ぶん書いて揺らす、など）。
                                               {"every": 8, "times": 3, "delay": 4, "carry": true}: 3 回くり返す（8 コマより後ろに書いた分は、そのあとに続く）・
                                               4 コマ遅らせる（反対の足など）・1 周で進んだ分を足していく（画面を横切る人など）
        {"name": "akari", "file": "src/fx/akari.png", "on": "gaito", "at": [0.5, 0.2], "width": 0.6, "blend": "add",
         "alpha": [[24, 0], [36, 1], [40, 0.8], [46, 1]]},
                                               明かりをともす。alpha: 層の濃さ（0 で見えない、1 でそのまま。数 1 つか [コマ, 濃さ] の並び。間はなめらかに）。
                                               つないだ部品には、親の濃さもかかる。blend: "add" は、下の絵に光として足す（透過光。暗い所ほどよく光り、下の絵を隠さない）、
                                               "screen" は、重なっても白くとびにくい足し方。黒い地に光だけを描いた絵は、"solid": true と一緒に書けば、黒い所は何も足さない
        {"name": "machi", "file": "src/bg/machi.png", "solid": true, "width": 2.4, "path": [[0, 1.2, 0.5], [47, 0.3, 0.5]]}
                                               横に流す背景（並びでは、いちばん奥に書く）。solid: 地を抜かずに、そのまま見せる。要る広さは celkit bgguide で分かる
      ],
      "zoom": [[0, 1], [2, 1.4], [10, 1.4], [14, 1]],     寄り引き [コマ, 倍]（間はなめらかに）
      "zoom_at": [0.44, 0.5],                             寄る所（画面の横・縦 0〜1。既定は真ん中）
      "light": {"at": [1.05, -0.2]}, "bloom": true,       撮影の仕上げ（差し込む光・にじみ）。書いたカットにだけ入る。"film" のすぐ下に書けば全部のカットに入り、
                                                          カットに false と書けば、そのカットには入れない。層の "blur": 6 でボケ。書き方は celkit/optics.py の先頭
      "fx": [...],  "sfx": [...]                          下
    }
  },
  "loudness": -14,                             書き出す音の、全体の大きさ（LUFS）。書いたときだけそろえる（書かなくても、測って知らせる。celkit/loudness.py）
  "sound": [{"at": "c1+0", "file": "sound/room.wav", "loop": true, "dur": 20, "gain_db": -24}]   カットをまたぐ音（at は「カット+コマ」。
                                               同じカットを 2 度並べたら、「c1+0」は 1 回目、「c1#2+0」は 2 回目）

体 → 机 → 腕:
  机の前に座る人は、足は机の下、腕と箸は机の上。1 枚の絵のままでは、どちらに重ねても片方がまちがう。
  机（"book"）を人の手前に重ね、人の "arms" の所だけ机に穴をあけて、元の絵を見せる。
  - "book" と "arms" の絵は、透明度つきの PNG か、「机だけ（腕と手と持つ物だけ）残し、ほかは 1 色で塗りつぶす」と画像 AI に描かせた絵。
    1 色の地は自分で見つける。描かせた絵は型にだけ使い、見せるのは元の背景・元の絵の画素（描き直された所は出ない）。
  - 地の色は、その人や机にない色にする（緑の服ならマゼンタ #FF00FF）。

すけた絵（mix_key）: 緑の上に描かせた、速い動きの尾・煙・かすれた線は、緑とまじって描ける。ふつうの抜きでは黄緑のまま残るので、その物の色を層に書く。
  絵ごとに {"絵の名前": "#rrggbb"}、層の全部の絵なら "mix_key": "#ffffff"。書いた色と色合いのちがう緑の物（緑の服・目）は、そのまま残る（previz --edit の mix_key と同じ）

fx（at はカットの中のコマ。「ko:hit」なら、ko がその絵になる最初のコマ。「ko:hit+2」のように足せる）:
  {"white": 1, "at": 10}   {"black": 1, "at": 20}         白コマ・黒コマ（数はコマ数）
  {"lines": ["src/fx/lines_0.png", "src/fx/lines_1.png"], "center": [0.44, 0.4], "at": 2, "frames": 12, "every": 2}
      集中線。白の上に黒い線、中心が絵の真ん中の絵を 1〜3 枚。center（にらむ人の眉間など。画面の横・縦）に中心を合わせ、every コマずつ替える
  {"nudge": ["ko", "ball"], "at": "ko:hit", "dy": [0, 3, 5, 6, 6, 6, 6, 6, 6, 3]}
      選んだ層を、そのコマから 1 コマずつ動かす（1920 幅の px。下が正。dx もある）。当たって沈む・溜める
  {"over": "ball", "by": "ko", "at": "ko:hit", "frames": 9}
      ball と重なる所だけ、ko を手前に出す（当たった棒の先が、玉の手前に見える）
  {"shake": "vh", "at": "ko:hit", "amp": 10, "frames": 6}   画面の揺れ（v・vh・hand。previz --edit と同じ）
  {"invert": true, "at": 9, "frames": 8, "bg": "src/fx/inazuma.png", "hide": ["desk"]}
      反転（ネガ）。bg で、その間だけ背景を替え、hide の層を出さない

sfx・sound: previz --edit の sfx と同じ（file・start・dur・fade_in・fade_out・gain・gain_db・env・lowpass）に、次が使える
  "align": "voice"   声の立ち上がりを、at のコマの頭に合わせる（録音のはじめの息や間でずれない）
  "level": -20       鳴っている所の大きさを、この dB（いちばん大きい音を 0 とする）にそろえる
  "loop": true       dur の長さまでくり返す
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from collections import OrderedDict
from concurrent.futures import Future
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import checks, effects as E, optics
from .util import EASE, Steps, alpha_of, art_first, hands, in_turn, is_num, load_made, must_know, off_by, once, out_size, picked, read_json, readable, save_made

NONE = ("-", "なし")


def _word(k: list) -> str | None:
    """キー [コマ, 値, ..., "out"] の、終わりに書いた動き方（なければ None）"""
    return k[-1] if isinstance(k[-1], str) else None


def _nums(k: list) -> list:
    """キーの、数の所だけ"""
    return k if _word(k) is None else k[:-1]


def _rows(where: str, a, n: int, eg: str) -> list:
    """コマごとの値の並び（zoom・bg_gain・path・angle）の点検。値が 1 つの並びは、数 1 つでもよい（ずっとその値）"""
    if n == 2 and is_num(a):
        return [[0, a]]
    if not isinstance(a, list) or not all(isinstance(k, list) and k and len(_nums(k)) >= n and all(map(is_num, _nums(k))) for k in a):
        raise SystemExit(f"film の {where} は、{eg} の並び{'か、数 1 つ' if n == 2 else ''}で書いてください（いまは {json.dumps(a, ensure_ascii=False)}）")
    if odd := next((w for k in a if (w := _word(k)) is not None and w not in EASE), None):
        raise SystemExit(f"film の {where} に、「{odd}」という動き方はありません。使えるのは、linear（一定）・in（だんだん速く）・out（だんだんゆっくり）・"
                         "inOut（両方）・step（そのコマまで止めて、急に替わる）です")
    return a


def _check_links(n: str, layers: list) -> None:
    """層のつながり（on・tip・follow・limb・bend）の書きまちがい。つなぐ相手がない・ぐるぐる回る・曲げる層の角度を 2 か所で決めている、など"""
    by = {L["name"]: L for L in layers if isinstance(L.get("name"), str)}
    bent: dict = {}

    def stop(L, say):
        raise SystemExit(f"film の {n} の層 {L.get('name')}: {say}")
    for L in layers:
        up, limb = L.get("on"), L.get("limb")
        if "book" in L and (bad := [k for k in ("on", "tip", "follow", "limb", "bend") if L.get(k) is not None]):
            stop(L, f"book（手前の物）は動かさないので、{'・'.join(bad)} は使えません。動かす物は、file の層にしてください")
        if isinstance(L.get("angle"), list) and any(len(_nums(k)) > 4 for k in L.get("path") or []):
            stop(L, "角度が、angle の並びと path の両方にあります。どちらか 1 つに書いてください（path は [コマ, 横, 縦, 幅] まで）")
        if up:
            must_know([up], by, f"film の {n} の層 {L.get('name')} の on", "層")
            if "book" in by[up]:
                stop(L, f"on の {up} は book（手前の物）なので、つなげません。動く層（file の層）につないでください")
        elif L.get("follow") is not None:
            stop(L, "follow は、on（つなぐ相手）と一緒に使います")
        if not limb:
            if L.get("bend"):
                stop(L, 'bend は、limb（曲げる 2 つの層）と一緒に、足や手の層に書きます: "limb": ["momo", "sune"], "bend": "right"')
            continue
        must_know(limb, by, f"film の {n} の層 {L['name']} の limb", "層")
        if not L.get("bend"):
            stop(L, 'limb には、ひざやひじの出る向きも要ります: "bend": "right" か "left"（足や手が付け根の真下にあるとき、画面のどちらへ出るか）')
        if not L.get("pivot"):
            stop(L, "limb を書いた層には、pivot（足首・手首の、絵の中の場所）も書いてください")
        a, b = by[limb[0]], by[limb[1]]
        if b.get("on") != a["name"]:
            stop(L, f'limb の {b["name"]} は、{a["name"]} につないでください: {b["name"]} に "on": "{a["name"]}"（limb は、付け根の側から順に書きます）')
        for x in (a, b):
            if x["name"] in bent:
                stop(L, f"limb の {x['name']} は、{bent[x['name']]} の limb にもあります。1 つの部品が届かせられるのは、1 か所だけです")
            bent[x["name"]] = L["name"]
            if "book" in x:
                stop(L, f"limb の {x['name']} は book（手前の物）なので、曲げられません")
            if lost := [k for k in ("pivot", "tip") if not x.get(k)]:
                stop(x, f"{L['name']} の limb で曲げるので、{'と '.join(lost)} も書いてください（pivot は付け根、tip は先の関節の、絵の中の場所 0〜1）")
            if x["pivot"] == x["tip"]:
                stop(x, "pivot（付け根）と tip（先の関節）が同じ所です。絵の中の、別の 2 つの場所にしてください")
            if two := [k for k in ("path", "angle", "follow", *(("at",) if x is b else ())) if x.get(k) is not None]:
                stop(x, f"{L['name']} の limb で角度が決まる層なので、{'・'.join(two)} は書けません"
                        + (f"（場所は、{a['name']} の tip になります）" if "at" in two else ""))
    # 決まる順がぐるりと回っていないか。つないだ層は親のあと、曲げる層は、届かせる層（足・手）のあとに決まる
    after = {m: [x for x in (L.get("on"), bent.get(m)) if x] for m, L in by.items()}
    done: set = set()

    def walk(m, way):
        if m in way:
            ring = [*way[way.index(m):], m]
            raise SystemExit(f"film の {n} の層のつながり（on・limb）が、ぐるりと回っています: {' → '.join(ring)}。どれか 1 つの on を外してください")
        if m not in done:
            for x in after[m]:
                walk(x, [*way, m])
            done.add(m)
    for m in by:
        walk(m, [])


def _unroll(n: str, c: dict, L: dict) -> None:
    """1 周だけ書いた層 L の動き（loop）を、カットの長さまで書き広げる。露出の表・path・angle・alpha の並びをここで直すので、撮る所も bgguide も、くり返しを知らなくてよい。
    カットの終わりまで書いてある並びは、カット全体の動きとみて、そのまま使う"""
    o = {"every": L["loop"]} if is_num(L["loop"]) else L["loop"]
    every, times, delay, carry = int(o["every"]), int(o.get("times") or 0), int(o.get("delay") or 0), bool(o.get("carry"))

    def stop(say):
        raise SystemExit(f"film の {n} の層 {L.get('name')} の loop: {say}")
    if "book" in L:
        stop("book（手前の物）は動かさないので、使えません。動かす物は、file の層にしてください")
    if not c.get("frames"):
        stop("どこまでくり返すかを決めるので、カットに frames（長さ）も書いてください")
    N, gap = int(c["frames"]), []
    rows = [k for k in ("path", "angle", "alpha") if L.get(k) and isinstance(L[k], list)]
    if not (L.get("sheet") or rows):
        stop("くり返す動きがありません。同じ層に、1 周ぶんの sheet（絵の差し替え）か path（場所）か angle（角度）か alpha（濃さ）の並びを書いてください")
    whole = [] if times else [k for k in rows if max(r[0] for r in L[k]) >= max(N - 1, every + 1)]        # カットの終わりまで書いた並び
    if whole and len(whole) == len(rows) and not L.get("sheet"):
        stop(f"{'・'.join(whole)} がカットの終わりまで書いてあるので、くり返す物がありません。1 周ぶん（0〜{every} コマ目）だけを書くか、loop を消してください")

    def spread(what: str, ks: list, base: tuple, adds: tuple) -> list:
        """1 周ぶんのキー → カットの長さまでのキー。adds: carry で足していく値（path の横・縦・角度など）"""
        full = _fill(ks, base)
        one, rest = [k for k in full if k[0] <= every], [k for k in full if k[0] > every]       # (コマ, 値, 動き方)
        if not one or full[0][0] < 0 or times and full[0][0] > 0:
            stop(f"{what} は、0 コマ目から書いてください（1 周は 0〜{every} コマ目。いまのはじめのキーは {full[0][0]:g} コマ目）")
        if rest and not times:
            stop(f"{what} の {rest[0][0]:g} コマ目は、1 周（{every} コマ）より後ろです。1 周ぶんだけを書いてください。"
                 "くり返したあとに続ける動きなら、くり返す回数（times）も書きます。"
                 f"くり返さずに、カット全体で 1 回だけ動かす並びなら、カットの終わり（{N - 1} コマ目）まで書いてください")
        (f0, first, _), (f1, last, _) = one[0], one[-1]
        closed, step = f0 == 0 and f1 == every, [0.0] * len(first)
        if carry and closed:
            step = [b - a if j in adds else 0.0 for j, (a, b) in enumerate(zip(first, last))]
            if any(abs(a - b) > 1e-6 for j, (a, b) in enumerate(zip(first, last)) if j not in adds):
                stop(f"carry（進んだ分を足す）では、{what} の幅を、0 コマ目と {every} コマ目で同じにしてください")
        elif carry and what == "path":
            stop(f"carry（進んだ分を足す）では、1 周でどれだけ進むかを見るので、path に 0 コマ目と {every} コマ目の両方のキーを書いてください")
        elif closed:
            gap.append((what, [b - a for a, b in zip(first, last)]))
        put = lambda f, v, w, m: [f + m * every + delay, *(x + s * (m + delay / every) for x, s in zip(v, step)), *([w] if w else [])]      # 遅らせても、進む量は同じにする
        out = [put(f, v, w, m) for m in range(-(delay // every) - 2, times or (N - delay) // every + 2) for f, v, w in one]
        if times:                                      # 終わりのキーがなければ、はじめの形へ戻って終わる
            out += [put(every, last if closed else first, one[-1 if closed else 0][2], times - 1), *(put(f, v, w, times - 1) for f, v, w in rest)]
        return out
    if L.get("path") and "path" not in whole:
        turn = 0.0 if isinstance(L.get("angle"), list) else float(L.get("angle", 0.0))
        L["path"] = spread("path", L["path"], (None, None, float(L.get("width", 1.0)), turn), (0, 1, 3))
    if isinstance(L.get("angle"), list) and "angle" not in whole:
        L["angle"] = spread("angle", L["angle"], (), (0,))
    if isinstance(L.get("alpha"), list) and "alpha" not in whole:
        L["alpha"] = spread("alpha", L["alpha"], (), ())
    if L.get("sheet"):
        from .previz_edit import parse_sheet
        s = parse_sheet(L["sheet"], "")
        if len(s) != N:                                # カットの長さちょうどの表は、くり返さずにそのまま使う（動きだけをくり返す）
            if len(s) != every and not (times and len(s) > every):
                stop(f"sheet は合わせて {len(s)} コマで、1 周の {every} コマと合いません")
            end = delay + times * every if times else N
            s = [s[(f - delay) % every] for f in range(end)] + s[every:]
            if len(s) != N:
                stop(f"sheet は、{f'{delay} コマ遅らせて ' if delay else ''}{times} 回くり返すと、合わせて {len(s)} コマです（カットは {N} コマ）。"
                     + (f"残りの {N - len(s)} コマに見せる絵を、1 周のあとに書き足してください" if len(s) < N else "times か frames を直してください"))
            L["sheet"] = ", ".join(f"{x} {len([*g])}" for x, g in groupby(s))
    L["loop"] = {"every": every, "times": times, "delay": delay, "carry": carry, "gap": gap}


def load_cfg(scene: Path) -> dict:
    p = Path(scene) / "art" / "art.json"
    if not p.is_file():
        raise SystemExit(f"{p} がありません")
    cfg = read_json(p).get("film")
    if not isinstance(cfg, dict) or not cfg.get("cuts"):
        raise SystemExit("art.json に \"film\"（cuts）がありません（書き方は docs/reference.ja.md「描いた絵と背景だけで撮る」）")
    if not isinstance(cfg["cuts"], dict) or not all(isinstance(c, dict) for c in cfg["cuts"].values()):
        raise SystemExit('film の cuts は、[ ] の並びでなく、カットの名前を付けて書きます: "cuts": {"c1": {"frames": 24, "bg": ..., "layers": [...]}}\n'
                         '  出す順は "order": ["c1", "c2"]（なければ書いた順）。書き方は docs/reference.ja.md「描いた絵と背景だけで撮る」')
    checks.file_names(cfg["cuts"], "film の cuts")
    order = [] if cfg.get("order") in (None, [], "") else cfg["order"]
    if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
        raise SystemExit('film の order には、cuts のカットの名前だけを並べます: "order": ["c1", "c2"]'
                         f"（いまは {json.dumps(order, ensure_ascii=False)}）。長さや効果は、cuts の中のそのカットに書きます")
    for n in order:
        if n not in cfg["cuts"]:
            raise SystemExit(f"film の order のカット {n} が cuts にありません")
    checks.values(cfg, {**checks.SHOW_VALUES, "loudness": checks.LOUDNESS}, "film")
    for n, c in cfg["cuts"].items():
        checks.values(c, checks.FILM_CUT_VALUES, f"film の {n}")
        c.update(optics.settings(cfg, c, f"film の {n}", "film"))
        if isinstance(c.get("bg"), dict):
            checks.values(c["bg"], {"blur": checks.BLUR}, f"film の {n} の bg")
        if twin := checks.same_name(c.get("layers")):
            raise SystemExit(f"film の {n} に、同じ名前の層 {twin} が 2 つあります。露出の表や効果は名前で決めるので、別の名前にしてください")
        for m, L in enumerate(c.get("layers") or [], 1):
            checks.values(L, checks.FILM_LAYER_VALUES, f"film の {n} の層 {L.get('name') or m}")
        for k in ("zoom", "bg_gain"):
            if c.get(k) is not None:
                c[k] = _rows(f"{n} の {k}", c[k], 2, "[[コマ, 倍], ...]")
        if any(r[1] <= 0 for r in c.get("zoom") or []):
            raise SystemExit(f"film の {n} の zoom は、0 より大きい数で書いてください（1 で画面ちょうど）")
        for L in c.get("layers") or []:
            if isinstance(L, dict) and L.get("pivot") is not None and "book" in L:
                raise SystemExit(f"film の {n} の層 {L.get('name')}: book（手前の物）は回さないので、pivot は使えません。回す小道具は、file の層にしてください")
            if isinstance(L, dict) and L.get("path") is not None:
                _rows(f"{n} の {L.get('name')} の path", L["path"], 3, "[[コマ, 横, 縦], ...]")
            if isinstance(L, dict) and isinstance(L.get("angle"), list):
                _rows(f"{n} の {L.get('name')} の angle", L["angle"], 2, "[[コマ, 度], ...]")
            if isinstance(L, dict) and isinstance(L.get("alpha"), list):
                _rows(f"{n} の {L.get('name')} の alpha", L["alpha"], 2, "[[コマ, 濃さ], ...]")
        _check_links(n, c.get("layers") or [])
        for L in c.get("layers") or []:
            if L.get("loop") is not None:
                _unroll(n, c, L)
    return cfg


def _smooth(u: float) -> float:
    return u * u * (3 - 2 * u)


def _fill(ks, base: tuple = ()) -> list[tuple[float, list, str | None]]:
    """[[コマ, 値, ...], ...] をコマの順に並べ、省いた値を埋める → [(コマ, [値, ...], 動き方か None), ...]。省いた値は前のものを使う。
    はじめのキーで省いた値は base のもの（path の幅と角度なら、層の width と angle）"""
    full, last = [], None
    for k in sorted(ks, key=lambda r: r[0]):
        v = [float(x) for x in _nums(k)[1:]]
        if last is not None and len(v) < len(last):
            v += last[len(v):]
        full.append((float(k[0]), v, _word(k)))
        last = v
    m = max(len(v) for _, v, _ in full)
    return [(f, v + [base[j] if j < len(base) else None for j in range(len(v), m)], w) for f, v, w in full]


def _keys(ks, i: float, ease: bool = False, base: tuple = ()) -> list[float]:
    """[[コマ, 値, ...], ...] のコマ i の値。間は、キーに書いた動き方（EASE）で。書いていなければまっすぐ（ease ならなめらかに）。省いた値は _fill のとおり"""
    full = _fill(ks, base)
    if i <= full[0][0]:
        return full[0][1]
    for (f0, a, _), (f1, b, w) in zip(full, full[1:]):
        if i < f1:
            u = (i - f0) / max(1e-9, f1 - f0)
            u = EASE[w](u) if w else _smooth(u) if ease else u
            return [y if x is None else x if y is None else x + (y - x) * u for x, y in zip(a, b)]
    return full[-1][1]


def angle_at(L: dict, i: int) -> float:
    """層 L の angle の、コマ i の値（数 1 つか、[[コマ, 度], ...]。並びの間はなめらかに）"""
    a = L.get("angle", 0.0)
    return _keys(a, i, ease=True)[0] if isinstance(a, list) else float(a)


def alpha_at(L: dict, i: int) -> float:
    """層 L の濃さ（alpha）の、コマ i の値（0〜1。数 1 つか、[[コマ, 濃さ], ...]。並びの間はなめらかに）"""
    a = L.get("alpha")
    return 1.0 if a is None else _keys(a, i, ease=True)[0] if isinstance(a, list) else float(a)


class Pictures:
    """絵を読む。緑の上の絵は抜いて、1 色の地に描かせた型は型にして、art/src/film/_cache に残す（元の絵の中身が変わるまで使う）"""

    def __init__(self, scene: Path):
        self.scene, self.art = scene, scene / "art"
        self.dir = self.art / "src" / "film" / "_cache"
        self.mem: OrderedDict = OrderedDict()
        self.sizes: dict = {}

    def path(self, f: str) -> Path:
        p = self.art / f
        if not p.is_file():
            raise SystemExit(f"絵がありません: {p}" + art_first(self.scene))
        return p

    def _keep(self, key, make):
        return once(self.mem, key, make, lambda mem: _forget(mem, 40))

    def size(self, f: str) -> tuple[int, int]:
        """絵の幅と高さ（px）"""
        if f not in self.sizes:
            with Image.open(self.path(f)) as im:
                self.sizes[f] = im.size
        return self.sizes[f]

    def _cached(self, name: str, srcs: list[Path], make, how=None) -> Image.Image:
        self.dir.mkdir(parents=True, exist_ok=True)
        whole = "|".join([name, *(p.relative_to(self.art).as_posix() for p in srcs)])     # 記号を _ に替えると同じ名前になる絵（d/x.png と d_x.png）を分ける
        q = self.dir / (re.sub(r"[^\w.\-]+", "_", name) + f"_{hashlib.md5(whole.encode()).hexdigest()[:6]}.png")
        im = load_made(q, srcs, how)
        if im is None:
            im = make()
            save_made(im, q, srcs, how=how)
        return im

    @staticmethod
    def _has_alpha(im: Image.Image) -> bool:
        return alpha_of(im) is not None

    def rgb(self, f: str) -> Image.Image:
        p = self.path(f)
        return self._keep(("rgb", f), lambda: Image.open(p).convert("RGB"))

    def cel(self, f: str, solid: bool = False, mix: str | None = None) -> Image.Image:
        """人・小道具の絵（RGBA）。透明度がなければ、緑を抜く。solid（その層の印。横に流す背景など）なら、そのまま使う。
        mix: 半分すけた物の、もとの色（mix_key）。同じ絵を、抜く層と抜かない層の両方で使うことがあるので、絵の名前だけでは決めない"""
        p = self.path(f)
        if solid:
            return self._keep(("solid", f), lambda: Image.open(p).convert("RGBA"))

        def make():
            im = Image.open(p)
            if self._has_alpha(im):
                return im.convert("RGBA")
            from .greenkey import cut_green, to_rgba
            from .previz_edit import mix_how, mix_key

            def key():
                if mix:
                    return to_rgba(*mix_key(np.asarray(im.convert("RGB")), mix))
                got = cut_green(im)
                if got is None:
                    raise SystemExit(f"{p} は、透明度つきの PNG でも、緑（#00FF00）の上の絵でもありません。\n"
                                     "  地を抜かずにそのまま見せる絵（横に流す背景など）なら、その層に \"solid\": true を書いてください")
                return got
            return self._cached(f"mix{mix.strip('#').lower()}_{f}" if mix else f"cel_{f}", [p], key, mix_how(mix)).convert("RGBA")
        return self._keep(("cel", f, mix), make)

    def check_cel(self, f: str, solid: bool = False) -> None:
        """透明でも緑の地でもない絵を、書き出す前に知らせる（小さくして見て、怪しいときだけ元の大きさで見る）"""
        im = Image.open(self.path(f))
        if solid or self._has_alpha(im):
            return
        from .greenkey import key_green
        s = im.convert("RGB").resize((min(240, im.width), max(1, min(240, im.width) * im.height // im.width)), Image.NEAREST)
        if key_green(np.asarray(s))[1].min() > 0.5:
            self.cel(f)

    def arms(self, f: str, cel_f: str, solid: bool = False, mix: str | None = None) -> Image.Image:
        """腕の所だけ残した、元の絵（RGBA）"""
        p, c = self.path(f), self.path(cel_f)

        def make():
            im, cel = Image.open(p), self.cel(cel_f, solid, mix)
            m = alpha_of(im)
            if m is not None:
                m = m if m.size == cel.size else m.resize(cel.size, Image.LANCZOS)
                a = np.minimum(np.asarray(m), np.asarray(cel.getchannel("A")))
            else:
                def key():
                    mask, sh, d = E.part_mask(im, cel, what=f)
                    print(E.part_note(f, sh, d))
                    return mask
                m = self._cached(f"arm_{'solid_' if solid else ''}{f}", [p, c], key).convert("L")
                a = (np.asarray(m).astype(np.float32) * np.asarray(cel.getchannel("A")) / 255).round().astype(np.uint8)
            out = cel.copy()
            out.putalpha(Image.fromarray(a))
            return out
        return self._keep(("arm", f, cel_f, solid, mix), make)

    def on_ground(self, f: str) -> bool:
        """手前の物の絵 f が、1 色の地に描かせた絵か（背景の絵の画素を使う。透明度つきの絵なら使わない）"""
        p = self.art / f
        return readable(p) and not self._has_alpha(Image.open(p))

    def book(self, f: str, bg_f: str | None) -> Image.Image:
        """手前の物（RGBA）。1 色の地に描かせた絵は型にして、背景の絵の画素に当てる"""
        p = self.path(f)

        def make():
            im = Image.open(p)
            if self._has_alpha(im):
                return im.convert("RGBA")
            if not bg_f:
                raise SystemExit(f"{f} は 1 色の地の絵なので、このカットに背景（bg）の 1 枚が要ります（透明度つきの PNG なら要りません）")
            bg, bg_p = self.rgb(bg_f), self.path(bg_f)

            def key():
                mask, sh, d = E.part_mask(im, bg, what=f)
                print(E.part_note(f, sh, d))
                return mask
            out = bg.convert("RGBA")
            out.putalpha(self._cached(f"book_{f}", [p, bg_p], key).convert("L"))
            return out
        return self._keep(("book", f, bg_f), make)


KEEP = 400 << 20                                       # 絵を覚えておく量（バイト）。この量までなら、下の数を超えても残す


def _heavy(v) -> int:
    """覚えている絵 1 つの、おおよその重さ（バイト）"""
    if isinstance(v, Future):                          # util.once の控え。作っている途中なら、まだ重さはない
        v = v.result() if v.done() else None
    if isinstance(v, Image.Image):
        return v.width * v.height * len(v.getbands())
    if isinstance(v, tuple):
        return sum(map(_heavy, v))
    return v.nbytes if isinstance(v, np.ndarray) else 0


def _forget(mem: OrderedDict, least: int) -> None:
    """古い絵から忘れる。least 個までは、重さによらず残す。部品の多い人形で、層の数が least を超えると、毎コマ全部を読み直すことになるので、軽い絵はもっと残す"""
    if len(mem) <= least:
        return
    room = KEEP - sum(map(_heavy, mem.values()))
    for k, v in list(mem.items()):
        if len(mem) <= least or room >= 0 and len(mem) <= 200:
            break
        if not isinstance(v, Future) or v.done():      # ほかのコマのために作っている途中の絵は、捨てない
            room += _heavy(mem.pop(k))


def _hands(W: int, H: int) -> int:
    """W×H px の画面を、同時に何コマ作るか。1920×1080 までは 8、4K は 4（CPU の数まで）。film の 1 コマは、メモリをあまり使わないので、util.hands の既定より多くする"""
    return min(8, hands(W, H, 16))


def cut_frames(spec: dict, sheets: dict | None = None) -> int:
    """カットの長さ（コマ）: frames か、いちばん長い層の表（sheet）。どちらもなければ 0。撮る所と bgguide が、同じ数え方をする"""
    if spec.get("frames"):
        return int(spec["frames"])
    if sheets is None:
        from .previz_edit import parse_sheet
        sheets = {n: parse_sheet(L["sheet"], "") for n, L in enumerate(spec.get("layers") or []) if L.get("sheet")}
    return max(map(len, sheets.values()), default=0)


def _length(name: str, spec: dict, rough: bool = False) -> int:
    """カットの長さ（コマ）。rough: 作りかけのカットなら 0（番号を数えるだけのとき）"""
    try:
        return cut_frames(spec)
    except SystemExit as e:
        if rough:
            return 0
        raise SystemExit(f"{name}: {e}") from None


class Cut:
    def __init__(self, pics: Pictures, name: str, spec: dict, W: int, H: int, fps: int):
        self.p, self.name, self.spec, self.W, self.H, self.fps = pics, name, spec, W, H, fps
        from .previz_edit import parse_sheet
        self.layers, self.sheets = spec.get("layers") or [], {}
        for L in self.layers:
            if not isinstance(L.get("name"), str) or not L["name"]:
                raise SystemExit(f"{name}: layers に name のない層があります")
            if L.get("sheet"):
                self.sheets[L["name"]] = parse_sheet(L["sheet"], "")
            if isinstance(L.get("mix_key"), dict) and (odd := [k for k in L["mix_key"] if k not in self.sheets.get(L["name"], [])]):
                raise SystemExit(f"{name}: 層 {L['name']} の mix_key の {'・'.join(odd)} は、露出の表（sheet）にない絵です。層の全部の絵に効かせるなら、\"mix_key\": \"#ffffff\" のように色だけを書きます")
            if L.get("mix_key") and L.get("solid"):
                raise SystemExit(f"{name}: 層 {L['name']} の mix_key は、緑を抜く絵に使います。solid（地を抜かずに見せる）と一緒には使えません")
            if not isinstance(L.get("solid", False), bool):
                raise SystemExit(f"{name}: 層 {L['name']} の solid は、引用符を付けずに true か false で書いてください（いまは {json.dumps(L['solid'], ensure_ascii=False)}）")
        self.cover = {k: x for s in self.sheets.values() for k, x in enumerate(s) if x in E.COVER}    # コマ → 画面ぜんぶを 1 色に（"白"・"黒"）
        self.n = cut_frames(spec, self.sheets)
        if not self.n:
            raise SystemExit(f"{name}: カットの長さが分かりません（frames か、層の sheet を書く）")
        for nm, s in self.sheets.items():
            if len(s) != self.n:
                raise SystemExit(f"{name}: {nm} の露出の表は {len(s)} コマ（カットは {self.n} コマ）")
        names = {L["name"] for L in self.layers}
        self.lines, self.nudges, self.overs, self.inverts, self.shake = [], [], [], [], {}
        from .previz_edit import shake_offsets
        for e in checks.fx_list(spec.get("fx"), name):
            checks.fx_values(e, name, film=True)
            a = self.at(e.get("at", 0))
            who = []
            if "white" in e or "black" in e:
                for k in range(int(e["white"] if "white" in e else e["black"])):
                    self.cover[a + k] = "白" if "white" in e else "黒"
            elif "lines" in e:
                fs, every = E.lines_of(e, name)
                self.lines.append((a, a + int(e.get("frames", self.n - a)), every, fs, e))
            elif "nudge" in e:
                who = [e["nudge"]] if isinstance(e["nudge"], str) else e["nudge"]
                self.nudges.append((a, set(who), e))
            elif "over" in e:
                who = [e["over"], e["by"]]
                self.overs.append((a, a + int(e.get("frames", self.n - a)), e["over"], e["by"]))
            elif "invert" in e:
                who = e.get("hide", [])
                self.inverts.append((a, a + int(e.get("frames", 1)), e))
            elif "shake" in e:
                for k, d in enumerate(shake_offsets(e["shake"], float(e.get("amp", 12)) * W / 1920, int(e.get("frames", 6)), int(e.get("seed", 7)))):
                    ox, oy = self.shake.get(a + k, (0.0, 0.0))
                    self.shake[a + k] = (ox + d[0], oy + d[1])
            else:
                raise SystemExit(f"{name}: 知らない fx です: {json.dumps(e, ensure_ascii=False)}")
            for w in who:
                if w not in names:
                    raise SystemExit(f"{name}: fx の層 {w} が layers にありません")
        self.by = {L["name"]: L for L in self.layers}
        for _, _, tgt, by in self.overs:
            if lit := [w for w in (tgt, by) if self.by[w].get("blend") in ("add", "screen")]:
                raise SystemExit(f"{name}: fx の over に、光として足す層（blend）の {'・'.join(lit)} は使えません。物を隠さないので、前後はありません")
        self.limbs = {x: (*L["limb"], L["name"]) for L in self.layers if L.get("limb") for x in L["limb"]}      # 曲げる層 → (付け根の側, 先の側, 届かせる層)
        self.spots = threading.local()                  # いま作っているコマの {層: 置く所}（いくつかのコマを同時に作るので、別々に持つ）
        self.shine = {k: spec.get(k) for k in ("light", "bloom")}          # 撮影の仕上げ（load_cfg が、全部のカットの設定と合わせてある）
        self.placed: OrderedDict = OrderedDict()
        self.last = (None, None)                        # 前に作ったコマ（同じ絵が続くときは、そのまま使う）

    # コマごとに、どの絵を重ねるかは、下の stack と lines_at だけで決める。撮る所（_frame）と、書き出す前に絵がそろっているかを見る所（uses）が、
    # 同じものを使う（別々に書くと、画面に出ない絵がないと止まったり、足りない絵を見のがしたりする）
    def inverted(self, i: int) -> dict | None:
        """コマ i にかかる反転（なければ None）"""
        return next((e for a, b, e in self.inverts if a <= i < b), None)

    def off(self, name: str, i: int) -> bool:
        """層 name を、コマ i に出さないか。表が「-」のとき、反転で消すとき。つないだ相手（on）が出ていなければ、その部品も出さない"""
        inv, nm = self.inverted(i), name
        while nm:
            if inv is not None and nm in inv.get("hide", []) or nm in self.sheets and self.sheets[nm][i] in NONE:
                return True
            nm = self.by[nm].get("on")
        return False

    def dense(self, name: str, i: int) -> float:
        """層 name の、コマ i の濃さ（0〜1）。つないだ部品には、親の濃さもかかる"""
        k, nm = 1.0, name
        while nm:
            k *= alpha_at(self.by[nm], i)
            nm = self.by[nm].get("on")
        return k

    def mix_of(self, L: dict, i: int) -> str | None:
        """層 L の、コマ i の絵の mix_key の色"""
        m = L.get("mix_key") or None
        return m.get(self.sheets[L["name"]][i] if L["name"] in self.sheets else "") if isinstance(m, dict) else m

    def lines_at(self, i: int) -> list[tuple[dict, str]]:
        """コマ i に出す集中線の [(fx, 絵)]"""
        return [(e, fs[k]) for a, b, every, fs, e in self.lines if (k := E.turn(i, a, b, every, len(fs))) is not None]

    def shown(self, name: str) -> list[str]:
        """層 name の絵の並びを、画面に出るとおりに（白コマ・黒コマの裏は "白"・"黒"、反転で消す所は "-"。表のない層は ""）"""
        s, out = self.sheets.get(name) or [""] * self.n, []
        for i in range(self.n):
            out.append(self.cover[i] if i in self.cover else "-" if self.off(name, i) else s[i])
        return out

    def stack(self, i: int) -> list[tuple[dict, str, str | None]]:
        """コマ i に重ねる層の [(層, 絵か手前の物, 腕の型)]。奥から。反転で消す層と、表が「-」の層は入れない"""
        out = []
        for L in self.layers:
            if self.off(L["name"], i):
                continue
            if "book" in L:
                out.append((L, L["book"].format(i=i) if "{" in L["book"] else L["book"], None))
                continue
            pic = self.sheets[L["name"]][i] if L["name"] in self.sheets else ""
            arms = L.get("arms") and (not L.get("arms_for") or pic in L["arms_for"])      # 腕が机にかからない絵は、型がなくてよい
            out.append((L, L["file"].replace("{}", pic), L["arms"].replace("{}", pic) if arms else None))
        return out

    def uses(self) -> list[tuple[str, str]]:
        """このカットで開く絵の全部（どこに使うか, art からの場所）。書き出す前に、あるか・読めるかを見る。画面に出ない絵
        （白コマ・黒コマの裏、反転で消す層、順番が回ってこない集中線）は入れない"""
        for L in self.layers:
            if "book" not in L and not L.get("file"):
                raise SystemExit(f"{self.name}: 層 {L['name']} に file（絵）か book（手前の物）がありません")
            if "book" not in L and "{}" in L["file"] and L["name"] not in self.sheets:
                raise SystemExit(f"{self.name}: {L['name']} の file に {{}} がありますが、sheet がありません")
        out: dict = {"の背景": {}, **{f" の層 {L['name']}": {} for L in self.layers}, " の fx（lines）": {}, " の fx（invert）": {}}
        for i in range(self.n):
            if i in self.cover:
                continue
            inv, layers = self.inverted(i), self.stack(i)
            for L, f, arm in layers:
                out[f" の層 {L['name']}"].update(dict.fromkeys(x for x in (f, arm) if x))
            if inv is not None and inv.get("bg"):
                out[" の fx（invert）"][inv["bg"]] = None
            if self.spec.get("bg") and (inv is None or not inv.get("bg") or any("book" in L and self.p.on_ground(f) for L, f, _ in layers)):
                out["の背景"][self._bg(i)[0]] = None
            out[" の fx（lines）"].update(dict.fromkeys(f for _, f in self.lines_at(i)))
        return [(where, f) for where, fs in out.items() for f in fs]

    def at(self, v) -> int:
        """コマ番号か、「層:絵」（その絵が最初に出るコマ）。「+2」のように足せる"""
        if is_num(v):
            return int(v)
        m = re.fullmatch(r"\s*(?:([^:+\s]+):([^+\s]+))?\s*(?:\+?\s*(-?\d+))?\s*", str(v))
        if not m or not (m.group(1) or m.group(3)):
            raise SystemExit(f"{self.name}: at が読めません: {v}（コマ番号か「層:絵+コマ」）")
        k = 0
        if m.group(1):
            s = self.sheets.get(m.group(1))
            if s is None or m.group(2) not in s:
                raise SystemExit(f"{self.name}: at の {m.group(1)}:{m.group(2)} が露出の表にありません")
            k = s.index(m.group(2))
        return k + int(m.group(3) or 0)

    # ------------------------------------------------ 置く
    def _zoom(self, i: int) -> tuple[float, float, float]:
        z = self.spec.get("zoom")
        cx, cy = self.spec.get("zoom_at", [0.5, 0.5])
        return (_keys(z, i, ease=True)[0] if z else 1.0), cx, cy

    def _put(self, key, im: Image.Image, width: float, at, i: int, angle: float = 0.0, d=(0.0, 0.0), pivot=None):
        """絵 im を、幅 width（画面の幅の倍）・真ん中 at（0〜1）に置く → (y0, y1, x0, x1, 色, 透明度) か None（画面の外）
        pivot（絵の横・縦 0〜1）があれば、真ん中でなくその点を at に置き、その点のまわりに angle 度（右回り）回す"""
        z, zx, zy = self._zoom(i)
        W, H = self.W, self.H
        k = width * W / im.width * z                                       # 絵の 1 px → 画面の px
        if k <= 0:                                                          # 幅を 0 まで縮めた（消えた）
            return None
        cx = (zx + (at[0] - zx) * z) * W + d[0] * z
        cy = (zy + (at[1] - zy) * z) * H + d[1] * z
        if pivot:                                                           # 支点から絵の真ん中までを、同じ角度だけ回す
            x, y, t = (0.5 - pivot[0]) * im.width * k, (0.5 - pivot[1]) * im.height * k, math.radians(angle)
            cx, cy = cx + x * math.cos(t) - y * math.sin(t), cy + x * math.sin(t) + y * math.cos(t)
        ck = (key, round(k, 7), round(cx, 3), round(cy, 3), round(angle, 3))
        return once(self.placed, ck, lambda: self._lay(im, k, cx, cy, angle), lambda had: _forget(had, 12))

    def _lay(self, im: Image.Image, k: float, cx: float, cy: float, angle: float):
        """絵 im を k 倍にして angle 度（右回り）回し、真ん中を画面の (cx, cy)（px）に置く"""
        W, H = self.W, self.H
        src = im.rotate(-angle, resample=Image.BICUBIC, expand=True) if abs(angle) > 1e-3 else im
        fx0, fy0 = cx - src.width * k / 2, cy - src.height * k / 2
        x0, y0 = max(0, math.floor(fx0 + 1e-6)), max(0, math.floor(fy0 + 1e-6))
        x1 = min(W, math.ceil(fx0 + src.width * k - 1e-6))
        y1 = min(H, math.ceil(fy0 + src.height * k - 1e-6))
        out = None
        if x1 > x0 and y1 > y0:
            box = ((x0 - fx0) / k, (y0 - fy0) / k, (x1 - fx0) / k, (y1 - fy0) / k)
            pad = math.ceil(max(0.0, -box[0], -box[1], box[2] - src.width, box[3] - src.height) + 1e-9)
            if pad > 256 and src.mode == "RGBA":                            # 画面の 1 px よりずっと小さい絵
                return self._speck(src, (fx0, fy0, src.width * k, src.height * k), (x0, y0, x1, y1))
            if pad and src.mode == "RGBA":                                  # ふちの 1 px に満たない所は、透明を足して割る
                src = ImageOps.expand(src, pad, (0, 0, 0, 0))
                box = tuple(v + pad for v in box)
            else:
                box = (max(0.0, box[0]), max(0.0, box[1]), min(float(src.width), box[2]), min(float(src.height), box[3]))
            a = np.asarray(src.resize((x1 - x0, y1 - y0), Image.LANCZOS, box=box), np.float32) / 255
            if a.shape[2] == 3:
                out = (y0, y1, x0, x1, a, None)
            else:                                                           # 透明な余白は省く
                r, c = np.flatnonzero(a[..., 3].any(1)), np.flatnonzero(a[..., 3].any(0))
                if len(r):
                    a = a[r[0]:r[-1] + 1, c[0]:c[-1] + 1]
                    y0, x0 = y0 + int(r[0]), x0 + int(c[0])
                    out = (y0, y0 + a.shape[0], x0, x0 + a.shape[1], a[..., :3], a[..., 3:4])
        return out

    @staticmethod
    def _speck(src: Image.Image, at: tuple, to: tuple):
        """点になるほど小さく置く絵。先に絵を縮めてから、画面の px に入る広さの分だけ濃くする（もとの大きさのまま透明を足すと、
        幅 0.01 px の絵でふちが 4 万 px になり、メモリーが足りなくなる）。1 px の 512 分の 1 より小さい絵は、色に出ないので置かない"""
        x, y, w, h = at
        if min(w, 1.0) * min(h, 1.0) < 1 / 512:
            return None
        im = src.resize((max(1, min(src.width, math.ceil(w * 4))), max(1, min(src.height, math.ceil(h * 4)))), Image.BOX)
        kx, ky, (x0, y0, x1, y1) = w / im.width, h / im.height, to
        px, py = math.ceil(max(x - x0, x1 - x - w, 0) / kx) + 1, math.ceil(max(y - y0, y1 - y - h, 0) / ky) + 1
        im = ImageOps.expand(im, (px, py, px, py), (0, 0, 0, 0))
        box = ((x0 - x) / kx + px, (y0 - y) / ky + py, (x1 - x) / kx + px, (y1 - y) / ky + py)
        a = np.asarray(im.resize((x1 - x0, y1 - y0), Image.BOX, box=box), np.float32) / 255
        return y0, y1, x0, x1, a[..., :3], a[..., 3:4]

    @staticmethod
    def _thin(t, k: float):
        """置いた絵 t の濃さを k 倍（0〜1）にする"""
        return t if t is None or k >= 1 else (*t[:5], np.float32(k) * (np.ones((*t[4].shape[:2], 1), np.float32) if t[5] is None else t[5]))

    @staticmethod
    def _comp(fr: np.ndarray, t, mul: np.ndarray | None = None, blend: str | None = None) -> None:
        """置いた絵 t を画面 fr に重ねる。blend: "add"・"screen" は、光として足す（透過光）"""
        if t is None:
            return
        y0, y1, x0, x1, rgb, a = t
        if a is None:
            fr[y0:y1, x0:x1] = rgb
            return
        if mul is not None:
            a = a * mul[y0:y1, x0:x1, None]
        if blend == "add":
            fr[y0:y1, x0:x1] = np.minimum(fr[y0:y1, x0:x1] + rgb * a, 1)
        elif blend == "screen":
            fr[y0:y1, x0:x1] = 1 - (1 - fr[y0:y1, x0:x1]) * (1 - rgb * a)
        else:
            fr[y0:y1, x0:x1] = fr[y0:y1, x0:x1] * (1 - a) + rgb * a

    def _bg(self, i: int):
        """コマ i の背景の (絵, 幅, 真ん中)"""
        b = self.spec.get("bg")
        if not b:
            return None, 1.0, (0.5, 0.5)
        b = {"file": b} if isinstance(b, str) else b
        return b["file"].format(i=i) if "{" in b["file"] else b["file"], float(b.get("width", 1.0)), b.get("at", (0.5, 0.5))

    def _wide(self, L: dict) -> float:
        """層 L が、カットの中でいちばん大きく映るときの幅（画面の幅の何倍か）"""
        w = float(L.get("width", 1.0))
        if L.get("path"):
            w = max(v[2] if len(v) > 2 else w for _, v, _ in _fill(L["path"], (None, None, w)))
        return w * (self._wide(self.by[L["on"]]) if L.get("on") else 1.0)

    def _soft(self, blur, key: tuple, im: Image.Image, wide: float, width: float, pivot=None):
        """blur をかけた絵 → (控えの名前, 絵, 置く幅, 支点)。ぼけて広がる分の余白を足したら、絵の中身の大きさと場所が変わらないように、幅と支点を直す。
        wide: ぼけの大きさを決める幅（カットの中で動かさない。毎コマぼかし直さずにすむ）"""
        b = optics.blur_of(blur)
        if not b or wide <= 0:
            return key, im, width, pivot
        key = (*key, b, round(wide, 5))
        new, m = self.p._keep(key, lambda: optics.lens(im, b[0] * im.width / (wide * 1920), *b[1:]))
        if m:
            width = width * new.width / im.width
            pivot = pivot and ((pivot[0] * im.width + m) / new.width, (pivot[1] * im.height + m) / new.height)
        return key, new, width, pivot

    @staticmethod
    def _path(L: dict, i: int) -> list[float]:
        """動かす小道具の、コマ i の [横, 縦, 幅, 角度]"""
        return _keys(L["path"], i, base=(None, None, float(L.get("width", 1.0)), 0.0 if isinstance(L.get("angle"), list) else float(L.get("angle", 0.0))))

    def _size(self, nm: str, i: int) -> tuple[int, int]:
        """層 nm の、コマ i の絵の大きさ（px）。その層を出さないコマでは、いちばん近い、出すコマの絵"""
        f = self.by[nm]["file"]
        if nm in self.sheets:
            s = self.sheets[nm]
            k = min((k for k, x in enumerate(s) if x not in NONE and x not in E.COVER), key=lambda k: abs(k - i), default=None)
            if k is None:
                raise SystemExit(f"{self.name}: 層 {nm} の表に、絵が 1 枚もありません（ほかの層が on か limb でつながっています）")
            f = f.replace("{}", s[k])
        return self.p.size(f)

    def spot(self, nm: str, i: int) -> tuple:
        """層 nm を、コマ i に置く所: ((横, 縦) 画面の 0〜1, 幅（画面の何倍か）, 右回りの角度, (足す横, 足す縦) nudge の px)。
        on を書いた層は、親の絵の中で数えた場所・幅・角度を、親の置く所に重ねる。limb で曲げる層の角度は、足や手の層まで届くように決める"""
        S = self.spots
        if getattr(S, "i", None) != i:
            S.i, S.at = i, {}
        if nm not in S.at:
            S.at[nm] = self._spot(nm, i)
        return S.at[nm]

    def _spot(self, nm: str, i: int) -> tuple:
        L = self.by[nm]
        up, P = L.get("on"), self.by.get(L.get("on"))
        at, width, ang = L.get("at", (0.5, 0.5)), float(L.get("width", 1.0)), angle_at(L, i)
        if up and "at" not in L:                                           # 書かなければ、親の先の関節。それもなければ、同じ台紙に描いた部品とみて、絵の中の同じ所
            at = P.get("tip") or L.get("pivot") or (0.5, 0.5)
        if L.get("path"):
            v = self._path(L, i)
            at = (v[0], v[1])
            width = v[2] if len(v) > 2 and v[2] is not None else width
            ang = v[3] if len(v) > 3 and v[3] is not None else ang
        above, m = set(), up
        while m:
            above.add(m)
            m = self.by[m].get("on")
        dx = dy = 0.0
        for a, who, e in self.nudges:
            if nm in who and not above & who:                              # 親と一緒に書いてあれば、親の分だけ動く（2 重に動かさない）
                x, y = E.nudge_at(e, a, i, self.W / 1920)
                dx, dy = dx + x, dy + y
        if up:
            (px, py), pw, pa, (ux, uy) = self.spot(up, i)
            x, y = self._inside(up, i, at, pw, pa)
            at, width = (px + x / self.W, py + y / self.H), width * pw
            ang, dx, dy = ang + pa * float(L.get("follow", 1.0)), dx + ux, dy + uy
        if nm in self.limbs:
            a, b, foot = self.limbs[nm]
            ang = self._reach(a, b, foot, (at[0] * self.W + dx, at[1] * self.H + dy), width, i)[0] if nm == a else self.spots.at[a, b]
        return at, width, ang, (dx, dy)

    def seen(self, nm: str, i: int) -> bool:
        """層 nm の絵が、コマ i に、画面に少しでもかかるか（寄る前の画面で。絵の対角線を半径にして、おおまかに）"""
        if i in self.cover or self.off(nm, i) or self.dense(nm, i) <= 0:
            return False
        (x, y), width, ang, (dx, dy) = self.spot(nm, i)
        a, b = self._inside(nm, i, (0.5, 0.5), width, ang)
        w, h = self._size(nm, i)
        r = math.hypot(w, h) * width * self.W / w / 2
        return -r < x * self.W + dx + a < self.W + r and -r < y * self.H + dy + b < self.H + r

    def _inside(self, nm: str, i: int, at, width: float, ang: float) -> tuple[float, float]:
        """層 nm の絵の中の場所 at（絵の横・縦 0〜1）が、nm を幅 width・角度 ang で置いたとき、支点から何 px（画面）の所に来るか"""
        w, h = self._size(nm, i)
        k, c = width * self.W / w, self.by[nm].get("pivot") or (0.5, 0.5)
        x, y, t = (at[0] - c[0]) * w * k, (at[1] - c[1]) * h * k, math.radians(ang)
        return x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)

    def _reach(self, a: str, b: str, foot: str, root: tuple, width: float, i: int) -> tuple[float, float]:
        """付け根が root（px）にある 2 つの部品 a・b を曲げて、foot の支点に届かせる → (a の角度, 届かない px。遠ければ +、近すぎれば -)。
        b の角度は spots に残す。届かないときは、foot は動かさず、foot の方へのばしきる（知らせは _tell_limbs）"""
        (fx, fy), _, _, (ux, uy) = self.spot(foot, i)
        dx, dy = fx * self.W + ux - root[0], fy * self.H + uy - root[1]
        p = self._inside(a, i, self.by[a]["tip"], width, 0.0)
        q = self._inside(b, i, self.by[b]["tip"], width * float(self.by[b].get("width", 1.0)), 0.0)
        l1, l2, d = max(1e-6, math.hypot(*p)), max(1e-6, math.hypot(*q)), math.hypot(dx, dy)
        r = min(max(d, abs(l1 - l2), 1e-6), l1 + l2)
        way = math.atan2(dy, dx)                                           # 付け根から足への向き（右が 0、右回り）
        open_ = math.acos(min(1.0, max(-1.0, (l1 * l1 + r * r - l2 * l2) / (2 * l1 * r))))
        t = way + (-open_ if self.by[foot]["bend"] == "right" else open_)
        kx, ky = l1 * math.cos(t), l1 * math.sin(t)
        s = math.atan2(r * math.sin(way) - ky, r * math.cos(way) - kx)
        self.spots.at[a, b] = math.degrees(s - math.atan2(q[1], q[0]))
        return math.degrees(t - math.atan2(p[1], p[0])), d - r

    def short_of(self, foot: str, i: int) -> float:
        """limb の 2 つの部品が、コマ i に foot へ届かない px（遠ければ +、近すぎれば -、届けば 0）"""
        a, b = self.by[foot]["limb"]
        (x, y), width, _, (dx, dy) = self.spot(a, i)
        return self._reach(a, b, foot, (x * self.W + dx, y * self.H + dy), width, i)[1]

    # ------------------------------------------------ 1 コマ
    def _state(self, i: int) -> tuple:
        """コマ i の絵を決めるもの全部。前のコマと同じなら、絵も同じ"""
        b = self.spec.get("bg")
        f = b.get("file", "") if isinstance(b, dict) else (b or "")
        return (self.cover.get(i), self._zoom(i), i if "{" in f or any("{" in L.get("book", "") for L in self.layers) else None,
                _keys(self.spec["bg_gain"], i, ease=True)[0] if self.spec.get("bg_gain") else None,
                tuple(s[i] for s in self.sheets.values()),
                tuple(tuple(self._path(L, i)) for L in self.layers if L.get("path")),
                tuple(angle_at(L, i) for L in self.layers if isinstance(L.get("angle"), list)),
                tuple(alpha_at(L, i) for L in self.layers if isinstance(L.get("alpha"), list)),
                tuple(E.nudge_at(e, a, i) for a, _, e in self.nudges),
                tuple(a <= i < z for a, z, *_ in self.overs), tuple(a <= i < z for a, z, _ in self.inverts),
                tuple(E.turn(i, a, z, every, len(fs)) for a, z, every, fs, _ in self.lines),
                self.shake.get(i), i if optics.moves(self.shine) and i not in self.cover and self.inverted(i) is None else None)

    def frame(self, i: int) -> np.ndarray:
        """コマ i の画面（0〜1）。いくつかのコマを、同時に作ってよい"""
        st, last = self._state(i), self.last
        if last[0] != st:
            last = self.last = (st, self._frame(i))
        return last[1]

    def _frame(self, i: int) -> np.ndarray:
        W, H = self.W, self.H
        if i in self.cover:
            return E.solid(W, H, E.COVER[self.cover[i]])
        inv = self.inverted(i)
        fr = np.zeros((H, W, 3), np.float32)
        f, bw, bat = self._bg(i)
        gain = None
        if inv is not None and inv.get("bg"):
            self._comp(fr, self._put(("bg", inv["bg"]), self.p.rgb(inv["bg"]), 1.0, (0.5, 0.5), i))
        elif f:
            key, im, w, _ = self._soft(self.spec["bg"].get("blur") if isinstance(self.spec["bg"], dict) else None, ("bg", f), self.p.rgb(f), bw, bw)
            self._comp(fr, self._put(key, im, w, bat, i))
            if self.spec.get("bg_gain"):
                gain = _keys(self.spec["bg_gain"], i, ease=True)[0]
                fr = np.clip(fr * gain, 0, 1)
        hole = None                                                        # 机に穴をあける所（腕の型）
        shown = {}
        for L, fn, af in self.stack(i):
            nm = L["name"]
            if (k := self.dense(nm, i)) <= 0:                               # 消えている
                continue
            if "book" in L:
                w = float(L.get("width", bw))
                key, im, w, _ = self._soft(L.get("blur"), ("book", fn), self.p.book(fn, f), w, w)
                t = self._put(key, im, w, L.get("at", bat), i)
                if gain is not None and t is not None:                      # 手前の物は背景の絵の一部なので、背景と同じ明るさにする
                    t = (*t[:4], np.clip(t[4] * gain, 0, 1), t[5])
                self._comp(fr, self._thin(t, k), None if hole is None else 1 - hole, L.get("blend"))
                continue
            how = bool(L.get("solid")), self.mix_of(L, i)
            im = self.p.cel(fn, *how)
            at, width, ang, d = self.spot(nm, i)
            key, im, w, pivot = self._soft(L.get("blur"), ("cel", fn, *how), im, self._wide(L), width, L.get("pivot"))
            t = shown[nm] = self._thin(self._put(key, im, w, at, i, ang, d, pivot), k)
            self._comp(fr, t, blend=L.get("blend"))
            if af:
                key, im, w, pivot = self._soft(L.get("blur"), ("arm", af, fn, *how), self.p.arms(af, fn, *how), self._wide(L), width, L.get("pivot"))
                q = self._thin(self._put(key, im, w, at, i, ang, d, pivot), k)
                if q is not None:
                    hole = np.zeros((H, W), np.float32) if hole is None else hole.copy()
                    s = hole[q[0]:q[1], q[2]:q[3]]
                    hole[q[0]:q[1], q[2]:q[3]] = 1 - (1 - s) * (1 - q[5][..., 0])
            tc = None if t is None else t[4]
            for a, b, tgt, by in self.overs:                                # 的と重なる所だけ、突く側を手前に
                s = shown.get(by)
                if tgt == nm and a <= i < b and t is not None and s is not None:
                    # 的の色を、突く側の色に置きかえる（的の上から重ねると、半分すけた的のふちが細い線で残る）
                    y0, y1, x0, x1 = max(t[0], s[0]), min(t[1], s[1]), max(t[2], s[2]), min(t[3], s[3])
                    if y1 <= y0 or x1 <= x0:
                        continue
                    ti = (slice(y0 - t[0], y1 - t[0]), slice(x0 - t[2], x1 - t[2]))
                    si = (slice(y0 - s[0], y1 - s[0]), slice(x0 - s[2], x1 - s[2]))
                    d = s[5][si] * (s[4][si] - tc[ti])
                    fr[y0:y1, x0:x1] += t[5][ti] * d
                    tc = tc.copy()
                    tc[ti] += d
        if inv is None:                                                     # 光は、集中線より先に（線の黒をうすめない）。反転（ネガ）の間は入れない
            fr = optics.shine(fr, self.shine, i, self.fps)
        for e, lf in self.lines_at(i):
            fr = fr * self.p._keep(("lines", lf, tuple(e.get("center", (0.5, 0.5))), e.get("spread", 1.35), W),
                                   lambda: E.lines_map(self.p.rgb(lf), e.get("center", (0.5, 0.5)), W, H, e.get("spread", 1.35)))
        if inv is not None:
            fr = 1 - fr
        if i in self.shake:
            from .previz_edit import _shift
            fr = _shift(fr, *self.shake[i])
        return np.clip(fr, 0, 1)

    def ends(self) -> tuple[int, int] | None:
        """つなぎ目で見る、はじめと終わりのコマ（白コマ・黒コマは飛ばす。それしかないカットは None）"""
        ks = [i for i in range(self.n) if i not in self.cover]
        return (ks[0], ks[-1]) if ks else None

    def rows(self) -> list[tuple[str, list[str]]]:
        """露出の表の帯に描く行（層ごと。白コマ・黒コマは、どの行にも出す）"""
        r = [(nm, [self.cover.get(k, x) for k, x in enumerate(s)]) for nm, s in self.sheets.items()]
        return r or [("", [self.cover.get(k, "絵") for k in range(self.n)])]


def _tell_limbs(c: "Cut", width: int) -> None:
    """limb の部品が、足や手まで届かないコマを知らせる。width: 場面の幅（px。小さく作っているときも、元の大きさの px で出す）"""
    for L in c.layers:
        if not L.get("limb"):
            continue
        a, b = L["limb"]
        got = [0.0 if i in c.cover or c.off(a, i) or c.off(b, i) or c.off(L["name"], i) else c.short_of(L["name"], i) * width / c.W for i in range(c.n)]
        for far, say, fix in ((True, "のばしきっても届きません", "体を近づける（腰を下げる）か、足や手を近くに置いてください。歩幅が大きすぎることもあります"),
                              (False, "たたみきっても、近すぎます", "体を離すか、足や手を遠くに置いてください")):
            bad = [i for i, g in enumerate(got) if (g > 1 if far else g < -1)]
            if bad:
                runs = []
                for i in bad:
                    if runs and i == runs[-1][1] + 1:
                        runs[-1][1] = i
                    else:
                        runs.append([i, i])
                at = "・".join(f"{x}" if x == y else f"{x}〜{y}" for x, y in runs[:6]) + (" ほか" if len(runs) > 6 else "")
                print(f"  ⚠ {c.name}: {L['name']} に、{a} と {b} を{say}（{at} コマ目。いちばん大きい所で {max(abs(got[i]) for i in bad):.0f} px）。{fix}")


def _tell_loops(c: "Cut", width: int) -> None:
    """loop の 1 周の終わりと始まりがちがって、画面の中でとぶ層を知らせる。横に流す背景（solid）は、とばして継ぐ使い方があるので見ない"""
    for L in c.layers:
        o, nm = L.get("loop"), L["name"]
        if not o or L.get("solid"):
            continue
        t = next((t for t in range(o["delay"] % o["every"] or o["every"], c.n, o["every"]) if not o["times"] or t < o["delay"] + o["times"] * o["every"]), None)
        if t is None or not all(c.seen(nm, i) for i in (t - 1, t)):
            continue
        up = L.get("on")
        a, b = c._size(up, t) if up else (c.W, c.H)
        w = width * (c.spot(up, t)[1] if up else 1.0)            # path の 1.0 が何 px か（つないだ部品なら、親の絵の幅）
        h, say = w * b / a, []
        for what, d in o["gap"]:
            if what == "alpha":
                say += [f"濃さが {abs(d[0]):.0%}"] if abs(d[0]) > 0.02 else []
                continue
            px, turn = (math.hypot(d[0] * w, d[1] * h), d[3] if len(d) > 3 else 0.0) if what == "path" else (0.0, d[0])
            say += [f"場所が {px:.0f} px"] if px > 2 else []
            say += [f"大きさが {abs(d[2]) / float(L.get('width', 1.0)):.0%}"] if what == "path" and len(d) > 2 and abs(d[2]) > 0.02 * float(L.get("width", 1.0)) else []
            say += [f"角度が {abs((turn + 180) % 360 - 180):.0f} 度"] if abs((turn + 180) % 360 - 180) > 1 else []
        if say:
            print(f"  ⚠ {c.name}: {nm} は、1 周の終わり（{o['every']} コマ目のキー）と始まりで、{'、'.join(say)} ちがうので、{o['every']} コマごとにとびます。"
                  f"もとの形へ戻る動きなら、{o['every']} コマ目のキーを消してください（始まりの形へ、なめらかに戻ります）。進んでいく動きなら、loop に \"carry\": true を書きます")


def _tell_motion(c: "Cut", scene: Path, fps: int) -> None:
    """絵の枚数が足りない所を知らせる: 動く間のコマ打ちが粗い所と、回り込みで同じ絵のままカメラが回りすぎる所（checks.py）"""
    skip = (*E.COVER, *NONE)
    for name in c.sheets:
        checks.tell_coarse(f"{c.name} の層 {name}", c.shown(name), fps, skip)
    b = c.spec.get("bg")
    m = re.match(r"src/previz/bg/([^/{]+)/[^/]*\{", Path((b.get("file") if isinstance(b, dict) else b) or "").as_posix())
    cut = next((q for q in (read_json(scene / "art" / "art.json").get("previz") or {}).get("cuts") or [] if m and q.get("name") == m.group(1)), None)
    turn = checks.cam_turn(cut, c.n, fps) if cut else None
    if not turn:
        return
    for L in c.layers:                                # 毎コマ替わる絵（{i:04d}）と、動かす小道具（path だけの層）は見ない
        if "book" not in L and "{i" not in str(L.get("file")) and (L["name"] in c.sheets or not (L.get("path") or L.get("on"))):
            checks.tell_turns(f"{c.name} の層 {L['name']}", [x or Path(L["file"]).stem for x in c.shown(L["name"])], turn, skip)


def _sounds(cfg: dict, parts: dict, full: list, fps: int) -> tuple[list[dict], list[str]]:
    """鳴らす音の全部（カットの sfx と、カットをまたぐ sound）→ ([音と、鳴らす時刻], parts にないカットに置いた sound の at)。
    parts: 書き出す順の {(カット, 何回目か): (Cut, 始まりのコマ)}"""
    events, out_of = [], []
    for c, k in parts.values():
        for s in c.spec.get("sfx") or []:
            a = c.at(s["at"])
            events.append({**s, "t": (k + a) / fps, "cut_end": (k + c.n) / fps, "label": f"{c.name}+{a}"})
    for s in cfg.get("sound") or []:
        m = re.fullmatch(r"\s*([^+/\s]+)\s*(?:/\s*(.+)|\+\s*(\d+))?\s*", str(s["at"]))
        name, _, nth = ("", "", "") if not m else (m.group(1), "", "") if m.group(1) in cfg["cuts"] else m.group(1).partition("#")
        if not m or name not in cfg["cuts"] or not re.fullmatch(r"([1-9]\d*)?", nth) or m.group(1).endswith("#"):
            raise SystemExit(f"film の sound の at が読めません: {s['at']}（「カット+コマ」か「カット/層:絵+コマ」。同じカットの 2 回目なら「カット#2+コマ」）")
        times, which = full.count(name), (name, int(nth or 1))
        if name in full and which[1] > times:
            raise SystemExit(f"film の sound の at: {s['at']} の {name} は、order に {times} 回しかありません")
        if times > 1 and not nth:
            print(f"  sound の {s['at']} は、1 回目の {name} に合わせます（2 回目なら {name}#2{str(s['at']).strip()[len(name):]}）")
        if which in parts:
            c, k = parts[which]
            a = c.at(m.group(2)) if m.group(2) else int(m.group(3) or 0)
            events.append({**s, "t": (k + a) / fps, "label": f"{c.name}+{a}"})
        else:
            out_of.append(str(s["at"]).strip())
    return events, out_of


def _strip(cfg: dict, pics: Pictures, made: dict, full: list, shots: list, span: list, fps: int, out: Path) -> Path:
    """--frames: 選んだコマ shots（contact.chosen。span は、間引く前の全部）を、1 枚に並べる。前のカットから置いて、ここで鳴り始める音も出す"""
    from . import contact
    parts = {}
    if shots[0][2] is None:                           # 前のカットの長さが、まだ決まっていない（通しのコマが分からない）
        q = shots[0][0]
        parts[full[q], full[:q + 1].count(full[q])] = (made[full[q]], 0)
    else:
        k, cuts, me = 0, dict(made), next(iter(made.values()))
        for i, n in enumerate(full):
            try:                                      # 一覧に出さないカットは、作りかけでもよい
                if n not in cuts:
                    cuts[n] = Cut(pics, n, cfg["cuts"][n], me.W, me.H, fps)
                    for s in cuts[n].spec.get("sfx") or []:
                        cuts[n].at(s["at"])
            except SystemExit:
                cuts[n] = None
            if cuts[n]:
                parts[n, full[:i + 1].count(n)] = (cuts[n], k)
            k += cut_frames(cfg["cuts"][n]) if cuts[n] is None else cuts[n].n
            if i >= span[-1][0]:
                break
    events, _ = _sounds(cfg, parts, full, fps)
    W, H = next(iter(made.values())).W, next(iter(made.values())).H
    return contact.lay(shots, full, in_turn(lambda s: (made[full[s[0]]].frame(s[1]) * 255 + 0.5).astype(np.uint8), shots, _hands(W, H)),
                       [(round(e["t"] * fps), Path(e["file"].split(":")[-1]).stem) for e in events], fps, out, span)


def run(scene: Path, only=None, dry: bool = False, scale: float | None = None, out=None, frames: str | None = None, plain: bool = False) -> Path | None:
    """frames（"40-60"）: 動画は書き出さずに、そのコマだけを 1 枚に並べる（scale を書かなければ、並べる大きさに合わせて小さく作るので、速い）
    plain: 撮影の仕上げ（light・bloom・blur）を入れずに撮る。いつもの版を消さないように、名前に .plain を付ける"""
    from . import contact, sfx
    from .previz_edit import _mux, sheet_chart
    from .render import Frames
    scene = Path(scene).resolve()
    cfg = load_cfg(scene)
    fps = int(cfg.get("fps", 24))
    full = cfg.get("order") or list(cfg["cuts"])
    # カットの並び（名前, 何回目か）。同じカットを何度並べてもよいので、始まりの時刻は、名前でなく並びの順で持つ
    must_know(only, full, what="film のカットの並び")
    order = [(c, full[:i + 1].count(c)) for i, c in enumerate(full) if not only or c in only]
    if only:                                          # 確かめるだけのときは、続けて同じカットを出さない
        order = [o for i, o in enumerate(order) if not i or o[0] != order[i - 1][0]]
    shots, tag, span = [], "", []
    if frames is not None:
        shots, tag, span = contact.chosen(frames, [(c, _length(c, cfg["cuts"][c], bool(only) and c not in only)) for c in full], only)
        order = [(full[q], full[:q + 1].count(full[q])) for q in dict.fromkeys(q for q, *_ in shots)]
        if scale is None:                             # 並べる大きさの 2 倍までで作れば、絵は同じに見える
            scale = min(1.0, 2 * contact.tile(len(shots)) / cfg.get("size", [1920, 1080])[0])
    W, H = out_size(*cfg.get("size", [1920, 1080]), scale or 1.0)
    if not order:
        raise SystemExit("書き出すカットがありません（--only の名前を確かめてください）")
    optics.film_look({c: cfg["cuts"][c] for c in dict.fromkeys(c for c, _ in order)}, plain)
    tail = ".plain" if plain else ""
    pics = Pictures(scene)
    made = {c: Cut(pics, c, cfg["cuts"][c], W, H, fps) for c, _ in order}
    cuts = [made[c] for c, _ in order]
    uses = [(c.name, w, f) for c in made.values() for w, f in c.uses()]
    lost = list(dict.fromkeys((n, f) for n, _, f in uses if not (scene / "art" / f).is_file()))
    if lost:
        drawn = all(Path(f).parts[:2] == ("src", "draw") for _, f in lost)      # draw が描く・置く絵だけが、まだない
        raise SystemExit("絵がありません:\n" + "\n".join(f"  {n}: {scene / 'art' / f}" for n, f in lost[:20]) + (f"\n  ほか {len(lost) - 20} 枚" if len(lost) > 20 else "")
                         + (f'\n  先に python -m celkit draw "{scene}" で描かせてください（描けた紙をもう置いてあれば、--place を付けると、描かずに切り分けます）' if drawn
                            else art_first(scene) or "\n  絵の場所は、場面の art/ からの場所で書きます"))
    can = {f: readable(scene / "art" / f) for f in dict.fromkeys(f for *_, f in uses)}
    if not all(can.values()):
        raise SystemExit("絵として読めません（こわれているか、とちゅうで切れています）。描き直すか、入れ直してください:\n"
                         + "\n".join(f"  {n}{w}: {scene / 'art' / f}" for n, w, f in [u for u in uses if not can[u[2]]][:20]))
    seen = {c.name: [s for i in range(c.n) if i not in c.cover for s in c.stack(i)] for c in made.values()}
    cels = [(c, L, list(dict.fromkeys(f for M, f, _ in seen[c.name] if M is L))) for c in made.values() for L in c.layers if "book" not in L]
    for f, solid in dict.fromkeys((fs[0], bool(L.get("solid"))) for _, L, fs in cels if fs):
        pics.check_cel(f, solid)             # 層ごとに、はじめの 1 枚
    for c, L, fs in cels:                    # width と at は、絵ごとの幅と真ん中で効く
        if fs:
            wh = {f: Image.open(scene / "art" / f).size for f in dict.fromkeys(fs)}
            odd = [f for f, (w, h) in wh.items() if abs(off_by((h, w), wh[fs[0]][::-1])) > 0.01]
            if odd:
                print(f"  ⚠ {c.name} の層 {L['name']}: 縦と横の比がちがう絵が混ざっています（{fs[0]} {'×'.join(map(str, wh[fs[0]]))}、{odd[0]} {'×'.join(map(str, wh[odd[0]]))}）。"
                      "絵の幅を width に合わせ、真ん中を at に置くので、絵が替わると大きさと足もとが変わります。同じ大きさの台紙に描いた、切り抜く前の絵を使ってください")
    for c in made.values():
        _tell_motion(c, scene, fps)
        _tell_limbs(c, cfg.get("size", [1920, 1080])[0])
        _tell_loops(c, cfg.get("size", [1920, 1080])[0])
    for where, eg, ls in [*((f"cuts.{n} の sfx", '{"at": 6, "file": "builtin:tick"}', (C or {}).get("sfx")) for n, C in cfg["cuts"].items()),
                          ("sound", '{"at": "c1+0", "file": "sound/room.wav"}', cfg.get("sound"))]:
        sfx.check_list(ls, f"film の {where}", eg)
    sfx.check([s.get("file") for c in cuts for s in c.spec.get("sfx") or []] + [s.get("file") for s in cfg.get("sound") or []], scene, "film の ")
    work = scene / "build" / "film"
    work.mkdir(parents=True, exist_ok=True)
    if shots:
        print(f"[film --frames] {len(shots)} コマを 1 枚に並べます（動画は書き出しません）")
        return _strip(cfg, pics, made, full, shots, span, fps, Path(out) if out else work / f"frames_{tag}{tail}.jpg")
    print(f"[film] {len(cuts)} カット、{sum(c.n for c in cuts)} コマ（{sum(c.n for c in cuts) / fps:.2f} 秒）、{W}×{H}" + ("（--dry: 確かめるためのコマだけ）" if dry else ""))
    start = [sum(c.n for c in cuts[:i]) for i in range(len(cuts))]
    total = sum(c.n for c in cuts)
    events, out_of = _sounds(cfg, dict(zip(order, zip(cuts, start))), full, fps)
    if out_of:
        print(f"  --only で書き出さない所の sound は、鳴らしません: {'、'.join(out_of)}")
    for c in made.values():
        sheet_chart(c.rows(), "", 1920, 160 + 130 * len(c.rows())).save(work / f"sheet_{c.name}.png")
    lone, pos = f"{picked(made) if only else ''}{tail}", []
    for c, k in order:                                # カットが、作品の中の何番目か（--only で、となりでないカットを組にしない）
        pos.append([i for i, n in enumerate(full) if n == c][k - 1])
    blank, faces = {pos[q] for q, c in enumerate(cuts) if not c.ends()}, {}      # faces: つなぎ目で見るコマ {(カットの名前, コマ): 小さな絵}

    def tell_joins():
        at = lambda q, i: (i, start[q] + i, faces[cuts[q].name, i])
        ends = [(pos[q], c.name, *(at(q, i) for i in c.ends())) for q, c in enumerate(cuts) if c.ends()]
        contact.joins(contact.pair_up(ends, blank), fps, work / f"joins{lone}.jpg")
    if dry:
        def still(j):
            c, i = j
            px = (c.frame(i) * 255 + 0.5).astype(np.uint8)
            Image.fromarray(px).save(work / f"still_{c.name}_{i:03d}{tail}.png")
            return contact.small(px) if i in (c.ends() or ()) else None
        ks = {c: {0, c.n // 2, c.n - 1} | {k for k in c.cover} | {*(c.ends() or ())} | {c.at(e.get("at", 0)) for e in c.spec.get("fx") or []} for c in made.values()}
        js = [(c, i) for c in ks for i in sorted(ks[c]) if 0 <= i < c.n]
        for (c, i), im in zip(js, in_turn(still, js, _hands(W, H))):
            if im is not None:
                faces[c.name, i] = im
        tell_joins()
        print(f"  確かめるためのコマと露出の表 → {work}")
        return None
    tmp = work / f"_film_{os.getpid()}.mp4"           # 同じ場面を 2 つ同時に書き出しても、ぶつからない
    lum = []

    def shoot(run):                                   # 同じ絵が続くコマ（止め）は、1 回だけ作る
        fr = cuts[run[0]]._frame(run[1])
        return E.luma(fr), (fr * 255 + 0.5).astype(np.uint8)
    runs = [(q, ks[0], len(ks)) for q, c in enumerate(cuts) for ks in ([*g] for _, g in groupby(range(c.n), c._state))]
    with Frames(tmp, W, H, fps) as pr:
        for (q, i, n), (lu, px) in zip(runs, in_turn(shoot, runs, _hands(W, H))):
            c = cuts[q]
            if not i:
                step = Steps(c.name, c.n)
            step(i)
            lum += [lu] * n
            for k in c.ends() or ():
                if i <= k < i + n and (c.name, k) not in faces:
                    faces[c.name, k] = contact.small(px)
            for _ in range(n):
                pr.add(px)
            if i + n == c.n:
                print(f"  {c.name}: {c.n} コマ（{start[q] / fps:.2f} 秒から）", flush=True)
                if c not in cuts[q + 1:]:             # あとでもう一度出すカットなら、覚えている絵をそのまま使う
                    c.placed.clear()
    E.print_flashes(lum, fps)
    tell_joins()
    final = Path(out) if out else scene / "build" / f"{scene.name}{lone}.mp4"
    final = _mux(tmp, events, total / fps, scene, final, whole=not only, loud=cfg.get("loudness"))
    print(f"  できた動画 → {final}（{total} コマ、{total / fps:.2f} 秒）")
    return final
