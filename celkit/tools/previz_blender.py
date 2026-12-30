# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 hii_studio_jp
# この台本は Blender の中で動き、Blender の Python の仕組み（bpy・mathutils）を使うため、GPL-3.0-or-later で配ります
# （全文は LICENSES/GPL-3.0-or-later.txt）。celkit のほかの所は MIT です。
# This script runs inside Blender and uses its Python API, so it is distributed under GPL-3.0-or-later
# (full text: LICENSES/GPL-3.0-or-later.txt). The rest of celkit is MIT.
"""Blender の中で動かす（`python -m celkit previz` から呼ぶ。直接は呼ばない）。
Mixamo の人（With Skin の FBX）に、Mixamo の動き（Without Skin の FBX でもよい）を当てて、カットごとのカメラで写す。
job に "doll" があれば、FBX は読まずに、celkit のマネキンを作って写す（build_doll）。
job に "steps" があれば、動きの FBX の代わりに、1 歩ずつ決めた足運び（celkit/gait.py）で、人やマネキンを歩かせる（walk）。

    blender -b --factory-startup --python previz_blender.py -- <job.json>

job.json（celkit/previz.py が書く）:
    {"character": FBX, "motion": FBX か null, "fps": 24, "size": [w, h], "out": フォルダ, "only": [カット名] か null,
     "cuts": [{"name", "from", "to", "camera": {...}, "to_camera": {...} か null}], "grid": 0.5, "joints3d": true}

"keys": {カット名: [カットの中のコマ番号, …]} があると、そのコマだけを、体の所ごとに色分けした人形で、まわりを広げて写す
（原画の下絵。keys/<カット>_<コマ>.png と keys/keys.json。celkit/previz_keys.py が使う）。

出すもの（out の中）:
    <カット>/0000.png …   人形の絵（コマごと）
    <カット>.json          コマごとの、動きの時刻と、関節の画面の位置（px、左上から）と奥行き（m）
    motion.json            動き全体の、関節の 3D の位置（m。床が 0、人物の正面が -y）。拍を測るのに使う
"""
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
OUT = job["out"]
os.makedirs(OUT, exist_ok=True)
JOINTS = ["Hips", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End",
          "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "RightShoulder", "RightArm", "RightForeArm", "RightHand",
          "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "LeftToe_End",
          "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase", "RightToe_End"]


def say(*a):
    print("PREVIZ", *a, flush=True)


def write_json(obj, p):
    """書き終えてから入れかえる（とちゅうで止まっても、前の控えが残る）"""
    with open(p + ".part", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(p + ".part", p)


def bone(arm, short):
    """骨の名前の後ろ（Hips など）で探す（mixamorig: / mixamorig1: などの前の所は人で違う）"""
    for b in arm.pose.bones:
        if b.name.split(":")[-1] == short:
            return b
    return None


def fcurves(act, slot):
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, slot)
        if cb is not None:
            return cb.fcurves
    except Exception:
        pass
    return act.fcurves


def leg_world(arm):
    s = arm.matrix_world.to_scale()[0]
    return sum(arm.data.bones[bone(arm, n).name].length for n in ("LeftUpLeg", "LeftLeg")) * s


def fit_units(A, B, act, slot):
    """動きの FBX（Without Skin）は、人の FBX と単位が違うことがある（Blender に読むと 100 分の 1）。
    回転はそのまま当たるが、腰の位置（しゃがむ・進む）が人に届かず、腰が浮いたまま足が上がる。
    脚の長さの比で、腰の位置の動きを人の大きさに直す（動きの元の人と体つきが違うときも、歩幅と沈みが脚に合う）。"""
    hb_a, hb_b = bone(A, "Hips"), bone(B, "Hips")
    if hb_a is None or hb_b is None:
        raise SystemExit("腰の骨（…:Hips）が見つかりません。人と動きは Mixamo でダウンロードしたものにしてください")
    k = leg_world(A) / leg_world(B)
    ML_A, ML_B = A.data.bones[hb_a.name].matrix_local, B.data.bones[hb_b.name].matrix_local
    MA_inv, MB = A.matrix_world.inverted(), B.matrix_world
    path = f'pose.bones["{hb_b.name}"].location'
    fcs = [fc for fc in fcurves(act, slot) if fc.data_path == path]
    if len(fcs) != 3:
        say("腰の位置の動きがない（その場の動き）。単位はそのまま")
        return 1.0
    fcs.sort(key=lambda fc: fc.array_index)
    f0, f1 = int(math.floor(act.frame_range[0])), int(math.ceil(act.frame_range[1]))
    new = []
    for f in range(f0, f1 + 1):
        loc = Vector([fc.evaluate(f) for fc in fcs])
        world = MB @ (ML_B @ loc)
        new.append(ML_A.inverted() @ (MA_inv @ (world * k)))
    for i, fc in enumerate(fcs):
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(new))
        for n, v in enumerate(new):
            kp = fc.keyframe_points[n]
            kp.co = (f0 + n, v[i])
            kp.interpolation = "LINEAR"
        fc.update()
    say(f"単位を合わせた: 腰の位置の動きを {k:.3g} 倍（脚の長さの比）")
    return k


# ------------------------------------------------ 足運び（job の "steps"。celkit/gait.py）
WALK = {}                                        # 足運び（G）と、コマの速さ。motion.json に足の着く所を書くのに使う


def gait_of(rest, place=(0.0, 0.0), face=0.0):
    """足運びを計算する（celkit/gait.py を、名前の重なりをさけて、ファイルから読む）。脚が届かない歩があれば止まる"""
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gait.py")
    sp = importlib.util.spec_from_file_location("celkit_gait", p)
    mod = importlib.util.module_from_spec(sp)
    sys.modules["celkit_gait"] = mod
    sp.loader.exec_module(mod)
    st = job["steps"]
    G = mod.Gait(st, rest, place, face)
    why = mod.trouble(G, st, rest)
    if why:
        raise SystemExit(why)
    WALK["G"] = G
    return G


GAIT_BONES = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [s + n for s in ("Left", "Right") for n in ("Arm", "ForeArm", "UpLeg", "Leg", "Foot", "ToeBase")]


