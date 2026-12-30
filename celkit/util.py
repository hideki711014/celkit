"""どのコマンドも使う小さな道具: 案内に出す python の呼び方と、設定のファイル（scene.json・art.json など）の読み方。

celkit/__init__.py には置かない。取り込んだフォルダの 1 つ上（中に celkit/ がある所）から動かすと、`import celkit` が
取り込んだフォルダのほうを先に見つけ、__init__.py の中身が見えなくなるため（モジュールは、どこから動かしても見つかる）。
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path


def py_cmd() -> str:
    """案内に出す python の呼び方。`python` がこの Python を指していれば python、違えば（仮想環境を activate していない、
    Windows の Store の python しかない、など）この Python のパス（今のフォルダの中なら、そこからの相対パス）。"""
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


# 動きのつなぎ方（player/stage.js の EASE と同じ式）
EASE = {
    "linear": lambda x: x,
    "in": lambda x: x ** 3,
    "out": lambda x: 1 - (1 - x) ** 3,
    "inOut": lambda x: 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2,
    "step": lambda x: 0.0,
}


def is_num(v) -> bool:
    """数か（true・false と、NaN・無限は数にしない）"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < float("inf")


def need_secs(name: str, *ts) -> None:
    """--from・--to・--at（name）の秒。0 以上の数でなければ、知らせて止まる"""
    for t in ts:
        if t is not None and not (is_num(t) and t >= 0):
            raise SystemExit(f"{name} は、0 以上の秒数で書いてください（いまは {t:g}）")


def picked(names) -> str:
    """--only で選んだ名前 → 動画の名前の後ろに付ける字。c1 だけなら _c1、2 つ以上は _c1+c2（_ でつなぐと、A と B を選んだときと、
    A_B という名前のときが同じ名前になり、先の動画が消える）。名前に入っている + と % は、つなぐ + と分かるように書きかえる"""
    return "_" + "+".join(str(n).replace("%", "%25").replace("+", "%2B") for n in dict.fromkeys(names))


def out_size(W, H, scale: float = 1.0) -> tuple[int, int]:
    """画面の大きさ × 倍率 → 書き出す幅と高さ（mp4 は偶数だけなので、近い偶数に）"""
    return tuple(int(v) if scale == 1.0 else max(2, int(round(v * scale / 2) * 2)) for v in (W, H))


def in_order(kit: Path) -> str:
    """画像 AI に渡すフォルダの中身（image1… と prompt.txt）を、本当のファイル名で、渡す順に並べた文"""
    names = sorted((p.name for p in kit.glob("image*")), key=lambda n: (int(re.match(r"image(\d*)", n)[1] or 0), n))
    return " → ".join(names) + (" の順に、" if len(names) > 1 else "、" if names else "") + "prompt.txt"


# ---------- 前に作った物を、なくさないための決まり ----------
# 1. 書くときは、別の名前（half）に書き終えてから入れかえる（swap_in）。とちゅうで止まっても、前の物はそのまま残る
# 2. 前の物は、新しい物ができるまで消さない
# 3. 描かせた絵や声のように、同じ物をもう一度作れない物は、入れかえる前に控えへ写す（Before）
# 4. 何から作ったかは、作った物の中に書く（save_made、声は voice.py）。別のファイルに書くと、とちゅうで止まったときに食いちがう
# 5. 同じ物かは、中身で見る（print_of）。名前・大きさ・時刻が同じでも、中身のちがうことがある
# 6. 別のファイルにしか書けない印は、作り始める前に消し（unmark）、作り終えてから書く
# 7. 前に作った物を使い回すのは、要るファイルが全部そろっているときだけ（lacking）。フォルダや 1 枚目があるだけでは、とちゅうが欠けていても分からない。
#    つなぐ直前にも確かめる（must_have）。足りないまま、できあがりにしない
# 8. 道具が書いた一覧がこわれていたら、作り直せる物は、まだ作っていないのと同じに扱い、作り直せない物は、どのファイルかを知らせて止まる（read_kept）

def half(p: Path) -> Path:
    """書いているとちゅうの物の名前。書き終わったら swap_in で p と入れかえる（同じ場面を 2 つ同時に動かしても、ぶつからない）"""
    p = Path(p)
    return p.with_name(f"_{os.getpid()}_{p.name}")


def swap_in(new: Path, dst: Path) -> None:
    """できあがった物を、前の物と入れかえる。書いたばかりの物は、ウイルス対策などが少しの間つかんでいることがあるので、待ってやり直す。
    入れかえられなければ、前の物に手をつけずに止まる（中身を写して書きかえると、とちゅうで止まったときに前の物がこわれる）"""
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


