"""Mixamo の人と動きから、カットごとのプリビズ（3D の人形の下見）を作る（python -m celkit previz <場面>）。

形や動きの難しいもの（全身で踊る・回る）は、原画の前に 3D の人形で動きとカメラを決める（celkit/CLAUDE.md の作る順番）。
Blender（4.2 以上。4.5 で確かめた）を裏で動かして、art/art.json の "previz" に書いたカットを、カットごとのカメラで写す。

    "previz": {
      "character": "src/mixamo/Y Bot.fbx",          人（Mixamo で With Skin でダウンロードした FBX。art/ からの場所か、フルパス）。
                                                    "builtin:doll" なら、Mixamo の要らない celkit のマネキン（立つ・手を振るなど。celkit/previz_doll.py）
      "motion": "src/mixamo/Hip Hop Dancing.fbx",   動き（Without Skin でよい。書かなければ character の中の動き）
      "fps": 24, "size": [1920, 1080],              コマの速さと、写す大きさ（場面の絵と同じにする）
      "beats": {"bpm": 104.6, "offset": 0.31},      拍（書かなければ、腰の上下から測る）
      "motion_loop": true,                          書けば、動きの終わりより先は頭に戻ってくり返す（Mixamo のくり返す踊り。
                                                    最後のコマは最初と同じ姿勢とみなす）。書かなければ最後のコマで止める
      "cuts": [
        {"name": "c1", "from": 0.0, "to": 4.0,      動きの何秒から何秒までを写すか
         "camera": {"yaw": 0, "dist": 5.5, "height": 1.0, "aim": [0, 0, 0.9], "lens": 35, "follow": false},
         "to_camera": {"dist": 4.8},                 書けば、カットの間にそこまでカメラを動かす（はじめと終わりをゆるめる）
         "camera_until": 3.5,                        書けば、動きのその時刻で to_camera に着き、あとは止まる
                                                    （カットをあとからのばしても、前の所のカメラを変えないため）
                                                    camera に "tb": {"from": [cx, cy, w]} を書くと、撮影台の T.B.
                                                    （カメラは止めて枠だけを広げる。celkit/tools/previz_cam.py）
         "hold": 0.57}                               書けば、カットの最後の絵で、その秒数だけ止める（決めポーズ）
      ],
      "props": [{"bone": "RightHand", "length": 0.40, "say": "a wooden drumstick"}],
                                                    手に持つ棒（ばち・傘の柄など）。書き方は tools/previz_blender.py の add_props。
                                                    say（英語）は何の棒か。原画と中割りを描かせる文に「右手の棒は〜」と入る（人形の写しは変わらない）
      "steps": {"at": 0.5, "list": [{"len": 0.6, "sec": 0.42}, {"len": 1.2, "sec": 0.33, "times": 4}, {"len": 0.5, "sec": 0.4}]},
                                                    歩き・走りの足運びを、1 歩ずつ、歩幅（m）と秒で決める（motion の代わり。マネキンでも使える。celkit/gait.py）
      "show_set": true, "floor": false              set（場所の形）を人形と一緒に灰色で写す。floor: false なら床の板と線を置かない
    }

カメラ: yaw は人物の正面が 0 で、+ は人物の左手の側へ回る（度）。dist は見る所からの水平の距離、height はカメラの高さ（床から、m）。
aim は見る所（m。人物の正面が -y、上が z）。lens は焦点距離（mm、横 36 mm の枠。35 で広め、50 で標準、85 で寄り）。roll は傾き（度）。
follow: true なら、見る所が腰の動きについて行く（前後 0.5 秒の平均）。

出すもの（art/src/previz/）:
- previz.mp4        カットを順につないだ下見（拍の所で右上の点が光り、カチッと鳴る。曲の速さと踊りの拍を確かめる）
- <カット>/0000.png  人形の絵（コマごと）。原画・中割りの下絵にする
- <カット>.json      コマごとの、動きの時刻と、関節の画面の位置（px）
- <カット>_sheet.png 0.5 秒ごとの絵を並べた紙（原画をどこに置くかを決める）
- motion.json        動き全体の関節の 3D の位置。beats.json は拍の時刻

Mixamo の FBX は、作品に組み込んで使うのはよいが、ファイルのまま配ってはいけない（Adobe の FAQ）。celkit の見本にも入れていない。
使う人が自分で Mixamo（https://www.mixamo.com、Adobe のアカウントが要る）からダウンロードする:
- 人: Characters で選び、Download（Format: FBX Binary、Pose: T-pose）。
- 動き: Animations で選び、同じ人のまま Download（Format: FBX Binary、Skin: Without Skin、Frames per Second: 24）。
"""
from __future__ import annotations