def quat(R):
    return Matrix([[float(x) for x in r] for r in R]).to_quaternion()


def walk_end(G):
    return max([G.spans[-1][1] + 0.2] + [c["to"] for c in job["cuts"]])


def walk(arm):
    """Mixamo の人（手を横に広げた形で、正面が -y）を、足運びのとおりに歩かせる。動かす前の形の軸で決めた回し方を、骨ごとの軸に直して当てる"""
    arm.animation_data_clear()
    names = ["Hips"] + [s + n for s in ("Left", "Right") for n in ("UpLeg", "Leg", "Foot", "ToeBase")]
    for n in names:
        if bone(arm, n) is None:
            raise SystemExit(f"人の FBX に、足運び（steps）に要る骨がありません: {n}")
    for b in arm.pose.bones:
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion, b.location = (1, 0, 0, 0), (0, 0, 0)
    bpy.context.view_layer.update()
    Mw = arm.matrix_world.copy()
    turn, back = Mw.to_quaternion(), Mw.inverted()
    rest = {n: list(Mw @ bone(arm, n).bone.head_local) for n in names}
    G = gait_of(rest, (rest["Hips"][0], rest["Hips"][1]))
    fps = int(job.get("fps", 24))
    hb = bone(arm, "Hips")
    rq = {b.name: b.bone.matrix_local.to_quaternion() for b in arm.pose.bones}
    was = {}
    for f in range(math.ceil(walk_end(G) * fps) + 1):
        P = G.pose(f / fps)
        for n, R in P["rot"].items():
            b = bone(arm, n)
            if b is None:
                continue
            q = rq[b.name].inverted() @ (turn.inverted() @ quat(R) @ turn) @ rq[b.name]
            if n in was and q.dot(was[n]) < 0:
                q.negate()
            b.rotation_quaternion = was[n] = q
            b.keyframe_insert("rotation_quaternion", frame=f)
        hb.location = rq[hb.name].inverted() @ (back @ Vector([float(x) for x in P["hips"]]) - hb.bone.head_local)
        hb.keyframe_insert("location", frame=f)
    say(f"足運び: {sum(not c.get('close') for c in G.contacts)} 歩、{G.spans[0][0]:g}〜{G.spans[-1][1]:.2f} 秒")
    return arm


def lowest(meshes, dg):
    """体のいちばん低い所（m）"""
    z = 1e9
    for m in meshes:
        e = m.evaluated_get(dg)
        for c in e.bound_box:
            z = min(z, (e.matrix_world @ Vector(c)).z)
    return z


