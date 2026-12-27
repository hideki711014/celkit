# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 hii_studio_jp
# この台本は Blender の中で動き、Blender の Python の仕組み（bpy・mathutils）を使うため、GPL-3.0-or-later で配ります
# （全文は LICENSES/GPL-3.0-or-later.txt）。celkit のほかの所は MIT です。
# This script runs inside Blender and uses its Python API, so it is distributed under GPL-3.0-or-later
# (full text: LICENSES/GPL-3.0-or-later.txt). The rest of celkit is MIT.
"""部屋を回り込むカメラの背景（celkit/previz_room.py が書いた job で、previz_bg_blender.py から呼ぶ。直接は呼ばない）。

部屋の絵を何枚かに分けて持ち、部屋の形（previz.set の箱）に「描いた所から映写するように」貼って、カットのカメラで写す。
  部屋の絵     部屋の中の 1 点（at）から、ぐるりと見回した 1 枚（横は角度にそろえ、縦の線はまっすぐ立つ）
  天井・床の絵  真下から見上げた 1 枚・真上から見下ろした 1 枚（遠近なし）
  物の絵       壁から出ている物や、at から見えない面のある物を、その面が見える所から見た絵

room_plan:   カメラの動きを調べ、部屋の絵の広さ・物の絵を描く所を決めて、下絵を写す
             → <部屋>_plan.json、<部屋>_room_layout.png・<部屋>_ceiling_layout.png・<部屋>_<物>_layout.png
             「どの絵にも描けない所」（描いた所から見えない面。手前の物の色が貼られて二重に見える）も数える
room_plates: 絵を貼って、1 コマずつ写す → <カット>/0000.png …（手前に置く物は <カット>_front/）
"""
import json
import math
import os
import shutil

import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

G = None                                    # previz_bg_blender.py の名前の表（sc・CAM・cd・SET・say など）
NX, NY = 97, 55                             # 調べる光線のます
SLANT = 0.05                                # これより斜めの面は、絵が伸びてしまうので「見えない」と数える（cos）
ASPECTS = {"16:9": 16 / 9, "3:2": 3 / 2, "4:3": 4 / 3, "1:1": 1.0, "3:4": 3 / 4, "2:3": 2 / 3, "9:16": 9 / 16}
WIDE = {"21:9": 21 / 9, "4:1": 4.0}         # 頼めない道具があるので、"aspect" に書いたときだけ使う


def item_name(o):
    k = o.get("item")
    if k is None:
        return "sora"                       # 空の丸屋根
    it = G.SET["items"][int(k)]
    return it.get("name", f"{it['type']}{int(k)}")


class Bvh:
    """選んだ物だけの当たり。見えるか・何に当たるかを、写さずに調べる"""

    def __init__(self, objs):
        vs, ps, self.owner = [], [], []
        for o in objs:
            mw, b0 = o.matrix_world, len(vs)
            vs += [mw @ v.co for v in o.data.vertices]
            for p in o.data.polygons:
                ps.append([b0 + i for i in p.vertices])
                self.owner.append((o, p.index))
        self.t = BVHTree.FromPolygons(vs, ps) if ps else None

    def first(self, a, d, dist=1e7):
        """a から d の向きで、最初に当たる所: (点, 法線, 物, 面) か None"""
        if self.t is None:
            return None
        loc, n, k, _ = self.t.ray_cast(a, d, dist)
        return None if loc is None else (loc, n, *self.owner[k])

    def sees(self, a, p, n):
        """a から p（法線 n）が見えるか。見えないなら、じゃましている物を返す: (見えるか, 物か None)"""
        d = p - a
        L = d.length
        if L < 1e-6:
            return False, None
        d /= L
        h = self.first(a, d, L + 1e-3)
        if h is not None and (h[0] - a).length < L - 2e-3 - 1e-4 * L:
            return False, h[2]
        return abs(d.dot(n)) > SLANT, None


class Room:
    def __init__(self, name, R):
        self.name, self.R = name, R
        self.parts = R.get("parts", {})
        pre = [(p, "ceiling") for p in R.get("ceiling", [])] + [(p, "floor") for p in R.get("floor", [])]
        for k, P in self.parts.items():
            pre += [(p, k) for p in P["items"]]
        pre.sort(key=lambda x: -len(x[0]))
        self.objs = [o for o in G.sc.objects if o.type == "MESH" and o.get("role") not in ("layout", "card")]
        self.kind = {}
        for o in self.objs:
            nm = item_name(o)
            self.kind[o.name] = next((k for p, k in pre if nm.startswith(p)), "room")
        self.cuts = [c for c in G.job["cuts"] if c["name"] in R["cuts"]]
        self.card = {k for k, P in self.parts.items() if P.get("card")}
        self.back = {k for k, P in self.parts.items() if P.get("only") == "back"}
        # 別の絵にした綱（rope）。宙にあるので、部屋の絵に影だけを残すと、壁や窓にもう 1 本の綱と提灯があるように見える。影を落とさない
        self.hang = {o.name for o in self.objs if self.kind[o.name] in self.parts and self.kind[o.name] not in self.back
                     and o.get("item") is not None and G.SET["items"][int(o["item"])]["type"] == "rope"}
        self.inroom = [o for o in self.objs if self.kind[o.name] in ("room", "ceiling", "floor") or self.kind[o.name] in self.back]

    def of(self, k):
        return [o for o in self.objs if self.kind[o.name] == k]

    def with_part(self, k):
        return self.inroom + ([] if k in self.back else self.of(k))


