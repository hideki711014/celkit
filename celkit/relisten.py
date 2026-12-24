"""返事の声を手元の whisper（faster-whisper）で聞き直して、Gemini Live の文字起こしで抜けた字を足す。

gemini-4-live の文字起こし（output_audio_transcription）は、ときどき字が抜けた。ある返事では、
声は「誇りに思って」と言っているのに、文字は「誇に思って」だった（whisper large-v3 で聞き直すと「誇りに」）。
返事の文字は、口の時刻取り（閉じ口。celkit/livealign.py）と、rec/ に残す返事の文（python -m celkit vowels の見本の答え）に使う。
そこで、返事が終わったら声を聞き直し、抜けた字だけを足す。

足すのは、Gemini の文の字と字のあいだに「挟まる」仮名 1〜2 字だけ:
  - 前後それぞれ 2 字以上が、Gemini の文と whisper の文で同じ（句読点と空白は比べない）
  - whisper がその字に 0.6 以上の自信を持っている
漢字とかなの書き分け（じつは・実は）、句読点、言い換え、文の頭とおしまいの足し字は、Gemini の文のままにする
（whisper も聞き違える。声の聞き比べで「口パク」を「口箔」と書いた）。

live.json の "relisten": {"model": "large-v3", "device": "cuda"} で使う（書かなければ使わない。false でも使わない）。
faster-whisper が要る（python -m pip install faster-whisper）。large-v3 は、はじめに 3 GB ほど落とす。
"""
from __future__ import annotations

import difflib
import tempfile
import threading
import time
import wave
from pathlib import Path

SKIP = set(" 　、。，．,.！？!?…‥「」『』（）()〜~―・\"'")
MIN_P = 0.6
ANCHOR = 2


def is_kana(c: str) -> bool:
    return "ぁ" <= c <= "ゖ" or "ァ" <= c <= "ヺ" or c == "ー"


def fix_text(gem: str, heard: list[tuple[str, float]]) -> tuple[str, list[dict]]:
    """Gemini の文 gem に、whisper の文 heard（[(字, 自信), ...]）にだけある「挟まる仮名」を足す。(直した文, 足した所) を返す。"""
    gi = [i for i, c in enumerate(gem) if c not in SKIP]
    g = "".join(gem[i] for i in gi)
    hw = [(c, p) for c, p in heard if c not in SKIP]
    h = "".join(c for c, _ in hw)
    ops = difflib.SequenceMatcher(None, g, h, autojunk=False).get_opcodes()
    adds = []
    for n, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag != "insert":
            continue
        s = h[j1:j2]
        if not (1 <= len(s) <= 2 and all(is_kana(c) for c in s)):
            continue
        if not (0 < n < len(ops) - 1):
            continue
        a, b = ops[n - 1], ops[n + 1]
        if a[0] != "equal" or b[0] != "equal" or a[2] - a[1] < ANCHOR or b[2] - b[1] < ANCHOR:
            continue
        p = min(q for _, q in hw[j1:j2])
        if p < MIN_P:
            continue
        pos = gi[i1 - 1] + 1   # Gemini の文で、前の字のすぐうしろ
        adds.append({"pos": pos, "add": s, "p": round(p, 2),
                     "near": gem[max(0, pos - 4):pos] + "［" + s + "］" + gem[pos:pos + 4]})
    out = gem
    for x in sorted(adds, key=lambda x: -x["pos"]):
        out = out[:x["pos"]] + x["add"] + out[x["pos"]:]
    return out, adds


class Relisten:
    """whisper のモデルを 1 つ読みこんでおき、返事の声（16 bit・24 kHz）を聞き直す。読みこみは load()（別の糸で呼ぶ）。"""

    def __init__(self, cfg: dict):
        self.model_name = cfg.get("model", "large-v3")
        self.device = cfg.get("device", "cuda")
        self.compute = cfg.get("computeType", "float16" if self.device == "cuda" else "int8")
        self.language = cfg.get("language", "ja")
        self.m = None
        self.ok = False
        self.lock = threading.Lock()   # 返事が続けて終わっても、1 つずつ聞く
        self.dir = Path(tempfile.mkdtemp(prefix="celkit_relisten_"))

    def load(self) -> str:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return "faster-whisper がありません（python -m pip install faster-whisper）。聞き直さずに進めます"
        t0 = time.time()
        try:
            self.m = WhisperModel(self.model_name, device=self.device, compute_type=self.compute)
        except Exception as e:   # GPU が使えないなど
            return f"whisper {self.model_name} を読みこめませんでした（{e}）。聞き直さずに進めます"
        self.ok = True
        return f"返事の声を whisper {self.model_name}（{self.device}）で聞き直して、文字起こしで抜けた字を足します（読みこみ {time.time() - t0:.1f} 秒）"

    def hear(self, pcm: bytes, sr: int = 24000) -> list[tuple[str, float]]:
        w = self.dir / "turn.wav"
        with wave.open(str(w), "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
            f.writeframes(pcm)
        segs, _ = self.m.transcribe(str(w), language=self.language, word_timestamps=True, beam_size=5,
                                    condition_on_previous_text=False)
        out = []
        for s in segs:
            for wd in s.words or []:
                for c in wd.word.strip():
                    out.append((c, float(wd.probability)))
        return out

    def fix(self, pcm: bytes, text: str) -> tuple[str, list[dict], str, float]:
        """(直した文, 足した所, whisper の文, かかった秒)"""
        t0 = time.time()
        with self.lock:
            heard = self.hear(pcm)
        fixed, adds = fix_text(text, heard)
        return fixed, adds, "".join(c for c, _ in heard), time.time() - t0
