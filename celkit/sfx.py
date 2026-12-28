"""効果音: コードで作る音（builtin:名前）と、場面フォルダの音声ファイルを、時刻どおりに声へ混ぜる。

scene.json での書き方:
  "fx":  [{"type": "flashes", ..., "sound": "builtin:shutter"}]   フラッシュごとにシャッター音
  "sfx": [{"t": "L5.end+1.2", "file": "builtin:drip", "gain": 0.9}] 好きな時刻に 1 つ
  "sfx": [{"t": 3, "file": "builtin:tunnel", "dur": 2.5}]          長さのある音（tunnel・hum）
  コードで作れる音: 下の SOUNDS
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf

from .util import is_num, sound_trouble

SR = 24000


# コードで作れる音（builtin:名前）。★ は dur（秒）で長さを決められる音
SOUNDS = {
    "shutter": "カメラのシャッター", "drip": "水がポタッ", "click": "カチッ", "rail": "線路のガタン", "tunnel": "トンネルのゴーッ★", "hum": "走る音・低い雑音★",
    "whoosh": "トンネルに入るときのボッ", "taiko": "大太鼓のドン", "taiko_light": "軽い太鼓", "wind": "弱い風★", "room": "部屋の静けさ★",
    "clock": "柱時計のコチ・コチ★", "tick": "コチ（高い）", "tock": "コチ（低い）", "kettle": "やかんのピー★", "cloth": "布がこすれる★",
    "rustle": "衣ずれ 1 回★", "breath": "寝息★", "swish": "小さなさっ",
    "step": "足音。地面を踏むタッ",
}


def sound_list() -> str:
    return "、".join(f"{k}（{v}）" for k, v in SOUNDS.items())


def check(files, scene_dir: Path, where: str = "") -> None:
    """使う音がみなあるかを、時間のかかる書き出しの前に見る（名前のまちがい・場所のまちがいを、まとめて知らせて止まる）。"""
    bad, seen = [], []
    for f in files:
        if f in seen:
            continue
        seen.append(f)
        if not isinstance(f, str) or not f.strip():
            bad.append(f"  {'(file がない音)' if f is None else json.dumps(f, ensure_ascii=False)}: file に、音の場所が書かれていません")
        elif f.startswith("builtin:"):
            if f.split(":", 1)[1] not in SOUNDS:
                bad.append(f"  {f}: 知らない効果音です")
        elif not (Path(scene_dir) / f).is_file():
            bad.append(f"  {f}: ありません（探した所: {(Path(scene_dir) / f).resolve()}）")
        else:
            why = sound_trouble(Path(scene_dir) / f)
            if why:
                bad.append(f"  {f}: {why}")
    if bad:
        raise SystemExit(f"{where}音が使えません:\n" + "\n".join(bad) + "\n  file は、場面のフォルダからの場所（例 sound/voice.wav）か、コードで作る音で書きます: "
                         + "、".join(f"builtin:{k}" for k in SOUNDS))


def check_list(ls, where: str, eg: str) -> None:
    """効果音の並び ls の書き方を、書き出す前に見る。where: どこの並びか、eg: 書き方の例"""
    if ls is not None and not isinstance(ls, list):
        raise SystemExit(f"{where} は、[{eg}, ...] のように [ ] の並びで書いてください（いまは {json.dumps(ls, ensure_ascii=False)}）")
    for i, s in enumerate(ls or [], 1):
        at = s.get("at") if isinstance(s, dict) else None
        if not (is_num(at) or isinstance(at, str) and at.strip()) or not isinstance(s.get("file"), str):
            raise SystemExit(f"{where} の {i} つ目は、{eg} のように書いてください（いまは {json.dumps(s, ensure_ascii=False)}）")


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / SR)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)


def _tick(r, f: float) -> np.ndarray:
    """柱時計のコチ 1 つ（0.06 秒）。f は音の高さ"""
    m = int(0.06 * SR)
    t = np.arange(m) / SR
    tick = np.sin(2 * np.pi * f * t) * _env(m, 0.0004, 0.004) + 0.5 * _lowpass(r.normal(0, 1, m), 5000) * _env(m, 0.0003, 0.003)
    tick += 0.5 * np.sin(2 * np.pi * f / 3.3 * t) * _env(m, 0.001, 0.015)  # 木の箱の響き
    return tick


def builtin(name: str, seed: int = 0, dur: float | None = None) -> np.ndarray:
    """コードで作る音。dur（秒）があれば、どの音もその長さで終わる（太鼓・足音など、長さの決まった音は、そこで切って 10 ms で絞る。のばしはしない）"""
    y = _made(name, seed, dur)
    n = int(dur * SR) if dur else len(y)
    if n < len(y):
        y, f = y[:n].copy(), min(n, SR // 100)
        y[n - f:] *= np.linspace(1, 0, f)
    return y


def _made(name: str, seed: int, dur: float | None) -> np.ndarray:
    r = np.random.default_rng(seed)
    if name == "rail":  # ガタン: 低い打撃と、金属の小さな音
        n = int(0.4 * SR)
        t = np.arange(n) / SR
        thump = np.sin(2 * np.pi * (55 + 30 * np.exp(-t * 30)) * t) * _env(n, 0.002, 0.07)
        clank = _lowpass(r.normal(0, 1, n), 2500) * _env(n, 0.001, 0.02)
        return 0.55 * thump + 0.35 * clank
    if name in ("taiko", "taiko_light"):  # ドン: 大太鼓（仮の音。胴の低い鳴りが下がりながら長く残る＋皮を打つ短い音）。taiko_light は軽い打ち
        big = name == "taiko"
        d = 1.6 if big else 0.9
        n = int(d * SR)
        t = np.arange(n) / SR
        f0 = (62 if big else 78) + (48 if big else 40) * np.exp(-t * 9)
        body = np.sin(2 * np.pi * np.cumsum(f0) / SR) * np.exp(-t * (2.6 if big else 4.5))
        over = np.sin(2 * np.pi * np.cumsum(f0 * 1.58) / SR) * np.exp(-t * 7) * 0.35
        slap = _lowpass(r.normal(0, 1, n), 900) * _env(n, 0.001, 0.035) * (1.3 if big else 0.9)
        room = _lowpass(r.normal(0, 1, n), 300) * np.exp(-t * 3.2) * 0.25
        y = body + over + slap + room
        y *= np.minimum(1, t / 0.002)
        return 0.85 * y / max(1e-6, float(np.abs(y).max())) * (1.0 if big else 0.7)
    if name in ("tunnel", "hum"):  # トンネルのゴーッ / 走る音（低い雑音）。dur 秒、出入りはゆっくり
        d = dur or (3.0 if name == "tunnel" else 10.0)
        n = int(d * SR)
        x = r.normal(0, 1, n)
        if name == "tunnel":
            y = _lowpass(x, 380) * 2.2 + _lowpass(x, 1500) * 0.35
            fade = int(min(0.35, d / 4) * SR)
        else:
            y = _lowpass(x, 160) * 1.6
            fade = int(min(1.0, d / 4) * SR)
        env = np.ones(n)
        env[:fade] = np.linspace(0, 1, fade) ** 1.5
        env[-fade:] = np.linspace(1, 0, fade) ** 1.5
        return 0.5 * y * env / (np.abs(y).max() + 1e-9)
    if name == "shutter":  # カシャッ: 短い雑音 2 つ
        n = int(0.16 * SR)
        y = np.zeros(n)
        for at, amp in ((0.0, 1.0), (0.055, 0.7)):
            m = int(0.035 * SR)
            burst = r.normal(0, 1, m) * _env(m, 0.0008, 0.008)
            burst = np.convolve(burst, np.ones(3) / 3, mode="same")
            a = int(at * SR)
            y[a : a + m] += amp * burst
        return 0.5 * y
    if name == "drip":  # ポタッ: 高い音が下がる
        n = int(0.35 * SR)
        t = np.arange(n) / SR
        f = 1900 * np.exp(-t * 18) + 650
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.05)
        # 小さな部屋の響き
        echo = np.zeros(n)
        for d, g in ((0.045, 0.35), (0.09, 0.18), (0.14, 0.08)):
            k = int(d * SR)
            echo[k:] += g * y[: n - k]
        return 0.6 * (y + echo)
    if name == "whoosh":  # ボッ: トンネルに入る・出るときの、空気が押される音（低い雑音が急に立ち上がって引く）
        n = int(0.9 * SR)
        t = np.arange(n) / SR
        x = r.normal(0, 1, n)
        y = _lowpass(x, 260) * 2.5 + _lowpass(x, 900) * 0.6
        env = np.minimum(1, t / 0.06) ** 2 * np.exp(-np.maximum(0, t - 0.06) / 0.25)
        thump = np.sin(2 * np.pi * 42 * t) * np.exp(-t / 0.12) * np.minimum(1, t / 0.01)
        y = y / (np.abs(y).max() + 1e-9) * env + 0.5 * thump
        return 0.7 * y / (np.abs(y).max() + 1e-9)
    if name == "click":
        n = int(0.03 * SR)
        return 0.6 * r.normal(0, 1, n) * _env(n, 0.0005, 0.004)
    if name in ("wind", "room"):  # 雪の夜の弱い風 / 部屋の静けさ（石油ストーブの小さなボー）。dur 秒
        d = dur or 10.0
        n = int(d * SR)
        t = np.arange(n) / SR
        x = r.normal(0, 1, n)
        if name == "wind":
            y = _lowpass(_lowpass(x, 420), 420)
            y = y / (np.abs(y).max() + 1e-9) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.13 * t + r.uniform(0, 6)))
            y *= 0.55
        else:
            # 石油ストーブの小さくやわらかい「ボー」。低い所（80〜400 Hz）だけの雑音を、ゆっくり少し大きく小さくする。
            # 前は 1 回だけの低い所どめで、サーという高い音と、いちばん低いゴーが残り、ずっと「ゴー」と聞こえた
            lo = x
            for _ in range(3):
                lo = _lowpass(lo, 400)
            y = lo - _lowpass(lo, 80)
            y *= 1 + 0.15 * np.sin(2 * np.pi * 0.11 * t + r.uniform(0, 6))
            y = 0.05 * y / (np.sqrt((y**2).mean()) + 1e-9)   # 大きさは RMS 0.05（-26 dBFS）。場面では gain で下げる
            for at in r.uniform(0, d, int(d * 0.3)):   # ときどき、ストーブの金属が鳴る小さな音
                m = int(0.012 * SR)
                a = int(at * SR)
                if a + m < n:
                    y[a : a + m] += r.uniform(0.01, 0.03) * _lowpass(r.normal(0, 1, m), 3000) * _env(m, 0.0003, 0.0025)
        fade = int(min(0.3, d / 4) * SR)
        y[:fade] *= np.linspace(0, 1, fade)
        y[-fade:] *= np.linspace(1, 0, fade)
        return y
    if name in ("tick", "tock"):  # 柱時計のコチ 1 つ（tick は高い音、tock は低い音）。振り子のゆれの端で鳴らす（scene.json の wave の ticks）
        return 0.3 * _tick(r, 2300 if name == "tick" else 1750)
    if name == "clock":  # 柱時計のコチ・コチ。dur 秒のあいだ 1 秒ごと、高い音と低い音を交互に（振り子が見えないとき用）
        d = dur or 4.0
        n = int(d * SR)
        y = np.zeros(n)
        for k in range(int(d)):
            tick = _tick(r, 2300 if k % 2 == 0 else 1750)
            a = int((k + 0.3) * SR)
            if a + len(tick) < n:
                y[a : a + len(tick)] += tick
        return 0.3 * y
    if name == "kettle":  # やかんのピー: 上がりながら鳴りはじめ、少しゆれて続き、すっと消える。dur 秒
        d = dur or 1.5
        n = int(d * SR)
        t = np.arange(n) / SR
        f = 1700 + 600 * (1 - np.exp(-t / 0.18)) + 18 * np.sin(2 * np.pi * 5.5 * t)
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.25 * np.sin(4 * np.pi * np.cumsum(f) / SR)
        breath = _lowpass(r.normal(0, 1, n), 4000) * 0.25
        env = np.minimum(1, t / 0.2) ** 2 * np.minimum(1, (d - t) / 0.35)
        return 0.32 * (tone + breath) * env
    if name in ("cloth", "rustle"):  # 布の音（巻く・衣ずれ）。cloth は dur 秒のあいだ何度かこすれる、rustle は 1 回
        d = dur or (1.2 if name == "cloth" else 0.45)
        n = int(d * SR)
        x = r.normal(0, 1, n)
        y = _lowpass(x, 3500) - _lowpass(x, 500)
        env = np.zeros(n)
        count = max(1, int(d / 0.4)) if name == "cloth" else 1
        for k in range(count):
            a = int((k * d / count + r.uniform(0, 0.08)) * SR)
            m = min(n - a, int(r.uniform(0.25, 0.4) * SR))
            if m > 0:
                env[a : a + m] = np.maximum(env[a : a + m], np.sin(np.linspace(0, np.pi, m)) ** 1.5 * r.uniform(0.6, 1.0))
        return 0.45 * y / (np.abs(y).max() + 1e-9) * env
    if name == "breath":  # 寝息「すー……」: 吸う（短く小さく）と吐く（長く）
        n = int((dur or 1.6) * SR)
        t = np.arange(n) / SR
        y = _lowpass(r.normal(0, 1, n), 1100) - 0.6 * _lowpass(r.normal(0, 1, n), 250)
        T = n / SR
        env = np.where(t < 0.45 * T, 0.45 * np.sin(np.pi * t / (0.45 * T)), np.clip(np.sin(np.pi * (t - 0.45 * T) / (0.55 * T)), 0, None) ** 1.2)
        return 0.35 * y / (np.abs(y).max() + 1e-9) * env
    if name == "swish":  # しっぽなどの小さなさっ
        n = int(0.3 * SR)
        t = np.arange(n) / SR
        x = _lowpass(r.normal(0, 1, n), 2200) - _lowpass(r.normal(0, 1, n), 400)
        return 0.3 * x / (np.abs(x).max() + 1e-9) * np.sin(np.pi * t / t[-1]) ** 2
    if name == "step":  # 足音: 低いトッ（かかと）と、短い土のザッ。seed で、1 歩ごとに少し変わる
        n = int(0.22 * SR)
        t = np.arange(n) / SR
        low = np.sin(2 * np.pi * np.cumsum(62 + 70 * np.exp(-t / 0.018) + 4 * (seed % 4)) / SR) * np.exp(-t / 0.032)
        x = r.normal(0, 1, n)
        tap = _lowpass(x, 1400) * np.exp(-t / 0.011)
        grit = (_lowpass(x, 5200) - _lowpass(x, 1600)) * np.minimum(1, t / 0.012) * np.exp(-t / (0.030 + 0.005 * (seed % 3)))
        y = 0.9 * low + 0.9 * tap / (np.abs(tap).max() + 1e-9) + 0.28 * grit / (np.abs(grit).max() + 1e-9)
        return 0.5 * np.minimum(1, t / 0.0015) * y / (np.abs(y).max() + 1e-9)
    raise SystemExit(f"知らない効果音です: builtin:{name}\n  使える音: {sound_list()}")


def load(src: str, scene_dir: Path, seed: int, dur: float | None = None) -> np.ndarray:
    if src.startswith("builtin:"):
        return builtin(src.split(":", 1)[1], seed, dur)
    y, sr = sf.read(scene_dir / src, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return y


def need_voice(scene_dir: Path) -> Path:
    """声を並べた音（build/voice.wav）が使えるかを確かめて、場所を返す"""
    v = scene_dir / "build" / "voice.wav"
    if not v.is_file():
        raise SystemExit(f"{v} がありません。先に python -m celkit voice {scene_dir} を動かしてください（台詞のない場面でも、長さを決めるために要ります）")
    why = sound_trouble(v)
    if why:                                            # 台詞ごとの声から、また作れる
        raise SystemExit(f"声を並べた音 {v} が、{why.split('（')[0]}。先に python -m celkit voice {scene_dir} を動かしてください（いまある台詞の声は、そのまま使います）")
    return v


def lost(t: float, end: float, sec: float, start: float = 0.0) -> str:
    """t 秒から鳴らす音（長さ sec 秒。ファイルの start 秒目から）が、end 秒の動画で 1 度も鳴らないなら、そのわけと直し方。鳴るなら \"\" """
    if sec <= 0:
        return f"start（{start:g} 秒目から）が音の終わりより後なので、鳴りません。start を小さくしてください" if start > 0 else "長さが 0 なので、鳴りません。音のファイルを確かめてください"
    if t > end - 1e-4:
        return f"動画（{end:.2f} 秒）が終わってから始まる（{t:.2f} 秒から）ので、1 度も鳴りません。尺を詰めたなら、始まりを早めるか、いらない音なら消してください"
    if t < -1e-4:
        return f"動画が始まる前（{t:.2f} 秒）に始まるので、鳴りません。始まりを 0 秒より後にしてください"
    return ""