import glob
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import checks
from .util import hex_rgb, is_num, must_know, out_size, read_json, write_json

TOOL = Path(__file__).resolve().parent / "tools" / "previz_blender.py"


def find_blender() -> str | None:
    """Blender の場所: 環境変数 CELKIT_BLENDER → コマンドの blender → よくある入れ場所（新しい版から）"""
    env = os.environ.get("CELKIT_BLENDER")
    if env and Path(env).is_file():
        return env
    w = shutil.which("blender")
    if w:
        return w
    pats = [r"C:/Program Files/Blender Foundation/Blender */blender.exe",
            "/Applications/Blender.app/Contents/MacOS/Blender",
            "/usr/bin/blender", "/snap/bin/blender"]
    found = []
    for p in pats:
        found += glob.glob(p)

    def ver(p):
        import re
        m = re.search(r"Blender (\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    found.sort(key=ver, reverse=True)
    return found[0] if found else None


def _path(art: Path, p: str | None) -> str | None:
    if not p:
        return None
    q = Path(p)
    q = q if q.is_absolute() else art / q
    if not q.is_file():
        raise SystemExit(f"ファイルがありません: {q}\n  Mixamo からダウンロードして、そこに置いてください（celkit/previz.py の先頭の説明）")
    return str(q)


def person(art: Path, cfg: dict) -> dict:
    """人形を写すときに Blender へ渡す、人と動き。previz・--keys・--inbetween の 3 つが同じものを使う"""
    from . import previz_doll as DOLL, previz_steps as STEPS
    st = STEPS.spec(cfg)
    c, m = cfg.get("character"), cfg.get("motion")
    if not c:
        raise SystemExit("previz の character（人）がありません。Mixamo の人の FBX の場所か、\"builtin:doll\"（Mixamo の要らない celkit のマネキン。"
                         "書き方は celkit/previz_doll.py の先頭）を書いてください。\n  部屋を回り込むカメラ（previz.bg.rooms）の背景だけなら、"
                         "python -m celkit previz <場面> --bg で撮ります")
    if not isinstance(c, str) or (m and not isinstance(m, str)):
        raise SystemExit("previz の character と motion は、ファイルの場所を文字で書いてください（\"src/mixamo/Y Bot.fbx\" など）")
    if c.startswith("builtin:"):
        if c != DOLL.BUILTIN:
            raise SystemExit(f"previz の character「{c}」はありません（使えるのは {DOLL.BUILTIN}）")
        if m:
            raise SystemExit(f"{DOLL.BUILTIN} に、motion（Mixamo の動き）は使えません（骨の向きがちがうので、動きがくずれます）。"
                             "動きは doll の poses に書くか、character を Mixamo の人の FBX にしてください")
        doll = DOLL.spec(cfg)
        return {"character": c, "motion": None, "doll": doll, **({"steps": STEPS.with_doll(st, doll)} if st else {})}
    if cfg.get("doll"):
        raise SystemExit(f"previz の doll は、character が \"{DOLL.BUILTIN}\" のときだけ使います（いまの character は {c}）")
    if st and m:
        raise SystemExit("previz の steps（足運び）と motion（動きの FBX）は、どちらか 1 つにしてください。steps で歩かせるなら、motion を消します"
                         "（人の FBX は、With Skin でダウンロードしたもの）")
    return {"character": _path(art, c), "motion": _path(art, m), **({"steps": st} if st else {})}


def measure_beats(motion: dict, lo=80.0, hi=125.0) -> dict:
    """腰の沈みから拍を測る。ヒップホップなどは、拍（か半拍）ごとに腰を沈める（ダウン）。
    はっきりした沈み（2 cm 以上）の時刻に、等しい間の拍の格子を当てて、ずれ（二乗平均）が一番小さい速さ（lo〜hi の BPM）を選ぶ。
    人が踊った動き（モーションキャプチャ）は速さが少し揺れるので、ずれ（ms）も出す。2 コマ（83 ms）くらいまでなら使える。"""
    import numpy as np
    from scipy.signal import find_peaks
    fps = motion["fps"]
    z = np.array([r["Hips"][2] for r in motion["joints"]])
    t = np.arange(len(z)) / fps
    idx, pr = find_peaks(-z, prominence=0.02)
    if len(idx) < 4:
        return {"bpm": None, "offset": 0.0, "rms_ms": None, "dips": []}
    dips = t[idx]
    best = None
    for bpm in np.arange(lo, hi + 1e-9, 0.1):
        per = 60.0 / bpm
        for off in np.arange(0, per, 0.005):
            e = dips - (off + np.round((dips - off) / per) * per)
            r = float(np.sqrt((e ** 2).mean()))
            if best is None or r < best[0]:
                best = (r, float(bpm), float(off))
    r, bpm, off = best
    return {"bpm": round(bpm, 1), "offset": round(off, 3), "rms_ms": round(r * 1000),
            "dips": [round(float(x), 3) for x in dips], "dip_cm": [round(float(x) * 100, 1) for x in pr["prominences"]]}


def cam_u(cut: dict, i: int, fps: int) -> float:
    """カットの i コマ目のカメラの動きの割合 u（0〜1。tools/previz_cam.py の move_u と同じ）。"""
    fa = round(cut["from"] * fps)
    fb = round(cut.get("camera_until", cut["to"]) * fps)
    return min(1.0, i / max(1, fb - fa - 1))


def shot_frames(cut: dict, fps: int) -> int:
    """Blender が写す、カットのコマ数（tools/previz_blender.py・previz_bg_blender.py の cut_frames と同じ数え方）"""
    return max(1, round(cut["to"] * fps) - round(cut["from"] * fps))


def cam_moves(cut: dict) -> bool:
    """カットの間に、枠が動くか（tools/previz_bg_blender.py の moving と同じ。動かないカットの背景は、1 コマだけ写す）"""
    c0, c1 = cut["camera"], cut.get("to_camera") or {}
    return any(c1[k] != c0.get(k) for k in c1) or bool(c0.get("follow")) or bool(c0.get("tb"))


def motion_index(cfg: dict, k: int, n: int) -> int:
    """動きの頭から k コマ目を、motion.json の joints（n 個）の番号に。motion_loop なら頭に戻る（最後は最初と同じ姿勢）。"""
    if cfg.get("motion_loop") and n > 1:
        return k % (n - 1)
    return max(0, min(n - 1, k))


def _beat_times(beats: dict, dur: float) -> list[float]:
    if not beats.get("bpm"):
        return []
    per = 60.0 / beats["bpm"]
    out, x = [], beats.get("offset", 0.0)
    while x < dur:
        out.append(round(x, 4))
        x += per
    return out


def _label_frames(out: Path, cut: dict, frames: list, beat_t: list[float], fps: int, tmp: Path, start_idx: int, size=None, word: str = "beat") -> int:
    from PIL import Image, ImageDraw
    idx = start_idx
    for fr in frames:
        im = Image.open(out / cut["name"] / f"{fr['i']:04d}.png").convert("RGB")
        if size and im.size != tuple(size):   # --only で 1 カットだけ別の大きさで写したとき
            im = im.resize(tuple(size))
        d = ImageDraw.Draw(im)
        t = fr["t"]
        near = [b for b in beat_t if abs(b - t) < 0.5 / fps + 1e-6] if not fr.get("hold") else []
        nb = sum(1 for b in beat_t if b <= t + 0.5 / fps)
        label = f"{cut['name']}  t={t:5.2f}s  {word} {nb}" + ("  hold" if fr.get("hold") else "")
        sz = max(1, im.width // 640)
        d.rectangle((10, 10, 20 + 7 * len(label) * sz, 34 * sz), fill=(30, 30, 30))
        try:
            d.text((16, 14), label, fill=(255, 255, 255), font_size=14 * sz)
        except TypeError:   # 古い Pillow（10.1 より前）は font_size がない
            d.text((16, 14), label, fill=(255, 255, 255))
        r = 14 * sz
        cx, cy = im.width - 30 * sz, 30 * sz
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(240, 80, 40) if near else (200, 200, 200))
        im.save(tmp / f"{idx:05d}.png")
        idx += 1
    return idx


def _clicks(path: Path, times: list[float], dur: float, sr=48000):
    import numpy as np
    import soundfile as sf
    y = np.zeros(int(dur * sr) + sr // 10, dtype="float32")
    n = int(0.03 * sr)
    tone = (np.sin(2 * np.pi * 1800 * np.arange(n) / sr) * np.exp(-np.arange(n) / (0.006 * sr))).astype("float32") * 0.6
    for t in times:
        i = int(round(t * sr))
        if 0 <= i < len(y) - n:
            y[i:i + n] += tone
    sf.write(str(path), y[:int(round(dur * sr))], sr)      # 動画の長さちょうどに


def run_blender(job: dict, out: Path, name: str = "job.json", tool: Path = TOOL) -> None:
    """Blender を裏で動かして、tools/previz_blender.py（tool）に job を渡す（PREVIZ で始まる行だけを出す）"""
    blender = find_blender()
    if not blender:
        raise SystemExit("Blender が見つかりません。Blender（4.2 以上）を入れるか、環境変数 CELKIT_BLENDER に blender の場所を書いてください")
    jp = out / name
    out.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
    proc = subprocess.Popen([blender, "-b", "--factory-startup", "--python", str(tool), "--", str(jp)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    tail = []
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-15:]
        if line.startswith("PREVIZ "):
            print("  " + line[7:].rstrip(), flush=True)
    if proc.wait() != 0 or not any("PREVIZ DONE" in x for x in tail):
        raise SystemExit("Blender が途中で止まりました。最後の出力:\n  " + "\n  ".join(tail))


NAMED = {     # 名前を付けて { } で書く所と、その例。[ ] の並びで書くと、とちゅうで Python のエラーになるか、書いた物が使われない
    "keys": '{"c1": [0.0, 0.5]}', "inbetween": '{"step": 3}', "inbetween.frames": '{"c1k01-c1k02": [2, 4]}',
    "draw": '{"name": "mio", "model": "src/model.png"}', "draw.notes": '{"c1k02": "..."}', "draw.trail_at": '{"c1k02": "..."}',
    "draw.camera_words": '{"c1": "..."}', "set": '{"items": [...]}', "doll": '{"poses": [...]}', "steps": '{"at": 0.5, "list": [{"len": 0.6, "sec": 0.42}]}', "bg": '{"rooms": {...}}',
    "bg.rooms": '{"heya": {"cuts": ["c1"]}}', "bg.nest": '{"c1": [{"u": 0.0, "until": 0.5}]}', "bg.layers": '{"c1": {"far": "...", "near": "..."}}',
    "bg.fg": '{"c1": {"items": ["tsukue"]}}', "bg.margins": '{"c1": 0.05}', "bg.paint": '{"c1": {"u": 1.0, "over": 1.2}}',
    "edit": '{"cuts": {"c1": {"sheet": "A 8, B 4"}}}', "edit.cuts": '{"c1": {"sheet": "A 8, B 4"}}', "edit.try": '{"ma": {"cut": "c1"}}',
    "edit.cuts.*": '{"sheet": "A 8, B 4"}', "edit.try.*": '{"cut": "c1", "variants": {"A": {}}}', "edit.try.*.variants": '{"A": {}, "B": {"sheet": "A 8, B 4"}}',
    "edit.try.*.variants.*": '{"sheet": "A 8, B 4"}', "bg.rooms.*": '{"cuts": ["c1"]}', "bg.rooms.*.parts": '{"tsukue": {"items": ["tsukue"]}}',
    "bg.rooms.*.parts.*": '{"items": ["tsukue"]}', "bg.fg.*": '{"items": ["tsukue"]}', "set.sun": '{"azimuth": 150, "elevation": 16}',
    "finish": '{"tint": {"amount": 0.7}, "rim": {"strength": 0.85}, "shadow": {"soft": 1.0}}',
    "finish.tint": '{"light": "#ffe4c8", "shadow": "#c4b4d8", "amount": 0.7}',
    "finish.rim": '{"color": "#ffd49a", "width": 4, "line": 4, "strength": 0.85}', "finish.shadow": '{"color": "#aba8ca", "soft": 1.0}'}


def check_named(cfg: dict) -> None:
    for path, eg in NAMED.items():
        at = [("", cfg)]
        for k in path.split("."):                      # * は、どの名前でも（覚え書きの名前は見ない）
            at = [(f"{w}.{n}" if w else n, v) for w, d in at if isinstance(d, dict)
                  for n, v in ([(n, v) for n, v in d.items() if not checks.memo_of(n, v)] if k == "*" else [(k, d.get(k))])]
        for w, v in at:
            if v is not None and not isinstance(v, dict):
                raise SystemExit(f"previz の {w} は、[ ] の並びや、値 1 つでなく、名前を付けて {{ }} で書きます: \"{w.split('.')[-1]}\": {eg}"
                                 f"（いまは {json.dumps(v, ensure_ascii=False)[:80]}）")


def load_cfg(scene: Path, bg: bool = False) -> dict:
    """bg: 背景の下絵（--bg）のとき。パン用の大判だけの場面は、cuts がなくてよい"""
    cfg_path = Path(scene) / "art" / "art.json"
    if not cfg_path.is_file():
        raise SystemExit(f"{cfg_path} がありません")
    cfg = read_json(cfg_path).get("previz")
    if not cfg:
        raise SystemExit("art.json に \"previz\" がありません（書き方は celkit/previz.py の先頭か docs/reference.ja.md「Mixamo のプリビズ」）")
    check_named(cfg)
    if not cfg.get("cuts") and not (bg and (cfg.get("bg") or {}).get("pans")):
        raise SystemExit("previz の cuts がありません" + ("（パン用の大判だけなら、bg の pans だけでも動きます）" if bg else ""))
    checks.values(cfg, checks.SHOW_VALUES, "previz")
    cuts, pans = cfg.get("cuts") or [], (cfg.get("bg") or {}).get("pans")
    if not isinstance(cuts, list) or not all(isinstance(c, dict) for c in cuts):
        raise SystemExit('previz の cuts は、[{"name": "c1", "from": 0, "to": 1, "camera": {"yaw": 0, "dist": 5}}] のように、{ } を [ ] に並べて書いてください'
                         f"（いまは {json.dumps(cuts, ensure_ascii=False)[:80]}）")
    checks.file_names([c.get("name") for c in cuts], "previz の cuts", "カットの name")
    for c in cuts:
        if not (bg and isinstance(pans, dict) and c["name"] in pans):       # 同じ名前の大判があれば、背景は大判で作る。カットは名前だけでよい
            checks.previz_cut(c)
    ps = cfg.get("props") or []
    for p in ps if isinstance(ps, list) else [None]:
        if not isinstance(p, dict) or not isinstance(p.get("bone"), str) or not isinstance(p.get("say", "-"), str) or not p.get("say", "-").strip():
            raise SystemExit('previz の props（手に持つ棒）は、[{"bone": "RightHand", "length": 0.4, "say": "a wooden drumstick"}] のように書いてください'
                             f"（say は、何の棒かを英語で。いまは {json.dumps(p or ps, ensure_ascii=False)}）")
        wrong = lambda k, how: SystemExit(f"previz の props（手に持つ棒）の {k} は、{how}（いまは {json.dumps(p[k], ensure_ascii=False)}）")
        if not p["bone"].strip():
            raise wrong("bone", '"RightHand" か "LeftHand" のように、棒を付ける骨の名前を書いてください')
        ax = p.get("axis")
        if ax is not None and not (isinstance(ax, list) and len(ax) == 2 and all(isinstance(b, str) and b.strip() for b in ax)):
            raise wrong("axis", '["RightHandPinky1", "RightHandIndex1"] のように、骨の名前を 2 つ並べて書いてください')
        for k in ("length", "radius"):
            if k in p and not (is_num(p[k]) and p[k] > 0):
                raise wrong(k, f"{0.4 if k == 'length' else 0.015} のように、0 より大きい数（m）で書いてください")
        for k, eg in (("grip", 0.23), ("tilt", 35), ("grip_at", 0.55), ("palm", 0.3)):
            if k in p and not is_num(p[k]):
                raise wrong(k, f"{eg} のように、数で書いてください")
        if p.get("color") is not None:
            hex_rgb(p["color"], "previz の props（手に持つ棒）の color", "#d9b77a")
    return cfg


def props_of(cfg: dict) -> list | None:
    """手に持つ物の、人形に写すところ（say は描かせる文だけに使うので、書いても直しても、人形は写し直さない）"""
    return [{k: v for k, v in p.items() if k != "say"} for p in cfg["props"]] if cfg.get("props") else cfg.get("props")


def run(scene: Path, only=None, scale: float | None = None, dry: bool = False) -> None:
    scene = Path(scene)
    art = scene / "art"
    cfg = load_cfg(scene)
    out = art / "src" / "previz"
    out.mkdir(parents=True, exist_ok=True)
    W, H = out_size(*cfg.get("size", [1920, 1080]), scale or 1.0)
    cuts = cfg.get("cuts", [])
    if not cuts:
        raise SystemExit("previz の cuts がありません")
    must_know(only, [c["name"] for c in cuts], what="previz の cuts ")
    job = {**person(art, cfg),
           "fps": cfg.get("fps", 24), "size": [W, H], "out": str(out), "only": only, "cuts": cuts,
           "grid": cfg.get("grid", 0.5), "motion_loop": bool(cfg.get("motion_loop")),
           "floor": cfg.get("floor", True), "props": props_of(cfg),
           "set": cfg.get("set") if cfg.get("show_set") else None}
    print(f"[previz] {len(cuts)} カット、{W}×{H}、{job['fps']} コマ/秒 → {out}")
    for c in cuts:
        print(f"  {c['name']}: 動きの {c['from']}〜{c['to']} 秒、カメラ {json.dumps(c['camera'], ensure_ascii=False)}"
              + (f" → {json.dumps(c['to_camera'], ensure_ascii=False)}" if c.get("to_camera") else ""))
    from .previz_doll import tell_spins
    tell_spins(job.get("doll"), [c for c in cuts if not only or c["name"] in only])
    if dry:
        return
    run_blender(job, out)

    motion = json.loads((out / "motion.json").read_text())
    fps = motion["fps"]
    dur = (motion["f1"] - motion["f0"]) / fps
    doll = "doll" in job or "steps" in job            # マネキンと足運びの動きは、時刻を自分で書いたもの。拍は測らない
    beats = cfg.get("beats") or ({"bpm": None, "offset": 0.0, "rms_ms": None, "dips": []} if doll else measure_beats(motion))
    if not cfg.get("beats") and not doll:
        if beats.get("bpm"):
            print(f"  拍（腰の沈み {len(beats['dips'])} か所から測った）: {beats['bpm']} BPM（1 拍 {60 / beats['bpm']:.3f} 秒）、"
                  f"最初の拍 {beats['offset']} 秒、沈みと拍のずれ 平均 {beats['rms_ms']} ms"
                  + ("（踊りの速さが揺れている。曲に合わせるときは、沈みを拍へ寄せる）" if beats["rms_ms"] > 60 else ""))
        else:
            print("  拍: 腰が上下しないので測れない（art.json の previz に \"beats\": {\"bpm\": …, \"offset\": …} を書く）")
    bt = _beat_times(beats, max([dur] + [c["to"] for c in cuts]) if cfg.get("motion_loop") else dur)
    write_json(out / "beats.json", {**beats, "times": bt})
    word = "beat"
    if motion.get("steps"):
        from .previz_steps import table
        table(motion["steps"], cuts, fps, motion.get("joints"))
        bt, word = (bt, word) if bt else ([k["t"] for k in motion["steps"]["contacts"]], "step")       # 下見では、拍の代わりに、足の着く所で光らせて鳴らす

    # つないだ下見（ラベルと拍の点、拍のクリック）と、0.5 秒ごとの紙
    from PIL import Image, ImageDraw
    from .render import write_movie
    tmp = out / "_frames"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    idx, clicks, t0, first_size = 0, [], 0.0, None
    for c in cuts:
        jf = out / f"{c['name']}.json"
        if not jf.is_file():
            continue
        frames = json.loads(jf.read_text(encoding="utf-8"))["frames"]
        hold = int(round(float(c.get("hold", 0)) * fps))   # 最後の絵で止める（決めポーズ）
        frames = frames + [dict(frames[-1], hold=True)] * hold
        if first_size is None:
            first_size = Image.open(out / c["name"] / "0000.png").size
        idx = _label_frames(out, c, frames, bt, fps, tmp, idx, first_size, word)
        if c["camera"].get("follow"):
            from .previz_steps import tell_flow
            tell_flow(c["name"], frames, motion["joints"], W)
        seen = [(fr["i"], fr["j"]["HeadTop_End"], fr["j"]["Head"]) for fr in frames if not fr.get("hold") and {"HeadTop_End", "Head"} <= set(fr["j"])]
        checks.tell_head(c["name"], [(i, a[1], math.hypot(a[0] - b[0], a[1] - b[1])) for i, a, b in seen if a[2] > 0 and 0 <= a[0] <= W], "人形の",
                         "寄りのつもりでなければ、カメラの aim の高さを上げるか、dist を大きくしてください（描いた髪は、人形の頭より上に出ます）")
        clicks += [t0 + b - c["from"] for b in bt if c["from"] - 1e-6 <= b < c["to"] - 1e-6]
        if hold:   # 止めている間も、拍は続ける
            per = 60.0 / beats["bpm"] if beats.get("bpm") else 0
            nxt = [b for b in bt if b >= c["to"] - 1e-6]
            x = nxt[0] if nxt else c["to"] + per
            while per and x < c["to"] + hold / fps - 1e-6:
                clicks.append(t0 + x - c["from"])
                x += per
        t0 += len(frames) / fps
        every = max(1, round(fps * float(cfg.get("sheet_every", 0.5))))
        picks = frames[::every]
        tw = 360
        th = round(tw * H / W)
        cols = 6
        rows = (len(picks) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw, rows * (th + 22)), "white")
        for k, fr in enumerate(picks):
            im = Image.open(out / c["name"] / f"{fr['i']:04d}.png").convert("RGB").resize((tw, th))
            x, y = (k % cols) * tw, (k // cols) * (th + 22)
            sheet.paste(im, (x, y + 22))
            onb = any(abs(b - fr["t"]) < 0.5 / fps + 1e-6 for b in bt)
            ImageDraw.Draw(sheet).text((x + 6, y + 4), f"{c['name']} t={fr['t']:.2f}s" + (f"  *{word}" if onb else ""), fill=(0, 0, 0))
        sheet.save(out / f"{c['name']}_sheet.png")
    wav = out / "_clicks.wav"
    _clicks(wav, clicks, t0)
    mp4 = out / "previz.mp4"
    write_movie(["-framerate", fps, "-i", tmp / "%05d.png", "-i", wav, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                 "-c:a", "aac"], mp4)
    shutil.rmtree(tmp)
    wav.unlink(missing_ok=True)
    print(f"  ✓ {mp4}（{t0:.2f} 秒）と、カットごとの紙 <カット>_sheet.png")
