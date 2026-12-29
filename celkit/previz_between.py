"""プリビズの原画と原画の間（中割り）を描かせる（python -m celkit previz <場面> --inbetween）。

原画（celkit previz --keys で描いて、了承して清書したもの）の間を、プリビズの人形どおりの割りで描かせる。
決まり（リポジトリの CLAUDE.md）: 中割りは、となりあう 2 枚の原画の間だけを 1 枚の紙にまとめて、Nano Banana 3 で 4K で描かせる。
原画は紙のはしに貼って渡し、描き直さない（映像には了承した原画を使う）。gpt-image では描かない。

art.json の "previz" に足す:
    "inbetween": {"step": 2}     何コマごとに絵を替えるか（2 = 2 コマ打ち、1 秒 12 枚。3 = 3 コマ打ち、1 秒 8 枚。既定 3）
    "inbetween": {"frames": {"c2k02-c2k03": [66], "c3k05-c3k06": [31, 33]}}
                                 間ごとに描くコマを決める（step より先）。人形が止まっている間（止めの演技、当たりの止め）は、
                                 step どおりだと原画の写しが並ぶだけなので、動く所だけにする。[] でその間は描かない

手順:
1. --inbetween            間の絵のコマ（原画の次のコマから step ごと。次の原画の 2 コマ前まで）を色分けした人形で写し（previz/inbetween/）、
                          原画の間ごとに 1 枚の下絵の紙にする（previz/inbetween/<原画>-<原画>_sheet.png と _label.png と .json）。お金はかからない。
                          紙のはしの 2 つのます目には、了承した原画（art/src/draw/<name>_<原画>.png）を貼る。
2. --inbetween --nb3 --dry 渡す絵と文を art/src/draw/nb3/ib_<原画>-<原画>/ に出す。
   --inbetween --place     Google Flow などで描かせた紙を art/src/draw/raw/<name>_<原画>-<原画>_ib_4k.png に置いて動かすと、描かずに、切り分けて置く
                          （お金はかからない。3 の API を使わないときの道）。
3. --inbetween --nb3      紙ごとに 4K で描かせ、間の絵だけを切り分けて、プリビズの枠に戻して置く（art/src/draw/<name>_<カット>f<コマ>.png）。
                          お金がかかる（4K で 1 枚およそ 0.2 ドル。0.18〜0.26 ドルほど）。使えないとき（残高切れなど）は、ほかの道具に替えずに止まる。
                          色は、紙の中で描き直されたはしの原画と、了承した原画の差で直す（間の絵が原画の色にそろう）。
                          見直し: previz/inbetween/<原画>-<原画>_check.png（描けた絵に人形のふち）と previz/inbetween/douga.mp4（原画と中割りで動かした下見）。
--only c1 か --only c1k01-c1k02 で、そのカット・その間だけ。--redo c1k01-c1k02 で描き直す。--jobs 2 で同時に描く紙の数。
"""
from __future__ import annotations

import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .util import Before, in_order, is_num, lacking, must_have, must_know, open_image, print_of, read_kept, write_json
from .previz_keys import (JPG_NOTE, NB3_THINKING, SHEET_LONG, _layout, act_of, camera_words, check_sheet, cut_cells, cuts_of, doll_files, doll_mask, doll_sigs,
                          draw_of, drawn_at, each_cut, gap_in, key_sheet, load_key_sheets, measure, misfit, name_tag, need_model, no_redo, off_doll, off_pitch, old_times, out_of_step,
                          raw_sheet, same_doll, seq_movie, sheet_trouble, tell_film, tell_held, tell_up, tell_wide, tell_yet, trail_words, view_words)


def step_of(v) -> int:
    """previz.inbetween.step（何コマごとに絵を替えるか）"""
    if not is_num(v) or v < 1 or v != int(v):
        raise SystemExit(f"previz の inbetween の step（何コマごとに絵を替えるか）は、2 や 3 のように、1 以上の整数で書いてください（いまは {json.dumps(v, ensure_ascii=False)}）")
    return int(v)


