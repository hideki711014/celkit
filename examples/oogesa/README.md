# 作例: だんごを突く（大げさな表現）

[English below](#example-poking-a-dumpling-exaggerated-moments)

子どもが、机の上のだんごを棒で突いてはじく、5 秒の場面です。`celkit film` の作例で、絵は全部コードで描きます（画像 AI も Blender も要りません）。

```bash
python examples/oogesa/make_art.py      # 絵を描く
python -m celkit film examples/oogesa   # → examples/oogesa/build/oogesa.mp4
```

| 秒 | 見えるもの | 使っている仕組み（`art/art.json`） |
|---|---|---|
| 0:00 | 顔へ一気に寄る。眉間から集中線 | `zoom`・`lines` |
| 0:01 | 棒を引いて溜める（20 コマ） | `sheet` の `tame 20` |
| 0:01 の終わり | 勢いだけの絵が 1 コマ、黒コマが 1 コマ | `obake 1, 黒 1` |
| 0:02 | 当たって沈み、止まってから、ゆっくり → 速くはじけ飛ぶ | `nudge`・`over`・`shake`・`path` |
| 0:03 | 落ちてきただんごが頭に当たり、2 コマだけ反転 | `invert` |

足まで 1 枚に描いた子を、机の下と上に分けて重ねています（`book` と `arms`）。`art/src/desk.png` と `art/src/ko_tsuku_arm.png` が、その型の絵です。
画像 AI に頼むときも、同じ形の絵（残す物のほかを 1 色で塗りつぶした絵）をもらいます。

絵と音は celkit と同じ MIT ライセンスです。

## Example: poking a dumpling (exaggerated moments)

A 5-second scene for `celkit film`: a child pokes a dumpling off the table. All the artwork is drawn in code, so it needs no image AI and no Blender.
Run the two commands above. Everything is written under `"film"` in `art/art.json`:

- a sudden push-in with focus lines from between the eyebrows (`zoom`, `lines`)
- a 20-frame hold, a one-frame smear and a one-frame black (`sheet`)
- sinking on impact, then slow-to-fast flight (`nudge`, `over`, `shake`, `path`)
- a two-frame negative when the dumpling lands on the child's head (`invert`)

The child is one drawing, legs included. The table (`book`) and the arms (`arms`) decide what is above and below the table top.
The artwork and sounds are under the same MIT License as celkit.