def build_doll(D):
    """celkit のマネキン（job の "doll"。celkit/previz_doll.py が書く）。Mixamo の人と同じ骨の名前・同じ向き（正面 -y、上 z、手を横に広げた形）で作り、
    形（keys）の間をなめらかにつないで、1 コマずつ、いちばん低い所を床に付ける。"""
    H = float(D["height"])
    head = H / float(D["heads"])
    k = (H - head) / 1.364                       # 体（床からあごまで）の倍率。元の寸法は、背 1.606 m・頭 0.242 m の人
    P = {"Hips": (0, 0, .86), "Spine": (0, 0, .95), "Spine1": (0, 0, 1.05), "Spine2": (0, 0, 1.16), "Neck": (0, 0, 1.30), "Head": (0, 0, 1.37)}
    parent = {"Spine": "Hips", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck", "HeadTop_End": "Head"}
    tail = {b: a for a, b in parent.items()}
    chain = ("Shoulder", "Arm", "ForeArm", "Hand", "HandIndex1"), ("UpLeg", "Leg", "Foot", "ToeBase", "Toe_End")
    side = {"Shoulder": (.03, 0, 1.27), "Arm": (.15, 0, 1.27), "ForeArm": (.39, 0, 1.27), "Hand": (.61, 0, 1.27),
            "HandIndex1": (.70, -.03, 1.27), "HandPinky1": (.69, .03, 1.27),
            "UpLeg": (.085, 0, .84), "Leg": (.085, -.005, .46), "Foot": (.085, .02, .075), "ToeBase": (.085, -.11, .02), "Toe_End": (.085, -.17, .02)}
    for s, x in (("Left", 1), ("Right", -1)):
        P.update({s + n: (p[0] * x, p[1], p[2]) for n, p in side.items()})
        for ch, root in zip(chain, ("Spine2", "Hips")):
            parent[s + ch[0]] = root
            for a, b in zip(ch, ch[1:]):
                parent[s + b], tail[s + a] = s + a, s + b
        parent[s + "HandPinky1"] = s + "Hand"
    P = {n: Vector(p) * k for n, p in P.items()}
    P["HeadTop_End"] = Vector((0, 0, H))
    data = bpy.data.armatures.new("doll")
    arm = bpy.data.objects.new("doll", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    made = {}
    for n, p in P.items():
        b = made[n] = data.edit_bones.new("mixamorig:" + n)
        b.head = p
        b.tail = P[tail[n]] if n in tail else p + (p - P[parent[n]]).normalized() * .05 * k
    for c, p in parent.items():
        made[c].parent = made[p]
    bpy.ops.object.mode_set(mode="OBJECT")

    parts = []

    def done(bone_name):
        o = bpy.context.object
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        o.vertex_groups.new(name="mixamorig:" + bone_name).add(range(len(o.data.vertices)), 1, "REPLACE")
        parts.append(o)

    def ball(at, r, bone_name, sc=(1, 1, 1)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=at, segments=32, ring_count=20)
        bpy.context.object.scale = [r * q for q in sc]
        done(bone_name)

    def limb(a, b, ra, rb, bone_name):
        bpy.ops.mesh.primitive_cone_add(radius1=ra, radius2=rb, depth=(b - a).length, vertices=32, location=(a + b) / 2)
        o = bpy.context.object
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference((b - a).normalized())
        done(bone_name)
        ball(a, ra, bone_name)
        ball(b, rb, bone_name)

    def V(x, y, z):
        return Vector((x, y, z)) * k
    r = head / 2.16                              # 頭: 横 0.88・前後 1・縦 1.08 の丸に、横顔の向きが分かるだけの鼻
    ball((0, -.005 * k, H - head / 2), r, "Head", (.88, 1, 1.08))
    ball((0, -.005 * k - r * .99, H - head / 2 - r * .16), r * .13, "Head", (.7, 1, .9))
    limb(P["Neck"] - V(0, 0, .02), P["Head"], .042 * k, .04 * k, "Neck")
    ball(V(0, 0, 1.19), .135 * k, "Spine2", (1.05, .68, .95))
    bpy.ops.mesh.primitive_cone_add(radius1=.118 * k, radius2=.138 * k, depth=.27 * k, vertices=32, location=V(0, 0, 1.055))
    bpy.context.object.scale = (1, .7, 1)
    done("Spine1")
    ball(V(0, 0, .90), .125 * k, "Hips", (1.05, .78, .75))
    for s, x in (("Left", 1), ("Right", -1)):
        q = {n: P[s + n] for n in side}
        limb(q["Shoulder"], q["Arm"], .045 * k, .043 * k, s + "Shoulder")
        limb(q["Arm"], q["ForeArm"], .045 * k, .036 * k, s + "Arm")
        limb(q["ForeArm"], q["Hand"], .036 * k, .027 * k, s + "ForeArm")
        ball(q["Hand"] + V(.055 * x, 0, 0), .06 * k, s + "Hand", (1, .62, .34))
        limb(q["Hand"] + V(.02 * x, -.02, 0), q["Hand"] + V(.06 * x, -.075, 0), .015 * k, .012 * k, s + "Hand")
        limb(q["UpLeg"], q["Leg"], .075 * k, .05 * k, s + "UpLeg")
        limb(q["Leg"], q["Foot"], .05 * k, .035 * k, s + "Leg")
        limb(q["Foot"] + V(0, .02, -.03), q["ToeBase"] + V(0, -.02, .012), .042 * k, .034 * k, s + "Foot")
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    bpy.ops.object.shade_smooth()
    body = bpy.context.object
    body.name, body.parent = "doll_body", arm
    body.modifiers.new("doll", "ARMATURE").object = arm

    # 形: 骨ごとに、手を横に広げた形の軸のまわりの回し方を、その骨の軸の回し方に直す
    axes = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
    keys, names = D["keys"], sorted({n for K in D["keys"] for n in K["bones"]} | {"Hips"} | (set(GAIT_BONES) if job.get("steps") else set()))
    pb = {n: arm.pose.bones["mixamorig:" + n] for n in names}
    rest = {n: b.bone.matrix_local.to_quaternion() for n, b in pb.items()}

    def turned(rows):
        q = Quaternion()
        for a, deg in rows:
            q = Quaternion(axes[a], math.radians(deg)) @ q
        return q
    qs = [{n: turned(K["bones"].get(n, [])) for n in names} for K in keys]
    fps = int(job.get("fps", 24))
    end = keys[-1]["at"]
    if not job.get("motion_loop"):               # 最後の形のまま、いちばん長いカットの終わりまで立っている
        end = max([end] + [c["to"] for c in job["cuts"]])

    def shape(t):
        """形（keys）だけで決まる、時刻 t の (骨ごとの回し方, 腰の動き, 体の向き（度）, 前の形の番号, 次の形への進み)"""
        j = max([i for i, K in enumerate(keys) if K["at"] <= t + 1e-9], default=0)
        A0, B0 = keys[j], keys[min(j + 1, len(keys) - 1)]
        u = min(1.0, max(0.0, (t - A0["at"]) / (B0["at"] - A0["at"]))) if B0 is not A0 else 0.0
        u = u * u * (3 - 2 * u)

        def mix(a, b):
            return a + (b - a) * u
        rot = {n: qs[j][n].slerp(qs[min(j + 1, len(keys) - 1)][n], u) for n in names}
        face = mix(A0["face"], B0["face"])
        rot["Hips"] = Quaternion((0, 0, 1), math.radians(face)) @ rot["Hips"]
        for n, b in pb.items():
            b.rotation_mode = "QUATERNION"
            b.rotation_quaternion = rest[n].inverted() @ rot[n] @ rest[n]
        pb["Hips"].location = (0, 0, 0)
        bpy.context.view_layer.update()
        feet = sum((arm.pose.bones[f"mixamorig:{s}Foot"].head for s in ("Left", "Right")), Vector()) / 2
        low = lowest([body], bpy.context.evaluated_depsgraph_get())
        pl = mix(A0["plant"], B0["plant"])       # 1 なら両足の真ん中を、0 なら腰を、立つ所に置く
        loc = Vector((mix(A0["move"][0], B0["move"][0]) - feet.x * pl, mix(A0["move"][1], B0["move"][1]) - feet.y * pl,
                      mix(A0["lift"], B0["lift"]) - low))
        return rot, loc, face, j, u

    G = None
    if job.get("steps"):                         # 足運び: 歩き出す時刻の、立っている所と向きから歩く
        _, l0, face0, _, _ = shape(job["steps"]["at"])
        C0 = P["Hips"] + l0
        G = gait_of({n: list(P[n]) for n in ["Hips"] + [s + n for s in ("Left", "Right") for n in ("UpLeg", "Leg", "Foot", "ToeBase")]}, (C0.x, C0.y), face0)
        end = max(end, walk_end(G))
        say(f"足運び: {sum(not c.get('close') for c in G.contacts)} 歩、{G.spans[0][0]:g}〜{G.spans[-1][1]:.2f} 秒")

    def walked(t, rot, loc, face, j, u):
        """形に足運びを重ねる。歩いている間の腰と脚は足運び、背中と首は両方、腕は、形が立った腕のままなら足運びの振り。
        歩いたあとの形は、着いた所と向きから続ける"""
        (x, y), yaw = G.carry(t)
        T = Quaternion((0, 0, 1), math.radians(yaw - face0))
        d = T @ Vector((P["Hips"].x + loc.x - C0.x, P["Hips"].y + loc.y - C0.y, 0))
        at = Vector((x + d.x, y + d.y, P["Hips"].z + loc.z))
        g = G.pose(t)
        w, on = g["w"], job["steps"]["arms"]
        free = [a + (b - a) * u for a, b in zip(on[j], on[min(j + 1, len(on) - 1)])]
        out = {}
        for n in names:
            base = T @ rot[n] if n == "Hips" else rot[n]
            q = quat(g["rot"][n]) if n in g["rot"] else None
            if q is None:
                out[n] = base
            elif n in ("Spine", "Spine1", "Spine2", "Neck", "Head"):
                out[n] = Quaternion().slerp(q, w) @ base
            else:
                out[n] = base.slerp(q, w * (free[0 if n.startswith("Left") else 1] if "Arm" in n else 1.0))
        return out, at.lerp(Vector([float(v) for v in g["hips"]]), w) - P["Hips"]

    frames = []
    for f in range(max(1, math.ceil(end * fps - 1e-6)) + 1):
        rot, loc, *more = shape(f / fps)
        if G:
            rot, loc = walked(f / fps, rot, loc, *more)
        frames.append(({n: rest[n].inverted() @ rot[n] @ rest[n] for n in pb}, rest["Hips"].inverted() @ loc))
    for f, (rot, loc) in enumerate(frames):      # キーは、全部の形が決まってから打つ（打ちながら測ると、打った動きが先に当たって、測る形が変わる）
        for n, b in pb.items():
            b.rotation_quaternion = rot[n]
            b.keyframe_insert("rotation_quaternion", frame=f)
        pb["Hips"].location = loc
        pb["Hips"].keyframe_insert("location", frame=f)
    say(f"celkit のマネキン: 背 {H:g} m・{float(D['heads']):g} 頭身、形 {len(keys)} つ、{len(frames)} コマ")
    return arm, [body], arm.animation_data.action


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if job.get("doll"):
        return build_doll(job["doll"])
    bpy.ops.import_scene.fbx(filepath=job["character"])
    A = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if A is None:
        raise SystemExit(f"人の FBX に骨がありません: {job['character']}")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not meshes:
        raise SystemExit(f"人の FBX に体（メッシュ）がありません。Mixamo で人を「With Skin」でダウンロードしてください: {job['character']}")
    if job.get("steps"):
        return walk(A), meshes, A.animation_data.action
    if job.get("motion"):
        A.animation_data_clear()   # 人の FBX に入っている T ポーズなどの動きを消す
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=job["motion"])
        new = [o for o in bpy.data.objects if o not in before]
        B = next((o for o in new if o.type == "ARMATURE"), None)
        if B is None or not B.animation_data or not B.animation_data.action:
            raise SystemExit(f"動きの FBX に動きがありません: {job['motion']}")
        act = B.animation_data.action
        slot = act.slots[0] if hasattr(act, "slots") and len(act.slots) else None
        fit_units(A, B, act, slot)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        if not A.animation_data or not A.animation_data.action:
            raise SystemExit("人の FBX に動きがありません。motion に動きの FBX を書いてください")
        act = A.animation_data.action
        slot = act.slots[0] if hasattr(act, "slots") and len(act.slots) else None
    A.animation_data_create()
    A.animation_data.action = act
    if slot is not None and hasattr(A.animation_data, "action_slot"):
        A.animation_data.action_slot = slot   # Blender 4.4 から: スロットを選ばないと、動きが当たらず T ポーズのまま写る
    return A, meshes, act


A, MESHES, ACT = load()
sc = bpy.context.scene
FPS = int(job.get("fps", 24))
sc.render.fps = FPS
F0, F1 = int(math.floor(ACT.frame_range[0])), int(math.ceil(ACT.frame_range[1]))
LOOP = bool(job.get("motion_loop"))


def mf(f):
    """カットの時刻のコマ f を、動きのコマに。motion_loop なら頭に戻ってくり返す（最後のコマは最初と同じ姿勢とみなす。
    Mixamo のくり返す踊りはそう作ってある）。ないときは最後のコマで止める。"""
    if LOOP and F1 > F0:
        return F0 + (f - F0) % (F1 - F0)
    return max(F0, min(f, F1))


def jpos():
    out = {}
    for n in JOINTS:
        b = bone(A, n)
        if b is not None:
            out[n] = A.matrix_world @ b.head
    return out


# 動き全体: 関節の 3D の位置と、体の一番低い所（床の高さを決める）
rows, lows = [], []
for f in range(F0, F1 + 1):
    sc.frame_set(f)
    rows.append({n: list(v) for n, v in jpos().items()})
    lows.append(lowest(MESHES, bpy.context.evaluated_depsgraph_get()))
srt = sorted(lows)
FLOOR = 0.0 if job.get("doll") or WALK else srt[len(srt) // 10]   # 1 割の点（踊りの間、どちらかの足はたいてい床についている）。マネキンは、もう床に合わせてある
spread = srt[len(srt) * 9 // 10] - FLOOR
say(f"動き {F0}〜{F1} コマ（{(F1 - F0) / FPS:.2f} 秒）。床の高さ {FLOOR:.3f} m、体の一番低い所の 9 割の点との差 {spread * 100:.1f} cm")
if spread > 0.08 and not job.get("doll") and not WALK:
    say(f"注意: 体の一番低い所が {spread * 100:.0f} cm 上下する（跳ぶ動きでなければ、足が浮いている）")
for r in rows:
    for n in r:
        r[n][2] -= FLOOR
# 人を立ち位置に置いて向きを変える（2 人目の人を、同じ場所の形とカメラで別に写すとき）。
# job の "at": [x, y]（m）、"face": 度（縦の軸で回す。+ は上から見て左回り）。書かなければ今までどおり原点で正面 -y
AT = job.get("at") or [0.0, 0.0]
FACE = math.radians(float(job.get("face", 0.0)))
PLACED = bool(AT[0] or AT[1] or FACE)
if PLACED:
    _c, _s = math.cos(FACE), math.sin(FACE)
    for r in rows:
        for n in r:
            x, y = r[n][0], r[n][1]
            r[n][0], r[n][1] = _c * x - _s * y + AT[0], _s * x + _c * y + AT[1]
STEPPED = {}
if WALK:                                         # 足の着く所（足音と、絵を置くコマを決めるのに使う）と、足すべりの点検
    slip, at = 0.0, ""                           # カットに映る間だけを、カットごとに測る（カットの間で、doll の move で別の所へ移るのは、すべりではない）
    for c in job.get("cuts") or [{"name": "", "from": 0.0, "to": (F1 - F0) / FPS}]:
        for foot, a, b in WALK["G"].slip(max(0.0, c["from"]), min(c["to"], (F1 - F0) / FPS)):
            ks = [i for i in range(math.ceil(a * FPS - 1e-6), math.floor(b * FPS + 1e-6) + 1) if i < len(rows)]
            ps = [Vector(rows[i][("Left" if foot == "L" else "Right") + "ToeBase"][:2]) for i in ks]
            for i, p in zip(ks, ps):
                if (p - ps[0]).length > slip:
                    slip, at = (p - ps[0]).length, f"{c['name']} の {i / FPS - c['from']:.2f} 秒"
    say(f"着いている足のすべり（カットに映る間）: いちばん大きい所で {slip * 1000:.1f} mm" + (f"（{at}）" if at and slip >= 0.001 else ""))
    STEPPED = {"steps": {"spans": WALK["G"].spans, "contacts": WALK["G"].contacts}}
write_json({"fps": FPS, "f0": F0, "f1": F1, "joints": rows, **STEPPED}, os.path.join(OUT, "motion.json"))
A.location.z -= FLOOR
if PLACED:
    # 親の空の物で動かす。骨組みそのものに位置のキーがある動き（FBX で焼き込んだもの）は、matrix_world を変えてもコマを替えると戻る
    # （matrix_world を変えるだけだと、2 人目の人が 1 人目と同じ所に写ってしまう）
    E = bpy.data.objects.new("celkit_place", None)
    sc.collection.objects.link(E)
    E.location = (AT[0], AT[1], 0.0)
    E.rotation_euler = (0.0, 0.0, FACE)
    A.parent = E
    say(f"人を ({AT[0]}, {AT[1]}) に置き、{math.degrees(FACE):.1f} 度回した")
bpy.context.view_layer.update()

# 写す所: 床・床の線・光
col_doll, col_floor, col_line, col_bg = (0.58, 0.58, 0.6, 1), (0.86, 0.86, 0.84, 1), (0.72, 0.72, 0.7, 1), (0.94, 0.94, 0.92)
for m in MESHES:
    m.color = col_doll
FLOOR_ON = job.get("floor", True)       # "floor": false なら、床の板と線を置かない（場所の形 set で床を書くとき）
if FLOOR_ON:
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.001))
    bpy.context.object.color = col_floor
g = float(job.get("grid", 0.5)) if FLOOR_ON else 0
if WALK and FLOOR_ON:                            # 歩いて行く先まで、床と線をのばす。足の着く所に印を置く（左はむらさき、右はだいだい）
    lo, hi = ([fn(r["Hips"][a] for r in rows) for a in (0, 1)] for fn in (min, max))
    fl = bpy.context.object
    fl.scale = [1 + (hi[a] - lo[a]) / 40 for a in (0, 1)] + [1]
    fl.location = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, -0.001)
    span = [(math.floor((lo[a] - 6) / max(g, 0.1)), math.ceil((hi[a] + 6) / max(g, 0.1))) for a in (0, 1)]
    for a in (0, 1) if g > 0 else ():
        for i in range(*span[a]):
            b0, b1 = (v * g for v in span[1 - a])
            bpy.ops.mesh.primitive_cube_add(size=1, location=(i * g, (b0 + b1) / 2, 0) if a == 0 else ((b0 + b1) / 2, i * g, 0))
            bpy.context.object.scale = (0.006, b1 - b0, 0.0005) if a == 0 else (b1 - b0, 0.006, 0.0005)
            bpy.context.object.color = col_line if i else (0.55, 0.55, 0.53, 1)
    for c in WALK["G"].contacts:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.002, location=(*c["at"], 0.001))
        bpy.context.object.color = (0.70, 0.55, 0.88, 1) if c["foot"] == "L" else (0.98, 0.72, 0.36, 1)