def frames_of(cut, step=1):
    fr = G.cut_frames(cut)
    if not G.moving(cut):
        fr = fr[:1]
    return [x for x in fr if x[0] % step == 0 or x is fr[-1]]


def cast(room):
    """カットのカメラから、画面のますごとに光線を出す。[{cut, i, ab, o, k, p, n, cam, z}]"""
    tree = Bvh([o for o in room.objs if room.kind[o.name] not in room.card])
    out, cams = [], []
    for cut in room.cuts:
        n = len(frames_of(cut))
        for i, f, u in frames_of(cut, max(1, n // 15)):
            G.set_cut_cam(cut, i, f, u)
            bpy.context.view_layer.update()
            cam = G.CAM.matrix_world.translation.copy()
            fwd = -G.CAM.matrix_world.to_3x3().col[2]
            cams.append({"cut": cut["name"], "i": i, "pos": cam, "lens": G.cd.lens, "fwd": fwd})
            for ab, a, d in G.screen_points(NX, NY):
                h = tree.first(a, d)
                if h is not None:
                    out.append({"cut": cut["name"], "i": i, "ab": ab, "o": h[2], "k": h[3], "p": h[0], "n": h[1],
                                "cam": cam, "z": (h[0] - cam).dot(fwd), "lens": G.cd.lens})
    return out, cams


def polar(at, p):
    """at から見た p の、横の向き（度。0 が +y、+ は左回り）と、縦（tan）"""
    d = p - at
    r = math.hypot(d.x, d.y)
    return math.degrees(math.atan2(d.y, d.x)) - 90.0, d.z / max(r, 1e-6)


def wrap(lon, l1):
    """l1（左はし）から右へ 1 周のうちに入る角度に"""
    return l1 - ((l1 - lon) % 360.0)


def centroid(objs):
    vs = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = Vector(min(v[k] for v in vs) for k in range(3))
    hi = Vector(max(v[k] for v in vs) for k in range(3))
    return (lo + hi) / 2, lo, hi, vs


def pick_aspect(r, want=None):
    if want:
        return want
    return min(ASPECTS, key=lambda a: abs(math.log(ASPECTS[a] / r)))


def aspect_of(a):
    return {**ASPECTS, **WIDE}[a]


def look(eye, aim):
    return (aim - eye).to_track_quat("-Z", "Y").to_matrix()


def fit_view(eye, pts, want=None, aim=None, room=1.25, long_side=1600):
    """eye から pts が全部入るカメラ（向き・lens・縦横比）"""
    fixed = aim is not None
    aim = aim if fixed else sum(pts, Vector()) / len(pts)
    for _ in range(5):
        Rm = look(eye, aim)
        q = [Rm.transposed() @ (p - eye) for p in pts]
        X = [v.x / max(-v.z, 0.05) for v in q]
        Y = [v.y / max(-v.z, 0.05) for v in q]
        if fixed:
            break
        aim = eye + Rm @ Vector(((min(X) + max(X)) / 2, (min(Y) + max(Y)) / 2, -1.0)) * (aim - eye).length
    hx, hy = max(max(X), -min(X), 1e-3), max(max(Y), -min(Y), 1e-3)
    a = pick_aspect(hx / hy, want)
    r = aspect_of(a)
    half = min(max(hx, hy * r) * room, 2.2)
    w, h = (long_side, round(long_side / r)) if r >= 1 else (round(long_side * r), long_side)
    return {"eye": list(eye), "aim": list(aim), "rot": list(Rm.to_euler()), "lens": 18.0 / half, "aspect": a, "size": [w, h]}


def fixed_view(P, want=None, long_side=1600):
    """絵を描いた所が決まっているとき（"eye"・"aim"・"lens"）"""
    eye, aim = Vector(P["eye"]), Vector(P["aim"])
    a = want or P.get("aspect", "3:2")
    r = aspect_of(a)
    w, h = (long_side, round(long_side / r)) if r >= 1 else (round(long_side * r), long_side)
    return {"eye": list(eye), "aim": list(aim), "rot": list(look(eye, aim).to_euler()), "lens": float(P["lens"]), "aspect": a, "size": [w, h]}


def is_back(o, poly, at):
    """at に背を向けた面か（部屋の絵には描けない面）"""
    mw = o.matrix_world
    n = (mw.to_3x3().inverted().transposed() @ poly.normal).normalized()
    return n.dot(at - mw @ poly.center) <= 0.0


def choose(tree, views, o, poly):
    """物の絵が何枚もあるとき、この面をいちばんよく見ている絵の番号"""
    if len(views) == 1:
        return 0
    mw = o.matrix_world
    n = (mw.to_3x3().inverted().transposed() @ poly.normal).normalized()
    c = mw @ poly.center
    pts = [c] + [c + (mw @ o.data.vertices[i].co - c) * 0.7 for i in list(poly.vertices)[:8]]
    best = None
    for k, v in enumerate(views):
        e = Vector(v["eye"])
        ok = sum(tree.sees(e, p, n)[0] for p in pts) / len(pts)
        sc = (round(ok, 1), n.dot((e - c).normalized()))
        if best is None or sc > best[0]:
            best = (sc, k)
    return best[1]


def on_screen(lens, z):
    """奥行き z の 1 m が、画面の何 px か"""
    return lens / 36.0 * G.W / max(z, 1e-3)


def near_px(rows, least=NX * NY // 100):
    """絵の横幅（px）をかけると、画面の 1 px に絵の何 px か。いちばん細かい絵が要るコマの値（コマごとの真ん中の値の、いちばん小さい物）。
    rows: [(カット, コマ, 値)]。写る所が least ますより少ないコマは数えない"""
    by = {}
    for c, i, v in rows:
        by.setdefault((c, i), []).append(v)
    return min((sorted(v)[len(v) // 2] for v in by.values() if len(v) >= max(1, least)), default=0.0)


def plan(room):
    R = room.R
    hits, cams = cast(room)
    tree = Bvh(room.inroom)
    # ---- 部屋の絵を描く所
    if R.get("at"):
        at = Vector(R["at"])
    else:
        aims = [Vector(c["camera"].get("aim", [0, 0, 1])) for c in room.cuts]
        at = sum(aims, Vector()) / len(aims)
        at.z = sum(c["pos"].z for c in cams) / len(cams)
    notes = []
    far = Bvh([o for o in room.inroom if o.get("role") not in ("dome", "far")])
    for c in cams:                            # カメラが壁の外や、物の向こうに出ていないか
        d = c["pos"] - at
        h = far.first(at, d.normalized(), d.length) if d.length > 1e-3 else None
        if h is not None:
            notes.append({"cut": c["cut"], "i": c["i"], "item": item_name(h[2])})

    def src(h):
        """この点の色を、どの絵から取るか"""
        k = room.kind[h["o"].name]
        if k in room.back and not is_back(h["o"], h["o"].data.polygons[h["k"]], at):
            return "room"
        return k
    for h in hits:
        h["src"] = src(h)

    # ---- 部屋の絵の広さ
    P = {"at": list(at)}
    seen, ratio = [], []
    for h in hits:
        if h["src"] != "room":
            continue
        ok, by = tree.sees(at, h["p"], h["n"])
        h["ok"], h["by"] = ok, by
        h["lon"], h["tan"] = polar(at, h["p"])
        if ok:
            seen.append(h)
    cap = R.get("tan", [-1.9, 2.6])           # これより真下・真上は、横に伸びすぎるので部屋の絵に入れない
    if R.get("range"):
        l0, l1 = R["range"]
    elif seen:
        L = sorted(h["lon"] % 360.0 for h in seen)
        gaps = [((L[(k + 1) % len(L)] - a) % 360.0, a) for k, a in enumerate(L)]
        g, a = max(gaps)
        if g > 10.0:                          # いちばん広い「写らない向き」を、絵のはしにする
            l1 = a + 3.0
            l0 = l1 - (360.0 - g + 6.0)
        else:                                 # 1 周ぜんぶ写る。はしは left（既定は、動きの始まりのカメラの真後ろ）
            d = cams[0]["pos"] - at
            l1 = float(R.get("left", math.degrees(math.atan2(d.y, d.x)) - 90.0))
            l0 = l1 - 360.0
        if l1 > 360.0:
            l0, l1 = l0 - 360.0, l1 - 360.0
    else:
        l0, l1 = -180.0, 180.0
    tn = [min(max(h["tan"], cap[0]), cap[1]) for h in seen] or [-0.5, 0.5]
    h0, h1 = min(tn) - 0.04, max(tn) + 0.04
    span = math.radians(l1 - l0)
    r = span / (h1 - h0)
    a = R.get("aspect") or next((k for k in sorted(ASPECTS, key=lambda k: -ASPECTS[k]) if ASPECTS[k] <= r), "9:16")
    grow = span / aspect_of(a) - (h1 - h0)    # 縦横比に合わせて、上下に広げる（足りないときは狭める）
    h0, h1 = h0 - grow / 2, h1 + grow / 2
    if R.get("tan_exact"):                    # もう描いた絵の、縦の範囲（tan）
        h0, h1 = R["tan_exact"]
    W_ = int(R.get("layout_width", 2560))
    P.update({"lon": [l0, l1], "h": [h0, h1], "aspect": a, "size": [W_, round(W_ * (h1 - h0) / span)]})
    for h in seen:
        d = h["p"] - at
        h["px"] = (1.0 / span / math.hypot(d.x, d.y)) / on_screen(h["lens"], h["z"])
        ratio.append(h["px"])
        h["ok"] = l0 <= wrap(h["lon"], l1) and h0 <= h["tan"] <= h1
        if not h["ok"]:
            h["by"] = None
    ratio.sort()
    P["per_px"] = ratio[len(ratio) // 2] if ratio else 0.0    # 絵の横幅（px）をかけると、画面の 1 px に絵の何 px か
    P["near_px"] = near_px((h["cut"], h["i"], h["px"]) for h in seen)
    out = {"room": P}

    # ---- 天井・床の絵（真下から・真上から、遠近なし）
    for k in ("ceiling", "floor"):
        objs = room.of(k)
        if not objs:
            continue
        c, lo, hi, _ = centroid(objs)
        w, d = hi.x - lo.x, hi.y - lo.y
        a = pick_aspect(w / d, R.get(f"{k}_aspect"))
        r = aspect_of(a)
        w2 = max(w, d * r)
        fix = R.get(f"{k}_rect")              # もう描いた絵の [真ん中 x, 真ん中 y, 横, 縦]
        cx, cy, ww, dd = fix if fix else (c.x, c.y, w2, w2 / r)
        s = 1600
        out[k] = {"center": [cx, cy], "wide": [ww, dd], "z": lo.z - 0.4 if k == "ceiling" else hi.z + 0.4, "aspect": a,
                  "size": [s, round(s * dd / ww)] if ww >= dd else [round(s * ww / dd), s],
                  "near_px": near_px((h["cut"], h["i"], 1.0 / ww / on_screen(h["lens"], h["z"])) for h in hits if h["src"] == k)}

    # ---- 物の絵を描く所
    out["parts"] = {}
    spots = []
    for c in cams:
        if not any((c["pos"] - s).length < 0.02 for s in spots):
            spots.append(c["pos"])
    for k, Q in room.parts.items():
        objs = room.of(k)
        c, lo, hi, vs = centroid(objs)
        V = {"kind": "card" if k in room.card else "round" if Q.get("round") else "fix", "front": bool(Q.get("front"))}
        if V["kind"] == "card":
            el = [math.atan2(s.z - c.z, math.hypot(s.x - c.x, s.y - c.y)) for s in (x["pos"] for x in cams)]
            e = sum(el) / len(el)
            D = 4.0 * max((hi - lo).length / 2, 0.05)
            s = cams[len(cams) // 2]["pos"]
            az = math.atan2(s.y - c.y, s.x - c.x)
            eye = c + Vector((math.cos(e) * math.cos(az), math.cos(e) * math.sin(az), math.sin(e))) * D
            v = fixed_view(Q, Q.get("aspect")) if Q.get("eye") else fit_view(eye, vs, Q.get("aspect"), aim=c)
            v["elev"] = math.degrees(e)
            V["views"], V["center"] = [v], list(c)
            zs = [(x, (c - x["pos"]).dot(x["fwd"]), (c - x["pos"]).length) for x in cams]
            v["near_px"] = near_px(((x["cut"], x["i"], v["lens"] / 36.0 / (Vector(v["eye"]) - c).length / on_screen(x["lens"], z))
                                    for x, z, far_ in zs if z > 0 and z / far_ > math.cos(math.atan(18.0 / x["lens"]) * 1.1)), least=1)
            out["parts"][k] = V
            continue
        tr = Bvh(room.with_part(k))
        pts = [(h["p"], h["n"]) for h in hits if h["src"] == k]
        V["shown"] = len(pts)
        pts = pts[::max(1, len(pts) // 400)]
        if Q.get("eye"):
            V["views"] = [fixed_view(Q)]
        elif Q.get("eyes"):
            V["views"] = [fixed_view(x) for x in Q["eyes"]]
        else:
            if V["kind"] == "round":          # 前の物に隠れず、カットのカメラと高さの角が近い所
                el = [math.atan2(s.z - c.z, math.hypot(s.x - c.x, s.y - c.y)) for s in spots]
                mid = sum(el) / len(el)
                faces = []
                for o in objs:
                    mw = o.matrix_world
                    nm = mw.to_3x3().inverted().transposed()
                    ps = list(o.data.polygons)
                    faces += [(mw @ p.center, (nm @ p.normal).normalized()) for p in ps[::max(1, len(ps) // 60)]]

                def score(e):
                    f = [(p, n) for p, n in faces if n.dot((e - p).normalized()) > 0.1]
                    ok = sum(tr.sees(e, p, n)[0] for p, n in f) / max(1, len(f))
                    ang = abs(math.atan2(e.z - c.z, math.hypot(e.x - c.x, e.y - c.y)) - mid)
                    return min(round(ok, 2), 0.98), -ang
                eyes = [max(spots, key=score)]
            else:                             # 見える面を、いちばん多く描ける所から順に
                cover = []
                for s in spots:
                    got, cs = set(), 0.0
                    for j, (p, n) in enumerate(pts):
                        if tr.sees(s, p, n)[0]:
                            got.add(j)
                            cs += abs(n.dot((s - p).normalized()))
                    cover.append((s, got, cs / max(1, len(got))))
                eyes, done = [], set()
                for _ in range(int(Q.get("views", 1))):
                    s, got, _c = max(cover, key=lambda x: (len(x[1] - done), x[2]))
                    if eyes and not got - done:
                        break
                    eyes.append(s)
                    done |= got
            V["views"] = [fit_view(e, vs, Q.get("aspect")) for e in eyes]
        out["parts"][k] = V
        if V["kind"] == "round":              # 器ごとに、自分の軸のまわりで絵を回す
            v = V["views"][0]
            v["near_px"] = near_px((h["cut"], h["i"], v["lens"] / 36.0 / (Vector(v["eye"]) - c).length / on_screen(h["lens"], h["z"])) for h in hits if h["src"] == k)
            continue
        memo = {}
        for h in hits:
            if h["src"] != k:
                continue
            key = (h["o"].name, h["k"])
            if key not in memo:
                memo[key] = choose(tr, V["views"], h["o"], h["o"].data.polygons[h["k"]])
            v = V["views"][memo[key]]
            h["ok"], h["by"] = tr.sees(Vector(v["eye"]), h["p"], h["n"])
            z = (h["p"] - Vector(v["eye"])).dot(-Euler(v["rot"]).to_matrix().col[2])
            h["view"], h["px"] = memo[key], v["lens"] / 36.0 / max(z, 1e-3) / on_screen(h["lens"], h["z"])
        for j, v in enumerate(V["views"]):
            v["near_px"] = near_px((h["cut"], h["i"], h["px"]) for h in hits if h.get("view") == j and h["src"] == k)

    # ---- どの絵にも描けない所を、わけになっている物ごとに数える
    tot = NX * NY
    cnt, marks, spots_ = {}, {}, {}
    for h in hits:
        if h.get("ok", True):
            continue
        me = item_name(h["o"])
        if h["by"] is None:                   # 斜めすぎる面か、絵の範囲の外
            why = "out" if h["src"] == "room" and h.get("tan") is not None and not (
                l0 <= wrap(h["lon"], l1) and P["h"][0] <= h["tan"] <= P["h"][1]) else "slant"
            key = (me, why, h["src"])
        else:
            q = item_name(h["by"])
            key = (q, "self" if q == me else "behind", h["src"])
        cnt.setdefault(key, {}).setdefault((h["cut"], h["i"]), 0)
        cnt[key][(h["cut"], h["i"])] += 1
        marks.setdefault(h["cut"], {}).setdefault(str(h["i"]), []).append(h["ab"])
        spots_.setdefault((key[0], key[2]), {}).setdefault((h["cut"], h["i"]), set()).add(tuple(h["ab"]))
    lump = {k: any(all((a + p, b + q) in s for p, q in ((1, 0), (0, 1), (1, 1))) for s in v.values() for a, b in s)
            for k, v in spots_.items()}       # 縦横 2 ます以上のかたまりか（細い筋は、動くと目立たない）
    rep = []
    for (nm, why, s), c in cnt.items():
        rep.append({"item": nm, "why": why, "src": s, "lump": lump[(nm, s)], "by": [[cut, i, m / tot] for (cut, i), m in c.items()]})
    out.update({"report": rep, "marks": marks, "grid": [NX, NY], "outside": notes,
                "checked": {c["name"]: [x["i"] for x in cams if x["cut"] == c["name"]] for c in room.cuts}})
    return out


# ---------------------------------------------------------------- 下絵を写す
def use_cycles(samples=16):
    sc = G.sc
    sc.render.engine = "CYCLES"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                pr.compute_device_type = dt
                pr.get_devices()
            except TypeError:
                continue
            if any(d.type == dt for d in pr.devices):
                for d in pr.devices:
                    d.use = d.type == dt
                sc.cycles.device = "GPU"
                break
    except Exception as e:  # noqa: BLE001
        G.say("GPU を使えない（CPU で写す）:", e)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    if hasattr(sc.cycles, "denoising_use_gpu"):
        sc.cycles.denoising_use_gpu = sc.cycles.device == "GPU"
    sc.cycles.max_bounces = 4
    sc.render.use_persistent_data = True      # 何枚も続けて写すので、形と材質を読み直さない


def room_light(room, at):
    """部屋の中の、やわらかい明かり（遠さで暗くしない）"""
    ce = room.of("ceiling")
    top = centroid(ce)[1].z if ce else at.z + 1.6
    p = room.R.get("light", [at.x, at.y, max(at.z + 0.3, top - 0.3)])
    ld = bpy.data.lights.new("room_light", "POINT")
    ld.shadow_soft_size = 0.25
    ld.energy = 1.0
    ld.use_nodes = True
    N, L = ld.node_tree.nodes, ld.node_tree.links
    em = next(n for n in N if n.type == "EMISSION")
    fo = N.new("ShaderNodeLightFalloff")
    fo.inputs["Strength"].default_value = float(room.R.get("light_strength", 17.0))
    L.new(fo.outputs["Constant"], em.inputs["Strength"])
    o = bpy.data.objects.new("room_light", ld)
    o.location = p
    G.sc.collection.objects.link(o)
    return o


def show(room, seen, shade=()):
    """seen の物だけが写り、shade の物は影だけを落とす。ほかは消す"""
    a, b = {o.name for o in seen}, {o.name for o in shade}
    for o in room.objs:
        o.hide_render = o.name not in a and o.name not in b
        o.visible_camera = o.name in a
    for o in G.sc.objects:                    # 目地などの下絵の線は、その物と一緒に
        if o.get("role") == "layout":
            o.hide_render = not any(q.get("item") == o.get("item") for q in seen)
        elif o.get("role") == "card":
            o.hide_render = True


def shoot(path):
    G.sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def shoot_soft(room, path, seen, solid):
    """影だけを残す物があるときは、影なしの写し（_b）も作る（celkit/previz_room.py が、真っ暗な所をやわらげて 1 枚にする）"""
    show(room, seen, solid)
    shoot(path + ".png")
    a = {o.name for o in seen}
    if any(o.name not in a for o in solid):
        show(room, seen)
        shoot(path + "_b.png")


def persp(v):
    G.sc.camera = G.CAM
    G.cd.type = "PERSP"
    G.cd.shift_x = G.cd.shift_y = 0.0
    G.CAM.rotation_mode = "XYZ"
    G.CAM.location, G.CAM.rotation_euler = Vector(v["eye"]), v["rot"]
    G.cd.lens, G.cd.sensor_width = v["lens"], 36.0
    G.sc.render.resolution_x, G.sc.render.resolution_y = v["size"]


def layouts(room, plan_):
    """画像 AI に渡す下絵。物の絵に描く物は、部屋の絵には影だけを残す（宙の綱は、影も残さない）"""
    sc, OUT, nm = G.sc, G.OUT, room.name
    at = Vector(plan_["room"]["at"])
    lo = room_light(room, at)
    solid = [o for o in room.objs if room.kind[o.name] not in room.card and o.name not in room.hang and o.get("role") != "dome"]
    base = [o for o in room.inroom if o.get("role") != "dome"]
    P = plan_["room"]
    l0, l1 = P["lon"]
    if l1 - l0 <= 360.001:
        cam = bpy.data.cameras.new("room_pano")
        cam.type = "PANO"
        cam.panorama_type = "CENTRAL_CYLINDRICAL"
        co = bpy.data.objects.new("room_pano", cam)
        sc.collection.objects.link(co)
        sc.camera = co
        mid = (l0 + l1) / 2
        y = math.radians(mid)
        co.location = at
        co.rotation_euler = Vector((-math.sin(y), math.cos(y), 0.0)).to_track_quat("-Z", "Y").to_euler()
        cam.central_cylindrical_range_u_min = math.radians(l0 - mid)
        cam.central_cylindrical_range_u_max = math.radians(l1 - mid)
        cam.central_cylindrical_range_v_min, cam.central_cylindrical_range_v_max = P["h"]
        cam.central_cylindrical_radius = 1.0
        sc.render.resolution_x, sc.render.resolution_y = P["size"]
        shoot_soft(room, os.path.join(OUT, f"{nm}_room_layout"), base, solid)
    for k in ("ceiling", "floor"):
        F = plan_.get(k)
        if not F:
            continue
        sc.camera = G.CAM
        G.cd.type = "ORTHO"
        G.cd.shift_x = G.cd.shift_y = 0.0
        G.cd.ortho_scale = max(F["wide"])     # 長い方のはばに合わせる（sensor_fit AUTO）
        G.cd.sensor_fit = "AUTO"
        G.CAM.rotation_mode = "XYZ"
        G.CAM.location = (*F["center"], F["z"])
        G.CAM.rotation_euler = (math.pi, 0, 0) if k == "ceiling" else (0, 0, 0)
        sc.render.resolution_x, sc.render.resolution_y = F["size"]
        shoot_soft(room, os.path.join(OUT, f"{nm}_{k}_layout"), room.of(k), solid)
    G.cd.sensor_fit = "HORIZONTAL"
    for k, V in plan_["parts"].items():
        for j, v in enumerate(V["views"]):
            stem = f"{nm}_{k}" + (f"_{j + 1}" if len(V["views"]) > 1 else "")
            persp(v)
            if V["kind"] == "card":           # 透明の地に、その物だけ
                show(room, room.of(k))
                sc.render.film_transparent = True
                sc.render.image_settings.color_mode = "RGBA"
                shoot(os.path.join(OUT, f"{stem}_layout.png"))
                sc.render.film_transparent = False
                sc.render.image_settings.color_mode = "RGB"
            else:
                shoot_soft(room, os.path.join(OUT, f"{stem}_layout"), base + room.of(k), solid)
    lo.hide_render = True
    G.say(f"{nm}: 下絵を {1 + ('ceiling' in plan_) + ('floor' in plan_) + sum(len(V['views']) for V in plan_['parts'].values())} 枚写した")


# ---------------------------------------------------------------- 絵を貼って、1 コマずつ写す
def picture_mat(name, path, uv, alpha=False, turn=None):
    """絵の色のまま光る材質。uv(op, x, y, z) が、その点が絵のどこか（0〜1、下から）を返す。
    turn（軸の真ん中）: 絵を、その縦の軸のまわりに回して貼る（丸い物）。(材質, 角度のノード) を返す"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)

    def op(kind, a, b=None, c=None):
        return G._op(N, L, kind, a, b, c)
    val = None
    if alpha:
        pos = N.new("ShaderNodeTexCoord").outputs["Object"]
    else:
        pos = N.new("ShaderNodeNewGeometry").outputs["Position"]
    if turn is not None:
        rot = N.new("ShaderNodeVectorRotate")
        rot.rotation_type = "Z_AXIS"
        rot.inputs["Center"].default_value = turn
        val = N.new("ShaderNodeValue")
        L.new(pos, rot.inputs["Vector"])
        L.new(val.outputs[0], rot.inputs["Angle"])
        pos = rot.outputs["Vector"]
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(pos, sep.inputs[0])
    u, v = uv(op, *sep.outputs)
    cmb = N.new("ShaderNodeCombineXYZ")
    L.new(u, cmb.inputs[0])
    L.new(v, cmb.inputs[1])
    tex = N.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.extension, tex.interpolation = ("CLIP" if alpha else "EXTEND"), "Cubic"
    L.new(cmb.outputs[0], tex.inputs["Vector"])
    em = N.new("ShaderNodeEmission")
    L.new(tex.outputs["Color"], em.inputs["Color"])
    out = N.new("ShaderNodeOutputMaterial")
    if alpha:
        tex.image.alpha_mode = "STRAIGHT"
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        tr, mix = N.new("ShaderNodeBsdfTransparent"), N.new("ShaderNodeMixShader")
        L.new(tex.outputs["Alpha"], mix.inputs[0])
        L.new(tr.outputs[0], mix.inputs[1])
        L.new(em.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], out.inputs["Surface"])
    else:
        L.new(em.outputs[0], out.inputs["Surface"])
    return m, val


def uv_room(P):
    (l0, l1), (h0, h1), (ax, ay, az) = P["lon"], P["h"], P["at"]

    def uv(op, x, y, z):
        dx, dy = op("SUBTRACT", x, ax), op("SUBTRACT", y, ay)
        lon = op("SUBTRACT", op("MULTIPLY", op("ARCTAN2", dy, dx), 180 / math.pi), 90.0)
        off = op("FLOORED_MODULO", op("SUBTRACT", l1, lon), 360.0)              # 左はしからの角度（1 周のうち）
        r = op("SQRT", op("ADD", op("MULTIPLY", dx, dx), op("MULTIPLY", dy, dy)))
        t = op("DIVIDE", op("SUBTRACT", z, az), r)
        return op("DIVIDE", off, l1 - l0), op("DIVIDE", op("SUBTRACT", t, h0), h1 - h0)
    return uv


def uv_flat(F, up):
    """up: 天井（真下から見上げた絵。右が +x、上が -y）。そうでなければ床（右が +x、上が +y）"""
    (cx, cy), (w, d) = F["center"], F["wide"]

    def uv(op, x, y, z):
        u = op("ADD", op("DIVIDE", op("SUBTRACT", x, cx), w), 0.5)
        dy = op("SUBTRACT", cy, y) if up else op("SUBTRACT", y, cy)
        return u, op("ADD", op("DIVIDE", dy, d), 0.5)
    return uv


def uv_view(v):
    from mathutils import Euler
    Mi = (Matrix.Translation(Vector(v["eye"])) @ Euler(v["rot"]).to_matrix().to_4x4()).inverted()
    f, r = v["lens"] / 36.0, v["size"][0] / v["size"][1]

    def uv(op, x, y, z):
        def row(k):
            return op("ADD", op("ADD", op("MULTIPLY", x, Mi[k][0]), op("MULTIPLY", y, Mi[k][1])),
                      op("ADD", op("MULTIPLY", z, Mi[k][2]), Mi[k][3]))
        d = op("MULTIPLY", row(2), -1.0)
        return (op("ADD", op("MULTIPLY", op("DIVIDE", row(0), d), f), 0.5),
                op("ADD", op("MULTIPLY", op("DIVIDE", row(1), d), f * r), 0.5))
    return uv


def dress(room, plan_, pics):
    """部屋の物に、絵を貼る。(回す物, 板) を返す"""
    at = Vector(plan_["room"]["at"])
    m_room, _ = picture_mat(f"{room.name}_room", pics["room"], uv_room(plan_["room"]))
    flat = {k: picture_mat(f"{room.name}_{k}", pics[k], uv_flat(plan_[k], k == "ceiling"))[0]
            for k in ("ceiling", "floor") if k in plan_}
    turns, cards = [], []
    for o in room.objs:
        k = room.kind[o.name]
        if k in flat or k == "room":
            o.data.materials.clear()
            o.data.materials.append(flat.get(k, m_room))
            o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
    for k, V in plan_["parts"].items():
        objs, views = room.of(k), V["views"]
        names = [k] if len(views) == 1 else [f"{k}_{j + 1}" for j in range(len(views))]
        if V["kind"] == "card":
            v = views[0]
            D = (Vector(V["center"]) - Vector(v["eye"])).length
            w = D * 36.0 / v["lens"]
            h = w * v["size"][1] / v["size"][0]
            me = bpy.data.meshes.new(f"{room.name}_{k}_card")
            me.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [], [(0, 1, 2, 3)])
            c = bpy.data.objects.new(me.name, me)
            c["role"] = "room_card"
            c.location = V["center"]
            G.sc.collection.objects.link(c)
            me.materials.append(picture_mat(me.name, pics[names[0]], lambda op, x, y, z, w=w, h=h: (
                op("ADD", op("DIVIDE", x, w), 0.5), op("ADD", op("DIVIDE", y, h), 0.5)), alpha=True)[0])
            cards.append((c, k))
            for o in objs:
                o.hide_render = True
            continue
        if V["kind"] == "round":
            e = Vector(views[0]["eye"])
            by = {}
            for o in objs:
                by.setdefault(int(o["item"]), []).append(o)
            for j, os_ in by.items():
                c = centroid(os_)[0]
                m, val = picture_mat(f"{room.name}_{k}_{j}", pics[names[0]], uv_view(views[0]), turn=c)
                turns.append((val, c, math.atan2(e.y - c.y, e.x - c.x)))
                for o in os_:
                    o.data.materials.clear()
                    o.data.materials.append(m)
                    o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
            continue
        ms = [picture_mat(f"{room.name}_{n}", pics[n], uv_view(v))[0] for n, v in zip(names, views)]
        tr = Bvh(room.with_part(k)) if len(views) > 1 else None
        for o in objs:
            o.data.materials.clear()
            for m in ms + [m_room]:
                o.data.materials.append(m)
            ks = [len(ms) if k in room.back and not is_back(o, p, at) else choose(tr, views, o, p) for p in o.data.polygons]
            o.data.polygons.foreach_set("material_index", ks)   # 1 面ずつ書くと、途中の更新で消えることがあるので、まとめて
            o.data.update()
    return turns, cards


def clear_dir(d):
    os.makedirs(d, exist_ok=True)
    for p in os.listdir(d):
        if p.endswith(".png"):
            os.remove(os.path.join(d, p))


def plates(room, plan_, pics, only):
    sc, OUT = G.sc, G.OUT
    turns, cards = dress(room, plan_, pics)
    front = [o for k, V in plan_["parts"].items() if V["front"] and V["kind"] != "card" for o in room.of(k)]
    front += [c for c, k in cards if plan_["parts"][k]["front"]]
    sc.render.engine = G.ENGINE
    w = bpy.data.worlds.new("room_black")
    w.color = (0, 0, 0)
    sc.world = w
    ee = sc.eevee
    for k, v in (("taa_render_samples", 24), ("use_shadows", False), ("use_raytracing", False)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    sc.render.filter_size = 1.0
    sc.camera, G.cd.type, G.cd.sensor_fit = G.CAM, "PERSP", "HORIZONTAL"
    sc.render.resolution_x, sc.render.resolution_y = int(G.W), int(G.H)
    for cut in room.cuts:
        if only and cut["name"] not in only:
            continue
        d, fd = os.path.join(OUT, cut["name"]), os.path.join(OUT, f"{cut['name']}_front")
        clear_dir(d)
        if front:
            clear_dir(fd)
        fr = frames_of(cut)
        last = None
        for i, f, u in fr:
            G.set_cut_cam(cut, i, f, u)
            bpy.context.view_layer.update()
            now = (tuple(round(v, 6) for r in G.CAM.matrix_world for v in r), G.cd.lens, G.cd.shift_x, G.cd.shift_y)
            if last is not None and now == last[0]:   # カメラが止まっているコマは、前のコマと同じ
                for x in [d] + ([fd] if front else []):
                    shutil.copyfile(os.path.join(x, f"{last[1]:04d}.png"), os.path.join(x, f"{i:04d}.png"))
                continue
            last = (now, i)
            cam = G.CAM.matrix_world.translation
            for val, c, a in turns:           # 描いた所から見た向きと、今のカメラから見た向きの差だけ、絵を回す
                val.outputs[0].default_value = a - math.atan2(cam.y - c.y, cam.x - c.x)
            for c, _ in cards:                # 板は、いつもカメラの方へ向ける
                c.rotation_euler = look(cam, c.location).to_euler()
            shoot(os.path.join(d, f"{i:04d}.png"))
            if front:
                was = {o.name: o.hide_render for o in sc.objects if o.type == "MESH"}
                keep = {o.name for o in front}
                for o in sc.objects:
                    if o.type == "MESH" and o.name not in keep:
                        o.hide_render = True
                sc.render.film_transparent = True
                sc.render.image_settings.color_mode = "RGBA"
                shoot(os.path.join(fd, f"{i:04d}.png"))
                sc.render.film_transparent = False
                sc.render.image_settings.color_mode = "RGB"
                for o in sc.objects:
                    if o.name in was:
                        o.hide_render = was[o.name]
        G.say(f"{cut['name']}: 背景 {len(fr)} コマ写した" + (f"（人の手前に置く物は {cut['name']}_front）" if front else ""))
    for c, _ in cards:
        bpy.data.objects.remove(c, do_unlink=True)


def run(ns):
    global G
    G = ns
    G.ENGINE = G.sc.render.engine
    G.roles("plates")
    for name, R in G.job["rooms"].items():
        room = Room(name, R)
        if G.job["mode"] == "room_plan":
            p = plan(room)
            json.dump(p, open(os.path.join(G.OUT, f"{name}_plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            G.roles("layout")
            G.sky_world()
            G.sun_light()
            use_cycles()
            layouts(room, p)
            G.sc.render.engine = G.ENGINE
            for o in room.objs:
                o.hide_render, o.visible_camera = False, True
            G.roles("plates")
        else:
            p = json.load(open(os.path.join(G.OUT, f"{name}_plan.json"), encoding="utf-8"))
            plates(room, p, G.job["pictures"][name], G.job.get("only"))
            for o in room.objs:
                o.hide_render = False
