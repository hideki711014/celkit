"""プリビズのカメラに合う背景を作る（python -m celkit previz <場面> --bg）。

カメラが動くカット（寄り・回り込み）でも、床と足がずれないように、背景は 3D の形の上に貼った 1 枚の絵で動かす:
1. 場所の形（床・壁・金網・建物・遠くの町と山）を art.json の previz.set に箱で書く。
   `--bg` で、カットごとに「背景の絵を描かせるカメラ」（paint カメラ。カットの中のどのコマに写る所も入る）を決め、
   その形を色の箱で写す → src/previz/bg/<カット>_layout.png（下絵）と <カット>_layout_frames.png（はじめと終わりの枠）。
2. `--bg --nb3`（お金がかかる。1 枚 約 0.2 ドル）で、下絵を Nano Banana 3 に背景画として描き直させる（4K）。
   見本の絵（previz.bg.style）の色と描き方にそろえ、最初のカット（previz.bg.first）を先に描いて、ほかのカットに渡す。
   → src/draw/raw/bg_<カット>_4k.png と src/bg/<カット>.png。`--nb3 --dry` で渡す絵と文だけを src/draw/nb3/bg_<カット>/ に出す。
3. 描いた絵があれば `--bg` で、絵を paint カメラの位置から形の上に映し（映写機のように）、カットのカメラで 1 コマずつ写す
   → src/previz/bg/<カット>/0000.png …。描いた絵（原画・中割り）を重ねた下見 → src/previz/bg/bg_douga.mp4。

    "previz": {
      "set": {...},                              場所の形（書き方は celkit/tools/previz_bg_blender.py の先頭）
      "bg": {"style": "src/bg/concept/rooftop.png",   色と描き方の見本（なくてもよい）
             "say": "The place is ...",               場所の説明（英語。何が何か、時刻、光）
             "first": "c1", "size": "4K", "layout_size": [2720, 1530],
             "layers": {"c3": {"far": "src/split/bg_c3/far.png", "near": "src/split/bg_c3/near.png"}}}
    }
    layers: カメラが回り込むカットで、描いた物が形からはみ出して二重に見えるときは、その絵を celkit split で
    「空と遠く」（far）と「手前の物」（near、すき間は透明）に分けて書く。far は遠くの物と空に、near は形と板（set の "card"）に映す。
    大きく引くカットは、カメラに "tb"（撮影台の T.B.、celkit/tools/previz_cam.py）を書き、背景は 1 枚の絵の上で枠を広げる
   （カメラの位置ごとに描き分けた絵は、AI では一致しないので、町が途中で変わってしまう。今の AI に、引いて一致する絵は描けない）。
    paint: {"c4": {"u": 1.0, "over": 1.2168}} は、もう描いた絵の paint カメラを固定する（カットのカメラをあとで変えても、絵は描いたときのカメラから映す）。
    nest: {"c4": [{"u": 0.0, "until": 0.55}]} は、大きく動くカットの寄りの所だけを細かく描く絵（入れ子）。下絵は <カット>_n0_layout.png。
    入れ子の絵は外側の絵と中身が一致しないと、移る所で町が変わる。AI に描かせた絵どうしは一致しないので、大きく引くカットには使わず tb にする。
    描いた絵を src/bg/<カット>_n0.png に置くと、その paint カメラから見える所（奥行きで隠れていない所）だけにはめ込み、
    枠のふちをぼかす（"feather": 0.03）。カメラが until に近づくと、"fade"（u、0.15）の間に外側の絵へ移す。
    fg: {"c4": {"items": ["drum", "drum_stand"]}} は手前の層。背景（src/bg/<カット>.png）はその物を抜いた絵にし、物だけを緑の上に描いた
    src/bg/<カット>_fg_green.png（入れ子は <カット>_n0_fg_green.png）を置くと、緑を抜いて、その物の場所の形に映す。
    描いた形が場所の形と合わないと、はみ出た所は消え、足りない所には外側の絵が出る。コードで形を太らせたり、外側の絵を止めたり、
    絵と絵の間を動かして混ぜたりはしない（絵の食いちがいをコードでごまかさない）。合うように絵を描き直す。
    形の外の所と、受ける形どうしで隠れた所は透明（奥の背景が見える）。元の物は背景に写さない。
    "front": ["drum", "drum_stand"] を足すと、そのうち人物より手前に来る物だけを、透明度つきで別に写す
    （src/previz/bg/<カット>_front/0000.png …）。描いた絵は背景の写しと front の間に重なる（下見・仕上げとも）。
    金網や手すり（set の "fence"）も fg に書ける。カメラが動くと、柵とその向こうの景色はちがう速さで動くので、1 枚の絵に描くと、どちらかが二重に見える。
    ずれが大きいカットは、描かせる前に ⚠ で知らせる。fg に書くと、下絵が 2 枚（柵のない背景 <カット>_bg_layout.png と、1 色の地の上の柵だけ <カット>_fg_layout.png）になり、
    `--bg --nb3` は背景 → 柵の順に描かせる（--dry なら bg_<カット>/ と bg_<カット>_fg/ に出す。柵だけ描き直すなら --redo <カット>_fg）。
    地の色は緑。緑がかった物（柵の色を書かないときも）はマゼンタになり、置く名前も <カット>_fg_magenta.png に変わる（"ground": "green" か "magenta" で決めてもよい）。
    物が背景の絵に描いてあるだけのカット（カメラが止まっていて二重にならない）も、<カット>_fg_green.png と fg を書けば同じに分けられる
   （手とばちが太鼓の向こうに回るときなど）。
    カメラが止まったカットは "shape": "drawn" と書くと、front を場所の形で切らず、描いた切り抜き（<カット>_fg_green の形）のまま写す。
    描いた太鼓が場所の形より大きいと、形で切った front のふちが絵の面のまん中を通り、はみ出た所は背景の写しに残って人物の後ろに回る。
    ばちが面のふちの上を通ってから消え、太鼓を突き抜けたように見えた。
    絵は変えない（同じ絵の切り抜きを、描いたとおりのふちで手前に置くだけ）。
    分けたとき far の山・町が元の絵より低く描き直されたら、"far_shift": {"from": 0.70, "up": 0.082, "blend": 0.033}
   （絵の高さに対する割合。from より下を up だけ上げ、blend の幅でなめらかにつなぐ）で元の高さに戻す。

部屋を回り込むカメラ（previz.bg.rooms）: カメラが人のまわりを大きく回ると、1 枚の絵では描けない面が写る。
    部屋の絵を何枚かに分けて貼る（書き方は celkit/previz_room.py の先頭）。

パン用の大判（previz.bg.pans）: 1 か所から振るカメラ（パン・ティルト）は、
3D に映さず、セルと同じく「曲がったパースで描いた 1 枚の大判を、横・縦に流す」で作る。プリビズのカットでなくてもよい。
    "pans": {"c1": {"at": [x, y, z],            カメラの位置（場所の形と同じ m）
                    "lens": 35, "duration": 4.5, "density": 1.0,   絵の細かさ（画面の 1 px に絵の何 px）
                    "moves": [{"axis": "yaw", "from": 47, "to": 7, "t": [0.0, 3.6], "ease": "out", "ease_time": 0.6},
                              {"axis": "elev", "from": 0, "to": 8, "t": [3.3, 4.0], "ease": "inout"}],
                    "book": {"near": 4.5, "skip": 0.8, "speed": 1.3}}}
    yaw は向き（度。0 が +y、+ は左回り）、elev は見上げ（度）。ease: linear・out（終わりの ease_time 秒でゆるめる。
    はじめから一定の速さで動いている）・in・inout。book: カメラから near m の中の人を、手前の層（book）に分けて写し、
    speed 倍の速さで流す（手前ほど速い）。skip m より近い人は消す。
    → bg/<カット>_layout.png（大判の下絵）・_book_layout.png・_layout_frames.png（赤 = はじめ、青 = 終わり、灰 = 0.5 秒ごと）・
      _pano.json（大判の大きさ・角度）・_path.json（コマごとの枠の真ん中。大判の px）

背景は描いた 1 枚の絵のまま。3D の形は、絵をカメラの動きに合わせて運ぶだけ（隠れていた所が見えると、そこは手前の物の色が伸びる。
layout のときに「隠れていた所」の割合を出す）。
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import checks
from .previz import cam_moves, load_cfg, run_blender, shot_frames
from .util import Before, in_order, is_num, lacking, made_from, must_have, must_know, off_by, print_of, read_kept, save_image, save_made, tell_small, unmark, write_json

TOOL = Path(__file__).resolve().parent / "tools" / "previz_bg_blender.py"
GROUND = {"green": (0, 255, 0), "magenta": (255, 0, 255)}     # 分けて描く物の地の色（fg と、rooms の parts の "ground"）
SLIDE = 0.006     # 柵と、その奥の景色のずれを知らせる大きさ（画面の幅に対する割合。1920 px で 12 px）


def _sig(obj) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


class _Print(str):
    """絵の中身の印。was: 前の版の印（大きさと時刻。その前の版は、時刻が秒まで）"""
    was: tuple = ()


def _file_sig(p: Path) -> str:
    """絵が入れかわったかを見る印（中身）"""
    st = p.stat()
    s, ns = divmod(st.st_mtime_ns, 10 ** 9)
    out = _Print(print_of([p]))
    out.was = f"{st.st_size}-{s}.{ns:09d}", f"{st.st_size}-{s}"
    return out


def _same_file(saved: str, p: Path) -> bool:
    """控えの印 saved が、いまの絵 p のものか（前の版の形でもよい）"""
    now = _file_sig(p)
    return saved in (now, *now.was)


def _same_sig(saved, obj) -> bool:
    """控えの _sig が、いまの obj のものか。中の絵の印が前の版の形で作ってあれば、写し直さない"""
    def old(o, k):
        if isinstance(o, dict):
            return {a: old(b, k) for a, b in o.items()}
        return [old(b, k) for b in o] if isinstance(o, (list, tuple)) else o.was[k] if isinstance(o, _Print) else o
    return saved in (_sig(obj), _sig(old(obj, 0)), _sig(old(obj, 1)))


def tell_sun(cfg: dict, n: str, P: dict) -> str:
    """カット n の下絵で、日がどちらにあるかを出し、bg.say の左右と食い違えば知らせる → 渡す文に入れる英語（set.sun を書いていなければ空）。
    P: 下絵を写したカメラ（<カット>_paint.json）。左右はカットのカメラで変わるので、場所全部の説明の say に書くと、食い違いやすい"""
    from .previz_finish import sun_of, sun_said, sun_seen, sun_words
    if not P.get("rot"):
        return ""
    d, yaw = sun_seen(P["rot"], sun_of(cfg))
    jp, en = sun_words(d)
    wrote = bool((cfg.get("set") or {}).get("sun"))
    if wrote:
        print(f"  {n}: 日（set.sun）は、{jp}")
    for side in sorted(sun_said((cfg.get("bg") or {}).get("say") or "")):
        if not 10 <= (d if side == "right" else -d) <= 170:
            w = {"right": "右", "left": "左"}[side]
            to = abs(d) if 10 <= abs(d) <= 170 else 40
            back = f"日を本当に{w}へ置くなら、set.sun の azimuth を {round(yaw + 90 + (to if side == 'left' else -to)) % 360} くらいにします"
            print(f"  ⚠ {n}: bg.say は日を{w}と書いていますが、下絵の日は{jp}です。描いた背景の日だけが変わると、人物のふちの光と床の影（finish）が逆になります。"
                  f"say から左右の言葉を外してください（向きは、{'渡す文に自動で入ります' if wrote else 'set.sun を書けば、渡す文に自動で入ります'}）。{back}")
    return en if wrote else ""


APART = ("Some things of this place are painted separately on another layer and laid over this painting later: {what}. They are not in image 1. "
         "Do not paint them, even if the words above or another image show them; paint the scenery that is seen where they would stand, complete and unbroken. "
         "Their shadows on the floor and the walls in image 1 stay in the painting. ")
FRONT = ("Image 1 is a 3D layout of only these things on a flat pure {g} background (plain colored shapes): {what}. Repaint them as finished hand-painted "
         "background art for a hand-drawn Japanese TV anime (cel animation). LAYOUT: everything keeps exactly the same place, size, outline, camera "
         "angle and perspective as in image 1, so that the painting lies exactly on top of image 1. Do not zoom, do not crop, do not move the camera. "
         "Keep the background one flat pure {g} ({hex}) with no shadow, no gradient, no floor, no wall and no sky, and use no {g} on the things themselves. ")
GAPS = ("The fence is open: every gap between its posts, rails and wires shows the same flat pure {g}. "
        "Draw the wires as crisp, evenly spaced lines, as large as in image 1. ")


def fg_words(items: list, names) -> str:
    """分けて描く物を、渡す文に書く英語の言葉（柵は、金網か手すりか）"""
    out = []
    for nm in names:
        it = next((i for i in items if i.get("name") == nm), {})
        w = nm.replace("_", " ")
        if it.get("type") == "fence":
            w += " (a railing of posts and rails)" if not float(it.get("mesh", 0.1)) > 0 else " (a chain-link fence with its posts and rails)"
        out.append(w)
    return ", ".join(out)


def fg_ground(F: dict, items: list) -> str:
    """分けて描く物の地の色。書いていなければ、緑がかった物があるときだけマゼンタ"""
    if F.get("ground"):
        return F["ground"]
    for it in items:
        if it.get("name") in F.get("items", []):
            h = (it.get("color") or ("#4f7d5e" if it.get("type") == "fence" else "#cccccc")).lstrip("#")
            r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
            if g - max(r, b) > 12:
                return "magenta"
    return "green"


def fg_prompt(F: dict, items: list, has_back: bool, has_style: bool, light: str = "") -> str:
    g = fg_ground(F, items)
    k = {"g": g, "hex": "#%02X%02X%02X" % GROUND[g]}
    s = FRONT.format(what=fg_words(items, F["items"]), **k)
    if any(i.get("type") == "fence" and i.get("name") in F["items"] for i in items):
        s += GAPS.format(**k)
    if light:
        s += f"In image 1 the light comes {light}: paint the lit sides to match it. "
    if has_back:
        s += ("Image 2 is the finished painting of the rest of the same shot, which will lie behind. Match its light, its colors and its painting style; "
              "do not copy anything that is in it. ")
    elif has_style:
        s += ("Image 2 shows the look to follow: the colors, the light, the time of day and the hand-painted style. Use only its look; "
              "do not copy its composition or anything that is in it. ")
    if F.get("say"):
        s += F["say"].strip() + " "
    return s + "No people, no characters, no animals, no new objects, no text, no letters, no logos, no border, no frame."


def bg_prompt(B: dict, has_style: bool, has_first: bool, light: str = "", apart: str = "") -> str:
    n = 2
    s = ("Image 1 is a 3D layout render of one shot's background for a hand-drawn Japanese TV anime (cel animation). "
         "Repaint image 1 as the finished background painting of this shot. Keep the layout exactly: every object stays at the same "
         "position, size and perspective; keep the horizon, the floor joint lines, " + ("" if apart else "the fence posts and rails, ") + "the walls, the building "
         "edges and the far skyline exactly where they are in image 1, so the painting lines up with image 1 pixel for pixel. "
         "Keep the light of image 1: the same lit faces, shaded faces and cast shadows, warmed and softened like a painting. ")
    if light:
        s += f"In image 1 the light comes {light}: paint the brightest part of the sky, the lit sides and the shadows to match it. "
    if has_style:
        s += (f"Image {n} shows the look to follow: the colors, the light, the time of day and the hand-painted anime background style "
              "(soft brush texture, clean shapes, gentle color gradients). Use only its look; do not copy its composition, its camera, "
              "or any person in it. ")
        n += 1
    if has_first:
        s += (f"Image {n} is the finished painting of another shot of the same place. Keep the same design and colors of every object "
              "(walls, fence, floor, buildings, far town, hills, sky) so the shots cut together. ")
        n += 1
    if B.get("say"):
        s += B["say"].strip() + " "
    if apart:
        s += APART.format(what=apart)
    s += ("There are no people, characters or animals in the painting. No text, no letters, no signs with letters, no logos. "
          "Keep the middle of the floor plain and uncluttered (the characters will be added there later). "
          "Fill the whole picture edge to edge; no border, no frame.")
    return s


def _grad(im: Image.Image, w: int) -> tuple[np.ndarray, np.ndarray]:
    """絵を横 w px にして、1 画素ごとの、いちばん強い色の変わり目の向きと強さ（横・縦）"""
    import cv2
    g = cv2.GaussianBlur(np.asarray(im.convert("RGB").resize((w, round(w * im.height / im.width)), Image.BOX), np.float32), (0, 0), 1.2)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    k = np.hypot(gx, gy).argmax(2)[..., None]
    return np.take_along_axis(gx, k, 2)[..., 0], np.take_along_axis(gy, k, 2)[..., 0]


LINE = 12         # 下絵の線とみる、色の変わり目の強さ
SAME = 0.6        # 動かさないときの重なりが、いちばんよく重なる所の、この割合より小さければ、ずれている


def shift(a: Image.Image, b: Image.Image, w: int = 480, reach: float = 0.1) -> tuple[float, float] | None:
    """下絵 a と、描けた絵 b のずれ（a の px で。b が右・下にずれていれば正）。大きなずれがなければ (0, 0)、a の形が b に見つからなければ None。
    描いた絵には、下絵にない木・雲・模様がたくさん増えるので、絵どうしをじかには比べない。下絵の線の 1 本ずつについて、同じ所に、同じ向きの線が
    絵にもあるかを見て、縦横に絵の幅の reach まで動かしながら、いちばんよく重なる所を探す。
    細かさは a の幅の 1/480。木や柵のように、同じ形が並ぶ絵では、ずれの量を隣の形とまちがえることがある（だから、重ねた図も見る）"""
    h = round(w * a.height / a.width)

    def lines(im):
        import cv2
        gx, gy = _grad(im.resize((w, h), Image.BOX), w)
        m, t = np.hypot(gx, gy), 2 * np.arctan2(gy, gx)              # 2 倍の角度: 明るさの向きが逆（明→暗、暗→明）でも、同じ向きの線
        s = np.clip(m / (cv2.GaussianBlur(m, (0, 0), 12) + 4), 0, 2.5) / 2.5
        return s * np.cos(t), s * np.sin(t), s, m
    A, Bl = lines(a), lines(b)
    on = A[3] > LINE
    if not on.any():
        return None
    F = lambda q: np.fft.rfft2(q, (2 * h, 2 * w))
    fit = sum(np.fft.irfft2(np.conj(F(p * on)) * F(q), (2 * h, 2 * w)) for p, q in zip(A[:2], Bl[:2]))
    n = np.fft.irfft2(np.conj(F(on * 1.0)) * F(np.ones((h, w))), (2 * h, 2 * w))      # 動かしても絵の中にある、線の数
    r = round(reach * w)
    d = np.r_[0:r + 1, -r:0]
    s = fit[np.ix_(d, d)] / np.maximum(n[np.ix_(d, d)], on.sum() * 0.3)
    y, x = np.unravel_index(np.argmax(s), s.shape)
    top, usual = s[y, x], np.median(s)
    if top - usual < 0.08:
        return None
    if s[0, 0] - usual >= SAME * (top - usual):
        return 0.0, 0.0
    dy, dx = np.meshgrid(d, d, indexing="ij")                          # 柵の柱のように同じ形が並ぶと、いくつもの所で同じくらい重なる: いちばん近い所をとる
    y, x = np.unravel_index(np.argmin(np.where(s - usual >= 0.9 * (top - usual), np.hypot(dy, dx), np.inf)), s.shape)
    near = np.where(np.hypot(dy - d[y], dx - d[x]) <= 3, s, -np.inf)
    y, x = np.unravel_index(np.argmax(near), s.shape)
    return float(d[x]) * a.width / w, float(d[y]) * a.width / w


def lines_over(lay: Path, img: Path, dst: Path, w: int = 1600) -> None:
    """描いた絵を薄くした上に、下絵の線を赤で重ねた図"""
    with Image.open(lay) as a, Image.open(img) as b:
        gx, gy = _grad(a, w)
        im = np.asarray(b.convert("RGB").resize((w, gx.shape[0]), Image.LANCZOS), np.float32)
    k = np.clip((np.hypot(gx, gy)[..., None] - LINE) / 40, 0, 1)
    save_image(Image.fromarray(((im * 0.6 + 255 * 0.4) * (1 - k) + np.array([230, 30, 30], np.float32) * k).round().astype(np.uint8)), dst)


def compare(bgd: Path, n: str, img: Path, sigs: dict, cam: dict, usage: dict | None = None, lay: Path | None = None) -> None:
    """描けた絵 img を、下絵 <n>_layout.png（lay があれば、それ）と比べて、ずれと、重ねた図 <n>_paint_check.png を出す。
    Flow で描いて置いた絵も、置いたあとのはじめの 1 回で比べる（同じ絵なら、もう比べない）"""
    chk, pic, now = bgd / f"{n}_paint_check.json", bgd / f"{n}_paint_check.png", _file_sig(img)
    was = read_kept(chk)
    if was and not usage and ("img" not in was or _same_file(was["img"], img)):      # img のない控えは、前の版が描かせた絵のもの
        return
    lay = lay or bgd / f"{n}_layout.png"
    with Image.open(lay) as a, Image.open(img) as b:
        off, got, wide = off_by(b.size, a.size), shift(a, b), a.width
    lines_over(lay, img, pic)
    write_json(chk, {**({"usage": usage} if usage else {}), "shift_px": got and [round(v, 1) for v in got], **sigs, "paint_cam": paint_cam(cam), "img": now})
    if abs(off) > 0.02:
        print(f"  ⚠ {n}: 絵の縦横比が、下絵と {abs(off):.0%} 違います。形に合わせて映すと、絵がのびます。下絵と同じ縦横比で描き直してください")
    if got is None:
        print(f"  ⚠ {n}: 下絵の形が、描いた絵に見つかりません。別の構図で描かれていないか、重ねた図を見てください: {pic}")
    elif max(map(abs, got)) > wide * 0.006:
        side = "・".join(f"{w}へ {abs(v):.0f} px" for v, w in ((got[0], "右" if got[0] > 0 else "左"), (got[1], "下" if got[1] > 0 else "上")) if abs(v) > wide * 0.003)
        print(f"  ⚠ {n}: 描いた絵が、下絵から {side} ほどずれています（下絵 {wide} px 幅で）。人の足が床からずれます。重ねた図（赤 = 下絵の線）を見て、ずれていれば描き直してください: {pic}")
    else:
        print(f"  {n}: 描いた絵は、下絵とだいたい合っています。細かい所は、重ねた図（赤 = 下絵の線）で見てください: {pic}")


def frames_overlay(lay: Path, P: dict, dst: Path) -> None:
    im = Image.open(lay).convert("RGB")
    d = ImageDraw.Draw(im)
    for k, F in enumerate(P.get("frames", [])):
        pts = {tuple(p[0]): (p[1] * im.width, p[2] * im.height) for p in F["pts"]}
        ring = [(a, 0) for a in range(17)] + [(16, b) for b in range(10)] + [(a, 9) for a in range(16, -1, -1)] + [(0, b) for b in range(9, -1, -1)]
        line = [pts[q] for q in ring if q in pts]
        d.line(line, fill=(255, 40, 40) if k == 0 else (40, 90, 255), width=max(3, im.width // 600))
    im.save(dst)


def compose_near(orig: Path, layer: Path) -> Image.Image:
    """手前の層: 透けない所（透明度 255）は元の 4K の絵の色、ふちと透ける所は層の色。透明度は層のもの"""
    o = Image.open(orig).convert("RGB")
    L = Image.open(layer).convert("RGBA")
    if L.size != o.size:
        L = L.convert("RGBa").resize(o.size, Image.LANCZOS).convert("RGBA")
    a = np.asarray(L).copy()
    full = a[..., 3] >= 250
    a[..., :3][full] = np.asarray(o)[full]
    return Image.fromarray(a, "RGBA")


def compose_far(far: Path, dst: Path, sh: dict) -> None:
    """奥の層の下の方（山・町）を上へずらす（split で山が低く描き直されたとき）。
    sh: {"from": 0.70, "up": 0.082, "blend": 0.033}（絵の高さに対する割合）。from より上はそのまま、from から blend の間でなめらかにつなぐ"""
    a = np.asarray(Image.open(far).convert("RGB")).astype(np.float32)
    H = a.shape[0]
    y0, dy, bl = round(sh["from"] * H), round(sh["up"] * H), max(1, round(sh.get("blend", 0.03) * H))
    src = np.minimum(np.arange(H) + dy, H - 1)
    shifted = a[src]
    w = np.clip((np.arange(H) - y0) / bl, 0, 1)[:, None, None]
    out = (a * (1 - w) + shifted * w).round().astype(np.uint8)
    if dst.exists() and np.array_equal(np.asarray(Image.open(dst).convert("RGB")), out):
        return   # 同じ中身なら書き直さない（書き直すと時刻が変わって、背景を毎回写し直してしまう）
    save_image(Image.fromarray(out), dst)


def douga_seq(cfg: dict, out: Path, cuts=None) -> dict:
    """カットごとの、描いた絵（原画と中割り）の並び: {カット: [(カットの中のコマ, 絵の名前), …]}（コマの順）。cuts があれば、そのカットだけ"""
    from .previz_between import gaps_of
    from .previz_keys import load_key_sheets
    step = (cfg.get("inbetween") or {}).get("step", 3)
    key_sheets = load_key_sheets(cfg, out, cuts)
    seq = {}
    for c in cfg["cuts"]:
        S_ = key_sheets.get(c["name"])
        if S_:
            seq.setdefault(c["name"], set()).update((x["i"], x["name"]) for x in S_["cells"])
    if key_sheets:
        for G in gaps_of(cfg, key_sheets, step):
            seq.setdefault(G["cut"], set()).update({(i, f"{G['cut']}f{i:03d}") for i in G["ib"]})
    return {k: sorted(v) for k, v in seq.items()}


def fg_drawn(bg_dir: Path, name: str) -> Path | None:
    """1 色の地の上に描いた、手前の層の絵 src/bg/<name>_fg_green（か _fg_magenta）.png / .jpg"""
    return next((p for g in GROUND for ext in (".png", ".jpg") if (p := bg_dir / f"{name}_fg_{g}{ext}").exists()), None)


def fg_image(bg_dir: Path, name: str) -> Path | None:
    """手前の層の絵 src/bg/<name>_fg.png（透明度つき）。1 色の地の上に描いた絵（fg_drawn）があれば、地を抜いて作る"""
    out, src = bg_dir / f"{name}_fg.png", fg_drawn(bg_dir, name)
    if src and not made_from(out, [src]):
        from .greenkey import key_ground, to_rgba
        g = src.stem.rsplit("_", 1)[1]
        fg, a = key_ground(np.asarray(Image.open(src).convert("RGB")), g)
        before = Before(bg_dir.parents[1])
        save_made(to_rgba(fg, a), out, [src], before)
        print(f"  {name}: {'緑' if g == 'green' else 'マゼンタ'}を抜いた（残した所 {a.mean() * 100:.1f}%）→ {out.name}")
    return out if out.exists() else None


def tell_fences(n: str, slides: dict, W: int, layered: bool, apart, painted: bool, named) -> None:
    """カメラが動くと、柵と、その奥の景色がずれて動くカットで、分けて描くようにすすめる（描かせる前に）"""
    bad = {k: v for k, v in (slides or {}).items() if v >= W * SLIDE and k not in apart}
    if not bad or layered:
        return
    ks = list(bad)
    print(f"  ⚠ {n}: カメラが動くと、柵（{'・'.join(ks)}）の向こうの景色が、柵に対して 最大 {max(bad.values()):.0f} px ずれて動きます。1 枚の絵に一緒に描くと、"
          "柵や景色が二重に見えます。")
    bare = [k for k in ks if k not in named]
    if bare:
        print(f"    set.items の柵（{'・'.join(bare)}）に \"name\" を付けてください（どの柵かを、fg に名前で書きます）")
    line = json.dumps({n: {"items": ks}}, ensure_ascii=False)
    print(f"    previz.bg に \"fg\": {line} を書くと、「柵のない背景」と「柵だけ」の 2 枚を頼む形になり、別々に動きます"
          + ("（もう描いた絵を使うなら、celkit split で 2 層に分けて、bg の layers に書きます）" if painted else ""))


def drawn_front(fg_png: Path, P: dict, cut: dict, W: int, H: int, plate_png: Path, out: Path) -> None:
    """カメラが止まったカットの手前の層を、描いた切り抜きのまま写す（場所の形で切らない。fg の "shape": "drawn"）。
    paint カメラはカットのカメラの写る広さを over 倍にしたもの（まん中は同じ）なので、絵 → 画面は、縮めてまん中に置くだけ。
    合っているかは、切り抜きの色と背景の写し（同じ絵を Blender で映したもの）の色の差で確かめる"""
    if cut.get("to_camera") or (cut.get("camera") or {}).get("tb"):
        raise SystemExit(f"{cut['name']}: fg の \"shape\": \"drawn\" は、カメラが止まったカットだけ（to_camera・tb がある）")
    im = Image.open(fg_png).convert("RGBA")
    Wp, Hp = im.size
    s = W * float(P.get("over", 1.0)) / Wp
    tx, ty = (W - s * Wp) / 2, (H - s * Hp) / 2
    fr = im.resize((W, H), Image.LANCZOS, box=(-tx / s, -ty / s, (W - tx) / s, (H - ty) / s))   # 透明度をかけてから縮める
    a = np.asarray(fr, np.float32)
    pl = np.asarray(Image.open(plate_png).convert("RGB"), np.float32)
    m = a[..., 3] > 254
    d = float(np.abs(a[..., :3][m] - pl[m]).mean()) if m.any() else 999.0
    if d > 6:
        raise SystemExit(f"{cut['name']}: 描いた切り抜きが背景の写しと合わない（色の差 {d:.1f}/255）。paint カメラが止まったカメラと同じか確かめる")
    out.parent.mkdir(parents=True, exist_ok=True)
    fr.save(out)
    print(f"  {cut['name']}: 手前の層を描いた切り抜きのまま写した（絵 → 画面 {s:.5f} 倍、背景の写しとの色の差 {d:.1f}/255）→ {out}")


def plate_files(bgd: Path, cut: dict, fps: int, front: bool = False) -> list[Path]:
    """背景の写しに要るコマの全部（カメラが止まったカットは 0000.png の 1 枚）。front: 人物より手前の物の写し（<カット>_front）も"""
    n = shot_frames(cut, fps) if cam_moves(cut) else 1
    return [bgd / d / f"{i:04d}.png" for d in [cut["name"]] + [f"{cut['name']}_front"] * front for i in range(n)]


def need_plates(bgd: Path, cfg: dict, cuts: list[dict]) -> None:
    """重ねる前に、背景の写しが全部のコマでそろっているかを確かめる（欠けたまま重ねると、そのコマだけ背景が止まって見える・手前の物が消える）"""
    B, fps = cfg.get("bg") or {}, int(cfg.get("fps", 24))

    def front(n):
        for R in (B.get("rooms") or {}).values():
            if n in R["cuts"]:
                return any(P.get("front") for P in (R.get("parts") or {}).values())
        F = (B.get("fg") or {}).get(n) or {}
        return bool(F.get("front")) and not (B.get("layers") or {}).get(n) and (bgd.parents[1] / "bg" / f"{n}_fg.png").exists()
    must_have([p for c in cuts for p in plate_files(bgd, c, fps, front(c["name"]) or (bgd / f"{c['name']}_front").is_dir())],
              "背景の写し", "先に python -m celkit previz <場面> --bg を動かしてください（足りないカットだけ、写し直します）")


def plate_path(bgd: Path, cut: str, i: int) -> Path | None:
    """背景の写しの i コマ目（カメラが止まったカットは 0000.png の 1 枚。カットより長く見せるときは、最後のコマ）"""
    d = bgd / cut
    p = d / f"{i:04d}.png"
    if p.exists():
        return p
    ps = sorted(d.glob("*.png")) if d.exists() else []
    if ps and ps[-1].stem > p.stem:
        must_have([p], "背景の写し", "先に python -m celkit previz <場面> --bg を動かしてください")
    return ps[-1] if ps else None


def front_path(bgd: Path, cut: str, i: int) -> Path | None:
    """人物より手前に来る物（previz.bg.fg の "front"）の i コマ目。透明度つき。なければ None"""
    return plate_path(bgd, f"{cut}_front", i)


def _ease(kind: str, x: float, T: float, e: float) -> float:
    """0〜1 の進み。x は動きの中の秒、T は動きの長さ、e はゆるめる秒（out・in）"""
    x = min(max(x, 0.0), T)
    if kind == "linear" or T <= 0:
        return x / T if T > 0 else 1.0
    if kind == "inout":
        import math
        return (1 - math.cos(math.pi * x / T)) / 2
    e = min(max(e, 1e-6), T)
    v = 1.0 / (T - e / 2)
    if kind == "out":   # 一定の速さ → 終わりの e 秒でゆるめて止まる
        if x <= T - e:
            return v * x
        s_ = x - (T - e)
        return v * (T - e) + v * (s_ - s_ * s_ / (2 * e))
    if kind == "in":    # はじめの e 秒で速さに乗り、あとは一定
        if x <= e:
            return v * x * x / (2 * e)
        return v * (e / 2 + (x - e))
    raise SystemExit(f"pans の ease がわからない: {kind}")


def pan_value(P: dict, axis: str, t: float) -> float:
    ms = [m for m in P.get("moves", []) if m["axis"] == axis]
    if not ms:
        return 0.0
    v = ms[0]["from"]
    for m in ms:
        t0, t1 = m["t"]
        if t >= t0:
            v = m["from"] + (m["to"] - m["from"]) * _ease(m.get("ease", "linear"), t - t0, t1 - t0, float(m.get("ease_time", 0.5)))
    return v


def check_pans(pans, fps: int) -> None:
    """パン用の大判（pans）の書き間違いを、写す前に知らせる"""
    if not isinstance(pans, dict) or not all(isinstance(P, dict) for P in pans.values()):
        raise SystemExit('previz.bg の pans は、{"c1": {"at": [0, -2, 1.5], "lens": 35, "duration": 4, "moves": [...]}} のように、名前ごとに { } で書いてください')
    checks.file_names(pans, "previz.bg の pans", "大判の名前")
    place = lambda v: isinstance(v, list) and len(v) == 3 and all(is_num(x) for x in v)
    for name, P in pans.items():
        def must(key, good, how, at="", D=P):
            if not good:
                raise SystemExit(f"previz.bg の pans の {name}: {at}{key} は、{how}（いまは {json.dumps(D[key], ensure_ascii=False) if key in D else '書いてありません'}）")
        follow = P.get("kind") == "follow"
        must("kind", P.get("kind") in (None, "follow"), '横に動くカメラなら "follow"。1 か所から振るカメラなら書きません')
        for key in ("from", "to") if follow else ("at",):
            must(key, place(P.get(key)), "カメラの位置を [x, y, z]（m）で書いてください")
        must("lens", is_num(P.get("lens", 35)) and P.get("lens", 35) > 0, "レンズの mm を、0 より大きい数で書いてください")
        must("duration", is_num(P.get("duration", 4)) and round(P.get("duration", 4) * fps) >= 1, "秒を、1 コマより長い数で書いてください")
        must("density", is_num(P.get("density", 1)) and P.get("density", 1) > 0, "画面の 1 px に絵の何 px かを、0 より大きい数で書いてください")
        must("margin", is_num(P.get("margin", 0)) and P.get("margin", 0) >= 0, "まわりの余白を、0 以上の数（0.03 = 3 %）で書いてください")
        axes = ("travel", "elev") if follow else ("yaw", "elev")
        for m in P["moves"] if isinstance(P.get("moves"), list) else [] if "moves" not in P else [None]:
            t = m.get("t") if isinstance(m, dict) else None
            must("moves", isinstance(m, dict) and m.get("axis") in axes and is_num(m.get("from")) and is_num(m.get("to")) and isinstance(t, list) and len(t) == 2
                 and all(is_num(x) for x in t) and t[0] <= t[1] and m.get("ease", "linear") in ("linear", "out", "in", "inout") and is_num(m.get("ease_time", 0.5)),
                 f'[{{"axis": "{axes[0]}", "from": 0, "to": 1, "t": [0, 2], "ease": "out"}}, ...] のように書いてください。axis は {" か ".join(axes)}、t は [はじめ, 終わり] の秒、ease は linear・out・in・inout')
            must("moves", m["axis"] != "elev" or max(abs(m["from"]), abs(m["to"])) <= 80, "elev（見上げ）を -80〜80 度で書いてください（真上に近いほど、大判がはてしなく高くなる）")
        if follow:
            must("to", P["from"] != P["to"], "from と別の位置にしてください（カメラが動く道）")
            must("yaw", is_num(P.get("yaw", 90)), "見る向きを、数（度）で書いてください")
            names = [L.get("name") if isinstance(L, dict) else None for L in P["layers"]] if isinstance(P.get("layers"), list) else []
            must("layers", names and all(isinstance(n, str) and n for n in names) and len(set(names)) == len(names),
                 '奥から順に [{"name": "far", "types": [...]}, ...] のように、1 層ごとに別の name を付けて書いてください')
            ws, some = P.get("ws", 64), lambda v, ok: v is None or isinstance(v, list) and all(ok(x) for x in v)
            text = lambda v: isinstance(v, str) and v != ""
            must("ws", type(ws) is int and ws > 0, "写す帯の幅（px）を、0 より大きい整数で書いてください")
            must("extra", some(P.get("extra"), lambda v: isinstance(v, dict) and text(v.get("type"))), 'この層にだけ足す物を、set の items と同じ [{"type": "box", ...}, ...] の並びで書いてください')
            for L in P["layers"]:
                def lay(key, good, how):
                    must(key, L.get(key) is None or good(L[key]), how, f"層 {L['name']} の ", L)
                lay("depth", lambda v: isinstance(v, list) and len(v) == 2 and all(map(is_num, v)) and v[0] < v[1], "この層に入れる物の奥行きを、[近い m, 遠い m] で書いてください")
                lay("ref", lambda v: is_num(v) and v > 0, "この層を流す速さを決める奥行き（m）を、0 より大きい数で書いてください")
                lay("shift", is_num, "写すときだけ奥へ置く長さ（m）を、数で書いてください")
                lay("max_len", lambda v: is_num(v) and v >= ws, f"絵の長さの上限（px）を、帯の幅 ws（{ws}）以上の数で書いてください")
                lay("loop_until", is_num, "くり返しをやめる所（道のはじめからの m）を、数で書いてください")
                lay("mode", lambda v: v in ("sweep", "cards"), "sweep（帯を並べる）か cards（物ごとに写す）です")
                for key, how in (("types", '物の種類を ["box", "floor"]'), ("names", '物の名前の頭を ["house_"]')):
                    lay(key, lambda v: some(v, text), f"{how} のような並びで書いてください")
                lay("card_groups", lambda v: some(v, lambda g: isinstance(g, list) and all(map(text, g))), 'ひとまとめに写す物の名前の頭を [["yagura_", "drum"], ...] のように書いてください')
        else:
            K = P.get("book") or {}
            must("book", isinstance(K, dict), '{"near": 4.5, "speed": 1.3} のように書いてください')
            for key, good, how in (("near", lambda v: v > 0, "手前の層に分ける人までの距離（m）を、0 より大きい数"), ("skip", lambda v: v >= 0, "消す人までの距離（m）を、0 以上の数"),
                                   ("speed", lambda v: v > 0, "流す速さの倍率を、0 より大きい数（1.3 で、奥の 1.3 倍）")):
                must(key, K.get(key) is None or is_num(K[key]) and good(K[key]), f"{how}で書いてください", "book の ", K)


def run_pans(scene: Path, cfg: dict, B: dict, bgd: Path, base: dict) -> None:
    """パン用の大判の下絵を写し、2D のカメラの道（枠）を重ねる"""
    import math
    W, H = cfg.get("size", [1920, 1080])
    fps = int(cfg.get("fps", 24))
    pans = B.get("pans") or {}
    if not pans:
        return
    for name, P in pans.items():
        if P.get("kind") == "follow":
            run_follow(name, P, cfg, base["set"].get("items", []), bgd, base)
    pans = {k: v for k, v in pans.items() if v.get("kind") != "follow"}
    todo, done = {}, {}
    for name, P in pans.items():
        f = float(P.get("lens", 35)) / 36.0 * W            # 1 rad あたりの画面の px
        d = float(P.get("density", 1.0))
        n = round(float(P.get("duration", 4.0)) * fps)
        ts = [i / fps for i in range(n)]
        yaws = [pan_value(P, "yaw", t) for t in ts]
        els = [pan_value(P, "elev", t) for t in ts]
        mg = float(P.get("margin", 0.03))
        hw = math.degrees(0.5 * W / f * (1 + 2 * mg))
        l0, l1 = min(yaws) - hw, max(yaws) + hw
        hh = 0.5 * H / f * (1 + 2 * mg)
        h0 = math.tan(math.radians(min(els))) - hh
        h1 = math.tan(math.radians(max(els))) + hh
        size = [round(d * f * math.radians(l1 - l0)), round(d * f * (h1 - h0))]
        info = {"lon": [l0, l1], "h": [h0, h1], "size": size, "density": d, "lens": P.get("lens", 35), "at": P["at"]}
        # 枠の真ん中（大判の px）。大きい yaw ほど左
        path = [{"t": round(t, 4), "x": round((l1 - y) / (l1 - l0) * size[0], 2),
                 "y": round((h1 - math.tan(math.radians(e))) / (h1 - h0) * size[1], 2)} for t, y, e in zip(ts, yaws, els)]
        sp = [math.hypot(b["x"] - a["x"], b["y"] - a["y"]) / d for a, b in zip(path, path[1:])]
        info["speed_px_per_frame_max"] = round(max(sp), 1) if sp else 0
        write_json(bgd / f"{name}_pano.json", info)
        write_json(bgd / f"{name}_path.json", {"frame": [W * d, H * d], "book_speed": (P.get("book") or {}).get("speed", 1.0), "path": path})
        sig = _sig({"set": base["set"], "pan": P, "info": info})
        sp, lay = bgd / f"{name}_pano_sig.txt", f"{name}_layout.png"
        old, *made = sp.read_text(encoding="utf-8", errors="replace").split("\n") if sp.exists() else [""]     # 1 行目が印、2 行目から、写した絵の名前（前の版にはない）
        if old != sig or lacking(bgd / f for f in made or [lay]):
            todo[name] = P
            unmark(sp)                                 # 写しているとちゅうで止まったら、次に写し直す
            unmark(bgd / f"{name}_book_layout.png")    # 手前の人をやめたときに、前の層を重ねない
            done[name] = sig
        print(f"  {name}（パン用の大判）: {size[0]}×{size[1]} px（画面の 1 px に絵 {d:g} px）。横 {l1 - l0:.1f}°・見上げ "
              f"{min(els):.1f}〜{max(els):.1f}°。いちばん速い所 {info['speed_px_per_frame_max']} px/コマ（画面で）")
    if todo:
        print(f"[previz --bg] パン用の大判を写す（{', '.join(todo)}、Cycles）")
        run_blender({**base, "mode": "pano", "out": str(bgd), "only": None, "pans": todo}, bgd, "job_bg_pano.json", TOOL)
        for name, sig in done.items():
            must_have([bgd / f"{name}_layout.png"], f"{name} の大判の下絵")
            made = [f for f in (f"{name}_layout.png", f"{name}_book_layout.png") if (bgd / f).exists()]
            (bgd / f"{name}_pano_sig.txt").write_text("\n".join([sig, *made]), encoding="utf-8")
    for name in pans:
        im = Image.open(bgd / f"{name}_layout.png").convert("RGB")
        bk = bgd / f"{name}_book_layout.png"
        if bk.exists():
            im.paste(Image.open(bk).convert("RGBA"), (0, 0), Image.open(bk).convert("RGBA"))
        dr = ImageDraw.Draw(im)
        pj = read_kept(bgd / f"{name}_path.json", "もう一度動かしてください", need=("frame", "path"))
        fw, fh = pj["frame"]
        pts = pj["path"]
        lw = max(3, im.width // 700)
        for k in list(range(0, len(pts), max(1, fps // 2))) + [len(pts) - 1]:
            q = pts[k]
            col = (255, 40, 40) if k == 0 else (40, 90, 255) if k == len(pts) - 1 else (150, 150, 150)
            dr.rectangle([q["x"] - fw / 2, q["y"] - fh / 2, q["x"] + fw / 2, q["y"] + fh / 2], outline=col,
                         width=lw if col != (150, 150, 150) else max(1, lw // 2))
        dr.line([(q["x"], q["y"]) for q in pts], fill=(255, 220, 0), width=lw)
        im.save(bgd / f"{name}_layout_frames.png")


def _pts(it: dict) -> list:
    """場所の形の 1 つの、だいたいの点（奥行きと横の位置を測る）"""
    import itertools
    t = it["type"]
    if t in ("box", "floor"):
        z = it.get("z", 0.0)
        zz = z if isinstance(z, list) else [z - 0.2, z]
        return [list(c) for c in itertools.product(it["x"], it["y"], zz)]
    if t == "person":
        (x, y), z0, h = it["at"], float(it.get("z", 0.0)), float(it.get("height", 1.6))
        return [[x + dx, y + dy, z0 + dz] for dx in (-0.3, 0.3) for dy in (-0.3, 0.3) for dz in (0, h)]
    if t == "cylinder":
        r = float(it.get("radius", 0.2))
        if "from" in it:
            return [[a + o, b + o2, c] for a, b, c in (it["from"], it["to"]) for o in (-r, r) for o2 in (-r, r)]
        (x, y), (z0, z1) = it["at"], it["z"]
        return [[x + dx, y + dy, z] for dx in (-r, r) for dy in (-r, r) for z in (z0, z1)]
    if t == "rope":
        a, b = it["from"], it["to"]
        m = [(a[i] + b[i]) / 2 for i in range(3)]
        m[2] -= float(it.get("sag", 0))
        return [list(a), list(b), m]
    if t in ("wall", "fence"):
        zz = it.get("z") or [float(it.get("base", 0.0)), float(it.get("top", it.get("height", 1.0)))]
        return [[*q, z] for q in (it["from"], it["to"]) for z in zz]
    return []


def layer_lacks(ld: Path, L: dict) -> list[Path]:
    """横に流す層 L の絵をつなぐのに要る物（帯の全部、または 物ごとの板と、その一覧）のうち、足りない物"""
    if L["mode"] == "sweep":
        return lacking(ld / f"col_{k:05d}.png" for k in L["cols"])
    info = read_kept(ld / "cards.json", kind=list)
    if len(info) != len(L["groups"]):
        return [ld / "cards.json"]
    return lacking(ld / f"card_{g:04d}.png" for g, inf in enumerate(info) if inf is not None)      # null は、画面に写らない物


def run_follow(name: str, P: dict, cfg: dict, items: list, bgd: Path, base: dict) -> None:
    """横に動くカメラ（Follow）: 層ごとの大判を写し、流した下見の動画を作る"""
    import math
    W, H = cfg.get("size", [1920, 1080])
    fps = int(cfg.get("fps", 24))
    dens = float(P.get("density", 1.0))
    f = float(P.get("lens", 35)) / 36.0 * W
    fd = f * dens
    A, B_ = np.array(P["from"], float), np.array(P["to"], float)
    Ltot = float(np.linalg.norm(B_ - A))
    u = (B_ - A) / Ltot
    y = math.radians(P.get("yaw", 90))
    d = np.array([-math.sin(y), math.cos(y), 0.0])
    n = round(float(P.get("duration", 4.0)) * fps)
    ts = [i / fps for i in range(n)]
    trav = [pan_value(P, "travel", t) * Ltot for t in ts]
    els = [pan_value(P, "elev", t) for t in ts]
    mg = float(P.get("margin", 0.03))
    hh = 0.5 * H / f * (1 + 2 * mg)
    h0, h1 = math.tan(math.radians(min(els))) - hh, math.tan(math.radians(max(els))) + hh
    ht = round((h1 - h0) * fd)
    ws = P.get("ws", 64)
    margin = round(mg * W * dens)
    x0 = margin + W * dens / 2                      # 動き始めの枠の真ん中（層の絵の px）
    extra = P.get("extra") or []
    allit = list(items) + list(extra)
    layers, used = [], set()
    for L in P["layers"]:
        ids, depth_of, lat = [], {}, {}
        dlo, dhi = L.get("depth") or [0.5, 1e9]
        for k, it in enumerate(allit):
            if k in used or it.get("cel"):
                continue
            if L.get("types") and it["type"] not in L["types"]:
                continue
            nm = it.get("name", "")
            if L.get("names") and not any(nm.startswith(q) for q in L["names"]):
                continue
            if it["type"] in ("skyline", "ground"):
                ids.append(k)
                continue
            pts = np.array(_pts(it), float)
            if not len(pts):
                continue
            dd = (pts - A) @ d
            if dd.min() < 0.3 and it["type"] != "floor":
                continue
            c = float(np.median(dd))
            if not (dlo <= c <= dhi):
                continue
            ids.append(k)
            depth_of[k] = c
            lat[k] = ((pts - A) @ u)
        if not ids:
            print(f"  {name}: 層 {L['name']} に入る物がない")
            continue
        used |= set(ids)
        shift = float(L.get("shift") or 0.0)    # cards の層を、写すときだけ shift m 奥へ置く（レイアウトのうそ。やぐらを遠くに見せる）
        ref = float(L.get("ref") or (np.median([depth_of[k] for k in ids if k in depth_of]) + shift))
        if ref <= 0:
            raise SystemExit(f"previz.bg の pans の {name}: 層 {L['name']} を流す奥行きが {ref:.1f} m になります。shift を大きくするか、ref（0 より大きい m）を書いてください")
        length = round(2 * margin + W * dens + max(trav) * fd / ref)
        loop = None
        most = int(L.get("max_len") or 9000)
        if length > most:
            loop = most // ws * ws
        mode = L.get("mode") or ("cards" if any(allit[k]["type"] == "person" for k in ids) or L.get("card_groups") else "sweep")
        lay = {"name": L["name"], "items": ids, "ref": ref, "sky": bool(L.get("sky")), "mode": mode, "length": loop or length,
               "loop": loop, "shift": shift, "until": L.get("loop_until")}
        if mode == "sweep":
            ncol = math.ceil((loop or length) / ws)
            cols = []
            for kk in range(ncol):
                s_ = ((kk + 0.5) * ws - x0) * ref / fd
                if L.get("sky") or any(k not in lat for k in ids):   # 空・地面のような果てのない物は全部の帯
                    cols.append(kk)
                    continue
                for k in ids:
                    if k not in lat:
                        continue
                    pad = (ws / 2 + W * dens / 2) / fd * max(depth_of[k], 1.0)
                    if lat[k].min() - pad <= s_ <= lat[k].max() + pad:
                        cols.append(kk)
                        break
            lay["cols"] = cols
        else:
            groups = []
            for g in L.get("card_groups") or []:
                gi = [k for k in ids if any(allit[k].get("name", "").startswith(q) for q in g)]
                if gi:
                    groups.append(gi)
            ing = {k for g in groups for k in g}
            groups += [[k] for k in ids if k not in ing]
            lay["groups"] = groups
            lay["centers"] = [float(np.mean(np.concatenate([lat[k] for k in g]))) for g in groups]
        layers.append(lay)
    # 重ねる順は layers に書いた順（奥から）。地面のように速さと前後が合わない層があるので、奥行きでは並べない
    job = {"from": list(A), "to": list(B_), "yaw": P.get("yaw", 90), "lens": P.get("lens", 35), "fd": fd, "ht": ht, "h": [h0, h1],
           "ws": ws, "x0": x0, "layers": layers, "extra": extra}
    # 層ごとに、変わった層だけ写し直す（層を写すときは、ほかの層の物を消すので、影も層の中の物だけで決まる）
    cam = {k: v for k, v in job.items() if k not in ("layers", "extra")}
    sigs = {L_["name"]: _sig({"items": [allit[k] for k in L_["items"]], "layer": L_, "cam": cam,
                              "kinds": {k: base["set"].get(k) for k in base["set"] if k != "items"}}) for L_ in layers}
    sp = bgd / f"{name}_follow_sig.json"
    old = read_kept(sp)
    todo = [L_ for L_ in layers if old.get(L_["name"]) != sigs[L_["name"]] or layer_lacks(bgd / f"{name}_{L_['name']}", L_)]
    if todo:
        write_json(sp, {k: v for k, v in old.items() if k not in {L_["name"] for L_ in todo}})   # とちゅうで止まったら、写しかけた層は次に写し直す
        print(f"[previz --bg] 横に動くカメラの層を写す（{name}、{len(todo)} / {len(layers)} 層: {'・'.join(L_['name'] for L_ in todo)}）")
        run_blender({**base, "mode": "follow", "out": str(bgd), "only": None, "follows": {name: {**job, "layers": todo}}},
                    bgd, "job_bg_follow.json", TOOL)
        lost = {L_["name"]: q for L_ in layers if (q := layer_lacks(bgd / f"{name}_{L_['name']}", L_))}
        write_json(sp, {k: v for k, v in sigs.items() if k not in lost})
        if lost:                                       # 欠けたままつなぐと、背景に穴のあいた動画ができる
            raise SystemExit(f"{name}: 層の絵が足りないので、つなぎません（{'、'.join(f'{k} の {q[0].name}' + (f' など {len(q)} 枚' if len(q) > 1 else '') for k, q in lost.items())}）。"
                             "前の動画はそのままです。もう一度動かすと、足りない層だけを写し直します")
    # 層の絵をつなぐ
    plan = {"frame": [W * dens, H * dens], "fps": fps, "x0": x0, "h": [h0, h1], "fd": fd,
            "travel": trav, "elev": els, "layers": []}
    for L in layers:
        ld = bgd / f"{name}_{L['name']}"
        im = Image.new("RGBA", (L["length"], ht), (0, 0, 0, 0))
        if L["mode"] == "sweep":
            for k in L["cols"]:
                im.alpha_composite(Image.open(ld / f"col_{k:05d}.png").convert("RGBA"), (k * ws, 0))
        else:
            info = read_kept(ld / "cards.json", "もう一度動かしてください", kind=list)
            for gi, (inf, r) in enumerate(zip(info, L["centers"])):
                if inf is None:
                    continue
                card = Image.open(ld / f"card_{gi:04d}.png").convert("RGBA")
                xl = x0 + r * fd / L["ref"] + inf["left_screen"]
                xs = [xl]
                if L["loop"]:
                    xl %= L["loop"]
                    xs = [xl, xl - L["loop"], xl + L["loop"]]
                for xx in xs:
                    if xx + card.width > 0 and xx < im.width:
                        tmp = Image.new("RGBA", im.size, (0, 0, 0, 0))
                        tmp.paste(card, (round(xx), 0))
                        im = Image.alpha_composite(im, tmp)
        out = bgd / f"{name}_layer_{L['name']}.png"
        save_image(im, out)
        sp_ = max(abs(b - a) for a, b in zip(trav, trav[1:])) * fd / L["ref"] / dens if len(trav) > 1 else 0
        plan["layers"].append({"name": L["name"], "file": out.name, "ref": round(L["ref"], 2), "length": L["length"],
                               "loop": L["loop"], "until": L.get("until"), "speed_px_per_frame_max": round(sp_, 1), "mode": L["mode"]})
        print(f"  {name}: 層 {L['name']:8s} 奥行き {L['ref']:6.1f} m  絵 {L['length']}×{ht}{'（くり返し）' if L['loop'] else ''}  "
              f"いちばん速い所 {sp_:.0f} px/コマ")
    write_json(bgd / f"{name}_follow.json", plan)
    follow_preview(name, bgd, plan)


def follow_preview(name: str, bgd: Path, plan: dict, scale: float = 0.5, shutter: float = 0.5, sub: int = 5) -> None:
    """層を流した下見（ブレつき）→ bg/<カット>_follow.mp4"""
    from .render import write_movie
    fr_dir = bgd / f"{name}_follow_frames"
    fr_dir.mkdir(exist_ok=True)
    for q in fr_dir.glob("*.png"):
        q.unlink()
    for i, acc in enumerate(follow_frames(bgd, plan, scale, shutter, sub)):
        Image.fromarray((np.clip(acc, 0, 1) * 255).astype(np.uint8)).save(fr_dir / f"{i:04d}.png")
    mp4 = bgd / f"{name}_follow.mp4"
    write_movie(["-framerate", plan["fps"], "-i", fr_dir / "%04d.png", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "20"], mp4)
    print(f"  {name}: 層を流した下見 → {mp4}")


def push_at(push: dict | None, t: float) -> float:
    """寄り（push）の、t コマ目（小数も可）にカメラが前へ出た m。keys = [[コマ, m], ...] の間を ease の累乗でつなぐ
    （ease 1 = 等速、1 より大きい = だんだん速く、1 より小さい = だんだん遅く）"""
    if not push:
        return 0.0
    ks = push["keys"]
    if t <= ks[0][0]:
        return float(ks[0][1])
    for (f0, d0), (f1, d1) in zip(ks, ks[1:]):
        if t <= f1:
            u = (t - f0) / max(1e-6, f1 - f0)
            return float(d0 + (d1 - d0) * u ** float(push.get("ease", 1.0)))
    return float(ks[-1][1])


def push_start(push: dict | None, shutter: float = 0.5) -> int | None:
    """寄りで絵が変わる最初のコマ（ブレの後ろ半分が寄りにかかるコマ）。寄らないなら None"""
    if not push:
        return None
    return next((i for i in range(int(push["keys"][-1][0]) + 2) if push_at(push, i + 0.5 * shutter) > 0), None)


def follow_frames(bgd: Path, plan: dict, scale: float = 0.5, shutter: float = 0.5, sub: int = 5, start: int = 0,
                  push: dict | None = None):
    """層を流したコマ（ブレつき、色は 0〜1 の float）を 1 コマずつ返す。scale 1 で層の絵の大きさのまま（撮影と編集の --edit が使う）。
    start から先のコマだけを作って返す（途中まで作ったコマの続きから）。

    push: {"at": [x, y], "keys": [[コマ, m], ...], "ease": 1.8}。
    カメラが画面の at（1920×1080 の px）を通る線にそって前へ m 出る。奥行き ref m の層は ref / (ref − m) 倍に、at を中心に大きくなる
    （近い層ほど大きく広がる、多層の寄り）。寄るコマだけ、層に <名>@2x.png（同じ絵を 2 倍の細かさで置いたもの）が
    あればそれから写す（寄ってもぼけない）。寄らないコマは前と同じ写し方（前に作ったコマはそのまま使える）"""
    import math
    import cv2
    fw, fh = plan["frame"]
    fd, (h0, h1), x0 = plan["fd"], plan["h"], plan["x0"]
    trav, els = plan["travel"], plan["elev"]
    ow, oh = round(fw * scale), round(fh * scale)
    ims = []
    for L in plan["layers"]:                      # はじめから小さくして重ねる（速さのため）
        im = Image.open(bgd / L["file"]).convert("RGBA")
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
        ims.append((L, np.asarray(im).astype(np.float32) / 255.0))
    hi = {}                                       # 寄りに使う細かい層（uint8 のまま、q 倍）
    if push:
        for L in plan["layers"]:
            f1 = bgd / L["file"]
            f2 = f1.with_name(f1.stem + "@2x.png")
            if f2.exists():
                im = Image.open(f2).convert("RGBA")
                hi[L["name"]] = (np.ascontiguousarray(np.asarray(im)), 2.0)
            else:
                im = Image.open(bgd / L["file"]).convert("RGBA")
                hi[L["name"]] = (np.ascontiguousarray(np.asarray(im)), 1.0)
    pax, pay = ((push["at"][0] * scale, push["at"][1] * scale) if push else (0.0, 0.0))
    fw, fh, fd, x0 = ow, oh, fd * scale, x0 * scale
    uu = np.arange(round(fw), dtype=np.float32)
    vv = np.arange(round(fh), dtype=np.float32)

    def at(i, frac):
        j = min(max(i + frac, 0), len(trav) - 1)
        j0 = int(math.floor(j))
        j1 = min(j0 + 1, len(trav) - 1)
        w = j - j0
        return trav[j0] * (1 - w) + trav[j1] * w, els[j0] * (1 - w) + els[j1] * w

    for i in range(start, len(trav)):
        acc = np.zeros((round(fh), round(fw), 3), np.float32)
        for sidx in range(sub):
            frac = (sidx / max(1, sub - 1) - 0.5) * shutter
            s_, e_ = at(i, frac)
            yc = (h1 - math.tan(math.radians(e_))) * fd
            img = np.zeros((round(fh), round(fw), 3), np.float32)
            dz = push_at(push, min(max(i + frac, 0), len(trav) - 1)) if push else 0.0
            if dz > 0:
                for L, _a in ims:
                    if L["ref"] - dz < 0.5:          # カメラが追いこした層（本の層など）は写さない
                        continue
                    k = L["ref"] / (L["ref"] - dz)
                    xc = x0 + s_ * fd / L["ref"]
                    xl, yt = xc - fw / 2, yc - fh / 2
                    arr, q = hi[L["name"]]
                    un = xl + pax + (uu - pax) / k            # 寄る前の画面の位置 → 層の位置（1 倍の px）
                    vn = yt + pay + (vv - pay) / k
                    cx = (un / scale + 0.5) * q - 0.5          # q 倍の層の画素（画素の中心をそろえる）
                    cy = (vn / scale + 0.5) * q - 0.5
                    if L["loop"]:
                        cx = np.mod(cx, arr.shape[1])
                    mx = np.broadcast_to(cx[None, :], (len(vv), len(uu))).astype(np.float32)
                    my = np.broadcast_to(cy[:, None], (len(vv), len(uu))).astype(np.float32)
                    # 小さくなる所はないので、q 倍の層をそのまま 1 点ずつ拾う（q 2 で寄り 1 倍なら 2×2 の平均になる）
                    crop = cv2.remap(arr, mx, my, cv2.INTER_LINEAR,
                                     borderMode=cv2.BORDER_WRAP if L["loop"] else cv2.BORDER_REPLICATE).astype(np.float32) / 255.0
                    al = crop[..., 3:4]
                    if L.get("until") is not None:
                        al = al * ((un - x0) * L["ref"] / fd <= L["until"])[None, :, None]
                    img = img * (1 - al) + crop[..., :3] * al
                acc += img
                continue
            for L, a in ims:
                xc = x0 + s_ * fd / L["ref"]
                xl, yt = int(round(xc - fw / 2)), int(round(yc - fh / 2))
                un = np.arange(xl, xl + round(fw))
                if L["loop"]:
                    cols = un % a.shape[1]
                else:
                    cols = np.clip(un, 0, a.shape[1] - 1)
                rows = np.clip(np.arange(yt, yt + round(fh)), 0, a.shape[0] - 1)
                crop = a[rows][:, cols]
                al = crop[..., 3:4]
                if L.get("until") is not None:      # くり返しの層は、道の until m から先は空にする（通りが終わって広場に出る）
                    al = al * ((un - x0) * L["ref"] / fd <= L["until"])[None, :, None]
                img = img * (1 - al) + crop[..., :3] * al
            acc += img
        acc /= sub
        yield acc


def paint_cam(P: dict) -> dict:
    """描いた背景の向き・広さを決めるもの（paint カメラ）。これと場所の形が同じなら、描いた背景はそのまま使える"""
    return {k: P.get(k) for k in ("loc", "rot", "lens", "over", "sensor", "size")}


PLATES_VER = 13   # 手前の層の映し方を変えたら上げる（12: コードのごまかしを外した。13: 受ける形を 1 mm 外に出す）（写しを作り直す。手前の層のあるカットだけ）


def paint_up(P: dict, w: int, size: list, skip=()) -> float:
    """paint カメラ P から描いた絵（横 w px）を、画面で何倍に引きのばすか。はじめと終わりのコマの、大きい方（skip: 数えないコマの番号）。
    P の frames は、画面のふちの点（横 16・縦 9 に分けた目）が、絵のどこ（0〜1）に来るか"""
    W, H = size
    out = 0.0
    for k, f in enumerate(P["frames"]):
        at = {tuple(q): (x * w, y * w * H / W) for q, x, y in f["pts"]}
        gaps = sorted(((x2 - x) ** 2 + (y2 - y) ** 2) ** 0.5 for (a, b), (x, y) in at.items() for x2, y2 in [at.get((a + 1, b), (None, None))] if x2 is not None)
        if k not in skip and gaps and gaps[len(gaps) // 2] > 0:
            out = max(out, W / 16 / gaps[len(gaps) // 2])
    return out


def run(scene: Path, only=None, redo=None, nb3: bool = False, dry: bool = False, jobs: int = 2) -> None:
    down = {"why": None}                               # Nano Banana 3 が使えなかったわけ（部屋の絵で使えなければ、ほかのカットの絵も頼まない）
    make(scene, only, redo, nb3, dry, jobs, down)
    if down["why"]:                                    # 描けた絵は、映して写してある
        from .nb3 import stop
        stop(down["why"])


def make(scene: Path, only, redo, nb3: bool, dry: bool, jobs: int, down: dict) -> None:
    scene = Path(scene)
    art = scene / "art"
    cfg = load_cfg(scene, bg=True)
    S = cfg.get("set")
    if not S:
        raise SystemExit("art.json の previz に \"set\"（場所の形）がありません（書き方は celkit/tools/previz_bg_blender.py の先頭）")
    B = cfg.get("bg") or {}
    out = art / "src" / "previz"
    bgd = out / "bg"
    bgd.mkdir(parents=True, exist_ok=True)
    fps = int(cfg.get("fps", 24))
    W, H = cfg.get("size", [1920, 1080])
    lsize = B.get("layout_size", [2720, round(2720 * H / W)])
    pans = B.get("pans") or {}
    check_pans(pans, fps)
    known = list(dict.fromkeys([c["name"] for c in cfg.get("cuts") or []] + list(pans)))
    must_know(only, known, what="previz の cuts と bg の pans ")
    rooms = list(B.get("rooms") or {})                 # 部屋の絵の名前（<部屋>_<絵>）は、部屋の絵を数えたあとで確かめる（previz_room）
    must_know([n for n in redo or [] if not any(n.startswith(f"{r}_") for r in rooms)],
              [*known, *(f"{n}_fg" for n in B.get("fg") or {}), *(f"{r}_<絵>" for r in rooms)], "--redo", "背景の名前")
    B = {**B, "pans": {k: v for k, v in pans.items() if not only or k in only}}
    same = [c["name"] for c in cfg.get("cuts") or [] if c["name"] in pans]
    if same:                                           # 同じ名前だと、下絵 <名前>_layout.png を互いに上書きする
        print(f"  {'・'.join(same)}: pans に同じ名前の大判があるので、背景は大判のほうで作る（このカットの下絵は写さない）")
    cuts = [c for c in cfg.get("cuts") or [] if c["name"] not in pans]
    cfg = {**cfg, "cuts": cuts}
    names = [c["name"] for c in cuts if not only or c["name"] in only]
    base = {"fps": fps, "size": [W, H], "cuts": cuts, "set": S, "motion": str(out / "motion.json"),
            "motion_loop": bool(cfg.get("motion_loop")), "margins": B.get("margins", {}), "nest": B.get("nest", {}),
            "paint": B.get("paint", {})}   # paint: もう描いた絵の paint カメラを固定する（{カット: {"u", "over"}}）
    if B.get("rooms"):   # 部屋を回り込むカット（部屋の絵を何枚かに分けて貼る）は previz_room が作る。残りのカットだけを、ここで作る
        from . import previz_room
        mine = previz_room.run(scene, cfg, base, bgd, only=only, redo=redo, nb3=nb3, dry=dry, jobs=jobs, down=down)
        cuts = [c for c in cuts if c["name"] not in mine]
        names = [n for n in names if n not in mine]
        cfg = {**cfg, "cuts": cuts}
        base = {**base, "cuts": cuts}

    if not names:                                      # パン用の大判だけ（部屋を回り込むカットは、上で作った）
        return run_pans(scene, cfg, B, bgd, base)

    # 1. 下絵（形か カメラが変わったら、全部のカットを写し直す）
    cards = [i for i in S.get("items", []) if i.get("type") == "card"]   # 板は下絵に写らないので、下絵の印に入れない
    shape = {"set": {**S, "items": [i for i in S.get("items", []) if i.get("type") != "card"]}, "size": [W, H], "layout_size": lsize}
    nest_shape = {c: [{k: v for k, v in x.items() if k in ("u", "from", "until", "max_over")} for x in L] for c, L in B.get("nest", {}).items()}
    items = [i for i in S.get("items", []) if not i.get("cel")]
    fences = [i.get("name") for i in items if i.get("type") == "fence"]
    layered = B.get("layers") or {}
    FG = {c["name"]: F for c in cuts if (F := (B.get("fg") or {}).get(c["name"])) and F.get("items") and not layered.get(c["name"])}
    for n, F in FG.items():
        lost = [x for x in F["items"] if x not in [i.get("name") for i in [*items, *F.get("extra", [])]]]
        if lost and n in names:
            print(f"  ⚠ {n}: fg の items の {'・'.join(lost)} は、set.items に、その name の物がありません（写りません）")
        if F.get("ground", "green") not in GROUND:
            raise SystemExit(f"{n}: fg の \"ground\" は green か magenta です")
    apart = {n: v for n, F in FG.items() if (v := [x for x in F["items"] if x in fences])}      # 別の絵に描く柵。背景の絵には、柵の奥まで入れる
    plan = {**shape, "cuts": cuts, "margins": B.get("margins", {}), "nest": nest_shape, **({"paint": B["paint"]} if B.get("paint") else {})}
    psig = _sig(plan)
    lsig = _sig({**plan, "apart": apart}) if apart else psig
    ssig = _sig(shape)   # 場所の形だけの印（描いた背景が古いかは、これと paint カメラで決める。カットを足しても古くならない）
    meta_p = bgd / "layout.json"
    meta = read_kept(meta_p, need=("sig", "cuts"))
    keys = [c["name"] for c in cuts] + [f"{c['name']}_n{k}" for c in cuts for k in range(len(B.get("nest", {}).get(c["name"], [])))]
    if meta.get("sig") != lsig or lacking(bgd / f"{n}_layout.png" for n in keys) or fences and "fences" not in meta:
        print(f"[previz --bg] 場所の形を Blender に組んで、カットごとの下絵を写す（{len(cuts)} カット）")
        unmark(meta_p)                                 # 写しているとちゅうで止まったら、次に写し直す
        run_blender({**base, "mode": "layout", "out": str(bgd), "only": None, "layout_size": lsize, "fences_apart": apart}, bgd, "job_bg_layout.json", TOOL)
        must_have([bgd / f"{n}_layout.png" for n in keys], "カットの下絵")
        meta = {"sig": lsig, "cuts": {n: read_kept(bgd / f"{n}_paint.json", "もう一度動かしてください", need=("over", "frames")) for n in keys},
                "fences": read_kept(bgd / "fences.json")}
        write_json(meta_p, meta)
        for n in keys:
            frames_overlay(bgd / f"{n}_layout.png", meta["cuts"][n], bgd / f"{n}_layout_frames.png")
        print(f"  下絵 → {bgd}\\<カット>_layout.png（枠つき: _layout_frames.png、赤 = はじめ、青 = 終わり）")
    run_pans(scene, cfg, B, bgd, base)
    light = {}
    for n in names:
        P = meta["cuts"][n]
        light[n] = tell_sun(cfg, n, P)
        if P.get("hidden_max", 0) > 0.002:
            print(f"  {n}: カメラが動くと、paint カメラから隠れていた所が 最大 {P['hidden_max'] * 100:.1f}% 見える（手前の物の色が伸びる）")

    # 2. 描かせる
    raw_dir = art / "src" / "draw" / "raw"
    bg_dir = art / "src" / "bg"
    bg_dir.mkdir(parents=True, exist_ok=True)
    for n in names:
        tell_fences(n, (meta.get("fences") or {}).get(n), W, n in layered, apart.get(n, []), (bg_dir / f"{n}.png").exists(), fences)

    def undrawn(n):                                    # 分けて描く物（fg）の絵が、まだない
        return n in FG and not fg_drawn(bg_dir, n) and not (bg_dir / f"{n}_fg.png").exists()

    # 分けて描くカットの下絵（その物を抜いた背景 <カット>_bg_layout.png と、その物だけを 1 色の地に置いた <カット>_fg_layout.png）
    sigs = {n: _sig([meta["cuts"][n], shape, F["items"], F.get("keep"), fg_ground(F, items)]) for n, F in FG.items()}
    split = {n: (bgd / f"{n}_bg_layout.png", bgd / f"{n}_fg_layout.png") for n in FG}
    was_apart = meta.get("apart") or {}
    want = [n for n in names if n in FG and (undrawn(n) or not (bg_dir / f"{n}.png").exists() or {n, f"{n}_fg"} & set(redo or []))
            and (was_apart.get(n) != sigs[n] or lacking(split[n]))]
    if want:
        print(f"[previz --bg] 分けて描く下絵を写す（{', '.join(want)}）")
        run_blender({**base, "mode": "apart", "out": str(bgd), "only": None, "layout_size": lsize,
                     "apart": {n: {"cam": meta["cuts"][n], "items": FG[n]["items"], "keep": FG[n].get("keep", [])} for n in want}}, bgd, "job_bg_apart.json", TOOL)
        for n in want:
            must_have([split[n][0], bgd / f"{n}_fg_alpha.png"], "分けて描く下絵")
            with Image.open(bgd / f"{n}_fg_alpha.png") as im:
                flat = Image.new("RGBA", im.size, (*GROUND[fg_ground(FG[n], items)], 255))
                save_image(Image.alpha_composite(flat, im.convert("RGBA")).convert("RGB"), split[n][1])
            was_apart = {**was_apart, n: sigs[n]}
            print(f"  {n}: {'・'.join(FG[n]['items'])}のない背景 → {split[n][0]}、それだけの下絵 → {split[n][1]}")
        meta = {**meta, "apart": was_apart}
        write_json(meta_p, meta)

    def lay_of(n):                                     # 背景の絵 n を比べる下絵
        return split[n][0] if n in FG and was_apart.get(n) == sigs[n] and not lacking(split[n]) else None
    style = (art / B["style"]) if B.get("style") else None
    if style is not None and not style.exists():
        raise SystemExit(f"見本の絵がありません: {style}")
    first = B.get("first", cuts[0]["name"])
    if nb3 or dry:
        from . import nb3 as NB
        raw_dir.mkdir(parents=True, exist_ok=True)
        todo = [n for n in names if redo and n in redo or not (raw_dir / f"bg_{n}_4k.png").exists()]
        fgs = [n for n in names if undrawn(n) or redo and f"{n}_fg" in redo]
        if not todo and not fgs:
            print("  描いた背景はもうある（描き直すときは --redo カット）")
        total, before = 0.0, Before(art)

        def hand(kd, ims, prompt):                     # 渡す絵と文を置く（--dry）
            kd.mkdir(parents=True, exist_ok=True)
            for i, im in enumerate(ims, 1):
                im.save(kd / f"image{i}.png")
            (kd / "prompt.txt").write_text(prompt, encoding="utf-8")

        def paint_fg(n):                               # 分けて描く物だけを、1 色の地に描かせる
            if down["why"]:
                return
            F, back = FG[n], bg_dir / f"{n}.png"
            what, to = "・".join(F["items"]), bg_dir / f"{n}_fg_{fg_ground(F, items)}.png"
            look = back if back.exists() else style
            ims = [Image.open(split[n][1]).convert("RGB")] + ([Image.open(look).convert("RGB")] if look is not None else [])
            prompt = fg_prompt(F, items, look == back, look is not None, light[n])
            if dry:
                kd = art / "src" / "draw" / "nb3" / f"bg_{n}_fg"
                hand(kd, ims, prompt)
                print(f"  {n}: {what}だけの絵に渡す絵 {len(ims)} 枚と文 → {kd}（{in_order(kd)}）")
                print(f"    描けたら {to} に置いて、もう一度 --bg（地の色は抜いて、別々に動かします）")
                if look != back:
                    print(f"    先に、{what}のない背景を描いて {back} に置いてから、もう一度 --bg --nb3 --dry を動かすと、その背景が見本に加わり、光と色がそろいます")
                return
            print(f"  {n}: {what}だけの絵を Nano Banana 3 に描かせる（{B.get('size', '4K')}）…", flush=True)
            try:
                got, usage = NB.generate(prompt, [NB.png_bytes(im) for im in ims], size=B.get("size", "4K"), aspect=NB.nearest_aspect(W, H), thinking="high")
            except SystemExit as e:
                down["why"] = str(e)
                print(f"  ✗ {n}: {what}だけの絵を描けなかった（{e}）")
                return
            im = got[-1].convert("RGB")
            before.image(im, raw_dir / f"bg_{n}_fg_4k.png", prompt)
            before.image(im, to)
            print(f"  {n}: {what} {im.width}×{im.height}、{usage['seconds']} 秒、およそ {usage['dollars']:.2f} ドル → {to}")
            return usage["dollars"]

        def paint(n):
            if down["why"]:
                return
            has_first = n != first and (bg_dir / f"{first}.png").exists()
            ims = [Image.open(lay_of(n) or bgd / f"{n}_layout.png").convert("RGB")]
            if style is not None:
                ims.append(Image.open(style).convert("RGB"))
            if has_first:
                ims.append(Image.open(bg_dir / f"{first}.png").convert("RGB"))
            out_of = [x for x in FG[n]["items"] if x not in FG[n].get("keep", [])] if n in FG else []
            prompt = bg_prompt(B, style is not None, has_first, light[n], fg_words(items, out_of))
            if dry:
                kd = art / "src" / "draw" / "nb3" / f"bg_{n}"
                hand(kd, ims, prompt)
                print(f"  {n}: {'・'.join(out_of) + 'のない背景に' if out_of else ''}渡す絵 {len(ims)} 枚と文 → {kd}（{in_order(kd)}）")
                print(f"    描けたら {bg_dir / f'{n}.png'} に置いて、もう一度 --bg（下絵とのずれも見ます）")
                if n != first and not has_first:
                    print(f"    先に描くカット {first}（bg.first）の絵がまだないので、色と形をそろえる見本は入っていません。"
                          f"{first} を描いて置いてから、もう一度 --bg --nb3 --dry を動かすと、{first} の絵が見本に加わります")
                return
            print(f"  {n}: Nano Banana 3 に描かせる（{B.get('size', '4K')}）…", flush=True)
            try:
                got, usage = NB.generate(prompt, [NB.png_bytes(im) for im in ims], size=B.get("size", "4K"),
                                         aspect=NB.nearest_aspect(W, H), thinking="high")
            except SystemExit as e:
                down["why"] = str(e)
                print(f"  ✗ {n}: 描けなかった（{e}）。描けている背景だけで続けて、終わりに止まる")
                return
            im = got[-1].convert("RGB")
            raw = raw_dir / f"bg_{n}_4k.png"
            before.image(im, raw, prompt)
            before.image(im, bg_dir / f"{n}.png")
            print(f"  {n}: {im.width}×{im.height}、{usage['seconds']} 秒、およそ {usage['dollars']:.2f} ドル")
            compare(bgd, n, bg_dir / f"{n}.png", {"layout_sig": lsig, "set_sig": ssig}, meta["cuts"][n], usage, lay_of(n))
            return usage["dollars"]

        if first in todo:
            total += paint(first) or 0.0
        rest = [n for n in todo if n != first]
        if rest and not down["why"]:
            with ThreadPoolExecutor(max(1, jobs)) as ex:
                total += sum(x or 0.0 for x in ex.map(paint, rest))
        if fgs and not down["why"]:                    # 背景を見本に渡すので、背景のあとに描かせる
            with ThreadPoolExecutor(1 if dry else max(1, jobs)) as ex:
                total += sum(x or 0.0 for x in ex.map(paint_fg, fgs))
        if total:
            print(f"  この回でかかったお金 およそ {total:.2f} ドル")
        if dry:
            return

    # 3. 映して写す
    have = [n for n in names if (bg_dir / f"{n}.png").exists()]
    if not have:
        print(f"  描いた背景がまだない。次: 下絵の形のとおりに描いて {bg_dir / '<カット>.png'} に置き、もう一度 --bg を動かす"
              "（--bg --nb3 で Nano Banana 3 に描かせることもできる。お金がかかる。--nb3 --dry なら、渡す絵と文を出すだけ）")
        return
    pl_p = bgd / "plates.json"
    pl = read_kept(pl_p)
    was = dict(pl)
    paints, stale, files = {}, [], {}
    for n in have:
        P = meta["cuts"][n]
        compare(bgd, n, bg_dir / f"{n}.png", {"layout_sig": lsig, "set_sig": ssig}, P, lay=lay_of(n))
        C = read_kept(bgd / f"{n}_paint_check.json")
        if C:
            old = (C.get("set_sig") != ssig or C.get("paint_cam") != paint_cam(P)) if "paint_cam" in C else C.get("layout_sig") != lsig
            if old:
                print(f"  注意: {n} の背景は前の下絵から描いたもの（場所の形か、このカットの paint カメラが変わった）。描き直すなら --bg --nb3 --redo {n}")
        paints[n] = {"image": str(bg_dir / f"{n}.png"), "cam": P}
        extra = {}
        Ly = (B.get("layers") or {}).get(n)
        if Ly:   # 2 層に分けたカット: 奥（far）は遠くの物に、手前（near）は屋上の形と板に映す
            far, near = art / Ly["far"], art / Ly["near"]
            if not far.exists() or not near.exists():
                raise SystemExit(f"{n} の層がありません（{far} / {near}）。先に celkit split <場面> --only <名前> で分ける")
            nf = bg_dir / f"{n}_near.png"
            if not made_from(nf, [near, bg_dir / f"{n}.png"]):
                before = Before(art)
                save_made(compose_near(bg_dir / f"{n}.png", near), nf, [near, bg_dir / f"{n}.png"], before)
            if Ly.get("far_shift"):   # 奥の層の山・町を、元の絵の高さまで上げる
                ff = bg_dir / f"{n}_far.png"
                compose_far(far, ff, Ly["far_shift"])
                far = ff
            paints[n].update({"far": str(far), "near": str(nf)})
            extra = {"far": _file_sig(far), "near": _file_sig(nf), "cards": cards, "far_shift": Ly.get("far_shift")}
        nests = []   # 入れ子の絵（src/bg/<カット>_n<番号>.png）があれば、寄りの所にはめ込む
        for k, ns in enumerate(B.get("nest", {}).get(n, [])):
            nimg = bg_dir / f"{n}_n{k}.png"
            if nimg.exists():
                compare(bgd, f"{n}_n{k}", nimg, {"layout_sig": lsig, "set_sig": ssig}, meta["cuts"][f"{n}_n{k}"])
                nests.append({**ns, "image": str(nimg), "cam": meta["cuts"][f"{n}_n{k}"]})
                nfg = fg_image(bg_dir, f"{n}_n{k}")
                if nfg:
                    nests[-1]["fg"] = str(nfg)
        if nests and not Ly:
            paints[n]["nests"] = nests
            extra = {**extra, "nests": [{**{k: v for k, v in x.items() if k not in ("image", "fg")}, "img": _file_sig(Path(x["image"])),
                                         "fg": _file_sig(Path(x["fg"])) if x.get("fg") else None} for x in nests]}
        F = (B.get("fg") or {}).get(n)   # 手前の層（太鼓など。描いた物を背景から外して、太らせた形に映す）
        fimg = fg_image(bg_dir, n) if F else None
        if n in apart and not fimg:
            print(f"  ⚠ {n}: {'・'.join(FG[n]['items'])}だけの絵（{bg_dir / (n + '_fg_' + fg_ground(F, items) + '.png')}）がまだないので、写しに入りません。"
                  "渡す絵と文は --bg --nb3 --dry で出ます")
        if F and fimg and not Ly:
            if lay_of(n) and (src := fg_drawn(bg_dir, n)):
                compare(bgd, f"{n}_fg", src, {"layout_sig": lsig, "set_sig": ssig}, P)
            paints[n]["fg"] = {**F, "image": str(fimg)}
            extra = {**extra, "fg": {**F, "img": _file_sig(fimg)}}
        inset = nests if not Ly else []                # 入れ子の絵が受け持つコマは、もとの絵の引きのばしに数えない
        skip = {k for k, u in ((0, 0.0), (len(P["frames"]) - 1, 1.0)) if any(float(x.get("from", 0.0)) <= u < float(x.get("until", 1.0)) or u == 1.0 == float(x.get("until", 1.0)) for x in inset)}
        for f, cam, sk in [(bg_dir / f"{n}.png", P, skip), *((Path(x["image"]), x["cam"], ()) for x in inset)]:
            with Image.open(f) as im:
                up = paint_up(cam, im.width, [W, H], sk)
            small = tell_small(f, up, more="寄る所だけを別に描くか（bg の nest）、カメラの寄りを小さくしてください")
            if small:
                print(f"  {small}")
        s = {"img": _file_sig(bg_dir / f"{n}.png"), "cam": P, "lsig": psig, **extra, **({"ver": PLATES_VER} if extra.get("fg") else {})}
        want_front = bool(F and fimg and not Ly and F.get("front"))
        files[n] = plate_files(bgd, next(c for c in cuts if c["name"] == n), fps, want_front)
        if not _same_sig(pl.get(n), s) or lacking(files[n]):
            stale.append(n)
        pl[n] = _sig(s)   # 前の版の形（秒まで）の控えも、ここで今の形に書き替える
        if not want_front and (bgd / f"{n}_front").exists():   # front をやめたら、前の写しを消す
            unmark(bgd / f"{n}_front")
    if not stale and pl != was:
        write_json(pl_p, pl)
    if stale:
        print(f"[previz --bg] 描いた背景を形に映して、コマごとに写す（{', '.join(stale)}）")
        write_json(pl_p, {k: v for k, v in was.items() if k not in stale})   # とちゅうで止まったら、写しかけたカットは次に写し直す
        run_blender({**base, "mode": "plates", "out": str(bgd), "only": stale, "paints": paints}, bgd, "job_bg_plates.json", TOOL)
        for n in stale:   # カメラが止まったカットの手前の層を、描いた切り抜きのまま写す（"shape": "drawn"）
            F = (B.get("fg") or {}).get(n) or {}
            if F.get("front") and F.get("shape") == "drawn" and paints[n].get("fg"):
                drawn_front(Path(paints[n]["fg"]["image"]), meta["cuts"][n], next(c for c in cuts if c["name"] == n),
                            W, H, bgd / n / "0000.png", bgd / f"{n}_front" / "0000.png")
        write_json(pl_p, {k: v for k, v in pl.items() if k not in stale or not lacking(files[k])})
        must_have([p for n in stale for p in files[n]], "背景の写し", "もう一度動かすと、足りないカットだけを写し直します")

    # 4. 描いた絵を重ねた下見（原画がまだなければ、背景の写しだけで終わる）
    if not (out / "keys" / "keys.json").exists():
        print(f"  背景の写し → {bgd}\\<カット>\\0000.png …（原画がまだないので、重ねた下見は作らない）")
        return
    from .previz_keys import each_cut, seq_movie, tell_sheets
    tell_sheets(cfg, out, only)
    name = (cfg.get("draw") or {}).get("name", "dancer")
    shown, seq = each_cut(cfg, lambda c: douga_seq(cfg, out, c), only)

    def plate(cut, i):
        return plate_path(bgd, cut, i)

    def front(cut, i):
        return front_path(bgd, cut, i)
    mp4 = seq_movie(art, out, shown, seq, name, bgd / "bg_douga.mp4", scale=1.0,
                    bg=plate, fg=front, labels=False, clicks_on=False)
    if mp4:
        print(f"  描いた絵と背景を重ねた下見 → {mp4}")
