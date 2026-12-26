"""場面フォルダ（scene.json と build/）の読み書き。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .util import is_num, read_json

TAG = re.compile(r"<[^>]*>")


def unset(v) -> bool:
    """書いていないのと同じ値（null と false）"""
    return v is None or v is False


def check(D: dict, view: str = "") -> None:
    """scene.json の、画面の大きさ・長さ・カメラ・奥行き・anim の書きまちがいを、動かす前に知らせる。
    カメラと層と anim は、player/stage.js も同じ決まりで見る（play と live は、ここを通らない）。"""
    say = lambda v: json.dumps(v, ensure_ascii=False)
    pos = lambda v: is_num(v) and v > 0

    def need(ok, m, v):
        if not ok:
            raise SystemExit(f"{m}で書いてください（いまは {say(v)}）")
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
        for L in V.get("layers") or []:
            need(pos(L.get("depth")), f"層 {L.get('id')} の depth（カメラからの距離）は、0 より大きい数", L.get("depth"))
        an = V.get("anim")
        need(unset(an) or isinstance(an, list) and all(isinstance(A, dict) and A.get("prop") and (A.get("layer") or A.get("layers")) for A in an),
             'anim は、[{"layer": "層の名前", "prop": "x", ...}, ...] の並び（layer と prop は、どれにも要ります）', an)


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
        return self.data.get("lines", [])

    @property
    def cast(self) -> dict:
        return self.data.get("cast", {})

    def read_build(self, name: str):
        p = self.build / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def write_build(self, name: str, obj) -> Path:
        p = self.build / name
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        return p


TIME = re.compile(r"^(?:L(\d+)(?:\.(start|end))?|(end)|([A-Za-z_]\w*))?\s*(?:([+-])\s*([\d.]+))?$")


def make_time(lines: list[dict], duration: float, names: dict | None = None):
    """時刻の書き方を秒にする関数を返す（player/stage.js の makeTime と同じ書き方）。
    3.5 / "L4.start" / "L4"（= L4.start） / "L4.end+0.3" / "end-2" / scene.json の times の名前（"stop+0.5"）。"""
    names = names or {}
    by_i = {L.get("i", n): L for n, L in enumerate(lines)}

    def T(e) -> float:
        if isinstance(e, (int, float)):
            return float(e)
        m = TIME.match(str(e).strip())
        if not m:
            return float(e)
        t = 0.0
        if m[1] is not None:
            L = by_i[int(m[1])]
            t = L["end"] if m[2] == "end" else L["start"]
        elif m[3]:
            t = duration
        elif m[4]:
            if m[4] not in names:
                raise SystemExit(f"時刻の名前がありません: {m[4]}")
            t = T(names[m[4]])
        if m[5]:
            t += (-1 if m[5] == "-" else 1) * float(m[6])
        return t

    return T


def spoken_text(line: dict) -> str:
    """読み（yomi）があればそれ、なければ本文。<sigh> などの声の合図は除く。"""
    return TAG.sub(" ", line.get("yomi") or line["text"]).strip()
