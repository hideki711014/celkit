# celkit — a cel-animation camera stand, in code

[日本語](README.md)

celkit makes short anime-style videos the way traditional cel animation was shot, without video-generation AI ([why, and how it compares with other tools](#why-make-it-without-video-generation-ai)).

[![Highlights of the short film "Toosenbo": a cat bigger than a house sleeps across the road to school](docs/media/toosenbo.webp)](docs/media/toosenbo.mp4)

Highlights of the short film "Toosenbo" ("Blocking the Way"). All 30 seconds, with sound, can be played just below (or open the [video file](docs/media/toosenbo.mp4)). An image model drew the pictures; celkit layered, moved and filmed them.
It was made by a Claude that had never used celkit and was given only the manual in this repository. Four spots were then fixed to finish it.

https://github.com/user-attachments/assets/79b789da-d5a7-43de-9da0-66644b707ed2

- Artwork is split into layers (sky, background, characters, foreground) that are placed **at real distances** and filmed with a Three.js camera. When the camera moves, near layers shift more than far ones, like a multiplane camera stand.
- Mouth drawings are swapped at 24 frames per second, timed phoneme by phoneme from the recorded or generated voice (Japanese).
- Everything specific to a scene lives in that scene folder's `scene.json`. Rendering the same scene always gives the same video.
- The same scene can also be rendered as a "making-of" view that shows the layers from the side (placing them one by one, comparing with and without lighting, and so on).

## Made with celkit

These were made with celkit by AI agents, some of them with a person watching and asking for changes. Each moving picture is a few seconds cut from the full video, made smaller and without sound.

### Made by Claude

| **Chasing the Hat** | **Red Light, Green Light** | **The Last Piece** |
|:---:|:---:|:---:|
| ![A girl runs along the seafront after her hat](docs/media/boushi.webp) | ![A boy running beside a daruma doll stops dead in a puff of dust](docs/media/daruma.webp) | ![Two people glare nose to nose, then brawl inside a cloud of smoke](docs/media/karaage.webp) |
| The run is a set of drawings swapped in turn; the sea and the road slide at different speeds | A run, a sudden stop and a puff of dust; the lettering of the chant is timed to the action | A fight over the last piece of fried chicken, with the exaggerated style of 1980s–90s anime |
| **The First Strike** | **Rooftop Dance** | **Chasing the Train** |
| ![A girl in a headband strikes a big drum and the camera pulls back over a festival](docs/media/taiko.webp) | ![A girl with a ponytail dances on a rooftop at dusk](docs/media/odori.webp) | ![Three children chase a steam train crossing a bridge at sunset](docs/media/kisha.webp) |
| From the strike on the drum, the camera pulls back until the whole festival town is in view | The motion was planned with a 3D figure, then drawn over by an image model | The train, its smoke and the children move on separate layers |
| **I Can’t Say “Please, Sit”** | **The Cat at the Kotatsu** | **What to Call You** |
| ![An elderly woman holding a strap smiles and answers](docs/media/seki.webp) | ![A grandmother wraps a newly knitted red scarf around her cat](docs/media/kotatsu.webp) | ![A girl looks up at a boy and talks to him by a river at sunset](docs/media/yobikata.webp) |
| A story about giving up a seat, with lip-sync and subtitles timed to the lines | A knitting grandmother and her cat, with spoken lines and the cat’s thoughts | Two people talking by a river at sunset |
| **Night Crossing** | **Evening Train** | |
| ![A train passes a figure waiting at a crossing on a rainy night as the red lights blink](docs/media/fumikiri.webp) | ![Sunset scenery scrolls past a train window until the train enters a tunnel](docs/media/train.webp) |  |
| Each light is its own layer, so the red signals and the street lamps can go on and off | The scenery scrolls past the window and the light drops in the tunnel |  |

### Made by Codex

| **The Rabbit Returns a Star** | **One Scoop** | **Thanks for the Rain** |
|:---:|:---:|:---:|
| ![A rabbit in a red scarf leaps between rooftops in front of a huge moon](docs/media/hoshigaeshi.webp) | ![A black cat leaning out of its frame tosses a goldfish into a seascape](docs/media/hitosukui.webp) | <img src="docs/media/okaeshi.webp" width="200" alt="A felt rabbit holds a red umbrella over a little bird"> |
| A paper-cut rabbit runs over the rooftops; the pictures are drawn by code too | A black cat in a painting tosses a goldfish into the next one; the pictures are drawn by code too | Felt-doll pictures, moved part by part |

### Made by Antigravity

| **The Paper Whale** | **Midnight Ramen Cat** |
|:---:|:---:|
| ![A paper-cut whale slowly crosses in front of the moon](docs/media/kujira.webp) | ![A black cat in a headband serves ramen to a delighted calico](docs/media/ramen.webp) |
| A whale crosses above a paper-cut town, and lights come on in the windows | The steam is a set of drawings swapped in turn |

### Characters, live talk and explainer videos (Claude)

| **The teacher** | **Akari** | **Haruto** |
|:---:|:---:|:---:|
| ![The teacher’s face changes from thinking to hesitating](docs/media/sensei.webp) | ![Akari laughs, then looks thoughtful](docs/media/akari.webp) | ![Haruto turns away shyly, then looks down sadly](docs/media/haruto.webp) |
| Eyes, brows, mouth and hair are drawn as parts and move with the mood | She laughs, then thinks | He looks away shyly, then droops |
| **Talking live (Haruto)** | **Talking live (Akari)** | **Explainer videos** |
| ![Haruto laughs and answers what a friend said](docs/media/live_haruto.webp) | ![Akari smiles shyly and answers a compliment on her hair clip](docs/media/live_akari.webp) | ![The teacher and Akari explain in-betweens with drawings of a bow](docs/media/kaisetsu.webp) |
| Talk with a character in the browser (prototype, `celkit live`) | Mouth, face and body follow the reply | Two of your characters explain things in a dialogue (`celkit narrate`) |

**The teacher, Akari and Haruto are free for anyone to use** (MIT License, same as celkit). Their drawings, split into parts, are in [examples/narration](examples/narration) (`teacher`, `akari`, `haruto`), ready to present your explainer videos or to talk live.

The drawing style depends on what you ask the image model for, or how you draw with code. See "Making your own scene" and "Filming exaggerated moments" below for how to make them.

## Why make it without video-generation AI

celkit may have an image model draw the **pictures**, but it does not leave the **movement** to AI (you can also use only your own drawings).
You write in the scene file which drawing is shown for how many frames and how the camera moves. That gives you:

- **Control of movement and timing, frame by frame.** Hold, burst, stop: each length can be changed in steps of 1/24 second.
- **Fixes in one place only.** Swap a single mouth drawing or one foreground layer and film again; nothing else changes.
- **Faces and clothes that rarely change midway**, because the same drawings and parts are reused. You can also look at each new in-between and have it redrawn if it is off.
- **As many retakes as you like.** Changing the camera, the light or the timing needs no AI.
- **Things you keep and use again.** Characters, backgrounds and mouths go into the next short or an explainer video.
- **A making-of.** The same scene can be filmed with the layers being placed one by one.

In return, **it takes work**: you plan the movement and get the drawings together yourself.
For a whole clip from one sentence, or for water, smoke and cloth that keep flowing smoothly, video-generation AI is the better choice.

### Compared with tools that make in-betweens automatically (RIFE, FILM and others)

Some tools make the pictures between two drawings automatically. Here is the same girl bowing:

![In-betweens of a bow compared. FILM: the head loses its shape. RIFE: the head is doubled and see-through. celkit: the shapes hold](docs/media/nakawari_hikaku.webp)

- **Top two rows (FILM, RIFE)**: each was given the left and right pictures, background included, and made the two in between (run on fal, December 2026). The head moves by about a fifth of her height.
- **Bottom row (celkit)**: stick-figure guides set the poses, and an image model drew all eight drawings of the bow on one sheet. These are numbers 3 to 6.
- The left and right pictures differ between the top rows and the bottom row, so the conditions are not identical. Results also depend on the version and settings of each tool.

| Tool | How it makes the in-betweens | Good for | Watch out for |
|---|---|---|---|
| **celkit** (`celkit draw`) | stick-figure guides set the poses and an image model draws them (or you do) | large body movement; you decide things like "the head follows an arc" or "it starts slowly" | takes work; some drawings miss, so you have them redrawn and choose |
| [RIFE](https://github.com/hzwer/Practical-RIFE) | works out what moved where, then shifts and blends the two pictures | adding frames to a finished video to make it smoother; fast, with versions tuned for anime | you cannot choose the pose in between; in our test the head was doubled where the movement was large |
| [FILM](https://github.com/google-research/frame-interpolation) | also shifts and blends the two pictures | the time between two similar photos | you cannot choose the pose in between; in our test the head lost its shape where the movement was large; the repository was archived in October 2025 |
| Video-generation AI given a first and a last picture ([ToonCrafter](https://github.com/Doubiiu/ToonCrafter), [AnimeGen](https://huggingface.co/aidealab/AnimeGen-I2V) and others) | the AI makes new video for the part in between | when you want the AI to decide the movement too | hard to decide which pose lands on which frame; in our tests the eye color or the hair clip changed midway (ToonCrafter: see below; AnimeGen: only a light version was tried) |

Where the movement was small (in our test, the head moving up to about a tenth of her height), FILM gave clean in-betweens. You can also split the work: automatic for small movements, drawn for large ones.

As an example of video-generation AI, ToonCrafter was given a left profile, a right profile and a text prompt asking for a turn through the front, and made the frames between them. All 16 frames are shown, with none left out:

![All 16 frames of a head turn made by ToonCrafter. She turns through a front view, but her eyes are brown only while she is turning](docs/media/tooncrafter_furimuki.webp)

- **Good**: she turns through a nearly front view that was never given, and the head neither loses its shape nor doubles.
- **Watch out**: she turns only in frames 5 to 9 and stays in profile for almost all the rest. During the turn her eyes go from blue-green to brown and back.
- **With a front view given as well**: in two runs of 31 frames, she stayed facing front for about 20 frames in one and about 10 in the other.
- Tested at 512×320 in December 2026. The picture shows the smoothest of four runs (with and without the text prompt, two random seeds each).

How to have them drawn with celkit is in "[Having key drawings and in-betweens drawn](#having-key-drawings-and-in-betweens-drawn-celkit-draw)" below.

## What it can do

- **Film layers placed in depth**: pan, push in and pull out. Each layer can be moved, swayed, bent with a mesh (for the give of a body), or given particles such as snow and a soft glow.
- **Cycles**: loop drawings such as a walk and scroll the background in step with the feet; scroll the scenery outside a train window.
- **Mouths and eyes**: for Japanese lines, mouth shapes are chosen from phoneme timings taken from the voice. There is also a classic open/close lip flap driven by loudness alone, which works for any language. Blinks and timed expression changes are supported.
- **Moods**: put a mood such as "tired" or "embarrassed" (written in Japanese, e.g. 疲れ・照れ) on a time or a line, and the mood dictionary (`celkit/moods.json`) chooses the eye and mouth drawings, the order in which they change, the head and shoulder position, the speed and depth of breathing, a one-time body movement when the mood changes (such as a sigh) and the tone of voice.
- **Backgrounds that fit the camera**: celkit follows the camera move and tells you how wide and how many pixels to paint each background, with the prompt for the image model (`celkit bgguide`).
- **Key drawings and in-betweens**: one drawing of a girl standing, one of her bowing deeply, and an image model draws the ones in between from stick-figure guides; celkit cuts the sheet and lines the drawings up (`celkit draw`). Your own drawings work the same way. This is the most laborious part of cel animation, so there is an example to practise with (see "Having key drawings and in-betweens drawn" below).
- **Voices and sound**: each line's voice comes from Gemini text-to-speech or VOICEVOX, or is an audio file you made with another tool (ElevenLabs, Seed Audio 1.5, Irodori-TTS, …) or recorded (see "Tools for voices and sound" below). Inner voice, subtitles, and timed sound effects and ambience are mixed in.
- **Making-of views**: show the layers from the side, place them one by one, compare with and without lighting side by side, and show what the camera sees in a small inset, all from the same scene.
- **Exaggerated anime moments**: a long hold, a one-frame smear, sinking on impact, focus lines, a single black frame, a negative flash, quick push-ins. You write them next to the exposure sheet (which drawing is shown for how many frames) and celkit joins the cuts into one film (`celkit film`; it needs only drawings and backgrounds, no Blender). A person sitting at a table can have their legs under the table and their arms above it, from a single drawing.
- **Optional camera finish**: add slanting light, a soft glow and lens blur, per cut and per layer. With it the picture looks softer and more modern; without it, lines and colours stay as crisp as painted cels. `--plain` also films a version without the finish, so you can compare and choose.
- **Presenters for explainer videos**: put your characters in the lower corners of an explainer screen or of your own video, and have one of them talk or two of them talk to each other (`celkit narrate`). Once a character is set up, you can reuse it for other explainers by changing the lines and what is shown behind.
- **A character you can talk to** (experimental): talk to a character in the browser by microphone or text. It connects to Gemini Live, and the mouth, expression and body move with the answers (`celkit live`; you can also watch the sample character Akari move without connecting).
- **Review**: open the scene in a browser and scrub through time (`play`), or make a contact sheet of chosen frames (`stills`).
- **Reproducible**: nothing depends on things that change from run to run (fresh random numbers, the current time), so the same scene gives the same video. With the sample scene we checked that the mp4 from `render` is byte-identical even when the folder is moved. Shorts made with `film` can come out with tiny differences that you cannot see.
- Frame size and frame rate are set by `size` and `fps` in `scene.json` (default 1920×1080, 24 fps).

## What it cannot do / limitations

- **It does not animate drawings by itself.** You draw the artwork, or have an image model draw it one picture at a time. Motion comes from swapping drawings and moving or bending layers. Continuous full-body action (running, dancing) takes many drawings: settle the motion with a previz first, then draw on top of it (see "Making your own scene").
- **Tested on Windows 11 only.** macOS and Linux are untested (on Linux without a Japanese font, the making-of captions may not show).
- **Python**: the sample was run end to end on 3.11, 3.12 and 3.13. The Japanese lip-sync package (pyopenjtalk) **installs only on Python 3.10 and 3.11**.
- **Needs an internet connection**: the player loads Three.js from a CDN (cdn.jsdelivr.net) when rendering and viewing. The first run also downloads the rendering browser (Chromium) and, for lip-sync, a dictionary (about 23 MB, from GitHub).
- **Rendering is slow**: frames are captured one by one in a browser. The 8-second sample takes 30–40 seconds; with the making-of part (22 seconds) 1–2 minutes. The mp4 favours quality and is large (about 20 MB for the 8-second main cut, about 58 MB for the 22-second making-of).
- **Phoneme timing is Japanese only.** For other languages, use the loudness-driven mode (`"lipsync": {"mode": "level"}`).
- The detailed reference for `scene.json` is in Japanese only ([docs/reference.ja.md](docs/reference.ja.md)).

## Try it with Claude Code

If you can use Claude Code, you can render the sample to mp4 on a machine with nothing else installed, just by asking:
the steps are in [CLAUDE.md](CLAUDE.md), which Claude Code reads and follows.

> Clone https://github.com/hideki711014/celkit and run the sample.

- Without Python, it creates a Python 3.11 environment with uv (a tool that provides Python and creates the environment; it uses a Python 3.11 already on the PC, or downloads one).
- Without ffmpeg, it uses the ffmpeg bundled in a Python package.
- It downloads Python packages and the rendering browser (a few hundred MB in total). Rendering takes a few minutes.
- The sample has no spoken lines, so the mp4 is silent.
- Paid tools (voice generation, image generation) are not used unless you ask.

Once the sample works, you can go on with requests like these:

> With the bow example (examples/nakawari), have an image model draw the key drawings and in-betweens.

> Let me talk to the sample character Akari (celkit live).

> Have the teacher and Akari explain ... (celkit narrate).

## Try the sample (about 5 minutes)

The sample scene `examples/hello` (a hill at dusk) is drawn entirely in code, so it needs no image AI and no voice AI.

```bash
git clone https://github.com/hideki711014/celkit.git
cd celkit
python -m venv .venv                      # no Python? with uv: uv venv --seed --python 3.11 .venv
.venv\Scripts\activate                   # Windows (macOS/Linux: source .venv/bin/activate)
python -m pip install -e .
python -m playwright install chromium     # the browser used for rendering (once)
python -m celkit doctor                   # check that everything needed is there (and how to fix what is not)
python -m celkit demo                     # draw the sample and render the main cut and the making-of to mp4
python -m celkit play examples/hello      # open it in a browser and scrub through time (Ctrl+C to stop)
```

**If `activate` stops in Windows PowerShell with "running scripts is disabled on this system"**, go on in one of these two ways (if you just carry on, everything is installed into a different Python, not into `.venv`):

- Open Command Prompt (cmd) and run the steps above there.
- Stay in PowerShell, skip `activate`, and write `.venv\Scripts\python` wherever this README says `python` (for example `.venv\Scripts\python -m pip install -e .`).

Outputs: `examples/hello/build/hello.mp4` (main cut) and `examples/hello/build/hello_making.mp4` (with the making-of, layers placed one by one).
For a quicker first look, use `python -m celkit demo --scale 0.5` (half size).

`demo` runs these six steps in turn; you can also run them one by one.

```bash
python examples/hello/make_art.py         # draw the sample artwork
python -m celkit art      examples/hello  # turn the artwork into cels
python -m celkit voice    examples/hello  # no lines here, so this only writes silence
python -m celkit lipsync  examples/hello  # build the timesheet
python -m celkit render   examples/hello                # main cut
python -m celkit render   examples/hello --view making  # with the making-of
```

- ffmpeg: one on your PATH is used if present; otherwise the one bundled in the imageio-ffmpeg package.
- `play` serves at `http://127.0.0.1:8765/`. Use `--port 8800` to change the port and `--no-open` to not open a browser.

## Lines and lip-sync

For a scene with lines, make the voices (`voice`) and then the mouth timesheet (`lipsync`). Japanese lip-sync needs extra packages:

```bash
python -m pip install -e ".[lipsync]"     # Python 3.10 and 3.11 only (installs numpy below 2)
```

- The first `lipsync` run makes pyopenjtalk download its dictionary (about 23 MB) from GitHub.
- **On Windows, create the virtual environment on an ASCII-only path.** pyopenjtalk cannot open its dictionary from a path with non-ASCII characters (spaces are fine). Scene folders may be anywhere. If you cannot move the environment, copy the dictionary folder (`site-packages/pyopenjtalk/open_jtalk_dic_utf_8-1.11`) to an ASCII-only path and set the `OPEN_JTALK_DICT_DIR` environment variable to it.
- The loudness-driven mode (`"lipsync": {"mode": "level"}`) needs no extra packages and works for any language.
- Each line's voice comes from one of:
  - Gemini text-to-speech (put your key in `GEMINI_API_KEY`)
  - VOICEVOX (running locally)
  - an audio file made with another tool or recorded (the line's `"file"`, relative to the scene folder; wav, mp3, …)

### Tools for voices and sound

We recommend three: **Gemini text-to-speech, ElevenLabs and Seed Audio 1.5**. To work on your own PC only, there are tools such as **Irodori-TTS**.

| Tool | Good for | With celkit |
|---|---|---|
| [Gemini text-to-speech](https://aistudio.google.com/docs/speech-generation) | dialogue; you describe the delivery in plain words | called directly by `celkit voice` (`GEMINI_API_KEY`) |
| [ElevenLabs](https://elevenlabs.io/) | sound effects, ambience, animal calls (Sound Effects), such as a cat, which speech models do poorly | put the audio in `sfx` (played at a set time) or in a line's `"file"` |
| [Seed Audio 1.5](https://fal.ai/models/bytedance/seed-audio-1.5/text-to-audio) (on fal and elsewhere) | children's voices and shouting; it can also make the lines and effects for a whole video at once | put the audio in a line's `"file"`; split a combined recording into lines with `celkit voicecut` |
| [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) (local, Japanese) | many lines, such as narration | put the wav in a line's `"file"` |
| VOICEVOX (local, Japanese) | fixed character voices; you adjust the intonation yourself | `"engine": "voicevox"` in `cast`; needs a credit |

- The quickest way to choose a voice is to make the same line with two or three tools and compare them by ear.
- The first three cost money, depending on how and how much you use them. What you may do with the result (commercial use, handing out the audio on its own, credits) differs from tool to tool: section 3 of [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) links to each provider's terms.

## Making your own scene

A scene is one folder, and it can live anywhere (it does not have to be inside the celkit folder).

**Decide three things before you draw.**

1. **Always put what moves (people, animals, vehicles) and what stays still (ground, fences, buildings) in separate pictures on separate layers.**
   A layer is moved and bent as a whole: if a cat and the fence behind it are one picture, swinging the tail bends the fence too.
   Give both layers nearly the same `depth` (ground 11, cat 10.9) so the feet do not slide when the camera moves.
2. **Unless the piece is abstract (shapes and patterns only), we recommend starting with a previz:** a short video of the motion alone, made with stick figures or a 3D doll.
   This matters most when a body moves: running, walking, dancing. If you notice odd motion only after drawing, everything has to be redrawn.
   - No extra tools: draw 6–12 stick figures and play them with `celkit film` from an `art.json` like this (`2 48` = each drawing for 2 frames, 48 frames in all):
     `"film": { "cuts": { "run": { "bg": "src/bg_rough.png", "layers": [ { "name": "stick", "file": "src/stick_{}.png", "sheet": "0/1/2/3/4/5/6/7 2 48" } ] } } }`
   - Whole-body motion with Blender and a Mixamo motion you downloaded: `python -m celkit previz <scene>`.
     For a person who stands, waves or sits while the camera moves around them, celkit's own mannequin (`"character": "builtin:doll"`) is enough, with nothing to download.
   - Look for feet that slide on the ground, an arm and leg on the same side swinging together, and missing pauses before and after the action.
3. **If the camera moves, settle the camera first and paint the background afterwards.**
   A background painted exactly as large as the screen shows its edge in a pan and goes soft in a push-in. `celkit bgguide` tells you how large to paint it (see "Having backgrounds painted to fit the camera" below).

```
my-scene/
  scene.json        lines, layers, camera, animation, views
  art/art.json      how to turn the artwork into cels
  art/src/          source images (green-screen images, or PNGs with transparency; use a transparent PNG for green hair or clothes, which would be keyed out)
  build/            outputs (voice, timesheet, mp4)
```

| Command | What it does |
|---|---|
| `python -m celkit doctor` | check that everything needed to run is there |
| `python -m celkit demo [--scale 0.5]` | run the sample from drawing the artwork to the mp4 |
| `python -m celkit art <scene>` | key out the green background, make cels, split mouth/eye sheets |
| `python -m celkit voice <scene>` | make each line's voice and lay them out (Gemini, VOICEVOX, or audio made with another tool) |
| `python -m celkit lipsync <scene>` | time each phoneme from the voice and choose the mouth drawings |
| `python -m celkit render <scene> [--view making]` | shoot frame by frame and encode an mp4 (`--from s --to s` for a part, written to a separately named mp4) |
| `python -m celkit all <scene>` | art, voice, lipsync and render in turn |
| `python -m celkit stills <scene> --at 2.5 4.0` | contact sheet of chosen frames (for review) |
| `python -m celkit play <scene or folder of scenes>` | open the player in a browser |
| `python -m celkit previz <scene>` | render a previz (3D doll) for each cut's camera in Blender: a Mixamo person and motion (celkit also measures the beat), or celkit's own mannequin (`"character": "builtin:doll"`). Walks, runs and stops can be written one step at a time: stride and landing time (`steps`) |
| `python -m celkit previz <scene> --keys` | render the key frames of the previz as a colour-coded doll on guide sheets; with `--nb3`, Nano Banana 3 draws the key drawings and celkit places them back in the previz frame (paid); `--place` does the same with sheets you had drawn in Google Flow (free) |
| `python -m celkit previz <scene> --inbetween` | render the in-between frames as a colour-coded doll on one guide sheet per pair of approved keys; with `--nb3`, Nano Banana 3 draws them at 4K and celkit places them back in the previz frame (paid); `--place` does the same with sheets you had drawn in Google Flow (free) |
| `python -m celkit previz <scene> --bg` | render the place (boxes in previz.set) from the previz cameras as background layout guides; with `--nb3`, Nano Banana 3 paints them (paid); run `--bg` again to project each painting onto the boxes and render every frame. Also handles a camera that circles a person (see below) |
| `python -m celkit previz <scene> --finish` | put the drawings over the background plates with the scene's light: a colour wash on the character, a rim light just inside the line, and a floor shadow made from the drawn silhouette, written to finish.mp4 (`--dry` for three stills per cut) |
| `python -m celkit previz <scene> --edit` | cut the drawings together from an exposure sheet with screen shake, focus lines, white or black frames and more (for scenes made from a previz) |
| `python -m celkit film <scene> [--dry]` | shoot and join cuts from drawings and backgrounds only (see "Filming exaggerated moments" below). `--only c2 --frames 40-60` lays out those frames on one sheet without making a movie (also with `previz --edit`). `--plain` films a version without the optional finish (light, glow, blur). It also makes a sheet of every join between cuts (`joins.jpg`) and measures the loudness |
| `python -m celkit voicecut <audio file>` | split a recording of several lines into one entry per line, to place each on a chosen frame |
| `python -m celkit cells <sheet> --grid 3x2 --names a b c` | cut a sheet with several drawings into one picture per grid cell, keeping each drawing where it sits in its cell (for animals and props to use directly in `film`) |
| `python -m celkit draw <scene>` | have an image model draw key poses and in-betweens (see below) |
| `python -m celkit bgguide <scene>` | from the camera move, work out the area and pixels to paint for each background layer and write the prompt for the image model; then print how to place the painting (see "Having backgrounds painted to fit the camera" below) |
| `python -m celkit puppet <scene>` | draw cycles such as a walk by moving parts in code |
| `python -m celkit contact <mp4>` | contact sheet of a video's frames (for review; pass a scene folder to use its `build/<scene>.mp4`) |
| `python -m celkit facecrops <scene>` | export the source crops for redrawing faces |
| `python -m celkit cutout <scene>` | cut green-screen artwork out with Nano Banana 3 (see below) |
| `python -m celkit faces <scene>` | redraw only the mouth or eyes with Nano Banana 3 (see below) |
| `python -m celkit split <scene>` | split one background into layers from back to front with Nano Banana 3 (see below) |
| `python -m celkit narrate <folder>` | presenters for an explainer video (see "Presenters for explainer videos" below) |
| `python -m celkit lights <scene>` | make one light layer per lamp from a background and copies of it with one lamp switched off, so a scene can turn each lamp on and off ([reference](docs/reference.ja.md#灯りを-1-つずつ点け消しするartjson-の-lights-と-celkit-lights層の-type-lights), Japanese) |
| `python -m celkit chara new`, `files`, `prompts`, `pack`, `check` | **unfinished:** add the drawn parts of a new character to a scene. There is no tool yet that makes the part masks from your drawings (see "Making a character" below). `check` looks for gaps and cut edges that show when the head tilts and so on ([reference](docs/reference.ja.md#キャラの型とキャラの箱celkitchara-と-celkit-chara), Japanese) |
| `python -m celkit live <folder>` | **experimental:** talk with Gemini Live by voice or text while the character's face and body move on the spot (see "A character that talks live" below; paid; `--fake` shows the motion without connecting. [reference](docs/reference.ja.md#その場で動かすcelkit-live), Japanese) |
| `python -m celkit vowels <folder>` | build the samples `live` uses to choose mouth shapes, from lines spoken in the same voice (same section) |

The quickest start is to copy `make_art.py`, `scene.json` and `art/art.json` from `examples/hello` into your own folder and change them:

```bash
mkdir -p my-scene/art
cp examples/hello/make_art.py   my-scene/make_art.py
cp examples/hello/scene.json    my-scene/scene.json
cp examples/hello/art/art.json  my-scene/art/art.json
python my-scene/make_art.py             # draws the artwork; or put your own pictures in my-scene/art/src
python -m celkit art      my-scene
python -m celkit voice    my-scene
python -m celkit lipsync  my-scene
python -m celkit stills   my-scene --at 0 2 4
```

The settings people look for first (search for these names in the reference; it is in Japanese, but the JSON is the same):

| Setting in `scene.json` | What it does |
|---|---|
| `"tail": 8` | seconds after the last line; with no lines, this is the length of the scene |
| `layers[]`: `id`, `cel`, `depth`, `overscan`, `blur`, `label` | one picture at a distance from the camera, listed from back to front. `overscan` enlarges it so its edges stay off screen |
| `"frameFit": "height"` | for artwork wider than the screen: fit by height, so a long pan has room. Also set `"frame": [width, height]` in `art/art.json` to the size of your artwork (all pictures the same size) |
| `camera[]`: `t`, `x`, `y`, `zoom`, `orbit`, `tilt`, `ease` | camera keys. `x` + is right and **`y` + is down** (in pixels); `ease` is `linear`, `in`, `out`, `inOut` (default) or `step` |
| `anim[]`: `layer`, `prop`, `keys` | move one layer; `prop` is `x`, `y`, `scale`, `opacity`, `rot` or `swing` |
| a layer with `"type": "particles"` | snow, steam, bubbles or dust (examples below the table) |
| a layer with `"type": "glow"` | soft light: `at`, `color`, `rings: [[radius, strength], ...]` |

Particles are layers too. Falling snow, and bubbles that rise from one point (`[a, b]` picks a value between a and b for each particle):

```jsonc
{ "id": "snow", "type": "particles", "depth": 7, "count": 120, "area": [-200, -200, 2320, 1480],   // area = [left, top, width, height] in pixels
  "size": [3, 8], "speed": [60, 110], "wind": 20, "sway": [6, 14], "swayPeriod": [2, 4], "opacity": [0.5, 0.9], "color": "#ffffff" },
{ "id": "bubbles", "type": "particles", "mode": "rise", "depth": 7.9, "count": 40, "from": [1412, 822], "life": [1.6, 2.4],   // life in seconds
  "rise": 160, "spread": 30, "size": [6, 14], "sway": [6, 14], "opacity": [0.3, 0.7], "color": "#ffffff" }
```

How far the camera can move before an edge shows: a layer slides on screen by `x × focusDepth ÷ depth` pixels (`focusDepth` is 8 unless you set it in scene.json), and the spare width on each side is
`(overscan − 1) × 960` pixels (plus half of whatever your artwork has beyond 1920). Check the first and last frame with `stills`.

An English making-of: put English text in the layers' `label`, then add this to `scene.json` and run `python -m celkit render my-scene --view making`:

```jsonc
"views": { "making": {
  "lang": "en", "spreadGap": 0.8,                                  // distance between the spread-out layers (default 3; smaller when there are many)
  "after": [ {
    "title": "Layers", "dur": 9, "play": [0, 6], "pipLabel": "Camera view",
    "camera": [{ "t": 0, "orbit": 40, "tilt": 10, "zoom": 0.5, "x": 80 }, { "t": 6.5, "orbit": 40, "tilt": 10, "zoom": 0.5, "x": 80 }, { "t": 8, "orbit": 0, "tilt": 0, "zoom": 1, "x": 0 }],
    "spread": [[0, 1], [6.5, 1], [8, 0]], "frustum": true, "frustumUntil": 6.5,
    "reveal": [[0.5, "sky"], [2, "hills"], [3.5, "tree"]],          // the ids of your layers, from back to front
    "revealHold": 1.4, "revealDim": 0.35,                           // dim a layer 1.4 s after it is placed, so the new one stands out
    "lines": [[0.5, "Each layer is one flat drawing"], [4, "The camera moves, the layers stay"]]
  } ] } }
```

If a layer is cut off on the right in the making-of, lower `zoom` and raise `x` in the first two camera keys (artwork 1920 px wide: 0.5 and 80; 2880 px wide: about 0.4 and 330),
then look at `python -m celkit stills my-scene --view making --at 9 12`.

`python -m celkit --help` lists all options. **The messages celkit prints, `--help` and the buttons in `play` are in Japanese only.**
In `play`: 「▶ 再生」 = play, the slider 「分解して見る」 = pull the layers apart, 「本編」 = the main cut (the list next to it switches to `making`).
The full reference for `scene.json`, `art.json`, the making-of views (`views.*.after`), walk cycles, swaying, scrolling window scenery and more is in
[docs/reference.ja.md](docs/reference.ja.md) (Japanese).

## Having key drawings and in-betweens drawn (`celkit draw`)

The drawings that define a movement are the **key drawings**; the ones that fill the gap between two keys are the **in-betweens**. They decide whether it moves like cel animation, and they are also where image models fail most often: asked for one drawing at a time, the face and size change, and "draw the middle" does not give the middle. So celkit does it this way:

1. **Stick-figure guides decide the spacing** (how far each drawing has moved), not words alone.
2. **Key drawings come first, and you check them.** Once they are good, they are never redrawn.
3. **All in-betweens between two keys are drawn on one sheet.** celkit pastes the approved keys at both ends.
4. **celkit cuts the sheet, aligns the feet and matches the colors**, and you watch it move.

> **Have the in-betweens drawn with Nano Banana 3 (our recommendation as of December 2026).**
> Of the tools we tried, it put the drawings between the keys most accurately and lost the fewest small details.
> Limbs drawn in code, key drawings bent into in-betweens, or whichever image model happens to be at hand gave unnatural motion or lost small details that were in the keys.
> You do not need an API key: the Google Flow web app works too.
>
> Left to themselves, AI agents tend to draw in code or pick another tool that is already there. Add this to your request:
>
> "Draw the key drawings and in-betweens with Nano Banana 3. If you cannot use it, ask me first instead of using something else."

Practise it with [examples/nakawari](examples/nakawari) (a bow). Finished sample sheets are included, so the first run needs no image model:

```bash
python examples/nakawari/make_sheets.py            # draw the stick-figure guides and put the sample sheets in place
python -m celkit draw examples/nakawari --place    # cut the sheets, align the feet, match the colors
python -m celkit film examples/nakawari            # → examples/nakawari/build/nakawari.mp4 (left: the 2 keys only; right: with in-betweens)
```

Then draw your own. The first line only writes out the pictures and the prompt and costs nothing.

```bash
python -m celkit draw examples/nakawari --dry --nb3 --redo ko_naka_sheet   # what to hand over (also for the Google Flow web app)
python -m celkit draw examples/nakawari --nb3 --redo ko_naka_sheet         # draw it with the Nano Banana 3 API (paid)
python -m celkit film examples/nakawari                                    # does it move like the sample?
```

- Do not expect it to work the first time. The same request gives a different picture every time, so redraw and choose.
- How to tell whether it worked, and fixes for common failures: [examples/nakawari/README.md](examples/nakawari/README.md) (English at the end).
- For your own scene, see 「動きの紙」 in [docs/reference.ja.md](docs/reference.ja.md#動きの紙posesdrawmoves) (Japanese), and "Which image model to draw with" below.

## Having backgrounds painted to fit the camera (`celkit bgguide`)

Pan, follow, push in, pull out: a shot with a moving camera needs a background large enough for everything the camera passes over.
`bgguide` follows the camera in `scene.json` frame by frame and tells you, for each layer, how wide to paint and how many pixels it needs.

```bash
python -m celkit bgguide my-scene   # a map of the area to paint and the prompt for the image model (free)
```

1. Write the camera move and the layers in `scene.json` (only their depth; the pictures can come later) and run it. The map shows the first view in red and the last view in blue.
2. Describe the place in English under `"bgs"` in `art.json`, run it again, and hand the prompt (and pictures) to Nano Banana 3 in Google Flow. Set the aspect ratio it prints.
3. Put the painting in `art/src/bg/` and run it once more. It prints the numbers to write in the layer.

- **Move the camera over one large painting.** If the close, middle and wide views are painted separately, an image model never makes them match, and the town or room changes halfway.
- For a scene that already has pictures, it tells you whether an edge would show when the camera moves.
- Which background suits which camera move is in the table in [docs/making.ja.md](docs/making.ja.md#カメラの動きに合わせた背景), and the settings are in [docs/reference.ja.md](docs/reference.ja.md#カメラの動きに合わせて背景を描くcelkit-bgguide) (both Japanese).

## Filming exaggerated moments (`celkit film`)

Hold before the hit, a one-frame smear, sinking on impact, focus lines, a black frame, a negative flash: short scenes that live on swapping drawings can be shot from drawings and backgrounds alone.

```bash
python examples/oogesa/make_art.py      # draw the example artwork in code
python -m celkit film examples/oogesa   # → examples/oogesa/build/oogesa.mp4 (5 s of film, about 20 s to write)
```

- Everything in the example is written under `"film"` in [examples/oogesa/art/art.json](examples/oogesa/art/art.json). Change a number and run it again.
- It prints a ⚠ where there are too few drawings for the length, where the camera circles while the same drawing stays on screen, and where a setting name is misspelled.
- celkit counts large jumps in brightness and warns when there are more than 3 in one second, because strong flashing can harm some viewers.
- If you have several lines in one recording, `celkit voicecut` splits them, and `"align": "voice"` puts the start of the voice exactly on a chosen frame.
- Details (Japanese): 「描いた絵と背景だけで撮る」 in [docs/reference.ja.md](docs/reference.ja.md).
- How to make each 1980s–90s anime effect readable (frame counts, settings, image-model prompts in English), a checklist for every stage, and common mistakes with their fixes: [docs/making.ja.md](docs/making.ja.md) (the text is in Japanese).

## A camera that circles a person (`rooms` in `celkit previz --bg`)

When the camera travels half a circle, one painting of the room is not enough: surfaces the painter could not see show up doubled. celkit splits the room into several paintings, works out where each one has to be painted from, and projects them onto the shape of the room.

```bash
python -m celkit previz examples/mawari --bg   # 1. decide which views are needed and render the layout guides (needs Blender, about 1 min)
python examples/mawari/make_art.py             # 2. draw those views and the little bear in code (about 1 min)
python -m celkit previz examples/mawari --bg   # 3. project the paintings onto the room and render every frame
python -m celkit film examples/mawari          # 4. add the bear and the sound → examples/mawari/build/mawari.mp4
```

- In your own film, step 2 is done by an image model or by hand. `--bg --nb3 --dry` writes the pictures and the English prompt to hand over.
- The person in the middle can be drawn by an image model too, over a doll seen from the same camera (nothing to download from Mixamo).
  `python -m celkit previz examples/mawari --keys` writes the guide sheet; the steps are in [docs/making.ja.md](docs/making.ja.md) (Japanese, 「回り込む人の絵を描かせる」).
- If something cannot be painted in any of the pictures (it would look doubled), celkit names the object and says how to split it.
- Settings (Japanese): 「部屋を回り込むカメラの背景」 in [docs/reference.ja.md](docs/reference.ja.md). The idea behind it: 「回り込み」 in [docs/making.ja.md](docs/making.ja.md).

## Presenters for explainer videos (`celkit narrate`)

Once a character has a scene, you can place it in a lower corner of an explainer video and have it talk, alone or as a pair.

The example [examples/narration](examples/narration) (a teacher and Akari explain in-betweens, in Japanese) includes its voices, so it renders to mp4 with no API key and no cost.

```bash
python -m pip install -e ".[lipsync]"            # Japanese lip-sync (Python 3.10 / 3.11; see "Lines and lip-sync" above)
python -m celkit narrate examples/narration/duo   # two presenters → examples/narration/duo/build/duo.mp4 (takes a few minutes)
python -m celkit narrate examples/narration/solo  # the teacher alone
```

For your own explainer:

- The script is `narration.json` in one folder: who talks, the lines, and what is shown behind them.
- Behind them you can put your own video, a single picture, or explainer screens built in HTML. If the video has sound, it is mixed with the voices.
- Mouths follow the voice. With two presenters, the one who is not talking looks toward the other and nods now and then. Subtitles carry the speaker's name.
- Once set up, a character can be reused for any explainer by changing the lines and what is shown behind.

```bash
python -m celkit narrate my-explainer             # voices → lip-sync → render each presenter → composite → my-explainer/build/my-explainer.mp4
python -m celkit narrate my-explainer --compose   # after changing only subtitles or what is behind (keeps voices and renders)
```

- A presenter is a character in a celkit scene with mouth and eye drawings, like `examples/narration/teacher`, `akari` and `haruto` (see "解説動画のナレーション役" in [docs/reference.ja.md](docs/reference.ja.md), Japanese only).
- Voices come from Gemini text-to-speech (paid), VOICEVOX, or audio made with another tool (see "Tools for voices and sound" above). Phoneme-timed mouths are for Japanese; for other languages set `"lipsync": {"mode": "level"}`.
- Subtitles use a Japanese font (BIZ UDPGothic, Yu Gothic, Hiragino Sans or Noto Sans CJK JP, whichever is installed).

## A character that talks live (`celkit live`)

**Experimental.** Talk with a character in the browser. Speak into the microphone or type; Gemini Live thinks of the answer and speaks it, and celkit moves the mouth, expression and body with the voice.
The example [examples/live](examples/live) is Akari, a high-school student who speaks Japanese.

```bash
python -m pip install -e ".[live]"            # the page and the Gemini Live client
python -m celkit live examples/live --fake    # moves the sample character Akari without connecting (no key, no cost)
python -m celkit live examples/live           # talk through Gemini Live (GEMINI_API_KEY; costs money)
```

- With `--fake`, press 「つなぐ」 (connect) and send any text: she speaks with recorded voices, changes expression, tilts her head and giggles.
- Who the character is goes into `persona` in `live.json`, in plain words. `voice` changes the voice and `name` the name.
- With the lip-sync extra (`.[lipsync]`) installed, her mouth closes on Japanese "n", "m" and "p".
- What your own character needs and how to write the settings: "その場で動かす" in [docs/reference.ja.md](docs/reference.ja.md#その場で動かすcelkit-live) (Japanese).

## Making a character (`celkit chara`)

**Unfinished.** If you have the drawn parts, celkit puts them in a scene and the character talks and changes expression.
**There is no tool yet that makes the part masks (black-and-white pictures that say what to cut out) from your drawings.** For now you have to make the masks yourself.

- To try things right away, use the sample characters (`examples/narration/teacher`, `akari` and `haruto`) as they are.
- A front view with short hair starts working from 11 pictures. Seven more let it talk and blink.
- The list of pictures, their order and sizes: "キャラの型とキャラの箱" in [docs/reference.ja.md](docs/reference.ja.md#キャラの型とキャラの箱celkitchara-と-celkit-chara) (Japanese).

## Tools

| Tool | Used for | Required? |
|---|---|---|
| Python 3.10–3.13, Playwright (Chromium) | shooting and encoding | yes |
| ffmpeg | encoding the mp4 | no: the one bundled in imageio-ffmpeg is used if none is installed |
| pyopenjtalk, pydomino (`pip install -e ".[lipsync]"`) | phoneme timing for Japanese lines | no, if there are no lines or you use the loudness mode |
| Gemini API key (`GEMINI_API_KEY`) | generating voices, a character that talks live (`celkit live`) | no: for voices, VOICEVOX or audio made with another tool (`lines[].file`) work too |
| ElevenLabs, Seed Audio 1.5, Irodori-TTS, … | making sound effects and voices (celkit does not call them; you put the audio in place) | no (see "Tools for voices and sound" above) |
| Codex CLI (image generation) | `celkit draw` for key drawings (in-betweens use Nano Banana 3) | no, if you prepare the artwork yourself |
| Nano Banana 3 (the Google Flow web app, or a Gemini API key) | key drawings, in-betweens and backgrounds (`celkit draw`, `celkit bgguide`); `celkit cutout`, `celkit faces`, `celkit split` (these three need the API key) | the sample and the examples run without it. Do not replace it with another tool for in-betweens (drawing them yourself is fine) |
| aiohttp, google-genai (`pip install -e ".[live]"`) | a character that talks live (`celkit live`) | no, if you do not use `live` |
| Blender 4.2 or later | 3D previz (`celkit previz`) and backgrounds for a circling camera | no, if you do not use `previz` |

### Which image model to draw with (Nano Banana 3 strongly recommended)

As of December 2026, we strongly recommend Google's Nano Banana 3 (NB3) for key drawings, in-betweens, parts and backgrounds under a moving camera:
a run of key drawings stays consistent, in-betweens land between the keys, and the drawings split into parts cleanly.
The examples `hello`, `oogesa` and `mawari` draw their pictures in code only so that they run without an image model; they do not show how to draw a real piece.

Decide once, when a piece of work starts:

1. **Google Flow (NB3 in the web app), if you can use it.** No API key is needed, and depending on the plan it costs no credits. Give it the images and prompt written by `--dry --nb3`.
   First check whether you can download drawings at 4K or only up to 2K (it depends on the plan). If only 2K, choose: stay at 2K in Flow, or use the API below for 4K.
2. **Otherwise NB3 through an API.** celkit's `--nb3` uses the Gemini API (`GEMINI_API_KEY`). It costs money.
3. **With a model other than NB3, key drawings and in-betweens may not stay consistent.** gpt-image is not used for in-betweens.

Details: "絵を描かせる道具" in [docs/reference.ja.md](docs/reference.ja.md).

### The tool `celkit draw` calls

`celkit draw` calls a script as `<out.png> "<prompt>" [reference.png ...]` to draw one image.
The bundled `celkit/tools/gen-codex.sh` uses the image generation of OpenAI's Codex CLI (on Windows it runs under Git for Windows' bash).
To use another tool, write a script with the same arguments and point the `CELKIT_GEN` environment variable at it.

- With `--nb3`, key drawings, in-betweens and walk sheets are all drawn through the Nano Banana 3 API instead of this script (paid).
- Drawings you made yourself or in Google Flow go into `art/src/draw/raw/` under fixed names and are placed with `--place` (`--place` and `--dry --nb3` tell you the names).

### Cutting out, redrawing mouths and splitting layers with Nano Banana 3 (`celkit cutout`, `celkit faces`, `celkit split`)

These use Google's image model Nano Banana 3 with the same key as the voices (`GEMINI_API_KEY`). They cost money (about $0.06 and 20–40 s per image).

- **Cutout**: put `"key": "nb3"` on a `cels` entry or a `poses` entry in `art.json` and run `python -m celkit cutout <scene>`.
  The green background is removed by the model and the result is kept in `art/cutout/`. Edges such as hair tips come out smooth, with no green fringe.
  `celkit art` takes only the alpha and the edge colors from it and keeps the original colors inside, so face variants still line up.
  Artwork that has not been cut out yet is keyed as usual.
- **Mouths and eyes**: add `"redraw": {"A": "how to redraw it", "E": {"prompt": "...", "like": "A"}}` to a `faces` entry and run `python -m celkit faces <scene>`.
  Only the `box` area is redrawn through a mask, so the rest of the face stays as it is. `like` attaches an earlier variant as a reference so the shapes match.
- **Layers**: list the source picture and the content of each layer, from back to front, under `splits` in `art.json` and run `python -m celkit split <scene>`.
  The farthest layer comes back opaque and the others on a transparent background, with the parts hidden behind nearer things painted in.
  The PNGs go to `src/split/<name>/`, with a check sheet (`_check.png`: each layer, the restack and its difference from the source). Use them as multiplane layers.
- **In-between sheets**: `python -m celkit draw <scene> --nb3` draws the sheet between two key drawings (`ends`) at 4K (in-betweens are never drawn with gpt-image).
  `--clean --nb3` traces an existing sheet at 4K, and `--dry --nb3` writes out the images and the prompt (also usable in the Google Flow web app).
- None of them redraws what already exists (`--redo name` to redo, `--dry` to list only). Details: the Nano Banana 3 section of [docs/reference.ja.md](docs/reference.ja.md).

## How it works

```
script (lines in scene.json)
  └─ voice    make and lay out each line's voice                  → build/voice.wav, lines.json
  └─ lipsync  text → phonemes (pyopenjtalk) → phoneme timings (pydomino)
              → mouth shapes → 24 fps timesheet                    → build/timesheet.json
artwork (art/src)
  └─ draw     have an image model draw key poses and in-betweens (optional) → art/src/draw/
  └─ art      key out the background and make cels                 → art/cels/
shooting
  └─ render   capture the celkit/player page (Three.js) frame by frame and mux with the voice using ffmpeg → build/<scene>.mp4
```

## Where it started

celkit started after seeing a [post](https://x.com/nakazakifam/status/2125117939913232571) by 中崎工房 ([@nakazakifam](https://x.com/nakazakifam)) about anime made without video-generation AI.

## License

- celkit's code is under the MIT License ([LICENSE](LICENSE)).
  The exception is the four scripts that run inside Blender (`previz_blender.py`, `previz_bg_blender.py`, `previz_room_blender.py` and `previz_cam.py` in `celkit/tools/`). They use Blender's Python API, so they are under GPL-3.0-or-later ([LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt)). celkit does not import them; it starts Blender as a separate program and hands them over, so everything else stays MIT.
- The example images and voices (the teacher, Akari, Haruto, the bow drawings and the script voices in `examples/narration`, `examples/nakawari` which uses the bow drawings, the sample backgrounds in `examples/hello`, and the drawings in `examples/oogesa` and `examples/mawari`) are under the same MIT License. Anyone may use them freely. The artwork in `hello`, `oogesa` and `mawari` is drawn in code; the rest was made with AI; [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) lists the tools.
- The short films in `docs/media` (pictures, video and sound of "Toosenbo" and of the films made by Claude, Codex and Antigravity above) are here to show what can be made. They are not covered by the MIT License. The moving pictures of the teacher, Akari and Haruto are under the MIT License, like the characters themselves.
- The licenses and terms of the third-party tools, packages and services celkit uses or calls (Three.js, FFmpeg, Blender, the Gemini API, ElevenLabs, Seed Audio, Irodori-TTS, VOICEVOX, Mixamo, …) are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Follow each of them when you use or redistribute it.
