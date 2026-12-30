# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 hii_studio_jp
# この台本は Blender の中で動き、Blender の Python の仕組み（bpy・mathutils）を使うため、GPL-3.0-or-later で配ります
# （全文は LICENSES/GPL-3.0-or-later.txt）。celkit のほかの所は MIT です。
# This script runs inside Blender and uses its Python API, so it is distributed under GPL-3.0-or-later
# (full text: LICENSES/GPL-3.0-or-later.txt). The rest of celkit is MIT.
"""背景のセット（屋上など）を Blender に組んで、カットごとに写す（celkit/previz_bg.py から呼ぶ。直接は呼ばない）。

    blender -b --factory-startup --python previz_bg_blender.py -- <job.json>

job.json（celkit/previz_bg.py が書く）:
    {"mode": "layout" か "plates", "out": フォルダ, "fps": 24, "size": [w, h], "only": [カット] か null,
     "cuts": [...（previz の cuts と同じ）], "set": {...（art.json の previz.set）}, "motion": motion.json の場所,
     "layout_size": [w, h], "paints": {カット: {"image": 描いた絵, "cam": <カット>_paint.json の中身}}（plates のとき）}

layout: カットごとに、背景の絵を描かせるカメラ（paint カメラ）を決め、セットを色の箱で写す
        → <カット>_layout.png（描かせる下絵）、<カット>_paint.json（paint カメラ）、layout.json（隠れていた所の割合など）、
          fences.json（カメラが動くと、柵の向こうの景色が柵に対して何 px ずれるか）
        paint カメラは、カットの中のどのコマに写る所も入るように選ぶ（カメラの動きの、はじめ・まん中・終わりから、
        いちばん広げなくてよいもの）。
apart: 手前の層（fg）を別に描くカットの下絵（その物を抜いた背景と、その物だけ）
plates: 描いた絵を paint カメラの位置から、セットに映写機のように映して、カットのカメラで 1 コマずつ写す
        → <カット>/0000.png …（カメラが動かないカットは 0000.png の 1 枚だけ）

セットの書き方（m。床が z = 0、人物は原点で、正面が -y。色は "#rrggbb"）:
    {"sun": {"azimuth": 150, "elevation": 10},      日の向き（度。azimuth は +x から左回り）と高さ（度）
     "sky": {"horizon": "#f4b37a", "zenith": "#5c6fc2"},
     "items": [
       {"type": "box", "x": [x0, x1], "y": [y0, y1], "z": [z0, z1], "color": "#..."},
       {"type": "floor", "x": [...], "y": [...], "z": 0, "tile": 2.0, "color": "#...", "line": "#..."},   床と目地
       {"type": "wall", "from": [x, y], "to": [x, y], "height": 0.5, "thick": 0.3, "color": "#..."},
       {"type": "fence", "from": [x, y], "to": [x, y], "base": 0.5, "top": 2.4, "post": 2.5, "rails": [2.38, 0.58],
        "color": "#...", "mesh": 0.1},                                         金網（mesh は網の目の大きさ。網の影は "mesh_shadow": true で落とす）
       {"type": "cylinder", "at": [x, y], "z": [z0, z1], "radius": 0.85, "color": "#..."},
       {"type": "skyline", "radius": 600, "z0": -15, "kind": "town" か "hills", "height": [lo, hi], "seed": 1,
        "width": [0.25, 1.4], "color": "#...", "color2": "#..."},   遠くの町・山の輪（width は家 1 軒の幅、度）
       {"type": "ground", "z": -15, "radius": 3000, "color": "#..."},
       {"type": "card", "at": [x, y], "z": [z0, z1], "width": 3.0}]}   板: 層に分けたカットだけで、paint カメラの方を向いて立つ。
                                                                        描いた物が形からはみ出す所（給水塔の管・脚の筋交い）を、その物の奥行きで受ける
    previz_blender.py（人物のプリビズ）と同じ形も組める:
       {"type": "cylinder", "from": [x, y, z], "to": [x, y, z], "radius": r}     横にした円柱（太鼓の胴）
       {"type": "wall", ..., "z": [z0, z1]}                                     下が床から浮いた壁（手すりの幕）
       {"type": "person", "at": [x, y], "z": z0, "height": 1.6}                 人（胴の円柱と頭の球）
       {"type": "rope", "from": [x, y, z], "to": [x, y, z], "sag": 0.5, "beads": {"every": 1.6, "radius": 0.13, "length": 0.32}}
                                                                        たるんだ綱と、つるした提灯
"cel": true の形は背景に入れない（セルで描く物。プリビズには写る）。
pano: job の "pans": {カット: {...}} で、パン用の大判（曲がったパース）を写す（celkit/previz_bg.py の先頭に書き方）
      → <カット>_layout.png（大判の下絵）、<カット>_book_layout.png（手前の人の層）、<カット>_pano.json
job の "margins": {カット: 0.08} は、paint カメラを その割合だけ広げる（画面動・ブレで、枠の外が見えても切れないように）。
job の "nest": {カット: [{"u": 0.0, "until": 0.5}]} は、寄りの所だけを細かく描く絵（入れ子）の paint カメラを足す:
    カメラの動きの u の所から、カットの はじめ〜until（u）に写る所を入れる（paint カメラの枠の max_over 倍（1.6）より外は、外側の絵から取る）。
    → <カット>_n<番号>_layout.png など
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import previz_cam  # noqa: E402

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
OUT = job["out"]
os.makedirs(OUT, exist_ok=True)
FPS = int(job.get("fps", 24))
W, H = job["size"]
SET = job["set"]
DOME_R = float(SET.get("dome", 3200))


def say(*a):
    print("PREVIZ", *a, flush=True)


def lin(hexc, a=1.0):
    h = hexc.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c) + (a,)


# ---------------------------------------------------------------- セットを組む
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
MATS = {}


def mat(hexc):
    if hexc in MATS:
        return MATS[hexc]
    m = bpy.data.materials.new("c" + hexc.lstrip("#"))
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = lin(hexc)
    b.inputs["Roughness"].default_value = 1.0
    for k in ("Specular IOR Level", "Specular"):
        if k in b.inputs:
            b.inputs[k].default_value = 0.0
    MATS[hexc] = m
    return m


CUR = [None]


def mesh_obj(name, verts, faces, hexc, role="set", loc=(0, 0, 0), rot_z=0.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    sc.collection.objects.link(o)
    if isinstance(hexc, (list, tuple)):
        for h in hexc:
            me.materials.append(mat(h))
    else:
        me.materials.append(mat(hexc))
    o["role"] = role
    if CUR[0] is not None:
        o["item"] = CUR[0]   # 場所の形の何番目か（follow で層に分けるとき使う）
    return o


def box(name, x, y, z, hexc, role="set"):
    (x0, x1), (y0, y1), (z0, z1) = x, y, z
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return mesh_obj(name, v, f, hexc, role)


def seg_box(name, a, b, z, thick, hexc, role="set"):
    """a から b への線にそった、厚さ thick の箱（壁・手すり）"""
    a, b = Vector((a[0], a[1], 0)), Vector((b[0], b[1], 0))
    L = (b - a).length
    v = [(0, -thick / 2, z[0]), (L, -thick / 2, z[0]), (L, thick / 2, z[0]), (0, thick / 2, z[0])]
    v += [(x, y, z[1]) for x, y, _ in v]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return mesh_obj(name, v, f, hexc, role, loc=a, rot_z=math.atan2(b.y - a.y, b.x - a.x))


def tube(name, a, b, r, hexc, s=16, role="set"):
    """a から b への、ふたのある円柱"""
    a, b = Vector(a), Vector(b)
    ax = b - a
    L = ax.length
    if L < 1e-6:
        return None
    ax.normalize()
    u = ax.cross(Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))).normalized()
    v = ax.cross(u)
    ring = [u * math.cos(2 * math.pi * i / s) * r + v * math.sin(2 * math.pi * i / s) * r for i in range(s)]
    verts = [tuple(a + q) for q in ring] + [tuple(b + q) for q in ring]
    f = [(i, (i + 1) % s, s + (i + 1) % s, s + i) for i in range(s)] + [tuple(range(s - 1, -1, -1)), tuple(range(s, 2 * s))]
    return mesh_obj(name, verts, f, hexc, role)


def ball(name, c, r, hexc, role="set", seg=12, rings=8):
    c = Vector(c)
    verts = [tuple(c + Vector((0, 0, r)))]
    for j in range(1, rings):
        t = math.pi * j / rings
        verts += [tuple(c + Vector((r * math.sin(t) * math.cos(2 * math.pi * i / seg), r * math.sin(t) * math.sin(2 * math.pi * i / seg),
                                    r * math.cos(t)))) for i in range(seg)]
    verts.append(tuple(c - Vector((0, 0, r))))
    n = len(verts) - 1
    f = [(0, 1 + (i + 1) % seg, 1 + i) for i in range(seg)]
    for j in range(rings - 2):
        o = 1 + j * seg
        f += [(o + i, o + (i + 1) % seg, o + seg + (i + 1) % seg, o + seg + i) for i in range(seg)]
    o = 1 + (rings - 2) * seg
    f += [(o + i, o + (i + 1) % seg, n) for i in range(seg)]
    return mesh_obj(name, verts, f, hexc, role)


def mesh_mat(hexc, cell):
    """金網: 板の上に、ひし形の網の目を描く（すき間は透ける）。物の座標（板にそって x、上が z）で網を決める"""
    m = bpy.data.materials.new("mesh" + hexc.lstrip("#"))
    m.use_nodes = True
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new("ShaderNodeOutputMaterial")
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])

    def op(kind, a, b=None, val=None):
        n = N.new("ShaderNodeMath")
        n.operation = kind
        for i, s in enumerate((a, b)):
            if s is None:
                continue
            if isinstance(s, (int, float)):
                n.inputs[i].default_value = s
            else:
                L.new(s, n.inputs[i])
        return n.outputs[0]
    wires = []
    for sign in (1, -1):
        s = op("ADD", sep.outputs["X"], op("MULTIPLY", sep.outputs["Z"], float(sign)))
        f = op("FRACT", op("DIVIDE", s, cell))
        d = op("ABSOLUTE", op("SUBTRACT", f, 0.5))
        wires.append(op("GREATER_THAN", d, 0.40))
    wire = op("MAXIMUM", wires[0], wires[1])
    tr = N.new("ShaderNodeBsdfTransparent")
    df = N.new("ShaderNodeBsdfPrincipled")
    df.inputs["Base Color"].default_value = lin(hexc)
    df.inputs["Roughness"].default_value = 1.0
    mix = N.new("ShaderNodeMixShader")
    L.new(wire, mix.inputs[0])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(df.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    return m


def build(items=None, base=0):
    for k, it in enumerate(SET.get("items", []) if items is None else items):
        CUR[0] = base + k
        t = it["type"]
        nm = it.get("name", f"{t}{base + k}")
        if it.get("cel"):   # セルで描く物（動く人など）は背景に入れない
            continue
        if t == "box":
            box(nm, it["x"], it["y"], it["z"], it.get("color", "#cccccc"))
        elif t == "floor":
            z = float(it.get("z", 0.0))
            (x0, x1), (y0, y1) = it["x"], it["y"]
            box(nm, (x0, x1), (y0, y1), (z - 0.2, z), it.get("color", "#bbb5ad"))
            g = float(it.get("tile", 0))
            if g > 0:   # 目地（下絵だけ。描いた絵に目地は入っているので、映すときは隠す）
                w = 0.035
                for i in range(math.ceil(x0 / g), math.floor(x1 / g) + 1):
                    box(f"{nm}_jx{i}", (i * g - w / 2, i * g + w / 2), (y0, y1), (z, z + 0.004), it.get("line", "#8f8a84"), "layout")
                for i in range(math.ceil(y0 / g), math.floor(y1 / g) + 1):
                    box(f"{nm}_jy{i}", (x0, x1), (i * g - w / 2, i * g + w / 2), (z, z + 0.004), it.get("line", "#8f8a84"), "layout")
        elif t == "wall":
            zz = it.get("z") or (0.0, float(it.get("height", 0.5)))
            seg_box(nm, it["from"], it["to"], (float(zz[0]), float(zz[1])), float(it.get("thick", 0.3)), it.get("color", "#d6cfc4"))
        elif t == "cylinder" and "from" in it:
            tube(nm, it["from"], it["to"], float(it.get("radius", 0.2)), it.get("color", "#cccccc"), 48)
        elif t == "person":
            (px, py), z0, h = it["at"], float(it.get("z", 0.0)), float(it.get("height", 1.6))
            col = it.get("color", "#6a6a7a")
            tube(nm, (px, py, z0), (px, py, z0 + h * 0.86), h * 0.11, col, 12)
            ball(f"{nm}_head", (px, py, z0 + h * 0.925), h * 0.075, col)
        elif t == "rope":
            A, B = Vector(it["from"]), Vector(it["to"])
            sag = float(it.get("sag", 0.0))
            col = it.get("color", "#5a4a3a")
            pts = [A.lerp(B, i / 12) - Vector((0, 0, sag * 4 * (i / 12) * (1 - i / 12))) for i in range(13)]
            for j, (p0, p1) in enumerate(zip(pts, pts[1:])):
                tube(f"{nm}_s{j}", p0, p1, float(it.get("radius", 0.015)), col, 6)
            bd = it.get("beads")
            if bd:
                L = (B - A).length
                m = max(1, int(L / float(bd.get("every", 1.5))))
                for i in range(1, m + 1):
                    u = i / (m + 0.5)
                    p = A.lerp(B, u) - Vector((0, 0, sag * 4 * u * (1 - u)))
                    ln = float(bd.get("length", 0.3))
                    tube(f"{nm}_b{i}", p - Vector((0, 0, 0.02)), p - Vector((0, 0, 0.02 + ln)), float(bd.get("radius", 0.12)),
                         bd.get("color", "#e8e0cc"), 16)
        elif t == "fence":
            a, b = Vector((*it["from"], 0)), Vector((*it["to"], 0))
            L = (b - a).length
            d = (b - a) / L
            base, top = float(it.get("base", 0.5)), float(it.get("top", 2.4))
            col = it.get("color", "#4f7d5e")
            n = max(1, round(L / float(it.get("post", 2.5))))
            for i in range(n + 1):
                p = a + d * (L * i / n)
                box(f"{nm}_p{i}", (p.x - 0.035, p.x + 0.035), (p.y - 0.035, p.y + 0.035), (base, top + 0.03), col)
            for j, rz in enumerate(it.get("rails", [top - 0.02, base + 0.08])):
                seg_box(f"{nm}_r{j}", it["from"], it["to"], (rz - 0.022, rz + 0.022), 0.045, col)
            if float(it.get("mesh", 0.1)) > 0:   # "mesh": 0 なら網なし（柱と横木だけの手すり）
                o = mesh_obj(f"{nm}_mesh", [(0, 0, base), (L, 0, base), (L, 0, top), (0, 0, top)], [(0, 1, 2, 3)], col,
                             "mesh", loc=a, rot_z=math.atan2(d.y, d.x))
                o.data.materials.clear()
                o.data.materials.append(mesh_mat(col, float(it.get("mesh", 0.1))))
                if hasattr(o, "visible_shadow"):
                    o.visible_shadow = bool(it.get("mesh_shadow", False))   # 網の影は床を細かい模様で埋めるので、ふつうは落とさない
        elif t == "cylinder":
            (cx, cy), (z0, z1), r = it["at"], it["z"], float(it["radius"])
            s = 64
            v = [(cx + r * math.cos(2 * math.pi * i / s), cy + r * math.sin(2 * math.pi * i / s), z) for z in (z0, z1) for i in range(s)]
            f = [(i, (i + 1) % s, s + (i + 1) % s, s + i) for i in range(s)] + [tuple(range(s - 1, -1, -1)), tuple(range(s, 2 * s))]
            mesh_obj(nm, v, f, it.get("color", "#cccccc"))
        elif t == "skyline":
            skyline(nm, it)
        elif t == "card":   # 層に分けたカットだけで使う板（描いた物が形からはみ出す所を、その物の奥行きで受ける）
            (cx, cy), (z0, z1), w = it["at"], it["z"], float(it.get("width", 2.0))
            o = mesh_obj(nm, [(-w / 2, 0, z0), (w / 2, 0, z0), (w / 2, 0, z1), (-w / 2, 0, z1)], [(0, 1, 2, 3)], "#ff00ff",
                         "card", loc=(cx, cy, 0))
        elif t == "ground":
            r, z, s = float(it.get("radius", 3000)), float(it.get("z", -15)), 96
            v = [(0, 0, z)] + [(r * math.cos(2 * math.pi * i / s), r * math.sin(2 * math.pi * i / s), z) for i in range(s)]
            mesh_obj(nm, v, [(0, 1 + i, 1 + (i + 1) % s) for i in range(s)], it.get("color", "#7b8a6c"), "far")
    CUR[0] = None
    if items is not None:
        return
    # 空の丸屋根（映すときだけ。下絵は空の色で写す）
    s, rings = 96, 24
    v = [(DOME_R * math.cos(2 * math.pi * i / s) * math.cos(math.radians(-20 + 110 * j / rings)),
          DOME_R * math.sin(2 * math.pi * i / s) * math.cos(math.radians(-20 + 110 * j / rings)),
          DOME_R * math.sin(math.radians(-20 + 110 * j / rings))) for j in range(rings + 1) for i in range(s)]
    f = [(j * s + i, j * s + (i + 1) % s, (j + 1) * s + (i + 1) % s, (j + 1) * s + i) for j in range(rings) for i in range(s)]
    mesh_obj("dome", v, f, "#8899cc", "dome")


def skyline(nm, it):
    """遠くの町（四角い屋根の並び）や山（なだらかな線）を、輪の形の板で置く"""
    rnd = random.Random(int(it.get("seed", 1)))
    R, z0 = float(it["radius"]), float(it.get("z0", -15))
    lo, hi = it.get("height", [5, 20])
    verts, faces, mats = [], [], []
    if it.get("kind", "town") == "hills":
        s = 720
        ph = [rnd.uniform(0, 2 * math.pi) for _ in range(4)]
        def h(a):
            u = (math.sin(3 * a + ph[0]) * 0.45 + math.sin(7 * a + ph[1]) * 0.3 + math.sin(13 * a + ph[2]) * 0.15
                 + math.sin(29 * a + ph[3]) * 0.1)
            return lo + (hi - lo) * (u * 0.5 + 0.5)
        for i in range(s):
            a = 2 * math.pi * i / s
            verts += [(R * math.cos(a), R * math.sin(a), z0), (R * math.cos(a), R * math.sin(a), h(a))]
        faces = [(2 * i, 2 * ((i + 1) % s), 2 * ((i + 1) % s) + 1, 2 * i + 1) for i in range(s)]
        mats = [0] * s
        cols = [it.get("color", "#6f8fa0")]
    else:
        a = 0.0
        while a < 2 * math.pi - 1e-6:
            w = math.radians(rnd.uniform(*it.get("width", [0.25, 1.4])))
            w = min(w, 2 * math.pi - a)
            tree = rnd.random() < 0.25
            tall = rnd.random() < 0.08
            hh = rnd.uniform(lo, hi) * (1.6 if tall else 1.0)
            r = R * (1.0 - 0.02 * rnd.random())
            b = len(verts)
            verts += [(r * math.cos(a), r * math.sin(a), z0), (r * math.cos(a + w), r * math.sin(a + w), z0),
                      (r * math.cos(a + w), r * math.sin(a + w), hh), (r * math.cos(a), r * math.sin(a), hh)]
            faces.append((b, b + 1, b + 2, b + 3))
            mats.append(1 if tree else 0)
            a += w
        cols = [it.get("color", "#c9c1b6"), it.get("color2", "#5f7f5a")]
    o = mesh_obj(nm, verts, faces, cols, "far")
    for p, m in zip(o.data.polygons, mats):
        p.material_index = m


build()

# ---------------------------------------------------------------- 写す用意
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.dither_intensity = 0.0
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.resolution_percentage = 100
cd = bpy.data.cameras.new("cam")
cd.sensor_fit = "HORIZONTAL"
cd.clip_start, cd.clip_end = 0.05, DOME_R * 2.5
CAM = bpy.data.objects.new("cam", cd)
sc.collection.objects.link(CAM)
sc.camera = CAM

SUN = SET.get("sun", {"azimuth": 150, "elevation": 10})
az, el = math.radians(SUN.get("azimuth", 150)), math.radians(SUN.get("elevation", 10))
SUNDIR = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))

MOT = json.load(open(job["motion"], encoding="utf-8")) if job.get("motion") and os.path.exists(job["motion"]) else None
F0 = MOT["f0"] if MOT else 1
F1 = MOT["f1"] if MOT else 1
LOOP = bool(job.get("motion_loop"))


def mf(f):
    """カットの時刻のコマ f を、動きのコマに（previz_blender.py の mf と同じ）"""
    if LOOP and F1 > F0:
        return F0 + (f - F0) % (F1 - F0)
    return max(F0, min(f, F1))
HIPS = [Vector(r["Hips"]) for r in MOT["joints"]] if MOT else []


def hips_avg(f, win):
    if not HIPS:
        return Vector()
    i0, i1 = max(0, f - F0 - win), min(len(HIPS), f - F0 + win + 1)
    v = sum(HIPS[i0:i1], Vector()) / max(1, i1 - i0)
    return Vector((v.x, v.y, 0))


def cut_frames(cut):
    fa = F0 + round(cut["from"] * FPS)
    fb = max(fa + 1, F0 + round(cut["to"] * FPS))
    return [(i, mf(f), previz_cam.move_u(cut, i, FPS)) for i, f in enumerate(range(fa, fb))]


def set_cut_cam(cut, i, f, u):
    cd.sensor_width = 36.0
    previz_cam.place(CAM, cd, cut["camera"], cut.get("to_camera"), u,
                     hips_avg(f, FPS // 2) if cut["camera"].get("follow") else None)


def moving(cut):
    c0, c1 = cut["camera"], cut.get("to_camera")
    return (bool(c1) and any(c1.get(k, c0.get(k)) != c0.get(k) for k in c1) or bool(cut["camera"].get("follow"))
            or bool(c0.get("tb")))   # tb（撮影台の T.B.）は位置は止まっているが、枠が変わる


def roles(mode, cards=False):
    """layout: 下絵（目地・網あり、空の丸屋根なし）。plates・測る: 映す形（目地なし、網は板、丸屋根あり）。
    cards: 板（層に分けたカットで手前の層を受ける）も出す"""
    for o in sc.objects:
        r = o.get("role")
        if r is None:
            continue
        hide = (r == "layout" and mode != "layout") or (r == "dome" and mode == "layout") or (r == "card" and not cards)
        o.hide_render = o.hide_viewport = hide
    bpy.context.view_layer.update()


def ray(origin, d, dist=1e7):
    dg = bpy.context.evaluated_depsgraph_get()
    hit, loc, *_ = sc.ray_cast(dg, origin, d, distance=dist)
    return loc if hit else None


def screen_points(nx, ny):
    """カメラ（CAM）の枠の中の点に向かう、世界の向き（nx × ny のます、ふちを含む）"""
    mw = CAM.matrix_world
    o = mw.translation
    f = cd.lens / cd.sensor_width
    out = []
    for j in range(ny):
        for i in range(nx):
            sx, sy = i / (nx - 1) - 0.5 + cd.shift_x, (j / (ny - 1) - 0.5) * H / W + cd.shift_y
            d = (mw.to_3x3() @ Vector((sx / f, sy / f, -1.0))).normalized()
            out.append(((i, j), o, d))
    return out


def ndc(pc, p):
    """paint カメラ pc（dict: loc, rot, lens）での点 p の位置（枠の横幅が 1、まん中が 0）。後ろなら None"""
    from mathutils import Euler, Matrix
    m = (Matrix.Translation(Vector(pc["loc"])) @ Euler(pc["rot"]).to_matrix().to_4x4()).inverted()
    q = m @ p
    if q.z > -1e-3:
        return None
    f = pc["lens"] / 36.0
    return (q.x / -q.z) * f, (q.y / -q.z) * f


def fence_names():
    """場所の形の、向こうが透ける柵（fence）: {何番目か: 名前}"""
    return {k: it.get("name", f"fence{k}") for k, it in enumerate(SET.get("items", [])) if it["type"] == "fence" and not it.get("cel")}


def fence_objs(names):
    """names の柵を作っている物（柱・横木・網）"""
    ks = {k for k, nm in fence_names().items() if nm in names}
    return [o for o in sc.objects if o.get("item") in ks and o.get("role") != "fg"]


def seen(objs, on):
    for o in objs:
        o.hide_render = o.hide_viewport = not on
    bpy.context.view_layer.update()


def fence_slide(cut):
    """カメラの位置が動くカットで、柵のすき間から見える奥の景色が、柵に対して画面で何 px ずれて動くか（いちばん大きい所）: {柵の名前: px}。
    1 枚の絵に柵と奥の景色を一緒に描くと、このずれの分だけ、どちらかが合わなくなる。roles("plates") のあとで呼ぶ（網は板、空は丸屋根）"""
    fs = fence_names()
    if not fs or not (cut.get("to_camera") or cut["camera"].get("follow")):
        return {}
    fr = cut_frames(cut)
    ks = sorted({0, len(fr) // 2, len(fr) - 1})
    cams = [pose_dict(cut, fr[k][2], fr[k][1]) for k in ks]
    objs, rays, out = fence_objs(set(fs.values())), [], {}
    for a, k in enumerate(ks):
        i, f, u = fr[k]
        set_cut_cam(cut, i, f, u)
        bpy.context.view_layer.update()
        for _, o, d in screen_points(33, 19):
            hit, p, _, _, ob, _ = sc.ray_cast(bpy.context.evaluated_depsgraph_get(), o, d, distance=1e7)
            if hit and ob.get("item") in fs:
                rays.append((a, o, d, p.copy(), fs[ob["item"]]))
    seen(objs, False)
    for a, o, d, p, nm in rays:
        q = ray(o, d)
        q = q if q is not None else o + d * DOME_R * 0.99
        for b, pc in enumerate(cams):
            s, t = ndc(pc, p), ndc(pc, q)
            if b != a and s and t and abs(s[0]) <= 0.5 and abs(s[1]) <= 0.5 * H / W:
                out[nm] = max(out.get(nm, 0.0), math.hypot(s[0] - t[0], s[1] - t[1]) * W)
    seen(objs, True)
    return {nm: round(v, 1) for nm, v in out.items()}


def pose_dict(cut, u, f):
    pos, rot, lens = previz_cam.pose(cut["camera"], cut.get("to_camera"), u,
                                    hips_avg(f, FPS // 2) if cut["camera"].get("follow") else None)
    return {"loc": list(pos), "rot": list(rot), "lens": lens}


# ---------------------------------------------------------------- layout: paint カメラを決めて、下絵を写す
def plan_paint(cut, at=None, until=None, max_over=1.6, since=None, pin=None, apart=()):
    """カットのコマに写る所（光線の当たる点）を集め、paint カメラの候補（はじめ・まん中・終わり）ごとに、
    全部入れるのに要る広げ方を測って、いちばん小さいものを選ぶ。隠れていた所（paint カメラから見えない点）の割合も測る。
    at（入れ子）: paint カメラをカメラの動きの at の所に決め、カットのはじめ〜until（u）のコマに写る所のうち、
    paint カメラの前にある所だけを入れる（後ろに回る所は、外側の絵から取る）
    since（入れ子の "from"）: はじめからではなく、カメラの動きの since〜until のコマに写る所を入れる（途中の高さの絵）
    pin: {"u", "over"}。もう描いた絵の paint カメラ。計算し直さずに、この所と広げ方を使う
    （カットのカメラをあとで変えても、絵は描いたときのカメラから映す）。コマに写る所が絵の外に出るときは知らせる
    apart: 別の絵に描く柵の名前（fg）。背景の絵には、柵のすき間から見える奥まで入れ、隠れていた所も、柵がないものとして測る"""
    fr = cut_frames(cut)
    if since is not None:
        fr = [x for x in fr if x[2] >= since - 1e-6] or fr[-1:]
    if until is not None:
        fr = [x for x in fr if x[2] <= until + 1e-6] or fr[:1]
    pick = sorted(set([0, len(fr) - 1] + list(range(0, len(fr), 6))))

    def look():
        pts = []   # (コマ, 点)
        for k in pick:
            i, f, u = fr[k]
            set_cut_cam(cut, i, f, u)
            bpy.context.view_layer.update()
            for _, o, d in screen_points(33, 19):
                p = ray(o, d)
                pts.append((k, p if p is not None else o + d * DOME_R * 0.99))
            if not moving(cut):
                break
        return pts
    pts, near, objs = look(), [], fence_objs(set(apart))
    if objs:
        near = pts
        seen(objs, False)
        pts = look()
    best = None
    for uu in ([float(pin["u"])] if pin else [at] if at is not None else [0.0, 0.5, 1.0] if moving(cut) else [0.0]):
        pc = pose_dict(cut, uu, fr[min(len(fr) - 1, round(uu * (len(fr) - 1)))][1])
        need = 0.0
        for _, p in pts + near:
            q = ndc(pc, p)
            if q is None:
                if at is not None:
                    continue
                need = 1e9
                break
            nq = max(abs(q[0]) / 0.5, abs(q[1]) / (0.5 * H / W))
            if at is not None and nq > max_over:   # 入れ子: 遠く外れる所（paint カメラのすぐ横を通る物）は外側の絵から取る
                continue
            need = max(need, nq)
        if best is None or need < best[0]:
            best = (need, uu, pc)
    need, uu, pc = best
    m = max(1.0, need) * 1.03 * (1.0 + float(job.get("margins", {}).get(cut["name"], 0.0)))
    if pin:
        if need > float(pin["over"]):
            say(f"注意: {cut['name']} の固定した paint カメラ（{float(pin['over']):.3f} 倍）では、コマに写る所が絵の外に出る（{need:.3f} 倍が要る）")
        m = float(pin["over"])
    pc.update({"u": uu, "over": round(m, 4), "sensor": 36.0 * m, "size": [W, H]})
    # 隠れていた所: コマのカメラに写る点が、paint カメラからは手前の物に隠れている
    C = Vector(pc["loc"])
    hid = {}
    for k, p in pts:
        v = p - C
        L = v.length
        q = ray(C + v.normalized() * 0.05, v.normalized(), L)
        if q is not None and (q - C).length < L - max(0.05, 0.003 * L):
            hid[k] = hid.get(k, 0) + 1
    per = len(pts) // max(1, len(set(k for k, _ in pts)))
    pc["hidden_max"] = round(max(hid.values()) / per, 4) if hid else 0.0
    if objs:
        seen(objs, True)
    return pc


def sky_world():
    """下絵の空: 地平線から上へ、色を変える（日の方は明るく）"""
    sky = SET.get("sky", {})
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    for n in list(N):
        N.remove(n)
    tc = N.new("ShaderNodeTexCoord")
    nrm = N.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    L.new(tc.outputs["Generated"], nrm.inputs[0])
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(nrm.outputs[0], sep.inputs[0])
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -0.02, 0.7
    L.new(sep.outputs["Z"], mr.inputs["Value"])
    ramp = N.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, lin(sky.get("horizon", "#f6b98a"))
    e[1].position, e[1].color = 1.0, lin(sky.get("zenith", "#6276c4"))
    mid = e.new(0.25)
    mid.color = lin(sky.get("middle", "#c9a6c4"))
    L.new(mr.outputs[0], ramp.inputs[0])
    dot = N.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = SUNDIR
    L.new(nrm.outputs[0], dot.inputs[0])
    pw = N.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.use_clamp = True
    L.new(dot.outputs["Value"], pw.inputs[0])
    pw.inputs[1].default_value = 6.0
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "SCREEN"
    L.new(pw.outputs[0], mix.inputs["Factor"])
    L.new(ramp.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = lin(sky.get("sun", "#ffd9a0"))
    bg = N.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    L.new(mix.outputs["Result"], bg.inputs["Color"])
    out = N.new("ShaderNodeOutputWorld")
    L.new(bg.outputs[0], out.inputs[0])


def layout_look():
    """下絵の写し方（空・日・影・大きさ）"""
    roles("layout")
    sky_world()
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = float(SUN.get("strength", 3.5))
    ld.color = lin(SUN.get("color", "#ffd2a8"))[:3]
    ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("sun", ld)
    lo.rotation_euler = (-SUNDIR).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(lo)
    ee = sc.eevee
    for k, v in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", False)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    lw, lh = job.get("layout_size", [2720, 1530])
    sc.render.resolution_x, sc.render.resolution_y = int(lw), int(lh)


def paint_from(p):
    """paint カメラ p の所にカメラを置く"""
    CAM.location = Vector(p["loc"])
    CAM.rotation_euler = p["rot"]
    cd.lens, cd.sensor_width = p["lens"], p["sensor"]


def apart():
    """手前の層（fg）に分けて描くカットの下絵。job の "apart": {カット: {"cam": paint カメラ, "items": [名前], "keep": [名前]}}
    → <カット>_bg_layout.png（その物を抜いた背景。その物が床に落とす影は残す）と <カット>_fg_alpha.png（その物だけ。まわりは透明）"""
    layout_look()
    for name, A in job["apart"].items():
        paint_from(A["cam"])
        cd.shift_x = cd.shift_y = 0.0
        shown = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
        named = lambda o: SET["items"][int(o["item"])].get("name") if o.get("item") is not None else None
        mine = [o for o in shown if named(o) in A["items"]]
        for off, tail, clear in (([o for o in mine if named(o) not in A.get("keep", [])], "bg_layout", False),
                                 ([o for o in shown if o not in mine], "fg_alpha", True)):
            for o in off:
                o.visible_camera = False
            sc.render.film_transparent = clear
            sc.render.image_settings.color_mode = "RGBA" if clear else "RGB"
            sc.render.filepath = os.path.join(OUT, f"{name}_{tail}.png")
            bpy.ops.render.render(write_still=True)
            for o in off:
                o.visible_camera = True
        sc.render.film_transparent = False
        sc.render.image_settings.color_mode = "RGB"
        say(f"{name}: 分けて描く下絵 → {name}_bg_layout.png（{'・'.join(A['items'])} のない背景）")


def layout():
    roles("plates")
    json.dump({c["name"]: fence_slide(c) for c in job["cuts"]}, open(os.path.join(OUT, "fences.json"), "w", encoding="utf-8"), ensure_ascii=False)
    plans = {}
    for cut in job["cuts"]:
        if job.get("only") and cut["name"] not in job["only"]:
            continue
        plans[cut["name"]] = plan_paint(cut, pin=job.get("paint", {}).get(cut["name"]), apart=job.get("fences_apart", {}).get(cut["name"], ()))
        p = plans[cut["name"]]
        say(f"{cut['name']}: paint カメラ = カメラの動きの {p['u']:.1f} の所、{p['over']:.2f} 倍に広げる。"
            f"隠れていた所 最大 {p['hidden_max'] * 100:.1f}%")
        for k, ns in enumerate(job.get("nest", {}).get(cut["name"], [])):
            q = plan_paint(cut, at=float(ns.get("u", 0.0)), until=float(ns.get("until", 1.0)), max_over=float(ns.get("max_over", 1.6)),
                           since=float(ns["from"]) if "from" in ns else None)
            q.update({"nest_of": cut["name"], "until": float(ns.get("until", 1.0)), "from": float(ns.get("from", 0.0))})
            plans[f"{cut['name']}_n{k}"] = q
            say(f"{cut['name']}_n{k}（入れ子）: paint カメラ = カメラの動きの {q['u']:.2f} の所、{q['from']:.2f}〜{q['until']:.2f} を "
                f"{q['over']:.2f} 倍に広げて入れる。隠れていた所 最大 {q['hidden_max'] * 100:.1f}%")
    layout_look()
    for name, p in plans.items():
        paint_from(p)
        sc.render.filepath = os.path.join(OUT, f"{name}_layout.png")
        bpy.ops.render.render(write_still=True)
        # 枠: はじめと終わりのコマに写る所（paint の絵の中の位置。0〜1、左上から）
        cut = next(c for c in job["cuts"] if c["name"] == p.get("nest_of", name))
        fr = cut_frames(cut)
        if p.get("nest_of"):
            fr = [x for x in fr if p.get("from", 0.0) - 1e-6 <= x[2] <= p["until"] + 1e-6] or fr[:1]
        boxes = []
        for k in ([0, len(fr) - 1] if moving(cut) else [0]):
            i, f, u = fr[k]
            set_cut_cam(cut, i, f, u)
            bpy.context.view_layer.update()
            line = []
            for (a, b), o, d in screen_points(17, 10):
                if a in (0, 16) or b in (0, 9):
                    hit = ray(o, d)
                    q = ndc(p, hit if hit is not None else o + d * DOME_R * 0.99)
                    if q:
                        line.append(((a, b), 0.5 + q[0] / p["over"], 0.5 - q[1] / (p["over"] * H / W)))
            boxes.append({"frame": k, "pts": line})
        p["frames"] = boxes
        json.dump(p, open(os.path.join(OUT, f"{name}_paint.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        say(f"{name}: 下絵 → {name}_layout.png")


# ---------------------------------------------------------------- plates: 描いた絵を映して、コマごとに写す
def _op(N, L, kind, a, b=None, c=None):
    n = N.new("ShaderNodeMath")
    n.operation = kind
    for i, s in enumerate((a, b, c)):
        if s is None:
            continue
        if isinstance(s, (int, float)):
            n.inputs[i].default_value = s
        else:
            L.new(s, n.inputs[i])
    return n.outputs[0]


def _proj_nodes(N, L, pc, emp_name="paintcam"):
    """paint カメラ pc から見た、絵の中の位置（u, v: 0〜1）と、paint カメラからの奥行き nz（m、前が +）のノード"""
    emp = bpy.data.objects.get(emp_name) or bpy.data.objects.new(emp_name, None)
    if emp.name not in sc.collection.objects:
        sc.collection.objects.link(emp)
    emp.location = Vector(pc["loc"])
    emp.rotation_euler = pc["rot"]
    tc = N.new("ShaderNodeTexCoord")
    tc.object = emp
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    nz = _op(N, L, "MULTIPLY", sep.outputs["Z"], -1.0)
    f = pc["lens"] / pc["sensor"]
    u = _op(N, L, "MULTIPLY_ADD", _op(N, L, "DIVIDE", sep.outputs["X"], nz), f, 0.5)
    v = _op(N, L, "MULTIPLY_ADD", _op(N, L, "DIVIDE", sep.outputs["Y"], nz), f * W / H, 0.5)
    cmb = N.new("ShaderNodeCombineXYZ")
    L.new(u, cmb.inputs[0])
    L.new(v, cmb.inputs[1])
    return cmb.outputs[0], u, v, nz


def proj_mat(img_path, pc, alpha=False, name="proj"):
    """paint カメラから絵を映す材質（光は当てず、絵の色のまま）。alpha: 絵の透明な所は透ける（手前の層）"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    if alpha and hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)
    uv, _, _, _ = _proj_nodes(N, L, pc)
    cmb = uv.node
    tex = N.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(img_path, check_existing=True)
    if alpha:
        tex.image.alpha_mode = "STRAIGHT"
    tex.extension = "CLIP" if alpha else "EXTEND"
    tex.interpolation = "Cubic"
    L.new(cmb.outputs[0], tex.inputs["Vector"])
    em = N.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    L.new(tex.outputs["Color"], em.inputs["Color"])
    out = N.new("ShaderNodeOutputMaterial")
    if alpha:
        tr = N.new("ShaderNodeBsdfTransparent")
        mix = N.new("ShaderNodeMixShader")
        L.new(tex.outputs["Alpha"], mix.inputs[0])
        L.new(tr.outputs[0], mix.inputs[1])
        L.new(em.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], out.inputs["Surface"])
    else:
        L.new(em.outputs[0], out.inputs["Surface"])
    return m


