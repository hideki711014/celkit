"""Nano Banana 3 で、緑の背景の絵を切り抜かせる（cutout）・顔の口や目の所だけ描き直させる（faces）・
背景を層に分けさせる（split）。お金がかかる。

art.json の書き方:
  "cels":  [{"name": "up", "src": "src/up.png", "key": "nb3"}]       // この絵を Nano Banana 3 で切り抜く
  "poses": [{"name": "hikari", "key": "nb3", ...}]                  // この人のポーズの絵（描かせた中割りも）をすべて
      切り抜いた絵は art/cutout/ にしまう（元の絵が変わると、切り抜き直しが要る）。
      "rgb": "source"（既定）なら、透明度とふちの色だけを切り抜きから取り、中の色は元の絵のまま（顔の差し替えとずれない）。
      "rgb": "nb3" なら、切り抜きの絵をそのまま使う。"cutoutNote": 英語の一言（切り抜きで残してほしい細かい所など）を足せる。
  "faces": [{"name": "hikari_mouth", ..., "variants": {"X": null},
             "redraw": {"A": "Her mouth is open a medium amount ...",
                        "E": {"prompt": "... opened only a little ...", "like": "A"}}}]
      box（または "editBox"）の所だけを白くした型で、基準の顔を描き直させる。型の外はほとんど変わらない。
      "like": 先に描いた差し替えを見本に付ける（形がそろう）。できた絵は variants に書いた所、
      書いていなければ src/faces/<name>_<キー>.png に置き、art のときに variants に足される。
  "splits": [{"name": "sunset", "src": "src/sunset.png",
              "layers": [{"name": "sky", "prompt": "the sky with the clouds and the whole round setting sun"},
                         {"name": "mountains", "prompt": "the purple mountain ranges. Continue their bottom a little below ..."}]}]
      1 枚の背景を、奥から手前の順に層に分けさせる（いちばん奥は透けない絵、ほかは透明な背景）。隠れていた所も描き足させる。
      できた層は src/split/<name>/<層の名前>.png（"out" で変えられる）。cels に "key": "alpha" で入れて使う。
      "style": 絵の描き方の一言（英語。既定はアニメ映画の手描きの背景）。"size"（既定 2K）・"thinking"（既定 high）。
      層は元の絵と同じ大きさにそろえる。"keepSize": true なら返ってきた大きさのまま（2K なら 16:9 で 2720×1530。art.json の frame も合わせる）。
"""
from __future__ import annotations

import hashlib
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from . import nb3
from .art import own_alpha
from .util import Before, must_know, read_json, read_kept, write_json

CUTOUT_PROMPT = ("Remove the flat green background and isolate everything else on a transparent background. "
                 "Keep the drawing exactly as it is: every line, color, position and size unchanged. "
                 "Keep the fine details at the edges, such as the tips of hair and thin strands.")
FACE_PROMPT = ("Edit ONLY inside the masked area. The image is an enlarged crop of a face from a hand-drawn anime cel: "
               "keep the identical art style, line weight, colors and flat cel shading, and keep the background color "
               "exactly as it is. ")
LIKE_PROMPT = ("Image 3 shows the same face with another drawing made for this set. Draw it in the SAME way "
               "(the same shapes of the lines, the same colors, the same place on the face), changed only as follows: ")


# ---- 切り抜き -------------------------------------------------------------------------------

def cutout_path(art: Path, rel: str) -> Path:
    """元の絵（art からの相対パス）の切り抜きをしまう所。名前に元の絵の中身の印を入れる（元の絵が変わると別の名前になる）。"""
    sha = hashlib.sha1((art / rel).read_bytes()).hexdigest()[:10]
    stem = Path(rel).with_suffix("").as_posix().replace("/", "__")
    return art / "cutout" / f"{stem}.{sha}.png"


