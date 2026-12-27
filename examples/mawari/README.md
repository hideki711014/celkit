# 作例: まわりこみ（カメラが人のまわりを回る）

[English below](#example-circling-a-little-bear)

部屋の真ん中に立つ子ぐまのまわりを、カメラがぐるりと回る、3.5 秒の場面です。後ろ姿から始まり、半周して、顔が見えたら手を振ります。
絵は全部コードで描きます（画像 AI は要りません）。背景を部屋の形に貼るところで、Blender を使います。

```bash
python -m celkit previz examples/mawari --bg   # 1. どこから見た絵が要るかを決めて、下絵を写す
python examples/mawari/make_art.py             # 2. その所から見た部屋と、子ぐまの絵を描く
python -m celkit previz examples/mawari --bg   # 3. 絵を部屋の形に貼って、1 コマずつ写す
python -m celkit film examples/mawari          # 4. 子ぐまと音を重ねる → examples/mawari/build/mawari.mp4
```

1 だけでも、下絵のまま回した動画 `examples/mawari/art/src/previz/bg/mawaru.mp4` が見られます。

## 部屋の絵の分け方

1 枚の絵のまま回ると、描いた所から見えない面に手前の物の色が貼られて、テレビや本棚が二重に見えます。そこで、次の 8 枚に分けています（`art/art.json` の `rooms`）。

| 絵（`art/src/bg/`） | 何の絵か | 書き方 |
|---|---|---|
| `heya_room.png` | 部屋の真ん中から見回した 1 枚。テレビ・本棚・いす・鉢植えは描かず、影だけ | （いつも要る） |
| `heya_ceiling.png` | 天井を、真下から見上げた 1 枚 | `ceiling` |
| `heya_floor.png` | 床と敷物を、真上から見下ろした 1 枚 | `floor` |
| `heya_terebi.png`・`heya_hondana.png` | テレビと本棚。写る面が全部見える所から | `parts` |
| `heya_hashira.png` | 柱の、部屋の真ん中から見えない面 | `"only": "back"` |
| `heya_isu.png` | 丸いす。1 枚を、カメラと一緒に回して使う | `"round": true`、手前に出すので `"front": true` |
| `heya_ueki.png` | 鉢植え。切り抜いた 1 枚を、いつもカメラへ向けて立てる | `"card": true` |

子ぐまは、カメラの向きに合わせて描いた 42 枚を、2 コマごとに差し替えています。背景は毎コマ動きます。

試しに `parts` の `hondana` の行を消して 1 を動かすと、「どの絵にも描けない所」として本棚の名前が出て、`mawaru_check.jpg` に赤い印が付きます。

## 人の絵を画像 AI に描かせるとき

この作例の子ぐまは、コードで描いています。自分のキャラを画像 AI に描かせるときは、同じカメラで写した人形を下絵にします。人形は celkit のマネキンなので、Mixamo のファイルは要りません。

```bash
python -m celkit previz examples/mawari --keys   # 原画 8 枚の下絵の紙 → art/src/previz/keys/mawaru_sheet.png
```

- 形と時刻は `art/art.json` の `doll`（背の高さ・頭身・手を振る時刻）、原画のコマは `keys` にあります。
- 人形のまま部屋に置いて見るには、`art/src/previz/keys/film_layer.json` の層を、`film` の `mawaru` の子ぐまの層と入れかえて、`celkit film` を動かします。
- 描かせるには、`previz` に `draw`（キャラの設定画など）を足します。続きは [docs/making.ja.md](../../docs/making.ja.md) の「回り込む人の絵を描かせる」にあります。

絵は celkit と同じ MIT ライセンスです。

## Example: circling a little bear

A 3.5-second scene: the camera travels half a circle around a little bear standing in the middle of a room. We start behind it, and it waves once we reach its face.
All the artwork is drawn in code, so no image AI is needed. Blender is used to project the paintings onto the shape of the room. Run the four commands above.

With a single painting of the room, the surfaces the painter could not see would show the television and the bookcase twice. So the room is split into 8 pictures, listed under `rooms` in `art/art.json`:

- `heya_room.png`: a panorama from the middle of the room. The television, bookcase, stool and plant are left out; only their shadows are painted
- `heya_ceiling.png` and `heya_floor.png`: seen straight up and straight down (`ceiling`, `floor`)
- `heya_terebi.png` and `heya_hondana.png`: the television and the bookcase, painted from where all their visible sides can be seen (`parts`)
- `heya_hashira.png`: only the sides of the pillar that cannot be seen from the middle of the room (`"only": "back"`)
- `heya_isu.png`: a round stool; one picture turns together with the camera (`"round": true`)
- `heya_ueki.png`: a cut-out plant that always faces the camera (`"card": true`)

Step 1 works out where each picture has to be painted from and writes the layout guides to `art/src/previz/bg/`. In your own film, an image model or a person paints over those guides instead of `make_art.py`.
The bear is 42 drawings made for the direction of the camera and changed every two frames; the background moves on every frame.

The bear is drawn in code. To have an image model draw your own character instead, use a doll seen from the same camera as the guide:
`python -m celkit previz examples/mawari --keys` writes a guide sheet with 8 key poses.
The doll is celkit's own mannequin (`"character": "builtin:doll"` in `art/art.json`), so nothing has to be downloaded from Mixamo.

The artwork is under the same MIT License as celkit.