elif g > 0:
    n = int(6 / g)
    for i in range(-n, n + 1):
        for ax in (0, 1):
            loc = (i * g, 0, 0) if ax == 0 else (0, i * g, 0)
            bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
            o = bpy.context.object
            o.scale = (0.006, 12, 0.0005) if ax == 0 else (12, 0.006, 0.0005)
            o.color = col_line if i else (0.55, 0.55, 0.53, 1)
sc.render.engine = "BLENDER_WORKBENCH"
sc.world = bpy.data.worlds.new("previz")
sc.world.color = col_bg[:3]
sh = sc.display.shading
sh.light, sh.color_type = "STUDIO", "OBJECT"
sh.use_world_space_lighting = True     # 光を世界に固定する（カメラを回しても、上から当たる。床が暗くならない）
sh.studiolight_rotate_z = math.radians(float(job.get("light_yaw", 30)))
sh.show_shadows, sh.show_cavity, sh.show_object_outline = True, True, True
sh.cavity_type = "WORLD"
sc.display.render_aa = "8"
sc.view_settings.view_transform = "Standard"   # AgX（4.x の既定）だと、明るい色が沈んで床が暗く写る
W, H = job["size"]
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = int(W), int(H), 100
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"

# 場所の形（job の "set"。"show_set": true のときだけ previz.py が渡す）を灰色の形で、人形と一緒に写す。
# 書き方は背景の previz_bg_blender.py と同じ（m。床が z = 0、人物は原点で正面が -y）。人形の絵で使うのは次の形:
#   box {"x","y","z"}、floor {"x","y","z"}、wall {"from","to","height" か "z": [z0, z1],"thick"}、
#   fence {"from","to","base","top","post"}（柱と横木だけ）、cylinder {"at": [x, y],"z": [z0, z1],"radius"} か {"from": [x,y,z],"to": [x,y,z],"radius"}、
#   sphere {"at": [x, y, z],"radius"}、person {"at": [x, y],"z": 足もと,"height"}（立っている人の目安）、
#   rope {"from": [x,y,z],"to": [x,y,z],"sag": たるみ,"beads": {"every": 間, "radius", "length", "color"}}（提灯の綱など）。
#   色は "color": "#rrggbb"。背景の絵だけに使う形（skyline・ground・card）は、ここでは写さない。
def hex_col(h, default=(0.75, 0.74, 0.72, 1)):
    if not h:
        return default
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, 1)


