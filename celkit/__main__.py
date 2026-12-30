"""使い方:
  python -m celkit doctor                             動かすのに要るものが揃っているかを調べる
  python -m celkit demo    [場面フォルダ] [--scale 0.5]  見本（examples/hello）を、絵を描くところから mp4 まで通す
  python -m celkit previz  <場面フォルダ> [--only カット --scale 0.5 --dry]  3D の人形（Mixamo の人と動きか、celkit のマネキン builtin:doll）を Blender で写して、カットごとのプリビズを作る（art.json の previz）
  python -m celkit previz  <場面フォルダ> --keys [--nb3 --clean --dry --only カット --redo カット]  プリビズから原画の下絵の紙を作る（--nb3 で Nano Banana 3 に原画を描かせる。お金がかかる）
  python -m celkit previz  <場面フォルダ> --finish [--dry --only カット]  仕上げ（背景に描いた絵を重ね、夕日などの色・ふちの光・床の影を入れて finish.mp4）
  python -m celkit previz  <場面フォルダ> --edit [--dry --only カット --frames 40-60]  撮影と編集（露出の表で絵を並べ、画面動・心の中・白コマ・黒コマ・集中線・光の輪・提灯・手前の幕を入れてつなぐ。組み方の案を並べて見比べる）
  python -m celkit film    <場面フォルダ> [--dry --only カット --scale 0.5 --frames 40-60 --plain]  描いた絵と背景だけで撮る（Blender は要らない。art.json の film の露出の表で、溜め・おばけ・沈み・集中線・黒コマ・反転を入れてつなぐ）
  python -m celkit bgguide <場面フォルダ> [--only 層 --redo 層 --nb3]  カメラの動きから、背景を描く範囲・要る px・画像 AI に渡す文を出す。描けた絵の置き方も出す（無料。--nb3 で描かせるとお金がかかる）
  python -m celkit voicecut <音のファイル> [--split --gap 0.1]  まとめて録った（作った）声を、台詞ごとの秒に分ける（コマに置くため。--split で、先に声だけを抜き出す）
  python -m celkit cells   <紙> --grid 3x2 --names a b c [--out フォルダ]  何枚も並べた紙を、ます目のまま切り分ける（足や頭でそろえられない、動物・小道具・煙・大きな寄りに。無料）
  python -m celkit previz  <場面フォルダ> --bg [--nb3 --dry --only カット --redo カット]  プリビズのカメラに合う背景（場所の形の下絵 → Nano Banana 3 が描く → 形に映して 1 コマずつ写す。人のまわりを回るカメラは previz.bg.rooms）
  python -m celkit previz  <場面フォルダ> --inbetween [--nb3 --dry --only 原画-原画 --redo 原画-原画 --jobs 2]  原画の間（中割り）を、プリビズどおりの割りで描かせる
  python -m celkit draw    <場面フォルダ> [--dry --only 名前 --redo 人_ポーズ --place --clean --nb3 --jobs 2 --retry 1 --check]  原画と中割りを描かせる（art.json の poses[].draw。中割りの紙は --nb3 で Nano Banana 3）
  python -m celkit puppet  <場面フォルダ> [--only 人]  部品をコードで動かして、くり返しの絵（歩き）を描く（draw.cycles の puppet）
  python -m celkit art     <場面フォルダ>             絵を切り抜いてセルにする（art/art.json の手順）
  python -m celkit voice   <場面フォルダ> [--force]   台詞の声を作る
  python -m celkit lipsync <場面フォルダ> [--mode hybrid --no-mood]  口と目のタイムシートを作る（vowel / level / hybrid）。気持ちの辞書（cast の mood）も書き出す
  python -m celkit render  <場面フォルダ> [--from 秒 --to 秒 --scale 0.5 --view making]  mp4 に書き出す（--from・--to で一部だけなら、名前は <場面>_9-13.mp4 のように分ける）
  python -m celkit all     <場面フォルダ>             art・voice・lipsync・render を順に
  python -m celkit stills  <場面フォルダ> --at 2.5 3.0   決めた時刻のコマを一覧画像に（見直し用）
  python -m celkit play    <場面フォルダ か 場面をまとめたフォルダ> [--port 8765 --no-open]  撮影台のページをブラウザで開く
  python -m celkit live    <live.json のあるフォルダ> [--fake --record --port 8766 --no-open]  Gemini Live と話しながら、人物の顔と体をその場で動かす（試作。お金がかかる。--fake はつながない）
  python -m celkit vowels  <live.json のあるフォルダ> [--src 場面 ...]  同じ声の台詞から、声の響きで母音を見分ける見本（vowels.json）を作る（live の口の形）
  python -m celkit contact <mp4 か 場面フォルダ>       コマの一覧画像を作る（見直し用。--from 1.8 --to 2.6 で、その間を 1 コマずつ。場面フォルダなら build/<場面>.mp4 を見る）
  python -m celkit facecrops <場面フォルダ>           顔の描き直しの元を書き出す（art.json の faces）
  python -m celkit cutout  <場面フォルダ> [--only 名前 --redo 名前 --dry]  緑の背景の絵を Nano Banana 3 で切り抜かせる（"key": "nb3"。お金がかかる）
  python -m celkit faces   <場面フォルダ> [--only 名前 --redo 名前.キー --dry]  口や目の所だけ Nano Banana 3 で描き直させる（faces の "redraw"。お金がかかる）
  python -m celkit split   <場面フォルダ> [--only 名前 --redo 名前 --dry]  背景を Nano Banana 3 で奥から手前の層に分けさせる（art.json の "splits"。お金がかかる）
  python -m celkit lights  <場面フォルダ> [--only 名前]  元の絵と灯りを 1 つずつ消した絵の差から、灯りごとの光の層を取り出す（art.json の "lights"）。人物のポーズごとのふちの明かりも（poses[].rims）
  python -m celkit narrate <フォルダ> [--compose --force]  解説動画のナレーション役（narration.json の台本から、一人か二人を解説の画面か用意した動画の下の角に重ね、字幕をつけて mp4。声は Gemini・VOICEVOX・用意した音。Gemini はお金がかかる）
  python -m celkit chara   new|files|prompts|pack|check <キャラの箱> [...]  キャラの型（celkit/chara）で、キャラの箱を作る・要る絵の一覧と頼み方の文を出す・場面に入れる・部品を点検する（作りかけ。python -m celkit chara -h）
"""
import argparse
import sys


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)   # 画面でない所（ほかの道具・ファイル）へ出すときも、1 行ずつ届ける
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] == "chara":  # キャラの型（celkit/chara）。引数は別に読む
        from .chara import main as chara_main
        chara_main(args[1:])
        return
    p = argparse.ArgumentParser(prog="celkit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["doctor", "demo", "previz", "bgguide", "draw", "puppet", "art", "voice", "lipsync", "render", "all", "contact", "facecrops", "cutout", "faces", "split", "lights", "stills", "play", "live", "vowels", "narrate", "film", "voicecut", "cells", "chara"])
    p.add_argument("scene", nargs="?", help="場面のフォルダ（contact は mp4、play は場面をまとめたフォルダでもよい。doctor・demo は要らない）")
    p.add_argument("--force", action="store_true", help="voice: 同じ台詞も作り直す")
    p.add_argument("--from", dest="t0", type=float, default=None, help="render: ここ（秒）から書き出す。contact: ここから並べる（48 コマまでなら 1 コマずつ全部）")
    p.add_argument("--to", dest="t1", type=float, default=None, help="render: ここ（秒）まで書き出す。contact: ここまで並べる")
    p.add_argument("--scale", type=float, default=None, help="render・demo・stills・previz・film: 大きさの倍率（stills は既定 0.5、ほかは既定 1）")
    p.add_argument("--out", default=None, help="render・stills・contact・film: 書き出す先のファイル（previz --edit は、--frames のとき）")
    p.add_argument("--view", default="", help="render・stills: 撮り方（scene.json の views の名前。例 making）")
    p.add_argument("--at", type=float, nargs="+", default=None, help="stills: 撮る時刻（秒）")
    p.add_argument("--mode", default=None, help="lipsync の口の決め方: vowel / level / hybrid")
    p.add_argument("--no-mood", action="store_true", help="lipsync: 気持ちの辞書（cast の mood）を書き出さない（入れない版と比べるとき）")
    p.add_argument("--dry", action="store_true", help="draw・cutout・faces・split: 描かずに、次に描く絵（指示）を出す。previz: Blender を動かさずに、カットとカメラだけ出す。film: 確かめるためのコマだけ出す")
    p.add_argument("--only", nargs="+", default=None, help="draw: このポーズだけ描く。cutout・faces・split: この名前だけ。bgguide: この層だけ。previz・film: このカットだけ")
    p.add_argument("--redo", nargs="+", default=None, help="draw: 描き直す絵（人_ポーズ。例 neko_look）。cutout: 切り抜き直す名前。faces: 名前.キー（例 hikari_mouth.A）。split: 分け直す名前。bgguide: 描き直す背景の層")
    p.add_argument("--frames", default=None, metavar="40-60", help="film・previz --edit: 動画を書き出さずに、このコマだけを 1 枚に並べる（48 コマまでは 1 コマずつ。0-191:24 なら 24 コマおき。--only でカットを 1 つ選べば、そのカットの中の番号。書かなければ、つないだ 1 本の通しの番号）")
    p.add_argument("--jobs", type=int, default=2, help="draw・cutout: 同時に描く枚数")
    p.add_argument("--place", action="store_true", help="draw・previz --keys・previz --inbetween: 描かずに、もう描けた絵（src/draw/raw/）だけを置き直す・切り分ける（Google Flow で描いた絵を置いたとき、lock や色の直しを変えたとき）")
    p.add_argument("--retry", type=int, default=1, help="draw: 中割りがねらった位置からずれていたら、描き直す回数")
    p.add_argument("--clean", action="store_true", help="draw: 描けた動きの紙を fal の gpt-image-2 で 4K に清書し、清書から切り分け直す（1 枚 約 0.5 ドル）。previz --keys --nb3: 了承した原画の下書きを Nano Banana 3 で 4K に清書する（1 枚 約 0.16 ドル）")
    p.add_argument("--nb3", action="store_true", help="draw: どの絵（原画・中割り・歩きの紙・動きの紙）も Nano Banana 3 で描く（お金がかかる。GEMINI_API_KEY）。--clean と使うと Nano Banana 3 で 4K になぞらせる。--dry と使うと、お金を使わずに、渡す絵と文を src/draw/nb3/ に出す（Google Flow で描かせるとき）。使えないときは止まる（ほかの道具に替えない）")
    p.add_argument("--edit", action="store_true", help="previz: 撮影と編集。art.json の previz.edit の露出の表で描いた絵を並べ、撮影の効果を入れてカットをつなぐ（try の案は並べて見比べる動画にする。--dry で決めるためのコマだけ）")
    p.add_argument("--finish", action="store_true", help="previz: 仕上げ。背景の写しに描いた絵を重ね、人物の色・ふちの光・影を入れて 1 本の動画にする（--dry でカットごとに 3 コマだけ）")
    p.add_argument("--bg", action="store_true", help="previz: カメラに合う背景を作る（art.json の previz.set に場所の形。下絵 → --nb3 で Nano Banana 3 が描く、お金がかかる → 形に映してコマごとに写す）")
    p.add_argument("--inbetween", action="store_true", help="previz: 了承した原画の間（中割り）を、プリビズの人形どおりの割りで描かせる（art.json の previz.inbetween.step。--nb3 で Nano Banana 3 の 4K、お金がかかる）")
    p.add_argument("--keys", action="store_true", help="previz: 原画を置くコマ（art.json の previz.keys）を色分けした人形で写し、原画の下絵の紙にする。--nb3 で Nano Banana 3 に原画を描かせて切り分ける")
    p.add_argument("--check", action="store_true", help="draw: 描かずに、描けた中割りの割りと跳びを測って出す")
    p.add_argument("--port", type=int, default=None, help="play・live: ページを出す番号（既定 play 8765、live 8766）")
    p.add_argument("--no-open", action="store_true", help="play・live: ブラウザを開かない")
    p.add_argument("--fake", action="store_true", help="live: Gemini につながず、借りた場面の台詞の声と決めた命令の並びを流す（仕組みの見直し用）")
    p.add_argument("--record", action="store_true", help="live: 返事の声と文字起こしを、フォルダの rec/ に残す（vowels の見本や、口の見直しに使う）")
    p.add_argument("--grid", default=None, metavar="3x2", help="cells: 紙に並んだ絵の、横の数x縦の数")
    p.add_argument("--names", nargs="+", default=None, help="cells: 切り分けた絵の名前。左上から右へ、次に下の段の順（何も描いていないます目は -）")
    p.add_argument("--plain", action="store_true", help="film・previz --edit: 撮影の仕上げ（差し込む光・にじみ・ボケ）を入れずに撮る（設定は書いたままでよい。名前に .plain が付くので、入れた版と見比べられる）")
    p.add_argument("--compose", action="store_true", help="narrate: 声・口パク・人の書き出しはせずに、解説の画面と重ねるところだけやり直す")
    p.add_argument("--split", action="store_true", help="voicecut: 効果音や音楽がまざった音から、先に声だけを抜き出す（Demucs を自分で入れておく）")
    p.add_argument("--gap", type=float, default=0.1, help="voicecut: 間がこれ（秒）より短い所は、1 つの台詞とみる（既定 0.1。早口の掛け合いは 0.05）")
    p.add_argument("--src", nargs="+", default=None, help="vowels: 見本にする台詞のある場面（書かなければ、live のフォルダと同じ所にある場面の全部）")
    a = p.parse_args(argv)
    from .util import is_num
    if a.scale is not None and not (is_num(a.scale) and a.scale > 0):
        raise SystemExit(f"--scale は、0.5 のように、0 より大きい数で書いてください（いまは {a.scale:g}）")

    if a.frames is not None and not (a.cmd == "film" or a.cmd == "previz" and a.edit):
        raise SystemExit("--frames は、film と previz --edit で使います（書き出した mp4 のコマを見るなら、contact の --from と --to）")

    if a.plain and not (a.cmd == "film" or a.cmd == "previz" and a.edit):
        raise SystemExit("--plain は、film と previz --edit で使います（撮影の仕上げを入れずに撮る）")

    if a.cmd == "doctor":
        from . import doctor
        sys.exit(doctor.run())
    if a.cmd == "demo":
        from . import demo
        demo.run(a.scene, scale=a.scale or 1.0)
        return

    from pathlib import Path
    if not a.scene:
        p.error(f"{a.cmd} には場面のフォルダ（contact は mp4）を渡してください")
    target = Path(a.scene).resolve()   # Blender は別のフォルダで動くので、場面はフルパスで渡す
    if a.cmd in ("contact", "voicecut", "cells"):
        if a.cmd == "contact" and target.is_dir():   # 場面のフォルダなら、その場面を書き出した mp4 を並べる
            made = sorted((target / "build").glob("*.mp4"), key=lambda p: (p.stem != target.name, -p.stat().st_mtime))
            if not made:
                raise SystemExit(f"{target / 'build'} に、書き出した mp4 がありません。先に render（film の場面なら film）で書き出すか、mp4 のファイルを渡してください")
            target = made[0]
            a.scene = str(target)
            print(f"  {target} を並べます")
        elif target.is_dir():
            raise SystemExit(f"{target} はフォルダです。{a.cmd} には、{'絵を並べた紙' if a.cmd == 'cells' else '音'}のファイルを渡してください")
        if not target.is_file():
            raise SystemExit(f"{target} がありません")
    elif a.cmd == "narrate":
        if not (target / "narration.json").is_file():
            raise SystemExit(f"{target} に narration.json がありません")
    elif (a.cmd not in ("play", "live", "vowels", "previz", "film") and not (target / "scene.json").is_file()
          and not (a.cmd in ("split", "art", "draw", "bgguide", "lights", "cutout", "faces", "facecrops", "puppet") and (target / "art" / "art.json").is_file())):   # art/art.json だけを読む命令は、scene.json を書く前（絵だけ先に用意するとき、film で撮るとき）にも使う
        raise SystemExit(f"{target} は場面のフォルダではありません（scene.json がありません）")

    if a.cmd not in ("contact", "voicecut", "cells", "narrate", "vowels"):       # 書きまちがいの名前は、何も起きないまま無視されるので、始めに知らせる
        from .checks import tell_names
        tell_names(target)

    if a.cmd == "play":
        from . import render
        render.play(a.scene, port=a.port or 8765, open_browser=not a.no_open)
        return
    if a.cmd == "narrate":
        from . import narrate
        narrate.run(a.scene, only_compose=a.compose, force=a.force)
        return
    if a.cmd == "live":
        from . import live
        live.run(a.scene, port=a.port or 8766, fake=a.fake, open_browser=not a.no_open, record=a.record)
        return
    if a.cmd == "vowels":
        from . import vowels
        vowels.run(a.scene, srcs=a.src)
        return

    if a.cmd == "film":
        from . import film
        film.run(target, only=a.only, dry=a.dry, scale=a.scale, out=a.out, frames=a.frames, plain=a.plain)
        return
    if a.cmd == "bgguide":
        from . import bgguide
        bgguide.run(target, only=a.only, redo=a.redo, nb3=a.nb3)
        return
    if a.cmd == "voicecut":
        from . import voicecut
        voicecut.run(target, split=a.split, gap=a.gap)
        return
    if a.cmd == "cells":
        from . import cells
        cells.run(target, grid=a.grid, names=a.names, out=a.out)
        return
    if a.cmd == "previz":
        from . import previz
        if a.place and not (a.keys or a.inbetween):
            raise SystemExit("previz の --place は、--keys（原画の紙）か --inbetween（中割りの紙）と一緒に書いてください")
        if a.edit:
            from . import previz_edit
            previz_edit.run(target, only=a.only, dry=a.dry, frames=a.frames, out_to=a.out, plain=a.plain)
        elif a.finish:
            from . import previz_finish
            previz_finish.run(target, only=a.only, dry=a.dry)
        elif a.bg:
            from . import previz_bg
            previz_bg.run(target, only=a.only, redo=a.redo, nb3=a.nb3, dry=a.dry, jobs=a.jobs)
        elif a.inbetween:
            from . import previz_between
            previz_between.run(target, only=a.only, redo=a.redo, nb3=a.nb3, dry=a.dry, jobs=a.jobs, put=a.place)
        elif a.keys:
            from . import previz_keys
            previz_keys.run(target, only=a.only, redo=a.redo, nb3=a.nb3, dry=a.dry, clean=a.clean, put=a.place)
        else:
            previz.run(target, only=a.only, scale=a.scale, dry=a.dry)
        return
    if a.cmd == "draw":
        from . import draw
        if a.check:
            draw.check(a.scene)
        else:
            draw.run(a.scene, only=a.only, jobs=a.jobs, dry=a.dry, redo=a.redo, place=a.place, retry=a.retry, clean=a.clean, nb3=a.nb3)
        return
    if a.cmd == "puppet":
        from . import puppet
        puppet.run(a.scene, only=a.only)
        return
    if a.cmd == "facecrops":
        from . import art
        art.face_crops(a.scene)
        return
    if a.cmd == "cutout":
        from . import redraw
        redraw.cutout_run(a.scene, only=a.only, redo=a.redo, jobs=a.jobs, dry=a.dry)
        return
    if a.cmd == "faces":
        from . import redraw
        redraw.faces_run(a.scene, only=a.only, redo=a.redo, dry=a.dry)
        return
    if a.cmd == "split":
        from . import redraw
        redraw.split_run(a.scene, only=a.only, redo=a.redo, dry=a.dry)
        return
    if a.cmd == "lights":
        from . import lights
        lights.run(a.scene, only=a.only)
        return
    if a.cmd == "stills":
        from . import render
        render.stills(a.scene, a.at or [0.0], view=a.view, scale=a.scale or 0.5, out=a.out)
        return
    if a.cmd == "contact":
        from . import contact
        contact.run(a.scene, out=a.out, t0=a.t0, t1=a.t1)
        return
    if a.cmd in ("art", "all"):
        from . import art
        print("[art]")
        art.run(a.scene)
    if a.cmd in ("voice", "all"):
        from . import voice
        print("[voice]")
        voice.run(a.scene, force=a.force)
    if a.cmd in ("lipsync", "all"):
        from . import lipsync
        print("[lipsync]")
        lipsync.run(a.scene, mode=a.mode, moods=not a.no_mood)
    if a.cmd in ("render", "all"):
        from . import render
        print("[render]")
        render.run(a.scene, t0=a.t0, t1=a.t1, scale=a.scale or 1.0, out=a.out, view=a.view)


if __name__ == "__main__":
    try:
        main()
    except OSError as e:
        if type(e).__name__ != "UnidentifiedImageError":
            raise
        raise SystemExit(f"絵として読めないファイルがあります（こわれているか、書きかけです）: {e}")
    except RuntimeError as e:
        if type(e).__name__ != "LibsndfileError":
            raise
        raise SystemExit(f"音として読めないファイルがあります（空か、こわれているか、扱えない形です）: {e}")
