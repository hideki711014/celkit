"""場面フォルダ（scene.json と build/）の読み書き。"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .checks import same_name
from .util import is_num, read_json, read_kept, write_json

TAG = re.compile(r"<[^>]*>")


def unset(v) -> bool:
    """書いていないのと同じ値（null と false）"""
    return v is None or v is False


def check(D: dict, view: str = "", shown: bool = False) -> None:
    """scene.json の、画面の大きさ・長さ・層・カメラ・奥行き・anim の書きまちがいを、動かす前に知らせる。shown: 絵を出すとき（層が要る）。
    層とカメラと anim は、player/stage.js も同じ決まりで見る（play と live は、ここを通らない）。"""
    say = lambda v: json.dumps(v, ensure_ascii=False)
    pos = lambda v: is_num(v) and v > 0
    text = lambda v: isinstance(v, str) and v != ""

    def need(ok, m, v):
        if not ok:
            raise SystemExit(f"{m}で書いてください（いまは {say(v)}）")
    need(isinstance(D, dict), "scene.json は、全体を { } の形", D)
    for k in ("views", "times", "cast"):
        need(unset(D.get(k)) or isinstance(D[k], dict), f"{k} は、名前を付けた {{ }} の形", D.get(k))
    for n, V in (D.get("views") or {}).items():
        need(unset(V) or isinstance(V, dict), f"views の {n} は、{{ }} の形", V)
    need(unset(D.get("lines")) or isinstance(D["lines"], list) and all(isinstance(L, dict) for L in D["lines"]), 'lines は、[{"who": "人の名前", "text": "台詞"}, ...] の並び', D.get("lines"))
    size, fps, tail = D.get("size", [1920, 1080]), D.get("fps", 24), D.get("tail", 2.0)
    need(isinstance(size, list) and len(size) == 2 and all(type(v) is int and v > 0 for v in size), "size（画面の大きさ）は、[1920, 1080] のような 0 より大きい整数 2 つ", size)
    need(pos(fps) and fps == int(fps), "fps（1 秒のコマ数）は、24 のような 1 以上の整数", fps)
    need(pos(tail) or bool(D.get("lines")) and tail == 0, "tail（台詞のあとの間。台詞がなければ場面の長さ、秒）は、0 より大きい数", tail)
    need(unset(D.get("focusDepth")) or pos(D["focusDepth"]), "focusDepth は、0 より大きい数", D.get("focusDepth"))
    for V in (D, (D.get("views") or {}).get(view) or {}):
        cam = V.get("camera")
        need(unset(cam) or isinstance(cam, list) and all(isinstance(c, dict) for c in cam), 'camera は、[{"t": 0, "zoom": 1}, ...] の並び', cam)
        for n, c in enumerate([] if unset(cam) else cam, 1):
            need(c.get("t") is not None, f"camera の {n} つ目: t は、時刻", None)
            for p in ("x", "y", "zoom", "orbit", "tilt", "roll"):
                v = c.get(p)
                need(v is None or (pos(v) if p == "zoom" else is_num(v)), f"camera の {n} つ目: {p} は、" + ("0 より大きい数（1 で画面ちょうど）" if p == "zoom" else "数"), v)
        ls, an = V.get("layers"), V.get("anim")
        blank = unset(ls) and not (shown and V is D and unset(((D.get("views") or {}).get(view) or {}).get("layers")))      # 書いていなくてもよい
        need(blank or isinstance(ls, list), 'layers は、[{"id": "層の名前", "cel": "絵の名前", "depth": 8}, ...] の並び', ls)
        twin = same_name([] if unset(ls) else ls, "id")
        need(not twin, "layers の id は、層ごとに別の名前（同じ id が 2 つあると、anim などが片方にしか効きません）", {"id": twin})
        for n, L in enumerate([] if unset(ls) else ls, 1):
            need(isinstance(L, dict) and text(L.get("id")), f'layers の {n} つ目は、{{"id": "層の名前", "cel": "絵の名前", "depth": 8}} のような形', L)
            need(pos(L.get("depth")), f"層 {L['id']} の depth（カメラからの距離）は、0 より大きい数", L.get("depth"))
            at = L.get("scaleAt")
            need(unset(at) or isinstance(at, list) and len(at) == 2 and all(map(is_num, at)), f"層 {L['id']} の scaleAt（scale の中心）は、元の絵の px の [横, 縦]", at)
            cast, of = L.get("casters") if L.get("type") == "lights" else None, f"層 {L['id']} の casters"
            form = f'{of} は、[{{"layer": "人物の層", "foot": [横, 縦]}}] の形'
            need(unset(cast) or isinstance(cast, list), form, cast)
            for C in cast or []:      # 影を落とす人物の足もと。割合（0〜1）で書くと、影が左上のすみに出る
                need(isinstance(C, dict) and text(C.get("layer")), form, C)
                need(unset(C.get("feet")) or isinstance(C["feet"], dict), f'{of} の feet は、ポーズの名前ごとの {{"walk1": [横, 縦]}} の形（ポーズで替えないなら、foot だけでよい）', C.get("feet"))
                need(not unset(C.get("foot")), f"{of} は、足もとの場所 foot（元の絵の px の [横, 縦]）を付けた形"
                     + ("（feet は、ポーズごとに替える所だけ。feet にないポーズは、foot の場所を使います）" if C.get("feet") else ""), C.get("foot"))
                glow = C.get("lights")
                need(unset(glow) or isinstance(glow, dict) and all(unset(o) or isinstance(o, dict) and all(is_num(o.get(k, 0)) for k in ("size", "strength")) for o in glow.values()),
                     f'{of} の lights は、灯りの名前ごとの {{"lampL": {{"size": 0.3, "strength": 1}}}} の形', glow)
                for k in ("mirror", "contact", "softMax"):
                    need(unset(C.get(k)) or is_num(C[k]), f"{of} の {k} は、数", C.get(k))
                for k, v in [("foot", C.get("foot")), *((f"feet の {n}", p) for n, p in (C.get("feet") or {}).items())]:
                    need(isinstance(v, list) and len(v) == 2 and all(map(is_num, v)) and not (all(abs(x) <= 2 for x in v) and any(x % 1 for x in v)),
                         f"{of} の {k}（足もとの場所）は、画面の割合（0〜1）でなく、元の絵の px の [横, 縦]", v)
        need(unset(an) or isinstance(an, list), 'anim は、[{"layer": "層の名前", "prop": "x", ...}, ...] の並び', an)
        for n, A in enumerate([] if unset(an) else an, 1):
            many = isinstance(A, dict) and A.get("layers")
            need(isinstance(A, dict) and text(A.get("prop")) and (isinstance(many, list) and all(map(text, many)) if many else text(A.get("layer"))),
                 f'anim の {n} つ目は、{{"layer": "層の名前", "prop": "x", ...}} のような形（いくつかの層なら "layers": ["層 1", "層 2"]。layer か layers と、prop が要ります）', A)


def read_lines(p: Path, again: str, need: tuple = ("i", "who", "text", "wav", "start", "end", "duration"), part: bool = False) -> dict:
    """声の一覧（build/lines.json）か、口の動き（build/timesheet.json）を読む。台詞の並びの形や番号がちがえば、again（作り直し方）を知らせて止まる。
    need: 要る所だけを見る（口の動きを場面のスクリプトで書いた作品では、lines のない・声の場所のない一覧もある）。 part: 台詞の一部だけの一覧でもよい"""
    info = read_kept(p, again)
    if info.get("lines") is None and "duration" not in need:
        info["lines"] = []
    rows, fits = info.get("lines"), {"i": lambda v: type(v) is int and v >= 0, "start": is_num, "end": is_num}
    if not (isinstance(rows, list) and ("duration" not in need or is_num(info.get("duration")))
            and all(isinstance(r, dict) and all(fits.get(k, lambda v: isinstance(v, str))(r.get(k)) for k in need if k != "duration") for r in rows)):
        raise SystemExit(f"{p} が読めません（台詞の並び lines の形がちがいます）。{again}")
    odd = None if part else next((n for n, r in enumerate(rows) if r.get("i", n) != n), None)      # 番号で台本の台詞と組にするので、並びの順のとおりのはず
    if odd is not None:
        raise SystemExit(f"{p} の台詞の番号が、並びの順とちがいます（{odd} 番目の i が {json.dumps(rows[odd]['i'], ensure_ascii=False)}）。{again}")
    return info


def subtitle_of(line: dict) -> str | None:
    """台詞の字幕（本文をそのまま出すときは None）。心の声は（ ）でくくる"""
    if "subtitle" in line:
        return line["subtitle"]
    return "（" + line["text"].rstrip("。") + "）" if line.get("inner") else None


MOUTH_CAST = ("eyes", "blink", "tracks", "face", "mood", "acts", "look", "body", "acting")
MOUTH_LINE = ("yomi", "inner", "lipsync", "mood", "act", "look")


def mouth_from(data: dict) -> dict[str, str]:
    """口と目の動き（build/timesheet.json）が、scene.json のどこから決まるか（書いてある所 → 中身の印）。声から決まる分は入れない"""
    mark = lambda v: hashlib.sha1(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    some = lambda d, ks: {k: d[k] for k in ks if k in d}
    out = {"fps": data.get("fps", 24), **{k: data.get(k) or {} for k in ("lipsync", "times", "moods")}}
    out |= {f"cast の {w}": some(C, MOUTH_CAST) for w, C in (data.get("cast") or {}).items() if isinstance(C, dict)}
    out |= {f"台詞 {i}": some(L, MOUTH_LINE) for i, L in enumerate(data.get("lines") or [])}
    return {k: mark(v) for k, v in out.items()}


def few(out: list[str]) -> str:
    return "、".join(out[:2]) + ("、ほか" if len(out) > 2 else "")


def lines_changed(lines: list[dict], made: list[dict]) -> str:
    """声を作ったあとで、台本（scene.json の lines）の人と文が変わったか（変わっていなければ空）。made は、声を作ったときの台詞（build/lines.json の lines）。
    台詞は番号で組にしているので、台本だけを直すと、声と文がちがう台詞の組になる"""
    say = lambda v: "なし" if v is None else f"「{v if len(str(v)) <= 14 else str(v)[:14] + '…'}」"
    out = [f"台詞の数（{len(made)} → {len(lines)}）"] if len(lines) != len(made) else []
    out += [f"台詞 {n} の{name}（{say(M[k])} → {say(L.get(k))}）" for n, (L, M) in enumerate(zip(lines, made))
            for k, name in (("who", "人"), ("text", "文")) if k in M and L.get(k) != M[k]]
    return few(out)


class Scene:
    def __init__(self, folder: str | Path, data: dict | None = None):
        """data: もう読んで確かめてある scene.json の中身"""
        self.dir = Path(folder).resolve()
        self.data = read_json(self.dir / "scene.json") if data is None else data
        if data is None:
            check(self.data)
        self.build = self.dir / "build"
        self.build.mkdir(exist_ok=True)

    @property
    def fps(self) -> int:
        return int(self.data.get("fps", 24))

    @property
    def lines(self) -> list[dict]:
        return self.data.get("lines") or []

    @property
    def cast(self) -> dict:
        return self.data.get("cast") or {}

    def lines_moved(self, info: dict) -> str:
        """声を作ったあとで、台詞の人と文のほか（時刻・音の大きさ・字幕・声の元・終わりの間）の何が変わったか（変わっていなければ空）。info は build/lines.json"""
        from .voice import made_by
        out, t = [], 0.0
        for n, (L, M) in enumerate(zip(self.lines, info["lines"])):
            a = float(L["at"]) if is_num(L.get("at")) else t + float(L["gap"] if is_num(L.get("gap")) else 0.5)
            if abs(a - M["start"]) > 0.002:            # 一覧の時刻は 1/1000 秒まで
                out.append(f"台詞 {n} の始まり（{M['start']:g} → {a:g} 秒）")
            if is_num(L.get("gain", 1)) and float(L.get("gain", 1)) != M.get("gain", 1):
                out.append(f"台詞 {n} の音の大きさ（gain）")
            if bool(L.get("inner")) != bool(M.get("inner")) or subtitle_of(L) != M.get("subtitle"):
                out.append(f"台詞 {n} の字幕")
            if M.get("from"):
                try:
                    now = made_by(self, L)[-1]
                except (SystemExit, OSError, KeyError):  # 元の音を片づけた、など（声はもうできているので、撮れる）
                    now = M["from"]
                if now != M["from"]:
                    out.append(f"台詞 {n} の声の元（音のファイル・声・口調）")
            t = M["end"]
        tail = self.data.get("tail")                   # 書いていなければ見ない（場面の長さを、一覧のほうで決めた作品がある）
        end = max([M["end"] for M in info["lines"]], default=0.0)
        return few(out + (["終わりの間（tail）"] if is_num(tail) and is_num(info.get("duration")) and abs(end + tail - info["duration"]) > 0.002 else []))

    def made_lines(self) -> dict | None:
        """声の一覧（build/lines.json）。まだなければ None。声を作ったあとで台本の人や文が変わっていれば、知らせて止まる。時刻や字幕だけなら、知らせて続ける"""
        p, again = self.build / "lines.json", f"python -m celkit voice {self.dir} を動かしてください"
        if not p.exists():
            return None
        info, same = read_lines(p, f"もう一度 {again}"), "（同じ台詞の声は、作り直しません）"
        diff = lines_changed(self.lines, info["lines"])
        if diff:
            raise SystemExit(f"台本（scene.json の lines）が、声を作ったあとで変わっています: {diff}\n  先に {again}{same}")
        diff = self.lines_moved(info)
        if diff:
            print(f"  ⚠ 台本が、声を作ったあとで変わっています: {diff}\n    いまは、声を作ったときの台本で進めます。直した台本にするなら、先に {again}{same}")
        return info

    def write_build(self, name: str, obj) -> Path:
        p = self.build / name
        write_json(p, obj)
        return p


NUM = r"(?:\d+(?:\.\d*)?|\.\d+)"
TIME = re.compile(rf"(?:L(\d+)(?:\.(start|end))?|(end)|([A-Za-z_]\w*))?\s*(?:([+-])\s*({NUM}))?", re.ASCII)


def make_time(lines: list[dict], duration: float, names: dict | None = None):
    """時刻の書き方を秒にする関数を返す（player/stage.js の makeTime と同じ書き方）。
    3.5 / "L4.start" / "L4"（= L4.start） / "L4.end+0.3" / "end-2" / scene.json の times の名前（"stop+0.5"）。"""
    names = names or {}
    by_i = {L.get("i", n): L for n, L in enumerate(lines)}

    def read(e, seen: tuple) -> float:
        s = e.strip() if isinstance(e, str) else None
        if is_num(e) or s is not None and re.fullmatch(NUM, s):
            return float(e)
        m = TIME.fullmatch(s) if s is not None else None
        if not m:
            raise SystemExit(f'時刻が読めません: {json.dumps(e, ensure_ascii=False)}（書き方は、3.5・"L0.start"・"L0.end+0.3"・"end-2" か、times の名前です）')
        t = 0.0
        if m[1] is not None:
            L = by_i.get(int(m[1]))
            if L is None:
                raise SystemExit(f"時刻 {s} の台詞がありません（台詞は {len(lines)} 本で、L0 から数えます）")
            t = L["end"] if m[2] == "end" else L["start"]
        elif m[3]:
            t = duration
        elif m[4]:
            if m[4] not in names:
                raise SystemExit(f"時刻の名前がありません: {m[4]}")
            if m[4] in seen:
                raise SystemExit(f"times の {m[4]} が、自分の時刻をもとにしています")
            t = read(names[m[4]], (*seen, m[4]))
        if m[5]:
            t += (-1 if m[5] == "-" else 1) * float(m[6])
        return t

    return lambda e: read(e, ())


def spoken_text(line: dict) -> str:
    """読み（yomi）があればそれ、なければ本文。<sigh> などの声の合図は除く。"""
    return TAG.sub(" ", line.get("yomi") or line["text"]).strip()
