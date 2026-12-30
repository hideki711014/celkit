# 作り方の手引き — 80〜90 年代のアニメの表現と、段ごとの点検

> コマンドと設定の書き方は [reference.ja.md](reference.ja.md)。この文書は、**どう見せると伝わるか**と、**どこでまちがえやすいか**をまとめたものです。

celkit で短いアニメを作り、見て、直した結果から、ほかの作品でも使えることだけを残しました。

- コマ数は 24 コマ/秒です。1 本の短いギャグアニメ（24 秒）でうまくいった数なので、はじめの目安にして、流して見て決めてください。
- 設定の例は、どれも art.json の `"film"` の `"cuts"` に入れる 1 カット分です（`celkit film`）。ファイルの名前は、自分の絵に読み替えてください。

もくじ: [表現の早見表](#表現の早見表) ／ [それぞれの作り方](#それぞれの作り方) ／ [カメラの動きに合わせた背景](#カメラの動きに合わせた背景) ／ [画像 AI への頼み方](#画像-ai-への頼み方) ／ [段ごとの点検表](#段ごとの点検表) ／ [よくある失敗](#よくある失敗) ／ [不具合が出たときの手順](#不具合が出たときの手順)

## 表現の早見表

どれも、たくさん描かずに強く見せる技です。

| 表現 | 描く枚数 | コマ数の目安 | celkit での書き方 |
|---|---|---|---|
| 当たりで止める | 当たりの絵 1〜2 枚 | 白 1 → 止め 20 以上 | 表に `白 1`、または `fx` の `white` |
| 一瞬で寄って、すぐ離れる | 大きな絵 1 枚 | 寄る 2 → 止め 8 → 戻る 4 | `zoom`・`zoom_at` |
| 集中線 | 線の絵 2 枚 | 2 コマずつ交互 | `fx` の `lines` |
| 突いて、はじく | 構え・当たり・おばけ | 溜め 20 → おばけ 1 → 沈む 9 → はじき始め 2 → 飛ぶ 6〜10 | `sheet`・`nudge`・`over`・`shake` |
| けんかの煙玉 | 煙玉 3 枚 | 2 コマずつ、黒 1 を 2 回 | 表に `0/1/2 2 60`、`fx` の `black` |
| 「うっ！」の暗転と反転 | 顔 1 枚、稲妻の背景 1 枚 | 顔 6 → 黒 3 → 反転 8 → 戻る 7 | `fx` の `black`・`invert` |
| 絵柄を一瞬だけ替える（劇画・二頭身） | その絵柄の絵 1 枚 | 40〜60 | 表で絵を替えるだけ |
| 手足をありえないほど大きく描く | 1 枚 | 止めて 20 | 表 |
| 画材の止め絵 | 1 枚 | 50 以上、ゆっくり引く | 別のカットにして `zoom` |
| 回り込み | 1 人 25 枚ほど（60 コマ） | はじめと終わりは 3 コマずつ、真ん中は 2 コマずつ | [下](#回り込み)（Blender が要る） |

`examples/oogesa` に、寄り・集中線・突いてはじく・黒コマ・反転の動く見本があります。

## それぞれの作り方

### 当たりで止める

速く動かし続けるより、当たった形で止めた方が強く見えます。当たりのコマに白を 1 コマ入れ、そのあとは止めます。

```jsonc
"ataru": {
  "bg": "src/bg.png",
  "layers": [{"name": "ko", "file": "src/ko_{}.png", "sheet": "nobasu 3, tochu 3, 白 1, atari 9, osu/atari 3 18"}]   // 最後は、押し合う 2 枚を 3 コマずつ交互に
}
```

### 一瞬で寄って、すぐ離れる

大きく描いた絵 1 枚を、撮影で寄せます。寄った大きさで見てもぼけない細かさで描いておきます。

```jsonc
"yoru": {
  "bg": "src/bg.png",
  "layers": [{"name": "kao", "file": "src/kao.png", "sheet": "kao 14"}],
  "zoom": [[0, 1], [2, 2.2], [9, 2.2], [13, 1]], "zoom_at": [0.44, 0.5],
  "fx": [{"lines": ["src/lines_0.png", "src/lines_1.png"], "center": [0.44, 0.66], "at": 2, "every": 2}]
}
```

### 集中線

- **中心は、見せたい所に合わせる。** にらむ顔なら眉間です。画面の真ん中や、顔の真ん中にすると、線と気持ちが合いません。
- 眉間の場所は、**寄りきったコマ**を書き出して（`--dry`）、画面の上で測ります。寄りの分だけ、元の絵と場所が変わります。
- 線の絵は、中心を絵の真ん中にして 2 枚。2 コマずつ交互に出すと、少ない枚数でも線が止まりません。

### 突いて、はじく

小さい物が一瞬で飛ぶ動きは、速いままだと「瞬間移動」に見えます。突く所をゆっくりにするだけでも足りません。
**溜める → 一瞬で突く → 当たって沈む → ゆっくり離れる → 速く飛ぶ**、の順で伝わります。コマ数の表は [reference.ja.md](reference.ja.md) の「効果」に、動く見本は `examples/oogesa` にあります。

- **突く物の先と、的を合わせる。** 当たりのコマで、先が的の中に少し入るように置きます（1920 幅で 15 px ほど）。下絵の人形の位置のままだと、少し届いていないことがあります。
- **翼・振り子・ドアは、付け根を支点にして回す。** 層に `"pivot": [絵の横, 絵の縦]`（0〜1）を書くと、その点が `at` に止まったまま回ります。絵の真ん中で回すと、付け根がずれて見えます。
- **体についた物は、体につなぐ。** 腕・翼・かばんなどは、層に `"on": "体の層"` を書くと、体が動いてもついてきます（[説明書](reference.ja.md)の「部品を体につなぐ」）。体に合わせて、部品の場所を 1 コマずつ書き直さないでください。
  足は、着く場所を先に決めて、ひざの曲がりは `limb` に任せます。ただし、体の向きが変わる動きやアップの芝居は、部品を回すのでなく、原画と中割りの絵で見せます。
- **同じ動きが続く所は、1 周だけ作る。** 歩きや走りは 1 周ぶんの絵を描いて、層に `"loop": 1 周のコマ数` を書くと、カットの終わりまで続きます（[説明書](reference.ja.md)の「1 周だけ書いて、くり返す」）。
  同じ表を何度も書き写さないでください。直す所が増えて、食い違いのもとになります。画面を横切りながら揺れる物は、`path` をカットの終わりまで、揺れの `angle` を 1 周ぶんだけ書きます。
- **飛ぶ物は、同じ絵 1 枚を回す。** 向きごとに描いた絵を何枚も替えると、コマごとに形が変わって見えます。
- **カメラのすぐ前を通さない。** 急に大きくなり、こちらへ飛んで来たように見えます。
- **次のカットの始まりを見る。** 飛んだはずの物が、元の大きさ・元の所にあると、もどってきたように見えます。
- **的の後ろに人や物を重ねない。** 飛ぶ道も、すいた所を通します。

### 黒コマ・白コマ

- **真っ黒か真っ白を、1 コマだけ。** 半分だけ暗くして長く見せると、ただ暗い映像に見えます。
- 稲妻のように光らせたいときは、点滅させずに、`bg_gain` で背景をゆっくり明るくして戻します。
- **大きな明暗の切りかえは、1 秒に 3 回まで。** 強い点滅は、見る人の体に障ることがあります。celkit は書き出すときに数えて知らせます。
  効果を足したときだけでなく、**外したとき**も増えることがあります（長く出していた集中線を途中で消すと、消える所が 1 回に数えられます）。

### けんかの煙玉

```jsonc
"kenka": {
  "frames": 60, "bg": "src/bg.png",
  "layers": [{"name": "kemuri", "file": "src/kemuri_{}.png", "sheet": "0/1/2 2 60", "width": 0.56, "at": [0.5, 0.6]}],
  "fx": [{"black": 1, "at": 20}, {"black": 1, "at": 44}]
}
```

- 大きく出します。画面の幅の 0.36 倍では小さく見え、0.56 倍で迫力が出ました。
- 口が見えなくても、言い争う声を入れます。声がないと、煙が動いているだけに見えます。前の人が言い終わる前に、次の人をかぶせます。

### 「うっ！」の暗転と反転

```jsonc
"u": {
  "frames": 24, "bg": "src/bg.png",
  "layers": [{"name": "kao", "file": "src/kao.png"}],
  "fx": [{"black": 3, "at": 6}, {"invert": true, "at": 9, "frames": 8, "bg": "src/inazuma.png"}]
}
```

- `"bg"` に書いた絵も、一緒に反転します。暗い空に明るい稲妻の絵なら、明るい空に暗い稲妻になります。
- `"hide": [層]` で、反転の間だけ机などを消せます。背景の絵にも机が描いてあるときは、`"bg"` も一緒に替えてください（机の層だけ消すと、足が机の手前に出ます）。
- この形だけで、明暗の切りかえを 3 回使います（黒に入る・反転に替わる・元に戻る）。前後の 1 秒には、白・黒や、明るさの大きく違うカットのつなぎを置かないようにします。

### 絵柄を一瞬だけ替える・手足を大きく描く

- いきなり替えて、いきなり戻します。溶かしてつなぎません。
- ふつう・劇画・二頭身など、使う絵柄の設定画を、原画の前に全部作っておきます。服と髪の形を同じにすると、絵柄が変わっても同じ人だと分かります。
- ありえないほど大きな手は、動かすより、止めて溜めに使うと効きました。
- 手の形は、画像 AI がまちがえやすい所です。うまくいかないときは、同じ向き・同じ持ち方の手の写真を見本に渡します（左右の向きに気をつける）。

### 画材の止め絵

動いていた絵が、最後に絵の具やパステルの 1 枚に変わる終わり方です（ハーモニーと呼ばれます）。

```jsonc
"tomeru": {"frames": 54, "bg": "src/gazai.png", "zoom": [[0, 1.08], [53, 1]]}
```

- 動いている絵の**最後のコマ**を画像 AI に渡し、線の場所はそのままで、塗りだけを画材に替えさせます。切りかえても、絵がずれません。
- 白く光らせず、そのまま切りかえます。台詞があるなら、言い終わりに合わせます。
- 止めても、カメラはゆっくり引きます。
- 歓声のような盛り上げの音は、足さない方がよいことが多いです。

### くりかえし

同じ一瞬を、角度を変えて何回か見せる表現です。むずかしいので、使う前に次を確かめてください。

- どの角度でも、**ポーズ・物の位置・始まりと終わりの形を同じ**にします。違うと、くりかえしでなく、別の場面に見えます。
- 前のカットで飛んだ物が、次のカットで元の所にあると、「もどった」と受け取られやすいです。
- 1 回の動きを見せたいだけなら、くりかえさず、角度を変えながら 1 回の動きを続けて見せる方が伝わります。

### 回り込み

人のまわりを、カメラがぐるりと回る表現です。描いた部屋の絵を、部屋の形（3D の箱）に貼って、その中でカメラを回します（`celkit previz --bg`。Blender が要る）。
動く見本は `examples/mawari` にあります（[README](../examples/mawari/README.md)）。

**なぜ 1 枚の絵では回れないか**: 絵には、描いた所から見える面しか描けません。カメラが回ると、描いていない面が写ります。そこに手前の物の色が貼られて、テレビや棚が二重に見えます。
そこで、部屋の絵を役目ごとに分けて描きます。

| 絵 | 何を描くか | 分けるわけ |
|---|---|---|
| 部屋の絵 | 部屋の真ん中から、ぐるりと見回した 1 枚。壁から出ている物は描かず、影だけを残す | どの向きの壁も、1 枚でつながる |
| 天井の絵・床の絵 | 真下から見上げた 1 枚、真上から見下ろした 1 枚 | 見回した絵では、真上と真下がのびてしまう |
| 出っぱった物の絵 | テレビ・棚など、1 つずつ。写る面が全部見える所から描く | 裏に隠れた壁が見えるので、部屋の絵から外す |
| 柱などの、見えない面の絵 | 部屋の真ん中から見えない面だけ | 大きな面は部屋の絵のまま、横の面だけ足りない |
| 丸い物の絵 | 皿・茶碗・丸いすなど、1 枚 | 絵をカメラと一緒に回すので、継ぎ目が出ない |
| 切り抜いた絵 | つるした明かり・植木など、1 枚 | いつもカメラへ向けて立てる |

**手順**

1. 部屋の形と、カメラの動きを `art.json` に書きます（書き方は [reference.ja.md](reference.ja.md#部屋を回り込むカメラの背景previzbgrooms)）。
2. `celkit previz <場面> --bg` を動かします。絵を描く所を自分で決めて下絵を写し、下絵のまま回した動画も作ります。**絵を描かせる前に、この動画で動きを決めます。**
3. 「どの絵にも描けない所」という知らせと、赤い印の写し（`<カット>_check.jpg`）を見ます。名前の出た物を、知らせのとおりに別の絵へ分けます。知らせが細い筋だけになるまでくり返します。
4. 絵を描かせます。**部屋の絵が先**です。できた部屋の絵を、ほかの絵を描かせるときの見本に渡します（`--nb3` は、この順で頼みます）。
5. もう一度 `--bg` を動かし、`<カット>/0000.png …` を `film` の `bg` に、手前の物の `<カット>_front/` を `book` に書いて、人を重ねます。

**気をつける所**

- カメラの通り道は、部屋の壁より内側に置きます。横長の部屋では、`camera` に `"oval": [1.2, 0.8]`（横・奥行きの倍率）を書いて、通り道を平たくします。
- 背景は毎コマ動かし、人は 2〜3 コマずつ替えます。人の絵は、カメラの向きに合わせて描きます（180° 回るなら、25〜30 枚。描かせ方は、すぐ下）。
- 回っている間に、持ち物の手が左右で入れかわっていないかを、中割りの前に原画どうしで見ます。
- 小道具を向きごとに描かせると、皿や茶碗が、絵ごとに別の物に入れかわることがあります。物と絵の表を作って、色と形をそろえてから貼ります。
- 自分で 1 コマずつ写した背景も、`"bg": "src/bg/c1/{i:04d}.png"` で `film` に読み込めます。

**回り込む人の絵を描かせる**

いちばんむずかしいのは、背景と同じカメラで、20〜30 枚の人の絵をそろえることです。文だけで「右から見た絵」「次は少し後ろから」と頼むと、大きさも角度もばらばらになりがちです。
そこで、部屋を写すのと同じカメラで**色分けした人形**を写し、それを下絵にして描かせます。Mixamo のファイルがなくても、celkit のマネキンで作れます。

1. 部屋のカメラを決めたら（上の手順 2）、`art.json` の `previz` に人形を足します。背の高さと頭身は、キャラに合わせます。

   ```json
   "character": "builtin:doll",
   "doll": {"height": 1.1, "heads": 3.5, "poses": [{"at": 0, "pose": "stand", "face": -155}, {"at": 1.9}, {"at": 2.2, "pose": "wave"}, {"at": 2.45, "pose": "wave2"}]},
   "keys": {"mawaru": [0, 0.75, 1.125, 1.5, 1.875, 2.2, 2.45]},
   "inbetween": {"step": 2},
   "draw": {"name": "hito", "who": "a boy in a red jacket", "pronoun": "his", "model": "src/design/ko.png"}
   ```

   原画（`keys`）は、体の見える向きが 35〜45° 変わるごとに 1 枚が目安です。向きは、次の `--keys` の知らせに出ます。
2. `celkit previz <場面> --keys` を動かします。原画のコマの人形を並べた下絵の紙ができます。
   `src/previz/keys/film_layer.json` の層を `film` のカットに入れて `celkit film` で流し、**人形のまま、部屋の中での立つ所・大きさ・動きを決めます。** ここまでは、絵もお金も要りません。
3. `--keys --nb3 --dry` で、渡す絵と文を出します。Google Flow の Nano Banana 3 で描かせ、知らせた名前で `src/draw/raw/` に置いて、`--keys --place` で切り分けます。
   API で描かせるなら `--keys --nb3` です（お金がかかります）。
4. 原画を 1 枚ずつ見ます。左右の手、持ち物の手、服の合わせ、顔の向きを、下絵の紙とくらべます。ここで直さないと、中割りが全部ずれます。
5. `--inbetween` で間の下絵の紙を作り、3 と同じように描かせて `--inbetween --place` で切り分けます。
   知らせに「1 枚ごとに何度変わるか」が出ます。5° くらいまでが目安です（半周で約 36 枚）。20° 以上だと急に向きが変わって見えるので、`step` を小さくするか、原画を足します。
   `film` で撮るときも、1 枚の間にカメラが 10° より多く回る所を ⚠ で知らせます。
6. 出てきた 1 行を、`film` のカットの `layers` に貼ります。位置や大きさを合わせる作業は要りません。

歩く・走る人は、`previz` の `steps` に、1 歩ずつ歩幅と時刻を書きます（[説明書](reference.ja.md#1-歩ずつ決める足運びprevizsteps)）。
踊るなど、全身が動き続ける人は、`character` と `motion` に Mixamo の人と動きを書きます。どちらも、2 から先の手順は同じです。

## カメラの動きに合わせた背景

カメラが動くカットの背景は、**カメラを決めてから描きます。** 画面ちょうどの絵を先に描くと、振ったときに絵のはしが見え、寄ったときにぼけます。
昔のアニメも、カメラが動くカットには、その動きのぶんだけ大きい紙に背景を描いていました。

**順番**

1. カメラの動きを `scene.json` の `camera` に書き、仮の絵か棒人間で流して、速さと止まる所を決める。
2. `python -m celkit bgguide <場面>` で、層ごとの描く範囲・縦横比・要る px と、はじめ（赤）と終わり（青）の画面の図を出す（無料）。
3. 図を見ながら、はじめの画面と終わりの画面に何が入るかを決めて、英語で書く。物の置き場所を決めたいときは、四角や線だけの下絵も描く。
   奥の層に見せたい物（山など）は、手前の層に隠れない高さを書く（例: `The tops of the mountains are at about 45% of the height from the top`）。書かないと下の方に描かれて、手前の店や塀に隠れることがある。
4. Nano Banana 3 に、**1 枚の大きい絵**として描かせる（人・動物・乗り物は入れない）。Flow なら、縦横比を出た比に合わせ、絵は `image1.png`・`image2.png` の順に付ける。
5. 描けた絵を置いて、もう一度 `bgguide`。出た数字を層に書き、はじめ・まん中・終わりのコマを大きくして見る。

**カメラの動きごとの描き方**

| カメラの動き | 背景の描き方 | celkit での撮り方 |
|---|---|---|
| 止め | 画面より少し大きい 1 枚。揺れを足すなら、余りを 5〜10% | `bgguide` の `margin` |
| 横に振る・縦に振る（PAN・パンアップ） | 横長か縦長の 1 枚。はじめと終わりの両方が、1 枚の絵として見られる構図にする。その場で首を振る見え方にするなら、縦の線はまっすぐ、横の線はゆるい弓なりに描く | `camera` の `x`・`y`。首を振る大判の下絵は `previz.bg.pans` |
| 横に付いていく（Follow・付け PAN） | 奥・中・手前を、別々の長い絵に描く。手前の層ほど速く流れるので、長い絵が要る。奥へ延びる道のような、消える点のある絵は、横に流すと不自然なので避ける | 層の `depth` と `camera` の `x`。長くなりすぎる層は、つなぎ目のない絵を `loop` でくり返す |
| 寄る（T.U.） | 終わりの画面が細かく見えるように、1 枚を大きく描く。寄る先を、絵の中でいちばん細かく | `camera` の `zoom`。`film` なら `zoom`・`zoom_at` |
| 引く（T.B.） | 引き切った広さで **1 枚だけ** 描き、その上でカメラを引く。はじめに映る小さな所を細かく | `zoom` を大きい方から小さい方へ |
| 人のまわりを回る | 1 枚では写せない。部屋の絵を役目ごとに分けて、部屋の形に貼る | [回り込み](#回り込み) |

- カメラの動きが小さい（描く範囲が画面の 1.3 倍くらいまでの）カットは、1 枚に描いてから `python -m celkit split` で奥・中・手前に分けると、層どうしの色と光がそろいます。
- 大きく付いていくカットは、はじめに 1 層だけ描かせ、その絵を `"style"` の見本にして、残りの層を描かせます。

- 人が立つ地面と、その人の `depth` は、そろえます。違うと、カメラを動かしたときに足がすべります。何 px すべるかは `bgguide` が出します。絵を描く前でも、カメラと `depth` だけで見積もるので、描く前に一度見てください。
- `film` で横に流す背景も、`path` を先に決めて `bgguide` を動かすと、描く範囲が出ます。真横から見た景色で描かせます。
- **横に流すとき、足もとの地面は、続いて見える所まで全部、1 枚の層に描きます。** 奥の絵にも地面を描くと、2 つの地面が別の速さで流れて、さかいがすべって見えます。
  石だたみの道と、その奥の土の地面も、同じ 1 枚に。奥の層は、塀・木・家のように、地面から立っている物から上だけにします（頼む文にも、`no ground` と書きます）。
- 足もとの地面を 1 コマ何 px 流すかは、人形で走らせていれば、`celkit previz` が出します（人を横から追うカメラのカット）。
  手で合わせたくないときは、層ごとの長い絵を奥行きから作る道（[説明書](reference.ja.md)の「横に動くカメラの層ごとの大判」）か、絵 1 枚を場所の形に貼って映す `previz --bg` を使います。

**してはいけないこと**

- 寄り・途中・引きを別々に描かせて、つなぐ。画像 AI の絵どうしは中身が合わず、途中で町や部屋が変わります。
- 足りない所を、のばす・ぼかす・左右を返した絵でつぐ。描く範囲を決め直して、描き直します。
- 絵ができたあとで、カメラの動きを広げる。`bgguide` が「はしが見える」と知らせたら、カメラを戻すか、描き直します。

作例の `hello`・`oogesa`・`mawari` の背景をコードで描いてあるのは、画像 AI がなくても動かせるようにするためです。自分の作品では、Nano Banana 3 で描かせるのをすすめます。

## 画像 AI への頼み方

実際にうまくいった文を、ほかの絵でも使えるように直したものです（Nano Banana 3、英語）。人の名前・服・持ち物は `{ }` にしたので、自分の絵に合わせて書きます。
1 回で当たるとは限らないので、同じ文で何枚か描かせて選びます。4K で落とせるなら 4K で。

**設定画**（いちばん先に、1 人に 1 枚。人形も原画も、この絵に合わせます。横長の 16:9 で）

```text
Character model sheet for a hand-drawn Japanese TV anime of the late 1980s to early 1990s (cel animation look: clean dark brown outlines of slightly varying thickness, flat cel paint colors with exactly one hard-edged shadow tone, no gradients). ONE character only, drawn THREE times side by side in one row, full body from the top of the hair to the soles of the shoes, all three at exactly the same size and standing on the same level: 1) front view, 2) side view facing right, 3) back view. Relaxed standing pose, arms slightly away from the body, both hands and both shoes fully visible, wide empty space between the three figures.
The character: {a lively seven-year-old Japanese boy, about four heads tall, short messy black hair, thick eyebrows, big round dark-brown eyes, a mustard-yellow short-sleeved T-shirt, navy-blue shorts, white socks, light-blue sneakers}. Nothing in the hands.
The background is one perfectly flat pure green #00FF00, no floor, no shadow on the ground, no gradient. No green anywhere on the character. No text, no letters, no color swatches, no extra heads or props.
```

- 2 人目からは、1 人目の設定画も渡して、`The attached image is another character of the same show: use it ONLY for the style, the line and the proportions, and do not draw that person.` と足すと、線と塗りがそろいます。
- 頭身は、文のとおりには描かれません（「4 頭身半」と頼んで、約 3.6 頭身の絵が届いたことがあります）。**描けた絵で測ります。** 正面の絵で、頭のてっぺんから足の裏までの長さを、頭のてっぺんからあごの先までの長さで割ります。
  はねた髪や、結んだ髪の飛び出しは、頭に入れません。測った数を、人形の `heads` に書きます。

**集中線**（白の上に黒い線。そのまま `lines` に使えます）

```text
Hand-drawn focus lines (speed lines) effect cel from a 1980s-90s TV anime, used over a dramatic close-up: many sharp black ink lines of different thickness and length, coming in from all four edges of the frame and converging toward the center, each line tapering to a fine point. The middle of the picture, an oval about 60% of the height and 45% of the width, is completely empty. Pure white background, black lines only, no grey, no color, no other shapes, no text.
```

**おばけ**（構えの絵を 1 枚目、当たりの絵を 2 枚目に渡す）

```text
Picture 1 and picture 2 are two key frames of the same late-1980s TV anime cel on a green screen. From picture 1 to picture 2, {the character} jabs {the stick} forward very fast. Draw the ONE frame between them as a classic hand-drawn anime smear frame that shows the speed of the jab: the forearm, the hand and {the stick} are drawn as 3 overlapping copies spread along the path, from where they are in picture 1 to where they are in picture 2, all in flat opaque cel paint with black outlines, the copy nearest picture 2 drawn fully and clearly, the other copies simpler and slightly stretched. Add 4 or 5 short straight black speed lines along the jab direction behind the hand. The head, face, hair, body, clothes and legs stay exactly as in picture 2. Background flat pure green #00FF00. Same framing, position and size as the pictures.
```

**けんかの煙玉**（設定画を渡す。3 つに切り分けて使います）

```text
Animation cels of a comical fight cloud, in the style of a 1980s-90s TV anime cel (clean dark outlines, flat cel colors with one shadow tone): the characters from the attached character sheet are brawling, completely hidden inside one big round puffy white-grey dust cloud. Out of the cloud poke a few of their arms and legs ({sleeve colors, socks}), {small objects} and a few little yellow stars. Draw THREE versions of the same cloud side by side in three columns, the cloud the same size and at the same height in each, but with different arms, legs and objects poking out, so they can loop as an animation. The background is a perfectly flat pure green (#00FF00), no shadows on the background, no ground, no text.
```

**稲妻の背景**（反転の `bg` に）

```text
Background art for an over-the-top dramatic moment in a 1980s-90s TV anime, hand-painted cel animation background (poster color paint, visible brush strokes): a stormy night sky in deep indigo, violet and black, with several huge jagged lightning bolts in white and pale yellow that branch and cross behind the center of the picture, glowing edges and a soft bright halo where they cross. Dramatic, symmetrical-ish composition, full frame filled. No people, no characters, no buildings, no ground, no text, no letters.
```

**腕だけを残す**（`arms` の型に。色の地は、その人が着ていない色にします）

```text
Edit this picture. Keep ONLY {the two arms (both sleeves, from the shoulders to the wrists), both hands and the chopsticks}, exactly as they are: same position, same outlines, same colors, nothing redrawn or moved. Paint everything else as one flat solid pure green #00FF00: {the head, hair, the body of the sweater, the skirt, legs and socks}, and the background. Same framing and size.
```

**動物の設定画**（人の「正面・横・後ろ」では、寝た形や四つ足の体が決まらない。作品で使う姿勢を、そのまま並べて頼む。2 人目からは、1 人目の設定画も渡して「絵柄だけに使う」と書く）

```text
Draw the model sheet of {a very big, heavy, middle-aged ginger tabby cat}, like an experienced animator who has watched real {cats} all his life, in the style of a hand-drawn Japanese TV anime of the late 1980s to early 1990s (clean dark outlines of slightly varying thickness, flat cel paint colors with exactly one hard-edged shadow tone, no gradients). ONE animal only, drawn THREE times with wide empty space between the drawings:
1) {FAST ASLEEP}, the largest drawing, seen {from the front at its own eye level}: {where the head, the back, the belly, the legs and the tail lie; which parts are pressed flat against the floor by the weight}.
2) STANDING on four legs, seen exactly from the side, facing right, whole body.
3) Head and chest from the front, {awake, looking straight at us}.
The same animal in all three: {the fur colors; the number and place of the stripes: three short ones on the forehead, two on each cheek, three rings on the tail}. Volume and weight come from lines that overlap ({the haunch in front of the back, one soft fold tucked behind another}) and from markings that wrap around the round body. It must never look like a flat paper cut-out, a sticker or a toy. The background is one perfectly flat pure green #00FF00, no floor, no shadow, no text.
```

**ぐるりと見回した部屋の絵**（回り込みの部屋の絵。1 枚目に下絵、2 枚目に色と描き方の見本を渡す。縦横比は下絵と同じにする）

```text
Image 1 is a 3D layout of {a small Japanese living room} seen as a very wide cylindrical panorama from the middle of the room (flat plain shapes, no people). Because it is a panorama, straight beams, rails and ceiling boards look curved; keep those curves exactly. Repaint image 1 as one finished hand-painted anime background painting of exactly this panorama, in the same style, colors and lighting as image 2. LAYOUT: keep the projection, the perspective and the framing of image 1 exactly. Every wall corner, pillar, beam and window frame stays at exactly the same place, size and curved shape as in image 1, so that the painting lies exactly on top of image 1. Do not straighten the curves, do not zoom, do not crop, fill the whole picture to every edge. ROOM, from left to right: {the bookcase wall, the window wall, the door wall}. No people, no {table}, no text, no logos, no frame.
```

**物を消して、影だけを残す**（描けた部屋の絵を 1 枚目、物のない下絵を 2 枚目に渡す）

```text
Edit image 1: make {the television and its stand} INVISIBLE, but leave their SHADOWS on the wall and on the floor exactly where and how they are. Where {the television and its stand} were, paint the wall, the baseboard and the floor that were hidden behind them, with every line running exactly as in image 2, the 3D layout of the same panorama without {the television}. Everything else in image 1 stays exactly as it is, pixel for pixel: same place, same size, same colors, same curved lines. Do not add any new object.
```

**同じ物を、別の所から見た絵**（その所からの下絵を 1 枚目、部屋の絵からその物を切り出した絵を 2 枚目に渡す）

```text
Image 1 is a 3D layout of one camera view of {the corner of a room with a television on a stand} (flat plain shapes). Repaint image 1 as a finished hand-painted anime background painting. {The television and the stand} must be the SAME objects as in image 2, now seen from {the front left}: same design, same colors, same material. In image 1 you also see {the side panel}: paint it in the same {wood} as in image 2, a little darker, in shade. Image 2 is cut from a panorama, so its straight lines look a little curved; in your painting every edge is straight, as in image 1. LAYOUT: keep the camera, the perspective and the framing of image 1 exactly, so that the painting lies exactly on top of image 1. No people, no new objects, no text, no frame.
```

- 見回した絵は、とても横長の下絵を渡しても、3:2 などの決まった縦横比で返ってくることがあります。下絵を、頼める縦横比で作っておきます（celkit の下絵は、16:9・3:2・4:3・1:1 などにそろえてあります）。
- 返ってきた絵は、下絵に重ねて、柱と壁の角がずれていないかを見ます。のばして合わせず、描き直してもらいます。
- 残す所と塗りつぶす所を、両方とも言葉で並べると外れにくくなります。
- 人が小さく写っている絵は、その人の所を切り出して大きくしてから渡し、描けた型を元の場所へ戻します。
- 「はじく」「食べる」のように、ほかの物の名前が入る言葉を書くと、その物まで描かれます。別の絵で重ねる物は「描かない」と書きます。

### 下絵の形や模様を、写させない

場所・大きさ・カメラを決めた簡単な下絵（丸や四角を組んだ人形や動物）を渡すと、画像 AI は、その**単純な形・色・模様まで、そのまま写す**ことがあります。丸を重ねただけの猫、同じ太さの帯のようなしま、下絵の色のままの服、などです。
頼む文で「本物らしく」と足すだけでは、なかなか直りません。下絵のほうを、次の 3 つのどれかに替えます。上から順に試します。

1. **描けた設定画を切り貼りした下絵にする**。形と模様が、設定画といちばんそろいます。設定画から近い姿勢の絵を切り抜き、決めた場所・大きさに置いて渡します。
2. **灰色の粘土の下絵にする**。色も、しまも、顔も入れません。3D の人形（`celkit previz`）や、灰色の丸で足ります。設定画も一緒に渡します。
3. **下絵を渡さず、文だけで頼む**。設定画だけを渡し、姿勢と向きを文で書きます。場所と大きさは、描けたあとに `film` の `at` と `width` で決めます。

切り貼りした下絵を渡すとき（1 枚目に設定画、2 枚目に下絵）:

```text
Image 2 was put together from the finished drawing of image 1 itself, already at the right size and place. Keep that drawing: the same {cat}, the same proportions, lines, colors and markings. Redraw it cleanly at this size and change ONLY this: {what is different in this pose}.
```

灰色の下絵を渡すとき:

```text
The {cat} in image 2 is only a stand-in, lumps of plain grey clay without fur, stripes, colors or anatomy. It shows the camera, the place in the frame, how big it is and the pose; keep those. Do NOT trace the clay: its contours are too smooth and too simple, and grey is not a color of the {cat}. In its place draw the real, living, heavy {cat} of image 1, with bones, muscles and loose skin under the fur; the contour may go a little outside or inside the clay wherever a real body does. Colors, markings and face come only from image 1.
```

### 乗る人と、乗り物や動物は、別の絵に分ける

猫の背中に子どもが乗る、馬に人が乗る、というカットでは、くっついて一緒に動く間も、**別々の絵で描かせます**。

- 1 枚に描かせると、描くたびに 2 つの大きさの比が変わります。別々なら、`film` の `width` 1 つで、どのカットでも同じ比にそろえられます。
- 乗る人の層を、`"on"` で乗り物の層につなげば、一緒に動きます（[部品を体につなぐ](reference.ja.md#描いた絵と背景だけで撮るcelkit-film)）。手や足が、乗り物の向こう側へ回る所は、奥の手足だけを別の層にします。
- 大きさの比がまだ決まっていない下見の段でも、先に分けておけば、絵を描き直さずに変えられます。

## 段ごとの点検表

段の始めに読み、終わりに確かめます。段ごとに止めて、人が見てから次へ進むと、作り直しが減ります。

### どの段でも、始める前に

- このカットで見せたい表現を、1 行で書く。作りやすさや、現実の数字（速さや距離）に合わせて、その表現を外していないかを見る。
- 何が正しいかを先に書く。同じ物は、同じ所・同じ大きさ・同じ向き。変わってよいのは、カメラの動きと、決めた表現だけ。

### 話と配置（コンテ）

- カットごとに、**「誰が、どこにいて、どちらを見ているか」** を 1 行で書く。前後の位置（手前・奥）と、画面の左右の両方。見る人の目の先に、相手や物がいるか。
- **前のカットの終わりから、時間が戻っていないか。** 同じ動きを別の所から見せ直すカットは、とくに。
- **全員が 1 枚に入る絵を、1 つ決める**（はじめか、いちばん大事な所のすぐ前）。1 人ずつの寄りだけでつなぐと、どこに誰がいるかが伝わらない。
- 人を別々の場面フォルダで作るときは、上から見た地図を 1 枚描いて、立つ所と向きと、カメラの所を、全員分そこに書く。

### 設定画（人形より先）

- **プリビズの人形より先に、設定画を作ったか。** 人形の頭身（`doll.heads`）は、描けた設定画で測って決める。あとから設定画が届いて頭身が違うと、プリビズ・下絵の紙・頼む文が、全部作り直しになる。
- 正面・横・後ろの全身が、同じ大きさで並んでいるか。字や小物が入っていないか。頼む文は「[画像 AI への頼み方](#画像-ai-への頼み方)」のはじめ。
- 動物は、正面・横・後ろでなく、作品で使う姿勢（寝る・立つ・顔の寄り）を並べたか。寝た形は、立った絵からは決まらない。頼む文は、同じ所の「動物の設定画」。

### 下見（プリビズ）

- **図形や模様だけの抽象的な絵でなければ、プリビズから始めるのをすすめる。** 走る・歩く・踊るのように体が動くカットは、とくに。コードで手足を描いて動かすときも同じ。
  道具がなくても、棒人間を 6〜12 枚描いて `celkit film` で流せば足りる（[reference.ja.md](reference.ja.md#はじめに決める-3-つのこと層の分け方プリビズカメラと背景) の「はじめに決める 3 つのこと」）。
- 動きの分からない物や、道具を持つ動きは、実物の動画を見てから形を決める。
- 人形のひざとつま先が、体と同じ向きか。手首が折れすぎていないか。
- その場で向きを変える所は、足を踏みかえているか。体の向き（`face`）だけを回すと、回る台に乗ったように見える（[reference.ja.md](reference.ja.md#1-歩ずつ決める足運びprevizsteps) の「その場で向きを変える」）。
- 手の形が、持つ物に合っているか。箸とばちでは、握り方が違う。**描いた絵は下絵の人形に従う**ので、ここのまちがいは全部の絵に出る。
- 大きく引くカットは、背景の絵 1 枚の上でカメラを引く。画像 AI に「引いても中身が合う絵」を何枚も描かせる計画にしない。

### 原画

- **手に持つ物は、手の所を拡大して 1 枚ずつ見る。** 本数、持ち方、手を突き抜けていないか。1 本ずつ、どこから手に入って、どこへ抜けるかをたどる。
- **遠くへ手を伸ばす絵は、体ごと伸びているか。** 腕だけが長く伸びていると、腕が抜けたように見える。腰は低く残し、反対の手やひざで体を支え、肩・頭・背中が、手と同じ方へ出る。
  頼む文にも、「腕を伸ばす」だけでなく「腰は残し、左手で床を支え、肩と頭を前へ出して、右手をいっぱいに伸ばす」のように、体の動きを書く。下絵の棒人間も、背骨から傾ける。
- **隣の絵と重ねる。** 前のカットの終わり、後のカットの始め。同じ物の所・大きさ・向きが合っているか。
- **形が大きくちがうポーズ（しゃがむと跳ぶ、など）は、紙を分ける。** 1 枚の紙にまとめると、人の大きさがそろわないことがある。`keys` に `"c1@2"` と書くと、同じカットの 2 枚目の紙になる。
- **前後の表を作る。** 縦にカット、横に重なる物（人と机、棒と的など）を並べ、どちらが手前かを書く。1 つのカットの前後を直したら、同じ組み合わせのカットを、この表で全部見る。

### 部品と重ね

- **動く人・動物・乗り物と、動かない背景（地面・柵・建物）は、必ず別の絵・別の層にする。** 1 枚に描くと、体を揺らしたときに、後ろの柵や地面まで曲がる。
- 机の前に座る人は、足は机の下、腕は机の上。体 → 机 → 腕の順に重ねる（[reference.ja.md](reference.ja.md) の「体 → 机 → 腕の順に重ねる」）。
- 動かす部品は、隠れて見えない所まで描いてもらう。動いたときに、そこが見える。
- 切る線は、切る前の元の絵を見て決める。

### 中割り

- **Nano Banana 3 で描いたか**（2026 年 12 月の時点でのおすすめ）。コードで描いた手足、原画を曲げて作った間の絵、手元にあった別の画像 AI で、代わりにしていないか。
- **枚数は足りているか。** 動く所は、1 秒に 12 枚（2 コマ打ち）、少なくても 8 枚（3 コマ打ち）。`celkit film` が「平均 6 コマ打ち」のように ⚠ を出したら、足りていない。
  間の絵を足すか、尺を短くする。髪や布の揺れなら、3 枚を `"wind1/wind2/wind3 2 60"` のようにくり返す。

練習と、よくある失敗の直し方は [examples/nakawari](../examples/nakawari/README.md)（お辞儀の原画 2 枚と中割り 6 枚）。

- 割りは、文だけでなく下絵（棒人間）で渡したか。原画と原画の間ごとに 1 枚の紙にまとめたか。確かめた原画を描き直していないか。
- 走りと跳びは、2 コマ打ち（`"step": 2`）で描いたか。3 コマ打ちだと、かくかくして見えやすい。
- 1 枚ずつ大きくして、目で見る。とび・止まり・大きさの変化がないか。目や口の表情が、1 枚だけ変わっていないか。
- `--edit` のはじめに、人形からずれていた絵の ⚠ が出たら、その絵のコマを `--frames` で並べて、前後と大きさ・位置がそろっているかを見る。
- 直す前に、そこが画面に映るかを見る。画面の外や、小さく一瞬だけの所は、深追いしない。

### 背景

- **カメラの動きを決めてから描いたか。** `celkit bgguide` の範囲と px で頼んだか（[カメラの動きに合わせた背景](#カメラの動きに合わせた背景)）。
- はじめ・まん中・終わりのコマで、絵のはしが見えていないか。いちばん寄った所で、ぼけていないか。
- 動くカットは、最初と最後のコマを見る。物が二重になっていないか。
- 金網や手すりの向こうに町や空が見えるカットで、カメラを動かすなら、**柵と景色を別々の絵に描いたか**。`previz --bg` の ⚠ が、分けるカットと、書く行を知らせる。
- `previz --bg` の下絵から描いた絵は、下絵の線を重ねた図（`src/previz/bg/<カット>_paint_check.png`）を見る。色の見本に別の場所の絵を渡すと、構図まで似て、下絵からずれることがある。
- **となりのカットと、空の色・光の色がそろっているか。** カットごとに描かせると、同じ夕方でも、赤みや明るさがずれる。終わりのコマと始めのコマを並べて見る。ずれるなら、先に決めた 1 枚を、色の見本として渡す。
- 横に流すカットで、地面が 2 つの層に分かれていないか。
- 奥行きで速さの違う流しは、アニメの見どころなので残す。

### 撮影と効果

- 光や集中線や揺れの場所は、下絵の計算の位置でなく、**描いた絵**の上で測って決める。
- 街灯や窓の灯りは、パッと出さず、10 コマほどで明るくしたか（層の `alpha` と `"blend": "add"`。[説明書](reference.ja.md#描いた絵と背景だけで撮るcelkit-film)の「ふわっと出す・灯りをともす」）。電気がつく瞬間や、当たりの光は、パッと出してよい。
- 差し込む光（`light`）の前を、暗い服の人が通っていないか。光の筋が人の上にのって、すけたように見える。
- 明暗の切りかえは、1 秒に 3 回まで。
- 差し込む光・にじみ・ボケ（`light`・`bloom`・`blur`）は、入れるかどうかを作品ごとに決める。入れるとやわらかく今風になり、線と色のくっきりしたセル画らしさは弱くなる。
  80〜90 年代の見え方をねらうなら、まず入れずに撮る。迷ったら `celkit film <場面> --plain` で入れない版も撮り、並べて見る（[説明書](reference.ja.md#撮影の仕上げlightbloomblur)）。

### 編集と間

- 大事な動きの前と後に、溜めがあるか。
- **つなぎ目の一覧（`joins.jpg`）を見たか。** 前のカットの終わりと、次のカットの始まりが並んで出ます。絵を描く前の下見から、毎回見ます。
  見るのは、姿勢・向き・大きさ・空と光の色・持ち物、それと**気持ち**（前のカットで気づいたことを、次の頭でも知っている顔か）。[見方](reference.ja.md#カットのつなぎ目を見る)。
- **となりのカットのカメラが、似すぎていないか。** 同じ人を、ほとんど同じ大きさと向きで続けると、絵が一瞬とんだように見える。大きさ（寄りと引き）か、向きをはっきり変える。
- 物の行き先が、カットをまたいで続いて見えるか。急に別の人の手に渡っていないか。
- 間を直すときは、絵を描き直す前に、止める長さと順番を変えてみる。`film` の効果と音は「層:絵」で時刻を書けるので、コマ数を変えてもついてくる。

### 音と声

- 言い争う・ぶつかる・驚く場面に、声があるか。
- 台詞は、1 つずつ決めたコマに置く（`celkit voicecut` と `"align": "voice"`）。まとめて作った声は、台詞の間が絵と合わない。
- 全部をつないだときに出る「音の大きさ」を見たか。小さすぎるなら `"loudness": -14` でそろえる（[説明書](reference.ja.md#全体の音の大きさloudness)）。
- 当たりが 1 回なら、音も 1 回。台詞の終わりが、カットの終わりを越えていないか。
- 盛り上げるためだけの音は、うるさいだけのことがある。外した版と聞き比べる。

### 見せる前

- **初めて見る人の目で、頭から通して見る。** カットごとに「誰が、何をして、物はどこへ行ったか」を 1 行で書く。書けない所は、伝わっていない。
- 絵が切りかわる所の前後と、カットのつなぎ目は、1 コマずつ見る。動画を書き出さなくても、`celkit film <場面> --only c2 --frames 40-60`（プリビズの場面は `celkit previz <場面> --edit --only c2 --frames 40-60`）で、
  続きのコマが 1 枚に並びます。鳴り始める音の名前も出るので、当たりのコマと音が合っているかも、ここで見ます。
- 直したときは、前の版と全部のコマを比べ、変わったのが狙った所だけかを確かめる。
- AI に見てもらうなら、先に「セルアニメなので、2〜3 コマ打ちの動き・止め絵・口だけの動きは、わざとです」と伝える。伝えないと、アニメの見せ方まで「かくかくしている」「止まっている」と直させようとする。

## よくある失敗

| 見えること | 本当の原因 | 直し方 |
|---|---|---|
| 机の手前に、足が出ている | 体と腕が 1 枚の絵で、机の前か後ろにしか置けない | 体 → 机 → 腕に分ける。同じ机のほかのカットも、一度に直す |
| 物が、急に消えた・瞬間移動した | 速すぎて、溜めも、当たりの位置合わせもない | 当たって沈む所と、離れ始めの 2 コマをゆっくりにする |
| 飛んだ物が、次のカットでもどっている | 角度を変えたくりかえしが、くりかえしに見えていない | 1 回の動きを続けて見せるか、ポーズと位置をそろえる |
| 箸や棒が、手を突き抜けている | 下絵の人形の手が、持つ物に合っていない | 人形の手を作り直す。合う手の写真を見本に渡す |
| 髪やしっぽを揺らすと、後ろの柵や地面まで曲がって動く | 動く人・動物と背景を 1 枚の絵に描き、その絵に網（`rig`）をかけた | 人・動物だけの絵と、背景の絵に分ける。背景は、人の後ろになる所も描いておく |
| 紙芝居のように、かくかくして見える | 絵の枚数が足りないまま、尺をのばした（6〜8 コマ打ち） | 間の絵を足す・尺を短くする・止める所を決めて止める・少ない枚数をくり返す |
| 立っている人が、カメラの動きで地面の上をすべる | 人と地面の `depth` が違う。または、奥へ続く道の絵を横に流した | 人の `depth` を地面とそろえる。横に流すカットは、真横から見た長い絵を描く |
| 走りや歩きがぎこちない、足がすべる | 動きを確かめる前に、仕上げの絵を描いた | 棒人間のプリビズに戻って動きを直し、それに重ねて描く |
| 走ってきて、ぴたっと止まりすぎる。重さがない | 走りの歩幅のまま、次の絵で立っている | 最後の 2 歩で歩幅をつめ、足が着くたびに腰を落とす。止まったあとも、沈んで戻る絵を足す（プリビズなら `steps`） |
| 止まったあとに、しゃがんだように見える | 沈みの原画を、いちばん低いコマより遅い所に置いた | `celkit previz` が出す「腰がいちばん低いコマ」に、沈みの原画を置く |
| 背景の夕日と、人物に当たる光や影の向きが逆 | 背景の説明（`bg.say`）に書いた日の左右と、下絵の日（`set.sun`）が違う | `say` に左右を書かない。`--bg` が出す日の向きと ⚠ を見る |
| 1 枚だけ、顔の向きや手の形が飛ぶ | 人形との重なりの数だけを見て、置いた | `_check.png` で、となりの絵と 1 枚ずつ見比べ、飛んだ紙を描き直す |
| 動物や人が、丸や帯を組んだような単純な形・模様で描かれる | 渡した下絵の形と色を、そのまま写した | 描けた設定画を切り貼りした下絵か、灰色の下絵に替える（[写させない](#下絵の形や模様を写させない)） |
| 体の揺れが、パタパタして見える | 同じ 2〜3 枚を、同じ間で行き来させている | 1 回ごとに小さく、ゆっくりにして止める（[表の見本](reference.ja.md#動きの表の見本登る揺れて止まる人がはね飛ばされる)） |
| 登っているのに、すべって上がっていく | 体が、ずっと同じ速さで動いている | 手を伸ばす間は止め、引き上げる間だけ動かす（同じ見本） |
| 人や動物が、地面から浮いて見える | 緑の地に「影なし」で描かせたまま、重ねた | 影だけの層を、足もとに置く（[足もとの影](reference.ja.md#足もとの影)） |
| 足音が、同じ間で「タン、タン」と続いて軽い | 全部の足音が同じ大きさ・同じ間 | 走り出しは間を長く、踏み切りと止まりの足は大きく鳴らす |
| カメラが動くと、金網や手すりと、その向こうの町が、二重に見える | 近い柵と遠い町を、1 枚の絵に描いた。ちがう速さで動くので、どちらかが合わない | 「柵のない背景」と「柵だけ」の 2 枚に分けて描く（`previz.bg` の `fg`。[説明書](reference.ja.md#プリビズのカメラに合う背景celkit-previz---bg)） |
| 手を伸ばした絵が、腕だけ長く見える | 頼む文と下絵で、腕だけを伸ばした | 腰は残し、反対の手で支え、肩と頭も手の方へ出す。下絵の背骨から直して、描き直す |
| 灯りが、急にパッとつく。光の絵が、下の絵を白く隠す | 出すコマだけを決めて、濃さを変えていない。ふつうの絵として重ねた | 層に `alpha` の並びと `"blend": "add"` を書く |
| 回り込みや寄りで、物が二重になる | 隣のカットの絵を別々に描いた。または、描いた場所から見えない面に、手前の物の色が貼られた | 作る前に隣の絵と重ねて合わせる。物だけを別の絵に分ける（どれを分けるかは `celkit previz --bg` が知らせる。[回り込み](#回り込み)） |
| カメラを振ると、背景のはしが見える。寄ると、背景がぼける | 画面ちょうどの大きさで、カメラを決める前に描いた | カメラを決め、`celkit bgguide` の範囲と px で描き直す（[カメラの動きに合わせた背景](#カメラの動きに合わせた背景)） |
| 中割りの手足が、紙人形や積み木のように動く | 間の絵を、コードで描いた・原画を曲げて作った | 棒人間の下絵を渡して、Nano Banana 3 に描かせる（[原画と中割り](../README.md#原画と中割りを描かせるcelkit-draw)） |
| 引いていくと、町や部屋が途中で変わる | 寄り・途中・引きの背景を、別々に描かせた | 背景は 1 枚にして、その上でカメラを引く |
| 直すたびに、別の所がおかしくなる | 合わない絵を、のばす・混ぜる・塗るなどのコードで隠している | 隠すのをやめて、元の絵や部品を直す |
| 絵と声が、少しずつずれる | まとめて作った声を、そのまま敷いている | 台詞ごとに切って、決めたコマに置く |
| 直したはずの所が、まだ残っている | 言われた秒に映るカットが 2 つあった。同じ作りのカットがほかにもあった | その秒の全部のコマと、同じ作りのカットを、先に書き出す |

## 不具合が出たときの手順

1. **止まって、書く。** 何秒の、どの物が、どう見えるか。
2. **そのコマを大きくして見る。** 部品ごとに色を変えて重ねると、どの絵から出ているかが分かる。
3. **元をたどる。** 計画 → 下絵の人形とカメラ → 頼んだ文 → 描いた絵 → 切り方と重ねの順 → 効果の場所。上から順に、どこで食い違ったかを見る。
4. **同じ元から作った所を、全部書き出す。**
5. **元を直す。** 出た所だけを隠さない。
6. **前の版と全部のコマを比べる。** 変わったのが狙った所だけかを確かめる。
7. **同じ所を 2 回直したら、作り方そのものを見直す。**
