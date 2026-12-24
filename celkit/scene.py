"""場面フォルダ（scene.json と build/）の読み書き。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .util import read_json

TAG = re.compile(r"<[^>]*>")


class Scene:
    def __init__(self, folder: str | Path):
        self.dir = Path(folder).resolve()
        self.data = read_json(self.dir / "scene.json")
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