def broken(p: Path, kind: type = dict) -> bool:
    """道具が書いた控え・一覧（JSON）が、あるのに読めないか。まだ何も入っていない（{}）のは、こわれていない"""
    try:
        return not isinstance(json.loads(Path(p).read_text(encoding="utf-8")), kind)
    except FileNotFoundError:
        return False
    except ValueError:
        return True


def read_kept(p: Path, again: str | None = None, kind: type = dict, need: tuple = ()):
    """道具が書いた控え・一覧（JSON）を読む。again を書かなければ、ない・こわれているときは空（まだ作っていないのと同じに扱う）。
    again（作り直し方）を書けば、それを知らせて止まる。need: なければ、こわれているとみる名前（{} だけの控えなど）"""
    p = Path(p)
    try:
        v = json.loads(p.read_text(encoding="utf-8"))
        lost = [k for k in need if v.get(k) is None] if isinstance(v, dict) else []
        why = "読めません（中身の形がちがいます）" if not isinstance(v, kind) else f"読めません（{'・'.join(lost)} が書いてありません）" if lost else None
    except FileNotFoundError:
        why = "ありません"
    except ValueError:                                 # 書きかけ・空・文字がちがう
        why = "読めません（書きかけか、こわれています）"
    if why is None:
        return v
    if again:
        raise SystemExit(f"{p} が{why}。{again}")
    return kind()


def _whole(p: Path) -> bool:
    """道具が書いたファイルが、終わりまで書けているか（空や、とちゅうで切れた PNG は False）"""
    try:
        with open(p, "rb") as f:
            n = f.seek(0, 2)
            f.seek(max(0, n - 64))
            return n > 0 and (p.suffix.lower() != ".png" or b"IEND" in f.read())
    except FileNotFoundError:
        return False


def lacking(files) -> list[Path]:
    """要るファイルのうち、ない物・書きかけの物"""
    return [p for p in map(Path, files) if not _whole(p)]


def readable(p: Path) -> bool:
    """絵として、終わりまで読めるか"""
    from PIL import Image
    p = Path(p)
    try:
        with Image.open(p) as im:
            if p.suffix.lower() != ".png" or not _whole(p):       # とちゅうで切れていないか（終わりに余分なデータの付いた絵は、読めればよい）
                im.load()
        return True
    except (OSError, SyntaxError, ValueError):
        return False


def alpha_of(im):
    """絵の透明度（L）。透明な所のない絵は None。パレットの PNG の透明と、透明な色を 1 つ決めた PNG も見る。
    ただし、決めた色が緑なら None（ふちに緑が残るので、緑の上の絵として抜く）"""
    if "A" in im.getbands() or im.mode == "PA":
        a = im.convert("RGBA").getchannel("A")
    elif "transparency" in im.info:
        t = im.info["transparency"]
        if im.mode == "RGB" and t[1] - max(t[0], t[2]) > 40:
            return None
        a = im.convert("RGBA").getchannel("A")
    else:
        return None
    return a if a.getextrema()[0] < 255 else None


BLUR = 1.35        # 画面で、絵をこの倍より引きのばすと、ぼけて見えるとみて知らせる（仕上がった作品の 4K の紙は 1.1 倍まで、背景は 1.3 倍まで。1K の横長の絵を 1920 の画面に広げると、およそ 1.4 倍）
LONG_4K = 4096 ** 2     # Nano Banana 3 の 4K の絵の広さ（px。縦横比が違っても、だいたい同じ）


def tell_small(p: Path, up: float, each: str = "", fix: str = "下書きには使えますが、仕上げは <4K>で描き直してください", more: str = "",
               where: str = "画面で") -> str:
    """小さい絵 p を、画面で up 倍に引きのばすときの知らせ（足りていれば空）。止めない。
    each: 1 枚ぶんの大きさなど、大きさに添える文。fix: 直し方（<4K> に大きさが入る）。more: 4K で描いても足りないときの、ほかの直し方"""
    if up < BLUR:
        return ""
    from PIL import Image
    with Image.open(p) as im:
        w, h = im.size
    w4 = round((LONG_4K * w / h) ** 0.5)
    big = up * w / w4                                  # 同じ範囲を 4K で描いたとき
    again = (fix.replace("<4K>", f"4K（横 約 {w4} px。これなら {big:.1f} 倍）") if big < BLUR else
             f"4K（横 約 {w4} px）で描いても {big:.1f} 倍なので、{more or '寄りを小さくしてください'}" if w < 0.9 * w4 else
             f"もう 4K の大きさなので、{more or '寄りを小さくしてください'}")
    return f"⚠ {Path(p).name} は {w}×{h}{each or ' '}なので、{where} {up:.1f} 倍に引きのばします（ぼけて見えます）。{again}"


