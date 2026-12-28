"""撮影台のページを 1 コマずつ撮って、声と合わせて mp4 にする。

ページは手元の小さなサーバーで開き、headless の Chromium（Playwright）で stage.seek(t) → 撮影 を繰り返す。
同じ場面フォルダからは、何度やっても同じ絵が出る（乱数は種を決めてある）。
"""
from __future__ import annotations

import functools
import http.server
import math
import os
import shutil
import socket
import subprocess
import threading
import urllib.parse
from pathlib import Path

from .scene import Scene, check, few, lines_changed, mouth_from, read_lines
from .sfx import need_voice
from .util import drop, half, is_num, need_secs, read_json, read_sound, swap_in

PLAYER = Path(__file__).resolve().parent / "player"  # 撮影台のページ（index.html・stage.js）


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class _Map(_Quiet):
    """/player/ は撮影台のページ、/scene/ は場面のフォルダ（1 つの場面）、/scenes/ は場面をまとめたフォルダ。
    場面は、celkit のフォルダの外のどこにあってもよい。"""
    roots: dict = {}

    def translate_path(self, path):
        p = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
        for pre, d in self.roots.items():
            if p.startswith(pre):
                base = Path(d).resolve()
                q = (base / p[len(pre):].lstrip("/")).resolve()
                if q != base and base not in q.parents:   # フォルダの外は見せない
                    return str(base / "__none__")
                return str(q)
        return str(Path(self.directory) / "__none__")

    def do_GET(self):
        if self.home and urllib.parse.urlsplit(self.path).path in ("", "/"):   # 一番上を開いたら、撮影台のページへ
            self.send_response(302)
            self.send_header("Location", self.home)
            self.end_headers()
            return
        super().do_GET()


class _Server(http.server.ThreadingHTTPServer):
    # Windows では SO_REUSEADDR を付けると、使われている番号でも黙って 2 つ目が立ち、前のサーバーが答えてしまう。
    # Windows では付けず、ほかにも取られないようにする（ほかの OS では、止めた直後に同じ番号で立て直せるよう付ける）
    allow_reuse_address = os.name != "nt"
    daemon_threads = True
    request_queue_size = 128                           # 待たせておける数。既定の 5 だと、絵の多い場面を開いたとき、あふれた分が断られて「絵が読めません」になる

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve(scene: Path | None = None, scenes: Path | None = None, port: int = 0, home: str = "") -> tuple[http.server.ThreadingHTTPServer, int]:
    roots = {"/player/": PLAYER}
    if scene is not None:
        roots["/scene/"] = scene
    if scenes is not None:
        roots["/scenes/"] = scenes
    h = functools.partial(type("_M", (_Map,), {"roots": roots, "home": home}), directory=str(PLAYER))
    try:
        srv = _Server(("127.0.0.1", port), h)
    except OSError as e:
        raise SystemExit(f"番号 {port} は、ほかで使われています。--port で別の番号を選んでください（{e}）")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def page_url(port: int, view: str = "", mode: str = "render", scene: str = "../scene/") -> str:
    q = urllib.parse.quote   # 場面の名前に + & # % があっても読めるように
    return (f"http://127.0.0.1:{port}/player/index.html?scene={q(scene, safe='/.')}" + (f"&mode={q(mode)}" if mode else "")
            + (f"&view={q(view)}" if view else ""))


