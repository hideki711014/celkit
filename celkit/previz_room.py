"""部屋を回り込むカメラの背景（python -m celkit previz <場面> --bg。art.json の previz.bg に "rooms" があるとき）。

カメラが人のまわりを回ると、1 枚の絵では、描いた所から見えない面が写ってしまう。そこに手前の物の色が貼られて、物が二重に見える。
そこで、部屋の絵を何枚かに分けて描き、部屋の形（previz.set の箱）に貼って回る:

    "previz": {
      "fps": 24, "size": [1920, 1080],
      "cuts": [{"name": "mawaru", "from": 0, "to": 2.5,
                "camera": {"yaw": 0, "dist": 1.3, "height": 0.6, "aim": [0, 0, 0.75], "lens": 18},
                "to_camera": {"yaw": -155}}],
      "set": {"items": [...]},                    部屋の形（箱など。物に "name" を付ける。書き方は celkit/tools/previz_bg_blender.py の先頭）
      "bg": {
        "style": "src/bg/mihon.png",              色と描き方の見本（なくてもよい）
        "say": "The room is ...",                 部屋の説明（英語。何が何か、時刻、光）
        "rooms": {
          "heya": {                               部屋の名前（絵の名前になる）
            "say": "...",                         この部屋だけの説明（省ける。parts の物にも書ける）
            "cuts": ["mawaru"],                   この部屋の絵を使うカット（何カットでも使い回せる）
            "at": [0, 0, 0.7],                    部屋の絵を描く所（書かなければ、見る所の上の、カメラの高さ）
            "ceiling": ["tenjou"],                真下から見上げた 1 枚に描く物（物の名前の頭。省ける）
            "floor": ["yuka"],                    真上から見下ろした 1 枚に描く物（足もとの床が写るとき。省ける）
            "parts": {                            別の絵にする物
              "tv":      {"items": ["tv"]},                          壁から出ている物。部屋の絵から外して、見える所から別に描く
              "hashira": {"items": ["hashira_n"], "only": "back"},   部屋の絵に描いたまま、そこから見えない面だけを別に描く
              "tukue":   {"items": ["tukue"], "views": 2, "front": true},   2 か所から描く。人の手前に置く写しも作る
              "wan":     {"items": ["wan"], "round": true, "front": true},  丸い物。1 枚を、カメラと一緒に回して使う
              "akari":   {"items": ["akari"], "card": true}          切り抜いた 1 枚を、いつもカメラへ向けて立てる（つるした明かりなど）
                                                                     only・card・round はどれか 1 つ。front は、どれとも一緒に書ける
            }
          }
        }
      }
    }

進め方（1 と 3 はお金がかからない）
1. `celkit previz <場面> --bg`
   絵を描く所と広さを決めて下絵を写し（src/previz/bg/<部屋>_room_layout.png など）、下絵のまま回した動画 <カット>.mp4 を作る。
   どの絵にも描けない所を、わけになっている物の名前で知らせる（赤い印の写し <カット>_check.jpg も）。知らせが小さくなるまで parts を足す。
2. 絵を描かせる: `--bg --nb3 --dry` で渡す絵と文を出す（src/draw/nb3/bg_<部屋>_<絵>/）。`--bg --nb3` なら Nano Banana 3 が描く（お金がかかる）。
   自分で描いた・ほかの画面で描かせた絵は、src/bg/<部屋>_<絵>.png（か .jpg）に置く。
   <絵> は room・ceiling・floor と、parts の名前（views が 2 なら tukue_1・tukue_2）。card は緑の地で描いて <部屋>_<絵>_green.png に置けば、緑を抜く。
   緑の物（植木など）は "ground": "magenta" を書き、マゼンタの地で描いて <部屋>_<絵>_magenta.png に置く。
3. もう一度 `celkit previz <場面> --bg`。描いた絵を貼って 1 コマずつ写す（<カット>/0000.png …、人の手前の物は <カット>_front/、動画は <カット>.mp4）。
   まだ描いていない絵の所は、下絵のまま写る。

もう描いた絵を、描いたときの所から貼るときは、次を書いて固定する（書かなければ、カメラを変えるたびに計算し直す）:
   部屋の "at"・"range"（横の向き、度）・"tan_exact"（縦の範囲、tan）・"ceiling_rect"・"floor_rect"、物の "eye"・"aim"・"lens"・"aspect"。
   決まった値は src/previz/bg/<部屋>_plan.json にある。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import checks
from .previz import run_blender
from .previz_bg import TOOL, _file_sig, _same_file, _same_sig, _sig, plate_files
from .util import Before, alpha_of, broken, in_order, lacking, made_from, must_have, must_know, off_by, read_kept, save_made, tell_small, unmark, write_json

VER = 4                                     # 写し方を変えたら上げる（写しを作り直す）
GROUND = {"green": (0, 255, 0), "magenta": (255, 0, 255)}     # 切り抜く物の地の色（parts の "ground"）

HEAD = ("{first} Repaint image 1 as one finished hand-painted background painting for a hand-drawn Japanese TV anime (cel animation), "
        "of exactly this view. LAYOUT: keep the projection, the perspective and the framing of image 1 exactly. Every wall corner, edge, "
        "object, panel line and floor line stays at exactly the same place, size and shape as in image 1, so that the painting lies exactly "
        "on top of image 1. Do not zoom, do not crop, do not move the camera, and fill the whole picture to every edge. ")
FIRST = {
    "room": "Image 1 is a 3D layout of a room seen as a wide cylindrical panorama from the middle of the room (plain colored shapes, no people). "
            "Because it is a panorama, straight horizontal lines look curved; keep those curves exactly and do not straighten them.",
    "ceiling": "Image 1 is a 3D layout of the ceiling of a room, seen straight up from below (plain colored shapes).",
    "floor": "Image 1 is a 3D layout of the floor of a room, seen straight down from above (plain colored shapes).",
    "fix": "Image 1 is a 3D layout of one camera view inside a room (plain colored shapes, no people).",
}
CARD = ("Image 1 is a 3D layout of one object on a flat pure {g} background (plain colored shapes). Repaint the object as finished hand-painted "
        "background art for a hand-drawn Japanese TV anime (cel animation). LAYOUT: the object keeps exactly the same place, size, outline, "
        "camera angle and perspective as in image 1. Do not zoom, do not crop, do not move the camera. Keep the background one flat pure {g} ({hex}) "
        "with no shadow, no gradient and no floor, and use no {g} on the object. ")
SHADOW = ("The soft shadows in image 1 on the walls, the ceiling and the floor belong to furniture that is painted separately: keep the shadows, "
          "but do not paint the furniture that casts them. ")
TAIL = "No people, no characters, no animals, no new objects, no text, no letters, no logos, no border, no frame."


def prefixes(R: dict) -> list[tuple[str, str]]:
    out = [(p, "ceiling") for p in R.get("ceiling", [])] + [(p, "floor") for p in R.get("floor", [])]
    for k, P in (R.get("parts") or {}).items():
        out += [(p, k) for p in P.get("items", [])]
    return out


def check(rooms: dict, S: dict, cuts: list) -> None:
    """書きまちがいを、Blender を動かす前に知らせる"""
    names = [it.get("name", f"{it['type']}{k}") for k, it in enumerate(S.get("items", []))]
    have, used = {c["name"] for c in cuts}, {}
    checks.file_names(rooms, "previz.bg の rooms", "部屋の名前")
    checks.file_names([f"{r}_{k}" for r, R in rooms.items() for k in ("room", "ceiling", "floor", *(p for p in R.get("parts") or {} if p not in ("room", "ceiling", "floor")))],
                      "previz.bg の rooms", "絵の名前（<部屋>_<絵>）")
    for r, R in rooms.items():
        if not R.get("cuts"):
            raise SystemExit(f"rooms の {r} に \"cuts\"（この部屋を使うカット）がありません")
        for c in R["cuts"]:
            if c not in have:
                raise SystemExit(f"rooms の {r}: カット {c} が previz の cuts にありません")
            if c in used:
                raise SystemExit(f"カット {c} が、2 つの部屋（{used[c]}・{r}）に入っています")
            used[c] = r
        for k, P in (R.get("parts") or {}).items():
            if k in ("room", "ceiling", "floor"):
                raise SystemExit(f"rooms の {r}: parts の名前に {k} は使えません（部屋・天井・床の絵の名前）")
            if not P.get("items"):
                raise SystemExit(f"rooms の {r}: parts の {k} に \"items\"（物の名前の頭）がありません")
            if P.get("only") not in (None, "back"):
                raise SystemExit(f"rooms の {r}: parts の {k} の \"only\" は \"back\" だけです")
            if P.get("ground", "green") not in GROUND:
                raise SystemExit(f"rooms の {r}: parts の {k} の \"ground\" は green か magenta です")
            if sum(bool(P.get(q)) for q in ("card", "round", "only")) > 1:
                raise SystemExit(f"rooms の {r}: parts の {k} に、card・round・only を一緒に書けません")
        for p, k in prefixes(R):
            if not any(n.startswith(p) for n in names):
                raise SystemExit(f"rooms の {r}: {k} の {p} で始まる名前の物が、previz の set にありません（ある物: {'・'.join(names)}）")


def geo_of(v: dict) -> dict:
    """絵を描く所と範囲（これが変わると、もう描いた絵は合わない）"""
    return {k: v[k] for k in ("at", "lon", "h", "center", "wide", "z", "eye", "aim", "rot", "lens", "shift") if k in v}


def same_geo(a: dict, b: dict) -> bool:
    if a.keys() != b.keys():
        return False
    return all(np.allclose(np.ravel(a[k]).astype(float), np.ravel(b[k]).astype(float), rtol=1e-3, atol=2e-3) for k in a)


def pictures(plan: dict) -> list[tuple[str, str, dict]]:
    """この部屋に要る絵: [(名前, 種類, 大きさなど)]"""
    out = [("room", "room", plan["room"])]
    out += [(k, k, plan[k]) for k in ("ceiling", "floor") if k in plan]
    for k, V in plan["parts"].items():
        n = len(V["views"])
        out += [(k if n == 1 else f"{k}_{j + 1}", V["kind"], v) for j, v in enumerate(V["views"])]
    return out


def find(bg_dir: Path, stem: str) -> Path | None:
    """描いた絵 src/bg/<stem>.png か .jpg。1 色の地の <stem>_green・<stem>_magenta があれば、地を抜いて使う"""
    for ground in GROUND:
        for ext in (".png", ".jpg", ".jpeg"):
            g = bg_dir / f"{stem}_{ground}{ext}"
            if g.exists():
                out = bg_dir / f"{stem}.png"
                if not made_from(out, [g]):
                    from .greenkey import key_green, to_rgba
                    x = np.asarray(Image.open(g).convert("RGB"))
                    fg, a, _ = key_green(x if ground == "green" else 255 - x, flip=ground != "green")      # 色を反対にすると、マゼンタは緑になる
                    before = Before(bg_dir.parents[1])
                    save_made(to_rgba(fg if ground == "green" else 255 - fg, a, None), out, [g], before)
                    print(f"  {stem}: 地の色（{ground}）を抜いた → {out.name}")
                return out
    for ext in (".png", ".jpg", ".jpeg"):
        p = bg_dir / f"{stem}{ext}"
        if p.exists():
            return p
    return None


def prompt(B: dict, R: dict, name: str, kind: str, n_style: int | None, n_room: int | None, S: dict | None = None) -> str:
    P = (R.get("parts") or {}).get(name if name in (R.get("parts") or {}) else name.rsplit("_", 1)[0], {})
    g = P.get("ground", "green")
    s = CARD.format(g=g, hex="#%02X%02X%02X" % GROUND[g]) if kind == "card" else HEAD.format(first=FIRST["fix" if kind == "round" else kind])
    if n_style:
        s += (f"Image {n_style} shows the look to follow: the colors, the light, the time of day and the painting style. "
              "Use only its look; do not copy its composition, its camera, or any person in it. ")
    if n_room:
        s += (f"Image {n_room} is the finished painting of the same room, drawn as a panorama, so its straight lines look a little curved. "
              "Everything that appears in both pictures must be the SAME object, with the same design, colors and material. ")
    for q in (B, R, P):
        if q.get("say"):
            s += q["say"].strip() + " "
    if kind in ("room", "ceiling", "floor") and R.get("parts") and (S is None or leaves_shadow(R, S)):
        s += SHADOW
    return s + TAIL


def soften(p: Path) -> None:
    """下絵の、影だけを残した物の跡（中が真っ暗）を、影なしの写し（_b）でやわらげて 1 枚にする"""
    b = p.with_name(p.stem + "_b.png")
    if b.exists():
        x, y = (np.asarray(Image.open(q).convert("RGB"), np.float32) for q in (p, b))
        Image.fromarray(np.maximum(x, y * 0.72).round().astype(np.uint8)).save(p)
        b.unlink()


def owner(R: dict, item: str) -> str | None:
    """物 item をどの絵に描くか: "ceiling"・"floor"・parts の名前。部屋の絵なら None（名前の頭がいちばん長く合う物。previz_room_blender.py と同じ決め方）"""
    return next((k for p, k in sorted(prefixes(R), key=lambda x: -len(x[0])) if item.startswith(p)), None)


def split_items(R: dict, S: dict) -> list[tuple[dict, str]]:
    """部屋の絵から外して、別の絵に描く物と、その parts の名前（"only": "back" の物は、表側を部屋の絵に描くので入らない）"""
    split = {k for k, P in (R.get("parts") or {}).items() if P.get("only") != "back"}
    return [(it, own) for k, it in enumerate(S.get("items") or []) if (own := owner(R, it.get("name", f"{it['type']}{k}"))) in split]


def leaves_shadow(R: dict, S: dict) -> bool:
    """部屋の下絵に、別の絵に描く物の影だけが残るか。宙の綱（rope）と、カメラへ向けて立てる絵（card）は、影を落とさない"""
    return any(it["type"] != "rope" and not R["parts"][own].get("card") for it, own in split_items(R, S))


def baked_ropes(plan: dict, R: dict, S: dict) -> dict:
    """部屋の絵（天井・床の絵も）に描き込まれて、二重に見える提灯の綱（rope の beads）: {綱の名前: 二重に見えるカット}。
    綱は壁から離れているので、絵を描く所と違う所から見ると、壁に描かれた提灯と、3D の玉に貼られた提灯がずれる。
    "only": "back" で裏側だけを別の絵にした綱は、表側が部屋の絵に残るので、分けていないのと同じ"""
    ropes = {it.get("name", f"rope{k}") for k, it in enumerate(S.get("items") or []) if it.get("type") == "rope" and it.get("beads")}
    split, out = {k for k, P in (R.get("parts") or {}).items() if P.get("only") != "back"}, {}
    for x in plan.get("report") or []:
        if x["src"] in ("room", "ceiling", "floor") and x["item"] in ropes and owner(R, x["item"]) not in split:
            out.setdefault(x["item"], set()).update(c for c, _, v in x["by"] if v >= 0.0005)
    return {it: cuts for it, cuts in out.items() if cuts}


def rope_fix(ropes, R: dict) -> str:
    """提灯の綱を、丸ごと別の絵にする書き方（部屋の設定 R の、どこをどう直すか）"""
    own = {it: owner(R, it) for it in sorted(ropes)}
    back = sorted({k for k in own.values() if k in (R.get("parts") or {})})
    out = [f'parts の {k} の "only": "back" を外し' for k in back]
    out += [f'"{k}" から {it} を外し' for it, k in own.items() if k in ("ceiling", "floor") and it in R[k]]     # 同じ長さの名前は、天井・床が先に取る
    add = ", ".join(f'"{it}": {{"items": ["{it}"]}}' for it, k in own.items() if k not in back)
    return "、".join(out + [f"parts に {add} を足し"] * bool(add))


def report(name: str, plan: dict, R: dict, S: dict | None = None) -> None:
    P = plan["room"]
    (l0, l1), (w, h) = P["lon"], P["size"]
    print(f"  {name}: 部屋の絵は、({', '.join(f'{v:g}' for v in (round(x, 2) for x in P['at']))}) から横 {l1 - l0:.0f}° を見回した 1 枚（{P['aspect']}）。"
          f"横 5000 px で描くと、画面の 1 px に絵の {P['per_px'] * 5000:.2f} px")
    for k in ("ceiling", "floor"):
        if k in plan:
            print(f"  {name}: {'天井' if k == 'ceiling' else '床'}の絵は、{'真下から見上げた' if k == 'ceiling' else '真上から見下ろした'} "
                  f"{plan[k]['wide'][0]:.2f} × {plan[k]['wide'][1]:.2f} m（{plan[k]['aspect']}）")
    unseen = set()                                     # "only": "back" の部品のうち、裏側がどのコマにも写らない物
    for k, V in plan["parts"].items():
        for j, v in enumerate(V["views"]):
            e = ", ".join(f"{x:.2f}" for x in v["eye"])
            print(f"  {name}: {k}{f' の {j + 1} 枚目' if len(V['views']) > 1 else ''} は、({e}) から見た絵（{v['aspect']}）"
                  + ("。いつもカメラへ向けて立てる" if V["kind"] == "card" else "。カメラと一緒に回して使う" if V["kind"] == "round" else ""))
        if V["kind"] != "card" and V.get("shown") == 0:
            if ((R.get("parts") or {}).get(k) or {}).get("only") == "back":
                unseen.add(k)
            else:
                print(f"    注意: {k} は、このカットには写らない")
    out = {}
    for x in plan.get("outside", []):
        out.setdefault((x["cut"], x["item"]), []).append(x["i"])
    for (c, it), ii in out.items():
        print(f"  注意: {c} の {min(ii)}〜{max(ii)} コマ目のカメラは、{it} の中か向こう側にある（カメラの dist・oval か、部屋の形を見直す）")

    # 描けない所を、わけになっている物ごとにまとめる
    parts = R.get("parts") or {}
    big = {}
    held = {owner(R, x["item"]) for x in plan["report"] if x["src"] == "room"} & unseen
    for k in sorted(unseen):
        print(f"    注意: {k} の裏側（部屋の絵を描く所から見えない面。\"only\": \"back\" の絵に描く所）は、どのコマにも写りません。"
              + ("写るのは、部屋の絵に描く側だけです。その中に、部屋の絵でも描けない所があります（下の行）" if k in held else "この絵は描かなくて構いません（parts から外せます）"))
    for x in plan["report"]:
        g = big.setdefault((x["item"], x["src"]), {"why": {}, "by": {}, "lump": x["lump"]})
        for c, i, v in x["by"]:
            g["why"][x["why"]] = g["why"].get(x["why"], 0.0) + v
            g["by"][(c, i)] = g["by"].get((c, i), 0.0) + v
    rows = sorted(((max(g["by"].values()), it, src, g) for (it, src), g in big.items()), key=lambda x: -x[0])
    large = [x for x in rows if x[3]["lump"] or x[0] >= 0.01]
    thin = [x for x in rows if x not in large and x[0] >= 0.001]
    if not large and not thin:
        print(f"  {name}: カメラに写る所は、どれかの絵に描ける（画面の 0.1% より大きい抜けはない）")
        return
    if large:
        print(f"  {name}: どの絵にも描けない所（描いた所から見えない面。手前の物の色が貼られて、二重に見えやすい）")
    for m, it, src, g in large:
        why = max(g["why"], key=g["why"].get)
        own = owner(R, it)
        if src != "room" and src in parts:
            tip = f"parts の {src} の \"views\" を {int(parts[src].get('views', 1)) + 1} にする（別の所からの絵を足す）"
        elif why == "out":
            tip = "真下か真上に近い所。\"floor\"・\"ceiling\" に入れて、別の絵にする"
        elif why == "slant":
            tip = "斜めから描かれて伸びる所。\"floor\"・\"ceiling\" か parts に入れて、別の絵にする"
        elif own in parts:
            tip = f"parts の {own} の \"only\": \"back\" を外す（裏側だけでなく、{own} の全部を別の絵にして、部屋の絵からは抜く）"
        elif why == "behind" or g["why"].get("behind", 0.0) > 0.25 * g["why"].get("self", 0.0):
            tip = f"壁や床から出ているので、見えない面と、後ろに隠れた所が写る。parts に \"{it}\": {{\"items\": [\"{it}\"]}} を足す"
        else:
            tip = f"{it} の、部屋の絵から見えない面が写る。parts に \"{it}\": {{\"items\": [\"{it}\"], \"only\": \"back\"}} を足す"
        c, i = max(g["by"], key=g["by"].get)
        print(f"    {it}: 画面の {m * 100:.1f}%（いちばん多いのは {c} の {i} コマ目） → {tip}")
    if large:
        print('    （人の手前を通る物には "front": true も書く。only・views・round・card のどれとも一緒に書ける）')
    ropes = baked_ropes(plan, R, S or {})
    if ropes:
        print(f"  ⚠ {name}: 提灯の綱（{'・'.join(sorted(ropes))}）が、部屋の絵に描き込まれます。このまま描かせると、動画（{'・'.join(sorted(set().union(*ropes.values())))}）で、"
              f"手前の提灯の後ろに、壁に描かれた提灯がずれて残り、二重に見えます。部屋の絵を描かせる前に、{rope_fix(ropes, R)}て、綱と提灯を丸ごと別の絵にしてください")
    if thin:
        print(f"  {name}: 細い筋になる所（動画で、カメラが止まる・ゆっくりになる所から見て、気になる物だけ parts に足す）: "
              + "・".join(f"{it} {m * 100:.1f}%" for m, it, _s, _g in thin))


def check_sheet(bgd: Path, plan: dict, cut: str, n: int = 6) -> None:
    """描けない所に赤い印を付けた、コマの一覧"""
    ii = plan["checked"].get(cut, [])
    ii = [i for i in ii if (bgd / cut / f"{i:04d}.png").exists()]
    if not ii:
        return
    pick = [ii[round(k * (len(ii) - 1) / max(1, min(n, len(ii)) - 1))] for k in range(min(n, len(ii)))]
    nx, ny = plan["grid"]
    tw, th = 640, 360
    sheet = Image.new("RGB", (tw * 3 + 20, (th + 10) * ((len(pick) + 2) // 3)), (255, 255, 255))
    for q, i in enumerate(pick):
        im = Image.open(bgd / cut / f"{i:04d}.png").convert("RGB")
        im = im.resize((tw, round(tw * im.height / im.width)), Image.LANCZOS).convert("RGBA")
        red = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(red)
        sx, sy = im.width / (nx - 1), im.height / (ny - 1)
        for a, b in plan["marks"].get(cut, {}).get(str(i), []):
            y = im.height - b * sy
            d.rectangle([a * sx - sx / 2, y - sy / 2, a * sx + sx / 2, y + sy / 2], fill=(255, 0, 0, 170))
        im = Image.alpha_composite(im, red)
        ImageDraw.Draw(im).text((8, 6), f"{i}", fill=(255, 255, 0, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255), font_size=22)
        sheet.paste(im.convert("RGB"), ((q % 3) * (tw + 10), (q // 3) * (th + 10)))
    sheet.save(bgd / f"{cut}_check.jpg", quality=88)


def movie(bgd: Path, cut: str, fps: int) -> Path | None:
    """背景だけの動画（手前の物も、もう重なっている）"""
    from .render import write_movie
    if not (bgd / cut / "0001.png").exists():
        return None
    return write_movie(["-framerate", fps, "-i", bgd / cut / "%04d.png", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"], bgd / f"{cut}.mp4")


def paint(art: Path, bgd: Path, B: dict, R: dict, name: str, plan: dict, redo, dry: bool, jobs: int, S: dict | None = None,
          down: dict | None = None) -> None:
    """渡す絵と文を出す（dry）か、Nano Banana 3 に描かせる。部屋の絵を先に描き、ほかの絵に見本として渡す。
    down: 使えなかったわけを "why" に入れる控え（あとの部屋も頼まない）。なければ、ここで止まる"""
    from . import nb3 as NB
    bg_dir = art / "src" / "bg"
    style = art / B["style"] if B.get("style") else None
    if style is not None and not style.exists():
        raise SystemExit(f"見本の絵がありません: {style}")
    mine = lambda n: max((r for r in B["rooms"] if n.startswith(f"{r}_")), key=len, default="") == name
    must_know([n for n in redo or [] if mine(n)], [f"{name}_{n}" for n, *_ in pictures(plan)], "--redo", f"部屋 {name} の絵")
    todo = [(n, k, v) for n, k, v in pictures(plan) if (redo and f"{name}_{n}" in redo) or find(bg_dir, f"{name}_{n}") is None]
    if not todo:
        print(f"  {name}: 描いた絵はもうある（描き直すときは --redo {name}_<絵>）")
        return
    mind = down is None
    down, total, before = {"why": None} if mind else down, [], Before(art)

    def tail(n, kind):
        return "_" + R["parts"][n].get("ground", "green") if kind == "card" else ""

    def one(t):
        n, kind, v = t
        if down["why"]:
            return
        ims = [Image.open(bgd / f"{name}_{n}_layout.png").convert("RGB")]
        ns = nr = None
        if style is not None:
            ims.append(Image.open(style).convert("RGB"))
            ns = len(ims)
        rp = find(bg_dir, f"{name}_room") if n != "room" else None
        if rp is not None:
            ims.append(Image.open(rp).convert("RGB"))
            nr = len(ims)
        text = prompt(B, R, n, kind, ns, nr, S)
        if dry:
            kd = art / "src" / "draw" / "nb3" / f"bg_{name}_{n}"
            kd.mkdir(parents=True, exist_ok=True)
            for i, im in enumerate(ims, 1):
                im.save(kd / f"image{i}.png")
            (kd / "prompt.txt").write_text(text, encoding="utf-8")
            to = f"{name}_{n}{tail(n, kind)}.png"
            print(f"  {name}: {n}（{v['aspect']}）に渡す絵 {len(ims)} 枚と文 → {kd}（{in_order(kd)}。描けたら src/bg/{to} に置く）")
            return
        print(f"  {name}: {n} を Nano Banana 3 に描かせる（{B.get('size', '4K')}）…", flush=True)
        try:
            got, usage = NB.generate(text, [NB.png_bytes(im) for im in ims], size=B.get("size", "4K"), aspect=v["aspect"], thinking="high")
        except SystemExit as e:
            down["why"] = str(e)
            print(f"  ✗ {name}: {n} を描けなかった（{e}）")
            return
        out = bg_dir / f"{name}_{n}{tail(n, kind)}.png"
        before.image(got[-1].convert("RGB"), out)
        total.append(usage["dollars"])
        print(f"  {name}: {n} {got[-1].width}×{got[-1].height}、{usage['seconds']} 秒、およそ {usage['dollars']:.2f} ドル → {out}")
    if dry or todo[0][0] != "room":
        head, rest = [], todo
    else:
        head, rest = todo[:1], todo[1:]
    for t in head:
        one(t)
    with ThreadPoolExecutor(1 if dry else max(1, jobs)) as ex:
        list(ex.map(one, rest))
    if dry and todo[0][0] == "room" and len(todo) > 1:
        print(f"  {name}: 部屋の絵（room）を先に描いて src/bg/ に置き、もう一度 --nb3 --dry を動かすと、ほかの絵にも見本として付く")
    if total:
        print(f"  この回でかかったお金 およそ {sum(total):.2f} ドル")
    if mind and down["why"]:
        NB.stop(down["why"])


def run(scene: Path, cfg: dict, base: dict, bgd: Path, only=None, redo=None, nb3=False, dry=False, jobs: int = 2, down: dict | None = None) -> set:
    """部屋のあるカットの背景を作る。使ったカットの名前を返す（ほかのカットは previz_bg が作る）。down: paint と同じ"""
    art = Path(scene) / "art"
    B, S, cuts = cfg["bg"], cfg["set"], cfg["cuts"]
    rooms = B["rooms"]
    check(rooms, S, cuts)
    mine = {c for R in rooms.values() for c in R["cuts"]}
    if only and not mine & set(only):
        return mine
    use = {r: R for r, R in rooms.items() if not only or set(R["cuts"]) & set(only)}
    by = {c["name"]: c for c in cuts}
    bg_dir = art / "src" / "bg"
    bg_dir.mkdir(parents=True, exist_ok=True)
    base = {**base, "out": str(bgd), "cuts": [c for c in cuts if c["name"] in mine]}

    # 1. 描く所を決めて、下絵を写す
    sigs, lays, stale = {}, {}, {}
    for r, R in use.items():
        geo = {k: ({q: {a: b for a, b in P.items() if a not in ("say", "front")} for q, P in v.items()} if k == "parts" else v)
               for k, v in R.items()}
        sigs[r] = _sig({"room": geo, "set": S, "size": base["size"], "fps": base["fps"], "ver": VER,
                        "cuts": [{k: v for k, v in by[c].items() if k != "hold"} for c in R["cuts"]]})
        # 下絵の写し方の印。綱を別の絵にした部屋で、前の版の下絵（綱の影が残っている）だけを写し直す。描いた絵と、貼った写しは作り直さない
        lays[r] = sigs[r] + (" 綱の影なし" if any(it["type"] == "rope" and not R["parts"][own].get("card") for it, own in split_items(R, S)) else "")
        sp = bgd / f"{r}_plan_sig.txt"
        plan = read_kept(bgd / f"{r}_plan.json", need=("room", "parts"))
        lay = [bgd / f"{r}_{n}_layout{e}.png" for n, kind, _ in pictures(plan) for e in ("", "_cut")[: 1 + (kind == "card")]] if plan else []
        if not plan or lacking(lay) or not sp.exists() or sp.read_text(encoding="utf-8", errors="replace") != lays[r]:
            stale[r] = R
    if stale:
        print(f"[previz --bg] 回り込む部屋の、絵を描く所を決めて下絵を写す（{'・'.join(stale)}）")
        for r in stale:                                # 写しているとちゅうで止まったら、次に写し直す
            unmark(bgd / f"{r}_plan_sig.txt")
        run_blender({**base, "mode": "room_plan", "only": None, "rooms": stale}, bgd, "job_bg_room_plan.json", TOOL)
        for r, R_ in stale.items():
            plan = read_kept(bgd / f"{r}_plan.json", "もう一度動かしてください", need=("room", "parts"))
            must_have([bgd / f"{r}_{n}_layout.png" for n, _, _ in pictures(plan)], f"{r} の下絵")
            for n, kind, _ in pictures(plan):
                soften(bgd / f"{r}_{n}_layout.png")
                if kind == "card":            # 透明の地の下絵を、1 色の地に
                    p = bgd / f"{r}_{n}_layout.png"
                    im = Image.open(p).convert("RGBA")
                    im.save(bgd / f"{r}_{n}_layout_cut.png")
                    Image.alpha_composite(Image.new("RGBA", im.size, (*GROUND[R_["parts"][n].get("ground", "green")], 255)), im).convert("RGB").save(p)
            (bgd / f"{r}_plan_sig.txt").write_text(lays[r], encoding="utf-8")
    plans = {}
    for r, R in use.items():
        plans[r] = read_kept(bgd / f"{r}_plan.json", "もう一度動かしてください", need=("room", "parts"))
        for k, V in plans[r]["parts"].items():
            V["front"] = bool(R["parts"][k].get("front"))
        write_json(bgd / f"{r}_plan.json", plans[r])
        report(r, plans[r], R, S)

    # 2. 描かせる
    if nb3 or dry:
        for r, R in use.items():
            paint(art, bgd, B, R, r, plans[r], redo, dry, jobs, S, down)
        if dry:
            return mine

    # 3. 貼って、1 コマずつ写す
    sp = bgd / "plates_room.json"
    old = read_kept(sp)
    was = dict(old)
    dp = bgd / "room_drawn.json"             # 部屋の絵を、どの parts を外した下絵で描いたか
    drawn = read_kept(dp)
    if broken(dp):                           # 絵をまだ描いていないときの控えは、空（{}）
        print(f"  ⚠ {dp.name}（部屋の絵を、どの下絵で描いたかの控え）が読めないので、いまの下絵で描いた絵とみて続けます。描いたあとでカメラや parts を変えていたら、動画で合っているかを見てください")
    pics, want, files = {}, [], {}
    for r, R in use.items():
        pics[r], rough = {}, []
        for n, kind, v in pictures(plans[r]):
            p = find(bg_dir, f"{r}_{n}")
            if p is None:
                rough.append(n)
                p = bgd / (f"{r}_{n}_layout_cut.png" if kind == "card" else f"{r}_{n}_layout.png")
                if not p.exists():
                    raise SystemExit(f"{r} の {n} の絵がありません（{bg_dir / f'{r}_{n}.png'}）")
            else:
                w, h = Image.open(p).size
                if abs(off_by((w, h), v["size"])) > 0.015:
                    raise SystemExit(f"{p.name} の縦横比（{w}×{h}）が、下絵（{v['size'][0]}×{v['size'][1]}）と違います。切らずに、下絵と同じ {v['aspect']} で描き直す")
                if kind == "card" and Image.open(p).mode not in ("RGBA", "LA") and alpha_of(Image.open(p)) is None:
                    raise SystemExit(f"{p.name} は、透明な地の PNG か、緑の地の絵（{r}_{n}_green.png。緑の物は _magenta.png）にする")
                per = v.get("near_px") or v.get("per_px") or 0        # 絵の横幅（px）をかけると、画面の 1 px に絵の何 px か（前の版の控えには、部屋の絵にしかない）
                small = tell_small(p, 1 / (per * w), more="カメラを離すか、寄って見せる物を parts に分けてください") if per else ""
                if small:
                    print(f"  {small}")
            pics[r][n] = str(p)
        old_ones = []                        # 描いたあとで、描く所や範囲が変わった絵（そのまま貼ると、ゆがむ・ずれる）
        for n, kind, v in pictures(plans[r]):
            p = find(bg_dir, f"{r}_{n}")
            if p is None:
                continue
            g, d = geo_of(v), drawn.get(f"{r}_{n}")
            if not d or not _same_file(d["sig"], p):
                drawn[f"{r}_{n}"] = {"sig": _file_sig(p), "geo": g}
            else:
                d["sig"] = _file_sig(p)       # 前の版の形（秒まで）の控えを、今の形に
                if not same_geo(d["geo"], g):
                    old_ones.append(n)
        if old_ones:
            print(f"  ⚠ {r}: 描いたあとで、描く所や範囲が変わった絵があります（{'・'.join(old_ones)}）。前の絵のまま貼ると、ゆがむ・ずれる。"
                  "新しい下絵で描き直すか、カメラ・部屋の形・parts を描いたときに戻す"
                  f"（--nb3 なら --redo {' '.join(f'{r}_{n}' for n in old_ones)} も付ける）")
        painted = find(bg_dir, f"{r}_room")
        if painted:                          # 部屋の絵を描いたあとで parts を変えると、その物が部屋の絵に残る（か、足りない）
            out = sorted({i for P in (R.get("parts") or {}).values() if P.get("only") != "back" for i in P["items"]})
            d = drawn.get(r)
            if not d or not _same_file(d["sig"], painted):
                d = drawn[r] = {"sig": "", "out": out}
            d["sig"] = _file_sig(painted)
            if d["out"] != out:
                more, less = [i for i in out if i not in d["out"]], [i for i in d["out"] if i not in out]
                print(f"  ⚠ {r}: {painted.name} は、parts を変える前の下絵で描いた絵です。"
                      + (f"{'・'.join(more)} が部屋の絵に残っていて、別に描いた絵と二重になります。" if more else "")
                      + (f"{'・'.join(less)} が部屋の絵にありません。" if less else "")
                      + f"新しい下絵 {bgd / f'{r}_room_layout.png'} で、部屋の絵も描き直す（--nb3 なら --redo {r}_room も付ける）")
        if rough:
            print(f"  {r}: まだ描いていない絵（{'・'.join(rough)}）は、下絵のまま貼る")
            print(f"    次: 下絵（{bgd / f'{r}_<絵>_layout.png'}）の形のとおりに描いて、{bg_dir / f'{r}_<絵>.png'} に置き、もう一度 --bg を動かす"
                  "（画像 AI に渡す絵と文は --bg --nb3 --dry。手前に立つ物は、透明な地か緑の地の絵）")
        s = {"plan": sigs[r], "front": [k for k, V in plans[r]["parts"].items() if V["front"]],
             "pics": {n: _file_sig(Path(p)) for n, p in pics[r].items()}}
        for c in R["cuts"]:
            if only and c not in only:
                continue
            files[c] = plate_files(bgd, by[c], base["fps"], any(V["front"] for V in plans[r]["parts"].values()))
            if not _same_sig(old.get(c), s) or lacking(files[c]):
                want.append(c)
            old[c] = _sig(s)
    write_json(dp, drawn)
    if not want and old != was:
        write_json(sp, old)
    if want:
        print(f"[previz --bg] 絵を部屋の形に貼って、コマごとに写す（{'・'.join(want)}）")
        go = {r: R for r, R in use.items() if set(R["cuts"]) & set(want)}
        write_json(sp, {k: v for k, v in was.items() if k not in want})   # とちゅうで止まったら、写しかけたカットは次に写し直す
        for c in want:
            if (bgd / f"{c}_front").exists():
                unmark(bgd / f"{c}_front")
        run_blender({**base, "mode": "room_plates", "only": want, "rooms": go, "pictures": pics}, bgd, "job_bg_room_plates.json", TOOL)
        write_json(sp, {k: v for k, v in old.items() if k not in want or not lacking(files[k])})
        must_have([p for c in want for p in files[c]], "背景の写し", "もう一度動かすと、足りないカットだけを写し直します")
    for r, R in use.items():
        for c in R["cuts"]:
            if c not in want:
                continue
            check_sheet(bgd, plans[r], c)
            m = movie(bgd, c, base["fps"])
            print(f"  {c}: 背景 → {bgd / c}\\0000.png …" + (f"、動画 {m}" if m else "") + f"、描けない所の印 {bgd / f'{c}_check.jpg'}")
    return mine
