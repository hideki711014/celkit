# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 hii_studio_jp
# この台本は Blender の中で動き、Blender の Python の仕組み（bpy・mathutils）を使うため、GPL-3.0-or-later で配ります
# （全文は LICENSES/GPL-3.0-or-later.txt）。celkit のほかの所は MIT です。
# This script runs inside Blender and uses its Python API, so it is distributed under GPL-3.0-or-later
# (full text: LICENSES/GPL-3.0-or-later.txt). The rest of celkit is MIT.
"""プリビズのカメラの決め方（previz_blender.py と previz_bg_blender.py が同じものを使う。Blender の中で読む）。

カメラ（m・度）: yaw 0 は人物の正面、+ は人物の左手の側へ回る。dist は見る所からの水平の距離、
height はカメラの高さ（床から）、aim は見る所 [x, y, z]（人物の正面が -y）、lens は焦点距離（mm、横 36 mm の枠）、
roll は傾き（度）。to_camera があれば、カットの間に u（0〜1）でそこへ動く（はじめと終わりをゆるめる）。
oval（[1.2, 0.8] など）は、横長の部屋を回り込むときに、カメラの通り道を横（x）・奥行き（y）の倍率でつぶす。
カットに camera_until（動きの時刻、秒）があれば、その時刻で to_camera に着き、あとは止まる（カットをのばしても、前の所のカメラは変わらない）。
tb（撮影台の T.B.）: camera に "tb": {"from": [cx, cy, w]} を書くと、カメラの位置と向きは動かさず、枠だけを
はじめの枠（このカメラの枠の中の、まん中 cx, cy と横幅 w。枠の横幅が 1、まん中が 0、上が +）から枠いっぱいへ広げる。
1 枚の絵の上でカメラが引くのと同じ（絵は描いたカメラから映すので、ずれない）。枠の横幅とまん中は、ゆるめた割合でまっすぐ変える。
to_camera とは一緒に使わない。
"""
import math

from mathutils import Vector


def smooth(u):
    return u * u * (3 - 2 * u)


def move_u(cut, i, fps):
    """カットの i コマ目のカメラの動きの割合 u（0〜1）。camera_until があれば、そこで 1 になって止まる。"""
    fa = round(cut["from"] * fps)
    fb = round(cut.get("camera_until", cut["to"]) * fps)
    return min(1.0, i / max(1, fb - fa - 1))


def tb(c0, c1, u):
    """撮影台の T.B.（上の説明）。(lens にかける倍率, shift_x, shift_y) を返す。tb がなければ (1, 0, 0)。
    shift は Blender のカメラと同じ単位（枠の横幅が 1）"""
    T = c0.get("tb")
    if not T:
        return 1.0, 0.0, 0.0
    if c1:
        raise ValueError("camera の tb は to_camera と一緒に使えません（tb はカメラを動かさず、枠だけを広げる）")
    cx, cy, w = (float(x) for x in T["from"])
    s = smooth(u)
    cx, cy, w = cx * (1 - s), cy * (1 - s), w + (1 - w) * s
    return 1.0 / w, cx / w, cy / w


def pose(c0, c1, u, aim_add=None):
    """(位置, 回転のオイラー角, lens) を返す。aim_add は見る所に足す量（follow のときの腰の動き）。
    tb のあるカメラの lens は、そのコマの枠の lens（枠のずれは tb() の shift）"""
    def get(k, d):
        a = c0.get(k, d)
        b = c1.get(k, a) if c1 else a
        if isinstance(a, list):
            return [x + (y - x) * smooth(u) for x, y in zip(a, b)]
        return a + (b - a) * smooth(u)
    yaw, dist, h, lens, roll = (get("yaw", 0.0), get("dist", 5.0), get("height", 1.0), get("lens", 35.0), get("roll", 0.0))
    aim = Vector(get("aim", [0.0, 0.0, 1.0]))
    if aim_add is not None:
        aim += aim_add
    y = math.radians(yaw)
    ox, oy = get("oval", [1.0, 1.0])
    pos = aim + Vector((math.sin(y) * dist * ox, -math.cos(y) * dist * oy, 0))
    pos.z = h
    rot = (aim - pos).to_track_quat("-Z", "Y").to_euler()
    rot.rotate_axis("Z", math.radians(roll))
    return pos, rot, lens * tb(c0, c1, u)[0]


def place(cam, cd, c0, c1, u, aim_add=None):
    pos, rot, lens = pose(c0, c1, u, aim_add)
    cam.location = pos
    cam.rotation_euler = rot
    cd.lens = lens
    _, cd.shift_x, cd.shift_y = tb(c0, c1, u)   # tb のないカメラは 0（前のカットのずれを残さない）