def gaps_of(cfg: dict, key_sheets: dict, step: int) -> list[dict]:
    """原画の間ごとの、間の絵のコマ。previz.inbetween.frames に間の名前で書いた所は、そのコマにする"""
    step = step_of(step)
    fix = (cfg.get("inbetween") or {}).get("frames") or {}
    if not isinstance(fix, dict):
        raise SystemExit("previz.inbetween.frames は、[ ] の並びでなく、間の名前を付けて { } で書きます: "
                         f'"frames": {{"c1k01-c1k02": [2, 4]}}（いまは {json.dumps(fix, ensure_ascii=False)[:80]}）')
    out, seen = [], set()
    for c in cfg["cuts"]:
        S = key_sheets.get(c["name"])
        if not S:
            continue
        for A, B in zip(S["cells"], S["cells"][1:]):
            name = f"{A['name']}-{B['name']}"
            seen.add(name)
            if name in fix:
                if not isinstance(fix[name], list) or not all(is_num(i) and i == int(i) for i in fix[name]):
                    raise SystemExit(f"previz.inbetween.frames の {name}: 描くコマを、[31, 33] のように整数で並べて書いてください（いまは {json.dumps(fix[name], ensure_ascii=False)}）")
                ib = sorted({int(i) for i in fix[name]})
                bad = [i for i in ib if not A["i"] < i < B["i"]]
                if bad:
                    raise SystemExit(f"previz.inbetween.frames の {name}: コマ {bad} が原画の間（{A['i']} より後、{B['i']} より前）にない")
            else:
                ib = list(range(A["i"] + step, B["i"] - 1, step))
            if ib:
                out.append({"cut": c["name"], "name": name, "a": A, "b": B, "ib": ib})
    unread = [c["name"] for c in cfg["cuts"] if c["name"] not in key_sheets]        # --only で読んでいない・まだ作っていないカットの間は、ここでは分からない
    unknown = sorted(k for k in set(fix) - seen if not any(gap_in(k, c) for c in unread))
    if unknown and key_sheets:
        raise SystemExit(f"previz.inbetween.frames に、ない原画の間の名前: {', '.join(unknown)}（となりあう原画を <原画>-<原画> で書く）")
    return out


