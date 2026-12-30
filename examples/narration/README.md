# 作例: 解説動画の話し手（先生とあかり）

[English below](#example-presenters-for-an-explainer-video)

アニメの「中割り」を説明する短い解説動画です。`celkit narrate` で、解説の画面の下の角にキャラを置いて話させます。

- `solo/` … 先生が一人で説明する（約 42 秒）
- `duo/` … あかりが聞いて、先生が答える掛け合い（約 45 秒）

声は `voices/` に入っているので、API の鍵がなくても、お金をかけずに最後まで作れます。

```bash
python -m pip install -e ".[lipsync]"            # 日本語の口パク（Python 3.10・3.11）。README の「台詞と口パク」
python -m celkit narrate examples/narration/solo  # → examples/narration/solo/build/solo.mp4
python -m celkit narrate examples/narration/duo   # → examples/narration/duo/build/duo.mp4
```

1 本につき数分かかります（人を 1 コマずつ撮るため）。

## 入っているもの

| フォルダ | 中身 |
|---|---|
| `teacher/`・`akari/`・`haruto/` | 話し手の場面（`scene.json`）と、部品に分けたセル（`art/cels/`）。元の絵は入っていません |
| `slides.py`・`bow/` | 解説の画面（お辞儀の原画と中割り 8 枚、重ねた絵、頭の動いた幅の目盛り） |
| `solo/`・`duo/` | 台本（`narration.json`） |
| `voices/` | 台本の声の控え（Gemini の音声合成で作ったもの） |

## 変えてみる

- **台詞を変える**: `narration.json` の `text`（読み）と `subtitle`（字幕）を書きかえます。変えた台詞だけ、Gemini の音声合成で声を作り直します（環境変数 `GEMINI_API_KEY` が要り、お金がかかります）。
- **後ろを自分の動画にする**: `content` を `{"video": "my.mp4"}` にします。動画の音は声と混ぜ、動画が長ければ、話し手は動画の終わりまで動き続けます。
- **話し手を替える**: `cast` の名前（`who` も）を `haruto`、`from` を `../haruto` にすると、ハルトが話します（この台本では、ハルトは使っていません。声は `narration.json` の台詞を変えたときと同じく作り直します）。
- **自分のキャラにする**: `cast.<人>.from` に、自分のキャラの場面のフォルダを書きます。

書き方の全部は [docs/reference.ja.md](../../docs/reference.ja.md) の「解説動画のナレーション役」にあります。

## 使ってよい範囲

先生・あかり・ハルトの絵、お辞儀の絵、台本の声は、celkit と同じ MIT ライセンスです。だれでも自由に使えます。自分の解説動画の話し手にしたり、自分のキャラの元にしたりしてもかまいません。

絵は、OpenAI の gpt-image-2 と Google の Nano Banana 3 で描かせ、celkit で部品に分けたものです。声は Google の Gemini 3.8 Flash TTS で作りました。
AI で作ったものなので、作った道具の規約にも従ってください。Gemini で作った絵や声には、見えない透かし（SynthID）が入っていることがあります。
くわしくは [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) の「作例の絵と声」にあります。

---

## Example: presenters for an explainer video

A short explainer about in-betweens in animation. `celkit narrate` places the characters in the lower corners of the explainer screen and has them talk.

- `solo/` … the teacher explains alone (about 42 s)
- `duo/` … Akari asks and the teacher answers (about 45 s)

The voices are included in `voices/`, so it runs to the end with no API key and no cost.

```bash
python -m pip install -e ".[lipsync]"            # Japanese lip-sync (Python 3.10 / 3.11)
python -m celkit narrate examples/narration/solo  # → examples/narration/solo/build/solo.mp4
python -m celkit narrate examples/narration/duo   # → examples/narration/duo/build/duo.mp4
```

Each takes a few minutes. Changing a line regenerates only that line's voice with Gemini text-to-speech (needs `GEMINI_API_KEY`, paid).
To put your own video behind the presenters, set `content` to `{"video": "my.mp4"}`.

### What you may do with them

The drawings of the teacher, Akari and Haruto (`haruto/`, not used in these two scripts), the bow drawings and the script voices are under the same MIT License as celkit. Anyone may use them freely, as presenters in your own explainer videos or as a base for your own characters.
The drawings were made with OpenAI gpt-image-2 and Google Nano Banana 3 and split into parts with celkit; the voices were made with Google Gemini 3.8 Flash TTS.
Because they were made with AI, also follow the terms of those tools. Images and voices made with Gemini may carry an invisible SynthID watermark.
See "Example images and voices" in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
