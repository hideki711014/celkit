"""口のタイムシートを作る。

台詞の文（読み）→ 音の並び（pyopenjtalk）→ 1 音ずつの時刻（pydomino の domino.exe）
→ 口の形 → 24 コマ/秒のタイムシート（build/timesheet.json）。

口の形の記号:  X 閉じ / A あ / I い / U う / E え / O お / N ん（軽く閉じ）
決まり:
- 母音はその口。m・b・p、無音、っ は閉じ口。ほかの子音は次の母音の口へ先回り。
- 無声の母音（「です」の「す」など）と ん は N。
- 口は音より lead コマ早く出す（既定 1）。1 つの口は hold コマ以上見せる（既定 2）。
  ただし、文字から取った閉じ口（m・b・p・っ・ん）は、hold コマに満たなくても前後の口にまとめず、長いほうの隣から
  コマをもらって hold コマ見せる（ん・ま は一瞬でも、口が閉じるので目立つ。
  0.03〜0.04 秒の ま が、前後の母音にまとめられて消えていた。player/live.js の enforceHold と同じ決まり）。
  コマの真ん中に入らない短い閉じ口（24 コマで 0.042 秒より短いもの）も、真ん中がいちばん近いコマで見せる。
- 声がとても小さいところの母音は N にする。
まばたき: 人ごとに決まった乱数で 2.5〜5 秒おき（o 開 / h 半 / c 閉）。
心の声（台詞の "inner": true）は口を動かさない。
気持ち（cast の "mood"、台詞の "mood"）があれば、気持ちの辞書で目・口・頬の文字を替え、体の骨のキーを足す（celkit/mood.py）。

口の決め方（scene.json の "lipsync": {"mode": ...}）:
- "vowel"  … （既定）上の決まりどおり、母音で口を選ぶ（子音は次の母音へ先回り）。
- "level"  … 声の大きさだけで 閉じ（X）・半開き（E）・開き（A）の 3 枚。昔のアニメの口パクと同じ。
             日本語の読み（pyopenjtalk・pydomino）を使わないので、ほかの言葉の台詞でも使える。
             "flap": 2 で、声が続く所に 2 コマごとに 1 段小さい口を挟む（台詞の音の時刻取りがずれやすい声でも、口が開きっぱなしにならない）
- "hybrid" … 開け閉めのリズムは声の大きさ、開いたときの形は母音。
             子音のところは軽く閉じ（N）、声が小さい母音は一回り小さい口（あ→え、お→う）。
  "open" / "half"（dB）は、その台詞のいちばん大きいところから何 dB 下までを 開き / 半開き にするか。
  台詞ごとに "lipsync": "level" などと書くと、その台詞だけ替える（笑い声・叫び声など、読みのない声は "level"）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from . import mood, voice
from .scene import Scene, make_time, mouth_from, spoken_text
from .util import SILENCE

VOWEL = {"a": "A", "i": "I", "u": "U", "e": "E", "o": "O"}
BILABIAL = {"m", "my", "b", "by", "p", "py"}
SILENT = {"pau", "sil", "cl"}
SPLIT = re.compile(r"[、。，．,.！？!?…「」『』（）()\s]+")


def domino_exe() -> Path:
    spec = importlib.util.find_spec("pydomino")
    if not spec or not spec.submodule_search_locations:
        raise SystemExit("pydomino-prebuilt が入っていません")
    return Path(list(spec.submodule_search_locations)[0])


def load_openjtalk():
    """pyopenjtalk を読む。読めなければ ImportError（setuptools 80.9〜81 が出す「pkg_resources はなくなる予定」の知らせは出さない）"""
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="pkg_resources is deprecated")
        import pyopenjtalk
    return pyopenjtalk


def to_phonemes(text: str) -> list[str]:
    try:
        pyopenjtalk = load_openjtalk()
    except ImportError as e:
        if e.name == "pkg_resources":   # setuptools がないか、82 からあとの版（pkg_resources がなくなった）
            raise SystemExit("pyopenjtalk を読めません: setuptools がないか、新しすぎます（82 より前の版が要ります）。\n"
                             f"  {sys.executable} -m pip install \"setuptools<82\"")
        raise SystemExit("台詞の口パクには pyopenjtalk が要ります: pip install -e \".[lipsync]\"（Python 3.10・3.11）\n"
                         "  （日本語の読みを使わず、声の大きさだけで口を決めるなら、scene.json に \"lipsync\": {\"mode\": \"level\"}）")

    ph = ["pau"]
    for chunk in SPLIT.split(text):
        if not chunk:
            continue
        try:
            g = pyopenjtalk.g2p(chunk)
        except RuntimeError as e:   # 辞書を開けない（Windows で、pyopenjtalk の入った場所のパスに日本語があるとき）
            raise SystemExit(
                f"pyopenjtalk の辞書を開けませんでした（{e}）。\n"
                "  Windows では、辞書のパスに日本語があると開けません。Python の仮想環境を英字だけのパスに作り直すか、\n"
                "  辞書のフォルダ（site-packages/pyopenjtalk/open_jtalk_dic_utf_8-1.11）を英字だけのパスに写して、\n"
                "  環境変数 OPEN_JTALK_DICT_DIR にそのパスを入れてください。")
        for p in g.split():
            ph.append(p.lower() if p in "AIUEO" else p)
        ph.append("pau")
    return ph


def align(wav: Path, phonemes: list[str]) -> list[tuple[float, float, str]]:
    import librosa

    d = domino_exe()
    y, sr = sf.read(wav, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    with tempfile.TemporaryDirectory() as td:
        w16 = Path(td) / "in.wav"
        lab = Path(td) / "out.lab"
        sf.write(w16, y16, 16000, subtype="PCM_16")
        exe = d / "domino.exe" if (d / "domino.exe").exists() else d / "domino"
        r = subprocess.run(
            [str(exe), "--input_path", str(w16), "--input_phoneme", " ".join(phonemes),
             "--onnx_path", str(d / "onnx_model" / "phoneme_transition_model.onnx"), "--output_path", str(lab)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if not lab.exists():
            raise SystemExit(f"domino.exe が失敗しました: {r.stdout[-500:]} {r.stderr[-500:]}")
        segs = []
        for row in lab.read_text().splitlines():
            s, e, p = row.split()
            segs.append((float(s), float(e), p))
    return segs


def mouth_keys(segs: list[tuple[float, float, str]]) -> list[tuple[float, float, str, str]]:
    out = []
    for i, (s, e, p) in enumerate(segs):
        if p in VOWEL:
            k = VOWEL[p]
        elif p in ("A", "I", "U", "E", "O", "N"):  # 無声の母音、ん
            k = "N"
        elif p in SILENT or p in BILABIAL:
            k = "X"
        else:  # 子音: 次の母音へ先回り
            k = "X"
            for _, _, q in segs[i + 1 :]:
                if q in VOWEL:
                    k = VOWEL[q]
                    break
                if q in SILENT or q in BILABIAL or q in "AIUEON":
                    k = "N"
                    break
        out.append((s, e, p, k))
    return out


CLOSE = BILABIAL | {"cl", "N"}   # 文字から取った閉じ口（ま・ば・ぱ・っ・ん）。2 コマの決まりで消さない


def _runs(keys: list[str]) -> list[tuple[int, int, str]]:
    runs, i = [], 0
    while i < len(keys):
        j = i
        while j < len(keys) and keys[j] == keys[i]:
            j += 1
        runs.append((i, j, keys[i]))
        i = j
    return runs


def enforce_hold(keys: list[str], hold: int, pin: list[bool] | None = None) -> list[str]:
    """hold コマに満たない口を、長いほうの隣にまとめる。
    pin（コマごとに、文字から取った閉じ口か）があれば、閉じ口はまとめない。hold コマに満たない閉じ口は、
    閉じ口でない隣のうち長いほう（同じなら前）の 1 コマをもらってのばす。
    隣がちょうど hold コマのときは、もらうと残りが短すぎて口が消える（早口の「ぱ」「ま」の あ）ので、隣の口を 1 コマ
    ずらして、その向こうの長い口からもらう。もらえる所がなければ、閉じ口は短いまま見せる。
    player/live.js の enforceHold と同じ決まり。"""
    keys = keys[:]
    pin = list(pin) if pin else [False] * len(keys)
    pinned = lambda a, b: any(pin[a:b])
    stuck: set[int] = set()

    def room(runs, q):   # 閉じ口でない口の長さ（ない・閉じ口なら -1）
        return runs[q][1] - runs[q][0] if 0 <= q < len(runs) and not pinned(runs[q][0], runs[q][1]) else -1
    for _ in range(10000):
        runs = _runs(keys)
        r = next((r for r, (a, b, _k) in enumerate(runs) if b - a < hold and pinned(a, b) and a not in stuck), -1)
        if r < 0:
            break
        a, b, k = runs[r]
        lenL, lenR = room(runs, r - 1), room(runs, r + 1)
        giveL, giveR = (-1 if n == hold else n for n in (lenL, lenR))
        if giveL > 0 or giveR > 0:
            f = a - 1 if giveL >= giveR else b   # 長いほうの隣（同じなら前）の 1 コマを閉じ口に
        else:
            farL = room(runs, r - 2) if lenL == hold else -1
            farR = room(runs, r + 2) if lenR == hold else -1
            if max(farL, farR) <= hold:
                stuck.add(a)
                continue
            if farL >= farR:                     # 隣の口を 1 コマずらして、向こうの長い口からもらう
                f, g, q = a - 1, runs[r - 1][0] - 1, runs[r - 1][2]
            else:
                f, g, q = b, runs[r + 1][1], runs[r + 1][2]
            keys[g] = q
        keys[f] = k
        pin[f] = True
    for _ in range(10000):
        runs = _runs(keys)
        r = next((r for r, (a, b, _k) in enumerate(runs) if b - a < hold and not pinned(a, b)), -1)
        if r < 0 or len(runs) < 2:
            break
        a, b, _k = runs[r]
        cand = [x for x in (runs[r - 1] if r > 0 else None, runs[r + 1] if r + 1 < len(runs) else None) if x]
        best = cand[0]
        for x in cand[1:]:
            if x[1] - x[0] > best[1] - best[0]:
                best = x
        for f in range(a, b):
            keys[f] = best[2]
    return keys


def key_track(frames: int, fps: int, keys: list | None, default: str, T=float) -> list[str]:
    """[[時刻, 1 文字], ...] から、1 コマ 1 文字のタイムシートを作る（その時刻から次のキーまで、その文字）。
    時刻は秒か、"L10.start-0.2" のような台詞からの書き方（T で秒にする）。"""
    base = [default] * frames
    for t0, v in sorted(((T(t), v) for t, v in keys or []), key=lambda k: k[0]):
        for f in range(max(0, int(round(t0 * fps))), frames):
            base[f] = v
    return base


def between_track(seq: list[str], between: dict, n: int, center: str) -> list[str]:
    """文字が替わる所の頭 n コマを、中割りの文字にする（黒目: c → l なら、l の頭 n コマを L に）。
    between = {行き先の文字: 中割りの文字}。真ん中（center）へ戻るときは、元の文字の中割り。
    真ん中でない文字どうし（l → r）は、真ん中を挟む。同じ側の大きい・小さい（l ↔ L。顔が向いて黒目が戻る所）は挟まない。"""
    out = list(seq)
    for f in range(1, len(seq)):
        a, b = seq[f - 1], seq[f]
        if a == b:
            continue
        if between.get(a) == b or between.get(b) == a:
            continue
        mid = between.get(b) if a == center else between.get(a) if b == center else center
        if not mid:
            continue
        for k in range(n):
            if f + k < len(seq) and seq[f + k] == b:
                out[f + k] = mid
    return out


def blink_track(name: str, frames: int, fps: int, keys: list | None = None, blink: bool = True, T=float) -> str:
    """目のタイムシート（o 開き・h 半目・c 閉じ。ほかの 1 文字も使える: w 見開き、x ぎゅっと閉じ など）。
    keys = [[時刻, "o"|"h"|"c"|…], ...] で、その時刻からの目を決められる（うとうと・寝る・驚く）。
    まばたきは目が開いている（o）所だけに入れる。"""
    rnd = random.Random(int(hashlib.md5(name.encode()).hexdigest(), 16))
    base = key_track(frames, fps, keys, "o", T)
    eyes = list(base)
    t = rnd.uniform(1.0, 3.0)
    while blink and t < frames / fps:
        f = int(t * fps)
        if all(base[f + k] == "o" for k in range(4) if f + k < frames):
            for k, v in enumerate("hcch"):
                if f + k < frames:
                    eyes[f + k] = v
        t += rnd.uniform(2.5, 5.0)
    return "".join(eyes)


SMALLER = {"A": "E", "O": "U", "I": "I", "E": "E", "U": "U"}


def level_db(y: np.ndarray, sr: int, t: float, win: float = 0.03) -> float:
    a = int(max(0, t - win) * sr); b = int((t + win) * sr)
    seg = y[a:b]
    return 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-9) if len(seg) else -120.0


def run(scene_dir: str, lead: int | None = None, hold: int | None = None, quiet_db: float = -32.0, mode: str | None = None,
        moods: bool = True) -> None:
    sc = Scene(scene_dir)
    fps = sc.fps
    cfg = sc.data.get("lipsync", {})
    mode = mode or cfg.get("mode", "vowel")
    lead = cfg.get("lead", 1) if lead is None else lead
    hold = cfg.get("hold", 2) if hold is None else hold
    open_db, half_db = cfg.get("open", -12.0), cfg.get("half", -24.0)
    flap = cfg.get("flap", 0)
    info = sc.made_lines()
    if not info:
        raise SystemExit("先に voice を実行してください")
    for L in info["lines"]:                            # 声だけが、一覧を書いたあとで入れかわっていないか（voice がとちゅうで止まった、手で直した）
        w = sc.build / L["wav"]
        if not w.is_file():
            why = "ありません"
        elif not voice._sound(w):
            why = "、音として読めません（空か、こわれています）"
        elif L["sound"] != voice.sound_sig(w) if L.get("sound") else abs(sf.info(w).duration - (L["end"] - L["start"])) > 0.003:
            why = "、時刻を決めたあとで変わっています"
        else:
            continue
        raise SystemExit(f"台詞 {L['i']} の声（{w}）が{why}。先に python -m celkit voice {sc.dir} を動かしてください（いまある声は、そのまま使います）")
    frames = int(np.ceil(info["duration"] * fps))
    tracks = {who: {"mouth": ["X"] * frames, "pin": [False] * frames} for who in sc.cast}
    detail = []

    mode0 = mode
    for L in info["lines"]:
        line = sc.lines[L["i"]]
        if line.get("inner"):  # 心の声: 口は動かさない
            print(f"  {L['i']:02d} {L['who']}: （心の声。口は閉じたまま）")
            continue
        wav = sc.build / L["wav"]
        y, sr = voice.load_file(wav)
        # 台詞のいちばん大きいところ（声の大きさの基準）
        top = max(level_db(y, sr, x / 100) for x in range(0, max(1, int(len(y) / sr * 100))))
        if top < SILENCE:   # 何も鳴っていない音で、大きさや文字から口を決めると、声がないのに口が動く
            print(f"  ⚠ {L['i']:02d} {L['who']}: 声が入っていません（無音）。口は閉じたままにします（{wav}）")
            continue
        mode = line.get("lipsync", mode0)   # 台詞ごとに替えられる（笑い声・叫び声は "level" で、声の大きさで開け閉め）
        if mode == "level":   # 声の大きさだけで決める: 日本語の読みも音の時刻取りも使わない（ほかの言葉の台詞でも使える）
            ph, segs = [], []
        else:
            ph = to_phonemes(spoken_text(line))
            segs = mouth_keys(align(wav, ph))
        peak = np.abs(y).max() + 1e-9
        mouth = tracks[L["who"]]["mouth"]
        pin = tracks[L["who"]]["pin"]
        f0 = int(np.floor(L["start"] * fps))
        f1 = int(np.ceil(L["end"] * fps)) + lead
        for f in range(max(0, f0 - lead), min(frames, f1)):
            t = (f + 0.5) / fps + lead / fps - L["start"]  # この時刻に見せる口 = 少し先の音
            k, ph_now = "X", "pau"
            for s, e, p, key in segs:
                if s <= t < e:
                    k, ph_now = key, p
                    break
            if ph_now not in CLOSE:
                # コマの真ん中に入らない短い閉じ口（24 コマで 0.042 秒より短い ま など）は、真ん中がいちばん近いコマで見せる
                for s, e, p, key in segs:
                    if p in CLOSE and t - 0.5 / fps <= (s + e) / 2 < t + 0.5 / fps:
                        k, ph_now = key, p
                        break
            pin[f] = ph_now in CLOSE   # 文字から取った閉じ口（level の台詞は segs がないので付かない）
            rel = level_db(y, sr, t) - top
            if mode == "level":
                k = "A" if rel > open_db else "E" if rel > half_db else "X"
                # flap: 声が続くところで、flap コマごとに 1 段小さい口を挟む（開きっぱなしにしない。昔の口パクの開け閉め）
                if flap and k != "X" and ((f - f0) // flap) % 2 == 1:
                    k = {"A": "E", "E": "X"}[k]
                mouth[f] = k
                continue
            if mode == "hybrid":
                if ph_now in SILENT or ph_now in BILABIAL:
                    k = "X"
                elif ph_now in VOWEL:
                    k = VOWEL[ph_now] if rel > open_db else SMALLER[VOWEL[ph_now]] if rel > half_db else "N"
                else:  # 子音・ん・無声の母音: 軽く閉じ（とても小さいときは閉じ）
                    k = "N" if rel > half_db - 6 else "X"
                mouth[f] = k
                continue
            if k in "AIUEO":
                a = int(max(0, t - 0.02) * sr); b = int((t + 0.02) * sr)
                seg = y[a:b]
                if len(seg) and 20 * np.log10(np.sqrt((seg ** 2).mean()) / peak + 1e-9) < quiet_db:
                    k = "N"
            mouth[f] = k
        detail.append({"i": L["i"], "who": L["who"], "phonemes": [[round(s + L["start"], 3), round(e + L["start"], 3), p, k] for s, e, p, k in segs]})
        print(f"  {L['i']:02d} {L['who']}: {' '.join(ph) if ph else '（声の大きさで口を決めた）'}")

    # 声の大きさ（タイムシートの波形用）: 人ごとに 1 コマ 1 文字、0〜9
    levels = {who: np.zeros(frames) for who in sc.cast}
    for L in info["lines"]:
        if L.get("inner"):
            continue
        y, sr = voice.load_file(sc.build / L["wav"])
        hop = sr / fps
        for k in range(int(len(y) / hop)):
            f = int(L["start"] * fps) + k
            if 0 <= f < frames:
                seg = y[int(k * hop) : int((k + 1) * hop)]
                db = 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-9)
                levels[L["who"]][f] = np.clip((db + 50) / 40, 0, 1)

    mode = mode0
    out = {"fps": fps, "frames": frames, "duration": info["duration"], "mode": mode, "lead": lead, "hold": hold, "tracks": {}, "lines": info["lines"], "detail": detail,
           "from": mouth_from(sc.data), "voiceDuration": info["duration"]}      # 何から作ったか（台本の書き方・声の一覧の長さ。撮る前に、いまの物と比べる）
    T = make_time(info["lines"], info["duration"], sc.data.get("times", {}))
    # map: 描いた口が少ないとき、口の形を寄せる（例 {"I": "E", "U": "E", "O": "A", "N": "X"} で 閉じ・半開き・開き の 3 枚に）
    cmap = cfg.get("map", {})
    for who, tr in tracks.items():
        C = sc.cast[who]
        out["tracks"][who] = {
            "mouth": "".join(enforce_hold([cmap.get(k, k) for k in tr["mouth"]], hold, tr["pin"])),
            "eyes": blink_track(who, frames, fps, C.get("eyes"), C.get("blink", True), T),
            "level": "".join(str(int(round(v * 9))) for v in levels[who]),
        }
        # ほかの差し替え（頬の赤み・汗など）: cast.<who>.tracks = {"cheek": {"default": "n", "keys": [["L8.start", "b"]]}}
        # "between": {"l": "L", ...} で、文字が替わる所に中割りの文字を "betweenFrames"（既定 2）コマ挟む（黒目の動き: gaze）
        for kind, K in C.get("tracks", {}).items():
            seq = key_track(frames, fps, K.get("keys"), K.get("default", "_"), T)
            out["tracks"][who][kind] = "".join(seq)
        # 気持ちの辞書（cast.<who>.mood・lines[].mood）: 目・口・頬・黒目の文字を替え、体の骨のキー（bones）を足す
        if moods and mood.used(sc, who):
            print(f"  {who} の気持ち:")
            for n in mood.apply(sc, who, out["tracks"][who], frames, fps, T, info["lines"], lead, key_track):
                print("    " + n)
        # 中割りの文字は、気持ちで替えたあとに挟む（気持ちで替わった黒目の向きにも中割りが入るように）
        for kind, K in C.get("tracks", {}).items():
            if K.get("between") and kind in out["tracks"][who]:
                seq = list(out["tracks"][who][kind])
                out["tracks"][who][kind] = "".join(between_track(seq, K["between"], K.get("betweenFrames", 2), K.get("default", "_")))
    sc.write_build("timesheet.json", out)
    print(f"  {frames} コマ → build/timesheet.json")
