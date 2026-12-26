"""解説動画のナレーション役（python -m celkit narrate <フォルダ>）。

台本（フォルダの narration.json）から、一人か二人以上のナレーション役を、背景を抜いて撮り、解説の画面か用意した動画の下の角に重ねて 1 本の mp4 にする。

  1. 人ごとに場面を作る（<フォルダ>/build/<人>/。絵は narration.json の cast.<人>.from の場面から写す。元の場面はさわらない）
  2. 声（はじめの人の場面で作り、ほかの人の場面へ控えを写す。同じ台詞・声・口調なら作り直さない。
     narration.json の voices に声の控えのフォルダがあれば、そこから写して使う）。
     後ろに置く動画が台詞より長いときは、最後の台詞のあとの間（tail）をのばして、人が動画の終わりまで動き続けるようにする
  3. 口パクの時刻取り（文字から。ん・ま・ば・ぱ の閉じ口が出る vowel が既定）→ 台本の印（point・talk・nod）を、音の時刻で見る所とうなずきにする
  4. 人ごとに、背景を抜いた .mov を書き出す（render --scale 0.5）
  5. 中身（content: 解説の画面・動画・絵・無地）の上に、人を下の角に置き（左の角は左右反転）、字幕（二人以上なら話す人の名前つき）を入れて mp4 にする。
     動画に音があれば、声と混ぜる

置き方:
  - 人は 500 四方。右の角は四方の右のふちが画面の外へ 13 px、左の角は反転して左へ 13 px。下は 2 px 外（胸の下のふちを画面の下に）
  - 見る所: 一人のときは base（front＝正面が基本・center＝中身が基本）。二人以上のときは、話す人は talk の台詞だけ正面、ほかは相手（＝中身の側）。
    聞く人は話す人を見る（右下の人の中身の 14 度の絵は画面の左向き、左下の人は反転するので画面の右向き。どちらも相手と中身の側になる）
  - 聞く人のあいづち: 台詞の nod の時刻に、話していない人が小さくうなずく（うなずく、強さ 0.5）
くわしくは docs/reference.ja.md「解説動画のナレーション役（narrate）」。
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import filecmp
import re
import shutil
import subprocess
from pathlib import Path

from .scene import NUM, read_lines
from .util import drop, half, is_num, read_json, swap_in, write_json

OUT_W, OUT_H = 1920, 1080
NAR = 500                                  # 人の四方の大きさ（画面の px）
EDGE_X, EDGE_Y = 13, 2                     # 四方のふちを画面の外へ出す px（右の肩は画面の右から 16 px ほど）
BG = "#f6f1e7"
COLORS = ["#3f8f74", "#e8664a", "#4f7fb0", "#9a6bb5"]   # 字幕の名前の色（cast の color で替えられる）
DEF_LIPSYNC = {"mode": "vowel", "map": {"N": "X"}}       # 閉じ口（ん・ま・ば・ぱ）を、文字からの時刻取りで出す（声の大きさの口パクでは出ない）
MARKS = ("point", "talk", "nod")
CAST_KEYS = ("from", "layer", "viewTop", "style", "voice", "name", "corner", "flip", "color", "mood")   # cast.<人> に書ける名前
TAIL = 1.2
FPS = 24


def load(p):
    return read_json(p)


def save(p, o):
    half(p).write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    swap_in(half(p), Path(p))


class Project:
    def __init__(self, folder: str):
        self.dir = Path(folder).resolve()
        f = self.dir / "narration.json"
        if not f.is_file():
            raise SystemExit(f"{self.dir} に narration.json がありません")
        self.data = load(f)
        self.cast = self.data.get("cast") or {}
        if not self.cast:
            raise SystemExit("narration.json に cast（話す人）がありません")
        self.who = list(self.cast)            # はじめの人の場面で声を作り、その人の .mov の音を使う
        self.lines = self.data.get("lines") or []
        for i, L in enumerate(self.lines):
            if L.get("who") not in self.cast:
                raise SystemExit(f"台詞 {i} の who「{L.get('who')}」が cast にありません")
        self.build = self.dir / "build"
        self.tail = float(self.data.get("tail", TAIL))
        self.redo = False                     # 人を撮り直しているあいだは True（場面は build/_new_<人> で作り、できてから入れかえる）
        self.extra = 0.0                      # 後ろの動画が台詞より長いとき、最後の間に足す秒
        self.corner = {}
        for w in self.who:
            for k in self.cast[w]:
                if k not in CAST_KEYS and not k.startswith(("_", "/", "note")):
                    print(f"  ⚠ cast.{w} の「{k}」は、narration.json では効きません（書けるのは {'・'.join(CAST_KEYS)}）")
            c = self.cast[w].get("corner") or ("right" if w == self.who[0] else "left")
            if c not in ("right", "left"):
                raise SystemExit(f"cast.{w}.corner は right か left です: {c}")
            self.corner[w] = c

    def scene(self, who: str) -> Path:
        return self.build / (f"_new_{who}" if self.redo else who)

    def src(self, who: str) -> Path:
        s = self.cast[who].get("from")
        if not s:
            raise SystemExit(f"cast.{who}.from（絵を写す元の場面）がありません")
        p = (self.dir / s).resolve()
        if not (p / "scene.json").is_file():
            raise SystemExit(f"cast.{who}.from の {p} は場面のフォルダではありません")
        return p


# ---- 1. 人ごとの場面 ----

def cel_index(P: Project, who: str) -> dict:
    """写す絵の一覧（art/cels/index.json）。viewTop があれば、撮る枠を上へ広げる（絵はさわらない）。髪のてっぺんが枠のふちに近いと、頭が上がったときに切れる。
    上へ広げる px は、narration.json に書かなければ、借りる場面の cast.<人>.viewTop（頭がふちに近いキャラは、場面のほうに書いておける）"""
    S = P.src(who)
    if not (S / "art" / "cels" / "index.json").is_file():
        raise SystemExit(f"{S} にセル（art/cels）がありません。先に python -m celkit art {S} を動かしてください")
    idx = load(S / "art" / "cels" / "index.json")
    top = P.cast[who].get("viewTop", (load(S / "scene.json").get("cast", {}).get(who) or {}).get("viewTop", 0))
    if not is_num(top or 0):
        raise SystemExit(f"cast.{who}.viewTop（撮る枠を上へ広げる px）は、数で書いてください（いまは {json.dumps(top, ensure_ascii=False)}）")
    if top:
        x, y, w, h = idx.get("view") or [0, 0, *idx["frame"]]
        idx["view"] = [x, y - top, w, h + top]
    return idx


def prepare(P: Project) -> None:
    """人ごとの場面のフォルダを作り直す（絵を写す）。作った声（料金と時間のかかった物）は残す。"""
    for who in P.who:
        D = P.scene(who)
        voice = D / "build" / "voice"
        for p in [*D.glob("*"), *(D / "build").glob("*")]:
            if p not in (D / "build", voice):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        if not voice.is_dir() and (P.build / who / "build" / "voice").is_dir():      # 前に撮ったときの声から始める
            shutil.copytree(P.build / who / "build" / "voice", voice)
        S = P.src(who)
        (D / "art").mkdir(parents=True, exist_ok=True)
        if (S / "art" / "art.json").is_file():   # 絵の作り方。撮るのには使わない（セルだけの場面もある）
            shutil.copy2(S / "art" / "art.json", D / "art" / "art.json")
        shutil.copytree(S / "art" / "cels", D / "art" / "cels")
        save(D / "art" / "cels" / "index.json", cel_index(P, who))
        seed = P.data.get("voices")
        if seed and who == P.who[0] and not voice.is_dir():   # 用意した声の控え（manifest.json つき）。同じ台詞・声・口調なら声を作らない
            v = (P.dir / seed).resolve()
            if not (v / "manifest.json").is_file():
                raise SystemExit(f"voices の {v} に manifest.json がありません")
            (D / "build").mkdir(exist_ok=True)
            shutil.copytree(v, voice)


def take_new(P: Project) -> None:
    """全員を撮り終えたら、作った場面（build/_new_<人>）を、前の場面（build/<人>）と入れかえる。
    全員の分がそろうまで前の場面（_old_<人>）を残し、1 人でも入れかえられなければ、全員を前の場面に戻す。
    build/_swap.json があって done がなければ、入れかえのとちゅう（落ちたら、次に動かしたときに put_back が戻す）"""
    P.redo = False
    put_back(P)
    mark, old = P.build / "_swap.json", [w for w in P.who if P.scene(w).exists()]
    write_json(mark, {"who": P.who, "old": old})
    try:
        for w in old:
            swap_in(P.scene(w), P.build / f"_old_{w}")
        for w in P.who:
            swap_in(P.build / f"_new_{w}", P.scene(w))
        write_json(mark, {"who": P.who, "old": old, "done": True})   # ここで、入れかえが済んだことになる（このあと印や前の場面を消せなくても、前の人には戻さない）
    except BaseException as e:
        put_back(P)
        if isinstance(e, SystemExit):
            raise SystemExit(f"{P.build} の中の物（人の動画など）が、ほかのアプリ（動画の再生など）で開かれているので、撮り直した人と入れかえられません。"
                             "前の人に戻しました。閉じて、もう一度動かしてください（声は作り直しません）")
        raise
    for w in old:
        drop(P.build / f"_old_{w}")
    drop(mark)


def put_back(P: Project) -> None:
    """入れかえのとちゅうで止まっていたら（_swap.json が残っていて、done がない）、全員を前の場面に戻す。済んだあとの残り（_old_<人>）は片づける"""
    at = lambda w, k="": P.build / f"{k}{w}"
    mark = P.build / "_swap.json"
    if mark.is_file():
        m, moved = load(mark), False
        for w in [] if m.get("done") else m["who"]:
            if w in m["old"] and not at(w, "_old_").exists():
                continue                       # まだ、前の場面のまま
            if at(w).exists():                 # もう入れた新しい場面
                swap_in(at(w), at(w, "_new_"))
                moved = True
            if w in m["old"]:
                swap_in(at(w, "_old_"), at(w))
                moved = True
        if moved:
            print("  入れかえのとちゅうで止まっていたので、前に撮った人に戻しました")
        drop(mark)
    for w in P.who:
        if at(w, "_old_").exists():
            drop(at(w, "_old_")) if at(w).exists() else swap_in(at(w, "_old_"), at(w))


def base_scene(P: Project, who: str) -> dict:
    """元の場面から、その人の層だけを残し、透明・1080 四方・カメラの寄りなしで撮る形にする。"""
    sc = load(P.src(who) / "scene.json")
    sc["title"] = P.data.get("title", P.dir.name) + f"（{who} の層）"
    sc["note"] = f"python -m celkit narrate {P.dir.name} が {P.cast[who]['from']} から作った。直すときは narration.json を直して narrate し直す"
    sc["alpha"] = True
    sc["subtitles"] = False          # 字幕は重ねる側で、画面の下に出す
    sc["size"] = [1080, 1080]        # 人のまわりだけ（絵の真ん中の 1080 四方）
    sc["frameFit"] = "height"        # 絵の高さを四方に合わせる（横長の場面を借りても、人が小さくならない）
    lid = P.cast[who].get("layer", f"{who}_up")
    sc["layers"] = [L for L in sc["layers"] if L["id"] == lid]
    if not sc["layers"]:
        raise SystemExit(f"{P.cast[who]['from']} に層 {lid} がありません（cast.{who}.layer で名前を書けます）")
    sc["camera"] = [{"t": 0, "zoom": 1.0}]
    sc["look"] = {"vignette": 0, "grain": 0}
    sc["telops"], sc["lines"] = [], []
    sc.pop("tailNote", None)
    sc["lipsync"] = P.data.get("lipsync", DEF_LIPSYNC)
    sc["tail"] = round(P.tail + P.extra, 3) if P.extra else P.data.get("tail", TAIL)
    return sc


def _is_zero(t) -> bool:
    try:
        return float(t) == 0
    except (TypeError, ValueError):   # "L2.end+0.5" のような書き方
        return False


def cast_entry(P: Project, who: str) -> dict:
    src = load(P.src(who) / "scene.json")["cast"]
    if who not in src:
        raise SystemExit(f"{P.cast[who]['from']} の cast に {who} がいません")
    c = src[who]
    # mood: 台詞の間に気持ちを替える（[["L2.end+0.5", "ふつう"], ...]）。元の場面の mood は使わない
    own = P.cast[who].get("mood", [])
    c["mood"], c["acts"] = [*([] if any(_is_zero(m[0]) for m in own) else [[0, "ふつう"]]), *own], []
    for k in ("style", "voice", "name"):
        if k in P.cast[who]:
            c[k] = P.cast[who][k]
    return c


# ---- 台本の印 → 見る所・うなずき ----

def check_marks(P: Project) -> None:
    """台詞の point・nod の書きまちがいを、声を作る前に知らせる。null は、書いていないのと同じ"""
    form = re.compile(rf"(?:L(\d+))?(?:\s*[+-]\s*{NUM}|(?:\.(?:start|end)(?:\s*[+-]\s*{NUM})?|~[^+-]+(?:[+-]{NUM})?))|L(\d+)|{NUM}")

    def ok(t):
        m = form.fullmatch(t) if isinstance(t, str) else None
        return is_num(t) or bool(m) and int(m[1] or m[2] or 0) < len(P.lines)
    for i, L in enumerate(P.lines):
        p, n = L.get("point"), L.get("nod")
        eg = 'は、".start"・".end-0.2"・"~k o n o"（音の並び）・"L2.end"・秒の数のどれか'
        if p is not None and not (isinstance(p, list) and len(p) == 2 and all(map(ok, p)) and not (is_num(p[0]) and is_num(p[1]) and p[0] >= p[1])):
            raise SystemExit(f'台詞 {i} の point は、中身を見る始まりと終わりの 2 つを、"point": [".start", ".end"] のように書いてください（いまは {json.dumps(p, ensure_ascii=False)}）。時刻{eg}です')
        if n is not None and not ok(n):
            raise SystemExit(f'台詞 {i} の nod は、うなずく時刻を、"nod": ".end-0.2" のように書いてください（いまは {json.dumps(n, ensure_ascii=False)}）。時刻{eg}です')


def anchor(t: str, detail: list) -> float:
    """"L2~s o r e g a-0.1" を秒に直す: 台詞 2 の音の並び（口パクの時刻取りの detail）の始まり ＋ 足し引き。"""
    m = re.match(r"L(\d+)~([^+-]+)([+-][\d.]+)?$", t)
    if not m:
        raise SystemExit(f"時刻の書き方が読めません: {t}")
    i, want, off = int(m.group(1)), m.group(2).split(), float(m.group(3) or 0)
    ph = next(d for d in detail if d["i"] == i)["phonemes"]
    names = [p[2] for p in ph]
    for k in range(len(names) - len(want) + 1):
        if names[k:k + len(want)] == want:
            return round(ph[k][0] + off, 3)
    raise SystemExit(f"台詞 {i} に音の並び「{' '.join(want)}」がありません: {' '.join(names)}")


def at(spec, i: int, detail):
    """台本の時刻の書き方を、celkit が読む形（"L3.end+0.2" か秒）に直す。音の並び（~）は時刻取りのあとで秒になる（まだなら None）。"""
    if not isinstance(spec, str):
        return float(spec)
    if spec.startswith("L"):
        if "~" in spec:
            return anchor(spec, detail) if detail else None
        return spec
    if spec.startswith("."):
        return f"L{i}{spec}"
    if spec.startswith("~"):
        return anchor(f"L{i}{spec}", detail) if detail else None
    return float(spec)


def solo_looks(lines: list, base: str, detail) -> list:
    if base == "front":   # 正面が基本。point の所だけ中身を見る
        keys = [[0, "front"]]
        for i, L in enumerate(lines):
            if L.get("point") is not None:
                a, b = (at(s, i, detail) for s in L["point"])
                if a is None or b is None:
                    continue
                keys += [[a, "content"], [b, "front"]]
        return keys
    if base == "center":  # 中身が基本。talk（見ている人に話しかける台詞）だけ正面
        prev = "front" if lines and lines[0].get("talk") else "content"
        keys = [[0, prev]]
        for i, L in enumerate(lines):
            s = "front" if L.get("talk") else "content"
            if s != prev:   # 正面へは台詞の 0.2 秒前、中身へは 0.3 秒前に向く
                keys.append([f"L{i}.start{-0.2 if s == 'front' else -0.3:+}", s])
                prev = s
        return keys
    raise SystemExit(f"base は front か center です: {base}")


def group_looks(lines: list, who_list: list) -> dict:
    """二人以上: 話す人は talk の台詞だけ正面、ほかは相手（＝中身の側）。聞く人は話す人を見る。正面へは 0.2 秒前、相手へは 0.3 秒前に向く。"""
    out = {w: [] for w in who_list}
    for who in out:
        prev = None
        for i, L in enumerate(lines):
            s = "front" if (L["who"] == who and L.get("talk")) else "content"
            if s != prev:
                out[who].append([0 if i == 0 else f"L{i}.start{-0.2 if s == 'front' else -0.3:+}", s])
                prev = s
    return out


def group_nods(lines: list, who_list: list, detail) -> dict:
    """聞き手のあいづち: 台詞の nod の時刻に、話していない人が小さくうなずく（強さ 0.5）。"""
    acts = {w: [] for w in who_list}
    for i, L in enumerate(lines):
        if L.get("nod") is not None:
            t = at(L["nod"], i, detail)
            if t is not None:
                for w in who_list:
                    if w != L["who"]:
                        acts[w].append([t, "うなずく", 0.5])
    return acts


def sound_file(P: Project, i: int, f: str) -> str:
    """台詞の "file"（用意した音）: narration.json からの場所。人ごとの場面（build/<人>/）から見た場所に直す。"""
    p = (P.dir / f).resolve()
    if not p.is_file():
        q = (P.scene(P.who[0]) / f).resolve()   # build/<人>/ からの場所で書いてあるもの
        if not q.is_file():
            raise SystemExit(f"台詞 {i} の音がありません: {p}（file は、narration.json のあるフォルダからの場所で書きます）")
        p = q
    try:
        return Path(os.path.relpath(p, P.scene(P.who[0]))).as_posix()
    except ValueError:   # 別のドライブ
        return p.as_posix()


def make_scenes(P: Project, detail) -> dict:
    """人 → その人だけを撮る場面（scene.json の中身）"""
    check_marks(P)
    cast = {w: cast_entry(P, w) for w in P.who}
    lines = [{k: (sound_file(P, i, v) if k == "file" and v else v) for k, v in L.items() if k not in MARKS} for i, L in enumerate(P.lines)]
    if len(P.who) == 1:
        w = P.who[0]
        cast[w]["look"] = solo_looks(P.lines, P.data.get("base", "front"), detail)
    else:
        looks, nods = group_looks(P.lines, P.who), group_nods(P.lines, P.who, detail)
        for w in P.who:
            cast[w]["look"], cast[w]["acts"] = looks[w], nods[w]
    return {w: {**base_scene(P, w), "cast": json.loads(json.dumps(cast)), "lines": lines} for w in P.who}


def write_scenes(P: Project, detail) -> None:
    for w, sc in make_scenes(P, detail).items():
        save(P.scene(w) / "scene.json", sc)


def copy_voice(P: Project) -> None:
    v = P.scene(P.who[0]) / "build" / "voice"
    for w in P.who[1:]:
        o = P.scene(w) / "build" / "voice"
        if o.exists():
            shutil.rmtree(o)
        (P.scene(w) / "build").mkdir(parents=True, exist_ok=True)
        shutil.copytree(v, o)


# ---- 5. 重ねる ----

def wrap_sub(text: str, per_line: int) -> str:
    """per_line 字より長い字幕は、真ん中にいちばん近い句読点（。、！？ と空白）のあとで 2 行に分ける。"""
    if len(text) <= per_line or "<br>" in text:
        return text
    cut = [i + 1 for i, c in enumerate(text[:-1]) if c in "。、！？ "]
    cut = [i for i in cut if min(i, len(text) - i) >= len(text) * 0.2]   # 「先生、」だけの行にはしない（2 行の長さをそろえる）
    if not cut:
        return text
    k = min(cut, key=lambda i: abs(i - len(text) / 2))
    return text[:k] + "<br>" + text[k:]


def when(s, LS: list, detail: list) -> float:
    s = str(s)
    if s.startswith("L"):
        if "~" in s:
            return anchor(s, detail)
        m = re.fullmatch(rf"L(\d+)\.(start|end)([+-]{NUM})?", s)
        if not m or int(m.group(1)) >= len(LS):
            raise SystemExit(f"時刻の書き方が読めません: {s}" + (f"（台詞は {len(LS)} 本で、L0 から数えます）" if m else ""))
        return LS[int(m.group(1))][m.group(2)] + float(m.group(3) or 0)
    return float(s)


def layout(P: Project) -> dict:
    """字幕の置き場所: 人のいない側に寄せる。二人以上なら話す人の名前を添え、字を少し小さくする。"""
    corners = set(P.corner.values())
    many = len(P.who) > 1
    if corners == {"right", "left"}:
        sub = (500, 1420)
    elif corners == {"left"}:
        sub = (OUT_W - 1360, OUT_W - 90)
    else:
        sub = (90, 1360)
    L = {"corners": sorted(corners), "sub": sub, "names": many, "subPx": 40 if many else 44, "per": 22 if many else 27,
         "W": OUT_W, "H": OUT_H, "bg": BG}
    L.update(P.data.get("layout") or {})
    return L


def base_css(L: dict) -> str:
    sx0, sx1 = L["sub"]
    return f"""
