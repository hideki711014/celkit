"""どのコマンドも使う小さな道具: 案内に出す python の呼び方と、設定のファイル（scene.json・art.json など）の読み方。

celkit/__init__.py には置かない。取り込んだフォルダの 1 つ上（中に celkit/ がある所）から動かすと、`import celkit` が
取り込んだフォルダのほうを先に見つけ、__init__.py の中身が見えなくなるため（モジュールは、どこから動かしても見つかる）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def py_cmd() -> str:
    """案内に出す python の呼び方。`python` がこの Python を指していれば python、違えば（仮想環境を activate していない、
    Windows の Store の python しかない、など）この Python のパス（今のフォルダの中なら、そこからの相対パス）。"""
    import os
    import shutil
    import sys

    exe = Path(sys.executable)
    w = shutil.which("python")
    try:
        if w and Path(w).resolve() == exe.resolve():
            return "python"
    except OSError:
        pass
    try:
        rel = exe.resolve().relative_to(Path.cwd().resolve())
        s = str(rel)
    except ValueError:
        s = str(exe)
    return f'"{s}"' if " " in s else s


_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*')   # 文字列の中の //（https:// など）は残す。player/stage.js と同じ決まり


def strip_comments(text: str) -> str:
    """// から行の終わりまでの説明を外す（行の数と、そこまでの字の位置は変わらない）。"""
    return _COMMENT.sub(lambda m: m.group(1) or "", text)


def is_num(v) -> bool:
    """数か（true・false は数にしない）"""
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def swap_in(new: Path, dst: Path) -> None:
    """できあがった物を、前の物と入れかえる（とちゅうで止まっても、前の物は残る）。書いたばかりの物は、ウイルス対策などが少しの間つかんでいることがあるので、待ってやり直す"""
    import os
    import shutil
    import time
    for _ in range(12):
        try:
            return os.replace(new, dst)
        except PermissionError:
            time.sleep(0.25)
    if Path(new).is_file():                            # 開かれたままでも、中身の書きかえは許されていることがある
        try:
            shutil.copyfile(new, dst)
            return Path(new).unlink()
        except PermissionError:
            pass
    raise SystemExit(f"{dst} が、ほかのアプリ（動画の再生など）で開かれているので、入れかえられません。閉じて、もう一度動かしてください（新しい物は {new} にあります）")


def read_json(path) -> dict:
    """人が書く設定のファイルを読む。説明書の例のように、// の説明が付いていてもよい。
    読めないときは、どのファイルの何行目かを出して止まる。"""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise SystemExit(f"{p} がありません")
    except UnicodeDecodeError:
        raise SystemExit(f"{p} の文字が読めません（UTF-8 で保存してください）")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    try:
        return json.loads(strip_comments(text))
    except json.JSONDecodeError as e:
        lines = text.splitlines()
        line = lines[e.lineno - 1].strip() if e.lineno <= len(lines) else ""
        prev = next((x.strip() for x in reversed(lines[: e.lineno - 1]) if strip_comments(x).strip()), "")
        hint = {"Expecting ',' delimiter": "前の項目のうしろの , が抜けているか、\" が閉じていません",
                "Expecting property name enclosed in double quotes": "いちばん後ろの項目に , が余っているか、名前が \" で囲まれていません",
                "Illegal trailing comma before end of object": "いちばん後ろの項目に , が余っています",
                "Illegal trailing comma before end of array": "いちばん後ろの項目に , が余っています",
                "Expecting value": "値がないか、いちばん後ろの項目に , が余っています（説明書の例の ... は、自分の値に書きかえてください）",
                "Extra data": "いちばん外の { } が 2 つに分かれています（全体を 1 つの { } で囲みます）",
                "Expecting ':' delimiter": "名前のうしろの : が抜けています",
                }.get(e.msg, e.msg)
        raise SystemExit(f"{p} の {e.lineno} 行目（{e.colno} 字目）が読めません: {hint}"
                         + (f"\n    前の行: {prev[:100]}" if prev else "") + (f"\n    この行: {line[:100]}" if line else ""))