def depth_map(pc, path, only=None):
    """paint カメラ pc から見た、いちばん手前の物までの奥行き（m）を EXR に写す（入れ子の絵の、隠れた所を見分ける）。
    only（物のリスト）があれば、その物だけを写す（手前の層の受ける形どうしで、隠れた所を見分ける）"""
    m = bpy.data.materials.get("depth_of_" + os.path.basename(path)) or bpy.data.materials.new("depth_of_" + os.path.basename(path))
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)
    _, _, _, nz = _proj_nodes(N, L, pc, "depthcam")
    cmb = N.new("ShaderNodeCombineXYZ")
    for i in range(3):
        L.new(nz, cmb.inputs[i])
    em = N.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    L.new(cmb.outputs[0], em.inputs["Color"])
    out = N.new("ShaderNodeOutputMaterial")
    L.new(em.outputs[0], out.inputs["Surface"])
    keep = {o.name: list(o.data.materials) for o in sc.objects if o.type == "MESH"}
    vis = {o.name: o.hide_render for o in sc.objects if o.type == "MESH"}
    if only is not None:
        on = {o.name for o in only}
        for o in sc.objects:
            if o.type == "MESH":
                o.hide_render = o.name not in on
    for o in sc.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(m)
    ee = sc.eevee
    old = (sc.render.resolution_x, sc.render.resolution_y, sc.render.filter_size, getattr(ee, "taa_render_samples", 16),
           sc.render.image_settings.file_format, sc.render.image_settings.color_depth, sc.render.image_settings.color_mode,
           cd.lens, cd.sensor_width, CAM.location.copy(), CAM.rotation_euler.copy(), cd.shift_x, cd.shift_y)
    lw = 2720
    sc.render.resolution_x, sc.render.resolution_y = lw, round(lw * H / W)
    sc.render.filter_size = 0.01
    if hasattr(ee, "taa_render_samples"):
        ee.taa_render_samples = 1
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "32"
    CAM.location = Vector(pc["loc"])
    CAM.rotation_euler = pc["rot"]
    cd.lens, cd.sensor_width = pc["lens"], pc["sensor"]
    cd.shift_x = cd.shift_y = 0.0   # paint カメラにずれはない（tb のカットの途中でも）
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    (sc.render.resolution_x, sc.render.resolution_y, sc.render.filter_size, samples,
     sc.render.image_settings.file_format, sc.render.image_settings.color_depth, sc.render.image_settings.color_mode,
     cd.lens, cd.sensor_width, CAM.location, CAM.rotation_euler, cd.shift_x, cd.shift_y) = old
    if hasattr(ee, "taa_render_samples"):
        ee.taa_render_samples = samples
    for o in sc.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            for x in keep[o.name]:
                o.data.materials.append(x)
            o.hide_render = vis[o.name]
    say(f"奥行き → {os.path.basename(path)}")


