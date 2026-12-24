"""その場で動かすとき（celkit live）の、文字からの時刻取り。

台詞の口パク（lipsync）と同じく、文字起こし → 音の並び（pyopenjtalk）→ 1 音ずつの時刻（pydomino）を取る。
ただし、返事の声と文字は少しずつ届くので、届いた所までで何度も取り直す。gemini-4-live で測ると（4 回の返事）:
  - 声は、話す速さとほぼ同じ速さで届く（鳴らす所より最大 1.0〜1.4 秒先まで）。
  - 文字起こしは、その字の声より 0.5〜1.0 秒先に届く。
  - 返事の頭の声を 1 秒遅らせて鳴らす（live.json の voiceDelay）と、閉じ口（m b p っ ん）は 26 か所すべて、鳴る 0.67 秒以上前に決まった。
届いた文字は届いた声より先まであるので、そのまま合わせると、残りの字が声の終わりに押しこめられ、0.4〜1 秒ずれた。
そこで、届いた声のうしろに 2 秒のほぼ無音を足して合わせる（まだ届いていない字は、足した無音に入る）。こうすると、
届いた声の所の時刻は、全部が届いてから取った時刻と 0.02 秒以内で合った。ただし、次の所は、まだ届いていない字が入りうるので使わない:
  - 届いた声の終わりの 0.1 秒と、声の終わりが話の切れ目（静か）なら、そのあと（声のあるいちばん後ろ − 0.03 秒より後）
  - 0.035 秒以下の音が 3 つ続く所から後（押しこめられた印。ふつうの話し声にはなく、笑い声にだけあった）
  - 文字が声より先に尽きた（文字起こしが途中で切れた返事があった）ときは、文字の最後の音の 0.25 秒前より後
使ってよい所（trust 秒）より後ろは、ページが声の響きで口を決める（今までどおり）。

python -m celkit.livealign … 1 行 1 つの JSON を読み、1 行 1 つの JSON を返す（celkit live が、pyopenjtalk の入った python で動かす）:
  入: {"id": 1, "wav": "届いた声の wav", "text": "届いた文字", "final": false}
  出: {"id": 1, "segs": [[始め, 終わり, 音], ...], "trust": 秒, "ms": かかった時間} または {"id": 1, "error": "…"}
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

PAD = 2.0          # 届いた声のうしろに足す、ほぼ無音の長さ（秒）
LEAD_CAP = 1.2     # 届いた声より先の字は、この秒数ぶんまで（1 秒 16 音で数える）。先の字が多すぎると、声の所に押しこめられた
RATE_CAP = 16
SQUEEZE = 0.035    # これ以下の長さの音が 3 つ続いたら、押しこめられた印
READING = re.compile(r"（[ぁ-ゖー]+）|\([ぁ-ゖー]+\)")   # 文字起こしに付く読みがな（本当（ほんとう）に）


def speech_end(y: np.ndarray, sr: int) -> float:
    """声のあるいちばん後ろ（秒）。10 ms ごとの大きさが、いちばん大きい所 − 24 dB（-36 dBFS より下にはしない）を超える所。
    話の切れ目の息の音（-38〜-50 dBFS）は声に数えない"""
    h = sr // 100
    n = len(y) // h
    if not n:
        return 0.0
    db = 10 * np.log10((y[: n * h].reshape(n, h).astype(np.float64) ** 2).mean(1) + 1e-12)
    idx = np.nonzero(db > max(db.max() - 24, -36))[0]
    return float(idx[-1] + 1) / 100 if len(idx) else 0.0


def partial(wav: Path, text: str, final: bool = False, rng=np.random.default_rng(0)) -> tuple[list, float]:
    from .lipsync import align, to_phonemes

    y, sr = sf.read(str(wav), dtype="float32")
    if y.ndim > 1:
        y = y.mean(1)
    rec = len(y) / sr
    text = READING.sub("", text)
    ph = to_phonemes(text)
    if not final:   # 届いた声より先の字を、LEAD_CAP 秒ぶんまでにする
        cap, k = int((rec + LEAD_CAP) * RATE_CAP), 0
        for j, p in enumerate(ph):
            if p != "pau":
                k += 1
                if k > cap:
                    ph = ph[:j] + ["pau"]
                    break
    if len(ph) < 3:
        return [], 0.0
    pad = (rng.standard_normal(int(sr * PAD)) * 1e-4).astype("float32")   # ほぼ無音（-80 dBFS ほど）
    with tempfile.TemporaryDirectory() as td:
        w = Path(td) / "pad.wav"
        sf.write(w, np.concatenate([y, pad]), sr, subtype="PCM_16")
        segs = align(w, ph)
    se = speech_end(y, sr)
    last = max((e for s, e, p in segs if p != "pau"), default=0.0)
    trust = rec if final else min(rec - 0.10, se - 0.03)
    if last < se - 0.15:   # 文字が声より先に尽きた
        trust = min(trust, last - 0.25)
    run = 0
    for s, e, p in segs:
        if p != "pau" and e - s <= SQUEEZE + 1e-6:
            run += 1
            if run == 1:
                r0 = s
            if run == 3:
                trust = min(trust, r0)
                break
        else:
            run = 0
    segs = [(round(s, 3), round(e, 3), p) for s, e, p in segs if s < rec]
    return segs, round(max(0.0, trust), 3)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        q = {}
        try:
            q = json.loads(line)
            t0 = time.perf_counter()
            segs, trust = partial(Path(q["wav"]), q.get("text", ""), bool(q.get("final")))
            out = {"id": q.get("id"), "segs": segs, "trust": trust, "ms": round((time.perf_counter() - t0) * 1000)}
        except SystemExit as e:   # pyopenjtalk がない・domino.exe が失敗した など
            out = {"id": q.get("id"), "error": str(e)}
        except Exception as e:   # noqa: BLE001
            out = {"id": q.get("id"), "error": f"{type(e).__name__}: {e}"}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
