"""見本の場面（examples/hello）を、絵を描くところから mp4 の書き出しまで、1 つのコマンドで通す。"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "hello"


def run(scene: str | None = None, scale: float = 1.0) -> None:
    sc = Path(scene).resolve() if scene else SAMPLE
    if not (sc / "scene.json").exists():
        raise SystemExit(f"見本の場面が見つかりません: {sc}\n"
                         "  git clone したフォルダで python -m pip install -e . をしてから動かしてください（または場面のフォルダを渡す）")
    from . import art, lipsync, render, voice
    from .util import py_cmd, read_json

    t0 = time.time()
    make = sc / "make_art.py"
    if make.exists():
        print("[1/6 絵を描く]", flush=True)
        subprocess.run([sys.executable, str(make)], check=True)
    print("[2/6 絵をセルにする]", flush=True)
    art.run(str(sc))
    print("[3/6 台詞の声を並べる]（台詞のない場面は、無音の音を作るだけ）", flush=True)
    voice.run(str(sc))
    print("[4/6 タイムシートを作る]（コマごとに、どの口・目の絵を出すかの表）", flush=True)
    lipsync.run(str(sc))
    print("[5/6 本編を書き出す]（1 コマずつ撮るので、しばらくかかります）", flush=True)
    outs = [render.run(str(sc), scale=scale)]
    views = read_json(sc / "scene.json").get("views", {})
    if "making" in views:
        print("[6/6 メイキングを書き出す]（本編より長くかかります）", flush=True)
        outs.append(render.run(str(sc), scale=scale, view="making"))
    print(f"\nできました（{time.time() - t0:.0f} 秒）:")
    for o in outs:
        print(f"  {o}（{o.stat().st_size / 1e6:.0f}MB）")
    if not read_json(sc / "scene.json").get("lines"):
        print("  （この場面には台詞がないので、音は無音です）")
    print(f"ブラウザで時刻を動かしながら見るには: {py_cmd()} -m celkit play \"{sc}\"")