def nest_mat(P, depths):
    """外側の絵（P["image"]、P["cam"] から映す）に、入れ子の絵（P["nests"]）をはめ込む材質。
    入れ子は、その paint カメラから見える所（奥行きで隠れていない・前にある・枠の内）だけに使い、
    枠のふちはぼかす。カメラが入れ子の until に近づくと、時間でも外側の絵へ移す（重みは nest_weight で毎コマ決める）。
    "under": true の入れ子（途中の高さの絵）は、ほかの入れ子より先に（下に）重ねる: ほかの入れ子から見えない所・
    ほかの入れ子が時間で外へ移ったあとを、外側の絵より先に埋める。
    返り値: (材質, [入れ子ごとの時間の重みのノード]（P["nests"] の順）)"""
    m = bpy.data.materials.new("nested")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)
    uv, _, _, _ = _proj_nodes(N, L, P["cam"], "paintcam")
    t0 = N.new("ShaderNodeTexImage")
    t0.image = bpy.data.images.load(P["image"], check_existing=True)
    t0.extension, t0.interpolation = "EXTEND", "Cubic"
    L.new(uv, t0.inputs["Vector"])
    col = t0.outputs["Color"]
    nests = P["nests"]
    weights = [None] * len(nests)
    order = [(k, k) for k, ns in enumerate(nests) if ns.get("under")] + [(k, k) for k, ns in enumerate(nests) if not ns.get("under")]
    for k, slot in order:
        ns = nests[k]
        uvk, u, v, nz = _proj_nodes(N, L, ns["cam"], f"paintcam_n{k}_{slot}")
        tk = N.new("ShaderNodeTexImage")
        tk.image = bpy.data.images.load(ns["image"], check_existing=True)
        tk.extension, tk.interpolation = "CLIP", "Cubic"
        L.new(uvk, tk.inputs["Vector"])
        dk = N.new("ShaderNodeTexImage")
        dk.image = bpy.data.images.load(depths[k], check_existing=True)
        dk.image.colorspace_settings.name = "Non-Color"
        dk.extension, dk.interpolation = "EXTEND", "Closest"
        L.new(uvk, dk.inputs["Vector"])
        dsep = N.new("ShaderNodeSeparateColor")
        L.new(dk.outputs["Color"], dsep.inputs[0])
        bias = float(ns.get("depth_bias", 0.02))
        vis = _op(N, L, "LESS_THAN", nz, _op(N, L, "MULTIPLY_ADD", dsep.outputs[0], 1.0 + bias, 0.05))
        front = _op(N, L, "GREATER_THAN", nz, 0.05)
        fe = float(ns.get("feather", 0.03))
        edge = _op(N, L, "MINIMUM", _op(N, L, "MINIMUM", u, _op(N, L, "SUBTRACT", 1.0, u)),
                   _op(N, L, "MINIMUM", v, _op(N, L, "SUBTRACT", 1.0, v)))
        edge = _op(N, L, "MULTIPLY", edge, 1.0 / fe)
        edge.node.use_clamp = True
        tw = N.new("ShaderNodeValue")
        tw.outputs[0].default_value = 1.0
        w = _op(N, L, "MULTIPLY", _op(N, L, "MULTIPLY", vis, front), _op(N, L, "MULTIPLY", edge, tw.outputs[0]))
        mix = N.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        L.new(w, mix.inputs["Factor"])
        L.new(col, mix.inputs[6])
        L.new(tk.outputs["Color"], mix.inputs[7])
        col = mix.outputs[2]
        weights[slot] = tw
    em = N.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    L.new(col, em.inputs["Color"])
    out = N.new("ShaderNodeOutputMaterial")
    L.new(em.outputs[0], out.inputs["Surface"])
    return m, weights