def must_know(asked, names, opt: str = "--only", what: str = "", more: str = "") -> None:
    """--only・--redo（opt）に書いた名前 asked が、what の名前 names にあるか。なければ、ある名前を並べて止まる。
    ここで止めないと、書きまちがえたとき、何もせずに終わったり、全部をやり直したりする"""
    names = list(dict.fromkeys(names))
    lost = [str(n) for n in dict.fromkeys(asked or []) if n not in names]
    if lost:
        raise SystemExit(f"{opt} の {'・'.join(lost)} が、{what}にありません（ある名前: {'・'.join(map(str, names[:40])) or 'なし'}{'、ほか' if len(names) > 40 else ''}）{more}")


class Steps:
    """長くかかる書き出しで、どこまで進んだかを知らせる。EVERY 秒ごとに 1 行（すぐ終わる物には、何も出さない）"""
    EVERY = 10.0

    def __init__(self, what: str, n: int, unit: str = "コマ"):
        self.what, self.n, self.unit, self.at = what, n, unit, time.monotonic()

    def __call__(self, done: int) -> None:
        now = time.monotonic()
        if done < self.n and now - self.at >= self.EVERY:
            print(f"    {self.what}: {done} / {self.n} {self.unit}", flush=True)
            self.at = now


def hands(W: int, H: int, most: int = 4) -> int:
    """W×H px の画面を、同時に何コマまで作るか。CPU の数と、メモリ（画面の広さで増える）で決める。1920×1080 までは most、4K は 1"""
    return max(1, min(most, os.cpu_count() or 1, int(most * 2.4e6 / (W * H))))


def in_turn(make, items, n: int):
    """items を 1 つずつ make に渡し、できた物を items の順に返す。n 個まで同時に作る。
    先に作って待たせておく物が増えないように、1 つ返すごとに 1 つだけ次を始める"""
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from itertools import islice
    items = iter(items)
    if n <= 1:
        yield from map(make, items)
        return
    pool = ThreadPoolExecutor(n)
    try:
        going = deque(pool.submit(make, x) for x in islice(items, n + 1))
        while going:
            yield going.popleft().result()
            going.extend(pool.submit(make, x) for x in islice(items, 1))
    finally:
        pool.shutdown(cancel_futures=True)


_ONCE = threading.Lock()


def _trim(had: dict, n: int | None) -> None:
    """once の控えを、古い順に n 個まで減らす。作っている途中の物は捨てない（捨てると、同じ物をもう 1 回作り始める）"""
    if n and len(had) > n:
        for k in [k for k, f in had.items() if f.done()][:len(had) - n]:
            had.pop(k)


def once(had: dict, key, make, n=None):
    """had に key の物があればそれを、なければ make() で作って取っておく。いくつかのコマから同時に頼まれても、作るのは 1 回だけ。
    n: 新しく使った順に、いくつまで取っておくか（書かなければ全部）。数の代わりに、had を減らす関数も渡せる（新しい物ができるたびに呼ぶ）"""
    from concurrent.futures import Future
    with _ONCE:
        f = had.pop(key, None)
        new = f is None
        f = had[key] = Future() if new else f
        if not callable(n):
            _trim(had, n)
    if new:
        try:
            f.set_result(make())
        except BaseException as e:
            with _ONCE:
                if had.get(key) is f:
                    had.pop(key)
            f.set_exception(e)
            raise
        with _ONCE:
            n(had) if callable(n) else _trim(had, n)
    return f.result()


_TOLD = set()


def tell_once(text: str) -> None:
    """同じ知らせを、1 回のコマンドで何度も出さない（設定は、何か所からも読まれる）"""
    if text not in _TOLD:
        _TOLD.add(text)
        print(text)


