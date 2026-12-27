"""celkit を動かすのに要るものが揃っているかを調べて、足りないものと直し方を出す（python -m celkit doctor）。"""
from __future__ import annotations

import importlib
import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path

PLAYER = Path(__file__).resolve().parent / "player"


def run() -> int:
    bad = 0

    def ok(name, msg=""):
        print(f"  OK      {name}" + (f": {msg}" if msg else ""))

    def ng(name, msg, fix):
        nonlocal bad
        bad += 1
        print(f"  要る    {name}: {msg}\n          → {fix}")

    def note(name, msg):
        print(f"  任意    {name}: {msg}")

    def warn(name, msg):
        print(f"  注意    {name}: {msg}")

    from .util import py_cmd
    py = py_cmd()
    # 仮想環境の外（PC 全体の Python）で動いていると、直し方の pip install が PC 全体に入ってしまう
    in_venv = sys.prefix != sys.base_prefix or bool(os.environ.get("CONDA_PREFIX"))
    root = Path(__file__).resolve().parent.parent
    venv_py = next((q for q in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python") if q.exists()), None)
    if in_venv:
        pip = f"{py} -m pip install"
    elif venv_py:
        pip = f"仮想環境の python で動かしてください: {venv_py} -m celkit doctor（そのうえで {venv_py} -m pip install"
    else:
        pip = ("先に celkit のフォルダで仮想環境を作ってください: python -m venv .venv（Python がなければ uv venv --seed --python 3.11 .venv）。"
               "そのあと .venv の python で（例 .venv/Scripts/python -m pip install")
    close = "" if in_venv else "）"

    print("[撮影と書き出しに要るもの]")
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}（{sys.executable}）"
    if v < (3, 10):
        ng("Python", ver, "Python 3.10〜3.13 を使ってください（おすすめは 3.11。uv なら: uv venv --python 3.11）")
    elif v >= (3, 14):
        print(f"  注意    Python: {ver} — 3.14 以上は試していません。うまく入らないときは 3.11 を使ってください")
    else:
        ok("Python", ver)

    missing = []
    for mod, pkg in [("numpy", "numpy"), ("scipy", "scipy"), ("PIL", "pillow"), ("cv2", "opencv-python"),
                     ("soundfile", "soundfile"), ("librosa", "librosa"), ("playwright", "playwright")]:
        try:
            importlib.import_module(mod)
        except Exception as e:
            missing.append(f"{pkg}（{type(e).__name__}: {e}）")
    if missing:
        ng("Python の部品", "、".join(missing), f"celkit のフォルダで: {pip} -e .{close}")
    else:
        ok("Python の部品")
    if not in_venv:
        warn("仮想環境", f"仮想環境の外の Python で動いています（{sys.executable}）。部品を入れると、PC 全体の Python に入ります"
             + (f"。仮想環境があります: {venv_py}" if venv_py else ""))

    exe = shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            exe = None
    if exe:
        ok("ffmpeg", exe)
    else:
        ng("ffmpeg", "見つかりません", f"{pip} imageio-ffmpeg{close}（または ffmpeg を入れる）")

    from .previz import find_blender
    bl = find_blender()
    if bl:
        ok("Blender（celkit previz）", bl)
    else:
        note("Blender（celkit previz）", "見つかりません。3D の人形のプリビズ（Mixamo の人か celkit のマネキン）と、部屋を回り込む背景を作るときだけ要ります（4.2 以上。入れ場所が違えば環境変数 CELKIT_BLENDER）")

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            path = Path(p.chromium.executable_path)
        if path.exists():
            ok("撮影用のブラウザ（Chromium）", str(path))
        else:
            ng("撮影用のブラウザ（Chromium）", "入っていません", f"{py} -m playwright install chromium")
    except Exception as e:
        ng("撮影用のブラウザ（Chromium）", f"調べられませんでした（{e}）", f"{pip} -e .{close} のあと {py} -m playwright install chromium")

    m = re.search(r'"three":\s*"([^"]+)"', (PLAYER / "index.html").read_text(encoding="utf-8"))
    if m:
        import urllib.request
        try:
            req = urllib.request.Request(m.group(1), method="HEAD")
            urllib.request.urlopen(req, timeout=10).close()
            ok("Three.js（ネット）", m.group(1))
        except Exception as e:
            ng("Three.js（ネット）", f"読めません（{e}）", "撮るときと見るときに、Three.js をネットから読みます。ネットにつながっているか確かめてください")

    print("[台詞と口パク（なくても見本は動く）]")
    if importlib.util.find_spec("pyopenjtalk") is None:
        note("日本語の口パク", f'入っていません。使うなら: {pip} -e ".[lipsync]"{close}（Python 3.10・3.11 だけ）。'
             '声の大きさで口を決める "lipsync": {"mode": "level"} なら要りません')
    else:
        try:
            import numpy
            from .lipsync import load_openjtalk
            pyopenjtalk = load_openjtalk()
            d = pyopenjtalk.OPEN_JTALK_DICT_DIR
            d = d.decode("utf-8") if isinstance(d, bytes) else str(d)
            if os.name == "nt" and not d.isascii():
                ng("口パクの辞書", f"パスに日本語があり、開けません: {d}",
                   "仮想環境を英字だけのパスに作り直すか、辞書のフォルダを英字だけのパスに写して環境変数 OPEN_JTALK_DICT_DIR で指す")
            elif not Path(d).exists():
                note("口パクの辞書", f"まだありません。はじめての lipsync で、GitHub から取ってきます（約 23MB）: {d}")
            else:
                ok("口パクの辞書", d)
            if int(numpy.__version__.split(".")[0]) >= 2:
                ng("numpy", f"{numpy.__version__} — pyopenjtalk は numpy 2 で落ちます", f'{pip} -e ".[lipsync]"{close}（numpy<2 が入る）')
        except Exception as e:
            if getattr(e, "name", "") == "pkg_resources":
                ng("日本語の口パク", "pyopenjtalk を読めません。setuptools がないか、新しすぎます（82 より前の版が要ります）",
                   f'{pip} "setuptools<82"{close}')
            else:
                ng("日本語の口パク", f"pyopenjtalk を読めません（{e}）", f'{pip} -e ".[lipsync]"{close}（Python 3.10・3.11）')
        spec = importlib.util.find_spec("pydomino")
        dd = Path(list(spec.submodule_search_locations)[0]) if spec and spec.submodule_search_locations else None
        if dd and ((dd / "domino.exe").exists() or (dd / "domino").exists()):
            ok("音の時刻取り（pydomino）", str(dd))
        else:
            ng("音の時刻取り（pydomino）", "domino が見つかりません", f'{pip} -e ".[lipsync]"{close}')
    note("声の生成（Gemini）", "鍵あり" if os.environ.get("GEMINI_API_KEY") else
         "鍵（GEMINI_API_KEY）なし。VOICEVOX か、用意した音（台詞の \"file\"）でも声を作れます")
    def has(mod):
        try:
            return importlib.util.find_spec(mod) is not None
        except ModuleNotFoundError:
            return False
    lost = [n for n, m in (("aiohttp", "aiohttp"), ("google-genai", "google.genai")) if not has(m)]
    if lost:
        note("その場で話すキャラ（celkit live）", f'{"・".join(lost)} が入っていません。使うなら: {pip} -e ".[live]"{close}')
    else:
        ok("その場で話すキャラ（celkit live）", "部品あり。Gemini につなぐには鍵（GEMINI_API_KEY）が要ります（--fake なら要りません）")
    note("絵を描かせる道具（Nano Banana 3）", ("声と同じ鍵で、--nb3 が使えます（お金がかかります）" if os.environ.get("GEMINI_API_KEY") else
         "鍵（GEMINI_API_KEY）はありませんが、描けます。Google Flow の画面なら、鍵は要りません（draw --dry --nb3 と bgguide が、渡す絵と文を作ります）")
         + "。\n    原画・中割り・カメラの動く背景は、これで描かせるのをすすめます。中割りは、コードで描いたり、ほかの画像 AI で代わりにしたりしないでください")

    print()
    if bad:
        print(f"足りないものが {bad} つあります。上の → のとおりに直してください。")
    else:
        print(f"撮影に要るものは揃っています。見本は: {py} -m celkit demo")
    return 1 if bad else 0
