"""まとめて録った（作った）声を、台詞ごとの秒に分ける（`celkit voicecut <音のファイル>`）

決めたコマに台詞を 1 つずつ置くための下ごしらえ。動画に合わせて声を作るサービスでも、声のない所の間は向こうが決めるので、
そのままでは絵とずれる。台詞ごとに切り、`celkit film` や `celkit previz --edit` の sfx で、声の立ち上がりをコマに合わせて置き直す
（"align": "voice"。速さは変えない）。

- 声の鳴っている所を探して、台詞ごとの始まりと終わりの秒を出す（間が 0.1 秒より短い所はつなげる。--gap で変える）。
- 動画（mp4 など）を渡すと、先に音だけを取り出す → <名前>_audio.wav。
- 音のファイルの横に <名前>_lines.json を書く。中身は、そのまま sfx に貼れる形（at だけを、置くコマに直す）。
- --split: 声と、ほかの音（効果音・音楽）がまざった音から、先に声だけを抜き出す → <名前>_voice.wav（声）と <名前>_rest.wav（ほか）。
  Demucs を使う。celkit には入っていないので、使う人が自分で入れる（pip install demucs）。初めて使うときに、学習済みのモデルをダウンロードする。
  Demucs のコードは MIT ライセンスだが、モデルのライセンスは、配り元が「はっきりしない」と書いている（学習に使った曲に、研究用だけのものがある）。
  仕事で使うときは、配り元（https://github.com/adefossez/demucs）で確かめる。声だけを抜き出せる、ほかの道具を使ってもよい。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .util import Before, half, read_sound

HOP = 0.01        # 秒


def spoken(y: np.ndarray, sr: int, gap: float = 0.1, floor_db: float = -28.0, shortest: float = 0.08) -> list[tuple[float, float]]:
    """声の鳴っている所 [(始まりの秒, 終わりの秒), ...]。floor_db は、いちばん大きい所からの大きさ。前後に少し余白を付ける"""
    m = y.mean(1) if y.ndim == 2 else y
    w = max(1, round(sr * HOP))
    n = len(m) // w
    if not n:
        return []
    r = np.sqrt((m[: n * w].reshape(n, w) ** 2).mean(1))
    r = np.convolve(r, np.ones(3) / 3, mode="same")
    if r.max() <= 0:
        return []
    on = r > r.max() * 10 ** (floor_db / 20)
    segs, k = [], 0
    while k < n:
        if on[k]:
            e = k
            while e < n and on[e]:
                e += 1
            if segs and (k - segs[-1][1]) * HOP < gap:
                segs[-1][1] = e
            else:
                segs.append([k, e])
            k = e
        else:
            k += 1
    segs = [s for s in segs if (s[1] - s[0]) * HOP >= shortest]
    out = []
    for i, (a, b) in enumerate(segs):                 # 余白は、となりの台詞との間の半分まで
        pre = min(0.04, (a - segs[i - 1][1]) * HOP / 2) if i else 0.04
        post = min(0.08, (segs[i + 1][0] - b) * HOP / 2) if i + 1 < len(segs) else 0.08
        out.append((max(0.0, a * HOP - pre), min(len(m) / sr, b * HOP + post)))
    return out


def split_voice(src: Path, voice: Path, rest: Path) -> None:
    """声と、ほかの音に分ける（Demucs。読み書きは soundfile でする）"""
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly
    from .util import py_cmd
    try:
        import torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model
    except ImportError as e:
        raise SystemExit(f"声を抜き出す道具（Demucs）が入っていません（{e}）。\n"
                         f"  入れるなら: {py_cmd()} -m pip install demucs（モデルのライセンスは、入れる前に https://github.com/adefossez/demucs で確かめてください）\n"
                         "  もう声だけの音なら、--split を付けずに動かしてください")
    a, sr = sf.read(str(src), always_2d=True, dtype="float32")
    st = np.repeat(a, 2, 1) if a.shape[1] == 1 else a[:, :2]
    model = get_model("htdemucs_ft")
    model.eval()
    ms = int(model.samplerate)
    g = gcd(ms, sr)
    x = torch.from_numpy(np.ascontiguousarray((resample_poly(st, ms // g, sr // g, axis=0) if sr != ms else st).T.astype(np.float32)))
    ref = x.mean(0)
    mu, sd = ref.mean(), ref.std() + 1e-8
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"  声を抜き出す（{len(a) / sr:.1f} 秒の音、{'GPU' if dev == 'cuda' else 'CPU。時間がかかります'}）", flush=True)
    torch.manual_seed(0)
    with torch.no_grad():
        y = apply_model(model, ((x - mu) / sd)[None], device=dev, shifts=1, overlap=0.5)[0] * sd + mu
    v = y[model.sources.index("vocals")].cpu().numpy().T
    v = resample_poly(v, sr // g, ms // g, axis=0) if sr != ms else v
    v = np.pad(v, ((0, max(0, len(a) - len(v))), (0, 0)))[: len(a)]
    sf.write(str(voice), v, sr, subtype="PCM_24")
    sf.write(str(rest), st - v, sr, subtype="PCM_24")


def run(src: Path, split: bool = False, gap: float = 0.1) -> Path:
    import soundfile as sf
    src = Path(src)
    print(f"[voicecut] {src.name}")
    try:
        sf.info(str(src))
    except sf.LibsndfileError:                         # 動画など: 音だけを取り出す
        import subprocess
        from .render import ffmpeg_exe
        wav = src.with_name(src.stem + "_audio.wav")
        if subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src), "-vn", str(wav)]).returncode or not wav.is_file():
            raise SystemExit(f"{src} から音を取り出せませんでした")
        print(f"  音を取り出した → {wav}")
        src = wav
    use = src
    if split:
        use, rest = src.with_name(src.stem + "_voice.wav"), src.with_name(src.stem + "_rest.wav")
        split_voice(src, use, rest)
        print(f"  声 → {use}\n  ほかの音 → {rest}")
    y, sr = read_sound(use, always_2d=True)
    segs = spoken(y, sr, gap=gap)
    if not segs:
        raise SystemExit("声の鳴っている所が見つかりませんでした")
    rows = [{"at": 0, "name": f"L{k + 1}", "file": use.name, "start": round(a, 3), "dur": round(b - a, 3), "fade_in": 0.008, "fade_out": 0.03,
             "align": "voice", "level": -20} for k, (a, b) in enumerate(segs)]
    out = src.with_name(src.stem + "_lines.json")
    t = half(out)
    t.write_text("[\n" + ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n", encoding="utf-8")
    Before(src.parent, src.parent / "before", "前の台詞の一覧").put(t, out)      # 名前や秒を手で直してあるかもしれない
    for r in rows:
        print(f"  {r['name']:>4}  {r['start']:7.2f} 〜 {r['start'] + r['dur']:7.2f} 秒（{r['dur']:.2f} 秒）")
    print(f"  → {out}\n"
          "  sfx に貼って、at を置くコマに、file を場面フォルダからの場所に直してください。"
          "1 つの台詞が 2 つに分かれたら --gap を大きく、2 つの台詞がつながったら小さくします")
    return out