def _grow_of(grow, nm):
    if isinstance(grow, dict):
        return float(grow.get(nm, grow.get("*", 0.04)))
    return float(grow)


FENCE_ROOM = 0.15   # 描いた柵を受ける板を、柵のまわりに広げる幅（m）。何も描いていない所は透明なので、広くても写らない


def fg_proxies(names, grow, extra=(), only=None):
    """手前の層（太鼓など）を受ける形: 場所の形の names の物と、手前の層だけの形 extra（場所の形と同じ書き方の物のリスト）を、
    grow（m。数か {名前: m, "*": m}）だけ太らせて組み直す（role "fg"）。only があれば、場所の形はその名前の物だけ（extra は全部）。
    描いた物が形より少し大きくても、はみ出た所が奥に映らず、この形に乗る（形の外の所は透明）。
    物ごとに o["fgid"]（names の何番目か、1 から）を付け、面の向きを外へそろえる"""
    import bmesh
    out = []
    order = list(names)
    pick = order if only is None else list(only)
    for it in [x for x in SET.get("items", []) if x.get("name") in pick] + list(extra):
        nm = it.get("name")
        if nm not in order:
            continue
        g = _grow_of(grow, nm)
        t = it["type"]
        pn = f"fg_{nm}"
        made = []
        if t == "box":
            made.append(box(pn, [it["x"][0] - g, it["x"][1] + g], [it["y"][0] - g, it["y"][1] + g], [it["z"][0] - g, it["z"][1] + g], "#ff00ff", "fg"))
        elif t == "wall":
            zz = it.get("z") or (0.0, float(it.get("height", 0.5)))
            a, b = Vector((*it["from"], 0)), Vector((*it["to"], 0))
            d = (b - a).normalized() * g
            made.append(seg_box(pn, a - d, b + d, (float(zz[0]) - g, float(zz[1]) + g), float(it.get("thick", 0.3)) + 2 * g, "#ff00ff", "fg"))
        elif t == "cylinder" and "from" in it:
            A, B = Vector(it["from"]), Vector(it["to"])
            d = (B - A).normalized() * g
            made.append(tube(pn, A - d, B + d, float(it.get("radius", 0.2)) + g, "#ff00ff", 48, "fg"))
        elif t == "cylinder":
            (cx, cy), (z0, z1) = it["at"], it["z"]
            made.append(tube(pn, (cx, cy, z0 - g), (cx, cy, z1 + g), float(it["radius"]) + g, "#ff00ff", 48, "fg"))
        elif t == "person":
            (px, py), z0, h = it["at"], float(it.get("z", 0.0)), float(it.get("height", 1.6))
            made.append(tube(pn, (px, py, z0 - g), (px, py, z0 + h * 0.86 + g), h * 0.11 + g, "#ff00ff", 12, "fg"))
            made.append(ball(pn + "_head", (px, py, z0 + h * 0.925), h * 0.075 + g, "#ff00ff", "fg"))
        elif t == "rope":
            A, B = Vector(it["from"]), Vector(it["to"])
            sag = float(it.get("sag", 0.0))
            pts = [A.lerp(B, i / 12) - Vector((0, 0, sag * 4 * (i / 12) * (1 - i / 12))) for i in range(13)]
            for j, (p0, p1) in enumerate(zip(pts, pts[1:])):
                d = (p1 - p0).normalized() * g * 0.5
                made.append(tube(f"{pn}_s{j}", p0 - d, p1 + d, float(it.get("radius", 0.015)) + g, "#ff00ff", 8, "fg"))
            bd = it.get("beads")
            if bd:
                m = max(1, int((B - A).length / float(bd.get("every", 1.5))))
                for i in range(1, m + 1):
                    u = i / (m + 0.5)
                    p = A.lerp(B, u) - Vector((0, 0, sag * 4 * u * (1 - u)))
                    ln = float(bd.get("length", 0.3))
                    made.append(tube(f"{pn}_b{i}", p - Vector((0, 0, 0.02 - g)), p - Vector((0, 0, 0.02 + ln + g)),
                                     float(bd.get("radius", 0.12)) + g, "#ff00ff", 16, "fg"))
        elif t == "fence":   # 柵は、1 枚のうすい板で受ける（すき間は、絵の透ける所から奥が見える）。描いた柱の頭や端が切れないように、板は柵より少し広い
            a, b = Vector((*it["from"], 0)), Vector((*it["to"], 0))
            d = (b - a).normalized() * (g + FENCE_ROOM)
            made.append(seg_box(pn, a - d, b + d, (float(it.get("base", 0.5)) - g - FENCE_ROOM, float(it.get("top", 2.4)) + g + FENCE_ROOM),
                                0.02 + 2 * g, "#ff00ff", "fg"))
        else:
            say(f"手前の層: {nm}（{t}）は受ける形を作れない（box・wall・fence・cylinder・person・rope だけ）")
        for o in made:
            if o is None:
                continue
            o["fgid"] = order.index(nm) + 1
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(o.data)
            bm.free()
            out.append(o)
    return out