def solid(o, col):
    o.color = col
    return o


def cube(x, y, z, col):
    (x0, x1), (y0, y1), (z0, z1) = x, y, z
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.object
    o.scale = (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))
    return solid(o, col)


def rod(a, b, r, col, verts=12):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=d.length, vertices=verts, location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    return solid(o, col)


def build_set(items):
    n = 0
    for it in items:
        t = it.get("type")
        col = hex_col(it.get("color"))
        if t in ("box", "floor"):
            z = it.get("z", 0.0)
            zz = (z - 0.2, z) if t == "floor" and not isinstance(z, list) else z
            cube(it["x"], it["y"], zz, col)
        elif t == "wall":
            a, b = Vector((*it["from"], 0)), Vector((*it["to"], 0))
            z0, z1 = it.get("z", [0.0, float(it.get("height", 0.5))])
            o = cube((0, 1), (0, 1), (0, 1), col)
            o.location = ((a.x + b.x) / 2, (a.y + b.y) / 2, (z0 + z1) / 2)
            o.rotation_euler = (0, 0, math.atan2(b.y - a.y, b.x - a.x))
            o.scale = ((b - a).length, float(it.get("thick", 0.05)), z1 - z0)
        elif t == "fence":
            a, b = Vector((*it["from"], 0)), Vector((*it["to"], 0))
            base, top = float(it.get("base", 0.0)), float(it.get("top", 1.1))
            L = (b - a).length
            k = max(1, round(L / float(it.get("post", 1.0))))
            for i in range(k + 1):
                p = a + (b - a) * (i / k)
                cube((p.x - 0.03, p.x + 0.03), (p.y - 0.03, p.y + 0.03), (base, top + 0.03), col)
            for rz in it.get("rails", [top, (base + top) / 2]):
                rod(a + Vector((0, 0, rz)), b + Vector((0, 0, rz)), 0.022, col, verts=6)
        elif t == "cylinder":
            if "from" in it:
                rod(it["from"], it["to"], float(it.get("radius", 0.2)), col, verts=24)
            else:
                (x, y), (z0, z1) = it["at"], it["z"]
                rod((x, y, z0), (x, y, z1), float(it.get("radius", 0.5)), col, verts=24)
        elif t == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(radius=float(it.get("radius", 0.2)), location=it["at"], segments=16, ring_count=8)
            solid(bpy.context.object, col)
        elif t == "person":
            (x, y), z0, h = it["at"], float(it.get("z", 0.0)), float(it.get("height", 1.6))
            r = h * 0.11
            rod((x, y, z0), (x, y, z0 + h * 0.86), r, col, verts=10)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=h * 0.075, location=(x, y, z0 + h * 0.925), segments=12, ring_count=6)
            solid(bpy.context.object, col)
        elif t == "rope":
            a, b = Vector(it["from"]), Vector(it["to"])
            sag = float(it.get("sag", 0.0))
            pts = [a.lerp(b, i / 8) - Vector((0, 0, sag * 4 * (i / 8) * (1 - i / 8))) for i in range(9)]
            for p0, p1 in zip(pts, pts[1:]):
                rod(p0, p1, float(it.get("radius", 0.012)), col, verts=6)
            bd = it.get("beads")
            if bd:
                L = (b - a).length
                m = max(1, int(L / float(bd.get("every", 1.5))))
                bc = hex_col(bd.get("color"), col)
                for i in range(1, m + 1):
                    u = i / (m + 0.5)
                    p = a.lerp(b, u) - Vector((0, 0, sag * 4 * u * (1 - u)))
                    ln = float(bd.get("length", 0.3))
                    rod(p - Vector((0, 0, 0.02)), p - Vector((0, 0, 0.02 + ln)), float(bd.get("radius", 0.12)), bc, verts=12)
        else:
            continue
        n += 1
    return n