def hex_rgb(v, where: str = "色", eg: str = "#ffe4c8") -> tuple:
    """"#ffe4c8" の形の色 → (赤, 緑, 青)。0〜255"""
    s = v.removeprefix("#") if isinstance(v, str) else ""
    if not re.fullmatch("[0-9a-fA-F]{6}", s):
        raise SystemExit(f"{where} は、\"{eg}\" のように、# と 6 桁で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def art_first(scene: Path) -> str:
    """「絵がありません」に続ける 1 行。場面に絵を作る台本（make_art.py・make_sheets.py）があれば、その動かし方。なければ空"""
    mk = next((f for f in (Path(scene) / "make_art.py", Path(scene) / "make_sheets.py") if f.is_file()), None)
    return f'\n  先に python "{mk}" で絵を描いてください' if mk else ""


def open_image(p: Path):
    """人が用意した絵・描いた絵を開く（Image.open と同じ）。ない・こわれているときは、名前を知らせて止まる"""
    from PIL import Image
    if not Path(p).exists():
        raise SystemExit(f"絵がありません: {p}")
    if not readable(p):
        raise SystemExit(f"絵として読めません（こわれているか、とちゅうで切れています）。描き直すか、入れ直してください: {p}")
    return Image.open(p)


SILENCE = -85.0        # これより小さい音は、無音とみなす（dBFS。16 bit の音の、いちばん細かい揺れが -90 くらい。ささやき声は -60 くらい）


def _cut_short(p: Path) -> bool:
    """WAV・AIFF の中身が、頭に書いてある長さより短いか。部品（soundfile）は、とちゅうで切れた音を、知らせずに短い音として読む"""
    with open(p, "rb") as f:
        n, at = f.seek(0, 2), 12
        f.seek(0)
        big = {b"RIFF": "little", b"FORM": "big"}.get(f.read(4))
        while big and at + 8 <= n:
            f.seek(at)
            name, size = f.read(4), int.from_bytes(f.read(4), big)
            if name in (b"data", b"SSND"):             # 流しながら書く道具は、長さの所に、とても大きい数を書く。少しの書きまちがいは見のがす
                return size < 2 ** 31 - 2 ** 20 and at + 8 + size > n + 64
            at += 8 + size + size % 2
    return False


def sound_trouble(p: Path) -> str | None:
    """音のファイルが使えないわけ（使えるなら None）。終わりまで読んでみる"""
    import soundfile as sf
    try:
        with sf.SoundFile(str(p)) as f:
            said, sr, n = f.frames, f.samplerate, 0
            while len(b := f.read(1 << 16, dtype="float32")):
                n += len(b)
    except Exception:                                  # 音でない・こわれた（知らせの形は、部品の版で変わる）
        return "音として読めません（空か、こわれているか、扱えない形です。wav・flac・ogg・mp3 で用意してください）"
    if _cut_short(p) or said - n > sr * 0.1:           # MP3 は、書いてある長さと 0.03 秒くらいずれることがある
        return "とちゅうで切れています（頭に書いてある長さより、中身が短い）。写し直すか、書き出し直してください"
    return None if n else "音が入っていません（長さが 0）"


def off_by(size, want) -> float:
    """大きさ size（横, 縦）の縦横比が、want とどれだけ違うか（0.03 = 3% 横長）。ちょうど 3% が、割り算の端数で 3% をこえないように丸める"""
    return round(size[0] * want[1] / (size[1] * want[0]) - 1, 9)


def need_sound(p: Path, what: str = "") -> None:
    """人が用意した音が使えるかを確かめる。使えなければ、what（どこで使う音か）と名前を知らせて止まる"""
    why = sound_trouble(p)
    if why:
        raise SystemExit(f"{what}{why}: {p}")


def read_sound(p: Path, what: str = "", **k):
    """人が用意した音を、確かめてから読む（soundfile の read と同じ形で返す）"""
    import soundfile as sf
    need_sound(p, what)
    return sf.read(str(p), **k)


def file_sig(path: Path) -> str:
    """用意した音の印（中身）"""
    return print_of([path], "file")[:12]


def must_have(files, what: str, again: str = "もう一度動かしてください") -> None:
    """要るファイルがそろっているかを確かめる。足りなければ、名前を知らせて止まる"""
    lost = lacking(files)
    if lost:
        raise SystemExit(f"{what}が足りません（{len(lost)} つ: {'・'.join(p.name for p in lost[:3])}{' など' if len(lost) > 3 else ''}。場所は {lost[0].parent}）。{again}")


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


def unmark(p: Path) -> None:
    """「できている」の印（控えのファイル）や、前の設定で作ったコマを消す。作り始める前に呼ぶ。
    消せないまま作ると、とちゅうで止まったときに、作りかけの物を前のできあがりと取りちがえるので、手をつけずに止まる"""
    drop(p)
    if Path(p).exists():
        raise SystemExit(f"{p} が、ほかのアプリで開かれているので、作り直せません。閉じて、もう一度動かしてください")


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


def print_of(srcs, how=None) -> str:
    """元のファイル srcs の中身と、作り方の値 how の印"""
    import hashlib
    h = hashlib.sha1()
    for s in srcs:
        h.update(Path(s).read_bytes())
    if how is not None:
        h.update(json.dumps(how, sort_keys=True, ensure_ascii=False).encode())
    return h.hexdigest()[:16]


def made_from(made: Path, srcs, how=None) -> bool:
    """人も開く所の絵 made が、いまの srcs（と how）から作った絵か。絵の中に残した印で見る。
    印のない絵は、人が直した絵かもしれないので、srcs より新しければそのまま使う。こわれていても、かってに作り直さずに知らせる"""
    from PIL import Image
    if not Path(made).exists():
        return False
    if readable(made):
        with Image.open(made) as im:
            tag = im.info.get("celkit-from")
    else:
        raise SystemExit(f"{made} が、絵として読めません（書きかけか、こわれています）。直した絵なら入れ直し、そうでなければ消して、もう一度動かしてください（元の絵から作り直します）")
    if tag:
        return tag == print_of(srcs, how)
    return Path(made).stat().st_mtime >= max(Path(s).stat().st_mtime for s in srcs)


def has_made(made: Path, srcs, how=None) -> bool:
    """控えの絵 made の印が、いまの srcs（と how）のものか（絵の中身は読まないので速い。読むのは load_made）"""
    from PIL import Image
    try:
        with Image.open(made) as im:
            return im.info.get("celkit-from") == print_of(srcs, how)
    except (OSError, SyntaxError, ValueError):
        return False


def load_made(made: Path, srcs, how=None):
    """道具だけが使う控えの絵を読む。いまの srcs（と how）から作った絵でない・終わりまで読めないときは None（作り直す）"""
    from PIL import Image
    try:
        with Image.open(made) as im:
            if im.info.get("celkit-from") != print_of(srcs, how):
                return None
            im.load()
            return im
    except (OSError, SyntaxError, ValueError):
        return None


def save_made(im, made: Path, srcs, before: Before | None = None, how=None) -> None:
    """srcs（と how）から作った絵 im を、印を付けて made に置く。before: 前の絵を写しておく控え"""
    from PIL.PngImagePlugin import PngInfo
    tag = PngInfo()
    tag.add_text("celkit-from", print_of(srcs, how))
    im.save(half(made), pnginfo=tag)
    (before.put if before else swap_in)(half(made), made)


_JSON_BIT = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"]+')


def _slip(text: str) -> str:
    """JSON として読める字 text の中の、同じ { } に 2 回書いた名前か、数でない数（NaN・無限）→ 知らせの文（なければ空）。
    JSON は、2 回書くと後の方だけが残る。覚え書きの名前（note・//）は、2 回あってもよい"""
    from .checks import memo_of
    open_, last, name, line, at = [], ("", 0), "", 1, 0
    for m in _JSON_BIT.finditer(text):
        bit, line, at = m.group(), line + text.count("\n", at, m.start()), m.start()
        if bit in "{[":
            open_.append({})
        elif bit in "}]":
            open_.pop()
        elif bit == ":":
            k, n = last
            name = k
            was = open_[-1].setdefault(k, n)
            if was is not n and not memo_of(k, None):
                return (f"に、「{k}」が 2 回書かれています（{was[0]} 行目と {n[0]} 行目。同じ {{ }} の中）。"
                        "このままでは後の方だけが残り、前の方は使われません。名前を変えるか、1 つにまとめてください")
        elif bit[0] == '"':
            last = (json.loads(bit), [line])
        elif bit != "," and bit not in ("true", "false", "null") and not is_num(float(bit)):
            return f"の {line} 行目の {name + ' の ' if name else ''}{bit} は、使えない数です。ふつうの数で書いてください"
    return ""


def _parse(text: str, p: Path):
    odd = []

    def pairs(ps):
        d = dict(ps)
        odd.append(len(d) < len(ps))
        return d

    def num(s):
        v = float(s)
        odd.append(not is_num(v))
        return v
    got = json.loads(text, object_pairs_hook=pairs, parse_float=num, parse_constant=num)
    if any(odd) and (why := _slip(text)):
        raise SystemExit(f"{p} {why}")
    return got


def read_json(path) -> dict:
    """人が書く設定のファイルを読む。説明書の例のように、// の説明が付いていてもよい。
    読めないとき、同じ { } に同じ名前が 2 回あるとき、NaN などの使えない数があるときは、どのファイルの何行目かを出して止まる。"""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise SystemExit(f"{p} がありません")
    except UnicodeDecodeError:
        raise SystemExit(f"{p} の文字が読めません（UTF-8 で保存してください）")
    try:
        return _parse(text, p)
    except json.JSONDecodeError:
        pass
    try:
        return _parse(strip_comments(text), p)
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