def _gray(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def load_cutout(art: Path, rel: str, rgb: str = "source") -> tuple[Image.Image, dict] | None:
    """しまってある切り抜きを、元の絵と同じ大きさ・位置にして返す（まだなければ None）。"""
    from .art import _align
    f = cutout_path(art, rel)
    if not f.is_file():
        return None
    src = np.asarray(Image.open(art / rel).convert("RGB")).astype(np.float32)
    h, w = src.shape[:2]
    im = Image.open(f).convert("RGBA")
    if im.size != (w, h):  # 透明な所の色が混ざらないように、透明度を掛けてから縮める
        im = im.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA")
    c = np.asarray(im).astype(np.float32)
    c[..., 3] = np.where(c[..., 3] < 16, 0, c[..., 3])  # ほぼ透明な所は空にする（Google の説明どおり）
    # 位置合わせ: 緑の上に置いた切り抜きと、元の絵を重ねる
    a = c[..., 3:] / 255
    comp = c[..., :3] * a + np.array([0, 255, 0], np.float32) * (1 - a)
    dx, dy = _align(_gray(src), _gray(comp))
    info = {"shift": [dx, dy]}
    if abs(dx) <= 12 and abs(dy) <= 12:
        c = np.roll(c, (dy, dx), axis=(0, 1))
    else:
        info["shiftIgnored"] = True
    a = c[..., 3] / 255
    spill = src[..., 1] - np.maximum(src[..., 0], src[..., 2])
    solid = (a > 0.98) & (spill < 40)
    info["diff"] = round(float(np.abs(src - c[..., :3]).mean(2)[solid].mean()) if solid.any() else 0.0, 1)
    if rgb == "source":
        # 中の色は元の絵のまま。ふち（透けている所から 2 px）と、元の絵が緑なのに切り抜きでは埋まっている所だけ、切り抜きの色
        band = ndimage.binary_dilation(a < 0.98, iterations=2)
        wgt = np.maximum(np.clip(ndimage.gaussian_filter(band.astype(np.float32), 1.0) * 2, 0, 1), band)
        wgt = np.where(spill >= 40, 1.0, wgt)[..., None]
        c[..., :3] = src * (1 - wgt) + c[..., :3] * wgt
    return Image.fromarray(c.clip(0, 255).astype(np.uint8), "RGBA"), info


def _cutout_targets(art: Path, spec: dict) -> list[dict]:
    from .draw import pose_cels
    out = []
    for c in spec.get("cels", []):
        if c.get("key") == "nb3":
            out.append({"name": c["name"], "group": c["name"], "src": c["src"], "note": c.get("cutoutNote")})
    for P in spec.get("poses", []):
        if P.get("key") != "nb3":
            continue
        cels = pose_cels(art, P)[0]
        for pose, src in cels.items():
            if own_alpha(art / src):  # もう透明な所を持つ絵は切り抜かない
                continue
            out.append({"name": f"{P['name']}_{pose}", "group": P["name"], "src": src, "note": P.get("cutoutNote")})
    seen, uniq = set(), []
    for t in out:
        if t["src"] not in seen:
            seen.add(t["src"])
            uniq.append(t)
    return uniq


def cutout_run(scene_dir: str, only: list[str] | None = None, redo: list[str] | None = None,
               jobs: int = 2, dry: bool = False) -> None:
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    pick = lambda t, names: names and (t["name"] in names or t["group"] in names or "all" in names)
    todo, every = [], _cutout_targets(art, spec)
    for opt, names in (("--only", only), ("--redo", redo)) if every else ():
        must_know(names, [*(n for t in every for n in (t["name"], t["group"])), "all"], opt, '切り抜く絵（"key": "nb3"）')
    for t in every:
        if only and not pick(t, only):
            continue
        done = cutout_path(art, t["src"]).is_file()
        if done and not pick(t, redo):
            print(f"  {t['name']}: もう切り抜いてある（やり直すなら --redo {t['name']}）")
            continue
        todo.append(t)
    if not todo:
        if not every:
            print("  切り抜く絵はありません（art.json の cels・poses に \"key\": \"nb3\" を書くと切り抜きます）")
        return
    print(f"  Nano Banana 3 で {len(todo)} 枚切り抜きます（1 枚およそ 0.06 ドル、20〜40 秒）")
    if dry:
        for t in todo:
            print(f"    {t['name']}: {t['src']}")
        return
    before = Before(art)

    def one(t):
        src = Image.open(art / t["src"]).convert("RGB")
        prompt = CUTOUT_PROMPT + (" " + t["note"] if t.get("note") else "")
        ims, usage = nb3.generate(prompt, [nb3.png_bytes(src)], size="2K", aspect=nb3.nearest_aspect(*src.size),
                                  background="transparent")
        im = ims[0].convert("RGBA")
        lo = int(np.asarray(im)[..., 3].min())
        before.image(im, cutout_path(art, t["src"]))
        return t, usage, lo

    total = 0.0
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        for t, usage, lo in ex.map(one, todo):
            total += usage["dollars"]
            _, info = load_cutout(art, t["src"])
            warn = []
            if lo > 0:
                warn.append("透明な所がない（緑のまま返った）")
            if info.get("shiftIgnored"):
                warn.append(f"位置が {info['shift']} px ずれていて合わせられない")
            if info["diff"] > 12:
                warn.append("色が元の絵とかなり違う")
            print(f"  {t['name']}: {usage['seconds']:.0f} 秒、約 {usage['dollars']:.2f} ドル。位置のずれ {info['shift']} px、"
                  f"色の差 {info['diff']}" + (f"  ⚠ {'・'.join(warn)}" if warn else ""))
    print(f"  合わせて約 {total:.2f} ドル。セルにするのは python -m celkit art")


# ---- 顔の差し替え ---------------------------------------------------------------------------

def face_variant_path(F: dict, key: str) -> str:
    return (F.get("variants") or {}).get(key) or f"src/faces/{F['name']}_{key}.png"


def _face_scale(cw: int, ch: int) -> int:
    """顔の切り出しを何倍にして送るか（Nano Banana 3 は 512 px より小さい絵を受けないので、短い辺を 1000 px くらいに）。"""
    s = max(1, math.ceil(1000 / min(cw, ch)))
    return max(1, min(s, 2048 // max(cw, ch)))


def faces_run(scene_dir: str, only: list[str] | None = None, redo: list[str] | None = None, dry: bool = False) -> None:
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    hit = lambda names, F, k: names and (F["name"] in names or f"{F['name']}.{k}" in names or "all" in names)
    todo, mine = [], [F for F in spec.get("faces", []) if F.get("redraw")]
    if mine:
        must_know(only, [*(F["name"] for F in mine), "all"], what="描き直す所（faces の redraw）")
        must_know(redo, [*(n for F in mine for n in (F["name"], *(f"{F['name']}.{k}" for k in F["redraw"]))), "all"], "--redo", "描き直す所（faces の redraw）")
    for F in spec.get("faces", []):
        if not F.get("redraw") or (only and not hit(only, F, "")):
            continue
        R = {k: ({"prompt": v} if isinstance(v, str) else v) for k, v in F["redraw"].items()}
        # 見本（like）にする差し替えを先に描く
        order, seen = [], set()

        def visit(k, stack=()):
            if k in seen:
                return
            if k in stack:
                raise SystemExit(f"{F['name']}: redraw の like が輪になっています（{k}）")
            like = R[k].get("like")
            if like:
                if like in R:
                    visit(like, stack + (k,))
                elif not (art / face_variant_path(F, like)).is_file():
                    raise SystemExit(f"{F['name']}.{k}: 見本の {like} の絵がありません")
            seen.add(k)
            order.append(k)
        for k in R:
            visit(k)
        for k in order:
            out = art / face_variant_path(F, k)
            if out.is_file() and not hit(redo, F, k):
                print(f"  {F['name']}.{k}: もう描いてある（描き直すなら --redo {F['name']}.{k}）")
                continue
            todo.append((F, k, R[k]))
    if not todo:
        if not any(F.get("redraw") for F in spec.get("faces", [])):
            print("  描き直す顔の差し替えはありません（art.json の faces に \"redraw\" を書くと描き直します）")
        return
    print(f"  Nano Banana 3 で {len(todo)} 枚描き直します（1 枚およそ 0.06 ドル、20 秒ほど）")
    if dry:
        for F, k, r in todo:
            print(f"    {F['name']}.{k}: {r['prompt'][:70]}…")
        return
    total, before = 0.0, Before(art)
    for F, k, r in todo:
        cx, cy, cw, ch = F["crop"]
        ex, ey, ew, eh = r.get("editBox") or F.get("editBox") or F["box"]
        if not (cx <= ex and cy <= ey and ex + ew <= cx + cw and ey + eh <= cy + ch):
            raise SystemExit(f"{F['name']}.{k}: 描き直す所 {[ex, ey, ew, eh]} が crop {F['crop']} からはみ出しています")
        s = _face_scale(cw, ch)
        base = Image.open(art / F["base"]).convert("RGB").crop((cx, cy, cx + cw, cy + ch)).resize((cw * s, ch * s), Image.LANCZOS)
        mask = Image.new("L", base.size, 0)
        mask.paste(255, ((ex - cx) * s, (ey - cy) * s, (ex - cx + ew) * s, (ey - cy + eh) * s))
        refs, prompt = [], FACE_PROMPT
        if r.get("like"):
            ref = Image.open(art / face_variant_path(F, r["like"])).convert("RGB").resize(base.size, Image.LANCZOS)
            refs.append(nb3.png_bytes(ref))
            prompt += LIKE_PROMPT
        prompt += r["prompt"]
        ims, usage = nb3.generate(prompt, refs, base=nb3.png_bytes(base), mask=nb3.png_bytes(mask),
                                  size="1K" if max(base.size) <= 1100 else "2K")
        im = ims[0].convert("RGB")
        if im.size != base.size:
            im = im.resize(base.size, Image.LANCZOS)
        out = art / face_variant_path(F, k)
        before.image(im, out)
        d = np.abs(np.asarray(im).astype(np.float32) - np.asarray(base).astype(np.float32)).mean(2)
        outside = float(d[np.asarray(mask) < 128].mean())
        total += usage["dollars"]
        print(f"  {F['name']}.{k}: {usage['seconds']:.0f} 秒、約 {usage['dollars']:.2f} ドル → {out.relative_to(art).as_posix()}"
              f"（型の外の変わり方 {outside:.1f}" + ("  ⚠ 型の外まで変わった" if outside > 3 else "") + "）")
    print(f"  合わせて約 {total:.2f} ドル。差し替えにするのは python -m celkit art")


# ---- 背景を層に分ける -----------------------------------------------------------------------

SPLIT_PROMPT = ("Decompose this image into {n} separate full-canvas registered layers, keeping every element at its EXACT "
                "original pixel coordinates and scale (do not re-center, enlarge, or crop any layer). {style} "
                "The layers will be placed at different distances from a moving camera (like a multiplane camera), "
                "so nearer layers slide over farther ones and each layer must be complete on its own. "
                "Return the layers in this order, from the farthest to the nearest:\n")
SPLIT_STYLE = ("It is a hand-painted background for an animated film; keep the same painting style, colors and light "
               "in every layer.")


def _split_layers(S: dict) -> list[dict]:
    out = []
    for i, L in enumerate(S["layers"]):
        L = {"prompt": L} if isinstance(L, str) else dict(L)
        L.setdefault("name", f"layer{i}")
        out.append(L)
    if len(out) < 2:
        raise SystemExit(f"{S['name']}: layers は 2 つ以上書いてください")
    return out


def split_prompt(S: dict) -> str:
    layers = _split_layers(S)
    text = SPLIT_PROMPT.format(n=len(layers), style=S.get("style", SPLIT_STYLE))
    for i, L in enumerate(layers):
        if i == 0:
            text += (f"({i}) Layer {i} (fully opaque): ONLY {L['prompt']} Fill it in across the whole canvas, "
                     f"everywhere the nearer layers were.\n")
        else:
            text += f"({i}) Layer {i} (isolated on a transparent background): ONLY {L['prompt']}\n"
    return text


def _split_sheet(src: Image.Image, ims: list[Image.Image], names: list[str], stack: Image.Image, diff: np.ndarray) -> Image.Image:
    """層を 1 枚ずつ灰色と濃い紺の上に置いた一覧と、重ね直した絵・元の絵との差（明るい所ほど違う）。"""
    from PIL import ImageDraw
    W, H = src.size
    tw = 560
    th = round(H * tw / W)
    rows = len(ims) + 1
    sheet = Image.new("RGB", (tw * 2 + 30, (th + 36) * rows + 10), (30, 30, 30))
    dr = ImageDraw.Draw(sheet)
    for i, (im, n) in enumerate(zip(ims, names)):
        small = im.convert("RGBa").resize((tw, th), Image.LANCZOS).convert("RGBA")
        for j, bg in enumerate([(128, 128, 128, 255), (20, 24, 60, 255)]):
            b = Image.new("RGBA", (tw, th), bg)
            b.alpha_composite(small)
            sheet.paste(b.convert("RGB"), (10 + j * (tw + 10), 10 + i * (th + 36) + 24))
        dr.text((12, 10 + i * (th + 36) + 6), f"{i}: {n}", fill=(255, 255, 255))
    y = 10 + len(ims) * (th + 36) + 24
    sheet.paste(stack.convert("RGB").resize((tw, th), Image.LANCZOS), (10, y))
    sheet.paste(Image.fromarray(np.clip(diff * 4, 0, 255).astype(np.uint8)).convert("RGB").resize((tw, th)), (20 + tw, y))
    dr.text((12, y - 18), "restack / diff x4", fill=(255, 255, 255))
    return sheet


def split_run(scene_dir: str, only: list[str] | None = None, redo: list[str] | None = None, dry: bool = False) -> None:
    art = Path(scene_dir).resolve() / "art"
    spec = read_json(art / "art.json")
    todo = []
    for opt, names in (("--only", only), ("--redo", redo)) if spec.get("splits") else ():
        must_know(names, [*(S["name"] for S in spec["splits"]), "all"], opt, "層に分ける絵（splits）")
    for S in spec.get("splits", []):
        if only and S["name"] not in only and "all" not in only:
            continue
        layers = _split_layers(S)
        out = art / S.get("out", f"src/split/{S['name']}")
        rec_f = out / "_split.json"
        sha = hashlib.sha1((art / S["src"]).read_bytes()).hexdigest()[:10]
        prompt = split_prompt(S)
        again = redo and (S["name"] in redo or "all" in redo)
        if rec_f.is_file() and all((out / f"{L['name']}.png").is_file() for L in layers) and not again:
            rec = read_kept(rec_f)
            why = [w for w, bad in (("元の絵が変わった", rec.get("sha") != sha), ("頼む文が変わった", rec.get("prompt") != prompt)) if bad] if rec else [f"いつの絵から分けたかの控え（{rec_f}）が読めない"]
            print(f"  {S['name']}: もう分けてある" + (f"（⚠ {'・'.join(why)}。分け直すなら --redo {S['name']}）" if why
                                                   else f"（分け直すなら --redo {S['name']}）"))
            continue
        todo.append((S, layers, out, sha, prompt))
    if not todo:
        if not spec.get("splits"):
            print("  分ける絵はありません（art.json に \"splits\" を書くと、背景を層に分けます）")
        return
    print(f"  Nano Banana 3 で {len(todo)} 枚を層に分けます（層 1 枚がおよそ 0.06 ドル、4 層で 1〜2 分）")
    for S, layers, out, sha, prompt in todo:
        if dry:
            print(f"    {S['name']}: {S['src']} → {len(layers)} 層（{'・'.join(L['name'] for L in layers)}）\n" + prompt)
            continue
        src = Image.open(art / S["src"]).convert("RGB")
        ims, usage = nb3.generate(prompt, [nb3.png_bytes(src)], size=S.get("size", "2K"),
                                  aspect=S.get("aspect") or nb3.nearest_aspect(*src.size), thinking=S.get("thinking", "high"))
        out.mkdir(parents=True, exist_ok=True)
        if len(ims) != len(layers):
            for i, im in enumerate(ims):
                im.save(out / f"_got_{i}.png")
            raise SystemExit(f"  {S['name']}: {len(layers)} 層を頼んだのに {len(ims)} 枚返りました（{out.relative_to(art).as_posix()}/_got_*.png）。"
                             f"層の書き方を見直して --redo {S['name']}")
        size = ims[0].size if S.get("keepSize") else src.size  # keepSize: 返ってきた大きさのまま（元の絵より大きい。frame も合わせる）
        if size != src.size:
            src = src.resize(size, Image.LANCZOS)
        fixed = []
        for i, (im, L) in enumerate(zip(ims, layers)):
            im = im.convert("RGBA")
            if im.size != src.size:  # 透明な所の色が混ざらないように、透明度を掛けてから合わせる
                im = im.convert("RGBa").resize(src.size, Image.LANCZOS).convert("RGBA")
            a = np.asarray(im).copy()
            a[..., 3] = np.where(a[..., 3] < 16, 0, a[..., 3])  # ほぼ透明な所は空にする
            if i == 0:
                a[..., 3] = 255  # いちばん奥は透けない絵にする
            im = Image.fromarray(a, "RGBA")
            fixed.append(im)
        before = Before(art)
        for i, (im, L) in enumerate(zip(fixed, layers)):
            before.image(im.convert("RGB") if i == 0 else im, out / f"{L['name']}.png")
        stack = Image.new("RGBA", src.size, (0, 0, 0, 255))
        for im in fixed:
            stack.alpha_composite(im)
        diff = np.abs(np.asarray(src).astype(np.float32) - np.asarray(stack.convert("RGB")).astype(np.float32)).mean(2)
        _split_sheet(src, fixed, [L["name"] for L in layers], stack, diff).save(out / "_check.png")
        rec = {"src": S["src"], "sha": sha, "layers": [L["name"] for L in layers], "prompt": prompt,
               "seconds": usage["seconds"], "dollars": usage["dollars"]}
        write_json(out / "_split.json", rec)
        rel = out.relative_to(art).as_posix()
        print(f"  {S['name']}: {usage['seconds']:.0f} 秒、約 {usage['dollars']:.2f} ドル → {rel}/（一覧は _check.png）")
        print(f"    重ね直しと元の絵の差: 平均 {diff.mean():.1f}、差 24 超 {100 * (diff > 24).mean():.1f}%"
              + ("  ⚠ 元の絵とかなり違う" if diff.mean() > 10 else ""))
        for im, L in zip(fixed[1:], layers[1:]):
            al = np.asarray(im)[..., 3]
            print(f"    {L['name']}: 見える所 {100 * (al > 15).mean():.0f}%")
        print("    art.json に入れる例:\n"
              + f'      "copies": [{{"name": "{layers[0]["name"]}", "src": "{rel}/{layers[0]["name"]}.png"}}]\n'
              + "      \"cels\": [" + ",\n               ".join(
                  f'{{"name": "{L["name"]}", "src": "{rel}/{L["name"]}.png", "key": "alpha"}}' for L in layers[1:]) + "]")
