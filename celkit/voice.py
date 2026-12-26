"""台詞ごとに声を作り（Gemini TTS か VOICEVOX）、前後の無音を詰めて、1 本の音声に並べる。

- 同じ台詞・声・口調なら作り直さない。どの台詞の声かの印は、声の WAV の終わりに付ける（ほかの道具は読み飛ばす）。一覧は build/voice/manifest.json。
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
import io
import json
import os
import struct
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

from . import mood
from .scene import Scene, subtitle_of
from .util import Before, file_sig, half, is_num, read_kept, read_sound, swap_in, write_json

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
    y, sr = read_sound(path, dtype="float32")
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


def same_file(sig: str | None, name: str, path: Path) -> bool:
    """印 sig の声が、用意した音 path を読んだものか（前の版の印は、名前・大きさ・時刻）"""
    st = path.stat()
    return sig in (file_sig(path), hashlib.sha1(json.dumps(["file", name, st.st_size, st.st_mtime_ns], ensure_ascii=False).encode()).hexdigest()[:12])


# どの台詞の声かの印は、WAV の終わりに 1 かたまり（"ckit"、12 文字）足して書く。
# 一覧（manifest.json）だけに書くと、声を入れかえてから一覧を書くまでに止まったとき、別の台詞の声を前の声と取りちがえる
_TAG = b"ckit" + struct.pack("<I", 12)


def bare(wav: bytes) -> bytes:
    """印を外した WAV（中の音が同じかを見るため）"""
    if wav[-20:-12] != _TAG:
        return wav
    return wav[:4] + struct.pack("<I", len(wav) - 28) + wav[8:-20]


def _tagged(wav: bytes, sig: str) -> bytes:
    wav = bare(wav)
    if wav[:4] != b"RIFF" or len(wav) % 2:         # WAV でない音を手で置いてあれば、そのまま（一覧で見る）
        return wav
    return wav[:4] + struct.pack("<I", len(wav) + 12) + wav[8:] + _TAG + sig.encode()


def _tag(w: Path) -> str | None:
    """WAV の中の印（なければ None）"""
    with w.open("rb") as f:
        f.seek(max(0, w.stat().st_size - 20))
        t = f.read()
    return t[8:].decode("ascii", "replace") if t[:8] == _TAG else None


def _sound(w: Path) -> bool:
    """音として、終わりまで読めるか（空・とちゅうで切れた・音でないファイルは False）"""
    try:
        if sf.info(w).frames < 1:
            return False
    except RuntimeError:
        return False
    with w.open("rb") as f:
        h = f.read(8)
    n = struct.unpack("<I", h[4:])[0] + 8              # WAV の頭に書いてある大きさ（流しながら書く道具は、とても大きい数を書く）
    return h[:4] != b"RIFF" or n <= w.stat().st_size or n > 2 ** 31 - 2 ** 20


def sound_sig(w: Path) -> str:
    """声の中身の印（どの台詞の声かの印は外して見る）。同じ長さの別の声に入れかわっても、分かるように"""
    return hashlib.sha1(bare(w.read_bytes())).hexdigest()[:12]


def made_by(sc: Scene, line: dict) -> tuple[Path | None, str | None, str]:
    """台詞の声を何から作るか: (用意した音, 口調, 印)。印が同じなら、同じ声"""
    actor = sc.cast[line["who"]]
    if line.get("file"):
        src = sc.dir / line["file"]
        return src, None, file_sig(src)
    if actor.get("engine") == "voicevox":
        style = {k: line.get(k, actor.get(k)) for k in VV_KEYS}
        what = ["voicevox", actor["speaker"], style, line["text"]]
    else:
        style = mood.voice_style(sc, line, actor)      # 台詞の style。なければ人の style ＋ 台詞の気持ち（mood）の口調
        what = [sc.data.get("ttsModel", DEFAULT_MODEL), actor["voice"], style, line["text"]]
    return None, style, hashlib.sha1(json.dumps(what, ensure_ascii=False).encode()).hexdigest()[:12]


def made_of(d: Path) -> dict[str, str]:
    """フォルダ d の声が、どの台詞の声か（ファイル名 → 印）。WAV の中の印で見る。印のない WAV（手で直した声・前の版で作った声）は manifest.json で見る。
    一覧がこわれていても、印のある声はそのまま使える。読めない声は、ないのと同じに扱う"""
    man = read_kept(d / "manifest.json")
    out = {w.name: _tag(w) or man.get(w.name) for w in sorted(d.glob("*.wav"))}
    return {n: s for n, s in out.items() if s and _sound(d / n)}


def run(scene_dir: str, force: bool = False, spare: Path | None = None, home: Path | None = None) -> None:
    """spare: ほかの声の控え（manifest.json のあるフォルダ）。 home: 作り直す前の声を写しておく所（既定は build/voice_before）。
    同じ台詞・声・口調の声が、いまの声か控えにあれば、作らずに使い回す（台詞を足して番号がずれたとき、文を前に戻したとき）"""
    sc = Scene(scene_dir)
    model = sc.data.get("ttsModel", DEFAULT_MODEL)
    vdir = sc.build / "voice"
    vdir.mkdir(exist_ok=True)
    man_path = vdir / "manifest.json"
    have = {n: s for n, s in made_of(vdir).items() if not n.startswith("_")}      # _ で始まるのは、とちゅうで止まったときの書きかけ（half）
    before, kept = Before(vdir, home or sc.build / "voice_before", "作り直す前の声"), {}

    lost = [w.name for w in sorted(vdir.glob("*.wav")) if not w.name.startswith("_") and not _tag(w)]
    if lost and man_path.is_file() and not read_kept(man_path) and not force:      # かってに作り直すと、手で直した声が使われず、お金もかかる
        raise SystemExit(f"声の一覧 {man_path} がこわれていて、印のない声（{'・'.join(lost)}）が、どの台詞の声か分かりません。\n"
                         "  その声を作り直してよければ、この一覧を消して、もう一度動かしてください（前の声は voice_before/ に写します。印のある声は、作り直しません）")

    plan = []
    for i, line in enumerate(sc.lines):
        for k, good, how in (("at", lambda v: v >= 0, "場面のはじめからの秒を、0 以上の数"), ("gap", lambda v: True, "前の台詞の終わりからの間（秒）を、数"), ("gain", lambda v: v >= 0, "音の大きさ（1 でそのまま）を、0 以上の数")):
            if k in line and not (is_num(line[k]) and good(line[k])):
                raise SystemExit(f"台詞 {i} の {k} は、{how}で書いてください（いまは {json.dumps(line[k], ensure_ascii=False)}）")
        who = line["who"]
        actor = sc.cast[who]
        if line.get("file") and not (sc.dir / line["file"]).is_file():
            raise SystemExit(f"台詞 {i} の音がありません: {(sc.dir / line['file']).resolve()}（file は、場面のフォルダからの場所で書きます）")
        src, style, sig = made_by(sc, line)
        if src:
            read_sound(src, f"台詞 {i} の file が、", frames=1)
        wav = vdir / f"{i:02d}_{who}.wav"
        plan.append((i, line, actor, src, style, sig, wav,
                     force or not (same_file(have.get(wav.name), line["file"], src) if src else have.get(wav.name) == sig)))
    need = {sig for *_, sig, _, make in plan if make}
    pool = {} if force else {s: (d / n).read_bytes() for d in [*sorted(before.home.glob("*")), spare, vdir] if d and d.is_dir()   # 同じ印の声がいくつもあれば、あとのフォルダの声
                             for n, s in made_of(d).items() if s in need}

    out_lines = []
    t = 0.0      # 直前の台詞の終わり（"at" のない台詞は、ここから gap あけて置く）
    last = 0.0   # いちばん遅く終わる台詞の終わり（全体の長さはここから決める）
    for i, line, actor, src, style, sig, wav, make in plan:
        who = line["who"]
        if make:
            how = "前の声を使う" if sig in pool else "音を読む" if src else "声を作る"
            print(f"  {how} {wav.name}: {line['text']}" + (f"（{line['file']}）" if src else ""))
            new = pool.get(sig)
            if new is None:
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
                buf = io.BytesIO()
                sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
                new = buf.getvalue()
            if wav.is_file() and bare(wav.read_bytes()) != bare(new):
                before.keep(wav)
                if wav.name in have:
                    kept[wav.name] = have[wav.name]
                    write_json(before.dir / "manifest.json", kept)
            half(wav).write_bytes(_tagged(new, sig))
            swap_in(half(wav), wav)
            have[wav.name] = sig
            write_json(man_path, have)
        have[wav.name] = sig
        y, sr = sf.read(wav, dtype="float32")
        dur = len(y) / sr
        start = float(line["at"]) if "at" in line else t + float(line.get("gap", 0.5))
        if start < 0:
            raise SystemExit(f"台詞 {i} が、場面のはじめより前から始まります（{start:.2f} 秒）。gap を大きくするか、at で時刻を決めてください")
        L = {"i": i, "who": who, "text": line["text"], "wav": f"voice/{wav.name}",
             "start": round(start, 3), "end": round(start + dur, 3), "gain": float(line.get("gain", 1.0)),
             "from": sig, "sound": sound_sig(wav)}     # 何から作った声か・声の中身（口の動きや台本が、いまの声と合っているかを見る）
        if not src and actor.get("voice"):             # だれの声で作ったか（vowels が、同じ声の台詞を集める）
            L["voice"] = actor["voice"]
        if line.get("inner"):
            L["inner"] = True
        if subtitle_of(line) is not None:
            L["subtitle"] = subtitle_of(line)
        out_lines.append(L)
        t = start + dur
        last = max(last, t)

    if read_kept(man_path) != have:                    # 前にとちゅうで止まって、一覧だけが古い・こわれているとき
        write_json(man_path, have)
    total = last + float(sc.data.get("tail", 2.0))
    put = []
    for L in out_lines:
        y, sr = sf.read(sc.build / L["wav"], dtype="float32")
        if sr != SR:
            raise SystemExit(f"{L['wav']} の速さ {sr} が {SR} ではありません")
        put.append((int(L["start"] * SR), y * L["gain"]))
    # 台詞は、一覧に書いた時刻（1/1000 秒まで）に置く。丸めたぶんだけ終わりがのびることがあるので、長さは、置いた声の終わりまで取る
    mix = np.zeros(max([int(total * SR) + 1] + [a + len(y) for a, y in put]), dtype=np.float32)
    for a, y in put:
        mix[a : a + len(y)] += y
    peak = np.abs(mix).max()
    if peak > 0.98:
        mix *= 0.98 / peak
    sf.write(half(sc.build / "voice.wav"), mix, SR, subtype="PCM_16")
    swap_in(half(sc.build / "voice.wav"), sc.build / "voice.wav")
    sc.write_build("lines.json", {"duration": round(total, 3), "lines": out_lines})
    print(f"  {len(out_lines)} 本の台詞、全体 {total:.2f} 秒 → build/voice.wav, build/lines.json")
