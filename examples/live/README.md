# その場で話すキャラの作例（`celkit live`）

作例のあかりが、話しかけた声や文字に、声と表情と動きで答えます。

```bash
python -m pip install -e ".[live]"            # celkit のフォルダで
python -m celkit live examples/live --fake    # つながずに動かす（鍵もお金も要りません）
```

1. ブラウザで http://127.0.0.1:8766/ が開きます。左下の「つなぐ」を押します。
2. 何か文字を入れて Enter を押すと、あかりが用意した声で話し、表情が変わります（何を送っても同じ返事です）。
3. 「記録」を押すと、いつ何の気持ちに替わったかが見えます。
4. 止めるときは、動かした画面で Ctrl+C。

Gemini Live につないで本当に話すときは、`--fake` を外します（環境変数 `GEMINI_API_KEY`。お金がかかります）。

| ファイル | 中身 |
|---|---|
| `live.json` | 借りる場面（`examples/narration/akari`）、人物の決め、`--fake` の並び |
| `voice/scene.json` | `--fake` で流す声の一覧（`examples/narration/voices` の声を借りている） |

## 話す相手を変える

- 性格や話し方は `persona`、呼び名は `name`、声は `voice` を書きかえます。
- 先生と話すときは、`live.json` のはじめを次のように替えます（`--fake` の声は、あかりのままです）。

```json
 "scene": "../narration/teacher",
 "who": "teacher",
 "name": "先生",
 "voice": "ja-jp-training-6",
 "persona": "あなたは、アニメの作り方を教える先生です。落ち着いた、ていねいな話し言葉で、やさしく説明してください。返事は 1〜3 文で短く。分からないことは、分からないと言ってください。",
```

- ハルトと話すときは、次のように替えます。

```json
 "scene": "../narration/haruto",
 "who": "haruto",
 "name": "ハルト",
 "voice": "ja-jp-commercial-5",
 "persona": "あなたは、高校生の男の子「ハルト」です。明るくて人なつっこく、ちょっとからかうのが好きですが、やりすぎたらすぐ謝ります。友だちと話すような、くだけた日本語で話してください。返事は 1〜3 文で短く。分からないことは、分からないと言ってください。",
```

自分のキャラにするときは、`live.json` の `scene` を、その人のいる場面に替えます。要る物は [説明書](../../docs/reference.ja.md#その場で動かすcelkit-live) の「live で話せる人」。
絵と声は、celkit と同じ MIT ライセンスです（作った道具は [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) の 5）。

**English:** Akari, the sample character, answers on the spot. `python -m celkit live examples/live --fake` runs without a key or any cost: press 「つなぐ」 (connect) and send any text. Without `--fake` it talks through Gemini Live (`GEMINI_API_KEY`, paid).
