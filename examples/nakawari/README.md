# 作例: お辞儀の原画と中割り

[English below](#example-key-drawings-and-in-betweens-of-a-bow)

立った絵から深いお辞儀までを、原画 2 枚と中割り 6 枚で動かす、4 秒の作例です。
画像 AI に原画と中割りを描かせる流れ（`celkit draw`）を、ここで練習できます。セルアニメでいちばん手間がかかり、画像 AI がいちばん外しやすい所です。

## 1. まず、描けた紙の見本で動かす（お金はかかりません）

```bash
python examples/nakawari/make_sheets.py            # 棒人間の下絵を作り、描けた紙の見本を置く
python -m celkit draw examples/nakawari --place    # 紙を切り分けて、足もとと色をそろえる
python -m celkit film examples/nakawari            # → examples/nakawari/build/nakawari.mp4
```

動画の左は原画 2 枚だけ、右は中割りも入れた版です。下の点の数が、使った絵の枚数です。

## 2. 何を渡しているかを見る（お金はかかりません）

```bash
python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet
```

`art/src/draw/nb3/ko_naka_sheet/` に、画像 AI に渡す絵 4 枚と文（`prompt.txt`）が出ます。`image2.png` が、その紙の下絵です。

- 紙の両はしには、確かめた原画が貼ってあります。AI には「この 2 枚は変えず、間の棒人間の所だけを描く」と頼みます。
- 間の棒人間は、2・8・17・27・37・43 度に倒れています。はじめと終わりは少しずつ、まん中は大きく動かすためです（詰め）。

## 3. 自分で描かせる

原画から順に描かせます。先に原画を見て、よければ中割りへ進みます。

```bash
python -m celkit draw examples/nakawari --nb3 --redo ko_genga_sheet   # 原画の紙（立つ・深いお辞儀）
python -m celkit draw examples/nakawari --nb3 --redo ko_naka_sheet    # 中割りの紙（間の 6 枚）
python -m celkit film examples/nakawari
```

- `--nb3` は Nano Banana 3 の API（環境変数 `GEMINI_API_KEY`）で描かせます。4K の紙 1 枚で約 0.2 ドルかかります。
- Google Flow の画面で描かせるときは、2 の `--dry --nb3` で出た絵を番号の順に渡し、`prompt.txt` の文で頼みます。
  入力欄で「/」→「/image」を選ぶと、渡した絵と文のまま描きます。縦横比は 3:2 にします。絵は一覧の並びが入れかわることがあるので、1 枚ずつ名前を見て付けてください。
  出た紙を `art/src/draw/raw/ko_naka_sheet.png`（原画の紙は `ko_genga_sheet.png`）に置いて、`python -m celkit draw examples/nakawari --place`。
  落とすときは、選べれば 4K にします。JPG で届いても、名前を `ko_naka_sheet.png` に変えて置くだけで読めます。
  原画の紙を置きかえたら、`--place` のあとに `python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet` をもう一度動かしてください。
  中割りに渡す下絵の両はしが、新しい原画に変わります（動かさないと、前の原画が貼られたままです）。
- 自分で描いた紙も、同じ名前で置けば並べられます。背景は緑（#00FF00）です。
- 見本の紙に戻すときは `python examples/nakawari/make_sheets.py --mihon`。

描く道具が同じでも、毎回ちがう絵が出ます。外れたら、もう一度描かせて選んでください。

## うまくいったかの見分け方

1. **動画を見る。** 右の動きが、とんだり、止まったり、体が大きくなったり小さくなったりしていないか。
2. **1 枚ずつ、大きくして見る。** `art/src/draw/ko_naka1.png` から `ko_naka6.png`。棒人間の下絵（`art/src/naka_guide.png`）と、体の傾き・手の位置・靴の位置を比べます。
3. **知らせの数字を見る。** 数字は、おかしな所を見つける手がかりです。よしあしは、目で決めてください。
   - 描いたあとの「原画との重なり」: 0.95 以上がふつうです。小さいときは、間の絵も原画からずれています。
   - `python -m celkit draw examples/nakawari --check` の「跳び」: 見本では 4・17・19・16・19・15・10%。はじめと終わりが小さく、まん中が大きければ、ねらいどおりです。

## よくある失敗

| 見えること | わけ | 直し方 |
|---|---|---|
| 絵ごとに、顔や背の高さが変わる | 1 枚ずつ別々に頼んだ | 原画と原画の間を、1 枚の紙にまとめて頼む |
| 確かめた原画まで、描き変わっている | 原画も一緒に描かせた | 紙の両はしに原画を貼って渡す（`"ends"`）。動画には、紙の中の絵でなく、確かめた原画を使う |
| 間の絵が、片方の原画とほとんど同じ。途中でとぶ | 「真ん中を描いて」のように、文だけで割りを頼んだ | 棒人間の下絵を渡す。合わない絵は、番号と角度を文に書き足して、もう一度描かせる |
| 最後の原画に移る所で、体が横にとぶ | 下絵の人形の腰や頭の位置が、原画と合っていない | 下絵を原画に重ねて見て、人形の方を合わせてから、もう一度描かせる（この作例では、原画の腰がうしろへ引いているのに、下絵の腰がまっすぐだった） |
| 顔の向きのような小さな動きが、下絵どおりにならない | 棒人間や印だけでは、小さな差が伝わらない | 原画をゆがめて作った下書きを渡して、なぞらせる（[説明書](../../docs/reference.ja.md#動きの紙posesdrawmoves)の「胸から上の絵の顔の向き」） |
| 髪かざりのような細かい物が、間の絵でなくなる | 1 人が小さすぎる。または、細部を落としやすい道具で描いた | 1 枚の紙に並べる数を減らす。描けた紙をもう一度渡して、足りない所だけを描き足してもらう |
| 「絵どうしが重なっている」と出て、切り分けられない | となりの絵とくっついている | 下絵のます目を広くするか、「絵の間を広くあける」と文に書き足す |

ずれた絵を、コードでのばしたり混ぜたりして合わせると、別の所がおかしくなります。絵の方を直してください。

## 入っているもの

| ファイル | 中身 |
|---|---|
| `make_sheets.py` | 棒人間の下絵（体の傾きは式で決めている）と、描けた紙の見本を作る |
| `art/art.json` | 紙の頼み方（`poses[].draw.moves`）と、絵を見せる順番とコマ数（`film`） |

お辞儀の絵は [examples/narration/bow](../narration/bow) の 8 枚で、gpt-image-2 で描かせたものです。celkit と同じ MIT ライセンスです（作った道具は [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) の 5）。
今は、中割りには Nano Banana 3 をすすめています（続けて描いた絵がそろい、細かい物が落ちにくいため）。

---

## Example: key drawings and in-betweens of a bow

A 4-second example: a girl bows, with 2 key drawings and 6 in-betweens. Use it to practise having an image model draw keys and in-betweens with `celkit draw`, the most laborious part of cel animation and the part image models get wrong most often.

**1. Run it with the included sheets (free):**

```bash
python examples/nakawari/make_sheets.py            # draw the stick-figure guides and put the finished sample sheets in place
python -m celkit draw examples/nakawari --place    # cut the sheets, align the feet and match the colors
python -m celkit film examples/nakawari            # → examples/nakawari/build/nakawari.mp4 (left: the 2 keys only; right: with in-betweens)
```

**2. See what is handed to the image model (free):** `python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet` writes 4 pictures and `prompt.txt` to `art/src/draw/nb3/ko_naka_sheet/`. The approved keys are pasted at both ends of the sheet, and stick figures show how far each in-between leans (2, 8, 17, 27, 37 and 43 degrees).

**3. Draw your own:** the key sheet first, look at it, then the in-betweens.

```bash
python -m celkit draw examples/nakawari --nb3 --redo ko_genga_sheet   # key drawings, Nano Banana 3 API (GEMINI_API_KEY, about $0.2 per 4K sheet)
python -m celkit draw examples/nakawari --nb3 --redo ko_naka_sheet    # the 6 in-betweens
python -m celkit film examples/nakawari
```

In the Google Flow web app, type `/` and choose `/image`, set the aspect ratio to 3:2, attach the pictures from step 2 in order (check each name: the list can change its order), paste the text of `prompt.txt`, save the result as `art/src/draw/raw/ko_naka_sheet.png` (`ko_genga_sheet.png` for the keys) and run `--place`. Download it in 4K if you can; a JPG works too, just rename it to that `.png` name. After replacing the key sheet, run `--place` and then `python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet` again: this pastes your new keys at both ends of the in-between guide. Your own drawings on a green background go the same way. `make_sheets.py --mihon` restores the samples.

The same request gives a different picture every time, so redraw and choose. **Check** the film first, then each drawing at full size next to its stick figure; the printed overlap with the keys is normally 0.95 or more, and `--check` should show small steps at both ends and larger ones in the middle (4, 17, 19, 16, 19, 15, 10% for the sample).

| What you see | Why | Fix |
|---|---|---|
| The face or height changes from drawing to drawing | drawn one at a time | put all drawings between two keys on one sheet |
| The approved keys were redrawn too | the keys were part of the request | paste the keys at both ends (`"ends"`) and use the approved keys in the film |
| An in-between is almost the same as one key, or the motion jumps | the spacing was asked for in words only | give a stick-figure guide; add the number and the angle of the wrong drawing to the prompt and redraw |
| The body jumps sideways into the last key | the hips or head of the stick figure do not match the key drawing | lay the guide over the key, fix the stick figure, and redraw (in this example the hips of the key lean back, and the first guide kept them straight) |
| Small details disappear | each figure is too small, or the tool drops details | fewer drawings per sheet; hand the finished sheet back and ask for the missing detail only |

The bow drawings are the ones in [examples/narration/bow](../narration/bow), drawn with gpt-image-2, under the same MIT License as celkit. For in-betweens we now recommend Nano Banana 3.