html,body{{margin:0;background:{L['bg']};}}
#f{{position:relative;width:{OUT_W}px;height:{OUT_H}px;overflow:hidden;background:{L['bg']};
  font-family:"BIZ UDPGothic","Yu Gothic UI","Yu Gothic","Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans CJK JP","Noto Sans JP",sans-serif;
  color:#2b2a33;}}
#sub{{position:absolute;left:{sx0}px;width:{sx1 - sx0}px;bottom:40px;text-align:center;font-size:{L['subPx']}px;font-weight:700;line-height:1.35;
  color:#fff;text-shadow:0 0 6px #2b2a33,0 0 3px #2b2a33,3px 3px 0 #2b2a33,-3px 3px 0 #2b2a33,3px -3px 0 #2b2a33,-3px -3px 0 #2b2a33;}}
#sub .who{{display:inline-block;font-size:30px;padding:2px 14px;border-radius:10px;margin-right:12px;vertical-align:6px;text-shadow:none;color:#fff;}}
"""


def probe(ffmpeg: str, path: Path) -> tuple[float, bool]:
    """動画の長さ（秒）と、音があるか。ffprobe が無くても動くように ffmpeg -i の知らせから読む。"""
    if not path.is_file():
        raise SystemExit(f"content.video の {path} がありません")
    err = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if not m:
        raise SystemExit(f"content.video の {path} の長さが読めません")
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return dur, re.search(r"Stream #\S+.*: Audio:", err) is not None


def video_path(P: Project):
    v = (P.data.get("content") or {}).get("video")
    return (P.dir / v).resolve() if v else None


def check_content(P: Project) -> None:
    """後ろに置く物があるかを、時間のかかる書き出しの前に見る。"""
    c = P.data.get("content") or {}
    for k in ("video", "image", "slides"):
        if c.get(k) and not (P.dir / c[k]).is_file():
            raise SystemExit(f"content.{k} の {(P.dir / c[k]).resolve()} がありません（narration.json のあるフォルダからの場所で書きます）")
    if c.get("slides") and not c.get("keys"):
        raise SystemExit('content.slides には、画面の名前を出す時刻 "keys": [[時刻, "名前"], ...] も要ります')
    for i, k in enumerate(c["keys"] if c.get("slides") else [], 1):
        t = k[0] if isinstance(k, list) and len(k) == 2 else None
        m = re.fullmatch(rf"L(\d+)(?:\.(?:start|end)(?:[+-]{NUM})?|~[^+-]+(?:[+-]{NUM})?)|{NUM}", t) if isinstance(t, str) else None
        if not (is_num(t) or m and int(m[1] or 0) < max(1, len(P.lines))):
            raise SystemExit(f'content.keys の {i} つ目は、["L2.start+0.5", "画面の名前"] のように書いてください（いまは {json.dumps(k, ensure_ascii=False)}）。時刻は、"L2.start"・"L2.end-0.2"・"L2~k o n o"（音の並び）・秒の数のどれかで、台詞は L0 から数えて {len(P.lines)} 本です')


def load_slides(P: Project, path: str):
    f = (P.dir / path).resolve()
    spec = importlib.util.spec_from_file_location(f"narr_slides_{f.stem}", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stale_lines(P: Project, LS: list[dict]):
    """声を作ったときから変わった台詞 → (番号, 変わったキー)。subtitle は重ねるときに読む。MARKS は stale_cast で見る"""
    from .voice import made_of, same_file
    first = P.scene(P.who[0])
    made = load(first / "scene.json")["lines"]
    have = made_of(first / "build" / "voice")
    for i, (V, M, N) in enumerate(zip(LS, made, P.lines)):
        old = {**M, "text": V.get("text"), "who": V.get("who")}
        new = {k: v for k, v in N.items() if k not in MARKS}
        if new.get("file"):
            new["file"] = sound_file(P, i, new["file"])
        ks = [k for k in {**new, **old} if k != "subtitle" and new.get(k) != old.get(k)]
        if new.get("file") and "file" not in ks and not same_file(have.get(Path(V["wav"]).name), new["file"], first / new["file"]):
            ks.append("file の中身")
        if ks:
            yield i, ks


def stale_cast(P: Project, detail: list):
    """人を撮ったときから変わった、演技と撮り方 → (人, 変わった所)。いまの台本から場面を作り直して、撮った場面と比べる"""
    names = {"look": "見る所（point・talk・base）", "acts": "うなずき（nod）", "mood": "気持ち（mood）", "voice": "声（voice）", "style": "口調（style）"}
    for w, new in make_scenes(P, detail).items():
        old = load(P.scene(w) / "scene.json")
        a, b = new["cast"][w], old["cast"][w]
        ks = [v for k, v in names.items() if a.get(k) != b.get(k)]
        ks += ["絵（from・layer）"] * (new["layers"] != old["layers"]) + ["口の決め方（lipsync）"] * (new["lipsync"] != old["lipsync"])
        src, cels = P.src(w) / "art" / "cels", P.scene(w) / "art" / "cels"
        a, b = cel_index(P, w), load(cels / "index.json")
        ks += ["撮る枠（viewTop）"] * (a.get("view") != b.get("view"))
        now, then = ({f.relative_to(d) for f in d.rglob("*") if f.is_file() and f.name != "index.json"} for d in (src, cels))
        if {**a, "view": 0} != {**b, "view": 0} or now != then or not all(filecmp.cmp(src / f, cels / f) for f in now):
            ks.append("元の場面の絵（art/cels）")
        if not video_path(P) and new["tail"] != old["tail"]:      # 後ろの動画が長いときは、tail をのばして撮っている
            ks.append("最後の間（tail）")
        if ks:
            yield w, ks


def compose(P: Project, page, ffmpeg: str) -> Path:
    first = P.scene(P.who[0])
    B = first / "build"
    info = read_lines(B / "lines.json", "--compose を外してやり直してください（文と声の同じ台詞は、声を作り直しません）", ("start", "end", "duration"))
    LS, total = info["lines"], info["duration"]
    if len(LS) != len(P.lines):
        raise SystemExit(f"台詞の数が変わっています（声は {len(LS)} 本、narration.json は {len(P.lines)} 本）。--compose を外して、声と口からやり直してください"
                         "（文と声の同じ台詞は、声を作り直しません）")
    for i, ks in stale_lines(P, LS):                 # 重ねるだけのやり直しでは、声と口と時刻は前のまま
        print(f"  ⚠ 台詞 {i} は、声を作ったあとで {'・'.join(ks)} が変わっています（声・口・時刻は前の「{LS[i].get('text')}」のまま）。--compose を外してやり直してください"
              + ("。字幕だけを変えるなら、text は元のままにして subtitle に書きます" if "text" in ks else ""))
    detail = load(B / "timesheet.json")["detail"]
    try:
        for w, ks in stale_cast(P, detail):
            print(f"  ⚠ {w} の{'・'.join(ks)}が、人を撮ったあとで変わっています（人の動画は前のまま）。--compose を外してやり直してください（文と声の同じ台詞は、声を作り直しません）")
    except SystemExit as e:                          # 前の声にない音の並び（"~o r e" など）を印に書いた、元の場面を動かした、など
        print(f"  ⚠ 人を撮ったときから変わっていないかを、確かめられません（{e}）。{'・'.join(MARKS)} や cast を変えたなら、--compose を外してやり直してください")
    L = layout(P)
    content = P.data.get("content") or {}
    nfr = int(round(total * FPS))
    names = {}
    for k, w in enumerate(P.who):
        c = P.cast[w]
        names[w] = (c.get("name") or load(first / "scene.json")["cast"][w].get("name") or w, c.get("color") or COLORS[k % len(COLORS)])
    subs = [(max(0.0, x["start"] - 0.1), i) for i, x in enumerate(LS)]
    sub_end = LS[-1]["end"] + P.tail if LS else 0.0   # 最後の字幕は、最後の間（tail）がすぎたら消す（後ろの動画が長いとき）

    slides = None
    if "slides" in content:
        slides = load_slides(P, content["slides"])
        sl = sorted((max(0.0, when(t, LS, detail)), s) for t, s in content["keys"])
        css = base_css(L) + slides.css(L)
        if sl[0][0] > 0.5 / FPS:
            print(f"  はじめの画面「{sl[0][1]}」は {sl[0][0]:.2f} 秒から。それまでは地の色だけにします")
    else:
        sl = [(0.0, "")]
        css = base_css(L) + "html,body,#f{background:transparent;}"

    def state(f: int):
        t = f / FPS
        cur = ([(a, s) for a, s in sl if a <= t + 1e-6] or [(0.0, None)])[-1]   # None: はじめの画面より前（地の色だけ）
        k = 0
        an = slides.anim(cur[1]) if slides and cur[1] is not None and hasattr(slides, "anim") else None
        if an:
            seq, loop = an
            n = f - max(0, math.ceil((cur[0] - 1e-6) * FPS))   # 画面が最初に出るコマ（上の a <= t と同じ数え方）から、1 枚目を見せる
            k = seq[n] if n < len(seq) else seq[loop:][(n - len(seq)) % len(seq[loop:])]
        sub = ([i for a, i in subs if a <= t + 1e-6] or [None])[-1]
        if t > sub_end + 1e-6:
            sub = None
        return cur[1], k, sub

    seg_dir = P.build / "compose"
    seg_dir.mkdir(parents=True, exist_ok=True)
    for old in seg_dir.glob("*.png"):
        old.unlink()
    cache, rows = {}, []
    pad, vaudio = "", False
    prev, start = None, 0
    for f in range(nfr + 1):
        st = state(f) if f < nfr else None
        if st != prev:
            if prev is not None:
                rows.append((cache[prev], (f - start) / FPS))
            if st is not None and st not in cache:
                name, k, si = st
                sub = ""
                if si is not None:
                    S = P.lines[si]

                    def tagged(s: str) -> str:   # 二人以上なら、話す人の名前を頭に
                        if not L["names"]:
                            return s
                        nm, c = names[S["who"]]
                        return f'<span class="who" style="background:{c}">{nm}</span>{s}'
                    sub = tagged(wrap_sub(S.get("subtitle") or S["text"], L["per"]))
                body = slides.html(name, k, L) if slides and name is not None else ""
                png = seg_dir / f"seg_{len(cache):03d}.png"
                page.set_content(f'<html><head><meta charset="utf-8"><style>{css}</style></head><body><div id="f">'
                                 f'{body}<div id="sub">{sub}</div></div></body></html>')
                page.wait_for_timeout(40)
                if si is not None and "<br>" not in sub:   # 1 行に入らず、はしで折れた字幕も、句読点か真ん中で分ける
                    page.evaluate("""(two) => { const e = document.getElementById('sub'), px = parseFloat(getComputedStyle(e).lineHeight);
                        if (e.offsetHeight > px * 1.7) { e.innerHTML = two; e.style.textWrap = 'balance'; } }""", tagged(wrap_sub(S.get("subtitle") or S["text"], 0)))
                page.locator("#f").screenshot(path=str(png), omit_background=slides is None)
                cache[st] = png
            prev, start = st, f
    lst = seg_dir / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\nduration {d:.5f}\n" for p, d in rows) + f"file '{rows[-1][0].name}'\n", encoding="utf-8")

    ny = OUT_H - NAR + EDGE_Y
    inputs, fc = [], []
    if slides:
        inputs += ["-f", "concat", "-safe", "0", "-i", str(lst)]
        fc.append(f"[0:v]fps={FPS},format=rgb24[bg]")
        n0 = 1
    else:
        if "video" in content:
            vpath = video_path(P)
            vdur, vaudio = probe(ffmpeg, vpath)
            if vdur > total + 0.05:
                print(f"  ※ 動画（{vdur:.1f} 秒）が台詞（{total:.1f} 秒）より長いので、台詞の長さで切れます。"
                      "narrate を --compose なしでやり直すと、最後の間がのびて動画の終わりまで重なります")
            inputs += ["-i", str(vpath)]
            pad = f",tpad=stop_mode=clone:stop_duration={total:.3f}"   # 動画が短いときは最後のコマで止めておく
        elif "image" in content:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str((P.dir / content["image"]).resolve())]
        else:
            inputs += ["-f", "lavfi", "-i", f"color=c={L['bg']}:s={OUT_W}x{OUT_H}:r={FPS}"]
        inputs += ["-f", "concat", "-safe", "0", "-i", str(lst)]
        fc.append(f"[0:v]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2,"
                  f"fps={FPS}{pad},format=rgba[c0];[1:v]fps={FPS},format=rgba[s];[c0][s]overlay=0:0[bgs];[bgs]format=rgb24[bg]")
        n0 = 2
    last = "bg"
    for k, w in enumerate(P.who):
        inputs += ["-i", str(P.scene(w) / "build" / f"{w}.mov")]
        flip = P.cast[w].get("flip", P.corner[w] == "left")
        x = OUT_W - NAR + EDGE_X if P.corner[w] == "right" else -EDGE_X
        fc.append(f"[{n0 + k}:v]scale={NAR}:{NAR}:flags=lanczos{',hflip' if flip else ''},format=rgba[p{k}];"
                  f"[{last}][p{k}]overlay={x}:{ny}:shortest=0[v{k}]")
        last = f"v{k}"
    fc.append(f"[{last}]format=yuv420p[v]")
    amap = f"{n0}:a"
    if vaudio:   # 動画の音を声と混ぜる（content.volume で動画の音の大きさ。既定 1）
        fc.append(f"[0:a]volume={float(content.get('volume', 1.0))}[va];[{n0}:a][va]amix=inputs=2:duration=first:normalize=0[a]")
        amap = "[a]"
    out = P.build / f"{P.dir.name}.mp4"
    tmp = half(out)                                            # 書き終わってから、前の動画と入れかえる
    cmd = [ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", amap,
           "-t", f"{total:.3f}", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", str(tmp)]
    try:
        subprocess.run(cmd, check=True)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    swap_in(tmp, out)
    print(f"  → {out}（画面 {len(cache)} 枚）")
    return out


def shoot(P: Project, force: bool) -> None:
    """人ごとに、声 → 口 → 背景を抜いた .mov。全員できるまで、前に撮った物は残しておく"""
    from . import lipsync, render, voice
    from .render import ffmpeg_exe
    P.redo = True
    prepare(P)
    write_scenes(P, None)                  # 1 回目: 音の並びの時刻（~）はまだ分からないので外す
    print("[voice]")
    kept = P.build / "voice_before"        # 作り直す前の声の控え（場面のフォルダは入れかわるので、外に置く）
    voice.run(str(P.scene(P.who[0])), force=force, spare=P.build / P.who[0] / "build" / "voice", home=kept)   # 台本を前に戻したときは、前の声を使う
    vpath = video_path(P)
    if vpath:   # 動画が台詞より長いなら、最後の間をのばして、人が動画の終わりまで動き続けるようにする
        vdur = probe(ffmpeg_exe(), vpath)[0]
        dur = load(P.scene(P.who[0]) / "build" / "lines.json")["duration"]
        if vdur > dur + 1e-3:
            P.extra = math.ceil((vdur - dur) * 1000) / 1000
            print(f"[voice] 動画（{vdur:.2f} 秒）に合わせて、最後の間を {P.extra:.2f} 秒のばす")
            write_scenes(P, None)
            voice.run(str(P.scene(P.who[0])), home=kept)   # 声は控えから（作り直さない）。並べ直すだけ
    copy_voice(P)
    for w in P.who[1:]:                    # 台詞の時刻（lines.json）と混ぜた音を作る。声は写した控えを使う（作り直さない）
        print(f"[voice] {w}（{P.who[0]} の声の控えから）")
        voice.run(str(P.scene(w)))
    print("[lipsync] 音の時刻を取る")
    lipsync.run(str(P.scene(P.who[0])))
    detail = load(P.scene(P.who[0]) / "build" / "timesheet.json")["detail"]
    write_scenes(P, detail)                # 2 回目: 音の時刻で見る所・うなずきを決める
    for w in P.who:
        print(f"[lipsync] {w}")
        lipsync.run(str(P.scene(w)))
    for w in P.who:
        print(f"[render] {w}（背景を抜いた .mov）")
        render.run(str(P.scene(w)), scale=P.data.get("scale", 0.5), out=str(P.scene(w) / "build" / f"{w}.mov"))
    take_new(P)


def run(folder: str, only_compose: bool = False, force: bool = False) -> Path:
    from .render import ffmpeg_exe
    P = Project(folder)
    check_content(P)
    put_back(P)
    if only_compose:
        lost = [f for w in P.who for f in (P.scene(w) / "build" / f"{w}.mov",) if not f.is_file()]
        lost += [f for f in (P.scene(P.who[0]) / "build" / n for n in ("lines.json", "timesheet.json")) if not f.is_file()]
        if lost:
            raise SystemExit(f"--compose は、重ねるところだけのやり直しです。人の書き出しがまだないので（{lost[0]}）、先に --compose なしで動かしてください")
    if not only_compose:
        print(f"[narrate] {P.dir.name}: {'・'.join(P.who)}（声は {P.who[0]} の場面で作る）")
        for w in make_scenes(P, None):         # 書きまちがいは、前に撮った物を消して作り直す前に知らせる
            cel_index(P, w)
        had = all((P.scene(w) / "build" / f"{w}.mov").is_file() for w in P.who)
        try:
            shoot(P, force)
        except BaseException:
            if P.redo and had:
                print("  とちゅうで止まりました。前に撮った人の動画は、そのまま残っています（作りかけは build の _new_<人>。次に動かしたときに、作った声だけを使います）")
            raise
    print("[compose]")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch()
        page = br.new_page(viewport={"width": OUT_W, "height": OUT_H})
        out = compose(P, page, ffmpeg_exe())
        br.close()
    return out