def hot_pics(cfg: dict, cut: dict, at: list[int], joints: list[dict]) -> dict[int, bool]:
    """描いた絵のコマ at（カットの中）ごとに、次の絵までの間に、両足が床からはなれているか"""
    from .checks import off_floor
    from .previz import motion_index, shot_frames
    fps = int(cfg.get("fps", 24))
    air, at = off_floor(joints, fps), sorted(at)
    ends = [*at[1:], max(shot_frames(cut, fps), at[-1] + 1)] if at else []
    return {i: any(air[motion_index(cfg, round(cut["from"] * fps) + k, len(air))] for k in range(i, min(j, i + fps // 4 + 1))) if air else False for i, j in zip(at, ends)}


def tell_rush(cfg: dict, out: Path, key_sheets: dict, step: int, names) -> None:
    """--inbetween: 走り・跳びを、3 コマ打ちより粗く描こうとしているカットを、描かせる前に知らせる"""
    from .checks import tell_rushes
    from .previz import shot_frames
    joints = read_kept(out / "motion.json").get("joints") or []
    fps, gaps = int(cfg.get("fps", 24)), gaps_of(cfg, key_sheets, step)
    for c in cfg["cuts"]:
        if c["name"] not in names:
            continue
        mine = [G for G in gaps if G["cut"] == c["name"]]
        at = sorted({k["i"] for k in key_sheets[c["name"]]["cells"]} | {i for G in mine for i in G["ib"]})
        hot, two = hot_pics(cfg, c, at, joints), max(1, round(fps / 12))
        eg = next((G for G in mine if any(hot[i] for i in [G["a"]["i"], *G["ib"]]) and G["b"]["i"] - G["a"]["i"] > two), None)
        tell_rushes(c["name"], [(i, j - i, hot[i]) for i, j in zip(at, [*at[1:], shot_frames(c, fps)]) if j > i], fps,
                    f"previz の \"inbetween\": {{\"step\": {two}}} で、どの間も {two} コマおきになります"
                    + (f"。その間だけなら \"frames\": {{\"{eg['name']}\": {json.dumps(list(range(eg['a']['i'] + two, eg['b']['i'], two)))}}}" if eg else ""))


def _rgba_from_green(p: Path) -> Image.Image:
    """緑の背景の絵を、緑の所が透明な絵にする"""
    im = np.array(Image.open(p).convert("RGB"))
    g = (im[..., 1].astype(int) - np.maximum(im[..., 0], im[..., 2]).astype(int)) > 40
    a = np.where(g, 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([im, a]), "RGBA")


def hires_key(art: Path, out: Path, name: str, c: dict, box: list) -> np.ndarray:
    """原画 c（load_key_sheets の 1 枚）の、いちばん細かい絵（緑の背景）: 描けた紙（清書があれば清書）から、そのます目を切り出す。
    紙が手元にないか、いまの下絵の紙と縦横比が違うときは、置いた原画から、中割りの紙と同じ窓 box を切り出す"""
    raw = raw_sheet(art, name, f"{c['sheet']}_keys_4k")
    if not raw.exists():
        raw = raw_sheet(art, name, f"{c['sheet']}_keys")
    S = key_sheet(out, c["sheet"], box=True)
    if not raw.exists() or misfit(S, raw):
        return np.array(open_image(art / "src" / "draw" / f"{name}_{c['name']}.png").convert("RGB").crop(tuple(box)))
    im = Image.open(raw).convert("RGB")
    rx, ry = im.width / S["size"][0], im.height / S["size"][1]
    return np.array(im.crop((round(c["x"] * rx), round(c["y"] * ry), round((c["x"] + c["w"]) * rx), round((c["y"] + c["h"]) * ry))))


def build_sheet(art: Path, out: Path, cfg: dict, meta: dict, G: dict, D: dict) -> dict:
    """原画の間の下絵の紙: はしに了承した原画、間に色分けした人形。窓は、両はしの原画と間の人形が全部入る同じ大きさ"""
    ib_dir, name = out / "inbetween", D["name"]
    fps = int(cfg.get("fps", 24))
    Wo, Ho = meta["over"]
    rows = {r["i"]: r for r in meta["cuts"][G["cut"]]}
    keys = [_rgba_from_green(art / "src" / "draw" / f"{name}_{k['name']}.png") for k in (G["a"], G["b"])]
    dolls = [Image.open(ib_dir / f"{G['cut']}_{i:04d}.png").convert("RGBA") for i in G["ib"]]
    ims = [keys[0], *dolls, keys[1]]
    bbs = [im.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox() for im in ims]
    x0, y0 = min(b[0] for b in bbs), min(b[1] for b in bbs)
    x1, y1 = max(b[2] for b in bbs), max(b[3] for b in bbs)
    pad = round(0.04 * (y1 - y0))
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(Wo, x1 + pad), min(Ho, y1 + pad)
    cw, ch = x1 - x0, y1 - y0
    n = len(ims)
    r, c, aspect, W2, H2, w, h, g = _layout(n, cw, ch, D.get("aspects"))
    s = SHEET_LONG / max(W2, H2)
    SW, SH = round(W2 * s), round(H2 * s)
    sheet = Image.new("RGB", (SW, SH), "white")
    label = Image.new("RGB", (SW, SH), "white")
    dl = ImageDraw.Draw(label)
    per_row = [c if k < r - 1 else n - c * (r - 1) for k in range(r)]
    top = (H2 - h) / 2
    cells, says = [], []
    cut = next(x for x in cfg["cuts"] if x["name"] == G["cut"])

    def tc_of(i, t):   # motion_loop で頭に戻ったあとは、カットの時刻を名札に出す（動きの時刻と 0.5 秒より違うときだけ）
        tc = cut["from"] + i / fps
        return {"tc": round(tc, 4)} if abs(tc - t) > 0.5 else {}

    for k, im in enumerate(ims):
        rr, cc = divmod(k, c)
        m = per_row[rr]
        left = (W2 - (m * cw + (m + 1) * g)) / 2
        X, Y = round((left + g + cc * (cw + g)) * s), round((top + g + rr * (ch + g)) * s)
        cell = im.crop((x0, y0, x1, y1)).resize((round(cw * s), round(ch * s)), Image.LANCZOS)
        sheet.paste(cell, (X, Y), cell)
        label.paste(cell, (X, Y), cell)
        if k == 0 or k == n - 1:
            K = G["a"] if k == 0 else G["b"]
            cells.append({"name": K["name"], "kind": "key", "i": K["i"], "t": K["t"], **tc_of(K["i"], K["t"]), "x": X, "y": Y,
                          "w": cell.width, "h": cell.height, "doll": f"keys/{G['cut']}_{K['i']:04d}.png",
                          **({"doll_fix": K["fix"]} if K.get("fix") else {})})   # 直す前の下絵から描いた原画（previz_keys.tb_fix）
        else:
            i = G["ib"][k - 1]
            row = rows[i]
            cells.append({"name": f"{G['cut']}f{i:03d}", "kind": "ib", "i": i, "t": row["t"], **tc_of(i, row["t"]), "x": X, "y": Y,
                          "w": cell.width, "h": cell.height, "doll": f"inbetween/{G['cut']}_{i:04d}.png", "facing": row.get("facing", 0.0)})
            ta = (D.get("trail_at") or {}).get(cells[-1]["name"])   # 原画と同じく、間の絵ごとにも書ける（draw.trail_at の "c3f031"）
            says.append(view_words(row.get("facing", 0.0), D) + " " + (ta or trail_words(row, fps, D)))
        cl = cells[-1]
        name_tag(dl, X + 4, Y + 2, f"{cl['name']}  {cl.get('tc', cl['t']):.2f}s" + ("  KEY" if cl["kind"] == "key" else ""),
                 (cw + g * 0.7) * s, max(14, SH // 40))
    sheet.save(ib_dir / f"{G['name']}_sheet.png")
    label.save(ib_dir / f"{G['name']}_sheet_label.png")
    S = {"cut": G["cut"], "gap": G["name"], "size": [SW, SH], "aspect": aspect, "scale": s, "box": [x0, y0, x1, y1], "over": [Wo, Ho],
         "offset": meta["offset"], "frame": meta["size"], "per_row": per_row, "camera": camera_words(cut, cfg, D), "cells": cells, "says": says,
         "drawn": drawn_at([raw_sheet(art, name, f"{G['name']}_ib_4k")], read_kept(ib_dir / f"{G['name']}_sheet.json"), [c["i"] for c in cells])}
    (ib_dir / f"{G['name']}_sheet.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
    return S


def ib_prompt(D: dict, S: dict) -> str:
    from .draw import GREEN
    n, per = len(S["cells"]), S["per_row"]
    m = n - 2
    rows_say = (f"{n} figures in {len(per)} rows (" + ", ".join(f"{k} in row {i + 1}" for i, k in enumerate(per))
                + "), read left to right, top row first" if len(per) > 1 else f"{n} figures in one row, read left to right")
    who, act, their = D["who"], act_of(D, S["cut"]), D["pronoun"]
    note = (D.get("notes") or {}).get(S["gap"], "")   # 人形に出ない変わり方（顔・指など）。draw.notes に間の名前で書く
    parts = [
        f"Image 1 is the model sheet of the character: {who} (front, side and back views).",
        f"Image 2 is the sheet to complete, made by the animator, with exactly the layout of the sheet to draw: {rows_say}. "
        f"Its FIRST and its LAST figure are the finished, approved KEY drawings of this animation of {act}: keep those two exactly as they "
        "are in image 2, in the same place, with the same pose, size and every detail, without changing anything.",
        f"Between them are {m} colour-coded mannequins from the 3D previz of {act}, seen through the same camera: these are the "
        "IN-BETWEENS, to draw now. Draw the same character once in the place of each mannequin. Copy each mannequin's pose exactly: "
        "the angle of every limb, where the hands and the feet are, how much the knees and the elbows bend, the lean and the twist of "
        "the body and which way the head faces, at the same height and in the same place. "
        # カメラの言い方を替えた紙（draw.camera_words）は、中割りの紙にも同じ言い方を使う（間の名前か、カットの名前で引く）
        + ((D.get("camera_words") or {}).get(S["gap"]) or (D.get("camera_words") or {}).get(S["cut"]) or S["camera"]),
        f"How to read the mannequins: the skin-coloured front of the head is {their} FACE, the dark brown part is the back and the top of "
        f"{their} head. The RED arm is {their} RIGHT arm, the BLUE arm {their} LEFT arm, the ORANGE leg {their} RIGHT leg, the PURPLE leg {their} LEFT leg; "
        f"the grey torso is {their} body. Never draw the mannequins themselves or their colours, and no lines, grid, frame, numbers or text.",
        D.get("held", ""),
        "Each in-between has exactly the design of the two key drawings (the same head size, face, hair, clothes, shoes, line "
        f"weight and colours). {their.capitalize()} pose, {their} hair and {their} facial expression change gradually from the first key drawing to the last one, "
        "as the mannequins show.",
        "Image 3 and image 4 are the same first and last key drawings at full quality: keep them exactly in the first and the last "
        "place of the sheet, and give every in-between exactly their design and details. Clean crisp ink lines at full resolution, "
        "flat cel colours with one shadow tone, the same as the key drawings.",
        D.get("prompt", ""),
        (f"Between these two key drawings: {note}" if note else ""),
        "Drawing 1 is the first key drawing: keep it exactly as in image 2. "
        + " ".join(f"Drawing {k + 2}: {x}" for k, x in enumerate(S["says"]))
        + f" Drawing {n} is the last key drawing: keep it exactly as in image 2.",
        "Keep a clear empty gap between the drawings (they never touch or overlap). The sheet has the same proportions and layout as image 2.",
        "No ground line, no shadows. " + GREEN,
    ]
    return " ".join(x for x in parts if x)


def place_ib(art: Path, out: Path, S: dict, raw: Path, name: str, before: Before | None = None) -> dict | str:
    """描けた紙を切り分けて、間の絵だけを置く（はしの原画は置かない）。はしの原画の描き直しと、了承した原画の差で色を直す。
    並びがずれた紙は置かずに、わけの文を返す"""
    from .draw import _apply_fix, _color_fix, _not_green
    before, info = before or Before(art), {}
    dd = art / "src" / "draw"
    got = cut_cells(S, raw, info)
    why = out_of_step(S, info)
    if why:
        return why
    ends, keys, checks = [], [], []
    for c, canvas, drawn in (got[0], got[-1]):
        k = np.array(Image.open(dd / f"{name}_{c['name']}.png").convert("RGB"))
        if canvas is None:
            checks.append({"name": c["name"], "iou": 0.0})
            continue
        a, b = drawn, _not_green(k) > 0
        ends.append(canvas)
        keys.append(k)
        checks.append({"name": c["name"], "iou": round(float((a & b).sum() / max(1, (a | b).sum())), 3)})
    fix = _color_fix(np.hstack(ends), np.hstack(keys), None) if len(ends) == 2 else None
    figs = []
    for c, canvas, drawn in got[1:-1]:
        if canvas is None:
            figs.append({"name": c["name"], "ok": False, "why": "描けていない"})
            continue
        color = _apply_fix(canvas, fix) if fix else []
        f = dd / f"{name}_{c['name']}.png"
        before.image(Image.fromarray(canvas), f)
        figs.append({"name": c["name"], "ok": True, "file": f.name, "print": print_of([f]), "color": color, **measure(doll_mask(out, S, c), drawn)})
    slide = off_pitch(out, S, got)
    if slide:
        print(f"  ⚠ {S['gap']}: {slide}")
    return {"ends": checks, "figs": figs}


def need_sheets(cfg: dict, out: Path, only=None) -> None:
    """原画の下絵の紙が、いまの keys と合っているか。合わないまま中割りを作ると、前の時刻の間や、とちゅうの原画が抜けた間を描かせてしまう。
    only（カットか、間の名前）があれば、そのカットだけを見る"""
    bad = sheet_trouble(cfg, out, cuts_of(cfg, only))
    if not bad:
        return
    have = {k.partition("@")[0] for k in cfg["keys"] if (out / "keys" / f"{k}_sheet.json").exists()}
    if not only:                                       # 1 枚もないカットは、まだ始めていない。ほかのカットを進める
        for cut in dict.fromkeys(c for c, _ in bad.values() if c not in have):
            print(f"  {cut}: 原画の下絵の紙がまだないので、中割りは作りません（作るなら、先に --keys --only {cut}）")
        bad = {k: v for k, v in bad.items() if v[0] in have}
    if bad:
        cuts = " ".join(dict.fromkeys(c for c, _ in bad.values()))
        raise SystemExit("原画の下絵の紙が、いまの設定（previz の keys の時刻）と合わないので、中割りに進めません:\n"
                         + "".join(f"  {k}: {why or '下絵の紙がありません（まだ作っていないか、' + k + '_sheet.json がなくなっています）'}\n" for k, (_, why) in bad.items())
                         + f"先に python -m celkit previz <場面> --keys --only {cuts} で下絵の紙を作り直してください。"
                         "時刻を変えた原画は、新しい下絵で描き直して置いてから、もう一度 --inbetween を動かします")


def run(scene, only=None, redo=None, nb3: bool = False, dry: bool = False, jobs: int = 2, put: bool = False) -> None:
    """put（--place）: 描かずに、描けた紙（src/draw/raw/）だけを切り分けて置く"""
    from .previz import load_cfg, person, props_of, run_blender
    if put:
        nb3 = False
    scene = Path(scene)
    art = scene / "art"
    cfg = load_cfg(scene)
    out = art / "src" / "previz"
    D = draw_of(cfg)
    name = D["name"]
    step = step_of((cfg.get("inbetween") or {}).get("step", 3))
    fps = int(cfg.get("fps", 24))
    W, H = cfg.get("size", [1920, 1080])
    mine = cuts_of(cfg, only)                          # --only のとき、ほかのカットの紙は読まない（こわれていても、関係がない）
    lost = [o for o in only or [] if not any(o == c or gap_in(o, c) for c in mine)]
    if lost:
        raise SystemExit(f"--only の {'・'.join(lost)} は、previz のカットにも、原画の間（<原画>-<原画>）にもありません（カット: {'・'.join(c['name'] for c in cfg['cuts'])}）")
    key_sheets = load_key_sheets(cfg, out, mine)
    if not key_sheets and (not only or not sheet_trouble(cfg, out, mine)):
        raise SystemExit("原画の紙がありません。先に --keys で下絵の紙を作り、原画を描かせて置いてください（--keys --nb3、か Google Flow で描かせて --keys --place）")
    need_sheets(cfg, out, only)
    gaps = gaps_of(cfg, key_sheets, step)
    names = [f"{a['name']}-{b['name']}" for S in key_sheets.values() for a, b in zip(S["cells"], S["cells"][1:])]
    must_know(redo, names, "--redo", "原画の間")
    redo = no_redo(redo) if put else redo
    if only:
        lost = [o for o in only if o not in mine and o not in names]
        if lost:
            raise SystemExit(f"--only の {'・'.join(lost)} という原画の間はありません（ある間: {'・'.join(names)}）")
        gaps = [G for G in gaps if G["cut"] in only or G["name"] in only]
    missing = [k["name"] for G in gaps for k in (G["a"], G["b"]) if not (art / "src" / "draw" / f"{name}_{k['name']}.png").exists()]
    if missing:
        raise SystemExit(f"了承した原画の絵がありません: {', '.join(sorted(set(missing)))}（先に --keys --nb3 か、Google Flow で描かせて --keys --place で置く）")
    for k in dict.fromkeys(q["sheet"] for G in gaps for q in (G["a"], G["b"])):      # 時刻を変えたあと、描き直していない原画
        S = key_sheet(out, k)
        src = next((p for p in (raw_sheet(art, name, f"{k}_keys_4k"), raw_sheet(art, name, f"{k}_keys")) if p.exists()), None)
        why = old_times(S, src) if src else ""
        if why:
            print(f"  ⚠ {k}: 原画の{why}（このまま進めると、前の時刻のポーズのあいだを描くことになります）")
    print(f"[previz --inbetween] {step} コマ打ち（1 秒 {fps / step:.0f} 枚）、原画の間 {len(gaps)} か所、間の絵 {sum(len(G['ib']) for G in gaps)} 枚")
    ib_dir = out / "inbetween"
    ib_dir.mkdir(parents=True, exist_ok=True)
    want = {}
    for G in gaps:
        want.setdefault(G["cut"], set()).update(G["ib"])
    if not put:
        tell_rush(cfg, out, key_sheets, step, want)
    mp = ib_dir / "keys.json"
    must_have([p for G in gaps for p in doll_files(out / "keys", G["cut"], (G["a"]["i"], G["b"]["i"]))], "原画の人形の写し",
              "先に python -m celkit previz <場面> --keys を動かしてください（足りないカットだけ、写し直します）")
    meta = {"cuts": {}, **read_kept(mp, need=("cuts", "over", "offset"))}
    sig, had = doll_sigs(art, cfg), meta.get("sig") or {}
    full = {}   # 写すときは、そのカットの間の絵を全部写す（--only で一部だけ写すと、次に別の間を描くとき写し直しになる）
    for G in gaps_of(cfg, key_sheets, step):
        full.setdefault(G["cut"], set()).update(G["ib"])
    def old_shift(k):   # T.B.（tb）のカットを、枠のずれを直す前に写した人形は、枠のずれの分だけちがう所にある（previz_keys.tb_fix）
        cut = next(c for c in cfg["cuts"] if c["name"] == k)
        return bool((cut.get("camera") or {}).get("tb")) and any(r.get("shift") != "frame" for r in meta["cuts"].get(k, []))

    stale = {k: sorted(full[k]) for k, v in want.items()
             if not v <= {r["i"] for r in meta["cuts"].get(k, [])} or lacking(doll_files(ib_dir, k, v)) or not same_doll(had.get(k), sig[k], ("fbx",)) or meta.get("size") != [W, H]
             or old_shift(k)}
    if stale:
        if dry and not nb3 and not put:
            print(f"  写すカット: {', '.join(stale)}（--dry なので写さない）")
            return
        job = {**person(art, cfg), "fps": fps, "size": [W, H],
               "out": str(out), "only": None, "cuts": cfg["cuts"], "grid": cfg.get("grid", 0.5), "keys": stale,
               "keys_dir": "inbetween", "what": "間の絵の下絵", "overscan": cfg.get("overscan", 1.6), "motion_loop": bool(cfg.get("motion_loop")),
               "props": props_of(cfg), "floor": cfg.get("floor", True)}   # 手に持つ物（ばちなど）は、原画の下絵と同じく中割りの人形にも写す
        print(f"  間の絵の人形を写す: " + "、".join(f"{k} {len(v)} 枚" for k, v in stale.items()))
        had = {k: v for k, v in had.items() if k not in stale}
        if mp.exists():                            # 写しているとちゅうで止まったら、次に写し直す
            write_json(mp, {**meta, "sig": had}, indent=None)
        run_blender(job, out, "job_inbetween.json")
        must_have([p for k, v in stale.items() for p in doll_files(ib_dir, k, v)], "中割りの人形の写し")
        meta = read_kept(mp, "もう一度動かしてください", need=("cuts", "over", "offset"))
        meta["sig"] = {**had, **{k: sig[k] for k in stale}}
        write_json(mp, meta, indent=None)
    sheets = {G["name"]: build_sheet(art, out, cfg, meta, G, D) for G in gaps}
    for G in gaps:
        S = sheets[G["name"]]
        turn = [G["a"].get("facing", 0.0), *(c["facing"] for c in S["cells"][1:-1]), G["b"].get("facing", 0.0)]
        most = max(abs((b - a + 180) % 360 - 180) for a, b in zip(turn, turn[1:]))
        print(f"  {G['name']}: 間の絵 {len(G['ib'])} 枚（コマ {', '.join(str(i) for i in G['ib'])}）の紙 {S['size'][0]}×{S['size'][1]}（{S['aspect']}、{len(S['per_row'])} 段）。体の向きは、1 枚ごとにいちばん大きくて {most:.0f} 度変わる"
              + ("（大きい。急に向きが変わって見えやすいので、step を小さくするか、間に原画を足す）" if most >= 20 else ""))
    if not put:
        tell_wide(sheets, D)
    if not nb3 and not put:
        print(f"  下絵の紙 → {ib_dir}（_sheet_label.png に名前と時刻）\n"
              "  次は、渡す絵と文を出す（--inbetween --nb3 --dry。お金はかからない）→ Google Flow の Nano Banana 3 で描かせて --inbetween --place。"
              "API で描かせるなら --inbetween --nb3（お金がかかる）")
        return
    model = need_model(art, D) if nb3 else None
    if nb3:
        tell_held(cfg)
    if dry:
        for G in gaps:
            S = sheets[G["name"]]
            kit = art / "src" / "draw" / "nb3" / f"ib_{G['name']}"
            kit.mkdir(parents=True, exist_ok=True)
            for old in kit.glob("image*"):
                old.unlink()
            shutil.copy(model, kit / ("image1_model" + model.suffix))
            shutil.copy(ib_dir / f"{G['name']}_sheet.png", kit / "image2_guide.png")
            for j, k in enumerate((G["a"], G["b"])):
                Image.fromarray(hires_key(art, out, name, k, S["box"])).save(kit / f"image{3 + j}_{k['name']}.png")
            (kit / "prompt.txt").write_text(ib_prompt(D, S) + "\n", encoding="utf-8")
            print(f"  {G['name']}: 渡す絵と文 → {kit}（{in_order(kit)}。縦横比は {S['aspect']}、大きさは 4K）\n"
                  f"    Google Flow の Nano Banana 3 で描かせたら、出た絵を {raw_sheet(art, name, G['name'] + '_ib_4k')} に置く")
        print(f"  紙がそろったら --inbetween --place で切り分ける（{JPG_NOTE}）。API で描かせると（--inbetween --nb3）、およそ {0.21 * len(gaps):.2f} ドル（{len(gaps)} 枚）")
        return

    if not put:
        from . import nb3 as NB3
    down, before, yet, wrong = {"why": ""}, Before(art), [], []

    def draw(G):
        S = sheets[G["name"]]
        raw = raw_sheet(art, name, f"{G['name']}_ib_4k")
        if put and not raw.exists():
            yet.append((G["name"], S["aspect"], raw))
            return G, None, None, ""
        if raw.exists() and not (redo and G["name"] in redo):
            return G, raw, None, ""
        if down["why"]:
            return G, None, None, down["why"]
        prompt = ib_prompt(D, S)
        imgs = [model.read_bytes(), (ib_dir / f"{G['name']}_sheet.png").read_bytes(),
                *(NB3.png_bytes(Image.fromarray(hires_key(art, out, name, k, S["box"]))) for k in (G["a"], G["b"]))]
        try:
            ims, usage = NB3.generate(prompt, imgs, size="4K", aspect=S["aspect"], thinking=NB3_THINKING)
        except SystemExit as e:
            down["why"] = str(e)
            return G, None, None, down["why"]
        before.image(ims[0].convert("RGB"), raw,
                     prompt + f"\n\nimages: {D['model']} | {(ib_dir / (G['name'] + '_sheet.png')).relative_to(art)} | 原画 2 枚（4K の清書から）\n"
                     f"model: {NB3.MODEL}, image_size 4K, aspect {S['aspect']}, thinking {NB3_THINKING}\nusage: {json.dumps(usage, ensure_ascii=False)}\n")
        return G, raw, usage, ""

    total, report = 0.0, {}
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        for G, raw, usage, err in ex.map(draw, gaps):
            if err:
                print(f"  {G['name']}: 描かない（{err}）")
                continue
            if usage:
                total += usage.get("dollars", 0)
                print(f"  {G['name']}: 描けた（{usage.get('seconds')} 秒、およそ {usage.get('dollars')} ドル）")
            if raw is None:
                continue
            S = sheets[G["name"]]
            why = misfit(S, raw)
            if why:
                print(f"  ⚠ {G['name']}: {why}")
                wrong.append(G["name"])
                continue
            why = old_times(S, raw)
            if why:
                print(f"  ⚠ {G['name']}: {why}" + (f"（API で描かせるなら --inbetween --nb3 --redo {G['name']}）" if not put else ""))
                if len(S["drawn"][print_of([raw])]) != len(S["cells"]):      # 枚数が違うと、ほかの絵がます目に入る
                    print("    絵の枚数が違うので、置きませんでした（もう置いてある絵は、そのままです）")
                    wrong.append(G["name"])
                    continue
            R = place_ib(art, out, S, raw, name, before)
            if isinstance(R, str):
                print(f"  ⚠ {G['name']}: {R}")
                wrong.append(G["name"])
                continue
            report[G["name"]] = R
            print(f"    はしの原画の描き直しと了承した原画の重なり " + " ".join(f"{e['name']} {e['iou']:.2f}" for e in R["ends"])
                  + "。間の絵と人形の重なり " + " ".join(f"{f['name'][-4:]} {f['cover']:.2f}" if f["ok"] else f"{f['name'][-4:]} なし" for f in R["figs"]))
            for f in R["figs"]:
                if off_doll(f):
                    print(f"    注意 {f['name']}: {off_doll(f)}")
            small = tell_up(S, raw, "間に原画を足して、1 枚の紙の絵を減らしてください")
            if small:
                print(f"    {small}")
            if any(e["iou"] < 0.8 for e in R["ends"]):
                print("    注意: 紙の中で原画が描き変わった（はしの重なりが 0.8 より小さい）。間の絵が原画とつながらないことがある")
            check_sheet(art, out, S, name, ib_dir / f"{G['name']}_check.png")
    if total:
        print(f"  この回でかかったお金 およそ {total:.2f} ドル")
    if report:
        print(f"  重なりの数で分かるのは、体の形だけです。顔の向き・目と口・手の指・ほおの色が 1 枚だけ飛んでいないかは、数に出ません。"
              f"{ib_dir} の <原画>-<原画>_check.png を開いて、となりの絵と 1 枚ずつ見比べてください（飛んでいたら、その紙を描き直す）")
        write_json(ib_dir / "placed.json", {**read_kept(ib_dir / "placed.json"), **report})
        from .previz_bg import douga_seq
        cfg, seq = each_cut(cfg, lambda c: douga_seq(cfg, out, c), mine)      # 原画は全部入れる（描く間が [] の所の原画も、消えないように）
        tell_film(art, out, cfg, name, seq)
        mp4 = seq_movie(art, out, cfg, seq, name, ib_dir / "douga.mp4")
        if mp4:
            print(f"  原画と中割りで動かした下見 → {mp4}")
    tell_yet(sorted(yet), "--inbetween")
    more = f"置いていない紙があります: {'・'.join(wrong)}（上の ⚠）" if wrong else ""
    if down["why"]:
        from .nb3 import stop
        stop(down["why"], more)
    if more:
        raise SystemExit(more)
