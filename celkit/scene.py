"""場面フォルダ（scene.json と build/）の読み書き。"""
from __future__ import annotations

import json
import re
from pathlib import Path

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
        for n, L in enumerate([] if unset(ls) else ls, 1):
            need(isinstance(L, dict) and text(L.get("id")), f'layers の {n} つ目は、{{"id": "層の名前", "cel": "絵の名前", "depth": 8}} のような形', L)
            need(pos(L.get("depth")), f"層 {L['id']} の depth（カメラからの距離）は、0 より大きい数", L.get("depth"))
            at = L.get("scaleAt")
            need(unset(at) or isinstance(at, list) and len(at) == 2 and all(map(is_num, at)), f"層 {L['id']} の scaleAt（scale の中心）は、元の絵の px の [横, 縦]", at)
        need(unset(an) or isinstance(an, list), 'anim は、[{"layer": "層の名前", "prop": "x", ...}, ...] の並び', an)
        for n, A in enumerate([] if unset(an) else an, 1):
            many = isinstance(A, dict) and A.get("layers")
            need(isinstance(A, dict) and text(A.get("prop")) and (isinstance(many, list) and all(map(text, many)) if many else text(A.get("layer"))),
                 f'anim の {n} つ目は、{{"layer": "層の名前", "prop": "x", ...}} のような形（いくつかの層なら "layers": ["層 1", "層 2"]。layer か layers と、prop が要ります）', A)


def lines_changed(lines: list[dict], made: list[dict]) -> str:
    """声を作ったあとで、台本（scene.json の lines）の何が変わったか（変わっていなければ空）。made は、声を作ったときの台詞（build/lines.json の lines）。
    台詞は番号で組にしているので、台本だけを直すと、声と文がちがう台詞の組になる"""
    say = lambda v: "なし" if v is None else f"「{v if len(str(v)) <= 14 else str(v)[:14] + '…'}」"
    out = [f"台詞の数（{len(made)} → {len(lines)}）"] if len(lines) != len(made) else []
    out += [f"台詞 {n} の{name}（{say(M[k])} → {say(L.get(k))}）" for n, (L, M) in enumerate(zip(lines, made))
            for k, name in (("who", "人"), ("text", "文")) if k in M and L.get(k) != M[k]]
    return "、".join(out[:2]) + ("、ほか" if len(out) > 2 else "")


class Scene:
    def __init__(self, folder: str | Path):
        self.dir = Path(folder).resolve()
        self.data = read_json(self.dir / "scene.json")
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

    def made_lines(self) -> dict | None:
        """声の一覧（build/lines.json）。まだなければ None。声を作ったあとで台本が変わっていれば、知らせて止まる"""
        p, again = self.build / "lines.json", f"python -m celkit voice {self.dir} を動かしてください"
        info = read_kept(p, f"もう一度 {again}") if p.exists() else None
        diff = lines_changed(self.lines, info["lines"]) if info else ""
        if diff:
            raise SystemExit(f"台本（scene.json の lines）が、声を作ったあとで変わっています: {diff}\n  先に {again}（同じ台詞の声は、作り直しません）")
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