def play(path: str, port: int = 8765, open_browser: bool = True) -> None:
    """撮影台のページを手元で開く（その場で見る・時刻を動かす）。場面のフォルダか、場面をまとめたフォルダを渡す。"""
    import time
    import webbrowser

    d = Path(path).resolve()
    if not d.is_dir():
        raise SystemExit(f"{d} がありません")
    if (d / "scene.json").exists():
        home = page_url(port, mode="").split(f":{port}", 1)[1]
        srv, port = serve(scene=d, port=port, home=home)
    else:
        names = sorted(x.name for x in d.iterdir() if (x / "scene.json").exists())
        if not names:
            raise SystemExit(f"{d} に場面（scene.json のあるフォルダ）がありません")
        home = page_url(port, mode="", scene=f"../scenes/{names[0]}/").split(f":{port}", 1)[1]
        srv, port = serve(scenes=d, port=port, home=home)
        print("  場面: " + "、".join(names) + f"（URL の scene=../scenes/<名前>/ で選ぶ）")
    url = f"http://127.0.0.1:{port}{home}"
    print(f"  {url}")
    print("  （止めるときは Ctrl+C）", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()


def ffmpeg_exe() -> str:
    """ffmpeg: コマンドとして入っていればそれ、なければ Python の部品（imageio-ffmpeg）に入っているもの。"""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise SystemExit(f"ffmpeg が見つかりません（{e}）。ffmpeg を入れるか、pip install imageio-ffmpeg を入れてください")


def write_movie(args: list, out: Path) -> Path:
    """ffmpeg で動画 out を書く（args は、入れる物と形の指定）。書き終えてから、前の動画と入れかえる。
    音を付けるときは、先に音を動画の長さに切っておき、-shortest は使わない（音が 1 サンプルでも短いと、動画の終わりのコマが 1〜3 枚抜ける）"""
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    try:
        if subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", *map(str, args), str(half(out))]).returncode:
            raise SystemExit(f"ffmpeg で {out} を書き出せませんでした（わけは、上の英語の知らせ）")
    except BaseException:
        drop(half(out))
        raise
    swap_in(half(out), out)
    return out


class Frames:
    """コマ（RGB、0〜255）を 1 枚ずつ渡して、音のない mp4 を書く。書き終えてから、前の動画と入れかえる。
    with Frames(mp4, W, H, fps) as fr: fr.add(コマ)"""

    def __init__(self, mp4: Path, W: int, H: int, fps: int):
        self.out = Path(mp4)
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.ff = subprocess.Popen([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                    "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(half(self.out))],
                                   stdin=subprocess.PIPE)

    def add(self, px) -> None:
        self.ff.stdin.write(px.tobytes())

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        bad = True
        try:
            if kind is None:
                self.ff.stdin.close()
                bad = self.ff.wait() != 0
        finally:
            if bad:
                self.ff.kill()
                self.ff.wait()
                drop(half(self.out))
        if bad and kind in (None, BrokenPipeError, OSError):
            raise SystemExit(f"ffmpeg で {self.out} を書き出せませんでした（わけは、上の英語の知らせ）")
        if not bad:
            swap_in(half(self.out), self.out)


def extend_audio(audio: Path, info: dict, scene: Path | None = None) -> Path:
    """説明のパート（views の after）の音: 本編の長さで切り、そのあとに、パートごとに流す本編の区間の音を小さくして足す。
    パートに soundFile があれば、本編の音の代わりに、場面のフォルダのその音を使う。"""
    scene = scene or audio.parent.parent
    import numpy as np
    import soundfile as sf

    y, sr = sf.read(audio, dtype="float32")
    n0 = int(round(info["baseDur"] * sr))
    pad = lambda a, n: np.concatenate([a, np.zeros((max(0, n - len(a)),) + a.shape[1:], a.dtype)])[:n]
    out = [pad(y, n0)]

    def other(name):
        """soundFile: 本編の音ではなく、場面のフォルダの別の音（虫の声だけ、など）。チャンネル数と標本化の速さを本編にそろえる"""
        z, zr = read_sound(scene / name, "views の soundFile が、", dtype="float32")
        if zr != sr:
            idx = np.arange(int(len(z) * sr / zr)) * (zr / sr)
            z = np.stack([np.interp(idx, np.arange(len(z)), c) for c in (z.T if z.ndim > 1 else [z])], -1).astype(np.float32)
            z = z if y.ndim > 1 or z.shape[1] > 1 else z[:, 0]
        if y.ndim > 1 and z.ndim == 1:
            z = np.repeat(z[:, None], y.shape[1], 1)
        elif y.ndim == 1 and z.ndim > 1:
            z = z.mean(1)
        elif y.ndim > 1 and z.shape[1] != y.shape[1]:
            z = np.repeat(z.mean(1, keepdims=True), y.shape[1], 1)
        return z

    for A in info["after"]:
        n = int(round(A["dur"] * sr))
        s0 = int(round(A["from"] * sr))
        src = other(A["file"]) if A.get("file") else y
        piece = pad(src[s0:], n) * float(A.get("gain", 0.6))
        k = min(n // 2, int(0.15 * sr))
        ramp = np.linspace(0, 1, k, dtype=np.float32)
        if piece.ndim > 1:
            ramp = ramp[:, None]
        piece[:k] *= ramp
        piece[n - k :] *= ramp[::-1]
        out.append(piece)
    sf.write(audio, np.concatenate(out), sr, subtype="PCM_16")
    print(f"  本編のあとの説明の部分（{len(info['after'])} 個、{sum(a['dur'] for a in info['after']):.1f} 秒）の音をつないだ")
    return audio


def _open(p, url: str, W: int, H: int, scale: float):
    """headless の Chromium で撮影台のページを開き、用意ができるまで待つ。(browser, page) を返す。"""
    import time
    browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--force-color-profile=srgb"])
    page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=scale)
    failed = []
    page.on("requestfailed", lambda r: failed.append(r.url))
    page.goto(url)
    end = time.time() + 120
    while not page.evaluate("!!(document.body.dataset.ready || document.body.dataset.error)"):
        three = [u for u in failed if "three" in u]
        if three or time.time() > end:
            browser.close()
            msg = ("Three.js を読めませんでした（" + three[0] + "）。撮影台のページは Three.js をネットから読むので、"
                   "ネットにつながっているか確かめてください" if three else "撮影台のページが 120 秒たっても用意できませんでした")
            if failed and not three:
                msg += "\n  読めなかったもの: " + ", ".join(failed[:5])
            raise SystemExit(msg)
        page.wait_for_timeout(200)
    err = page.evaluate("document.body.dataset.error")
    if err:
        browser.close()
        raise SystemExit("ページの読み込みに失敗:\n" + err)
    return browser, page


def warn_rig(scene: Path, data: dict) -> None:
    """網で曲げる層（rig）の絵が、画面の左はしから右はしまで続いていたら知らせる。網は絵を丸ごと曲げるので、
    人や動物と一緒に描いた柵や地面まで曲がって動く（動かす物は、別の絵・別の層にする）。"""
    f = scene / "art" / "cels" / "index.json"
    if not f.exists():
        return
    ix = read_json(f)
    W = (ix.get("frame") or [1920])[0]
    for L in data.get("layers", []):
        bones = [b for b in (L.get("rig") or {}).get("bones", []) if b.get("mesh") is not False]
        box = ((ix.get("cels") or {}).get(L.get("cel")) or {}).get("box") if isinstance(L.get("cel"), str) else None
        if bones and box and box[0] <= W * 0.01 and box[0] + box[2] >= W * 0.99:
            print(f"  ⚠ 層 {L.get('id')} は、画面のはしからはしまである絵を、網（rig）で曲げています。地面や柵などの背景が同じ絵に入っていると、"
                  "背景まで曲がって動きます。動かす人・動物だけを別の絵・別の層にしてください")


def check_lines(scene: Path, data: dict) -> None:
    """声（lines.json・voice.wav）・口の動き（timesheet.json）・台本が、同じ台詞のものか"""
    f = {n: scene / "build" / f"{n}.json" for n in ("lines", "timesheet")}
    if not all(p.is_file() for p in f.values()):
        return
    info, sheet = (read_lines(f[n], f"もう一度 python -m celkit {c} {scene} を動かしてください", ("start", "end")) for n, c in (("lines", "voice"), ("timesheet", "lipsync")))
    V, T, lip = info["lines"], sheet["lines"], f"python -m celkit lipsync {scene} を動かしてください"
    key = lambda rows: [[r.get(k) for k in ("who", "text", "start", "end", "subtitle")] for r in rows]
    known = [(v.get("sound"), t.get("sound")) for v, t in zip(V, T)]                 # 前の版の控えには、声の中身の印がない
    if key(V) != key(T) or any(v != t for v, t in known if v and t):
        raise SystemExit(f"声を作り直したあと、口の動きを作り直していません（口と字幕が、声とずれます）。先に {lip}")
    # 長さは、口の動きを作ったときの声の一覧の長さで比べる（場面のスクリプトで、口の動きの長さ duration を決め直した作品がある）
    a, b = info.get("duration"), sheet.get("voiceDuration", sheet.get("duration") if sheet.get("from") else None)
    if is_num(a) and is_num(b) and abs(a - b) > 0.002:
        if "voiceDuration" in sheet:
            raise SystemExit(f"声を作り直したあと、口の動きを作り直していません（場面の長さが、{b:g} 秒から {a:g} 秒に変わっています）。先に {lip}")
        print(f"  ⚠ 場面の長さが、声の一覧（{a:g} 秒）と口の動き（{b:g} 秒）でちがいます。口の動きの長さで撮ります。声を作り直したあとなら、先に {lip}")
    if any(v and not t for v, t in known):
        print(f"  ⚠ 口の動きは前の版の celkit で作ったものなので、いまの声と合っているかを確かめられません。声を替えたあとなら、先に {lip}")
    was, now = sheet.get("from"), mouth_from(data)
    if isinstance(was, dict) and was != now:
        diff = few([k for k in {**now, **was} if now.get(k) != was.get(k)])
        print(f"  ⚠ 台本（scene.json）が、口と目の動きを作ったあとで変わっています: {diff}\n    口と目は、前の台本のまま撮ります。直した台本で撮るなら、先に {lip}")
    diff = lines_changed(data.get("lines") or [], V) or Scene(scene, data).lines_moved(info)
    if diff:
        print(f"  ⚠ 台本（scene.json の lines）が、声を作ったあとで変わっています: {diff}\n    声・口・字幕は、前の台本のまま撮ります。直した台本で撮るなら、先に voice と lipsync を動かしてください")


def need_made(scene: Path, data: dict, view: str = "") -> None:
    """撮る前に作っておく物が、そろっているか。ブラウザを開いてからだと、ページの読み込みの失敗（404）にしか見えない。
    台詞のない場面では、長さを決める無音の声と、目の動きを、ここで作る（お金はかからない）"""
    cels, sheet = scene / "art" / "cels" / "index.json", scene / "build" / "timesheet.json"
    if not cels.is_file():
        raise SystemExit(f"絵の一覧 {cels} がありません。先に python -m celkit art {scene} を動かしてください")
    for L in {**data, **((data.get("views") or {}).get(view) or {})}.get("layers") or []:
        meta = scene / "art" / "lights" / str(L.get("set") or L.get("id")) / "meta.json"
        if L.get("type") == "lights" and not meta.is_file():
            raise SystemExit(f"層 {L.get('id')} の灯りの絵 {meta} がありません。先に python -m celkit lights {scene} を動かしてください")
    if sheet.is_file():
        return
    if data.get("lines"):
        voice = "" if (scene / "build" / "lines.json").is_file() else f"python -m celkit voice {scene} を、そのあとに "
        raise SystemExit(f"口と目の動き {sheet} がありません。先に {voice}python -m celkit lipsync {scene} を動かしてください")
    print("  台詞のない場面なので、長さを決める無音の声と、目の動きを先に作ります（voice と lipsync を動かすのと同じ。お金はかかりません）")
    from . import lipsync, voice
    voice.run(str(scene))
    lipsync.run(str(scene))


def _stamp(t: float) -> str:
    """秒 → 動画の名前に入れる字（1.0 は 1）。けたを落とさない（1.062499 と 1.062501 では、はじめのコマがちがう）"""
    return repr(float(t)).removesuffix(".0")


def frame_range(t0: float | None, t1: float | None, fps: int, n: int) -> tuple[int, int]:
    """--from・--to（秒）→ 書き出すコマ [はじめ, 終わり)。n: 場面のコマの数。1 コマもなければ、書き出す前に止まる
    （絵が 0 枚でも、.mov は音だけで書けてしまい、前の動画と入れかわる）"""
    f0, f1 = int(round((t0 or 0) * fps)), n if t1 is None else min(n, int(round(t1 * fps)))
    if f0 >= f1:
        span = "・".join(f"{k} {t:g}" for k, t in (("--from", t0), ("--to", t1)) if t is not None)
        raise SystemExit(f"{span} の間に、書き出すコマがありません（場面は {n / fps:g} 秒、{n} コマ。1 コマは {1 / fps:.3f} 秒）。"
                         + ("--to を、--from より後にしてください" if t0 is not None and t1 is not None and t1 <= t0 else "場面の長さの中で、1 コマより長く取ってください"))
    return f0, f1


def frame_count(scene: Path, data: dict, view: str = "") -> tuple[int, int] | None:
    """場面の fps と、書き出すコマの数（ブラウザを開かずに。stage.js と同じ数え方: 口の動きの長さ＋説明のパート after の長さ）。
    数でない所があれば None（書きまちがいは、ページの側が場所を書いて知らせる）"""
    sheet = read_json(scene / "build" / "timesheet.json")
    after = {**data, **((data.get("views") or {}).get(view) or {})}.get("after") or []
    fps, *secs = sheet.get("fps"), sheet.get("duration"), *(a.get("dur") if isinstance(a, dict) else None for a in after)
    if not all(is_num(v) for v in (fps, *secs)):
        return None
    return fps, math.floor((secs[0] + sum(secs[1:])) * fps + 0.5)


def run(scene_dir: str, t0: float | None = None, t1: float | None = None, scale: float = 1.0,
        out: str | None = None, view: str = "") -> Path:
    from playwright.sync_api import sync_playwright

    need_secs("--from", t0)
    need_secs("--to", t1)
    scene = Path(scene_dir).resolve()
    data = read_json(scene / "scene.json")
    check(data, view, shown=True)
    need_made(scene, data, view)
    n = frame_count(scene, data, view)
    if n:                                                    # 場面の外の時刻は、ブラウザを開く前に知らせる（つながらない PC では、部品の読み込みの失敗が先に出る）
        frame_range(t0, t1, *n)
    check_lines(scene, data)
    need_voice(scene)                                        # 音は動画にだけ要る。ブラウザを開く前に確かめる
    warn_rig(scene, data)
    W, H = data.get("size", [1920, 1080])
    ffmpeg, ff = ffmpeg_exe(), None
    # alpha（scene.json か views の "alpha": true）: 背景を抜いて、透明つきの .mov（ProRes 4444。編集ソフトに置ける）に書く。
    #   解説動画のナレーション役（右下・左下に小さく重ねる人物）のため
    alpha = bool({**data, **((data.get("views") or {}).get(view) or {})}.get("alpha"))
    # 一部だけ（--from・--to）のときは名前を分ける。同じ名前だと、書き出してあった本編を、短い動画で上書きしてしまう
    part = "" if t0 is None and t1 is None else f"_{_stamp(t0 or 0)}-{'end' if t1 is None else _stamp(t1)}"
    outp = Path(out) if out else scene / "build" / f"{scene.name}{'_' + view if view else ''}{part}{'.mov' if alpha else '.mp4'}"
    outp.parent.mkdir(parents=True, exist_ok=True)
    tmp = half(outp)                                         # 書き終わってから、前の動画と入れかえる（とちゅうで止まっても、前の動画は残る）

    srv, port = serve(scene=scene)
    url = page_url(port, view)
    try:
        with sync_playwright() as p:
            browser, page = _open(p, url, W, H, scale)
            info = page.evaluate("({fps: stage.fps, frames: stage.frames, duration: stage.duration, baseDur: stage.baseDur, events: stage.events, after: stage.after})")
            fps = info["fps"]
            f0, f1 = frame_range(t0, t1, fps, info["frames"])
            from . import sfx
            sfx.check([e.get("file") for e in info["events"]] + [A["file"] for A in info.get("after") or [] if A.get("file")], scene, "scene.json の ")
            audio = sfx.mix(scene, info["events"], scene / "build" / f"mix{'_' + view if view else ''}.wav")
            if info["events"]:
                print(f"  効果音 {len(info['events'])} 個を混ぜた → {audio.name}")
            if info.get("after"):
                audio = extend_audio(audio, info, scene)
            ow, oh = (max(2, int(v * scale) // 2 * 2) for v in (W, H))
            span = ["-ss", f"{f0 / fps:.6f}", "-t", f"{(f1 - f0) / fps:.6f}"]
            cmd = [ffmpeg, "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-i", "-", *span, "-i", str(audio),
                   "-vf", f"scale={ow}:{oh}", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)]
            if alpha:
                cmd = [ffmpeg, "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-", *span, "-i", str(audio),
                       "-vf", f"scale={ow}:{oh}", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                       "-alpha_bits", "16", "-vendor", "apl0", "-c:a", "pcm_s16le", "-ar", "48000", str(tmp)]
            ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            frame = page.locator("#frame")
            for f in range(f0, f1):
                page.evaluate(f"stage.seek({f / fps})")
                shot = (frame.screenshot(type="png", omit_background=True, animations="disabled", caret="hide") if alpha
                        else frame.screenshot(type="jpeg", quality=95, animations="disabled", caret="hide"))
                ff.stdin.write(shot)
                if (f - f0) % fps == 0:
                    print(f"  {f / fps:6.1f} 秒 / {f1 / fps:.1f}", flush=True)
            ff.stdin.close()
            if ff.wait() != 0:
                raise SystemExit(f"ffmpeg が失敗しました（終わりのコード {ff.returncode}）")
            browser.close()
    except BaseException:
        if ff:
            ff.kill()
            ff.wait()
            drop(tmp)
        raise
    finally:
        srv.shutdown()
    swap_in(tmp, outp)
    print(f"  → {outp}")
    return outp


def stills(scene_dir: str, times: list[float], view: str = "", scale: float = 0.5, out: str | None = None) -> Path:
    """決めた時刻のコマだけを撮って、時刻つきの一覧画像（build/stills.png）にする。見直し用。"""
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw
    import io

    need_secs("--at", *times)
    scene = Path(scene_dir).resolve()
    data = read_json(scene / "scene.json")
    check(data, view, shown=True)
    need_made(scene, data, view)
    check_lines(scene, data)
    warn_rig(scene, data)
    W, H = data.get("size", [1920, 1080])
    srv, port = serve(scene=scene)
    url = page_url(port, view)
    shots = []
    try:
        with sync_playwright() as p:
            browser, page = _open(p, url, W, H, scale)
            frame = page.locator("#frame")
            end = page.evaluate("stage.duration")
            if late := [f"{t:g}" for t in times if t > end]:
                print(f"  ⚠ --at の {'・'.join(late)} 秒は、場面の終わり（{end:g} 秒）より後です。終わりの絵が並びます")
            for t in times:
                page.evaluate(f"stage.seek({t})")
                shots.append(Image.open(io.BytesIO(frame.screenshot(type="png"))).convert("RGB"))
            browser.close()
    finally:
        srv.shutdown()
    cols = min(4, len(shots))
    w, h = shots[0].size
    sheet = Image.new("RGB", (cols * w, ((len(shots) + cols - 1) // cols) * (h + 30)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (t, im) in enumerate(zip(times, shots)):
        x, y = (i % cols) * w, (i // cols) * (h + 30)
        sheet.paste(im, (x, y + 30))
        d.text((x + 8, y + 8), f"{t:.3f}s", fill="black")
    outp = Path(out) if out else scene / "build" / "stills.png"
    outp.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(outp)
    print(f"  → {outp}")
    return outp