if job.get("set"):
    say(f"場所の形 {build_set(job['set'].get('items', []))} 個を写す")


# 手に持つ物（job の "props"）: 手の骨に付けた棒（ばち・傘の柄・バットなど）。
#   {"bone": "RightHand", "length": 0.40, "radius": 0.015, "grip": 0.23, "tilt": 35, "grip_at": 0.55, "palm": 0.30,
#    "color": "#d9b77a", "axis": ["RightHandPinky1", "RightHandIndex1"]}
#   棒は手のひらを斜めに通る（小指側の手のひらの付け根から、親指と人差し指の間へ抜ける）:
#   こぶしの並び（axis の 1 つ目から 2 つ目へ。小指の付け根 → 人差し指の付け根）から、指の向きへ tilt 度倒した向き。
#   tilt: 0 なら、こぶしの並びにまっすぐ通す（金づちを横に持った形になる）。
#   握る所（手のひらの真ん中）は、手首から指の向きへ手の骨の長さの grip_at、手のひらの側へ palm。
#   grip は、棒の後ろのはしから握る所までの、長さに対する割合（ばちは 0.23 で、親指と人差し指の支えが下から 3 分の 1）。
#   指は曲げない（動きの FBX の指のまま。握らせるなら動きの方で指を曲げる）。
#   say（何の棒か。英語）は、絵を描かせる文に使う（celkit/previz_keys.py の held_words）。ここには渡ってこない。
def add_props(props):
    sc.frame_set(F0)
    bpy.context.view_layer.update()
    for k, pr in enumerate(props):
        hb = bone(A, pr["bone"])
        if hb is None:
            say(f"注意: 手に持つ物の骨 {pr['bone']} がない")
            continue
        side = "Left" if pr["bone"].startswith("Left") else "Right"
        ax = pr.get("axis") or [f"{side}HandPinky1", f"{side}HandIndex1"]
        b0, b1 = bone(A, ax[0]), bone(A, ax[1])
        if b0 is None or b1 is None:
            say(f"注意: 手に持つ物の向きの骨 {ax} がない")
            continue
        Mw = A.matrix_world
        R0 = (Mw @ hb.bone.matrix_local).to_3x3().normalized()
        kr = (Mw @ b1.bone.head_local - Mw @ b0.bone.head_local).normalized()
        hl = (Mw @ hb.bone.tail_local - Mw @ hb.bone.head_local)
        fr = (hl - hl.dot(kr) * kr).normalized()
        nr = kr.cross(fr) if side == "Right" else fr.cross(kr)       # 手のひらの向き（Mixamo の左右の決まり）
        t = math.radians(float(pr.get("tilt", 35)))
        ar = (kr * math.cos(t) + fr * math.sin(t)).normalized()
        gr = float(pr.get("grip_at", 0.55)) * hl.length * fr + float(pr.get("palm", 0.30)) * hl.length * nr
        M = Mw @ hb.matrix
        D = M.to_3x3().normalized() @ R0.inverted()
        aa = (D @ ar).normalized()
        L = float(pr.get("length", 0.4))
        c = M.translation + D @ gr + (L / 2 - L * float(pr.get("grip", 0.23))) * aa
        o = rod(c - aa * L / 2, c + aa * L / 2, float(pr.get("radius", 0.015)), hex_col(pr.get("color"), (0.85, 0.72, 0.48, 1)))
        o.name = f"prop{k}_{pr['bone']}"
        o["celkit_prop"] = 1
        bpy.context.view_layer.update()
        mw = o.matrix_world.copy()
        o.parent, o.parent_type, o.parent_bone = A, "BONE", hb.name
        bpy.context.view_layer.update()
        o.matrix_world = mw


