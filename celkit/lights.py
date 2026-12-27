"""灯りの分解（python -m celkit lights）: 元の絵と「灯りを 1 つずつ消した絵」の差から、灯りごとの光の層を取り出す。

画像 AI に「この灯りだけ消して」と頼んだ絵（元の絵の返事から毎回分岐して描かせる）を、元の絵から引くと、その灯りの光だけが残る。
映り込みや壁への広がり方は、画像 AI が描いたものがそのまま残る。撮影台（player）では、灯りごとの強さを時刻で変えて重ね、
人物の影は「その灯りの光だけを引く」ことで落とす（影の中に、ほかの灯りの光が残る）。

  ① 位置合わせ: 明るさの絵どうしの位相相関で、ずれを 0.1 px まで測って動かす
  ② 明るさ・色合わせ: その灯りが当たらない所の「ピクセルごとの比の中央値」を、消した絵にかける
  ③ 点々のゴミ取り: プラスマイナスを付けたままぼかした差でかたまりを決め、光の量の小さいかたまりを捨てる
引き算はリニア（ガンマを外した数値）で行う。

art.json の書き方:
  "lights": {
    "bg": {
      "base":   "src/light/base.png",                       元の絵（灯りが全部点いた絵）
      "off":    {"lampL": "src/light/off_lampL.png", ...},  その灯りだけ消した絵
      "normal": "src/light/normal.png",                     面の向きの地図（あれば。上を向いた所を、影を落とす地面にする）
      "wet":    "src/light/wet.png",                        水たまりの地図（あれば。白 = 水たまり、灰 = 濡れた道。人物を映す）
      "size":   [2720, 1530],                               書き出す大きさ（既定は元の絵の大きさ。art.json の frame と同じにする）
      "camera": {"height": 1.3, "horizon": 870, "focal": 2644, "cx": 1360},
                 地面の形（書き出す大きさの px）。カメラの高さ m・地平線の高さ・焦点距離・真ん中。影を落とすときに要る
      "at":     {"lampL": [x, y]},                          光る所（書かなければ、光の層のいちばん明るい所）
      "foot":   {"lampL": [x, y]}                           その灯りの真下の地面の点（3D の位置を出す。影を落とす灯りに要る）
      "split":  {"far": {"farL": [x, y], "farR": [x, y]}}   1 枚で消した 2 つの灯りを、光る所までの距離で分ける
      "splitPower": 3                                       分け方の鋭さ（既定 2。大きいほど灯りの側にはっきり分かれる）
      "fill":   20                                          灯りがほとんど全部の所の「全部消した絵」を、近くの灯りの少ない所の色で作り直す（ぼかしの幅 px）
      "props":  {"plate": "src/light/plate.png",            動かす物を消した絵（遮断棒を上げる、など）
                 "items": {"armN": {"box": [x0, y0, x1, y1], "pivot": "left", "ground": 1135}}}
                 box: 物のある箱、pivot: 根もとの側（left / right）、ground: 物の真下の地面の行（濡れた所の映りを返す線）
    }
  }

出力 art/lights/<名前>/:
  base.png    元の絵（書き出す大きさの 8 bit sRGB）。つまみが全部 1 なら、撮影台の絵はこれと同じになる
  <灯り>.f16  光の層（RGBA の half float、リニア、上の行から）
  ground.png  R = 地面（上を向いた面）、G = 濡れ具合（あれば）
  meta.json   大きさ・灯りごとの光る所・色・3D の位置・カメラ
  _check.png  確かめ用（光の層を 4 倍の明るさで並べ、全部消した絵を添える）
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .util import is_num, must_know, off_by, read_json, tell_small, write_json

LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def srgb_to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055).astype(np.float32)


def to8(x):
    return np.clip(np.round(x * 255), 0, 255).astype(np.uint8)


def load_srgb(path: Path, size) -> np.ndarray:
    with Image.open(path) as f:
        im = f.convert("RGB")
    if im.size != tuple(size):
        im = im.resize(tuple(size), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def blur(x, s):
    return ndimage.gaussian_filter(x, s, mode="nearest")


def save_f16(path: Path, rgb: np.ndarray) -> None:
    h, w = rgb.shape[:2]
    out = np.zeros((h, w, 4), np.float16)
    out[:, :, :3] = rgb
    out[:, :, 3] = 1
    out.tofile(path)


def measure_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """b を (dy, dx) だけ動かすと a に重なる、というずれを位相相関で測る（山のまわりを放物線で当てて 0.1 px まで）。"""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1])).astype(np.float32)
    A, B = np.fft.rfft2((a - a.mean()) * win), np.fft.rfft2((b - b.mean()) * win)
    R = A * np.conj(B)
    r = np.fft.irfft2(R / (np.abs(R) + 1e-9), s=a.shape)
    y, x = np.unravel_index(np.argmax(r), r.shape)

    def sub(m, c, p):   # 3 点の放物線の頂点
        d = m - 2 * c + p
        return 0.0 if abs(d) < 1e-12 else 0.5 * (m - p) / d
    h, w = r.shape
    dy = y + sub(r[(y - 1) % h, x], r[y, x], r[(y + 1) % h, x])
    dx = x + sub(r[y, (x - 1) % w], r[y, x], r[y, (x + 1) % w])
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return float(dy), float(dx)


def match_color(P, O):
    """② 消した絵の明るさ・色を、その灯りが当たらない所の「ピクセルごとの比の中央値」で合わせる。
    比を測れる所がない（夜の絵で、灯りのほかがほとんど黒い）か、測れる所が狭くて比が大きく外れる（その灯りの消し残りの中だけで測った）ときは、
    合わせない（比は 1、使った所は 0）。灯りそのものの光を「色の違い」と取りちがえて消さないため。"""
    ok = (P.min(axis=2) > 0.004) & (O.min(axis=2) > 0.004) & (P.max(axis=2) < 0.9)
    med = lambda m: np.array([np.median(P[:, :, c][m] / O[:, :, c][m]) for c in range(3)], np.float32) if np.count_nonzero(m) >= 100 else None
    ratio = med(ok)
    pb = blur(P @ LUM, 10)
    valid = ok
    for _ in range(3):
        if ratio is None:
            break
        d = blur((P - O * ratio) @ LUM, 10)
        lit = blur((d / (pb + 0.003) > 0.15).astype(np.float32), 20) > 0.05
        valid = (~lit) & ok
        ratio = med(valid)
    if ratio is None or valid.mean() < 0.1 and (ratio.min() < 0.5 or ratio.max() > 2):
        return O, np.ones(3, np.float32), 0.0
    return O * ratio, ratio, float(valid.mean())


def clean(signed, P):
    """③ 点々のゴミ取り。描き直しのざらつきはプラスとマイナスが混ざって平均が 0 に近く、本物の光はいつもプラス。"""
    L = np.clip(signed, 0, None)
    sb = blur(signed @ LUM, 8)
    t = np.maximum(3e-4, 0.06 * blur(P @ LUM, 8))
    lab, n = ndimage.label(sb > t, structure=np.ones((3, 3)))
    energy = ndimage.sum(np.clip(sb, 0, None), lab, index=np.arange(n + 1))
    energy[0] = 0
    keep_ids = np.where(energy >= 0.02 * energy.max())[0] if n else np.array([], int)
    keep = np.isin(lab, keep_ids).astype(np.float32)
    soft = np.clip((sb / t - 1.0) / 1.5, 0, 1)
    keep = blur(keep * soft, 2)
    lum = L @ LUM
    removed = float((lum * (1 - keep)).sum() / max(lum.sum(), 1e-9))
    return L * keep[:, :, None], len(keep_ids), n - len(keep_ids), removed


def add_residual(signed, L, sigma):
    """③' 捨てた分（signed − L）を大きくぼかし、灯りの色み（灰色からのずれ）に沿う分だけを戻す（"residual": ぼかしの幅 px）。
    描き直しのざらつきは色みがほぼ無いので戻らない。かたまりで捨てた、うすく広い色の光（濡れた道の赤みなど）が戻る。
    全部の灯りを消したときに、その灯りの色が残らないようにするため。白に近い灯りは見分けられないので戻さない。"""
    lum = L @ LUM
    w = blur(lum, 4) ** 2
    c = (L * w[:, :, None]).reshape(-1, 3).sum(0)
    c = c / max(c.max(), 1e-9)
    cc = c - c.mean()
    if float(cc @ cc) < 0.04:
        return L, 0.0
    rem = np.stack([blur(signed[:, :, i] - L[:, :, i], sigma) for i in range(3)], axis=2)
    rc = rem - rem.mean(axis=2, keepdims=True)
    a = np.clip(rc @ cc / float(cc @ cc), 0, None)
    # 灯りの光が届いている所のまわりだけ（遠くの、灯りと関係のない色のむらは戻さない）
    env = blur(lum, 25)
    a *= np.clip(env / (0.04 * env.max() + 1e-12), 0, 1)
    add = a[:, :, None] * c[None, None, :]
    back = float((add @ LUM).sum() / max(float(lum.sum()), 1e-9))
    return L + add, back


def strip_neutral(P, layers, lights, neutral, ground, out):
    """③'' 全部の灯りを消した絵で、本当は灰色のはずの面（地面のアスファルト・"boxes" で指した塀など）に残った、
    色の強い灯り（赤など）の色を、その灯りの層へ移す。描き直しの「灯りを消した絵」が、反対の灯りや色の照り返しを
    消しきれないため。灯りが全部点いたときの絵は元の絵のまま（移した分を灯りの層に足すので、合計は変わらない）。
    やり方: 灯りから遠い地面の色を「この絵の灰色」とし、各点をその灰色の何倍まで入るかで分け、はみ出した分のうち
    灯りの色の成分（赤なら R）が勝っている分だけを移す。地面は灯りの光が届いている所だけ、boxes の中は全部。
    白に近い灯りは見分けられないので動かさない。"""
    H, W = ground.shape
    envs, cols = {}, {}
    for lid, L in layers.items():
        lum = L @ LUM
        c = (L * (blur(lum, 4) ** 2)[:, :, None]).reshape(-1, 3).sum(0)
        c = c / max(c.max(), 1e-9)
        if float(((c - c.mean()) ** 2).sum()) < 0.04:
            continue
        envs[lid] = blur(lum, 25); cols[lid] = c
    if not envs:
        return None
    tot = sum(envs.values())
    reach = np.clip(tot / (0.04 * tot.max() + 1e-12), 0, 1)
    mask = np.zeros((H, W), np.float32)
    if neutral.get("ground", True):
        mask = ground * reach
    for x0, y0, x1, y1 in neutral.get("boxes", []):
        m = np.zeros((H, W), np.float32); m[y0:y1, x0:x1] = 1
        mask = np.maximum(mask, blur(m, 3))
    A = np.maximum(P - sum(layers.values()), 0)
    far = (ground > 0.5) & (reach < 0.05)
    t = np.median(A[far] / np.maximum(A[far].sum(1, keepdims=True), 1e-6), axis=0) if far.sum() > 1000 else np.ones(3) / 3
    t = np.maximum(t / max(float(t.max()), 1e-6), 1e-3)       # 地面がまっ黒でも、0 で割らない
    d = int(np.argmax(sum(cols.values()))); o = [i for i in range(3) if i != d]
    sc = np.min(A / t[None, None, :], axis=2)                 # 灰色の何倍まで入るか
    m = A - sc[:, :, None] * t[None, None, :]                  # はみ出した色
    w = np.clip((m[:, :, d] - np.maximum(m[:, :, o[0]], m[:, :, o[1]])) / np.maximum(m[:, :, d], 1e-6), 0, 1)
    move = m * (w * mask)[:, :, None]
    lead = max(envs, key=lambda k: float(envs[k].max()))
    for lid, env in envs.items():
        share = np.where(tot > 1e-6 * tot.max(), env / np.maximum(tot, 1e-12), 1.0 / len(envs))
        add = move * share[:, :, None]
        before = float((layers[lid] @ LUM).sum())
        layers[lid] = layers[lid] + add
        save_f16(out / f"{lid}.f16", layers[lid])
        lights[lid]["energy"] = round(float((layers[lid] @ LUM).mean()), 6)
        print(f"  {lid}: 灰色の面に残った灯りの色を、光の層へ移した（層の明るさ +{(add @ LUM).sum() / max(before, 1e-9):.1%}）")
    print(f"  この絵の灰色 {np.round(t, 3)}（灯りから遠い地面）")
    # 引きすぎ: 同じ所を照らす灯りが 2 つあると、「1 つ消した絵」がそれぞれ自分の分より多く消すので、層の合計が元の絵を超え、
    # 全部消した絵の赤が 0 に張りついて青緑になる。灰色の面では、灯りの色の成分を「ほかの成分から見た灰色の高さ」まで戻し、
    # どこでも、どの成分も 0 より下にならないように、超えた分を層の比で減らす
    S = sum(layers.values())
    A = P - S
    lvl = np.clip(np.min(np.stack([A[:, :, c] / t[c] for c in o], axis=2), axis=2), 0, None)
    need = np.maximum(-A, 0)
    need[:, :, d] = np.maximum(need[:, :, d], (lvl * t[d] - A[:, :, d]) * mask)
    need = np.minimum(need, S)
    if float(need.max()) > 0:
        frac = need / np.maximum(S, 1e-9)
        for lid in layers:
            cut = layers[lid] * frac
            layers[lid] = layers[lid] - cut
            save_f16(out / f"{lid}.f16", layers[lid])
            lights[lid]["energy"] = round(float((layers[lid] @ LUM).mean()), 6)
        print(f"  引きすぎを戻した: 層の合計の {float((need @ LUM).sum() / max((S @ LUM).sum(), 1e-9)):.1%}")
    return t


def fill_unlit(P, layers, lights, out, sigma=20.0, keep=0.8, gray=None):
    """③'''' 灯りがほとんど全部を占める所（灯りの芯、水たまりに映った灯り、赤く照らされた道）では、全部消した絵が
    0 に近い穴（青黒く見える）や、ノイズで色の偏ったまだら（緑がかる）になる。そこでは全部消した絵を、灯りの少ない
    近くの所の明るさから作り直し（明るさは、自分の残りと、まわりの keep 倍の大きい方。色は gray＝灯りから遠い地面の
    灰色。なければ近くの色。灯りのすそは層に入りきらず、近くの色は赤みを帯びるため）、差を光の層に戻す。
    灯りが全部点いたときの絵は元の絵のまま（層の合計 = 元の絵 − 作り直した全部消した絵）。"""
    S = sum(layers.values())
    A = np.maximum(P - S, 0)
    f = np.clip((S @ LUM) / np.maximum(P @ LUM, 1e-6), 0, 1)
    w = np.clip((0.75 - f) / 0.35, 0, 1) ** 2            # 灯りが 4 割までの所は、そのまま信じる
    wr = np.clip((0.3 - f) / 0.2, 0, 1) ** 2             # 色を借りるのは、灯りが 1 割までの所から（赤みの残りを借りない）
    def amb_of(s):
        wb = np.maximum(blur(wr, s), 1e-4)
        return np.stack([blur(A[:, :, c] * wr, s) for c in range(3)], axis=2) / wb[:, :, None], wb
    amb, wb = amb_of(sigma)
    amb2, _ = amb_of(sigma * 4)                          # 近くに信じられる所が少なければ、もっと広く
    t = np.clip(wb / 0.15, 0, 1)[:, :, None]
    amb = amb * t + amb2 * (1 - t)
    la, lb = A @ LUM, np.maximum(amb @ LUM, 1e-6)
    if gray is not None:
        g = np.asarray(gray, np.float32); amb = g[None, None, :] * (lb / max(float(g @ LUM), 1e-6))[:, :, None]
    Anew = amb * (np.maximum(la, keep * lb) / lb)[:, :, None]
    # 元の絵を超えないように、色を変えずに暗くする（成分ごとに切ると、切られない赤だけが残って赤くなる）
    Anew = Anew * np.minimum(1.0, np.min(P / np.maximum(Anew, 1e-9), axis=2))[:, :, None]
    Afix = A * w[:, :, None] + Anew * (1 - w[:, :, None])
    delta = Afix - (P - S)                               # + は層から減らす、− は層に足す
    lums = {lid: layers[lid] @ LUM for lid in layers}
    ltot = np.maximum(sum(lums.values()), 1e-9)
    for lid in layers:
        share = np.where(S > 1e-6, layers[lid] / np.maximum(S, 1e-9), (lums[lid] / ltot)[:, :, None])
        layers[lid] = np.maximum(layers[lid] - delta * share, 0)
        save_f16(out / f"{lid}.f16", layers[lid])
        lights[lid]["energy"] = round(float((layers[lid] @ LUM).mean()), 6)
    moved = float((np.abs(delta) @ LUM).sum() / max(float((S @ LUM).sum()), 1e-9))
    print(f"  灯りがほとんど全部の所で、全部消した絵をまわりの色から作り直した（層の明るさの {moved:.1%} を動かした）")


def split_lights(layers, lights, split, spec, cam, W, out):
    """③''' 1 枚の「消した絵」で 2 つ以上の灯りをまとめて消したとき（"split": {"far": {"farL": [x, y], "farR": [x, y]}}）、
    その光の層を、灯りごとに分ける。各点を、光る所までの画面の距離で分ける（1 / (距離² + 40²) の重み）。
    灯りのすぐ近く（笠のふち・柱）ははっきり分かれ、離れた所（道・塀）は近い方が少し多くなる。交互に点けると、光る側が入れ替わる。"""
    for src, targets in split.items():
        L = layers.pop(src)
        info = lights.pop(src)
        H, Wd = L.shape[:2]
        yy, xx = np.mgrid[0:H, 0:Wd].astype(np.float32)
        pw = float(spec.get("splitPower", 2)) / 2   # 大きいほど、灯りの側にはっきり分かれる
        ws = {t: 1.0 / ((xx - p[0]) ** 2 + (yy - p[1]) ** 2 + 40.0 ** 2) ** pw for t, p in targets.items()}
        tot = sum(ws.values())
        foot = spec.get("foot", {}).get(src)
        for t, p in targets.items():
            layers[t] = L * (ws[t] / tot)[:, :, None]
            save_f16(out / f"{t}.f16", layers[t])
            inf = {"at": list(p), "color": info["color"], "energy": round(float((layers[t] @ LUM).mean()), 6)}
            if cam and foot:
                h, y0, f, cx = cam["height"], cam["horizon"], cam["focal"], cam.get("cx", W / 2)
                z = h * f / max(foot[1] - y0, 1e-3)
                inf["pos"] = [round((p[0] - cx) * z / f, 3), round((y0 - p[1]) * z / f, 3), round(z, 3)]
            lights[t] = inf
        (out / f"{src}.f16").unlink(missing_ok=True)
        print(f"  {src} を {list(targets)} に分けた（光る所までの距離で）")


def make_props(art, P, layers, ground_rgb, props, size, out):
    """④ 動かす物（"props"。踏切の遮断棒など）を背景から外す。"plate" はその物を消した絵（同じ灯りの元の絵から描かせる）。
    物の型は、元の絵と plate の差（箱 box の中）。型の中と、濡れた所に映った物（ground の線で上下を返した所）は、
    背景を plate の色（まわりに合わせる）にし、光の層はまわりからなめらかに埋める。
    物の色と光の層は、まとめて 1 枚の props.f16（RGBA の half float）にしまう: 物ごとに 1 段、左から [元の絵 + 型 | 灯り 1 | 灯り 2 | ...]。
    撮影台は、物を支点（pivot）のまわりに回して、元の絵と同じ式（元 + Σ(強さ − 1) × 層）で塗り、濡れた所に映す。"""
    W, H = size
    Q = srgb_to_lin(load_srgb(art / props["plate"], size))
    g = lin_to_srgb(P) @ LUM
    dy, dx = measure_shift(g, lin_to_srgb(Q) @ LUM)
    if abs(dy) > 0.05 or abs(dx) > 0.05:
        Q = np.stack([ndimage.shift(Q[:, :, c], (dy, dx), order=3, mode="nearest") for c in range(3)], axis=2)
    d = np.abs(lin_to_srgb(P) - lin_to_srgb(Q)).max(axis=2)
    wet = ground_rgb[:, :, 1]
    ids = list(layers.keys())
    hole = np.zeros((H, W), np.float32)
    items, cells = {}, []
    for pid, it in props["items"].items():
        x0, y0, x1, y1 = (int(round(v)) for v in it["box"])
        s = ndimage.binary_closing(d[y0:y1, x0:x1] > it.get("thresh", 0.12), structure=np.ones((3, 3)), iterations=2)
        lab, n = ndimage.label(s)
        if n:
            sz = ndimage.sum(s, lab, range(1, n + 1))
            s = np.isin(lab, [i + 1 for i in range(n) if sz[i] >= 0.05 * sz.max()])
        # 縞の暗い所は差が小さいので、列ごとに上のふちから下のふちまで埋める（棒は細いので、厚みの 2 倍までに限る）
        cols = np.nonzero(s.any(axis=0))[0]
        th = np.median([np.ptp(np.nonzero(s[:, c])[0]) + 1 for c in cols]) if len(cols) else 0
        for c in cols:
            r = np.nonzero(s[:, c])[0]
            if np.ptp(r) + 1 <= 2 * th + 2:
                s[r.min(): r.max() + 1, c] = True
        m = np.zeros((H, W), np.float32)
        m[y0:y1, x0:x1] = s
        a = np.clip(blur(m, 0.7) * 1.15, 0, 1)
        # 支点: 棒の根もと（pivot: "left" なら左のはし）の、棒の太さのまん中
        xs = np.nonzero(m.any(axis=0))[0]
        if not len(xs):
            raise SystemExit(f"props.items.{pid} の box {it['box']} の中に、元の絵と plate の違いがありません（box の場所か、物を消した絵を見てください）")
        xe = int(xs.min()) if it.get("pivot", "left") == "left" else int(xs.max())
        ys = np.nonzero(m[:, max(xe - 3, 0): xe + 4].any(axis=1))[0]
        piv = it.get("at") or [float(xe), float(ys.mean())]
        yg = float(it["ground"])
        # 濡れた所の映り: 型を ground の線で上下に返して太らせ、濡れた所だけ
        ref = np.zeros((H, W), np.float32)
        yy = np.arange(H)
        src = np.clip((2 * yg - yy).round().astype(int), 0, H - 1)
        ref = m[src, :] * ((2 * yg - yy) >= 0)[:, None]
        ref = (ndimage.binary_dilation(ref > 0.5, structure=np.ones((3, 3)), iterations=it.get("reflGrow", 5)).astype(np.float32)
               * np.clip(wet * 4, 0, 1) * (yy > yg)[:, None])
        hole = np.maximum(hole, np.maximum(ndimage.binary_dilation(m > 0.5, iterations=2).astype(np.float32), ref))
        bx0, by0 = max(x0 - 4, 0), max(y0 - 4, 0)
        bx1, by1 = min(x1 + 4, W), min(y1 + 4, H)
        cells.append((pid, (bx0, by0, bx1, by1), a))
        items[pid] = {"box": [bx0, by0, bx1 - bx0, by1 - by0], "pivot": [round(piv[0], 1), round(piv[1], 1)], "ground": yg,
                      "tip": 1 if it.get("pivot", "left") == "left" else -1, "pixels": int(m.sum())}
        print(f"  {pid}: 型 {int(m.sum())} px、支点 {items[pid]['pivot']}、映りを消す所 {int(ref.sum())} px")
    # 背景を plate に: まわりとの色の比（型の外でぼかして測る）を plate にかけてから、穴の所だけ入れ替える
    hole = np.clip(blur(hole, 1.5) * 1.5, 0, 1)
    keep = 1 - np.clip(blur(hole, 1.0) * 3, 0, 1)
    num = np.stack([blur(P[:, :, c] * keep, 12) for c in range(3)], axis=2)
    den = np.stack([blur(Q[:, :, c] * keep, 12) for c in range(3)], axis=2)
    ratio = np.clip((num + 1e-4) / (den + 1e-4), 0.5, 2.0)
    Pn = P * (1 - hole[:, :, None]) + Q * ratio * hole[:, :, None]
    # 光の層は穴の外からなめらかに埋める（物の分の光は、物の段に移す）
    wk = np.clip(1 - hole, 0, 1)
    fillw = np.maximum(blur(wk, 8), 1e-3)[:, :, None]
    def fill(X):
        return np.stack([blur(X[:, :, c] * wk, 8) for c in range(3)], axis=2) / fillw
    # 穴の中では、全部消した絵をまわりから埋め、plate の色との差を、まわりの光の層の割合で分ける
    # （まわりの光をそのまま埋めると、plate が暗い所で引きすぎて、灯りを消したときに色がにじむ）
    fills = {lid: np.maximum(fill(layers[lid]), 0) for lid in ids}
    tot = sum(fills.values())
    A_fill = np.maximum(fill(np.maximum(P - sum(layers.values()), 0)), 0)
    S_t = np.clip(Pn - A_fill, 0, None)
    nlay = {}
    for lid in ids:
        share = fills[lid] / np.maximum(tot, 1e-9)
        nlay[lid] = layers[lid] * wk[:, :, None] + S_t * share * hole[:, :, None]
    # 物の段（左から 元の絵+型、灯りごとの層）
    cw = max(b[2] - b[0] for _, b, _ in cells)
    rows = []
    for pid, (bx0, by0, bx1, by1), a in cells:
        h, w = by1 - by0, bx1 - bx0
        row = np.zeros((h, cw * (1 + len(ids)), 4), np.float32)
        row[:, :w, :3] = P[by0:by1, bx0:bx1]
        row[:, :w, 3] = a[by0:by1, bx0:bx1]
        for j, lid in enumerate(ids):
            row[:, cw * (j + 1): cw * (j + 1) + w, :3] = layers[lid][by0:by1, bx0:bx1]
        items[pid]["row"] = sum(r.shape[0] for r in rows)
        rows.append(row)
    atlas = np.concatenate(rows, axis=0).astype(np.float16)
    atlas.tofile(out / "props.f16")
    for lid in ids:
        layers[lid] = nlay[lid]
        save_f16(out / f"{lid}.f16", nlay[lid])
    P8 = to8(lin_to_srgb(Pn))
    Image.fromarray(P8).save(out / "base.png")
    print(f"  物の段 props.f16 {atlas.shape[1]}×{atlas.shape[0]}（物 {len(cells)} つ × 灯り {len(ids)} + 1）")
    return srgb_to_lin(P8.astype(np.float32) / 255.0), {"items": items, "size": [atlas.shape[1], atlas.shape[0]], "cell": cw}


def check_spec(art: Path, name: str, s: dict) -> None:
    """art.json の書きまちがいと、ない絵を、計算を始める前に知らせる"""
    def bad(m):
        raise SystemExit(f"art.json の lights.{name}: {m}")

    def pic(k, v):
        if not isinstance(v, str):
            bad(f"{k} には、絵の場所を書きます（art からの場所。いまは {json.dumps(v, ensure_ascii=False)}）")
        if not (art / v).is_file():
            bad(f"{k} の絵がありません: {art / v}")

    def num(k, v, n=0, ok=is_num, kind="数"):   # n: 数がいくつ並ぶか（0 は数 1 つ）
        if not (isinstance(v, list) and len(v) == n and all(map(ok, v)) if n else ok(v)):
            bad(f"{k} は、{kind}{f' {n} つを [ ] に並べて' if n else 'で'}書きます（いまは {json.dumps(v, ensure_ascii=False)}）")
    pos, whole = (lambda x: is_num(x) and x > 0), (lambda x: type(x) is int)
    ratio = []                                         # 画面の割合（0〜1）で書いてある所。px として読むと、画面の左上のすみになる

    def px(k, v, n):
        """場所 v が割合でないか。n: 割合だったときに掛ける、画面の大きさ（v と同じ形）"""
        a, b = (v, n) if isinstance(v, list) else ([v], [n])
        if min(W, H) >= 100 and all(abs(x) <= 2 for x in a) and any(x % 1 for x in a):
            now = [round(x * y) for x, y in zip(a, b)]
            ratio.append(f"{k} は {json.dumps(v)}（割合のつもりなら {json.dumps(now if isinstance(v, list) else now[0])}）")

    def named(k, v, eg):
        if not isinstance(v, dict) or not v:
            bad(f'{k} は、名前を付けて {{ }} の中に書きます: {eg}')
        return v.items()
    if "base" not in s:
        bad('base（灯りが全部点いた、元の絵）がありません: "base": "src/light/base.png"')
    off = named("off", s.get("off"), '"off": {"lampL": "src/light/off_lampL.png"}')
    for k, v in [("base", s["base"]), *((f"off.{k}", v) for k, v in off), *((k, s[k]) for k in ("normal", "wet") if s.get(k))]:
        pic(k, v)
    if s.get("size"):
        num("size", s["size"], 2, lambda x: whole(x) and x > 0, "0 より大きい整数")
    with Image.open(art / s["base"]) as im:
        W, H = s.get("size") or im.size
    for g in ("at", "foot"):
        for k, v in named(g, s[g], f'"{g}": {{"lampL": [x, y]}}') if s.get(g) else ():
            if k not in s["off"]:
                bad(f"{g} の {k} が、off にありません（あるのは {'・'.join(s['off'])}）")
            num(f"{g}.{k}", v, 2)
            px(f"{g}.{k}", v, [W, H])
    for k in ("residual", "splitPower", "fill"):
        if s.get(k):
            num(k, s[k], 0, pos, "0 より大きい数")
    if s.get("neutral"):
        for n, v in enumerate(dict(named("neutral", s["neutral"], '"neutral": {"ground": true, "boxes": [[x0, y0, x1, y1]]}')).get("boxes") or [], 1):
            num(f"neutral.boxes の {n} つ目", v, 4, whole, "整数")
    if s.get("camera"):
        c = dict(named("camera", s["camera"], '"camera": {"height": 1.3, "horizon": 870, "focal": 2644}'))
        num("camera.horizon", c.get("horizon"))
        px("camera.horizon", c["horizon"], H)
        for k in ("height", "focal") if s.get("foot") else ():
            num(f"camera.{k}", c.get(k), 0, pos, "0 より大きい数")
        if is_num(c.get("focal")):
            px("camera.focal", c["focal"], W)
        if "cx" in c:
            num("camera.cx", c["cx"])
            px("camera.cx", c["cx"], W)
    for k, v in named("split", s["split"], '"split": {"far": {"farL": [x, y], "farR": [x, y]}}') if s.get("split") else ():
        if k not in s["off"]:
            bad(f"split の {k} が、off にありません（あるのは {'・'.join(s['off'])}）")
        for t, p in named(f"split.{k}", v, '{"farL": [x, y], "farR": [x, y]}'):
            num(f"split.{k}.{t}", p, 2)
            px(f"split.{k}.{t}", p, [W, H])
    if s.get("props"):
        p = dict(named("props", s["props"], '"props": {"plate": "src/light/plate.png", "items": {"armN": {"box": [x0, y0, x1, y1], "ground": 1135}}}'))
        pic("props.plate", p.get("plate"))
        for k, it in named("props.items", p.get("items"), '"items": {"armN": {"box": [x0, y0, x1, y1], "ground": 1135}}'):
            it = dict(named(f"props.items.{k}", it, '{"box": [x0, y0, x1, y1], "ground": 1135}'))
            num(f"props.items.{k}.box", it.get("box"), 4)
            num(f"props.items.{k}.ground", it.get("ground"))
            px(f"props.items.{k}.box", it["box"], [W, H, W, H])
            px(f"props.items.{k}.ground", it["ground"], H)
            if it.get("at"):
                num(f"props.items.{k}.at", it["at"], 2)
                px(f"props.items.{k}.at", it["at"], [W, H])
            if it.get("pivot", "left") not in ("left", "right"):
                bad(f"props.items.{k}.pivot は left か right です（いまは {json.dumps(it['pivot'], ensure_ascii=False)}）")
    if ratio:
        bad(f"場所は、画面の割合（0〜1）でなく、書き出す大きさ（{W}×{H}）の px で書きます:\n" + "\n".join(f"  {r}" for r in ratio))
    for k, v in (s.get("foot") or {}).items() if s.get("camera") else ():
        if v[1] <= s["camera"]["horizon"]:
            bad(f"foot.{k}（灯りの真下の地面の点）は、地平線（camera.horizon の {s['camera']['horizon']}）より下に書きます（いまは {json.dumps(v)}）")


def run_set(art: Path, name: str, spec: dict) -> None:
    base_path = art / spec["base"]
    with Image.open(base_path) as im:
        size = spec.get("size") or list(im.size)
    W, H = size
    out = art / "lights" / name
    out.mkdir(parents=True, exist_ok=True)
    P_s = load_srgb(base_path, size)
    P8 = to8(P_s)
    Image.fromarray(P8).save(out / "base.png")
    P = srgb_to_lin(P8.astype(np.float32) / 255.0)   # 撮影台が読むのと同じ 8 bit の元の絵から引く
    g = P_s @ LUM

    cam = spec.get("camera")
    lights, layers = {}, {}
    for lid, rel in spec["off"].items():
        O_s = load_srgb(art / rel, size)
        dy, dx = measure_shift(g, O_s @ LUM)
        O = srgb_to_lin(O_s)
        if abs(dy) > 0.05 or abs(dx) > 0.05:
            O = np.stack([ndimage.shift(O[:, :, c], (dy, dx), order=3, mode="nearest") for c in range(3)], axis=2)
        O, ratio, valid = match_color(P, O)
        L, kept, dropped, removed = clean(P - O, P)
        res_note = ""
        if spec.get("residual"):
            L, back = add_residual(P - O, L, float(spec["residual"]))
            res_note = f"、捨てた中の灯りの色のなめらかな光を {back:.1%} 戻した" if back else "、灯りの色が白に近いので戻さない"
        L = np.minimum(L, P)   # 元の絵より多くは引かない
        layers[lid] = L
        save_f16(out / f"{lid}.f16", L)
        lum = blur(L @ LUM, 4)
        at = spec.get("at", {}).get(lid)
        if at is None:
            y, x = np.unravel_index(np.argmax(lum), lum.shape)
            at = [int(x), int(y)]
        ax, ay = at
        (y0, y1), (x0, x1) = (np.clip([int(v) - 30, int(v) + 30], 0, n) for v, n in ((ay, H), (ax, W)))   # 画面の外の分は切る（負のままだと、反対側から数えてしまう）
        near = L[y0:y1, x0:x1].reshape(-1, 3).sum(axis=0)
        if not near.any():                                          # 光る所が画面の外にある灯りは、画面に入った光の全部から色を決める
            near = L.reshape(-1, 3).sum(axis=0)
        col = near / max(near.max(), 1e-9)
        info = {"at": at, "color": [round(float(c), 3) for c in col],
                "energy": round(float((L @ LUM).mean()), 6)}
        foot = spec.get("foot", {}).get(lid)
        if cam and foot:   # 真下の地面の点から距離を出し、光る所を 3D に
            h, y0, f, cx = cam["height"], cam["horizon"], cam["focal"], cam.get("cx", W / 2)
            d = max(foot[1] - y0, 1e-3)
            z = h * f / d
            info["pos"] = [round((ax - cx) * z / f, 3), round((y0 - ay) * z / f, 3), round(z, 3)]
        lights[lid] = info
        print(f"  {name}.{lid}: ずれ dy={dy:+.2f} dx={dx:+.2f} px、色の比 {np.round(ratio, 3)}（使った所 {valid:.0%}）、"
              f"かたまり {kept} 個を残し {dropped} 個を捨てた（光の {removed:.1%}）、光る所 {at}"
              + (f"、3D {info['pos']} m" if "pos" in info else "") + res_note)
        if not valid:
            print("    ⚠ この灯りの当たらない所が暗すぎて、消した絵の色を合わせられません。合わせずに引きました（_check.png で、光の層を見てください）")
        if not kept:
            print(f"    ⚠ 元の絵と {rel} の差から、光が見つかりません（灯りが消えていない絵か、別の灯りの絵ではないか、見てください）")

    if spec.get("split"):
        split_lights(layers, lights, spec["split"], spec, cam, W, out)

    # 地面（上を向いた面）と濡れ具合
    ground = np.zeros((H, W, 3), np.float32)
    if spec.get("normal"):
        n = load_srgb(art / spec["normal"], size) * 2 - 1
        n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-6
        gr = np.clip((n[:, :, 1] - 0.72) / 0.15, 0, 1)
        if cam:
            gr[: int(cam["horizon"]) + 2] = 0
        ground[:, :, 0] = blur(gr, 1.2)
    if spec.get("wet"):
        ground[:, :, 1] = blur(load_srgb(art / spec["wet"], size) @ LUM, 1.0)
    Image.fromarray(to8(ground)).save(out / "ground.png")

    gray = None
    if spec.get("neutral"):
        gray = strip_neutral(P, layers, lights, spec["neutral"], ground[:, :, 0], out)
    if spec.get("fill"):
        fill_unlit(P, layers, lights, out, sigma=float(spec["fill"]), gray=gray)

    meta = {"size": [W, H], "lights": lights, "camera": cam, "order": list(layers.keys())}
    if spec.get("props"):
        P, meta["props"] = make_props(art, P, layers, ground, spec["props"], size, out)
        P8 = to8(lin_to_srgb(P))
    json.dumps(meta, allow_nan=False)                  # 数でない値（NaN）が入っていたら、ここで止まる
    write_json(out / "meta.json", meta)

    # 確かめ用の一覧: 元の絵・全部消した絵・光の層（4 倍）
    alloff = np.maximum(P - sum(layers.values()), 0)
    tiles = [P8, to8(lin_to_srgb(alloff))] + [to8(lin_to_srgb(L * 4)) for L in layers.values()]
    tw, th = 640, int(640 * H / W)
    cols = 3
    sheet = Image.new("RGB", (tw * cols, th * ((len(tiles) + cols - 1) // cols)))
    for i, t in enumerate(tiles):
        sheet.paste(Image.fromarray(t).resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    sheet.save(out / "_check.png")
    print(f"  → {out}（元の絵・全部消した絵・光の層 ×4 を _check.png に）")


def pose_rims(art: Path, P: dict) -> None:
    """人物のポーズの絵ごとに、灯りのふちの明かりの絵を作る（art.json の poses[].rims）。灯りが人物のうしろや横にあると、
    こちらから見えるのは、灯りの側の輪郭だけが光る姿になる。描かせた絵に光を描き込ませると、絵ごとに当たり方が変わってちらつくので、
    絵の形（緑を抜いた透明度）から、決めた向きのふちだけを光らせる。
    "rims": {"red": {"dir": [-1, -0.5], "width": 5, "soft": 1.5, "color": [1, 0.12, 0.06], "amount": 0.6, "power": 1.5,
                     "top": 0, "bottom": 1}}
      dir: 光が来る向き（画面の上で。[-1, 0] は左から、[0, -1] は上から）。power: 向きの絞り（大きいほど、真正面のふちだけ）
      width: ふちの帯の幅（元の絵の px）、soft: ぼかし（px）、amount: 強さ（リニア）
      top・bottom: 光る高さ（人物の背の割合。0 が頭のてっぺん、1 が足の裏）。外へは背の 1 割でなめらかに消える
    → src/draw/rim/<人>_<ポーズ>_<名前>.png（台紙の大きさ。リニアの値を sRGB で 8 bit）。scene.json の層の glow の src に
      "src/draw/rim/<人>_{pose}_<名前>.png" と書くと、見せているポーズの絵が使われる。"""
    from .art import cut
    from .draw import pose_cels
    cels = pose_cels(art, P)[0]
    out = art / "src" / "draw" / "rim"
    out.mkdir(parents=True, exist_ok=True)
    for pose, rel in cels.items():
        f = art / rel
        if not f.exists():
            continue
        a = np.asarray(cut(f, "green"))[..., 3].astype(np.float32) / 255.0
        ys = np.nonzero(a.max(1) > 0.5)[0]
        if len(ys) == 0:
            continue
        top, bot = ys[0], ys[-1]
        t = (np.arange(a.shape[0], dtype=np.float32)[:, None] - top) / max(1, bot - top)
        for rid, R in P["rims"].items():
            w = float(R.get("width", 5))
            band = np.clip(a - ndimage.grey_erosion(a, size=(int(2 * w + 1),) * 2), 0, 1)
            sa = blur(a, max(1.0, w / 2))
            gy, gx = np.gradient(sa)
            n = np.hypot(gx, gy) + 1e-6
            d = np.array(R.get("dir", [-1, 0]), np.float32)
            d /= np.linalg.norm(d)
            face = np.clip((-gx * d[0] - gy * d[1]) / n, 0, 1) ** float(R.get("power", 1.5))   # 外向きの向きが光の来る向き
            h0, h1 = float(R.get("top", 0)), float(R.get("bottom", 1))
            hf = np.clip((t - h0) / 0.1 + 1, 0, 1) * np.clip((h1 - t) / 0.1 + 1, 0, 1)
            rim = blur(band * face, float(R.get("soft", 1.5))) * a * hf * float(R.get("amount", 0.5))
            col = np.array(R.get("color", [1, 1, 1]), np.float32)
            Image.fromarray(to8(lin_to_srgb(np.clip(rim[..., None] * col, 0, 1)))).save(out / f"{P['name']}_{pose}_{rid}.png")
    print(f"[rims] {P['name']}: {len(cels)} 枚 × {len(P['rims'])}（{'、'.join(P['rims'])}）→ src/draw/rim/")


def shown_wide(scene: Path, cfg: dict, name: str) -> tuple:
    """灯りの組 name の絵が、画面にどう写るか → (いちばん寄る所での絵の横幅（画面の px）, はしが黒く見える側と px, scene.json に層があるか)。
    scene.json にまだその層がなければ、横幅は画面いっぱいとみる"""
    from .bgguide import now_lights, scene_windows
    from .scene import Scene
    data = read_json(scene / "scene.json") if (scene / "scene.json").is_file() else {}
    recs, wide, dark = [], 0.0, {}
    if any(isinstance(L, dict) and L.get("type") == "lights" for L in data.get("layers") or []):
        try:
            recs = scene_windows(Scene(scene))[0]
        except SystemExit:                             # scene.json が書きかけ。書き間違いは、撮るときに知らせる
            pass
    for r in recs:
        L = r["layer"]
        if L.get("type") == "lights" and (L.get("set") or L["id"]) == name and r["win"]:
            p, over, _, up = now_lights(r, scene / "art", cfg, data.get("frameFit"))
            with Image.open(p) as im:
                wide = max(wide, up * im.width)
            dark = {k: max(v, dark.get(k, 0)) for k, v in {**dark, **over}.items()}
    return wide or float((data.get("size") or [1920, 1080])[0]), dark, bool(wide)


def tell_set(scene: Path, cfg: dict, name: str, spec: dict) -> None:
    """元の絵と灯りを消した絵が小さくて、画面のはしが黒くなるか、大きく引きのばすなら、知らせる（大きさごとに 1 行）。縦横比が違う絵も"""
    data = read_json(scene / "scene.json") if (scene / "scene.json").is_file() else {}
    page = [round(v) for v in (cfg["view"][2:] if cfg.get("view") else cfg.get("frame") or data.get("size") or [1920, 1080])]
    with Image.open(scene / "art" / spec["base"]) as im:
        w, h = spec.get("size") or im.size
    (wide, dark, placed), by, where = shown_wide(scene, cfg, name), {}, "画面で"
    if (w < page[0] or h < page[1]) and (dark or not placed):      # 画面の台紙より小さく書き出した絵は、のばされずに、左上に寄せて置かれる
        same = abs(off_by((w, h), page)) <= 0.03
        px = [k for k in ("at", "foot", "camera", "split", "props") if spec.get(k)]
        print(f"  ⚠ {name}: 灯りの組は {w}×{h} で、画面の台紙（{page[0]}×{page[1]}）より小さいので、まわりが黒く見えます"
              + (f"（{'・'.join(f'{k}に {v:.0f} px' for k, v in dark.items())}）" if dark else "") + "。"
              + (f"lights の {name} に \"size\": [{page[0]}, {page[1]}] と書いて、もう一度動かすと、台紙いっぱいに書き出します"
                 + (f"（{'・'.join(px)} の px も、その大きさで書き直す）" if px else "")
                 if same else f"縦横比が違うので、台紙と同じ {page[0]}:{page[1]} で描き直してください"))
        if same:                                       # size を書いたあと、どれだけ引きのばすか
            wide, where = shown_wide(scene, {**cfg, "lights": {**cfg["lights"], name: {**spec, "size": page}}}, name)[0], "台紙いっぱいに書き出すと、画面で"
    for rel in dict.fromkeys([spec["base"], *spec["off"].values()]):
        with Image.open(scene / "art" / rel) as im:
            by.setdefault(im.size, []).append(scene / "art" / rel)
    odd = [f"{p.name} は {a}×{b}" for (a, b), ps in by.items() for p in ps if abs(off_by((a, b), (w, h))) > 0.03]
    if odd:                                            # 縦と横を別々の倍率でのばすので、灯りや物の場所が元の絵とずれる
        print(f"  ⚠ {name}: 書き出す大きさ（{w}×{h}）と縦横比が違う絵があります（{'・'.join(odd)}）。のばして合わせるので、形と場所が元の絵とずれます。同じ縦横比で描き直してください")
    tall = wide * h / w
    for (a, b), ps in by.items():
        small = tell_small(ps[0], max(wide / a, tall / b), f"（ほか {len(ps) - 1} 枚も同じ大きさ）" if len(ps) > 1 else "",
                           "下書きには使えますが、仕上げは <4K>で描き直してください（元の絵と、灯りを消した絵の全部を、同じ大きさで）", where=where)
        if small:
            print(f"  {small}")


def run(scene_dir: str, only: list[str] | None = None) -> None:
    scene = Path(scene_dir).resolve()
    art = scene / "art"
    A = read_json(art / "art.json")
    spec = A.get("lights") or {}
    people = [P for P in A.get("poses", []) if P.get("rims")]
    for where, D, eg in [("lights", spec, '"lights": {"bg": {"base": "src/light/base.png", "off": {"lampL": "src/light/off_lampL.png"}}}'),
                         *((f"poses の {P.get('name')} の rims", P["rims"], '"rims": {"red": {"dir": [-1, -0.5], "color": [1, 0.12, 0.06]}}') for P in people)]:
        if not isinstance(D, dict) or not all(isinstance(s, dict) for s in D.values()):
            raise SystemExit(f"art.json の {where} は、[ ] の並びでなく、名前を付けて書きます: {eg}")
    if not spec and not people:
        raise SystemExit("art.json に \"lights\" も poses[].rims もありません")
    must_know(only, [*spec, *(P["name"] for P in people), *(["rims"] if people else [])], what="lights の組と、poses の rims のある人")
    for name, s in spec.items():
        if only and name not in only:
            continue
        print(f"[lights] {name}")
        check_spec(art, name, s)
        run_set(art, name, s)
        tell_set(scene, A, name, s)
    for P in people:
        if only and P["name"] not in only and "rims" not in only:
            continue
        pose_rims(art, P)