def fg_assign(F, pc, path, originals):
    """手前の層の絵の 1 画素ずつを、どの物のものかに分ける（物ごとの受ける形が、ほかの物の画素を拾わないように）。
    元の形（太らせない）を paint カメラ pc から物の番号の色で写し、描いた物の画素を、いちばん近い物の番号にする。
    返り値: 番号の絵（bpy の画像。R が番号、0 は どの物でもない）"""
    import numpy as np
    m = bpy.data.materials.get("fgid_mat") or bpy.data.materials.new("fgid_mat")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "fgid"
    em = N.new("ShaderNodeEmission")
    L.new(at.outputs["Fac"], em.inputs["Strength"])
    em.inputs["Color"].default_value = (1, 1, 1, 1)
    out = N.new("ShaderNodeOutputMaterial")
    L.new(em.outputs[0], out.inputs["Surface"])
    keep = {o.name: (list(o.data.materials), o.hide_render) for o in sc.objects if o.type == "MESH"}
    on = {o.name for o in originals}
    for o in sc.objects:
        if o.type == "MESH":
            o.hide_render = o.name not in on
            if o.name in on:
                o.data.materials.clear()
                o.data.materials.append(m)
    ee = sc.eevee
    old = (sc.render.resolution_x, sc.render.resolution_y, sc.render.filter_size, getattr(ee, "taa_render_samples", 16),
           sc.render.image_settings.file_format, sc.render.image_settings.color_depth, sc.render.image_settings.color_mode,
           cd.lens, cd.sensor_width, CAM.location.copy(), CAM.rotation_euler.copy(), cd.shift_x, cd.shift_y)
    w, h = 2720, round(2720 * H / W)
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filter_size = 0.01
    if hasattr(ee, "taa_render_samples"):
        ee.taa_render_samples = 1
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "32"
    CAM.location = Vector(pc["loc"])
    CAM.rotation_euler = pc["rot"]
    cd.lens, cd.sensor_width = pc["lens"], pc["sensor"]
    cd.shift_x = cd.shift_y = 0.0   # paint カメラにずれはない（tb のカットの途中でも）
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    (sc.render.resolution_x, sc.render.resolution_y, sc.render.filter_size, samples,
     sc.render.image_settings.file_format, sc.render.image_settings.color_depth, sc.render.image_settings.color_mode,
     cd.lens, cd.sensor_width, CAM.location, CAM.rotation_euler, cd.shift_x, cd.shift_y) = old
    if hasattr(ee, "taa_render_samples"):
        ee.taa_render_samples = samples
    for o in sc.objects:
        if o.type == "MESH" and o.name in keep:
            o.data.materials.clear()
            for x in keep[o.name][0]:
                o.data.materials.append(x)
            o.hide_render = keep[o.name][1]
    # 番号の絵と、描いた物の透明度（同じ大きさに縮めて）を numpy に
    im = bpy.data.images.load(path, check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    ids = np.rint(px.reshape(h, w, 4)[..., 0]).astype(np.int32)
    bpy.data.images.remove(im)
    src = bpy.data.images.load(F["image"], check_existing=True).copy()
    src.scale(w, h)
    pa = np.empty(w * h * 4, np.float32)
    src.pixels.foreach_get(pa)
    bpy.data.images.remove(src)
    want = pa.reshape(h, w, 4)[..., 3] > 0.01
    lab = ids.copy()

    def shifted(a, dy, dx):
        b = np.zeros_like(a)
        ys, yd = (slice(dy, None), slice(None, -dy or None)) if dy >= 0 else (slice(None, dy), slice(-dy, None))
        xs, xd = (slice(dx, None), slice(None, -dx or None)) if dx >= 0 else (slice(None, dx), slice(-dx, None))
        b[ys, xs] = a[yd, xd]
        return b
    for _ in range(int(F.get("reach_px", 240))):   # 形の外の描いた画素を、近い物の番号で埋める（1 回に 1 px ずつ広げる）
        need = want & (lab == 0)
        if not need.any():
            break
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c = shifted(lab, dy, dx)
            lab = np.where((lab == 0) & (c > 0), c, lab)
    lab = np.where(want, lab, 0)
    lost = int((want & (lab == 0)).sum())
    if lost:
        say(f"手前の層: どの物にも近くない描いた画素 {lost} 個は映さない（reach_px を広げるか、形を足す）")
    img = bpy.data.images.new(os.path.basename(path) + "_assign", w, h, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    arr = np.zeros((h, w, 4), np.float32)
    arr[..., 0] = lab
    arr[..., 3] = 1
    img.pixels.foreach_set(arr.ravel())
    return img


def fg_mat(F, cam, nests, assigns, depths):
    """手前の層の材質: 描いた物（透明度つき）を paint カメラから受ける形に映す。画素はその物の受ける形にだけ出し（fg_assign）、
    paint カメラに背を向けた面と、paint カメラから見てその物の受ける形の陰になる面（depths: 絵ごとに、物ごとの奥行きの EXR のリスト）には出さない。
    ほかの物の陰は見ない（画素はもう物に割り当ててあり、太鼓のすぐ横の提灯が、太らせた太鼓の形の陰で消えないように）。入れ子があれば、その絵（ns["fg"]）を時間の重みで重ねる。
    返り値: (材質, [(入れ子ごとの時間の重みのノード, 入れ子)])"""
    m = bpy.data.materials.new("fg")
    m.use_nodes = True
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "DITHERED"
    else:
        m.blend_method = "HASHED"
    N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        N.remove(n)
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "fgid"
    geo = N.new("ShaderNodeNewGeometry")

    def layer(img, pc, assign, depth, emp):
        uv, _, _, nz = _proj_nodes(N, L, pc, emp)
        vis = None
        for k, dp in enumerate(depth, 1):
            dt = N.new("ShaderNodeTexImage")
            dt.image = bpy.data.images.load(dp, check_existing=True)
            dt.image.colorspace_settings.name = "Non-Color"
            dt.extension, dt.interpolation = "EXTEND", "Closest"
            L.new(uv, dt.inputs["Vector"])
            dsep = N.new("ShaderNodeSeparateColor")
            L.new(dt.outputs["Color"], dsep.inputs[0])
            v = _op(N, L, "MULTIPLY", _op(N, L, "COMPARE", at.outputs["Fac"], float(k), 0.5),
                    _op(N, L, "LESS_THAN", nz, _op(N, L, "MULTIPLY_ADD", dsep.outputs[0], 1.01, 0.03)))
            vis = v if vis is None else _op(N, L, "ADD", vis, v)
        t = N.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(img, check_existing=True)
        t.image.alpha_mode = "STRAIGHT"
        t.extension, t.interpolation = "CLIP", "Cubic"
        L.new(uv, t.inputs["Vector"])
        ak = N.new("ShaderNodeTexImage")
        ak.image = assign
        ak.extension, ak.interpolation = "CLIP", "Closest"
        L.new(uv, ak.inputs["Vector"])
        sep = N.new("ShaderNodeSeparateColor")
        L.new(ak.outputs["Color"], sep.inputs[0])
        mine = _op(N, L, "COMPARE", sep.outputs[0], at.outputs["Fac"], 0.5)
        to = N.new("ShaderNodeVectorMath")
        to.operation = "SUBTRACT"
        to.inputs[0].default_value = tuple(pc["loc"])
        L.new(geo.outputs["Position"], to.inputs[1])
        dot = N.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        L.new(geo.outputs["Normal"], dot.inputs[0])
        L.new(to.outputs[0], dot.inputs[1])
        facing = _op(N, L, "GREATER_THAN", dot.outputs["Value"], 0.0)
        front = _op(N, L, "GREATER_THAN", nz, 0.05)
        a = _op(N, L, "MULTIPLY", _op(N, L, "MULTIPLY", t.outputs["Alpha"], mine), _op(N, L, "MULTIPLY", _op(N, L, "MULTIPLY", facing, front), vis))
        return t.outputs["Color"], a

    def scale(v, k):   # 色 × 数
        n = N.new("ShaderNodeVectorMath")
        n.operation = "SCALE"
        L.new(v, n.inputs[0])
        L.new(k, n.inputs["Scale"])
        return n.outputs[0]

    # 入れ子の絵（寄りで描いた、細かい絵）を、外側の絵の上に重ねる。外側の絵は、寄りの絵に描いていない所（上から見た面など）を埋める。
    # 寄りの絵の重み（時間で 1 → 0）は背景の入れ子と同じ。透明度をかけた色で重ねてから割り戻す
    # （絵の食いちがいをコードでごまかさないため、寄りの絵が受け持つ所で外側の絵を止める決まり・"hold"・"fg_until" は外した。
    # 描いた絵が受ける形と合わない所は、そのまま見える。直すのは絵）
    col, al = layer(F["image"], cam, assigns[0], depths[0], "fgcam")
    pm = scale(col, al)
    weights = []
    for k, ns in enumerate(nests):
        if not ns.get("fg"):
            continue
        ck, ak = layer(ns["fg"], ns["cam"], assigns[1 + k], depths[1 + k], f"fgcam_n{k}")
        tw = N.new("ShaderNodeValue")
        tw.outputs[0].default_value = 1.0
        aw = _op(N, L, "MULTIPLY", ak, tw.outputs[0])
        rest = _op(N, L, "SUBTRACT", 1.0, aw)
        add = N.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        L.new(scale(ck, aw), add.inputs[0])
        L.new(scale(pm, rest), add.inputs[1])
        pm = add.outputs[0]
        al = _op(N, L, "ADD", aw, _op(N, L, "MULTIPLY", al, rest))
        weights.append((tw, ns))
    col = scale(pm, _op(N, L, "DIVIDE", 1.0, _op(N, L, "MAXIMUM", al, 1e-4)))
    em = N.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    L.new(col, em.inputs["Color"])
    tr = N.new("ShaderNodeBsdfTransparent")
    mix = N.new("ShaderNodeMixShader")
    L.new(al, mix.inputs[0])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(em.outputs[0], mix.inputs[2])
    out = N.new("ShaderNodeOutputMaterial")
    L.new(mix.outputs[0], out.inputs["Surface"])
    return m, weights


def nest_weights(nests, u):
    """nest_mat の重みのノードの順（入れ子ごと）の、コマの重み"""
    return [nest_weight(ns, u) for ns in nests]


def nest_weight(ns, u):
    """入れ子の時間の重み: until より fade だけ前までは 1、until で 0（なめらかに）。
    "leave" があれば until の代わりにその u で外へ移す（until は paint カメラに入れるコマの範囲のまま。
    描いた絵の paint カメラを変えずに、移る時だけ早める）"""
    end = float(ns.get("leave", ns["until"]))
    a, b = end - float(ns.get("fade", 0.15)), end
    x = min(1.0, max(0.0, (u - a) / max(1e-6, b - a)))
    return 1.0 - x * x * (3 - 2 * x)


def plates():
    roles("plates")
    w = bpy.data.worlds.new("black")
    w.color = (0, 0, 0)
    sc.world = w
    ee = sc.eevee
    for k, v in (("taa_render_samples", 16), ("use_shadows", False), ("use_raytracing", False)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    sc.render.filter_size = 1.0
    sc.render.resolution_x, sc.render.resolution_y = int(W), int(H)
    for cut in job["cuts"]:
        if job.get("only") and cut["name"] not in job["only"]:
            continue
        P = job["paints"].get(cut["name"])
        if not P:
            continue
        layered = bool(P.get("near"))
        roles("plates", cards=layered)
        weights = []
        F = P.get("fg")
        hidden, proxies, fg_w = [], [], []
        if F and not layered:   # 手前の層（太鼓など）: 元の形は背景から外し、太らせた形に描いた物を映す
            # "keep" の物は背景にも残す（外側の絵には、その物が場所の形どおりに描いてある。寄りの絵の分だけ手前の層に）
            # "extra" は手前の層だけの形（寄りの絵に描いてあって、場所の形にない物）
            extra = list(F.get("extra", []))
            names = list(dict.fromkeys(list(F["items"]) + [e["name"] for e in extra]))
            keep = set(F.get("keep", []))
            idx = {k for k, it in enumerate(SET.get("items", [])) if it.get("name") in F["items"]}
            originals = [o for o in sc.objects if o.get("item") in idx and o.get("role") != "fg" and not o.hide_render]
            for o in originals:
                nm = SET["items"][int(o["item"])].get("name")
                o["fgid"] = names.index(nm) + 1
                if nm not in keep:
                    o.hide_render = True
                    hidden.append(o)
            extra_orig = fg_proxies(names, 0.0, extra, only=[])   # 物の割り当て用（太らせない）
            for o in extra_orig:
                o.hide_render = True
            # 受ける形は場所の形のまま（太らせない。絵の食いちがいをコードでごまかさないため、描いた絵のずれを受ける "grow" は外した）。
            # 1 mm だけ外に出すのは、背景にも残す物（"keep"）の形とぴったり重なって黒くなるのを避けるため（絵のずれを隠す大きさではない）
            proxies = fg_proxies(names, 0.001, extra)
            for o in proxies:
                o.hide_render = True   # 背景の奥行きの絵には写さない
        if layered:   # 奥の層は遠くの物（空・町・山）に、手前の層は屋上の形と板に映す。手前の透明な所から奥が見える
            mf = proj_mat(P["far"], P["cam"], name="far")
            mn = proj_mat(P["near"], P["cam"], alpha=True, name="near")
            C = Vector(P["cam"]["loc"])
            for o in sc.objects:
                if o.get("role") == "card":   # 板は paint カメラの方へ向ける
                    v = C - o.location
                    o.rotation_euler = (0, 0, math.atan2(v.y, v.x) - math.pi / 2)
        elif P.get("nests"):   # 寄りの所だけ、細かく描いた入れ子の絵をはめ込む
            depths = []
            for k, ns in enumerate(P["nests"]):
                dp = os.path.join(OUT, f"{cut['name']}_n{k}_depth.exr")
                depth_map(ns["cam"], dp)
                depths.append(dp)
            mf, weights = nest_mat(P, depths)
            mn = mf
        else:
            mf = mn = proj_mat(P["image"], P["cam"])
        if proxies:
            asg = [fg_assign(F, P["cam"], os.path.join(OUT, f"{cut['name']}_fg_id.exr"), originals + extra_orig)]
            for k, ns in enumerate(P.get("nests", [])):
                asg.append(fg_assign({**F, "image": ns["fg"]}, ns["cam"], os.path.join(OUT, f"{cut['name']}_n{k}_fg_id.exr"),
                                     originals + extra_orig) if ns.get("fg") else None)
            for o in extra_orig:
                bpy.data.objects.remove(o, do_unlink=True)
            def own_depths(pc, stem):   # 物ごとに、その物の受ける形だけの奥行き
                out = []
                for i in range(1, len(names) + 1):
                    out.append(os.path.join(OUT, f"{stem}_fg{i}_depth.exr"))
                    depth_map(pc, out[-1], only=[o for o in proxies if int(o["fgid"]) == i])
                return out
            fd = [own_depths(P["cam"], cut["name"])]
            for k, ns in enumerate(P.get("nests", [])):
                fd.append(own_depths(ns["cam"], f"{cut['name']}_n{k}") if ns.get("fg") else None)
            fgm, fg_w = fg_mat(F, P["cam"], P.get("nests", []), asg, fd)
            for o in proxies:
                o.hide_render = False
        for k, v in (("taa_render_samples", 48 if layered or proxies else 16),):
            if hasattr(ee, k):
                setattr(ee, k, v)
        for o in sc.objects:
            if o.type == "MESH":
                o.data.materials.clear()
                if o.get("role") == "fg":
                    o.data.materials.append(fgm)
                else:
                    o.data.materials.append(mf if o.get("role") in ("far", "dome") else mn)
        bpy.context.view_layer.update()
        d = os.path.join(OUT, cut["name"])
        os.makedirs(d, exist_ok=True)
        for p in os.listdir(d):
            if p.endswith(".png"):
                os.remove(os.path.join(d, p))
        fr = cut_frames(cut)
        if not moving(cut):
            fr = fr[:1]
        if job.get("frames") is not None:   # 調べるときだけ: 写すコマを選ぶ（絵どうしを重ねて確かめる写し）
            fr = [x for x in fr if x[0] in set(job["frames"])] or fr[:1]
        for i, f, u in fr:
            set_cut_cam(cut, i, f, u)
            wb = nest_weights(P.get("nests", []), u)
            for tw, w in zip(weights, wb):
                tw.outputs[0].default_value = w
            for tw, ns in fg_w:   # 手前の層の寄りの絵も、背景の入れ子と同じ時に移す
                tw.outputs[0].default_value = nest_weight(ns, u)
            sc.render.filepath = os.path.join(d, f"{i:04d}.png")
            bpy.ops.render.render(write_still=True)
        say(f"{cut['name']}: 背景 {len(fr)} コマ写した" + (f"（入れ子 {len(P.get('nests', []))} 枚をはめ込んだ）" if weights else "")
            + (f"（手前の層 {len(proxies)} 個の形に映した）" if proxies else ""))
        front = set(F.get("front", [])) if (F and proxies) else set()
        if front:   # 人物より手前に来る物だけを、透明度つきで別に写す（<カット>_front/####.png。描いた絵の上に重ねる）
            fdir = os.path.join(OUT, f"{cut['name']}_front")
            os.makedirs(fdir, exist_ok=True)
            for p in os.listdir(fdir):
                if p.endswith(".png"):
                    os.remove(os.path.join(fdir, p))
            was = {o.name: o.hide_render for o in sc.objects if o.type == "MESH"}
            for o in sc.objects:
                if o.type == "MESH":
                    o.hide_render = not (o in proxies and names[int(o["fgid"]) - 1] in front)
            mode0 = sc.render.image_settings.color_mode
            sc.render.film_transparent = True
            sc.render.image_settings.color_mode = "RGBA"
            for i, f, u in fr:
                set_cut_cam(cut, i, f, u)
                for tw, ns in fg_w:
                    tw.outputs[0].default_value = nest_weight(ns, u)
                sc.render.filepath = os.path.join(fdir, f"{i:04d}.png")
                bpy.ops.render.render(write_still=True)
            sc.render.film_transparent = False
            sc.render.image_settings.color_mode = mode0
            for o in sc.objects:
                if o.name in was:
                    o.hide_render = was[o.name]
            say(f"{cut['name']}: 人物より手前の物（{', '.join(sorted(front))}）を {len(fr)} コマ、別に写した → {cut['name']}_front")
        for o in proxies:   # 次のカットのために戻す
            bpy.data.objects.remove(o, do_unlink=True)
        for o in hidden:
            o.hide_render = False


# ---------------------------------------------------------------- pano: パン用の大判（1 か所から振るカメラの絵）
def sun_light():
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = float(SUN.get("strength", 3.5))
    ld.color = lin(SUN.get("color", "#ffd2a8"))[:3]
    ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("sun", ld)
    lo.rotation_euler = (-SUNDIR).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(lo)


def pano():
    """パン用の大判: 1 か所から、横は角度にそろえ（中心円筒）、縦はまっすぐ立つ絵を写す（Cycles）。
    この絵を横に流すと、カメラを振った（パン）ように見える（セルの「パン用の背景は曲がったパースで描く」と同じ）。
    横の線（屋台の軒・綱）は弓なりに曲がり、縦の線（柱）はまっすぐのまま。"""
    roles("layout")
    sky_world()
    sun_light()
    sc.render.engine = "CYCLES"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA"):
            try:
                pr.compute_device_type = dt
                pr.get_devices()
                if any(d.type == dt for d in pr.devices):
                    for d in pr.devices:
                        d.use = d.type == dt
                    sc.cycles.device = "GPU"
                    break
            except TypeError:
                continue
    except Exception as e:  # noqa: BLE001
        say("GPU を使えない（CPU で写す）:", e)
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    cam = bpy.data.cameras.new("pano")
    cam.type = "PANO"
    cam.panorama_type = "CENTRAL_CYLINDRICAL"
    co = bpy.data.objects.new("pano", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    items = SET.get("items", [])
    for name, P in job["pans"].items():
        at = Vector(P["at"])
        info = json.load(open(os.path.join(OUT, f"{name}_pano.json"), encoding="utf-8"))
        l0, l1, h0, h1 = info["lon"][0], info["lon"][1], info["h"][0], info["h"][1]
        mid = (l0 + l1) / 2
        y = math.radians(mid)
        fwd = Vector((-math.sin(y), math.cos(y), 0.0))
        co.location = at
        co.rotation_euler = fwd.to_track_quat("-Z", "Y").to_euler()
        cam.central_cylindrical_range_u_min = math.radians(l0 - mid)
        cam.central_cylindrical_range_u_max = math.radians(l1 - mid)
        cam.central_cylindrical_range_v_min = h0
        cam.central_cylindrical_range_v_max = h1
        cam.central_cylindrical_radius = 1.0
        sc.render.resolution_x, sc.render.resolution_y = info["size"]
        # 手前の人（book）: at から near m の中の人。skip m より近い人（カメラに重なる）は消す
        bk = P.get("book") or {}
        near, skip = float(bk.get("near", 0)), float(bk.get("skip", 0.8))
        book, gone = set(), set()
        for k, it in enumerate(items):
            if it.get("type") != "person" or it.get("cel"):
                continue
            dd = (Vector((*it["at"], at.z)) - at).length
            nm = it.get("name", f"person{k}")
            if dd < skip:
                gone |= {nm, f"{nm}_head"}
            elif dd < near:
                book |= {nm, f"{nm}_head"}
        for o in sc.objects:
            if o.name in gone:
                o.hide_render = True
        for o in sc.objects:
            if o.name in book:
                o.hide_render = True
        sc.render.film_transparent = False
        sc.render.image_settings.color_mode = "RGB"
        sc.render.filepath = os.path.join(OUT, f"{name}_layout.png")
        bpy.ops.render.render(write_still=True)
        say(f"{name}: 大判の下絵 {info['size'][0]}×{info['size'][1]} → {name}_layout.png")
        if book:
            hidden = []
            for o in sc.objects:
                if o.type == "MESH" and o.name not in book and not o.hide_render:
                    o.hide_render = True
                    hidden.append(o)
                elif o.name in book:
                    o.hide_render = False
            sc.render.film_transparent = True
            sc.render.image_settings.color_mode = "RGBA"
            sc.render.filepath = os.path.join(OUT, f"{name}_book_layout.png")
            bpy.ops.render.render(write_still=True)
            for o in hidden:
                o.hide_render = False
            for o in sc.objects:
                if o.name in book:
                    o.hide_render = True
            say(f"{name}: 手前の人の層（{len(book) // 2} 人）→ {name}_book_layout.png")


# ---------------------------------------------------------------- follow: 横に動くカメラの、層ごとの大判（マルチプレーン）
def follow():
    """横に動くカメラ（Follow・付け PAN）の背景を、奥行きの層ごとの長い絵にする。層は ref m の奥行きの速さで流れる
    （手前ほど速い。セルのマルチプレーン）。job の follows の中身は celkit/previz_bg.py の run_follow が書く。
    sweep: カメラを動かしながら、真ん中の細い縦の帯（ws px）を並べる（家並み・屋台の列・空のような、長く続く物）。
    cards: 物（まとまり）ごとに、その前にカメラを置いて写し、層の上のその物の位置に貼る（人・やぐらのような、形をくずしたくない物）。"""
    roles("layout")
    sky_world()
    sun_light()
    ee = sc.eevee
    for k, v in (("taa_render_samples", 32), ("use_shadows", True), ("use_raytracing", False)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    sc.render.image_settings.color_mode = "RGBA"
    cd.sensor_fit = "VERTICAL"
    nbase = len(SET.get("items", []))
    for name, F in job["follows"].items():
        if F.get("extra"):
            build(F["extra"], base=nbase)
        A, Bv = Vector(F["from"]), Vector(F["to"])
        u = (Bv - A).normalized()
        y = math.radians(F.get("yaw", 90))
        d = Vector((-math.sin(y), math.cos(y), 0.0))
        fd, Ht, h0, h1, ws = F["fd"], F["ht"], F["h"][0], F["h"][1], F["ws"]
        cd.lens = float(F.get("lens", 35))
        cd.sensor_height = cd.lens * Ht / fd
        CAM.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        M = None
        for L in F["layers"]:
            ld = os.path.join(OUT, f"{name}_{L['name']}")
            os.makedirs(ld, exist_ok=True)
            for q in os.listdir(ld):
                if q.endswith(".png"):
                    os.remove(os.path.join(ld, q))
            sc.render.film_transparent = not L.get("sky")
            ref = L["ref"]

            def show(ids):
                for o in sc.objects:
                    if o.type == "MESH":
                        o.hide_render = o.get("item") not in ids or o.get("role") in ("dome", "card", "mesh")
                bpy.context.view_layer.update()

            def shoot(path, wpx, cx_px):
                sc.render.resolution_x, sc.render.resolution_y = int(wpx), int(Ht)
                big = max(wpx, Ht)
                cd.shift_x = cx_px / big
                cd.shift_y = (h0 + h1) / 2 * fd / big
                sc.render.filepath = path
                bpy.ops.render.render(write_still=True)

            if L["mode"] == "sweep":
                show(set(L["items"]))
                for k in L["cols"]:
                    X = (k + 0.5) * ws
                    s_ = (X - F["x0"]) * ref / fd
                    CAM.location = A + u * s_
                    shoot(os.path.join(ld, f"col_{k:05d}.png"), ws, 0.0)
                say(f"{name}: 層 {L['name']}（帯 {len(L['cols'])} 本）")
            else:
                info = []
                for gi, (ids, r) in enumerate(zip(L["groups"], L["centers"])):
                    show(set(ids))
                    CAM.location = A + u * r - d * float(L.get("shift", 0.0))
                    bpy.context.view_layer.update()
                    Mi = CAM.matrix_world.inverted()
                    xs = []
                    for o in sc.objects:
                        if o.type != "MESH" or o.hide_render:
                            continue
                        for v in o.data.vertices:
                            q = Mi @ (o.matrix_world @ v.co)
                            if q.z < -0.05:
                                xs.append(q.x / -q.z * fd)
                    if not xs:
                        info.append(None)
                        continue
                    pad = 24
                    x0_, x1_ = max(min(xs), -6000), min(max(xs), 6000)
                    wpx = int(math.ceil(x1_ - x0_ + 2 * pad))
                    cx = (x0_ + x1_) / 2
                    shoot(os.path.join(ld, f"card_{gi:04d}.png"), wpx, cx)
                    info.append({"left_screen": x0_ - pad, "width": wpx})
                json.dump(info, open(os.path.join(ld, "cards.json"), "w"), indent=1)
                say(f"{name}: 層 {L['name']}（{len(L['groups'])} まい）")


if job["mode"] == "layout":
    layout()
elif job["mode"] == "apart":
    apart()
elif job["mode"] == "pano":
    pano()
elif job["mode"] == "follow":
    follow()
elif job["mode"] in ("room_plan", "room_plates"):   # 部屋を回り込むカメラ（celkit/previz_room.py）
    import types
    import previz_room_blender
    previz_room_blender.run(types.SimpleNamespace(**globals()))
else:
    plates()
say("DONE")
