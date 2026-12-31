# ほかの方の道具・部品・サービスのライセンス

[English below](#third-party-notices-english)

celkit のコードは MIT ライセンスです（[LICENSE](LICENSE)）。Blender の中で動く台本 4 つだけは GPL-3.0-or-later です（下の 2）。
このファイルには、celkit が使ったり呼び出したりする、ほかの方の道具・部品・サービスと、それぞれのライセンスや規約をまとめました。

- 下の道具や部品は、このリポジトリには入っていません。使う人が `pip install` で入れたとき、または使うときに、それぞれの配り元から入ります。使うときや配るときは、それぞれのライセンスと規約に従ってください。
- 分かっている範囲では、ほかの方のコードを写してこのリポジトリに入れたところはありません。ほかの方の字体・音楽・3D の形も入れていません。このリポジトリに入っている絵・声・動画は、作例として作ったものと、README で見せている作品（どちらも下の 5）だけです。
- ここに書いたことは、2026-12-21〜24 に、入れた部品の情報と配り元の説明で確かめました。ライセンスや規約は変わることがあるので、使う前に配り元で確かめてください。法律の助言ではありません。

## 1. pip で入る Python の部品

`pyproject.toml` に書いてある部品です。

| 部品 | ライセンス | celkit で何に使うか | 中に入っている、ほかのライセンスのもの |
|---|---|---|---|
| NumPy | BSD-3-Clause | 計算 | |
| SciPy | BSD-3-Clause | 計算 | |
| Pillow | MIT-CMU | 絵を読む・書く | |
| opencv-python | Apache-2.0 | 絵の重ね合わせなど | FFmpeg（LGPL-2.1）。すべての wheel に入っている（配り元の説明） |
| soundfile | BSD-3-Clause | 音を読む・書く | Windows・macOS の wheel には libsndfile（LGPL-2.1）が入っている |
| librosa | ISC | 音を調べる | |
| Playwright | Apache-2.0 | 撮影（ブラウザを動かす） | 撮影に使う Chromium は別にダウンロードする（下の 2） |
| imageio-ffmpeg | BSD-2-Clause | パソコンに ffmpeg がないときに使う ffmpeg | FFmpeg の実行ファイル。Windows x64・Linux 版は GPL-3.0 で作られたもの（配り元の `tools/ffmpeg-sources.json` が指す gyan.dev と BtbN のビルド） |

日本語の口パク（`pip install -e ".[lipsync]"`）で入る部品:

| 部品 | ライセンス | celkit で何に使うか | 中に入っている、ほかのライセンスのもの |
|---|---|---|---|
| pyopenjtalk-prebuilt | MIT（Ryuichi Yamamoto） | 台詞の読みを音の並びにする | Open JTalk（Modified BSD、名古屋工業大学）、辞書（BSD-3-Clause、奈良先端科学技術大学院大学）、声のデータ mei（CC BY 3.0、名古屋工業大学。celkit は使わない） |
| pydomino-prebuilt | MIT（DWANGO） | 音 1 つずつの時刻を取る | 音の時刻を取るモデル、ONNX Runtime、Windows 版は DirectML の DLL |
| setuptools（82 より前） | MIT（Python Packaging Authority） | pyopenjtalk が読み込むときに使う（`pkg_resources`） | autocommand（LGPL-3.0）、importlib_metadata（Apache-2.0）、packaging（Apache-2.0 か BSD-2-Clause）、ほかは MIT |

入っていれば使う部品（`pyproject.toml` には入れていない）:

| 部品 | ライセンス | celkit で何に使うか |
|---|---|---|
| google-genai | Apache-2.0 | `celkit live`（Gemini Live で話す） |
| aiohttp | Apache-2.0 AND MIT | `celkit live` のページ |
| faster-whisper | MIT | `celkit live` で、返事の声を聞き直して文字に起こす（`relisten` を書いたとき）。初めて使うときに Whisper のモデルをダウンロードする（Whisper のモデルは MIT、OpenAI） |
| Demucs | コードは MIT（Meta Platforms, Inc. and affiliates）。**学習済みモデルのライセンスは、配り元が「はっきりしない」と書いている** | `celkit voicecut --split` で、効果音や音楽がまざった音から声だけを抜き出す。初めて使うときにモデル（htdemucs_ft）をダウンロードする |
| PyTorch | BSD-3-Clause | Demucs を動かすのに要り、`pip install demucs` で一緒に入る。celkit は入れない |

Demucs のモデルは、研究用だけに使えるデータを含む曲で学習しています。配り元は、はじめの頃のモデルについて、学術の目的のためだけに出したもので MIT は及ばない、とも書いています（[facebookresearch/demucs の issue 327](https://github.com/facebookresearch/demucs/issues/327)）。
仕事で使う動画には、使わない方が安全です。使うかどうかは、配り元の説明（[adefossez/demucs](https://github.com/adefossez/demucs) の README）を読んで決めてください（2026-12-24 に確かめた）。`--split` を使わなければ、Demucs は要りません。

## 2. 使うときに読み込む・呼び出す道具

| 道具 | ライセンス | celkit で何に使うか |
|---|---|---|
| Three.js 0.170.0 | MIT（three.js authors） | 撮影台のページ（`celkit/player/index.html`）が、jsDelivr（CDN）から読み込む |
| Chromium | BSD-3-Clause（The Chromium Authors）。中にはほかのライセンスの部品も入っている | Playwright が入れて、撮影に使う |
| FFmpeg | 作り方で LGPL-2.1 以上か GPL | パソコンに入っている `ffmpeg` を呼んで mp4 にする |
| Blender | GPL-3.0 | `celkit previz`（プリビズ）。Blender を別に入れて使う |
| Codex CLI | OpenAI の道具 | `celkit draw` で、原画を描かせる（gpt-image-2） |
| VOICEVOX | 下の 3 | 声を作る（使うと決めたとき） |

`celkit/tools/` の `previz_blender.py`・`previz_bg_blender.py`・`previz_room_blender.py`・`previz_cam.py` は、Blender の中で動く台本で、Blender の Python の仕組み（`bpy`・`mathutils`）を使います。
そのため、この 4 つは GPL-3.0-or-later で配ります（全文は [LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt)、ファイルの頭に `SPDX-License-Identifier` の印）。Blender の追加機能の公式の置き場も、GPL-3.0-or-later を求めています。
celkit のほかの所はこの 4 つを読み込まず、Blender を別のプログラムとして動かして渡すだけなので、MIT のままです。

Blender の説明書には、GPL は Blender というアプリに対するもので、Blender で作った作品には及ばない、と書かれています。

## 3. 使うサービス（使う人が、自分で登録して使う）

| サービス | celkit で何に使うか | 気をつけること |
|---|---|---|
| Google Gemini API | 声（音声合成）、Nano Banana 3（`cutout`・`faces`・`split`・`draw --nb3`・`previz --nb3`）、Gemini Live | [Google AI Studio と Gemini API の規約](https://aistudio.google.com/docs/terms)と、[生成 AI の禁止事項](https://policies.google.com/terms/generative-ai/use-policy)に従う。作った物の権利を Google は主張しない（規約）。Gemini で作った絵には、見えない透かし（SynthID）が入る（Google の説明）。お金がかかる |
| Google Flow | 画面から Nano Banana 3 で絵を描く（celkit からは呼ばない。描いた絵を celkit で使う） | Google の規約に従う |
| OpenAI（gpt-image-2） | Codex CLI 経由で原画を描かせる（`celkit draw`） | [OpenAI の利用規約](https://openai.com/policies/row-terms-of-use/)に従う。作った物の権利は使う人に渡される（規約） |
| fal | 描いた絵を大きな紙に清書させる（`celkit draw --clean`、`FAL_KEY` が要る） | fal と、呼ぶモデルの規約に従う。お金がかかる |
| ElevenLabs | 効果音や声を作る（celkit からは呼ばない。作った音を置いて使う） | [ElevenLabs の利用規約](https://elevenlabs.io/terms-of-use)と、[効果音などの追加の規約](https://elevenlabs.io/sound-effects-terms)に従う。お金を払わない使い方では、仕事に使えない（規約）。作った効果音は、動画などに入れて使う。音だけを単体で売ったり配ったりできないので、公開するリポジトリには音のファイルを入れない（追加の規約）。fal など、ほかのサービスから使うときは、そのサービスの規約にも従う |
| Seed Audio 1.5（ByteDance） | 声や効果音を作る（celkit からは呼ばない。作った音を置いて使う） | 使うサービス（[fal](https://fal.ai/models/bytedance/seed-audio-1.5/text-to-audio) など）の規約と、モデルの規約に従う。お金がかかる。人の声を見本に渡すときは、その人の了承を取る |
| Irodori-TTS（Aratako） | 手元のパソコンで声を作る（celkit からは呼ばない。作った音を置いて使う） | [コード](https://github.com/Aratako/Irodori-TTS)も[モデル](https://huggingface.co/Aratako/Irodori-TTS-v5-Small)（v5-Small）も MIT。配り元は、了承のない人の声のまね・なりすましと、人をだます使い方を禁じている。作った音には、見えない透かし（SilentCipher）が入る（配り元の説明） |
| VOICEVOX | 声（`cast.<人>.engine` を `"voicevox"` にしたとき） | 作った声を使うときは、「VOICEVOX:キャラ名」のクレジットが要る。声の使い方の決まりは、キャラごとの規約による（[VOICEVOX の利用規約](https://voicevox.hiroshiba.jp/term/)） |
| Adobe Mixamo | プリビズの人形と動き（`celkit previz`） | 人形と動きは、使う人が Mixamo から自分でダウンロードする。celkit には入っていない。ダウンロードした FBX は、リポジトリに入れて配らない（[Mixamo の FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)、[Mixamo の追加規約](https://wwwimages2.adobe.com/content/dam/cc/en/legal/servicetou/Mixamo-Addl-Terms-en_US-20210623.pdf)） |

## 4. 字体

celkit は字体を同梱していません。字幕や解説の画面は、パソコンに入っている字体（BIZ UDPGothic、Yu Gothic、Hiragino Sans、Noto Sans CJK JP など、見つかった順）で描きます。
字を入れた動画を配るときは、使った字体のライセンスを確かめてください。

## 5. 作例の絵と声

`examples/narration/`（先生・あかり・ハルト、お辞儀の 8 枚、台本の声）と `examples/hello/`（見本の背景）・`examples/oogesa/`（だんごを突く子ども）・`examples/mawari/`（子ぐまと部屋）・`examples/nakawari/`（お辞儀の 8 枚を使った、原画と中割りの作例）の絵と声は、celkit と同じ MIT ライセンスで、だれでも自由に使えます。自分の動画やキャラの元にしてもかまいません。

作った道具:

| もの | 作った道具 |
|---|---|
| 先生・あかり・ハルトの絵 | OpenAI の gpt-image-2（Codex CLI）と Google の Nano Banana 3（Google Flow と Gemini API）で描かせ、celkit で部品に分けた |
| お辞儀の 8 枚（`examples/narration/bow/`） | gpt-image-2（Codex CLI）で描かせ、fal 経由の gpt-image-2 で清書させた |
| 台本の声（`examples/narration/voices/`） | Google の Gemini 3.8 Flash TTS |
| 見本の背景（`examples/hello/`） | コード（`examples/hello/make_art.py`）だけで描いた |
| だんごを突く場面の絵（`examples/oogesa/`） | コード（`examples/oogesa/make_art.py`）だけで描いた。音も celkit のコードで作った音 |
| 子ぐまのまわりを回る場面の絵（`examples/mawari/`） | コード（`examples/mawari/make_art.py`）だけで描いた。部屋の形に貼るのに Blender を使う。音も celkit のコードで作った音 |

`docs/media/` の短編の動画と動く絵は、どんなものが作れるかを見せるために載せたもので、MIT には含めません。先生・あかり・ハルトが出てくる動く絵（`sensei`・`akari`・`haruto`・`live_haruto`・`live_akari`・`kaisetsu`）は、3 人と同じ MIT ライセンスです。
中割りの見比べの絵（`nakawari_hikaku`）の上の 2 段は、fal で動かした [FILM](https://github.com/google-research/frame-interpolation)（Apache-2.0）と [RIFE](https://github.com/hzwer/Practical-RIFE)（MIT）が作った絵です。違いを見せるために載せました。
振り向きの絵（`tooncrafter_furimuki`）は、OpenAI の画像生成で描いた横顔 2 枚から、[ToonCrafter](https://github.com/Doubiiu/ToonCrafter)（Apache-2.0）が作った絵です。どの道具も、celkit には入っていません。

| もの | 作った道具 |
|---|---|
| Claude の短編・キャラクター・ライブ・解説動画の絵 | OpenAI の gpt-image-2 と、Google の Nano Banana 3 で描かせた。動きの下絵に Adobe Mixamo の人形と動きを使ったものがある（人形そのものは映っていない） |
| 「うさぎの星返し」「ひとすくい」の絵 | コード（Python）だけで描いた |
| 「雨のおかえし」の絵 | Codex の画像生成（OpenAI）で描かせた |
| 「紙のクジラ」の絵 | Google の Nano Banana 3 で描かせた |
| 「真夜中のラーメン猫」の絵 | 画像 AI で描かせた |
| 「とおせんぼ」の音 | 音楽と一部の効果音は Stability AI の Stable Audio 3（Stability AI Community License）、足音などは celkit のコード。ほかの動く絵には音を入れていない |

`examples/narration/` の絵と声は AI で作ったので、次のことにも気をつけてください。

- 作った道具の規約（上の 3 の Google・OpenAI）にも従ってください。たとえば、人をだます使い方はできません。
- Gemini で作った絵や声には、見えない透かし（SynthID）が入っていることがあります。
- 国や地域によっては、AI で作った物に著作権が生じないことがあります。その場合も、自由に使ってかまいません。

---

# Third-party notices (English)

celkit's code is under the MIT License ([LICENSE](LICENSE)), except four scripts that run inside Blender, which are under GPL-3.0-or-later (section 2).
This file lists the third-party tools, packages and services that celkit uses or calls, with their licenses and terms.

- None of them are bundled in this repository. They are installed from their own sources when you run `pip install` or use the feature. Follow each one's license and terms when you use or redistribute it.
- As far as we know, no third-party code has been copied into this repository, and it contains no third-party fonts, music or 3D models. The only images, voices and videos in it are the examples and the works shown in the README (both in section 5).
- Checked on 2026-12-21 to 24 against the installed package metadata and each project's own pages. Licenses and terms change; check the source before you rely on them. This is not legal advice.

## 1. Python packages installed by pip

From `pyproject.toml`:

| Package | License | Used for | Bundled components under other licenses |
|---|---|---|---|
| NumPy | BSD-3-Clause | computation | |
| SciPy | BSD-3-Clause | computation | |
| Pillow | MIT-CMU | reading and writing images | |
| opencv-python | Apache-2.0 | image alignment etc. | FFmpeg (LGPL-2.1), in all wheels (per the project) |
| soundfile | BSD-3-Clause | reading and writing audio | libsndfile (LGPL-2.1) in the Windows and macOS wheels |
| librosa | ISC | audio analysis | |
| Playwright | Apache-2.0 | rendering (drives a browser) | Chromium is downloaded separately (section 2) |
| imageio-ffmpeg | BSD-2-Clause | ffmpeg when none is installed | an FFmpeg binary; the Windows x64 and Linux builds are GPL-3.0 builds (gyan.dev and BtbN, per the project's `tools/ffmpeg-sources.json`) |

Japanese lip-sync (`pip install -e ".[lipsync]"`):

| Package | License | Used for | Bundled components under other licenses |
|---|---|---|---|
| pyopenjtalk-prebuilt | MIT (Ryuichi Yamamoto) | turning lines into phonemes | Open JTalk (Modified BSD, Nagoya Institute of Technology), dictionary (BSD-3-Clause, Nara Institute of Science and Technology), the "mei" voice (CC BY 3.0, Nagoya Institute of Technology; not used by celkit) |
| pydomino-prebuilt | MIT (DWANGO) | timing each phoneme | its alignment model, ONNX Runtime, and DirectML DLLs on Windows |
| setuptools (below 82) | MIT (Python Packaging Authority) | needed when pyopenjtalk is loaded (`pkg_resources`) | autocommand (LGPL-3.0), importlib_metadata (Apache-2.0), packaging (Apache-2.0 or BSD-2-Clause); the rest are MIT |

Used when installed (not in `pyproject.toml`):

| Package | License | Used for |
|---|---|---|
| google-genai | Apache-2.0 | `celkit live` (talking through Gemini Live) |
| aiohttp | Apache-2.0 AND MIT | the `celkit live` page |
| faster-whisper | MIT | `celkit live`: re-transcribing the replies (when `relisten` is set). Downloads a Whisper model on first use (Whisper models: MIT, OpenAI) |
| Demucs | Code: MIT (Meta Platforms, Inc. and affiliates). **The project's README says the license of the pretrained models is not clear** | `celkit voicecut --split`: extracting the voice from audio mixed with sound effects or music. Downloads a model (htdemucs_ft) on first use |
| PyTorch | BSD-3-Clause | Needed by Demucs and installed with it (`pip install demucs`). celkit does not install it |

The Demucs models were trained on music that includes data usable only for research. For the early models, the author also wrote that the weights are provided for scientific purposes and are not covered by the MIT License ([facebookresearch/demucs issue 327](https://github.com/facebookresearch/demucs/issues/327)).
It is safer not to use them for commercial videos. Read the project's README ([adefossez/demucs](https://github.com/adefossez/demucs)) and decide for yourself (checked 2026-12-24). Without `--split`, Demucs is not needed.

## 2. Tools loaded or called at run time

| Tool | License | Used for |
|---|---|---|
| Three.js 0.170.0 | MIT (three.js authors) | loaded by the player page (`celkit/player/index.html`) from jsDelivr (CDN) |
| Chromium | BSD-3-Clause (The Chromium Authors), with components under other licenses | installed by Playwright, used for rendering |
| FFmpeg | LGPL-2.1-or-later or GPL, depending on the build | the `ffmpeg` on your computer makes the mp4 |
| Blender | GPL-3.0 | `celkit previz`; install Blender separately |
| Codex CLI | an OpenAI tool | `celkit draw` has it draw key drawings (gpt-image-2) |
| VOICEVOX | see section 3 | voices, if you choose it |

`previz_blender.py`, `previz_bg_blender.py`, `previz_room_blender.py` and `previz_cam.py` in `celkit/tools/` are scripts that run inside Blender and use its Python API (`bpy`, `mathutils`).
They are therefore distributed under GPL-3.0-or-later (full text in [LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt); each file starts with an `SPDX-License-Identifier` line). Blender's official extensions platform also requires GPL-3.0-or-later for add-ons.
The rest of celkit does not import these scripts; it runs Blender as a separate program and hands them over, so it stays MIT.

The Blender manual says the GPL covers the Blender application, not the artwork you make with it.

## 3. Services (you sign up and use them yourself)

| Service | Used for | Notes |
|---|---|---|
| Google Gemini API | voices (text-to-speech), Nano Banana 3 (`cutout`, `faces`, `split`, `draw --nb3`, `previz --nb3`), Gemini Live | Follow the [Google AI Studio and Gemini API terms](https://aistudio.google.com/docs/terms) and the [Generative AI Prohibited Use Policy](https://policies.google.com/terms/generative-ai/use-policy). Google does not claim ownership of generated content (terms). Images generated with Gemini carry an invisible SynthID watermark (Google's docs). Paid. |
| Google Flow | drawing with Nano Banana 3 in the browser (celkit does not call it; you use the drawings in celkit) | Follow Google's terms. |
| OpenAI (gpt-image-2) | key drawings through Codex CLI (`celkit draw`) | Follow the [OpenAI Terms of Use](https://openai.com/policies/row-terms-of-use/). OpenAI assigns its rights in the output to you (terms). |
| fal | redrawing a sheet at a larger size (`celkit draw --clean`, needs `FAL_KEY`) | Follow fal's terms and those of the model it calls. Paid. |
| ElevenLabs | making sound effects and voices (celkit does not call it; you put the audio in place) | Follow the [ElevenLabs Terms of Service](https://elevenlabs.io/terms-of-use) and the [additional terms that cover Sound Effects](https://elevenlabs.io/sound-effects-terms). Free use is non-commercial only (terms). Use generated sound effects as part of a work such as a video: they may not be sold or distributed as separate audio files, so do not put them in a public repository (additional terms). If you use it through another service such as fal, follow that service's terms too. |
| Seed Audio 1.5 (ByteDance) | making voices and sound effects (celkit does not call it; you put the audio in place) | Follow the terms of the service you use (such as [fal](https://fal.ai/models/bytedance/seed-audio-1.5/text-to-audio)) and of the model. Paid. Get consent before using someone's voice as a reference. |
| Irodori-TTS (Aratako) | making voices on your own PC (celkit does not call it; you put the audio in place) | Both the [code](https://github.com/Aratako/Irodori-TTS) and the [model](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) (v5-Small) are MIT. The author forbids cloning or impersonating a person without consent and misleading uses. Generated audio carries an inaudible watermark (SilentCipher), according to the author. |
| VOICEVOX | voices (when `cast.<who>.engine` is `"voicevox"`) | Generated voices need a credit such as "VOICEVOX:character name". How a voice may be used depends on that character's own terms ([VOICEVOX terms](https://voicevox.hiroshiba.jp/term/)). |
| Adobe Mixamo | previz characters and motions (`celkit previz`) | Download characters and motions from Mixamo yourself; celkit includes none. Do not commit downloaded FBX files to a repository you share ([Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html), [Mixamo Additional Terms](https://wwwimages2.adobe.com/content/dam/cc/en/legal/servicetou/Mixamo-Addl-Terms-en_US-20210623.pdf)). |

## 4. Fonts

celkit bundles no fonts. Subtitles and explainer screens use fonts installed on your computer (the first found of BIZ UDPGothic, Yu Gothic, Hiragino Sans, Noto Sans CJK JP, …).
If you distribute a video with text in it, check the license of the font that was used.

## 5. Example images and voices

The images and voices in `examples/narration/` (the teacher, Akari and Haruto, the eight bow drawings, the script voices), `examples/hello/` (sample backgrounds), `examples/oogesa/` (a child poking a dumpling), `examples/mawari/` (a little bear and its room) and `examples/nakawari/` (key drawings and in-betweens, using the bow drawings) are under the same MIT License as celkit. Anyone may use them freely, including as a base for your own videos or characters.

How they were made:

| What | Made with |
|---|---|
| The teacher, Akari and Haruto | drawn with OpenAI gpt-image-2 (Codex CLI) and Google Nano Banana 3 (Google Flow and the Gemini API), split into parts with celkit |
| The eight bow drawings (`examples/narration/bow/`) | drawn with gpt-image-2 (Codex CLI), redrawn at a larger size with gpt-image-2 through fal |
| The script voices (`examples/narration/voices/`) | Google Gemini 3.8 Flash TTS |
| Sample backgrounds (`examples/hello/`) | drawn by code only (`examples/hello/make_art.py`) |
| The dumpling scene (`examples/oogesa/`) | drawn by code only (`examples/oogesa/make_art.py`); its sounds are generated by celkit's code |
| The circling scene (`examples/mawari/`) | drawn by code only (`examples/mawari/make_art.py`); Blender projects the pictures onto the room; its sounds are generated by celkit's code |

The short films in `docs/media/` (video and moving pictures) are here to show what can be made and are not covered by the MIT License. The moving pictures of the teacher, Akari and Haruto (`sensei`, `akari`, `haruto`, `live_haruto`, `live_akari`, `kaisetsu`) are under the MIT License, like the characters themselves.
The top two rows of the in-between comparison (`nakawari_hikaku`) were made by [FILM](https://github.com/google-research/frame-interpolation) (Apache-2.0) and [RIFE](https://github.com/hzwer/Practical-RIFE) (MIT), run on fal, to show the difference.
The head turn (`tooncrafter_furimuki`) was made by [ToonCrafter](https://github.com/Doubiiu/ToonCrafter) (Apache-2.0) from two profile drawings made with OpenAI image generation. None of these tools is included in celkit.

| What | Made with |
|---|---|
| Pictures in the films, characters, live talk and explainer video by Claude | OpenAI gpt-image-2 and Google Nano Banana 3. Some motion guides used Adobe Mixamo characters and motions (the figures themselves do not appear) |
| Pictures in "The Rabbit Returns a Star" and "One Scoop" | drawn by code (Python) only |
| Pictures in "Thanks for the Rain" | Codex's image generation (OpenAI) |
| Pictures in "The Paper Whale" | Google Nano Banana 3 |
| Pictures in "Midnight Ramen Cat" | an image model |
| Sound in "Toosenbo" | music and some effects: Stable Audio 3 by Stability AI (Stability AI Community License); footsteps and similar sounds: celkit's code. The other moving pictures have no sound |

Because the images and voices in `examples/narration/` were made with AI:

- Also follow the terms of the tools that made them (Google and OpenAI, section 3). For example, they may not be used to deceive people.
- Images and voices made with Gemini may carry an invisible SynthID watermark.
- In some countries and regions, AI-generated material may not be protected by copyright. Either way, you are free to use it.