def mix(scene_dir: Path, events: list[dict], out: Path) -> Path:
    v = need_voice(scene_dir)
    voice, sr = sf.read(v, dtype="float32")
    if sr != SR:                                       # 手で直した音は、ほかの速さのことがある
        from math import gcd
        from scipy.signal import resample_poly
        voice = resample_poly(voice, SR // gcd(sr, SR), sr // gcd(sr, SR))
    y = voice.astype(np.float64).copy()
    cache: dict = {}
    for i, e in enumerate(events):
        key = (e["file"], i % 4, e.get("dur"))  # 同じ音でも 4 通りの揺らぎ
        if key not in cache:
            cache[key] = load(e["file"], scene_dir, seed=i % 4, dur=e.get("dur"))
        s = cache[key] * float(e.get("gain", 1))
        a = int(e["t"] * SR)
        gone = lost(e["t"], len(y) / SR, len(s) / SR)
        if gone and e.get("own"):                      # own: 台本の sfx に書いた音（しずくやゆれに合わせて自動で置く音は、終わりの外へ出てもよい）
            print(f"  ⚠ sfx の音 {e['file']} は、{gone}")
        if gone or a >= len(y):
            continue
        b = min(len(y), a + len(s))
        y[a:b] += s[: b - a] if y.ndim == 1 else s[: b - a, None]
    peak = np.abs(y).max()
    if peak > 0.98:
        y *= 0.98 / peak
    sf.write(out, y.astype(np.float32), SR, subtype="PCM_16")
    return out
