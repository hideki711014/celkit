"""台詞ごとに声を作り（Gemini TTS か VOICEVOX）、前後の無音を詰めて、1 本の音声に並べる。

- 同じ台詞・声・口調なら作り直さない（build/voice/manifest.json で覚える）。
- 声の作り方は cast ごとに選ぶ:
    Gemini TTS（既定）: {"voice": "Sulafat", "style": "口調の指示"}（台詞ごとに "style" で上書きできる）
    VOICEVOX: {"engine": "voicevox", "speaker": 53, "speed": 0.9, "pitch": 0, "intonation": 1.1, "volume": 1,
               "credit": "VOICEVOX:麒ヶ島宗麟"}（speed などは台詞ごとに上書きできる。この PC で VOICEVOX を起動しておく。
               既定の場所は http://127.0.0.1:50021、cast の "url" で変えられる。作った声を出すときは credit を書く決まり）
  Gemini の声は、口調の指示（style）を英語で書くと、日本語でも少し外国の人のように聞こえることがある。
  口調の指示は日本語で書く。VOICEVOX はイントネーションを直す前提の品質。
- 台詞の置き場所: "at"（秒）があればそこ、なければ前の台詞の終わり＋"gap"（既定 0.5 秒）。
- "gain" で台詞の音量を変えられる（トンネルの音にかき消される台詞など）。口はふつうに動く。
- "file": "audio/xxx.wav" は、声を作らずに用意した音（ほかで作った効果音など。場面のフォルダーから見た場所）を使う。
  猫の鳴き声は、TTS で鳴かせると人がまねた声になる。効果音を作る AI（fal の ElevenLabs Sound Effects）で作った
  本物らしい鳴き声のほうがよい。字幕や口の動きは、ふつうの台詞と同じ。
- "inner": true は心の声（声に出さないひとりごと）。口は動かさず、字幕は（ ）でくくる（"subtitle" があればそれ）。
  動物の台詞を「鳴き声（ふつうの台詞）＋心の声」に分けると、まわりの人には鳴き声しか聞こえていないことが伝わる。
出力: build/voice/NN_who.wav, build/lines.json, build/voice.wav
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

from . import mood
from .scene import Scene
from .util import Before, half, write_json

API = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
SR = 24000


def _find_audio(obj):
    """返ってきた JSON の中から音声の base64 を探す（形が変わっても拾えるように）。"""
    if isinstance(obj, dict):
        mime = str(obj.get("mime_type") or obj.get("mimeType") or "")
        if "data" in obj and isinstance(obj["data"], str) and (mime.startswith("audio") or obj.get("type") == "audio"):
            return obj["data"], mime
        for v in obj.values():
            r = _find_audio(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_audio(v)
            if r:
                return r
    return None


def tts(text: str, voice: str, style: str | None, model: str) -> tuple[np.ndarray, int]:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY が設定されていません（Gemini で声を作るには鍵が要り、お金がかかります）。\n"
                         "  鍵なしで作るには、VOICEVOX（cast.<人> に \"engine\": \"voicevox\"）か、用意した音（台詞に \"file\": \"voice/1.wav\"）を使います")
    block = {"type": "text", "text": text}
    if style:
        block["annotations"] = [{"type": "speech_metadata", "style": style}]
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [block]}],
        "response_format": {"type": "audio", "mime_type": "audio/wav", "sample_rate": SR},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"TTS の呼び出しに失敗: {e.code} {e.read().decode(errors='replace')[:800]}")
    found = _find_audio(res)
    if not found:
        raise SystemExit("返事に音声が見つかりません: " + json.dumps(res, ensure_ascii=False)[:800])
    raw = base64.b64decode(found[0])
    if raw[:4] == b"RIFF":
        import io
        y, sr = sf.read(io.BytesIO(raw), dtype="float32")
    else:  # ヘッダーなしの 16bit PCM
        y, sr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, SR
    if y.ndim > 1:
        y = y.mean(axis=1)
    return y, sr


VV_URL = "http://127.0.0.1:50021"
VV_KEYS = {"speed": "speedScale", "pitch": "pitchScale", "intonation": "intonationScale", "volume": "volumeScale"}


def voicevox(text: str, actor: dict, line: dict) -> tuple[np.ndarray, int]:
    """VOICEVOX（ローカルのエンジン）で読む。speed / pitch / intonation / volume は台詞の値が先。"""
    import io
    import urllib.parse
    url = actor.get("url", VV_URL)
    spk = actor["speaker"]
    try:
        q = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"{url}/audio_query?" + urllib.parse.urlencode({"text": text, "speaker": spk}), method="POST"), timeout=60).read())
    except OSError as e:
        raise SystemExit(f"VOICEVOX につながりません（{url}）。VOICEVOX を起動してから、もう一度: {e}")
    for k, qk in VV_KEYS.items():
        if k in line or k in actor:
            q[qk] = float(line.get(k, actor.get(k)))
    q.update(outputSamplingRate=SR, prePhonemeLength=0.05, postPhonemeLength=0.1)
    w = urllib.request.urlopen(urllib.request.Request(
        f"{url}/synthesis?speaker={spk}", data=json.dumps(q).encode(), method="POST",
        headers={"Content-Type": "application/json"}), timeout=120).read()
    y, sr = sf.read(io.BytesIO(w), dtype="float32")
    return (y.mean(axis=1) if y.ndim > 1 else y), sr


def trim(y: np.ndarray, sr: int, db: float = -45.0, pad: float = 0.04) -> np.ndarray:
    """前後の無音を切る（少しだけ余白を残す）。"""
    win = max(1, int(sr * 0.01))
    n = len(y) // win
    if n == 0:
        return y
    rms = np.sqrt((y[: n * win].reshape(n, win) ** 2).mean(axis=1) + 1e-12)
    loud = np.where(20 * np.log10(rms / (np.abs(y).max() + 1e-9)) > db)[0]
    if len(loud) == 0:
        return y
    a = max(0, loud[0] * win - int(pad * sr))
    b = min(len(y), (loud[-1] + 1) * win + int(pad * sr))
    return y[a:b]


def load_file(path: Path) -> tuple[np.ndarray, int]:
    """用意した音を読む（1 ch にして、SR に合わせる）。"""
    y, sr = sf.read(str(path), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        try:
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(sr, SR)
            y = resample_poly(y, SR // g, sr // g).astype(np.float32)
        except ImportError:
            y = np.interp(np.arange(int(len(y) * SR / sr)) * sr / SR, np.arange(len(y)), y).astype(np.float32)
        sr = SR
    return y, sr


def file_sig(name: str, path: Path) -> str:
    """用意した音の印。名前・大きさ・時刻が変わったら、読み直す（秒に丸めると、同じ秒に入れかえた同じ大きさの音に気づかない）"""
    st = path.stat()
    return hashlib.sha1(json.dumps(["file", name, st.st_size, st.st_mtime_ns], ensure_ascii=False).encode()).hexdigest()[:12]


def _voices(folders) -> dict[str, Path]:
    """フォルダにある声（manifest.json の印 → 音のファイル）。同じ印の声がいくつもあれば、あとのフォルダの声"""
    out = {}
    for d in folders:
        if d and (d / "manifest.json").is_file():
            out.update({s: d / n for n, s in json.loads((d / "manifest.json").read_text(encoding="utf-8")).items() if (d / n).is_file()})
    return out


def run(scene_dir: str, force: bool = False, spare: Path | None = None, home: Path | None = None) -> None:
    """spare: ほかの声の控え（manifest.json のあるフォルダ）。 home: 作り直す前の声を写しておく所（既定は build/voice_before）。
    同じ台詞・声・口調の声が、いまの声か控えにあれば、作らずに使い回す（台詞を足して番号がずれたとき、文を前に戻したとき）"""
    sc = Scene(scene_dir)
    model = sc.data.get("ttsModel", DEFAULT_MODEL)
    vdir = sc.build / "voice"
    vdir.mkdir(exist_ok=True)
    man_path = vdir / "manifest.json"
    manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}

    before, kept = Before(vdir, home or sc.build / "voice_before", "作り直す前の声"), {}

    plan = []
    for i, line in enumerate(sc.lines):
        who = line["who"]
        actor = sc.cast[who]
        vv = actor.get("engine") == "voicevox"
        src = sc.dir / line["file"] if line.get("file") else None
        if src:
            if not src.exists():
                raise SystemExit(f"台詞 {i} の音がありません: {src.resolve()}（file は、場面のフォルダからの場所で書きます）")
        elif vv:
            style = {k: line.get(k, actor.get(k)) for k in VV_KEYS}
            sig_src = ["voicevox", actor["speaker"], style, line["text"]]
        else:
            style = mood.voice_style(sc, line, actor)   # 台詞の style。なければ人の style ＋ 台詞の気持ち（mood）の口調
            sig_src = [model, actor["voice"], style, line["text"]]
        sig = file_sig(line["file"], src) if src else hashlib.sha1(json.dumps(sig_src, ensure_ascii=False).encode()).hexdigest()[:12]
        wav = vdir / f"{i:02d}_{who}.wav"
        plan.append((i, line, actor, src, None if src else style, sig, wav, force or manifest.get(wav.name) != sig or not wav.exists()))
    pool = {} if force else {s: p.read_bytes() for s, p in _voices([*sorted(before.home.glob("*")), spare, vdir]).items()
                             if any(s == sig and make for *_, sig, _, make in plan)}

    out_lines = []
    t = 0.0      # 直前の台詞の終わり（"at" のない台詞は、ここから gap あけて置く）
    last = 0.0   # いちばん遅く終わる台詞の終わり（全体の長さはここから決める）
    for i, line, actor, src, style, sig, wav, make in plan:
        who = line["who"]
        if make:
            how = "前の声を使う" if sig in pool else "音を読む" if src else "声を作る"
            print(f"  {how} {wav.name}: {line['text']}" + (f"（{line['file']}）" if src else ""))
            if sig in pool:
                half(wav).write_bytes(pool[sig])
            else:
                if src:
                    y, sr = load_file(src)
                else:
                    y, sr = voicevox(line["text"], actor, line) if actor.get("engine") == "voicevox" else tts(line["text"], actor["voice"], style, model)
                y = trim(y, sr)
                if src:  # 用意した音は切り口でぷつっと鳴らないよう、前後を 8 ms でなめらかに
                    f = min(len(y) // 2, int(sr * 0.008))
                    if f > 0:
                        ramp = np.linspace(0, 1, f, dtype=np.float32)
                        y[:f] *= ramp
                        y[-f:] *= ramp[::-1]
                sf.write(half(wav), y, sr, subtype="PCM_16")
            before.put(half(wav), wav)
            if before.names and before.names[-1].name == wav.name and wav.name in manifest:
                kept[wav.name] = manifest[wav.name]
                write_json(before.dir / "manifest.json", kept)
            manifest[wav.name] = sig
            write_json(man_path, manifest)
        y, sr = sf.read(wav, dtype="float32")
        dur = len(y) / sr
        start = float(line["at"]) if "at" in line else t + float(line.get("gap", 0.5))
        L = {"i": i, "who": who, "text": line["text"], "wav": f"voice/{wav.name}",
             "start": round(start, 3), "end": round(start + dur, 3), "gain": float(line.get("gain", 1.0))}
        if line.get("inner"):
            L["inner"] = True
        if "subtitle" in line:
            L["subtitle"] = line["subtitle"]
        elif line.get("inner"):
            L["subtitle"] = "（" + line["text"].rstrip("。") + "）"
        out_lines.append(L)
        t = start + dur
        last = max(last, t)

    total = last + float(sc.data.get("tail", 2.0))
    mix = np.zeros(int(total * SR) + 1, dtype=np.float32)
    for L in out_lines:
        y, sr = sf.read(sc.build / L["wav"], dtype="float32")
        if sr != SR:
            raise SystemExit(f"{L['wav']} の速さ {sr} が {SR} ではありません")
        a = int(L["start"] * SR)
        mix[a : a + len(y)] += y * L["gain"]
    peak = np.abs(mix).max()
    if peak > 0.98:
        mix *= 0.98 / peak
    sf.write(sc.build / "voice.wav", mix, SR, subtype="PCM_16")
    sc.write_build("lines.json", {"duration": round(total, 3), "lines": out_lines})
    print(f"  {len(out_lines)} 本の台詞、全体 {total:.2f} 秒 → build/voice.wav, build/lines.json")