if job.get("props"):
    add_props(job["props"])

cd = bpy.data.cameras.new("previz")
cd.sensor_fit, cd.sensor_width = "HORIZONTAL", 36.0
CAM = bpy.data.objects.new("previz", cd)
sc.collection.objects.link(CAM)
sc.camera = CAM

HIPS = [Vector(r["Hips"]) for r in rows]


def hips_avg(f, win):
    i0, i1 = max(0, f - F0 - win), min(len(HIPS), f - F0 + win + 1)
    v = sum(HIPS[i0:i1], Vector()) / (i1 - i0)
    return Vector((v.x, v.y, 0))


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import previz_cam  # noqa: E402  カメラの決め方（背景の previz_bg_blender.py と同じもの）


def camera_at(c0, c1, u, f):
    """カメラの決め方は previz_cam.py。follow: true なら、見る所が腰の動き（前後 0.5 秒の平均）について行く。"""
    previz_cam.place(CAM, cd, c0, c1, u, hips_avg(f, FPS // 2) if c0.get("follow") else None)


def cut_span(cut):
    a = round(cut["from"] * FPS)
    return F0 + a, F0 + max(a + 1, round(cut["to"] * FPS))      # celkit/previz.py の shot_frames と同じ数え方（1 コマは写す）


def joints_px(w, h, ox=0.0, oy=0.0):
    js = {}
    for n, v in jpos().items():
        p = world_to_camera_view(sc, CAM, v)
        js[n] = [round(p.x * w - ox, 1), round((1 - p.y) * h - oy, 1), round(p.z, 3)]
    return js


# 原画の下絵（job の "keys"）: 人形を体の所ごとに色分けして、原画を置くコマだけを写す。
# 顔（はだ色）と頭の後ろ（こげ茶）で顔の向きが、右腕（赤）・左腕（青）・右脚（だいだい）・左脚（むらさき）で手足の左右が分かる。
# 絵の外に出る手足も切れないように、まわりを広げて写す（overscan。同じ焦点距離で枠だけ広げるので、絵の中の大きさは変わらない）。
PARTS = {"face": (0.95, 0.76, 0.62, 1), "hair": (0.30, 0.18, 0.12, 1), "body": (0.66, 0.66, 0.68, 1),
         "armR": (0.86, 0.14, 0.12, 1), "armL": (0.12, 0.32, 0.90, 1),
         "legR": (0.97, 0.55, 0.06, 1), "legL": (0.55, 0.22, 0.78, 1)}   # 左脚は緑にしない（描かせる絵の背景が緑）


def part_of(group):
    n = group.split(":")[-1]
    side = "R" if n.startswith("Right") else "L" if n.startswith("Left") else ""
    if side and "Shoulder" not in n and any(k in n for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky")):
        return "arm" + side
    if side and any(k in n for k in ("UpLeg", "Leg", "Foot", "Toe")):
        return "leg" + side
    if n in ("Head", "HeadTop_End") or "Eye" in n:
        return "head"
    return "face" if n == "Neck" else "body"


def color_parts():
    names = list(PARTS)
    mats = []
    for k in names:
        m = bpy.data.materials.new("part_" + k)
        m.diffuse_color = PARTS[k]
        mats.append(m)
    # 正面の向き: 動かす前（T ポーズ）の、かかとからつま先の向き
    foot, toe = bone(A, "LeftFoot"), bone(A, "LeftToe_End") or bone(A, "LeftToeBase")
    fwd = A.matrix_world.to_3x3() @ (A.data.bones[toe.name].head_local - A.data.bones[foot.name].head_local)
    fwd.z = 0
    fwd.normalize()
    heads = []
    for mo in MESHES:
        me = mo.data
        gname = {g.index: g.name for g in mo.vertex_groups}
        vpart = []
        for v in me.vertices:
            best = max(v.groups, key=lambda g: g.weight, default=None)
            vpart.append(part_of(gname.get(best.group, "")) if best is not None else "body")
        me.materials.clear()
        for m in mats:
            me.materials.append(m)
        for p in me.polygons:
            ps = [vpart[i] for i in p.vertices]
            part = max(set(ps), key=ps.count)
            p.material_index = names.index("hair" if part == "head" else part)
            if part == "head":
                heads.append((p, mo.matrix_world @ p.center))
    if heads:   # 頭の前（顔）をはだ色に。上と後ろは髪の色のまま
        cs = [c for _, c in heads]
        mid = sum(cs, Vector()) / len(cs)
        zs, fs = [c.z for c in cs], [(c - mid).dot(fwd) for c in cs]
        rz, rf = (max(zs) - min(zs)) / 2, max(abs(min(fs)), max(fs))
        for p, c in heads:
            d = c - mid
            if d.dot(fwd) > 0.12 * rf and -0.85 * rz < d.z < 0.3 * rz:
                p.material_index = names.index("face")
    sh.color_type = "MATERIAL"


if job.get("keys"):
    color_parts()
    sh.show_shadows = False
    if job.get("doll"):
        sh.use_world_space_lighting = False   # 光をカメラに付ける（カメラが人のまわりを回っても、顔のはだ色が暗く沈まない）
        sh.studiolight_rotate_z = 0.0
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in MESHES and not o.get("celkit_prop"):
            o.hide_render = True          # 床と床の線・場所の形は写さない（手に持つ物は写す）
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    m = float(job.get("overscan", 1.6))
    Wo, Ho = int(round(W * m / 2) * 2), int(round(H * m / 2) * 2)
    sc.render.resolution_x, sc.render.resolution_y = Wo, Ho
    cd.sensor_width = 36.0 * Wo / W
    ox, oy = (Wo - W) / 2, (Ho - H) / 2
    kd = os.path.join(OUT, job.get("keys_dir", "keys"))
    os.makedirs(kd, exist_ok=True)
    meta = {"size": [W, H], "over": [Wo, Ho], "offset": [ox, oy], "cuts": {}}
    for cut in job["cuts"]:
        idx = job["keys"].get(cut["name"])
        if not idx:
            continue
        fa, fb = cut_span(cut)
        rows = []
        for i in idx:
            f = fa + i
            sc.frame_set(mf(f))
            camera_at(cut["camera"], cut.get("to_camera"), previz_cam.move_u(cut, i, FPS), mf(f))
            # T.B.（tb）の枠のずれ shift は枠の横幅が 1。まわりを広げた枠では、同じ値でも Wo/W 倍ずれるので、元の枠の幅に直す
            # （直す前は、寄りの頭で人形が横 389 px・縦 277 px ずれて写り、描いた原画も太鼓の左に置かれた）
            cd.shift_x *= W / Wo
            cd.shift_y *= W / Wo
            # 直前 8 コマの頭の通り道（同じカメラで。ポニーテールなど、後から追う物をどちらへ流すかを決める）
            trail = []
            for k in range(-8, 1):
                sc.frame_set(mf(f + k))
                bpy.context.view_layer.update()
                trail.append(joints_px(Wo, Ho, ox, oy)["Head"][:2])
            sc.frame_set(mf(f))
            bpy.context.view_layer.update()
            # 胸の向き: 0 は正面がカメラを向く、+ はカメラが人物の左手の側にある（度）
            jw = jpos()
            fw = (jw["LeftArm"] - jw["RightArm"]).cross(Vector((0, 0, 1)))
            cv = CAM.location - jw["Hips"]
            fw.z = cv.z = 0
            facing = math.degrees(math.atan2(fw.cross(cv).z, fw.dot(cv))) if fw.length and cv.length else 0.0
            rows.append({"i": i, "f": mf(f), "t": round((mf(f) - F0) / FPS, 4), "j": joints_px(Wo, Ho, ox, oy),
                         "trail": trail, "facing": round(facing, 1), "shift": "frame"})   # shift: 枠のずれを直したあとの写し
            sc.render.filepath = os.path.join(kd, f"{cut['name']}_{i:04d}.png")
            bpy.ops.render.render(write_still=True)
        meta["cuts"][cut["name"]] = rows
        say(f"{cut['name']}: {job.get('what', '原画の下絵')} {len(rows)} 枚")
    kp = os.path.join(kd, "keys.json")
    if os.path.exists(kp):   # 写さなかったカットは前のまま残す（--only）
        old = json.load(open(kp, encoding="utf-8"))
        if old.get("over") == meta["over"]:
            meta["cuts"] = {**old.get("cuts", {}), **meta["cuts"]}
    write_json(meta, kp)

for cut in ([] if job.get("keys") else job["cuts"]):
    if job.get("only") and cut["name"] not in job["only"]:
        continue
    d = os.path.join(OUT, cut["name"])
    os.makedirs(d, exist_ok=True)
    for p in os.listdir(d):
        if p.endswith(".png"):
            os.remove(os.path.join(d, p))
    fa, fb = cut_span(cut)
    if fb > F1:
        say(f"{cut['name']} の終わり {cut['to']} 秒は動き（{(F1 - F0) / FPS:.2f} 秒）より長い。"
            + ("頭に戻ってくり返す（motion_loop）" if LOOP else "注意: 最後で止める（くり返す踊りなら previz に \"motion_loop\": true）"))
    frames = []
    for i, f in enumerate(range(fa, fb)):
        u = previz_cam.move_u(cut, i, FPS)
        sc.frame_set(mf(f))
        camera_at(cut["camera"], cut.get("to_camera"), u, mf(f))
        bpy.context.view_layer.update()
        js = joints_px(W, H)
        frames.append({"i": i, "f": mf(f), "t": round((mf(f) - F0) / FPS, 4), "j": js,
                       "cam": {"loc": [round(x, 3) for x in CAM.location], "lens": round(cd.lens, 2)}})
        sc.render.filepath = os.path.join(d, f"{i:04d}.png")
        bpy.ops.render.render(write_still=True)
    write_json({"name": cut["name"], "fps": FPS, "size": [W, H], "from": cut["from"], "to": cut["to"], "frames": frames},
               os.path.join(OUT, cut["name"] + ".json"))
    say(f"{cut['name']}: {len(frames)} コマ写した")
say("DONE")
