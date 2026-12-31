# celkit — セルアニメの撮影台を、コードでなぞる

[English](README.en.md)

動画を作る AI を使わずに、昔のセルアニメと同じ作り方で短いアニメを撮るための道具です（[そのよさと、ほかの道具との違い](#動画生成-ai-を使わずに作るよさ)）。

[![家より大きい猫が、通学路をふさいで寝ている短編「とおせんぼ」の見どころ](docs/media/toosenbo.webp)](docs/media/toosenbo.mp4)

短編「とおせんぼ」の見どころです。すぐ下で、音つきの 30 秒を再生できます（出ないときは [動画のファイル](docs/media/toosenbo.mp4) へ）。絵は画像 AI が描き、celkit が重ねて、動かして、撮りました。
celkit をはじめて使う Claude に、このリポジトリの説明書だけを渡して作らせ、仕上げに 4 か所を直しています。

https://github.com/user-attachments/assets/79b789da-d5a7-43de-9da0-66644b707ed2

- 絵を層（空・背景・人物・手前の物）に分けて、**本当に前後の距離をとって** 並べ、Three.js のカメラで撮ります。カメラが動くと、手前の層は大きく、奥の層は少しだけずれて見えます（昔の撮影台のマルチプレーンと同じ見え方）。
- 台詞の声から 1 音ずつの時刻を取り、24 コマ/秒で口の絵を差し替えます（日本語）。
- 場面ごとの違いは、すべて場面のフォルダの `scene.json` に書きます。同じ場面からは、何度書き出しても同じ映像になります。
- 層を斜めから見せる「メイキング」も、同じ場面から書き出せます（層を 1 枚ずつ置いていく、光のあり・なしを比べる、など）。

## celkit で作った作品

AI のエージェントが celkit で作った作品です（人が見て、直しを頼みながら作ったものもあります）。動く絵は、どれも本編から数秒を切り出して小さくしたもので、音は入っていません。

### Claude が作った短編

| **帽子を追いかけて** | **だるまさんがころんだ** | **さいごの一個** |
|:---:|:---:|:---:|
| ![海辺の道で、飛ばされた帽子を追いかけて走る女の子](docs/media/boushi.webp) | ![だるまと並んで走る男の子が、急に止まって土煙が上がる](docs/media/daruma.webp) | ![顔を突き合わせてにらみ合う二人が、煙玉の中の取っ組み合いになる](docs/media/karaage.webp) |
| 走る絵は描いた絵の差し替え、海と道は別々の速さで流しています | 走って、急に止まって、土煙。掛け声の字も動きに合わせて出しています | 最後のからあげをめぐるけんか。80〜90 年代のアニメの大げさな表現を入れました |
| **はじめの一打** | **屋上のダンス** | **汽車を追いかける** |
| ![はちまきの女の子が太鼓を打ち、カメラが祭りの町まで引いていく](docs/media/taiko.webp) | ![夕方の屋上で踊る、ポニーテールの女の子](docs/media/odori.webp) | ![夕焼けの鉄橋を走る汽車を、三人の子どもが追いかける](docs/media/kisha.webp) |
| 太鼓を打つ所から、祭りの町が見えるまでカメラを引きます | 3D の人形で動きを決めて、その上に絵を描かせました | 汽車・煙・子どもを、別々の層で動かしています |
| **どうぞ、が言えない** | **こたつの猫** | **呼び方** |
| ![つり革につかまったおばあさんが、笑って返事をする](docs/media/seki.webp) | ![おばあさんが、編み上がった赤いマフラーを猫に巻く](docs/media/kotatsu.webp) | ![夕焼けの川べりで、女の子が男の子を見上げて話しかける](docs/media/yobikata.webp) |
| 電車で席をゆずる話。台詞に合わせて口の絵を替え、字幕を出しています | 編み物をするおばあさんと猫。台詞と、猫の心の声が入ります | 夕焼けの川べりの、二人の掛け合い |
| **夜の踏切** | **夕暮れの列車** | |
| ![雨の夜、傍らに立つ人の前を電車が通りすぎ、踏切の赤い灯りが点滅する](docs/media/fumikiri.webp) | ![列車の窓の夕焼けが流れ、トンネルに入って暗くなる](docs/media/train.webp) |  |
| 灯りを 1 つずつ層に分けて、警報の赤や街灯を点けたり消したりしています | 窓の外の景色を流して、トンネルに入ると暗くなります |  |

### Codex が作った短編

| **うさぎの星返し** | **ひとすくい** | **雨のおかえし** |
|:---:|:---:|:---:|
| ![赤いマフラーのうさぎが、大きな月の前で屋根から屋根へ跳ぶ](docs/media/hoshigaeshi.webp) | ![額の絵から乗り出した黒猫が、金魚をとなりの海の絵へ放る](docs/media/hitosukui.webp) | <img src="docs/media/okaeshi.webp" width="200" alt="フェルトのうさぎが、小鳥に赤い傘を差しかける"> |
| 切り紙のようなうさぎが屋根の上を走ります。絵もコードで描いています | 額の絵の黒猫が、となりの絵へ金魚を放ります。絵もコードで描いています | フェルトの人形のような絵を、部品ごとに動かしています |

### Antigravity が作った短編

| **紙のクジラ** | **真夜中のラーメン猫** |
|:---:|:---:|
| ![月の前を、切り絵のクジラがゆっくり横切る](docs/media/kujira.webp) | ![はちまきの黒猫がラーメンを出し、三毛猫が目を輝かせる](docs/media/ramen.webp) |
| 切り絵の町の上を、クジラが横切り、窓に灯りがともります | 湯気は、描いた絵の差し替えです |

### キャラクター・ライブ・解説動画（Claude）

| **先生** | **あかり** | **ハルト** |
|:---:|:---:|:---:|
| ![先生の表情が、考える顔からためらう顔に変わる](docs/media/sensei.webp) | ![あかりが笑い、それから考える顔になる](docs/media/akari.webp) | ![ハルトが照れて横を向き、それから悲しそうに下を見る](docs/media/haruto.webp) |
| 目・眉・口・髪を部品に分けて描き、気持ちに合わせて動かします | 喜んで笑い、考えます | 照れて顔をそらし、しょんぼりします |
| **その場で話す（ハルト）** | **その場で話す（あかり）** | **解説動画** |
| ![友だちの言葉に、ハルトが笑って返事をする](docs/media/live_haruto.webp) | ![髪どめをほめられたあかりが、照れて笑って返事をする](docs/media/live_akari.webp) | ![先生とあかりが、お辞儀の絵で中割りを説明する](docs/media/kaisetsu.webp) |
| ブラウザのキャラと話せます（試作、`celkit live`） | 返事に合わせて、口・表情・体が動きます | 作ったキャラ二人の掛け合いで説明します（`celkit narrate`） |

**先生・あかり・ハルトの 3 人は、だれでも自由に使えます**（celkit と同じ MIT ライセンス）。部品に分けた絵が [examples/narration](examples/narration) の `teacher`・`akari`・`haruto` に入っていて、解説動画の話し手にも、その場で話す相手にもできます。

絵柄は、画像 AI への頼み方や、コードでの描き方で変えられます。作り方は、下の「自分の場面を作る」と「大げさな表現の場面を撮る」にあります。

## 動画生成 AI を使わずに作るよさ

celkit は、画像 AI に**絵**を描かせることはあっても、**動き**は AI に任せません（自分で描いた絵だけでも作れます）。
どの絵を何コマ見せるか、カメラをどう動かすかは、場面のファイルに書いて決めます。そのため、次のことができます。

- **動きと間（ま）を、1 コマずつ決められます。** 溜めて、一気に動かして、止める。その長さを 1/24 秒ずつ変えられます。
- **気になる所だけを直せます。** 口の絵 1 枚、手前の層 1 つだけを替えて撮り直せば、ほかの所は変わりません。
- **顔や服が、途中で変わりにくくなります。** 同じ絵と部品を使い回すからです。描き足す中割りも、1 枚ずつ見て、外れたら描かせ直せます。
- **何度でも撮り直せます。** カメラ・光・間を変えて撮り直すのに、AI は要りません。
- **作った物が残り、次に使えます。** キャラ・背景・口の絵は、次の短編にも、解説動画にも使えます。
- **どう作ったかを見せられます。** 層を 1 枚ずつ置いていくメイキングも、同じ場面から撮れます。

そのかわり、**手間はかかります。** 動きを自分で考えて、絵をそろえるからです。
文を書くだけで 1 本できる手軽さや、水・煙・布がなめらかに動き続ける映像は、動画生成 AI のほうが向いています。

### 中割りを自動で作る道具との違い（RIFE・FILM など）

2 枚の絵の間を、自動で作る道具もあります。同じ女の子のお辞儀で、見比べました。

![お辞儀の途中の絵の見比べ。FILM は頭の形がくずれ、RIFE は頭が二重に透け、celkit は形を保っている](docs/media/nakawari_hikaku.webp)

- **上の 2 段（FILM・RIFE）**: 左右の 2 枚を背景ごと渡して、間を作らせました（2026 年 12 月、fal で実行）。頭が、背の高さの 2 割ほど動きます。
- **下の段（celkit）**: 棒人間の下絵で姿勢を決めて、お辞儀の 8 枚を 1 枚の紙にまとめて画像 AI に描かせました。その 3〜6 枚目です。
- 左右の絵が上の段と下の段で違うので、まったく同じ条件ではありません。道具の版や設定でも、結果は変わります。

| 道具 | 間の絵の作り方 | 向いている所 | 中割りに使うときに気をつける所 |
|---|---|---|---|
| **celkit**（`celkit draw`） | 棒人間の下絵で姿勢を決めて、画像 AI に描かせる（自分で描いてもよい） | 体が大きく動く所。「頭が弧を描く」「ゆっくり動き出す」を決められる | 手間がかかる。外れることもあり、描かせ直しながら選ぶ |
| [RIFE](https://github.com/hzwer/Practical-RIFE) | どこがどこへ動いたかを読み取り、2 枚の絵を動かして混ぜる | できた動画のコマを増やして、なめらかにする。速く、アニメ向けに調整した版もある | 間の姿勢は選べない。試しでは、大きく動く所で頭が二重に透けた |
| [FILM](https://github.com/google-research/frame-interpolation) | 同じように、2 枚の絵を動かして混ぜる | よく似た 2 枚の写真の間 | 間の姿勢は選べない。試しでは、大きく動く所で頭の形がくずれた。配り元の更新は 2025 年 10 月で終わっている |
| 動画生成 AI に、はじめと終わりの絵を渡す（[ToonCrafter](https://github.com/Doubiiu/ToonCrafter)・[AnimeGen](https://huggingface.co/aidealab/AnimeGen-I2V) など） | 間の映像を、AI が新しく作る | 間の動きも AI に任せたいとき | どの姿勢を、どのコマに置くかを決めにくい。試しでは、目の色や髪留めが途中で変わった（ToonCrafter は下の絵。AnimeGen は軽い版だけ試した） |

FILM は、動きの小さい所（試しでは、頭の動きが背の高さの 1 割くらいまで）なら、きれいに間の絵になりました。小さく動く所は自動で、大きく動く所は描く、という分け方もあります。

動画生成 AI の例として、ToonCrafter に左向きと右向きの横顔 2 枚と、「正面を通って振り向く」という文を渡して、振り向きを作らせました。出てきた 16 枚を、抜かずに並べています。

![ToonCrafter が作った振り向きの 16 枚。正面を通って振り向いているが、向きが変わる間だけ目が茶色になっている](docs/media/tooncrafter_furimuki.webp)

- **よい所**: 正面の絵を渡さなくても、正面に近い顔を通って振り向きます。頭がくずれたり、二重に透けたりしません。
- **気になる所**: 向きが変わるのは 5〜9 枚目だけで、残りはほとんど横顔のままです。その間、目の色が青緑から茶色に変わって、また戻ります。
- **正面の絵も渡した場合**: 31 枚にして 2 回試すと、正面のまま止まる長さが、約 20 枚と約 10 枚に分かれました。
- 2026 年 12 月に、512×320 で試しました。上の絵は、文のあり・なしと乱数を変えて作った 4 本のうち、いちばんなめらかに回った 1 本です。

celkit での描かせ方は、下の「[原画と中割りを描かせる](#原画と中割りを描かせるcelkit-draw)」にあります。

## できること

- **層を奥行きに並べて撮る**: カメラの横移動・寄り・引き。層ごとに、ずらす・揺らす・網で曲げる（人の体のしなり）・雪などの粒・光のにじみを付けられます。
- **繰り返しの絵**: 歩きなどの絵を回し、足の運びに合わせて背景を流します。電車の窓の外を流すこともできます。
- **口と目**: 日本語の台詞は、声から 1 音ずつの時刻を取って口の絵を選びます。声の大きさだけで開け閉めする昔ながらの口パクもあり、こちらは言葉を選びません。まばたきや、時刻で顔を替えることもできます。
- **気持ち**: 「疲れ」「照れ」のような気持ちを時刻や台詞に置くと、目と口の絵の選び方・変わる順番・頭と肩の位置・呼吸の速さと深さ・気持ちが変わったときの体の動き（ため息など）・声の口調を、気持ちの辞書（`celkit/moods.json`）から決めます。
- **カメラに合わせた背景**: カメラの動きをたどって、背景をどこまで広く・何 px で描くかと、画像 AI に渡す文を出します（`celkit bgguide`）。
- **原画と中割り**: 立った絵と、深くお辞儀した絵。その間の絵を、棒人間の下絵どおりに画像 AI に描かせて、切り分けて並べます（`celkit draw`）。自分で描いた絵も同じように並べられます。セルアニメでいちばん手間のかかる所なので、練習用の作例を入れました（下の「原画と中割りを描かせる」）。
- **声と音**: 台詞の声は、Gemini の音声合成か VOICEVOX で作るか、ほかの道具（ElevenLabs・Seed Audio 1.5・Irodori-TTS など）で作った音や、自分で録った音を置きます（下の「声と音を作る道具」）。心の声、字幕、効果音や環境音を時刻に置いて混ぜることもできます。
- **メイキング**: 層を斜めから見せる、1 枚ずつ置いていく、光のあり・なしを左右で比べる、カメラに写る絵を小窓で見せる、を同じ場面から撮れます。
- **大げさな表現**: 溜め・おばけ・当たって沈む・集中線・黒コマ・反転・寄り引きを、絵の差し替えの表（どの絵を何コマ見せるか）と一緒に書いて、カットをつないだ 1 本にします（`celkit film`。描いた絵と背景だけで動き、Blender は要りません）。机の前に座る人の、足は机の下・腕は机の上、も 1 枚の絵のまま重ねられます。
- **撮影の仕上げ**（選べます）: 差し込む光・にじみ・ボケを、カットごと・層ごとに足せます。入れるとやわらかく今風に、入れなければ線と色のくっきりしたセル画らしい絵になります。`--plain` で入れない版も撮って、見比べて決められます。
- **解説動画の話し手**: 作ったキャラを、解説の画面や用意した動画の下の角に置いて、一人で話させたり、二人で掛け合いをさせたりできます（`celkit narrate`）。キャラは一度作れば、台詞と後ろの中身を入れかえて、ほかの解説動画にも使えます。
- **その場で話すキャラ**（試作）: ブラウザに映ったキャラと、マイクや文字で話せます。Gemini Live につないで、返事に合わせて口・表情・体が動きます（`celkit live`。作例のあかりは、つながずに動きだけを見ることもできます）。
- **見直し**: ブラウザで開いて時刻を動かしながら見る（`play`）、決めた時刻のコマを一覧画像にする（`stills`）。
- **同じものが出る**: 毎回変わるもの（そのつどの乱数・いまの時刻）に頼らないので、同じ場面からは同じ映像が出ます。`render` で書き出す mp4 は、置き場所を変えても 1 バイトも違わないことを、見本の場面で確かめました。`film` で撮る短編では、見ても分からないほどの小さな違いが出ることがあります。
- 画面の大きさとコマ数は `scene.json` の `size`・`fps` で変えられます（既定は 1920×1080、24 コマ/秒）。

## できないこと・制限

- **絵を自動で動かす道具ではありません。** 絵は自分で描くか、画像 AI に 1 枚ずつ描かせます。動きは、絵の差し替えと層の動き（ずらす・曲げる）で作ります。全身が大きく動き続ける場面（走る・踊るなど）は、絵の枚数が多く要るので手間がかかります。先に下見（プリビズ）で動きを決めてから、その上に描いてください（下の「自分の場面を作る」）。
- **試したのは Windows 11 だけです。** macOS と Linux は試していません（Linux で日本語の字体がないと、メイキングの説明の字が出ないかもしれません）。
- **Python**: 見本は 3.11・3.12・3.13 で最後まで動くことを確かめました。日本語の口パクの部品（pyopenjtalk）は、**Python 3.10 と 3.11 にしか入りません**。
- **ネットが要ります**: 撮るときと見るときに、Three.js をネット（cdn.jsdelivr.net）から読みます。はじめての時は、撮影用のブラウザ（Chromium）と、口パクの辞書（約 23MB、GitHub から）も取ってきます。
- **書き出しには時間がかかります**: 1 コマずつブラウザで撮るので、見本（8 秒）で 30〜40 秒、メイキングつき（22 秒）で 1〜2 分ほどです。mp4 は画質を優先して大きめです（見本の本編 8 秒で約 20MB、メイキングつき 22 秒で約 58MB）。
- **口パクの時刻取りは日本語だけです。** ほかの言葉は、声の大きさで開け閉めする方式（`"lipsync": {"mode": "level"}`）を使ってください。
- `scene.json` の詳しい説明は日本語だけです（[docs/reference.ja.md](docs/reference.ja.md)）。

## Claude Code で試す

Claude Code が使えれば、ほかに何も入っていない PC でも、次のように頼むだけで見本を mp4 まで書き出せるようにしてあります。
手順はリポジトリの [CLAUDE.md](CLAUDE.md) に書いてあり、Claude Code がそれを読んで進めます。

> https://github.com/hideki711014/celkit を取り込んで、見本を動かしてみたい

- Python がなければ、uv（Python を用意して仮想環境を作る道具）で Python 3.11 の環境を作ります（PC に 3.11 があればそれを使い、なければ取ってきます）。
- ffmpeg がなくても、Python の部品に入っている ffmpeg を使います。
- 途中で、Python の部品と撮影用のブラウザ（合わせて数百 MB）を取ってきます。書き出しには数分かかります。
- 見本には台詞がないので、できる mp4 の音は無音です。
- お金のかかる道具（声の生成・絵の生成）は、頼まない限り使いません。

見本が動いたら、続けてこんなことを頼めます。

> お辞儀の作例（examples/nakawari）で、原画と中割りを画像 AI に描かせてみたい

> 作例のあかりと、その場で話してみたい（celkit live）

> 先生とあかりに、〇〇の解説をさせたい（celkit narrate）

## 見本を動かす（5 分ほど）

見本の場面 `examples/hello`（夕方の丘）は、絵をすべてコードで描くので、画像 AI も声の AI も要りません。

```bash
git clone https://github.com/hideki711014/celkit.git
cd celkit
python -m venv .venv                      # Python がないときは uv で: uv venv --seed --python 3.11 .venv
.venv\Scripts\activate                   # Windows（macOS・Linux は source .venv/bin/activate）
python -m pip install -e .
python -m playwright install chromium     # 撮影に使うブラウザ（はじめての時だけ）
python -m celkit doctor                   # 要るものが揃っているかを調べる（足りなければ直し方を出す）
python -m celkit demo                     # 見本の絵を描いて、本編とメイキングを mp4 にする
python -m celkit play examples/hello      # ブラウザで開いて、時刻を動かしながら見る（Ctrl+C で止める）
```

**Windows の PowerShell で、`activate` が「このシステムではスクリプトの実行が無効になっているため…」と止まったら**、次のどちらかで進めてください（止まったまま進むと、`.venv` ではない、別の Python に入ってしまいます）。

- コマンドプロンプト（cmd）を開いて、上のとおりに動かす。
- PowerShell のまま、`activate` を飛ばして、この README の `python` をすべて `.venv\Scripts\python` と書く（例: `.venv\Scripts\python -m pip install -e .`）。

できるもの: `examples/hello/build/hello.mp4`（本編）と `examples/hello/build/hello_making.mp4`（層を 1 枚ずつ置くメイキングつき）。
はじめの 1 回を速く見たいときは `python -m celkit demo --scale 0.5`（半分の大きさ）にします。

`demo` は、次の 6 つを順に動かしています。1 つずつ動かしてもかまいません。

```bash
python examples/hello/make_art.py         # 見本の絵を描く
python -m celkit art      examples/hello  # 絵をセルにする
python -m celkit voice    examples/hello  # 台詞がないので、無音の音を作るだけ
python -m celkit lipsync  examples/hello  # タイムシート（コマの表）を作る
python -m celkit render   examples/hello                # 本編
python -m celkit render   examples/hello --view making  # メイキングつき
```

- ffmpeg は、コマンドで動くものがあればそれを、なければ Python の部品（imageio-ffmpeg）に入っているものを使います。
- `play` は `http://127.0.0.1:8765/` で開きます。番号を変えるときは `--port 8800`、ブラウザを開かないときは `--no-open` を付けます。

## 台詞と口パク

台詞のある場面では、声を作って（`voice`）、口のタイムシートを作ります（`lipsync`）。日本語の口パクには、追加の部品を入れます。

```bash
python -m pip install -e ".[lipsync]"     # Python 3.10・3.11 だけ（numpy は 2 より前の版になります）
```

- はじめて `lipsync` を動かすとき、pyopenjtalk が辞書（約 23MB）を GitHub から取ってきます。
- **Windows では、Python の仮想環境を英字だけのパスに作ってください。** 辞書のパスに日本語があると開けません（空白は大丈夫です）。場面のフォルダは、日本語のパスでもかまいません。仮想環境を動かせないときは、辞書のフォルダ（`site-packages/pyopenjtalk/open_jtalk_dic_utf_8-1.11`）を英字だけのパスに写し、環境変数 `OPEN_JTALK_DICT_DIR` にそのパスを入れても動きます。
- 声の大きさだけで口を開け閉めするなら（`"lipsync": {"mode": "level"}`）、追加の部品は要りません。日本語以外の台詞にも使えます。
- 声は、台詞ごとに次のどれかで作ります。
  - Gemini の音声合成（環境変数 `GEMINI_API_KEY` に鍵を入れる）
  - VOICEVOX（手元で動かしておく）
  - ほかの道具で作った音や、録った音（台詞の `"file"`。場面のフォルダからの場所で書く。wav・mp3 など）

### 声と音を作る道具

おすすめは、**Gemini の音声合成・ElevenLabs・Seed Audio 1.5** の 3 つです。手元のパソコンだけで作るなら、**Irodori-TTS** などがあります。

| 道具 | 向いている所 | celkit での使い方 |
|---|---|---|
| [Gemini の音声合成](https://aistudio.google.com/docs/speech-generation) | 台詞。「あきれたように、小さめの声で」のような口調を、ふつうの文で頼める | `celkit voice` がそのまま呼ぶ（`GEMINI_API_KEY`） |
| [ElevenLabs](https://elevenlabs.io/) | 効果音・環境音・動物の鳴き声（Sound Effects）。猫の声のように、人の声の AI では作りにくい音 | 作った音を `sfx`（決めた時刻に鳴らす）か、台詞の `"file"` に置く |
| [Seed Audio 1.5](https://fal.ai/models/bytedance/seed-audio-1.5/text-to-audio)（fal など） | 子どもの声や叫び声。動画を見せて、台詞と効果音をまとめて作ることもできる | 作った音を台詞の `"file"` に置く。まとめて作った音は `celkit voicecut` で台詞ごとに分ける |
| [Irodori-TTS](https://github.com/Aratako/Irodori-TTS)（手元で動く、日本語） | 解説の読み上げのように、たくさん作る声 | 書き出した wav を台詞の `"file"` に置く |
| VOICEVOX（手元で動く、日本語） | 決まったキャラの声。イントネーションは自分で直す | `cast` に `"engine": "voicevox"`。クレジットが要る |

- 日本語の台詞を Gemini に頼むときは、口調の指示も日本語で書くと自然になりやすいです。
- 声の良し悪しは、同じ台詞を 2〜3 の道具で作り、並べて耳で選ぶのが早道です。
- 上の 3 つは、使い方や量によってお金がかかります。使ってよい範囲（仕事に使えるか、音だけを配ってよいか、クレジットが要るか）は道具ごとに違います。[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) の 3 に、配り元の決まりへのリンクをまとめました。

## 自分の場面を作る

場面は 1 つのフォルダです。celkit のフォルダの外の、どこに置いてもかまいません。

**絵を描き始める前に、3 つ決めます。**

1. **動く人・動物・乗り物と、動かない背景（地面・柵・建物）は、必ず別の絵・別の層にします。**
   1 枚に描くと、髪やしっぽを揺らしたとき、後ろの柵や地面まで曲がって動きます。
2. **図形や模様だけの抽象的な絵でなければ、プリビズ（棒人間や 3D の人形で作る、動きだけの下見の動画）から始めるのがおすすめです。**
   走る・歩く・踊るのように体を動かす場面は、とくにそうです。描いたあとで動きのおかしさに気づくと、全部描き直しになります。

3. **カメラが動く場面では、カメラの動きを決めてから、背景を描きます。**
   画面ちょうどの背景を先に描くと、振ったときに絵のはしが見え、寄ったときにぼけます。描く広さは `celkit bgguide` が出します（下の「カメラの動きに合わせて背景を描かせる」）。

どれも、やり方が [docs/reference.ja.md](docs/reference.ja.md#はじめに決める-3-つのこと層の分け方プリビズカメラと背景) の「はじめに決める 3 つのこと」にあります。

```
my-scene/
  scene.json        台詞・層・カメラ・動き・撮り方
  art/art.json      絵をセルにする手順
  art/src/          元の絵（緑の背景の絵、または透明な所を持つ PNG。緑の髪や服は、背景と一緒に抜けるので透明な PNG で）
  build/            できたもの（声・タイムシート・mp4）
```

| コマンド | すること |
|---|---|
| `python -m celkit doctor` | 動かすのに要るものが揃っているかを調べる |
| `python -m celkit demo [--scale 0.5]` | 見本を、絵を描くところから mp4 まで通す |
| `python -m celkit art <場面>` | 絵の緑の背景を抜いてセルにし、口や目の表を 1 枚ずつに分ける |
| `python -m celkit voice <場面>` | 台詞ごとに声を作って並べる（Gemini・VOICEVOX・ほかの道具で作った音） |
| `python -m celkit lipsync <場面>` | 声から 1 音ずつの時刻を取り、口の絵を決める |
| `python -m celkit render <場面> [--view making]` | 1 コマずつ撮って mp4 にする（`--from 秒 --to 秒` で一部だけ。別の名前の mp4 になる） |
| `python -m celkit all <場面>` | art・voice・lipsync・render を順に |
| `python -m celkit stills <場面> --at 2.5 4.0` | 決めた時刻のコマを一覧画像にする（見直し用。撮るたびに `build/stills.png` を書きかえる。残すなら `--out a.png`） |
| `python -m celkit play <場面 か 場面をまとめたフォルダ>` | ブラウザで開く（再生・時刻・分解して見る） |
| `python -m celkit previz <場面>` | 3D の人形を Blender で写して、カットごとのプリビズ（下見）を作る。人形は、Mixamo の人と動きか、celkit のマネキン（`"character": "builtin:doll"`）。Mixamo の動きなら拍も測る。歩く・走る・止まるは、1 歩ずつ歩幅と時刻を書いて作れる（`steps`） |
| `python -m celkit previz <場面> --keys` | プリビズの原画のコマを色分けした人形で写し、下絵の紙にする。`--nb3` で Nano Banana 3 に原画を描かせて、プリビズの枠に戻して置く（お金がかかる）。Google Flow で描いた紙は `--place` で切り分けて置く（無料） |
| `python -m celkit previz <場面> --inbetween` | 了承した原画の間（中割り）のコマを人形で写して下絵の紙にする。`--nb3` で Nano Banana 3 の 4K に描かせて、プリビズの枠に戻して置く（お金がかかる）。Google Flow で描いた紙は `--place` で切り分けて置く（無料） |
| `python -m celkit previz <場面> --bg` | 場所の形（previz.set）をプリビズと同じカメラで写して背景の下絵にする。`--nb3` で Nano Banana 3 が背景画を描き（お金がかかる）、もう一度 `--bg` で絵を形に映して 1 コマずつ写す。人のまわりを回るカメラにも使える（下の「カメラが人のまわりを回る場面」） |
| `python -m celkit previz <場面> --finish` | 背景の写しに描いた絵を重ね、場面の光に合わせた人物の色・線の内側のふちの光・描いた形から作る床の影を入れて finish.mp4 にする（`--dry` でカットごとに 3 コマだけ） |
| `python -m celkit previz <場面> --edit` | 描いた絵を露出の表で並べ、画面の揺れ・集中線・白コマ・黒コマなどを入れて、カットをつなぐ（プリビズから作った場面用）。`finish` を書いた場面では、人物の色・ふちの光・床の影も入る |
| `python -m celkit film <場面> [--dry]` | 描いた絵と背景だけで、カットをつないで撮る（下の「大げさな表現の場面を撮る」）。`--only c2 --frames 40-60` で、動画を書き出さずに、その続きのコマを 1 枚に並べる（`previz --edit` でも）。`--plain` で、撮影の仕上げ（光・にじみ・ボケ）を入れない版を撮る。カットのつなぎ目の一覧（`joins.jpg`）も出し、音の大きさも測る |
| `python -m celkit voicecut <音のファイル>` | まとめて作った声を、台詞ごとの秒に分ける（決めたコマに置くため） |
| `python -m celkit cells <紙> --grid 3x2 --names a b c` | 何枚も並べて描かせた紙を、ます目のまま 1 枚ずつに切り分ける（動物や小道具の動きを、`film` にそのまま並べるため） |
| `python -m celkit draw <場面>` | 原画と中割りを画像 AI に描かせる（下の「原画と中割りを描かせる」） |
| `python -m celkit bgguide <場面>` | カメラの動きから、背景を描く範囲・要る px・画像 AI に渡す文を出す。描けた絵の置き方も出す（下の「カメラの動きに合わせて背景を描かせる」） |
| `python -m celkit puppet <場面>` | 部品をコードで動かして、歩きなどの絵を描く |
| `python -m celkit contact <mp4>` | 動画のコマを一覧画像にする（見直し用。場面のフォルダなら `build/<場面>.mp4` を見る） |
| `python -m celkit facecrops <場面>` | 顔を描き直すための元の絵を書き出す |
| `python -m celkit cutout <場面>` | 緑の背景の絵を Nano Banana 3 で切り抜かせる（下の「Nano Banana 3 で切り抜く・口を描き直す」） |
| `python -m celkit faces <場面>` | 口や目の所だけを Nano Banana 3 で描き直させる（同じ所） |
| `python -m celkit split <場面>` | 1 枚の背景を Nano Banana 3 で奥から手前の層に分けさせる（同じ所） |
| `python -m celkit narrate <フォルダ>` | 解説動画の話し手（下の「解説動画に話し手を入れる」） |
| `python -m celkit lights <場面>` | 1 枚の背景と、灯りを 1 つずつ消した絵から、灯りごとの光の層を作る。場面の中で灯りを点けたり消したりできる（[説明書](docs/reference.ja.md#灯りを-1-つずつ点け消しするartjson-の-lights-と-celkit-lights層の-type-lights)） |
| `python -m celkit chara new`・`files`・`prompts`・`pack`・`check` | **作りかけ。** 新しいキャラの部品の絵を場面に入れる。描いた絵から部品の型を作る道具は、まだない（下の「キャラを作る」）。`check` は、首を傾けたときなどに部品のすきまや切れ目が見えないかを点検する（[説明書](docs/reference.ja.md#キャラの型とキャラの箱celkitchara-と-celkit-chara)） |
| `python -m celkit live <フォルダ>` | **試作。** Gemini Live と声や文字で話しながら、キャラの顔と体をその場で動かす（下の「その場で話すキャラ」。お金がかかる。`--fake` はつながずに動きだけを見る。[説明書](docs/reference.ja.md#その場で動かすcelkit-live)） |
| `python -m celkit vowels <フォルダ>` | `live` の口の形に使う見本を、同じ声の台詞から作る（同じ所） |

はじめは、見本 `examples/hello` の `make_art.py`・`scene.json`・`art/art.json` を自分のフォルダに写して、絵と数字を入れかえるのが早道です。
手順は [docs/reference.ja.md](docs/reference.ja.md#見本を写して自分の場面を始める) の「見本を写して、自分の場面を始める」、
自分で描いたキャラに話させる小さな例は、その次の「自分で描いたキャラを話させる」にあります。

`python -m celkit --help` で、オプションの一覧が出ます。
`scene.json` と `art.json` の書き方、メイキングの撮り方（`views` の `after`）、歩き・揺れ・窓の外を流す仕組みなどは
[docs/reference.ja.md](docs/reference.ja.md) にまとめています。どう見せると伝わるかは [docs/making.ja.md](docs/making.ja.md)（作り方の手引き）へ。

## 原画と中割りを描かせる（`celkit draw`）

動きの要になる絵が**原画**、原画と原画の間をうめる絵が**中割り**です。セルアニメらしい動きは、ここで決まります。
画像 AI に描かせるときも、いちばんうまくいきにくいのがここです。1 枚ずつ頼むと、絵ごとに顔や大きさが変わり、「真ん中を描いて」と頼んでも真ん中になりません。
そこで celkit では、次のように描かせます。

1. **割り（どの絵が、どこまで動いているか）は、棒人間の下絵で決める。** 文だけで頼まない。
2. **原画を先に描かせて、目で確かめる。** よければ、その絵をもう描き直さない。
3. **中割りは、原画と原画の間ごとに、1 枚の紙にまとめて描かせる。** 紙の両はしには、確かめた原画を celkit が貼る。
4. **切り分けて並べ、足もとと色をそろえて、動かして見る。**

> **中割りは、Nano Banana 3 で描かせてください（2026 年 12 月の時点でのおすすめです）。**
> 試した中では、原画と原画の間にいちばん正確に入り、細かい物も落ちにくい道具でした。
> コードで手足を描く、原画を曲げて間を作る、手元にある別の画像 AI で済ませる、では、動きが不自然になるか、原画にあった細かい物が落ちました。
> API の鍵がなくても、Google Flow の画面で描かせられます。
>
> AI のエージェントは、頼まないと、コードで描いたり、すぐ使える別の道具を選んだりしがちです。頼むときに、こう書き足してください。
>
> 「原画と中割りは Nano Banana 3 で。使えないときは、ほかの物で代わりにせず、先に聞いて」

作例 [examples/nakawari](examples/nakawari)（お辞儀）で、この流れを練習できます。描けた紙の見本が入っているので、はじめは画像 AI を使わずに、最後まで動かせます。

```bash
python examples/nakawari/make_sheets.py            # 棒人間の下絵を作り、描けた紙の見本を置く
python -m celkit draw examples/nakawari --place    # 紙を切り分けて、足もとと色をそろえる
python -m celkit film examples/nakawari            # → examples/nakawari/build/nakawari.mp4（左は原画 2 枚だけ、右は中割り入り）
```

次に、自分で描かせてみてください。1 行目は、AI に渡す絵と文を出すだけで、お金はかかりません。

```bash
python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet   # 渡す絵と文を出す。Google Flow の画面で頼むときも、これを使う
python -m celkit draw examples/nakawari --nb3 --redo ko_naka_sheet         # Nano Banana 3 の API で描かせる（お金がかかる）
python -m celkit film examples/nakawari                                    # 見本と同じ動きになったかを見る
```

- 1 回で当たるとは限りません。同じ頼み方でも、毎回ちがう絵が出ます。外れたら、もう一度描かせて選びます。
- うまくいったかの見分け方と、よくある失敗の直し方は [examples/nakawari/README.md](examples/nakawari/README.md) にあります。
- 自分の場面での書き方は [docs/reference.ja.md](docs/reference.ja.md#動きの紙posesdrawmoves) の「動きの紙」、どの画像 AI を使うかは下の「どの画像 AI で描かせるか」。

## カメラの動きに合わせて背景を描かせる（`celkit bgguide`）

横に振る、付いていく、寄る、引く。カメラが動くカットでは、画面に映る所の全部が入る、大きい背景が要ります。
`bgguide` は、`scene.json` のカメラの動きを 1 コマずつたどって、どこまで広く・何 px で描くかを、層ごとに出します。

```bash
python -m celkit bgguide my-scene   # 描く範囲の図と、画像 AI に渡す文を出す（無料）
```

1. `scene.json` に、カメラの動きと層（奥行きだけ。絵はまだなくてよい）を書いて、動かします。はじめの画面が赤、終わりの画面が青の図が出ます。
2. `art.json` の `"bgs"` に、何の絵かを英語で書いてもう一度動かし、出た文（と絵）を Google Flow の Nano Banana 3 に渡します。縦横比は、出た比に合わせます。
3. 描けた絵を `art/src/bg/` に置いて、もう一度動かします。層に書く数字が出ます。

- **1 枚の大きい絵の上でカメラを動かします。** 寄り・途中・引きを別々に描かせると、画像 AI の絵は中身が合わず、途中で町や部屋が変わります。
- もう絵のある場面では、カメラを動かしたときに、絵のはしが見えないかを知らせます。
- カメラの動きごとの背景の描き方（振る・付いていく・寄る・引く・回る）は [docs/making.ja.md](docs/making.ja.md#カメラの動きに合わせた背景) の表に、書き方は [docs/reference.ja.md](docs/reference.ja.md#カメラの動きに合わせて背景を描くcelkit-bgguide) にあります。

## 大げさな表現の場面を撮る（`celkit film`）

止めて溜める、1 コマだけのおばけ、当たって沈む、集中線、黒コマ、反転。絵の差し替えで見せる短い場面は、描いた絵と背景だけで撮れます。

```bash
python examples/oogesa/make_art.py      # 作例の絵を、コードで描く
python -m celkit film examples/oogesa   # → examples/oogesa/build/oogesa.mp4（5 秒の場面。10 秒ほどで書き出し）
```

- 作例の中身は [examples/oogesa/art/art.json](examples/oogesa/art/art.json) の `"film"` に、全部書いてあります。数字を変えて、もう一度動かしてみてください。
- 絵の枚数が足りず動きが粗い所、カメラが回るのに同じ絵のままの所、書きまちがえた設定の名前は、動かすと ⚠ で知らせます。
- 大きな明暗の切りかえを数えて、1 秒に 3 回を超えたら知らせます（強い点滅は、見る人の体に障ることがあるため）。
- まとめて作った声は、`celkit voicecut` で台詞ごとに分け、声の立ち上がりを決めたコマに合わせて置けます。
- くわしくは [docs/reference.ja.md](docs/reference.ja.md) の「描いた絵と背景だけで撮る」。
- 当たりの止め・集中線・けんかの煙玉・暗転と反転・画材の止め絵など、80〜90 年代のアニメの表現のコマ数と作り方、画像 AI への頼み方の文、
  段ごとの点検表、よくある失敗の直し方は [docs/making.ja.md](docs/making.ja.md)（作り方の手引き）にまとめました。

## カメラが人のまわりを回る場面（`celkit previz --bg` の `rooms`）

カメラが半周しても、部屋の絵が二重にならないように、部屋を何枚かの絵に分けて描き、部屋の形に貼って回します。どこから見た絵が要るかは、celkit が決めます。

```bash
python -m celkit previz examples/mawari --bg   # 1. どこから見た絵が要るかを決めて、下絵を写す（Blender が要る。1 分ほど）
python examples/mawari/make_art.py             # 2. その所から見た部屋と、子ぐまの絵を、コードで描く（1 分ほど）
python -m celkit previz examples/mawari --bg   # 3. 絵を部屋の形に貼って、1 コマずつ写す
python -m celkit film examples/mawari          # 4. 子ぐまと音を重ねる → examples/mawari/build/mawari.mp4
```

- 自分の作品では、2 の絵を画像 AI か人が描きます。`--bg --nb3 --dry` で、渡す絵と英語の文が出ます。
- どの絵にも描けない所（二重に見える所）があれば、物の名前と直し方を知らせます。
- 真ん中に立つ人の絵も、同じカメラで写した人形を下絵にして、画像 AI に描かせられます。Mixamo のファイルは要りません。
  `python -m celkit previz examples/mawari --keys` で、下絵の紙が出ます（手順は [docs/making.ja.md](docs/making.ja.md) の「回り込む人の絵を描かせる」）。
- 書き方は [docs/reference.ja.md](docs/reference.ja.md) の「部屋を回り込むカメラの背景」、考え方は [docs/making.ja.md](docs/making.ja.md) の「回り込み」。

## 解説動画に話し手を入れる（`celkit narrate`）

キャラの場面を 1 つ作っておくと、解説動画の下の角に置いて話させられます。一人でも、二人の掛け合いでもかまいません。

作例 [examples/narration](examples/narration)（先生とあかりの「中割りってなに？」）は、声も入っているので、API の鍵がなくても、お金をかけずに mp4 まで作れます。

```bash
python -m pip install -e ".[lipsync]"            # 日本語の口パク（Python 3.10・3.11。上の「台詞と口パク」）
python -m celkit narrate examples/narration/duo   # 二人の掛け合い → examples/narration/duo/build/duo.mp4（数分かかります）
python -m celkit narrate examples/narration/solo  # 先生一人
```

自分の解説動画を作るときは:

- 台本は 1 つのフォルダの `narration.json` に書きます（話す人・台詞・後ろに出す中身）。
- 後ろには、用意した動画・1 枚の絵・HTML で作る解説の画面のどれかを置けます。動画に音があれば、声と混ぜます。
- 口は声に合わせて動き、二人のときは話していない人が相手の方を向いたり、うなずいたりします。字幕には話す人の名前が付きます。
- キャラは一度場面にすれば、台詞と後ろの中身を入れかえて、ほかの解説動画にも使えます。

```bash
python -m celkit narrate my-explainer             # 声 → 口パク → 人の書き出し → 重ねる → my-explainer/build/my-explainer.mp4
python -m celkit narrate my-explainer --compose   # 字幕や後ろの中身だけ直したとき（声と人は作り直さない）
```

- 話し手にできるのは、口と目の絵を持つ celkit の場面の人です（作例の `examples/narration/teacher`・`akari`・`haruto` と同じ形。書き方は [docs/reference.ja.md](docs/reference.ja.md) の「解説動画のナレーション役」）。
- 声は Gemini の音声合成（お金がかかります）か VOICEVOX で作るか、ほかの道具で作った音を置きます（上の「声と音を作る道具」）。
- 字幕は日本語の字体（BIZ UDPゴシック・游ゴシック・ヒラギノ角ゴ・Noto Sans CJK JP のどれか）で出します。

## その場で話すキャラ（`celkit live`）

**試作です。** ブラウザに映ったキャラと、その場でお話しできます。マイクで話しかけるか、文字を送ると、Gemini Live が返事を考えて声で答え、celkit がその声に合わせて口・表情・体を動かします。
作例 [examples/live](examples/live) は、高校生のあかりです。

```bash
python -m pip install -e ".[live]"            # ページの部品と、Gemini Live につなぐ部品
python -m celkit live examples/live --fake    # Gemini につながずに、作例のあかりを動かす（鍵もお金も要りません）
python -m celkit live examples/live           # Gemini Live につないで話す（環境変数 GEMINI_API_KEY。お金がかかります）
```

- `--fake` では、「つなぐ」を押して何か文字を送ると、用意した声で話し、表情が変わり、首をかしげたり笑ったりします。
- どんな人として話すかは、`live.json` の `persona` に、ふつうの文で書きます。声は `voice`、呼び名は `name` で替えられます。
- 口パクの部品（`.[lipsync]`）も入れておくと、ん・ま・ぱ で口が閉じます。
- 自分のキャラを話させるのに要る物と、設定の書き方は、[docs/reference.ja.md](docs/reference.ja.md#その場で動かすcelkit-live) の「その場で動かす」にあります。

## キャラを作る（`celkit chara`）

**作りかけです。** 部品の絵がそろっていれば、場面に入れて、話し、表情が変わるところまで動きます。
**描いた絵から部品の型（どこを切り抜くかの白黒の絵）を作る道具は、まだありません。** いまは型を自分で作る必要があります。

- すぐに試すなら、作例のキャラ（`examples/narration/teacher`・`akari`・`haruto`）をそのまま使ってください。
- 正面だけ・短い髪なら、いちばん少なくて 11 枚の絵で動き始めます。話してまばたきするには、あと 7 枚です。
- 要る絵の一覧・順番・大きさは、[docs/reference.ja.md](docs/reference.ja.md#キャラの型とキャラの箱celkitchara-と-celkit-chara) の「キャラの型とキャラの箱」にあります。

## 使う道具

| 道具 | 何に使うか | なくても動く？ |
|---|---|---|
| Python 3.10〜3.13、Playwright（Chromium） | 撮影と書き出し | 必須 |
| ffmpeg | mp4 にする | 入っていなければ、Python の部品（imageio-ffmpeg）のものを使う |
| pyopenjtalk・pydomino（`pip install -e ".[lipsync]"`） | 日本語の台詞の 1 音ずつの時刻 | 台詞がないか、声の大きさで口を決めるなら不要 |
| Gemini API の鍵（環境変数 `GEMINI_API_KEY`） | 台詞の声を作る、その場で話すキャラ（`celkit live`） | 声は、VOICEVOX か、ほかの道具で作った音（`lines[].file`）で代わりにできる |
| ElevenLabs・Seed Audio 1.5・Irodori-TTS など | 効果音や声を作る（celkit からは呼ばない。作った音を置いて使う） | 不要（上の「声と音を作る道具」） |
| Codex CLI（画像の生成） | `celkit draw` で原画を描かせる（中割りは Nano Banana 3） | 絵を自分で用意すれば不要 |
| Nano Banana 3（Google Flow の画面か、Gemini API の鍵） | 原画・中割り・背景（`celkit draw`・`celkit bgguide`）、`celkit cutout`・`celkit faces`・`celkit split`（この 3 つは API の鍵が要る） | 見本と作例は動く。中割りは、ほかの道具で代わりにしない（自分で描くのはよい） |
| aiohttp・google-genai（`pip install -e ".[live]"`） | その場で話すキャラ（`celkit live`） | `live` を使わなければ不要 |
| Blender 4.2 以上 | 3D の下見（`celkit previz`）と、カメラが回り込む背景 | `previz` を使わなければ不要 |

### どの画像 AI で描かせるか（Nano Banana 3 を強くすすめます）

2026 年 12 月の時点では、原画・中割り・部品・カメラの動く背景を、Google の Nano Banana 3（NB3）で描かせることを強くおすすめします。
続けて描いた原画がそろい、中割りが原画と原画の間に正確に入り、部品にも分けやすいからです。
作例の `hello`・`oogesa`・`mawari` の絵をコードで描いてあるのは、画像 AI がなくても動かせるようにするためで、作品の描き方の見本ではありません。

作品を始めるときに一度、次の順で決めます。

1. **Google Flow（画面から NB3）が使えるなら、Flow で。** プランによっては、クレジットを使わずに描けます。`--dry --nb3` で出した絵と文を渡して描かせます。
   最初に、描いた絵を 4K で落とせるか、2K までかを確かめてください（プランで変わります）。2K までなら、Flow の 2K のまま使うか、下の API で 4K にするかを選びます。
   絵が小さくて、画面で 1.35 倍以上に引きのばすときは、置くときに ⚠ で知らせます（止まりません）。
   API の鍵は要りません。
2. **Flow が使えなければ、API で NB3。** celkit の `--nb3` は Gemini API（`GEMINI_API_KEY`）を使います。お金がかかります。
3. **NB3 以外で描かせると、原画や中割りが安定しないおそれがあります。** gpt-image は中割りには使いません。

くわしくは [docs/reference.ja.md](docs/reference.ja.md) の「絵を描かせる道具」。

### `celkit draw` が呼ぶ道具

`celkit draw` は、`<出力.png> "<指示>" [見本.png ...]` の形で 1 枚描くスクリプトを呼びます。
同梱の `celkit/tools/gen-codex.sh` は、OpenAI の Codex CLI の画像生成で 1 枚描きます（Windows では Git for Windows の bash で動かします）。
ほかの道具を使うときは、同じ形のスクリプトを作って、環境変数 `CELKIT_GEN` にその場所を書いてください。

- `--nb3` を付けると、原画も中割りも歩きの紙も、このスクリプトの代わりに Nano Banana 3 の API で描きます（お金がかかります）。
- 自分で描いた絵や Google Flow で描いた絵は、`art/src/draw/raw/` に決まった名前で置いて `--place` で入れます（置く名前は、`--place` か `--dry --nb3` が知らせます）。

### Nano Banana 3 で切り抜く・口を描き直す・層に分ける（`celkit cutout`・`celkit faces`・`celkit split`）

Google の画像 AI「Nano Banana 3」を、声と同じ鍵（`GEMINI_API_KEY`）で使います。お金がかかります（1 枚およそ 0.06 ドル、20〜40 秒）。

- **切り抜き**: `art.json` の `cels` か `poses` に `"key": "nb3"` を書いて `python -m celkit cutout <場面>`。
  緑の背景の絵を透明な背景に切り抜かせ、`art/cutout/` にしまいます。緑を抜くより、髪の先などのふちがなめらかで、緑が残りません。
  `celkit art` は、透明度とふちの色だけを切り抜きから取り、中の色は元の絵のままにします（顔の差し替えとずれない）。
  まだ切り抜いていない絵は、いつもどおり緑を抜きます。
- **口や目の描き直し**: `faces` に `"redraw": {"A": "どう描き直すか（英語）", "E": {"prompt": "…", "like": "A"}}` を書いて `python -m celkit faces <場面>`。
  `box` の所だけを白くした型で描き直させるので、型の外（目や髪）はほとんど変わりません。`like` で先に描いた差し替えを見本に付けると、口の形がそろいます。
- **背景を層に分ける**: `art.json` の `splits` に、元の絵と、奥から手前の順の層の中身（英語）を書いて `python -m celkit split <場面>`。
  いちばん奥は透けない絵、ほかは透明な背景で返り、手前の物に隠れていた所も描き足されます。`src/split/<名前>/` に層ごとの PNG と、
  確かめ用の一覧（`_check.png`。層を 1 枚ずつと、重ね直した絵・元の絵との差）ができます。カメラで奥行きをつけるときの層に使います。
- **中割りの紙**: `python -m celkit draw <場面> --nb3`。原画と原画の間の紙（`ends`）を 4K で描かせます（中割りは gpt-image では描きません）。
  `--clean --nb3` で描けた紙を 4K になぞらせ、`--dry --nb3` で渡す絵と文を出します（Google Flow の画面で描かせるときにも使えます）。
- どれも、もう描いた絵は描き直しません（`--redo 名前`、`--dry` で何を描くかだけ出す）。
  描き直すときも、前の絵は `art/src/before/<日時>/` に写してから入れかえるので、気に入らなければ戻せます。くわしくは [docs/reference.ja.md](docs/reference.ja.md) の「Nano Banana 3」。

## 仕組み

```
台本（scene.json の lines）
  └─ voice    台詞ごとに声を作り、並べる                       → build/voice.wav, lines.json
  └─ lipsync  文 → 音の並び（pyopenjtalk）→ 1 音ずつの時刻（pydomino）
              → 口の形 → 24 コマ/秒のタイムシート              → build/timesheet.json
絵（art/src）
  └─ draw     原画と中割りを画像 AI に描かせる（使わなくてもよい） → art/src/draw/
  └─ art      背景を抜いてセルにする                          → art/cels/
撮影
  └─ render   celkit/player のページ（Three.js）を 1 コマずつ撮り、ffmpeg で声と合わせる → build/<場面>.mp4
```

## きっかけ

この仕組みは、中崎工房さん（[@nakazakifam](https://x.com/nakazakifam)）の、動画生成AIを使わないアニメの[投稿](https://x.com/nakazakifam/status/2125117939913232571)を見て作り始めました。

## ライセンス

- celkit のコードは MIT ライセンスです（[LICENSE](LICENSE)）。
  ただし、Blender の中で動く台本 4 つ（`celkit/tools/` の `previz_blender.py`・`previz_bg_blender.py`・`previz_room_blender.py`・`previz_cam.py`）は、Blender の Python の仕組みを使うので GPL-3.0-or-later です（[LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt)）。celkit はこの 4 つを読み込まず、Blender を別に動かして渡すだけなので、ほかの所は MIT のままです。
- 作例の絵と声（`examples/narration` の先生・あかり・ハルト・お辞儀の絵・台本の声、お辞儀の絵を使う `examples/nakawari`、`examples/hello` の見本の背景、`examples/oogesa` と `examples/mawari` の絵）も、同じ MIT で、だれでも自由に使えます。`hello`・`oogesa`・`mawari` の絵はコードで描いたもの、ほかは AI で作ったものです。作った道具は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) に書きました。
- `docs/media` の短編（上の「とおせんぼ」と、Claude・Codex・Antigravity が作った短編の絵・動画・音）は、どんなものが作れるかを見せるために載せています。MIT には含めません。先生・あかり・ハルトが出てくる動く絵は、3 人と同じ MIT です。
- celkit が使う・呼び出す、ほかの方の道具・部品・サービス（Three.js、FFmpeg、Blender、Gemini API、ElevenLabs、Seed Audio、Irodori-TTS、VOICEVOX、Mixamo など）のライセンスと規約は、[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にまとめました。使うとき・配るときは、それぞれに従ってください。
