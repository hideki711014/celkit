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


# ---------- 前に作った物を、なくさないための決まり ----------
# 1. 書くときは、別の名前（half）に書き終えてから入れかえる（swap_in）。とちゅうで止まっても、前の物はそのまま残る
# 2. 前の物は、新しい物ができるまで消さない
# 3. 描かせた絵や声のように、同じ物をもう一度作れない物は、入れかえる前に控えへ写す（Before）

def half(p: Path) -> Path:
    """書いているとちゅうの物の名前。書き終わったら swap_in で p と入れかえる（同じ場面を 2 つ同時に動かしても、ぶつからない）"""
    import os
    p = Path(p)
    return p.with_name(f"_{os.getpid()}_{p.name}")


def swap_in(new: Path, dst: Path) -> None:
    """できあがった物を、前の物と入れかえる。書いたばかりの物は、ウイルス対策などが少しの間つかんでいることがあるので、待ってやり直す。
    入れかえられなければ、前の物に手をつけずに止まる（中身を写して書きかえると、とちゅうで止まったときに前の物がこわれる）"""
    import os
    import time
    for _ in range(12):
        try:
            return os.replace(new, dst)
        except PermissionError:
            time.sleep(0.25)
    raise SystemExit(f"{dst} が、ほかのアプリ（動画の再生など）で開かれているので、入れかえられません。閉じて、もう一度動かしてください"
                     f"（前の物はそのまま、新しい物は {new} にあります）")


def write_json(p: Path, obj, indent: int | None = 1) -> None:
    """設定や控えを、書き終えてから入れかえる"""
    t = half(p)
    t.write_text(json.dumps(obj, ensure_ascii=False, indent=indent), encoding="utf-8")
    swap_in(t, p)


def save_image(im, p: Path, **k) -> None:
    """絵を、書き終えてから入れかえる"""
    t = half(p)
    im.save(t, **k)
    swap_in(t, p)


def drop(p: Path) -> None:
    """もういらない物を消す。だれかが少しの間つかんでいたら、待ってやり直す。消せなくても、次に動かしたときに片づけるので止まらない"""
    import shutil
    import time
    for _ in range(12):
        try:
            return shutil.rmtree(p) if Path(p).is_dir() else Path(p).unlink(missing_ok=True)
        except OSError:
            time.sleep(0.25)


class Before:
    """描き直す（作り直す）前の物の控え。home/<日時>/ に、root の中と同じ並びで写しておく。
    絵は art/src/before/、声は build/voice_before/。what は、知らせに書く物の名前"""

    def __init__(self, root: Path, home: Path | None = None, what: str = "作り直す前の絵"):
        import threading
        self.root, self.home, self.what, self.dir, self.names = Path(root), Path(home or Path(root) / "src" / "before"), what, None, []
        self.lock = threading.Lock()                   # 絵は、何枚か並べて描かせる

    def keep(self, p: Path) -> None:
        """いまの p を、控えに写す（この回で、もう写していれば何もしない）"""
        import shutil
        import time
        p, rel = Path(p), self._rel(p)
        with self.lock:
            if rel in self.names or not p.is_file():
                return
            stamp, n = time.strftime("%Y%m%d_%H%M%S"), 1
            while self.dir is None:                    # 同じ秒に 2 回動かしても、前の控えに重ねない
                d = self.home / (stamp if n == 1 else f"{stamp}_{n}")
                try:
                    d.mkdir(parents=True)
                    self.dir = d
                    print(f"  {self.what}は、{d} に写しておきます（戻すときは、{self.root} の同じ所へ写し返す。いらなくなったら消してよい）", flush=True)
                except FileExistsError:
                    n += 1
            to = self.dir / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, half(to))
            swap_in(half(to), to)
            self.names.append(rel)

    def put(self, new: Path, dst: Path) -> None:
        """new を dst に置く。中身のちがう前の物があれば、先に控えへ写す"""
        import filecmp
        if Path(dst).is_file() and not filecmp.cmp(new, dst, shallow=False):
            self.keep(dst)
        swap_in(new, dst)

    def image(self, im, dst: Path, note: str | None = None) -> None:
        """描かせた絵 im を dst に置く。note: 頼んだ文（横の .prompt.txt）"""
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        im.save(half(dst))
        self.put(half(dst), dst)
        if note is not None:
            t = Path(dst).with_suffix(".prompt.txt")
            half(t).write_text(note, encoding="utf-8")
            self.put(half(t), t)

    def away(self, p: Path) -> None:
        """p を控えへ移す（もう使わない物。写してから、元の所をなくす）"""
        if Path(p).is_file():
            self.keep(p)
            t = half(self.dir / self._rel(p))
            swap_in(p, t)
            t.unlink()

    def _rel(self, p: Path) -> Path:
        """控えの中での場所（root の外の物は、名前だけ）"""
        try:
            return Path(p).resolve().relative_to(self.root.resolve())
        except ValueError:
            return Path(Path(p).name)


def still_good(made: Path, srcs) -> bool:
    """srcs から作っておいた物が、いまも使えるか。前の絵に戻したとき（元の日時のほうが古い）にも気づくように、新しいかではなく、作ったときと同じかを見る"""
    return Path(made).exists() and abs(Path(made).stat().st_mtime_ns - _when(srcs)) < 1000


def mark_made(made: Path, srcs) -> None:
    """made を srcs から作った、という印を付ける（日時を、元の物の日時の平均にする）"""
    import os
    os.utime(made, ns=(_when(srcs),) * 2)


def _when(srcs) -> int:
    ns = [Path(s).stat().st_mtime_ns for s in srcs]
    return sum(ns) // len(ns)


def made_from(made: Path, srcs) -> bool:
    """srcs から作って、人も開く所に置く絵（緑を抜いた PNG など）が、いまの srcs から作ったものか。絵の中に残した印で見る。
    印のない絵（人が直した絵や、前の版で作った絵）は、srcs より新しければ、そのまま使う"""
    from PIL import Image
    if not Path(made).exists():
        return False
    with Image.open(made) as im:
        tag = im.info.get("celkit-from")
    return tag == _print_of(srcs) if tag else Path(made).stat().st_mtime >= max(Path(s).stat().st_mtime for s in srcs)


def save_made(im, made: Path, srcs, before: Before) -> None:
    """srcs から作った絵 im を、印を付けて made に置く（前の絵は控えへ）"""
    from PIL.PngImagePlugin import PngInfo
    tag = PngInfo()
    tag.add_text("celkit-from", _print_of(srcs))
    im.save(half(made), pnginfo=tag)
    before.put(half(made), made)


def _print_of(srcs) -> str:
    import hashlib
    h = hashlib.sha1()
    for s in srcs:
        h.update(Path(s).read_bytes())
    return h.hexdigest()[:16]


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
