"""声の響きから母音（あ・い・う・え・お）を見分ける見本を作る（python -m celkit vowels <live のフォルダ> [--src 場面 ...]）。

live（Gemini Live と話す）では、話す内容の文字が声より 0.1〜1.3 秒遅れて、ばらばらに届くので、口の形を文字から決められない。
そこで、届いた声の響き（10 ms ごとの MFCC）から母音を見分けて、口の形を選ぶ（live.json の "lipsync": {"mode": "vowel"}）。
見分ける見本は、同じ声の台詞から作る:
  台詞の文 → 音の並び（pyopenjtalk）→ 1 音ずつの時刻（pydomino）→ 母音の所の響きの、母音ごとの平均と散らばり。
見本は <live のフォルダ>/vowels.json に書く。player/live.js が同じ計算で、届いた声の 10 ms ごとに、いちばん近い母音を選ぶ。
ここの計算（features）と live.js の計算（Vowels）は同じにしておくこと（変えるときは両方）。

見本にする声: live.json の voice と同じ声の台詞を、--src の場面（書かなければ、live のフォルダと同じ所にある場面の全部）から集める。
  笑い声など、読みで口を決めない台詞（"lipsync": "level"）と心の声は使わない。
  <live のフォルダ>/rec/ に、live --record で残した返事の声（.wav）と文字（.txt）があれば、それも使う。
試した結果（Leda の台詞 15 本・約 30 秒。1 本ずつ外して、残りで作った見本で当てる）:
  10 ms ごとの母音の当たりは、5 つの母音で 8 割 3 分、口 3 枚（あ / い・え / う・お）で 8 割 6 分。
  外れは あ→お・う が多い。前後 20 ms の平均で選ぶと、少し当たりが増える（smooth）。あ に少し寄せると、さらに少し増える（bias）。
  口のコマで比べると（台詞 13 本。母音の口の正解は、音の時刻取りで決めた母音）、開いた口のコマの 6 割強が、正解と同じ口。
  本物の Gemini 4 Live の返事 2 本（live --record で残し、見本に入れずに当てた）では、5 つで 8 割 4 分、口 3 枚で 9 割。
  閉じ口（ま・ば・ぱ・ん）を 6 つ目に足すと、お の当たりが下がったので、閉じるのは声の大きさに任せる。
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np

from .util import SILENCE, read_json, read_sound, write_json

SR = 24000
P = {"sr": SR, "nfft": 512, "hop": 240, "bands": 24, "lo": 100.0, "hi": 7000.0, "ceps": 12, "pre": 0.97}
LABELS = "aiueo"


def _mel(f):
    return 2595 * np.log10(1 + f / 700)


def _imel(m):
    return 700 * (10 ** (m / 2595) - 1)


def fbank(p=P) -> np.ndarray:
    n = p["nfft"]
    pts = _imel(np.linspace(_mel(p["lo"]), _mel(p["hi"]), p["bands"] + 2))
    bins = pts / (p["sr"] / n)
    k = np.arange(n // 2 + 1)
    F = np.zeros((p["bands"], n // 2 + 1))
    for j in range(p["bands"]):
        lo, c, hi = bins[j], bins[j + 1], bins[j + 2]
        F[j] = np.clip(np.minimum((k - lo) / (c - lo), (hi - k) / (hi - c)), 0, None)
    return F


def dct(p=P) -> np.ndarray:
    nb, nc = p["bands"], p["ceps"]
    n = np.arange(nb)
    M = np.array([np.cos(np.pi * q * (n + 0.5) / nb) for q in range(1, nc + 1)]) * np.sqrt(2 / nb)
    return M   # c1〜c12（c0 = 声の大きさは使わない。大きさで母音が変わらないように）


def features(y: np.ndarray, p=P) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """24 kHz の声 → 10 ms ごと（窓の中心が hop の倍数）の MFCC（c1〜c12）・大きさ（dBFS）・時刻（秒）。"""
    y = y.astype(np.float64)
    y = np.append(y[:1], y[1:] - p["pre"] * y[:-1])
    n, hop = p["nfft"], p["hop"]
    win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
    F, D = fbank(p), dct(p)
    X, db, ts = [], [], []
    for c in range(0, len(y), hop):
        a = c - n // 2
        seg = np.zeros(n)
        lo, hi = max(0, a), min(len(y), a + n)
        if hi > lo:
            seg[lo - a:hi - a] = y[lo:hi]
        pw = np.abs(np.fft.rfft(seg * win)) ** 2
        X.append(D @ np.log(F @ pw + 1e-10))
        db.append(10 * np.log10((seg ** 2).mean() + 1e-12))
        ts.append(c / p["sr"])
    return np.array(X), np.array(db), np.array(ts)


def _read24(path: Path) -> np.ndarray:
    y, sr = read_sound(path, dtype="float32")
    if y.ndim > 1:
        y = y.mean(1)
    if sr != SR:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return y


def collect(live_dir: Path, voice: str, srcs: list[Path]) -> list[tuple[Path, str, str]]:
    """(声のファイル, 読み, どこから) の並び。同じ台詞の同じ声は 1 つにする。
    声を作ったあとで台本が変わった台詞は、文と声が合わないので使わない（番号だけで組にすると、別の台詞の文で見本を作ってしまう）"""
    from .scene import read_lines, spoken_text
    from .voice import bare
    out, seen = [], set()
    for s in srcs:
        f, lf = s / "scene.json", s / "build" / "lines.json"
        if not f.is_file():
            continue
        if lf.is_file():
            sc = read_json(f)
            rows = read_lines(lf, f"もう一度 python -m celkit voice {s} を動かしてください", ("i", "who", "wav"), part=True)["lines"]
        elif '"file"' in f.read_text(encoding="utf-8", errors="replace"):   # celkit voice をまだ動かしていなくても、用意した音（file）の台詞は使える
            sc = read_json(f)
            rows = [{"i": i, "who": L.get("who"), "wav": Path("..") / L["file"]} for i, L in enumerate(sc.get("lines") or []) if L.get("file")]
        else:
            continue
        cast, lines, old = sc.get("cast") or {}, sc.get("lines") or [], 0
        for x in rows:
            actor = cast.get(x["who"])
            if not isinstance(actor, dict) or (x.get("voice") or actor.get("voice")) != voice:
                continue
            line = lines[x["i"]] if x["i"] < len(lines) else None
            if line is None or any(k in x and line.get(k) != x[k] for k in ("who", "text")):
                old += 1
                continue
            if line.get("inner") or line.get("lipsync") == "level":
                continue
            wav = s / "build" / x["wav"]
            if not wav.is_file():
                continue
            text = spoken_text(line)
            key = (text, bare(wav.read_bytes()))
            if key in seen:
                continue
            seen.add(key)
            out.append((wav, text, s.name))
        if old:
            print(f"  ⚠ {s.name}: 声を作ったあとで台本が変わった台詞が {old} 本あります。文と声が合わないので、見本にしません（python -m celkit voice {s} を動かすと、使えるようになります）")
    rec = live_dir / "rec"
    for wav in sorted(rec.glob("*.wav")) if rec.is_dir() else []:
        t = wav.with_suffix(".txt")
        if t.is_file() and t.read_text(encoding="utf-8").strip():
            out.append((wav, t.read_text(encoding="utf-8").strip(), "rec"))
    return out


def run(live_dir: str, srcs: list[str] | None = None) -> None:
    from .lipsync import align, to_phonemes
    d = Path(live_dir).resolve()
    cfg = read_json(d / "live.json")
    voice = cfg.get("voice", "Leda")
    src = [Path(s).resolve() for s in srcs] if srcs else sorted(p for p in d.parent.iterdir() if p.is_dir() and p != d)
    items = collect(d, voice, src)
    if not items:
        raise SystemExit(f"声 {voice} の台詞が見つかりません。\n  探した場面: {'、'.join(str(s) for s in src[:6]) or 'なし'}{' ほか' if len(src) > 6 else ''}"
                         + ("" if srcs else f"（--src を書かないと、{d.name} と同じ所にあるフォルダを探します）")
                         + f"\n  cast.<人>.voice が {voice} で、台詞の声ができている場面が要ります。まだなら、先に python -m celkit voice <場面> を動かし、--src <場面> で渡してください")
    Xs, Ys, sec = [], [], 0.0
    for wav, text, where in items:
        # 文字起こしの「本当（ほんとう）」のような読みがなは外す（漢字の読みは pyopenjtalk が決める）
        text = re.sub(r"[（(][^）)]*[）)]", "", text)
        y = _read24(wav)
        X, db, ts = features(y)
        top = max(db, default=SILENCE - 1)
        if top < SILENCE:
            print(f"  ⚠ {where}: {text[:30]}: 声が入っていない（無音か、短すぎる）ので、見本にしません（{wav}）")
            continue
        segs = align(wav, to_phonemes(text))
        sec += len(y) / SR
        n0 = len(Ys)
        for x, l, t in zip(X, db, ts):
            for s, e, ph in segs:
                if ph in LABELS and s + 0.015 <= t < e - 0.015 and l > top - 30:
                    Xs.append(x); Ys.append(ph)
                    break
        print(f"  {where}: {text[:30]}（母音 {len(Ys) - n0} 個ぶん）")
    X, Y = np.array(Xs), np.array(Ys)
    cnt = {v: int((Y == v).sum()) for v in LABELS}
    if min(cnt.values()) < 10:
        raise SystemExit(f"母音の見本が少なすぎます（{cnt}）。台詞を足してください")
    mean = [X[Y == v].mean(0).round(5).tolist() for v in LABELS]
    var = [(X[Y == v].var(0) + 1e-3).round(5).tolist() for v in LABELS]
    # bias: 選ぶときに足す、母音ごとの下駄。あ に +1 で、あ→お・う の外れが 18% → 9% に減り、全体の当たりも少し増えた
    #   （お→あ は 22% → 29% に増える。あ の所でお の口になるほうが、お の所で あ の口になるより目立つので、あ に寄せる）
    out = {"voice": voice, **P, "labels": LABELS, "smooth": 0.02, "bias": [1.0, 0.0, 0.0, 0.0, 0.0], "mean": mean, "var": var, "counts": cnt,
           "lines": len(items), "seconds": round(sec, 1), "made": time.strftime("%Y-%m-%d"),
           "note": "celkit/vowels.py で作った、声の響きから母音を見分ける見本（MFCC c1〜c12 の、母音ごとの平均と散らばり）"}
    write_json(d / "vowels.json", out)
    print(f"  台詞 {len(items)} 本・{sec:.0f} 秒・母音 {cnt} → {d / 'vowels.json'}")
