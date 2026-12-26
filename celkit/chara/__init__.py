"""キャラの型（template.json・prompts.json）と、キャラの箱（chara/<名前>/）を扱う。作りかけ（描いた絵から部品の型を作る段は、まだない）。

  python -m celkit chara new     <箱> --who <英字の名前> [--display 表示名]   箱のひな形（chara.json）を作る
  python -m celkit chara files   <箱>                        決まった名前の絵がそろっているかを見る
  python -m celkit chara prompts <箱> [--pose front] [--out フォルダ]   頼み方の文を、キャラの言葉で書き出す（Flow に貼る）
  python -m celkit chara pack    <箱> --into <場面> [--replace]          絵を場面に写し、art.json と scene.json のそのキャラの所を書く
  python -m celkit chara check   <箱> [--out フォルダ] [--set 値] [--use 絵]   部品を場面でいちばん大きく動く所に置き、絵がこわれる所を探す（check.py）

型（このフォルダ）はキャラに依らない: 部品の名前と重なりの順、切り抜き方、揺れ、顔の部品のキー、気持ちとの対応表、頼み方の文。
箱はキャラごと。絵は決まった名前で置き、chara.json にファイル名は書かない:
  chara.json        名前・声・性格・英語の言葉（words）・座標（faceBox・poses・rig・body）・向きの途中の絵（frames）
  manifest.json     絵ごとの出どころ（道具・元のファイル・sha256）と了承の印
  art/<ポーズ>.png   ポーズの絵（front.png・turnL2.png と、向きの途中の絵）
  parts/<ポーズ>/    髪と体の部品（<部品>.png）と型（<部品>_mask.png）、all_mask.png。parts/empty.png は透明な台
  faces/<ポーズ>/    顔の部品（<部品>_<キー>.png か .jpg）、brow_base、white_<キー>、iris_<キー>
  faces/<ポーズ>/whole/  髪の下に隠れる所まで丸ごと描いた顔の部品（<部品>_<キー>.png。あれば、髪で消した所にその線を敷く）
  parts/<ポーズ>/hair_nobrow_patch.png  髪の上に描かれた眉を消させた所だけの絵（透明つき。あれば前髪と耳の前の髪を切る前に重ねる。型の patchIf）
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

from ..util import half, read_json, strip_comments, swap_in

HERE = Path(__file__).resolve().parent
EXTS = (".png", ".jpg", ".jpeg", ".webp")


def load_json(p) -> dict:
    return read_json(p)


def save_json(p, obj) -> None:
    half(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    swap_in(half(p), Path(p))


def template() -> dict:
    return load_json(HERE / "template.json")


def prompt_spec() -> dict:
    return load_json(HERE / "prompts.json")


class Box:
    """キャラの箱（chara.json のあるフォルダ）。"""

    def __init__(self, d):
        self.dir = Path(d).resolve()
        f = self.dir / "chara.json"
        if not f.is_file():
            raise SystemExit(f"{self.dir} はキャラの箱ではありません（chara.json がありません。python -m celkit chara new）")
        self.c = load_json(f)
        self.who = self.c["who"]
        self.T = template()

    def find(self, stem: str) -> str | None:
        """箱からの相対の名前（拡張子なし）で絵を探す。.png・.jpg などのどれか。"""
        for e in EXTS:
            if (self.dir / (stem + e)).is_file():
                return stem + e
        return None

    def need(self, stem: str) -> str:
        f = self.find(stem)
        if not f:
            raise SystemExit(f"{self.who}: {stem}.png（か .jpg）がありません（python -m celkit chara files {self.dir}）")
        return f

    def face_poses(self) -> list[str]:
        """顔の部品のあるポーズ（型の順）。"""
        return [p for p in self.T["poses"] if p in self.c.get("poses", {})]

    def parts(self) -> list[str]:
        return [p for p in self.T["parts"]["order"] if p == "@faces" or p in self.c.get("parts", [])]

    def prefix(self, pose: str) -> str:
        tag = self.T["poses"][pose]["tag"]
        return f"{self.who}_{tag}_" if tag else f"{self.who}_"

    def cel(self, pose: str) -> str:
        return self.T["poses"][pose]["cel"].replace("{who}", self.who)

    def all_poses(self) -> list[tuple[int, str]]:
        """顔のあるポーズと向きの途中の絵（角度, 名前）。角度の大きさの順。"""
        out = [(self.T["poses"][p]["yaw"], p) for p in self.face_poses()]
        out += [(int(y), n) for n, y in (self.c.get("frames") or {}).items()]
        return sorted(out, key=lambda t: abs(t[0]))

    def words(self) -> dict:
        w = dict(self.c.get("words") or {})
        w.setdefault("her", "her")
        w.setdefault("Her", w["her"][:1].upper() + w["her"][1:])
        w.setdefault("she", "she")
        w.setdefault("girl", "girl")
        w.setdefault("him", {"his": "him"}.get(w["her"], w["her"]))   # 「〜の前の」の形（her・him）
        # 言葉の中の {her} なども埋める
        for _ in range(3):
            w = {k: (v.format_map(_Keep(w)) if isinstance(v, str) else v) for k, v in w.items()}
        return w


class _Keep(dict):
    """format_map で、まだ決まっていない {…} はそのまま残す（{w}・{h} など、あとで下絵から決める数）。"""

    def __missing__(self, k):
        return "{" + k + "}"


def _fmt(s: str, *dicts) -> str:
    d = {}
    for x in dicts:
        d.update(x)
    return s.format_map(_Keep(d))


# ---------- 頼み方の文 ----------

def turn_words(B: Box, pose: str) -> dict:
    t = prompt_spec()["turn"].get(pose) or {"sentence": "", "clause": "", "faceKind": "face"}
    w = B.words()
    return {"turn_sentence": _fmt(t["sentence"], w), "turn_clause": _fmt(t["clause"], w), "face_kind": t["faceKind"]}


def request_text(B: Box, name: str, pose: str, **vals) -> str:
    PS = prompt_spec()
    return _fmt(PS["requests"][name]["text"], B.words(), turn_words(B, pose), {k: str(v) for k, v in vals.items()})


def batch_text(B: Box, kind: str, keys: list[str], pose: str, image: str | None = None) -> str:
    """faces・brows の束: 1 回の頼みで、別々の編集を何枚か。keys は lines の名前（eyes.h・brow.r など）。"""
    PS = prompt_spec()
    W = PS["batches"][kind]
    w = B.words()
    edits = []
    for i, k in enumerate(keys, 1):
        L = PS["lines"][k]
        lab = f" ({L['label']})" if L.get("label") else ""
        edits.append(f"EDIT {i}{lab}: " + _fmt(L["text"], w, {"i": str(i)}))
    n = len(keys)
    vals = {"count": f"{n} SEPARATE edits" if n > 1 else "1 edit", "edits": " ".join(edits), "model": PS["model"],
            "image_ref": f" {image}," if image else " of", "image_sp": f" {image}" if image else "",
            "eyes_keep": W.get("eyesKeep", "") if any(k.startswith("eyes.") for k in keys) else ""}
    return _fmt(W["text"], w, turn_words(B, pose), vals)


def split_texts(B: Box, name: str, pose: str, one: bool = False) -> list[tuple[str, str]]:
    """head と edits の形の頼み（parts.split_short）を組む。one=False なら Flow 用に 1 つの文（「4 SEPARATE edits ... EDIT 1 ...」）、
    one=True なら API 用に 1 枚ずつ（保存名, 文）の並び。"""
    R = prompt_spec()["requests"][name]
    w, t = B.words(), turn_words(B, pose)
    eds = R["edits"]
    if one:
        return [(e["save"], _fmt(R["head"], w, t, {"count": "1 edit"}) + f" EDIT ({e['label']}): " + _fmt(e["text"], w, t)) for e in eds]
    body = " ".join(f"EDIT {i} ({e['label']}): " + _fmt(e["text"], w, t) for i, e in enumerate(eds, 1))
    return [(" / ".join(e["save"] for e in eds), _fmt(R["head"], w, t, {"count": f"{len(eds)} SEPARATE edits"}) + " " + body)]


def guide_text(B: Box, key: str, pose: str, **vals) -> str:
    return _fmt(prompt_spec()["guides"][key]["text"], B.words(), turn_words(B, pose), {k: str(v) for k, v in vals.items()})


def prompts_plan(B: Box, pose: str) -> list[dict]:
    """1 つのポーズの頼み方を、Flow に貼る順に並べる。"""
    PS = prompt_spec()
    T = B.T
    have = set(B.c.get("parts", []))
    out = []
    R = PS["requests"]
    if all(p in have for p in R["parts.split"]["needs"]):
        out.append({"name": "parts.split", "attach": f"art/{pose}.png", "save": R["parts.split"]["save"],
                    "text": request_text(B, "parts.split", pose)})
        out.append({"name": "parts.outer_fix", "attach": "（同じ会話のつづき）", "save": R["parts.outer_fix"]["save"],
                    "when": R["parts.outer_fix"]["say"], "text": request_text(B, "parts.outer_fix", pose)})
        out.append({"name": "parts.side_bangs", "attach": "（同じ会話のつづき）", "save": R["parts.side_bangs"]["save"],
                    "text": request_text(B, "parts.side_bangs", pose, image=f"{pose}.png")})
    elif all(p in have for p in R["parts.split_short"]["needs"]) and not any(p in have for p in R["parts.split_short"]["lacks"]):
        out.append({"name": "parts.split_short", "attach": f"art/{pose}.png", "save": R["parts.split_short"]["save"],
                    "when": R["parts.split_short"]["say"], "text": split_texts(B, "parts.split_short", pose)[0][1]})
    else:
        miss = [p for p in R["parts.split"]["needs"] if p not in have]
        out.append({"name": "parts.split", "text": f"（型の文は {', '.join(miss)} のあるキャラの形。このキャラの部品に合わせた文を、型に書き足してから使う）"})
    brows = [f"brow.{k}" for k in T["faces"]["list"]["brow"]["keys"] if k != T["faces"]["list"]["brow"]["rest"]]
    out.append({"name": "brows", "attach": f"parts/{pose}/headbody の元の絵", "save": [k.replace(".", "_") for k in brows],
                "text": batch_text(B, "brows", brows, pose)})
    lines = [k for k in PS["lines"] if k.split(".")[0] in ("eyes", "mouth", "cheek", "white", "iris")]
    mx = PS["batches"]["faces"]["max"]
    nb = -(-len(lines) // mx)  # 束の数。大きさはなるべくそろえる（1 枚だけの束を作らない）
    sizes = [len(lines) // nb + (1 if i < len(lines) % nb else 0) for i in range(nb)]
    starts = [sum(sizes[:i]) for i in range(nb)]
    for i, n in zip(starts, sizes):
        chunk = lines[i:i + n]
        item = {"name": "faces", "attach": f"顔の切り出し（{pose} の faceCrop を 3 倍）", "save": [k.replace(".", "_") for k in chunk],
                "text": batch_text(B, "faces", chunk, pose)}
        out.append(item)
        if "eyes.w" in chunk:
            out.append({"name": "gaze_w", "attach": "（同じ会話のつづき）", "save": ["white_w"],
                        "text": request_text(B, "gaze_w", pose, from_edit=chunk.index("eyes.w") + 1, next_edit=len(chunk) + 1)})
    out.append({"name": "gaze_h", "attach": f"faces/{pose}/eyes_h", "save": ["white_h", "iris_h"], "text": request_text(B, "gaze_h", pose)})
    for k in PS["guides"]:
        if k == "note":
            continue
        out.append({"name": f"guide {k}", "attach": f"口の下絵（{k[-1]}）", "save": [k.replace(".", "_")],
                    "when": PS["guides"]["note"], "text": guide_text(B, k, pose)})
    return out


def cmd_prompts(box: str, pose: str | None, out: str | None) -> None:
    B = Box(box)
    # 空の言葉は、だまって抜けた文にせず、【名前】のまま出して、あとで知らせる
    help_, W = prompt_spec()["words"], B.c.setdefault("words", {})
    blank = [k for k, h in help_.items() if not h.get("optional") and not str(W.get(k) or "").strip()]
    W.update({k: f"【{k}】" for k in blank})
    lost = set()
    poses = [pose] if pose else B.face_poses() or list(B.T["poses"])
    for p in poses:
        md = [f"# {B.c.get('display', B.who)} の頼み方（{p}）", "",
              "Google Flow の Nano Banana 3（思考レベル 高、出力 1）。文は 1 行のまま貼る（改行で送られる）。", ""]
        for it in prompts_plan(B, p):
            md.append(f"## {it['name']}")
            if it.get("attach"):
                md.append(f"- 添付: {it['attach']}")
            if it.get("save"):
                md.append(f"- 保存名: {' / '.join(it['save'])}")
            if it.get("when"):
                md.append(f"- いつ: {it['when']}")
            md += ["", it["text"], ""]
        text = "\n".join(md)
        lost |= {k for k in blank if f"【{k}】" in text}
        if out:
            o = Path(out)
            o.mkdir(parents=True, exist_ok=True)
            f = o / f"prompts_{p}.md"
            f.write_text(text, encoding="utf-8", newline="\n")
            print(f"  {f}")
        else:
            print(text)
    if lost:
        print(f"  ⚠ chara.json の words に、空の言葉が {len(lost)} 個あります（文には【名前】のまま出しました。英語で埋めてから、もう一度書き出してください）:")
        for k in help_:
            if k in lost:
                print(f"    {k}: {help_[k]['say']}（例: {help_[k]['eg']}）")


# ---------- 絵がそろっているか ----------

def expected_files(B: Box) -> list[tuple[str, str, bool]]:
    """(箱からの名前（拡張子なし）, 何の絵か, なくてもよいか)。"""
    T = B.T
    out = [("parts/empty", "透明な台", False)]
    for yaw, p in B.all_poses():
        out.append((f"art/{p}", f"ポーズの絵（{yaw} 度）", False))
    for p in B.face_poses():
        out.append((f"parts/{p}/all_mask", "セルを丸ごと消す型", False))
        for part in B.parts():
            if part == "@faces":
                continue
            L = T["parts"]["list"][part]
            if L["from"]:
                out.append((f"parts/{p}/{part}", L["say"], False))
            out.append((f"parts/{p}/{part}_mask", L["say"] + " の型", False))
        for slot, F in T["faces"]["list"].items():
            if F["base"] == "brow_base":
                out.append((f"faces/{p}/brow_base", "眉の元（前髪のない額）", False))
            for k in F["keys"]:
                if k != F["rest"]:
                    out.append((f"faces/{p}/{slot}_{k}", f"{slot} {k}（{F['say'][k]}）", True))
            G = F.get("gaze")
            if G:
                for k in G["whites"]:
                    out.append((f"faces/{p}/white_{k}", f"白目だけ（{k}）", True))
                for k in G["iris"]:
                    out.append((f"faces/{p}/iris_{k}", f"黒目だけ（{k}）", True))
    return out


TALK = ("eyes_h", "eyes_c", "mouth_A", "mouth_E", "mouth_I", "mouth_U", "mouth_O")   # 話して、まばたきするのに要る差し替え


def cmd_files(box: str) -> int:
    from PIL import Image
    B = Box(box)
    paper = tuple(B.c.get("paper") or B.T["frame"])
    need, opt_, n, n_need, odd = {}, {}, 0, 0, []
    for stem, say, opt in expected_files(B):
        n_need += not opt
        # 作る順番（型の steps）: ③ 正面の絵 → ④ 部品 → ⑤ 顔の部品 → ⑥ 14 度の顔
        d, _, name = stem.partition("/")
        step = "⑥ 14 度の顔" if "turn" in stem else {"art": "③ 正面の絵", "parts": "④ 部品", "faces": "⑤ 顔の部品"}[d]
        if d == "faces" and name.split("/")[-1] in TALK and "⑥" not in step:
            step = "⑤ 顔の部品・先に作る（話して、まばたきする）"
        elif opt and "⑥" not in step:
            step = "⑤ 顔の部品・そのあと（表情が増える）"
        f = B.find(stem)
        if f:
            n += 1
            if d in ("art", "parts"):
                with Image.open(B.dir / f) as im:
                    if im.size != paper:
                        odd.append(f"{f}（{im.size[0]}×{im.size[1]}）")
        else:
            (opt_ if opt else need).setdefault(step, []).append(f"{stem}（{say}）")

    def show(groups):
        for step in sorted(groups, key=lambda s: (s[0], "先に" not in s)):
            print(f"    {step}")
            for x in groups[step]:
                print(f"      {x}")
    print(f"  {B.who}: そろっている絵 {n} 枚（組み立てに要る絵は、全部で {n_need} 枚）")
    print(f"  絵の大きさ: art と parts は、紙と同じ {paper[0]}×{paper[1]}。型（_mask）は白黒の絵で、使う所が白。faces は、紙と同じ大きさか、顔の切り出し（celkit facecrops で出る絵）と同じ形")
    if odd:
        print("  ⚠ 紙と大きさの違う絵（ずれて見えます）:\n      " + "\n      ".join(odd))
    if need:
        print("  ⚠ ないと組み立てられない絵:")
        show(need)
        if "⑥ 14 度の顔" in need:
            print("    （はじめは正面だけでよければ、chara.json の poses から turnL2 を消すと、⑥ は要らなくなる。顔は横を向かない）")
    if opt_:
        print("  まだない差し替え（なくても動く。その表情は元の絵のまま）:")
        show(opt_)
    return 1 if need or odd else 0


# ---------- 場面の形にする ----------

def build(B: Box, rel) -> dict:
    """art.json と scene.json に入れる、このキャラの所を作る。rel は箱からの名前を、場面の art からの名前にする関数。"""
    T, C, who = B.T, B.c, B.who
    cels = [{"name": f"{who}_up", "src": rel(B.need("art/front")), **{k: v for k, v in T["cel"].items() if k != "note"}}]
    # ポーズ（顔の向き）
    pc, noface, face_at = {}, [], {}
    for yaw, p in B.all_poses():
        pc[p] = rel(B.need(f"art/{p}"))
        if p not in B.face_poses():
            noface.append(p)
        elif p != "front":
            face_at[p] = [0, 0]
    poses = [{"name": who, "base": "front", "faceBox": C["faceBox"], "cels": pc, "noFace": noface, "faceAt": face_at}]
    cutouts, faces, layer_parts = [], [], []
    for p in B.face_poses():
        pre, cel, P = B.prefix(p), B.cel(p), C["poses"][p]
        # 部品の置き場所と使い方は、ポーズごとに chara.json で替えられる:
        #   partsDir: 部品のフォルダ（parts/ の下。既定はポーズの名前）
        #   partsAsIs: true … 部品の絵（<部品>.png）をそのまま使う（型は <部品>_mask。広げない・ぼかさない・当て布や影をしない。顔の部品の消しは型どおりかける）。
        #              Flow などで隠れる所まで丸ごと描いて切り抜いた部品のとき
        #   partsOrder: 重ねの順（"@faces" が顔の部品の所。既定は型の順）
        #   clearFill: 型の clearFill（消しの埋め。art.clear_parts）に足す設定。"orphanPaint": true … 房のかけらを消した所のうち、
        #              髪の型の外は透明にせず塗る
        pdir = P.get("partsDir") or p
        asis = bool(P.get("partsAsIs"))
        W = T["whole"]
        cutouts.append({"name": pre + "whole", "cel": cel, "mask": rel(B.need(f"parts/{pdir}/all_mask")), "grow": W["grow"],
                        "feather": W["feather"], "plate": rel(B.need("parts/empty")), "plateFeather": W["plateFeather"]})
        order = P.get("partsOrder") or B.parts()
        for part in order:
            if part == "@faces":
                for slot in T["faces"]["order"]:
                    Fd = T["faces"]["list"][slot]
                    base = B.need(f"faces/{p}/brow_base") if Fd["base"] == "brow_base" else B.need(f"art/{p}")
                    F = {"name": pre + slot, "base": rel(base), "crop": P["faceCrop"], "box": P["boxes"][slot]}
                    for k in ("mask", "blend", "strength", "skipDark", "keepThin"):
                        if k in Fd:
                            F[k] = Fd[k]
                    var = {Fd["rest"]: None}
                    for k in Fd["keys"]:
                        f = B.find(f"faces/{p}/{slot}_{k}") if k != Fd["rest"] else None
                        if f:
                            var[k] = rel(f)
                    F["variants"] = var
                    # 髪の下に隠れる所まで丸ごと描いた差し替え（faces/<ポーズ>/whole/<部品>_<キー>）。art の faces の "whole"
                    # （横の髪で消した所に、その目の線を敷く。例: 先生の 14 度の目じりの先）
                    # 元の絵のままの差し替え（rest。開いた目 o）にもあれば使う（白目を横切る房の線を消す）
                    wh = {}
                    for k in var:
                        f = B.find(f"faces/{p}/whole/{slot}_{k}") if (var[k] or k == Fd["rest"]) else None
                        if f:
                            wh[k] = rel(f)
                    if wh:
                        F["whole"] = wh
                    G = Fd.get("gaze")
                    if G:
                        g = {"whites": {}, "move": (C.get("gaze") or {}).get("move") or G["move"], "iris": {}}
                        for k in G["whites"]:
                            f = B.find(f"faces/{p}/white_{k}")
                            if f:
                                g["whites"][k] = rel(f)
                        for k in G["iris"]:
                            f = B.find(f"faces/{p}/iris_{k}")
                            if f:
                                g["iris"][k] = rel(f)
                        if g["whites"]:
                            F["gaze"] = g
                    faces.append(F)
                    tr = Fd["track"]
                    track = [f"{who}.{t}" for t in tr] if isinstance(tr, list) else f"{who}.{tr}"
                    layer_parts.append({"part": pre + slot, "track": track, "atFrame": "anchor", "fallback": Fd["rest"], "poses": [p]})
                continue
            L = T["parts"]["list"][part]
            if asis:
                e = {"name": pre + part, "cel": cel, "mask": rel(B.need(f"parts/{pdir}/{part}_mask")),
                     "grow": 0, "feather": 0, "fill": False, "from": rel(B.need(f"parts/{pdir}/{part}"))}
                # 消し（clear）は型どおりにかける。顔の部品は元の絵（と、それを描き直させた絵）から切るので、上に重なる髪が入っている。
                # その髪は、上の髪の部品の切り抜きで消す決まり（消しまで外すと、耳の前の髪が揺れたときに、
                # 目の部品に入った元の絵の髪が、目じりの横にかけらとにじみで見えた）
                if L["cut"].get("clear"):
                    e["clear"] = [pre + s for s in L["cut"]["clear"]]
                    if L["cut"].get("clearFill"):
                        cf = {**L["cut"]["clearFill"], **(P.get("clearFill") or {})}
                        cf["under"] = rel(B.need(f"parts/{pdir}/{cf['under']}"))
                        e["clearFill"] = cf
                cutouts.append(e)
                lp = {"part": pre + part, "atFrame": "anchor", "mesh": L["mesh"]}
                if L.get("bone"):
                    lp["bone"] = L["bone"]
                if L.get("hang") is not None:
                    lp["hang"] = {**L["hang"], **(P.get("hang") or {}).get(part, {})}
                lp["poses"] = [p]
                layer_parts.append(lp)
                continue
            e = {"name": pre + part, "cel": cel, "mask": rel(B.need(f"parts/{pdir}/{part}_mask"))}
            e.update({k: v for k, v in L["cut"].items() if k not in ("clear", "clearFill")})
            if L["from"]:
                e["from"] = rel(B.need(f"parts/{pdir}/{part}"))
            elif L.get("patchIf") and B.find(f"parts/{pdir}/{L['patchIf']}"):
                # 元の絵から切る部品でも、元の絵の上に描かれた線（髪の上の眉など）を消させた所だけの絵があれば、切る前に重ねる。
                # 消させた絵そのもの（from）から切ると、緑を抜く前の元の絵の色になり、髪のふちに緑が出た
                e["patch"] = rel(B.find(f"parts/{pdir}/{L['patchIf']}"))
            sh = L.get("shade")
            if sh and C.get("hairShade"):
                # 房のすきまの肌と額に落ちる影を、すき通る影にする（下の眉が見える。art.shade_gaps）
                have = set(B.parts())
                e["shade"] = {"skin": [pre + s for s in sh["skin"] if s in have], "under": [pre + s for s in sh.get("under", []) if s in have],
                              "zone": P["boxes"][sh["zone"]], "pad": sh.get("pad", 30), "near": pre + sh["zone"],
                              "nearGrow": sh.get("nearGrow", 10), "color": C["hairShade"]}
            if L["cut"].get("clear"):
                e["clear"] = [pre + s for s in L["cut"]["clear"]]
                if L["cut"].get("clearFill"):   # 消した所にのぞく、下の部品の基準の目の線を埋める（art.clear_parts）
                    cf = {**L["cut"]["clearFill"], **(P.get("clearFill") or {})}
                    cf["under"] = rel(B.need(f"parts/{pdir}/{cf['under']}"))
                    e["clearFill"] = cf
            cutouts.append(e)
            lp = {"part": pre + part, "atFrame": "anchor", "mesh": L["mesh"]}
            if L.get("bone"):
                lp["bone"] = L["bone"]
            if L.get("hang") is not None:
                lp["hang"] = {**L["hang"], **(P.get("hang") or {}).get(part, {})}
            lp["poses"] = [p]
            layer_parts.append(lp)
    bones = []
    for b in T["rig"]["bones"]:
        e = {k: (v.replace("{who}", who) if isinstance(v, str) else v) for k, v in b.items()}
        e.update((C.get("rig") or {}).get(b["name"], {}))
        bones.append(e)
    allp = B.all_poses()
    layer = {"parts": layer_parts, "rig": {"grid": T["rig"]["grid"], "bones": bones},
             "poses": {n: (f"{who}_up" if n == "front" else f"{who}_{n}") for y, n in allp},
             "yawPoses": {"sheet": T["yawPoses"]["sheet"].replace("{who}", who), "poses": [[y, n] for y, n in allp],
                          "step": T["yawPoses"]["step"]}}
    cast = {"name": C.get("display", who), "voice": C.get("voice"), "face": T["cast"]["face"], "tracks": T["cast"]["tracks"],
            "body": {**(C.get("body") or {}), **T["cast"]["body"]}}
    if C.get("acting"):   # その人の演技のくせ（celkit/mood.py の acting()。つまみ 2 つと、気持ち・体の型の上書き）
        cast["acting"] = C["acting"]
    return {"cels": cels, "poses": poses, "cutouts": cutouts, "faces": faces, "layer": layer, "cast": cast}


def _put(lst: list, items: list, ours) -> list:
    """lst の中の「このキャラの所」（ours が真）を items に置きかえる。最初にあった所に入れる（なければ最後）。"""
    at = next((i for i, x in enumerate(lst) if ours(x)), len(lst))
    rest = [x for x in lst if not ours(x)]
    at = min(at, len(rest))
    return rest[:at] + items + rest[at:]


def pack(box: str, scene: str, replace: bool = False, depth: float = 8, draw_at: float | None = None,
         label: str | None = None) -> dict:
    B = Box(box)
    who = B.who
    S = Path(scene).resolve()
    art = S / "art"
    if not (S / "scene.json").is_file() or not (art / "art.json").is_file():
        raise SystemExit(f"{S} は場面のフォルダではありません（scene.json と art/art.json が要ります）")
    sc, spec = load_json(S / "scene.json"), load_json(art / "art.json")
    noted = [p.name for p in (S / "scene.json", art / "art.json")
             if (s := p.read_text(encoding="utf-8-sig")) != strip_comments(s)]   # 書き直すと // の説明は消える
    # 紙の大きさ: 箱の絵の座標は紙の座標。場面の紙（art.json の frame）と撮る枠（view）が箱と同じでないと、置き場所がずれる
    paper = B.c.get("paper") or template()["frame"]
    if list(spec.get("frame") or []) != list(paper):
        raise SystemExit(f"{S.name} の紙 {spec.get('frame')} が、{who} の箱の紙 {paper} と違います。"
                         f"場面の art.json の frame（と view {B.c.get('view')}）を箱に合わせ、背景も同じ紙の大きさにしてください")
    if B.c.get("view") and list(spec.get("view") or []) != list(B.c["view"]):
        raise SystemExit(f"{S.name} の撮る枠 {spec.get('view')} が、{who} の箱の撮る枠 {B.c['view']} と違います（art.json の view）")
    dest = f"src/chara/{who}"
    used = set()   # 場面が使う絵（箱からの名前）。描かせた元の絵や確かめの絵は写さない

    def rel(f):
        used.add(f)
        return f"{dest}/{f}"

    got = build(B, rel)

    names = {x["name"] for k in ("cels", "poses", "cutouts", "faces") for x in got[k]}
    lid = f"{who}_up"
    there = [x["name"] for k in ("cels", "poses", "cutouts", "faces") for x in spec.get(k, []) if x.get("name") in names]
    if (there or who in (sc.get("cast") or {}) or any(L.get("id") == lid for L in sc.get("layers", []))) and not replace:
        raise SystemExit(f"{S.name} にはもう {who} がいます（{len(there)} 項目）。置きかえるなら --replace")

    # 場面が使う絵だけを写す（同じ中身ならさわらない）
    copied = 0
    for name in sorted(used):
        f = B.dir / name
        o = art / dest / name
        if o.is_file() and o.stat().st_size == f.stat().st_size and o.read_bytes() == f.read_bytes():
            continue
        o.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, o)
        copied += 1

    for k in ("cels", "poses", "cutouts", "faces"):
        spec[k] = _put(spec.get(k, []), got[k], lambda x: x.get("name") in names)
    left = [x["name"] for k in ("cutouts", "faces") for x in spec.get(k, [])
            if x["name"].startswith(f"{who}_") and x["name"] not in names]
    save_json(art / "art.json", spec)

    layers = sc.setdefault("layers", [])
    L = next((x for x in layers if x.get("id") == lid), None)
    if L is None:
        L = {"id": lid, "cel": lid, "depth": depth, "drawAt": draw_at if draw_at is not None else round(depth - 0.16, 2),
             "label": label or f"{B.c.get('display', who)}の寄り"}
        layers.append(L)
    L.update(got["layer"])
    L["charaNote"] = f"python -m celkit chara pack で {B.dir.name} の箱から作った（部品・揺れ・向き）。直すときは箱か型を直して pack し直す"
    cast = sc.setdefault("cast", {})
    old = cast.get(who) or {}
    new = {**got["cast"]}
    for k, v in old.items():  # 場面ごとの値（気持ちの台本・動き・目の台本など）は残す
        if k not in new:
            new[k] = v
    new.setdefault("mood", [[0, "ふつう"]])
    new.setdefault("acts", [])
    new.setdefault("eyes", [[0, "o"]])
    cast[who] = new
    save_json(S / "scene.json", sc)
    print(f"  {who}: 絵を {copied} 枚写した（{S.name}/art/{dest}）。art.json に セル {len(got['cels'])}・ポーズ {len(got['poses'])}・"
          f"切り出し {len(got['cutouts'])}・顔の部品 {len(got['faces'])}、scene.json に層 {lid} の部品 {len(got['layer']['parts'])} と cast.{who}")
    if left:
        print(f"  ⚠ 型にない {who} の項目が残っています（さわっていない）: {', '.join(left)}")
    if noted:
        print(f"  ⚠ {'・'.join(noted)} を書き直したので、中の // の説明は消えました")
    return got


# ---------- 箱のひな形 ----------

def to_paper(seed: dict, dx: int, dy: int) -> None:
    """ひな形の座標（撮る枠の値）を、紙の座標にずらす。大きさ（w・h・半径）はそのまま。"""
    def xy(v):
        return [v[0] + dx, v[1] + dy, *v[2:]]
    seed["faceBox"] = xy(seed["faceBox"])
    for P in seed["poses"].values():
        P["faceCrop"] = xy(P["faceCrop"])
        P["boxes"] = {k: xy(v) for k, v in P["boxes"].items()}
        for h in P["hang"].values():
            if "root" in h:
                h["root"] = xy(h["root"])
            if "y" in h:
                h["y"] += dy
    for b in seed["rig"].values():
        if "pivot" in b:
            b["pivot"] = xy(b["pivot"])
        r = b.get("region") or {}
        if "ramp" in r:
            r["ramp"] = [y + dy for y in r["ramp"]]
        if "ellipse" in r:
            r["ellipse"] = xy(r["ellipse"])


def cmd_new(box: str, who: str, display: str | None) -> None:
    d = Path(box)
    if (d / "chara.json").exists():
        raise SystemExit(f"{d / 'chara.json'} はもうあります（上書きしません）")
    T = template()
    seed = load_json(HERE / "seed.json")
    seed["who"] = who
    seed["display"] = display or who
    # 紙は撮る枠より大きく描く。箱の座標は紙の座標なので、撮る枠の値のひな形に、view の左上（167・94）を足す
    seed["paper"], seed["view"] = T["paper"]["size"], T["paper"]["view"]
    to_paper(seed, *seed["view"][:2])
    for sub in ("art", "parts", "faces", "checks"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    save_json(d / "chara.json", seed)
    save_json(d / "manifest.json", {"note": "絵ごとの出どころ（道具・元のファイル・sha256）と了承の印。了承した絵は上書きしない", "files": {}})
    x, y, w, h = seed["faceBox"]
    print(f"  {d / 'chara.json'} を作った。次は:")
    print("    1. chara.json の words（英語の言葉）・voice・persona を埋める")
    print(f"    2. 正面の絵を {seed['paper'][0]}×{seed['paper'][1]} の紙に描いて art/front.png に置く。顔は、左 {x}・上 {y} から 幅 {w}・高さ {h} に入れる"
          "（ここに合わせると、座標はほぼそのまま使える。ずれたら faceBox・poses・rig を絵に合わせて直す）")
    print(f"    3. python -m celkit chara prompts {d}（部品と表情の頼み方）と chara files {d}（要る絵と、足りない絵）")
    print("  キャラ作成は作りかけです。描いた緑の絵から部品の型（_mask）を作る段は、まだ道具がありません（docs/reference.ja.md「キャラの型とキャラの箱」）")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="celkit chara", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["new", "files", "prompts", "pack", "check"])
    p.add_argument("box", help="キャラの箱（chara.json のあるフォルダ）")
    p.add_argument("--who", help="new: 英字の名前（部品の名前の頭になる。例 akari）")
    p.add_argument("--display", help="new: 表示の名前（例 あかり）")
    p.add_argument("--pose", help="prompts: このポーズだけ（front・turnL2）")
    p.add_argument("--out", help="prompts: 書き出すフォルダ（書かなければ画面に出す）。check: 結果を出すフォルダ（既定は 箱/checks/chara_check）")
    p.add_argument("--into", help="pack: 場面のフォルダ")
    p.add_argument("--replace", action="store_true", help="pack: 場面にもういるキャラを置きかえる")
    p.add_argument("--depth", type=float, default=8, help="pack: 新しく層を作るときの奥行き")
    p.add_argument("--draw-at", type=float, default=None, help="pack: 新しく層を作るときの描く距離")
    p.add_argument("--label", default=None, help="pack: 新しく層を作るときの名札")
    p.add_argument("--set", action="append", default=[], metavar="名前.名前=値",
                   help="check: chara.json の値を、調べる場面の中だけで替える（JSON で書く。null で消す。何回でも）。例 poses.front.hang.sideL.follow=null")
    p.add_argument("--use", action="append", default=[], metavar="箱の中の絵=ファイル",
                   help="check: 箱の絵を、調べる場面の中だけで別の絵にする（何回でも）。例 parts/front_v2/bangs.png=D:/old/bangs.png")
    p.add_argument("--tilt", type=float, default=None, help="check: 首の傾きのいちばん大きい角度（度）。書かなければ気持ちの辞書から計算する")
    p.add_argument("--lag", type=float, default=3.0, help="check: 髪の遅れのいちばん小さい値（度、既定 3）。向きを変えはじめの動きで測った遅れが大きければ、骨ごとにそちらを使う")
    p.add_argument("--steps", type=int, default=3, help="check: 首の傾きの段の数（片側、既定 3）")
    p.add_argument("--no-turn", action="store_true", help="check: 向きを変えはじめ（本物の動き）を調べない")
    p.add_argument("--keep", action="store_true", help="check: 調べるための場面（出す先/_scene）を消さずに残す")
    a = p.parse_args(argv)
    if a.cmd == "new":
        if not a.who:
            p.error("new には --who（英字の名前）が要ります")
        cmd_new(a.box, a.who, a.display)
    elif a.cmd == "files":
        sys.exit(cmd_files(a.box))
    elif a.cmd == "prompts":
        cmd_prompts(a.box, a.pose, a.out)
    elif a.cmd == "pack":
        if not a.into:
            p.error("pack には --into（場面のフォルダ）が要ります")
        pack(a.box, a.into, replace=a.replace, depth=a.depth, draw_at=a.draw_at, label=a.label)
    elif a.cmd == "check":
        from .check import main as check_main
        check_main(a)
