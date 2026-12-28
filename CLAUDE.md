# Notes for Claude Code (and other coding agents)

celkit films layered cel-style artwork with a Three.js camera and renders it to mp4.
When someone asks to "try" or "run" this repository, the goal is to render the sample scene `examples/hello`
to mp4 and show them where the files are. The sample is drawn in code: it needs no image AI, no voice AI and no API key.
Messages printed by celkit are in Japanese; reply to the user in their language.

**The four mistakes agents make most often with celkit** (all of them mean redrawing later):

- Drawing in-betweens some other way because it is at hand. **In-betweens are drawn with Nano Banana 3** (the recommendation as
  of December 2026). Do not draw them in code (Pillow, SVG, 3D shapes), do not warp, morph or interpolate the keys, and do not
  use whatever image tool happens to be in your environment. "There is no API key" is not a reason to switch: the Google Flow
  web app needs none. If neither route is open, stop and ask the user. See "Drawing tool".
- Painting a background exactly as large as the screen and moving the camera afterwards. **Settle the camera first, then paint
  the background to fit it** with `PY -m celkit bgguide <scene>`. See decision 3 below.
- Stretching too few drawings over a long cut. Seven drawings held 6-8 frames each look like a slide show, not like movement.
  **Count the drawings from the length: about 12 a second while something moves ("on twos"), 8 at the least ("on threes").**
  Short of drawings? Draw more in-betweens, shorten the cut, hold one pose on purpose (12 frames or more), or loop a few
  drawings: `"wind1/wind2/wind3 2 60"` in a `film` sheet plays three drawings two frames each for 60 frames (hair or cloth in the wind).
  When the camera circles a person, one drawing must not stay on screen while the camera turns more than about 5 degrees
  (a half circle takes about 36 drawings). `film` prints a ⚠ for both: fix it, or tell the user why you left it.
- Standing a person on a background that moves at another speed, so the feet slide. **What stands on the same ground gets the same
  `depth`** (ground 12: the person 12, or 11.94 to stay in front). A picture with a vanishing point (a road or a platform going
  away) cannot be panned sideways under a walking person: paint a long side view for that cut.
  `bgguide` prints how many pixels the feet slide (足もと), as an estimate even before anything is painted.

Read what celkit prints before you go on. Lines with ⚠ name a problem you can still fix cheaply, such as a setting name celkit does
not know (it is ignored, so the movement you wrote never happens).

The samples `hello`, `oogesa` and `mawari` draw their pictures in code only so that they run without an image model.
They are not a model for how to draw a real piece.

## Before making a scene of your own: three decisions (not needed just to run the sample)

Read these before writing a scene or drawing anything. Details: docs/reference.ja.md「はじめに決める 3 つのこと」.

1. **Always keep what moves and what stays still in separate layers.** A person, an animal or a vehicle that moves is its own
   picture and its own layer; the still background (ground, fence, buildings) is another. `rig` and `anim` move the whole picture
   of a layer, so a fence drawn in the same picture as a cat bends when the cat's tail swings.
2. **Unless the picture is abstract (only shapes or patterns), recommend starting from a previz**: a short video of the motion
   alone, made with stick figures or a 3D doll before any finished drawing. Do this for cuts where a person, an animal or a
   vehicle moves, or the camera moves a lot. Sliding feet and pauses that are too short
   do not show in still pictures; found after the finished drawings, they mean redrawing everything. Stick figures need nothing
   extra: 6–12 drawings played with `celkit film`. This is a recommendation, not a gate: if the user prefers to go without a previz, go on.
   (Stick figures drawn in code are guides. The finished drawings are not made in code.)
3. **If the camera moves, settle the camera first and paint the background afterwards.** A background as large as the screen shows
   its edge in a pan and goes soft in a push-in.
   - Write `camera` and the layers' `depth` in `scene.json` (rough pictures are fine), then `PY -m celkit bgguide <scene>` (free):
     for each layer it follows the camera frame by frame and gives the area to paint, the aspect ratio, the pixels needed, a map of
     the first and last view, and the prompt for Nano Banana 3. Say what the place looks like in art.json `"bgs"`.
     For a far layer, also say how high its subject sits (e.g. mountain tops at 45% from the top), or nearer layers may hide it.
   - Put the painting at `art/src/bg/<layer>.png` and run it again: it prints the `overscan` and `move` to write in the layer, and
     warns when an edge would show. For layers that already have a picture it only checks the edges.
   - Paint **one** large picture and move the camera over it. Wide, middle and close views painted separately never match.
   - Which background suits which camera move (pan, follow, push-in, pull-out, circling):
     docs/making.ja.md「カメラの動きに合わせた背景」. A camera that circles needs `previz --bg` with `rooms`.

## Steps

1. **Python.** Use Python 3.11 (3.10–3.13 work; the Japanese lip-sync extra installs only on 3.10 and 3.11).
   - If `python --version` works and shows 3.10–3.13: `python -m venv .venv`
   - Otherwise (no Python, the Windows Store alias opens instead, or 3.14+), install uv and let it fetch Python. Tell the user first.
     - Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
     - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
     - A freshly installed tool is often not on PATH in the same session. Call uv by its full path
       (`~/.local/bin/uv`, on Windows `%USERPROFILE%\.local\bin\uv.exe`).
     - `uv venv --seed --python 3.11 .venv` (`--seed` puts pip in the environment; uv uses a Python 3.11 already on the PC
       if it finds one, otherwise it downloads one)
2. **Use the environment's Python directly in every command**; activating it does not carry over between commands.
   - Windows: `.venv/Scripts/python`  ·  macOS / Linux: `.venv/bin/python`  (called `PY` below)
3. **Install.**
   - `PY -m pip install -e .` (a `BuildBackendWarning` about editable installs may appear; it is harmless)
   - `PY -m playwright install chromium` (the rendering browser, about 150 MB, once; it prints nothing if it is already there)
   - Linux only: Chromium may need system libraries: `PY -m playwright install-deps chromium` (uses sudo; ask the user).
4. **Check.** `PY -m celkit doctor` lists what is missing (lines marked 要る = needed) and how to fix it.
   ffmpeg does not need to be installed: if there is none on PATH, the one bundled in `imageio-ffmpeg` is used.
5. **Run the sample.** `PY -m celkit demo`
   - Every frame is captured in a headless browser, so this takes a few minutes (on a fast PC about 2–3 minutes in total;
     slower machines can take much longer). Run it in the background or with a long timeout, and do not mistake a
     tool timeout for a failure.
   - For a quicker first look: `PY -m celkit demo --scale 0.5`
   - Outputs: `examples/hello/build/hello.mp4` (8 s, about 20 MB) and `examples/hello/build/hello_making.mp4`
     (22 s with the making-of, about 58 MB). The sample has no spoken lines, so the audio is silent; tell the user.
6. **Optional.** `PY -m celkit play examples/hello` opens the scene in a browser at http://127.0.0.1:8765/ to scrub
   through time. It keeps running until stopped: start it in the background, tell the user the URL, and when done stop
   that background task (an agent cannot press Ctrl+C) and check that the port no longer answers.

## Drawing tool: Nano Banana 3 (strongly recommended; for in-betweens, do not substitute)

As of December 2026, celkit treats Nano Banana 3 (NB3) as the best fit among the image models: a run of key drawings stays
consistent, in-betweens land between the keys, and the drawings split into parts cleanly. What was tried instead and failed:
limbs drawn or moved in code looked unnatural in full-body motion; bent or blended keys gave odd noses and outlines when a head
turned; computed in-betweens (FILM, RIFE) broke on large motion; gpt-image dropped details that were in the keys.

Do not choose a tool by what your environment already offers. Say which tool you will use and why **before** drawing, and let the
user decide if it is not NB3.
Settle the drawing tool once, when a piece of work starts, and write what you checked and what was chosen in the scene's
notes (story.md or similar).

1. **Recommend NB3** to the user, for keys, in-betweens, parts and backgrounds under a moving camera.
2. **Use Google Flow (the web app) if the user can.** It needs no API key, and depending on the plan it costs no credits. The free `--dry --nb3` kits
   are made for it: give Flow the kit's images and prompt, save the result where the kit says, then run `--place`.
   - First check whether Flow lets the user download at 4K or only up to 2K: look for 4K among the download choices of a
     drawn image, or ask the user. It depends on the plan. Flow's 4K is the 2K drawing enlarged, not redrawn.
   - If only 2K, let the user choose: Flow up to 2K (each drawing on a multi-drawing in-between sheet comes out smaller),
     or NB3 through an API at 4K (may cost money).
   - When a drawing is too small for the screen (enlarged 1.35 times or more), the placing commands print a ⚠ line with its size and factor.
     They do not stop. A draft may stay as it is; before finishing, redraw at 4K. Pass the line on to the user, do not hide it.
3. **Otherwise use NB3 through an API that suits the user's environment.** celkit's `--nb3` commands call the Gemini API
   (`GEMINI_API_KEY`). It may cost money: ask before using it.
4. **If the user chooses a model other than NB3,** warn them first that the key drawings and in-betweens may not stay
   consistent ("原画や中割りが安定しない恐れがある"), then go on with their choice. gpt-image is not for in-betweens (below).
   If that tool cannot draw 21:9, list the ratios it can draw in `previz.draw.aspects` (for example `["1:1", "4:3", "3:2", "16:9"]`)
   before making the guide sheets. Never pad a drawn sheet to fit the ratio: the figures leave their cells.
5. **If NB3 stops working midway** (no balance, an error), stop and ask. Do not switch to another tool on your own.

## Making a character move (drawn motion) — follow this flow and stop where it says

Improvising another path tends to give awkward motion. Stopping to show the previz and the key drawings means less has to be redone.

1. **Read the established method first**: in [docs/reference.ja.md](docs/reference.ja.md), 「動きの紙」「中割り（nakawari）」
   「歩きの絵（draw.cycles）」 (head replacement `"head": true`, the stick-figure guide) and 「プリビズから描かせる歩き（walk3d）」.
   Use what is there before inventing a new path; if something new is needed, say so to the user first.
2. **Previz** (a 3D doll or stick figures, e.g. `celkit/walk3d.py` for walks): render a previz video in the scene's camera and
   check the motion in numbers (joint angles, foot contacts, turn per drawing). Whether to make a previz at all is the user's choice
   (recommended, see the top of this file); **once you make one, show it to the user and stop** until they approve.
   For a person moving the whole body, stick figures or a Mixamo person are both fine:
   - Stick figures: 6–12 drawings of joints and lines played with `PY -m celkit film <scene>`. No Blender, no download
     (docs/reference.ja.md「はじめに決める 3 つのこと」). Enough for a run, a jump, a throw or a turn.
   - A Mixamo person and motion with `PY -m celkit previz <scene>` (Blender; art.json `"previz"`, docs/reference.ja.md
     「Mixamo のプリビズ」). Handy for a dance, fine full-body motion, or a camera moving around the person. It renders each cut's
     camera, measures the beat, and writes the doll drawings used later as guides. The user downloads the Mixamo FBX files;
     never commit or share them.
   - celkit's own mannequin, `"character": "builtin:doll"` (Blender, nothing to download; docs/reference.ja.md
     「Mixamo なしのマネキン」): standing, looking around, waving, sitting, bowing. Use it when the camera circles a person who mostly
     stays in place. For dancing use Mixamo or stick figures.
   - Walking, running, stopping, jumping or turning on the spot, for the mannequin or a Mixamo person without a motion file:
     art.json `previz.steps`, one entry per step (stride in metres, seconds until the foot lands; docs/reference.ja.md
     「1 歩ずつ決める足運び」). Planted feet do not slide. It prints the landing frames: put key drawings there, and in `previz --edit`
     use `{"at": "steps", "file": "builtin:step"}` for a footstep on every landing. Shorten the last two strides for a stop with weight.
3. **原画 (key drawings)** from the approved previz. When there are several, draw them first in one pass with Nano Banana 3,
   **show them and stop**; once the user approves, clean them up at 4K (or at the size chosen under "Drawing tool").
   For a 3D-doll previz (Mixamo or `builtin:doll`), write the key times in art.json `previz.keys` and the character in `previz.draw`, then
   `PY -m celkit previz <scene> --keys` (free: colour-coded doll guide sheets, one per cut), `--keys --nb3 --dry` (free kit),
   then either have it drawn in Google Flow, save it under the printed name in `src/draw/raw/` and run `--keys --place`, or
   `--keys --nb3` (paid draft). Both place each key back in the previz frame and write `<cut>_check.png` and `genga.mp4`.
   Set `previz.draw.pronoun` (`her`, `his`, `their`, `its`) to match the character.
   If the character holds a stick-like thing, put it on the doll with `previz.props` and name it in English with `say`
   (`{"bone": "RightHand", "length": 0.4, "say": "a wooden drumstick"}`): the name goes into every key and in-between prompt.
   After changing a key time, run `--keys` again and redraw that sheet; `--inbetween` stops until the guide sheets match `previz.keys`.
   After approval, `--keys --nb3 --clean` traces the draft sheets at 4K and re-places from the clean version (it compares draft and clean per key).
   Several key drawings are always drafted once with Nano Banana 3 first, and cleaned up at 4K only after approval.
4. **中割り (in-betweens)**: one image per pair of neighbouring 原画 — only the drawings between key A and key B, in one
   image (so they stay consistent), output at 4K (or the size chosen under "Drawing tool"),
   spacing taken from the previz/stick-figure guide, keys A and B given as
   the two ends (`"ends": [A, B]` on a `draw.moves` sheet: celkit pastes the approved key drawings into the end cells
   of the guide and places only the drawings between; see docs/reference.ja.md「原画のあとの中割り」).
   The pasting needs the marks file next to the guide (`<guide>.json`: head and foot positions per cell; `celkit/walk3d.py` writes it).
   With a guide you drew yourself and no marks file, paste the two keys into the end cells yourself first; celkit says so when it did not paste.
   For a 3D-doll previz, set `previz.inbetween.step` (2 = on twos, 3 = on threes) and run `PY -m celkit previz <scene> --inbetween`
   (free guide sheets), `--inbetween --nb3 --dry` (free kit), then Flow and `--inbetween --place`, or `--inbetween --nb3` (paid, 4K, one sheet per pair of keys).
   When the sheets are placed, celkit prints a ready-made layer for `film` (also in `src/previz/film_layer.json`): paste it as it is.
   For a background that follows the previz cameras, describe the place as boxes in `previz.set` and run
   `PY -m celkit previz <scene> --bg` (free layout guides), `--bg --nb3` (paid, one 4K painting per cut), then `--bg` again
   (projects each painting onto the boxes and renders every frame; `bg/bg_douga.mp4` puts the drawings on top). The painting
   stays one drawn image; the boxes only carry it with the camera. Anything the painting adds outside the boxes lands on the far sky
   and doubles when the camera orbits: look at the first and last frames of every moving cut.
   `PY -m celkit previz <scene> --finish` puts the drawings over those plates with the scene's light (free, code only): a colour
   wash on the character (`previz.finish.tint`), a thin rim light just inside the line on the sun side, and a floor shadow made
   from the drawn silhouette (each drawn point borrows the depth of the nearest doll bone and drops to the floor away from the sun).
   `--finish --dry` writes three stills per cut first; look at the feet before writing `finish/finish.mp4`.
   Once `previz.finish` is written, `previz --edit` puts the same colour, rim light and shadow into every cut it joins
   (`edit.cuts.<cut>.finish`: `false` to leave a cut out, `{"tint": {...}}` to change one cut). The shadow falls only on items of
   type `floor`; under a floor made as a `box`, add a `floor` item 0.001 below its top (hidden by the box, it only catches the shadow).
   **The approved 原画 are used as they are: never redraw them inside an in-between sheet.** Check every
   drawing by eye, one by one. When showing in-betweens, show them at full size (a shrunken overview of many drawings looks
   low-resolution).
   Do not put many drawings on one sheet or let a sheet cross a key: the approved keys get redrawn, and each drawing comes out
   at a lower resolution.
   **Draw in-betweens with Nano Banana 3, not gpt-image.**
   - Do not use gpt-image for in-between sheets. That means neither the Codex CLI sheets of `celkit draw` nor the fal
     `gpt-image-2/edit` clean-up (`--clean`). gpt-image dropped details that were in the keys, such as a carriage door and the thin
     rim light on smoke. `--clean` also pulled the in-betweens toward the keys.
   - Nano Banana 3 kept the spacing when it traced a grey rough made from the keys, warped to the positions of a 3D doll
     (docs/reference.ja.md「胸から上の絵の顔の向き」). With marks alone it did not.
   - Key drawings, character sheets and backgrounds may use gpt-image if the user chooses it; NB3 is the recommendation there too.
   - Use `PY -m celkit draw <scene> --nb3` for in-between sheets. It is paid (`GEMINI_API_KEY`). It draws the sheet in one call
     at 4K and cuts it as usual. Without `--nb3`, an in-between sheet (with `ends`) is not drawn at all.
   - `--clean --nb3` traces an existing sheet at 4K with Nano Banana 3. `--clean` without `--nb3` skips in-between sheets.
   - `--nb3` applies to every kind of drawing: keys, walk sheets and single in-betweens too. To draw only some of them with NB3, use `--only`.
   - `--dry --nb3` costs nothing. It writes the images and the prompt for each drawing to `art/src/draw/nb3/<person>_<name>/`
     (`<person>_<move>_sheet/` for a sheet) and prints where to save the result under `art/src/draw/raw/`.
     Use them in the Google Flow web app, save the result there, then run `--place`. `--place` never draws anything: it only places
     the pictures that are already in `raw/`, and lists the file names it is still missing. The user's own drawings go the same way.
     See docs/reference.ja.md「中割りの紙は Nano Banana 3 で」.
   - Ask the user before using the paid API, and offer Google Flow in the same question. If NB3 cannot be used (no balance, an error), stop and
     ask. Do not fall back to gpt-image or any other tool on your own (see "Drawing tool").
5. Then place, render and check the motion in the video.

## Exaggerated moments from drawings only (`film`)

- `PY -m celkit film <scene>` reads `"film"` in `<scene>/art/art.json` and writes `<scene>/build/<scene name>.mp4`. It needs only
  drawings and backgrounds: no Blender, no Mixamo, no API. It is free. To try it: `PY examples/oogesa/make_art.py`, then
  `PY -m celkit film examples/oogesa` (about 20 seconds). `--dry` writes only stills, `--only <cut>` and `--scale 0.5` are for tuning.
  Missing pictures and sounds are all listed before rendering starts, also with `--dry`. Built-in sound names: docs/reference.ja.md「描いた絵と背景だけで撮る」.
- For a scene made from a Mixamo previz, use `previz --edit` instead; it has the same effects (black frames, `lines`, `nudge`, `invert`,
  `book` with `arms`).
- **Person at a table**: draw the whole person including the legs, then layer body → table (`"book"`) → arms (`"arms"`). The table-only and
  arms-only pictures are used as masks; the pixels shown are always the original drawing's. If celkit stops because the aspect ratio
  differs, crop the picture to the same area as the original. Do not stretch it.
- **Before showing a cut**, look at these frames at full size: the frame before and after every change of drawing, the contact frame (does the
  tip touch the object?), and the lower edge of the table (do feet stick out?). Focus lines must start from what is being shown,
  such as the point between the eyebrows of the person glaring.
- **An action must be readable by someone seeing it once**: hold before the hit, sink on contact, and move slowly for the first two frames
  after it. If the object jumps, viewers take it for a different object or a mistake.
- Heed the brightness-jump warning (more than 3 in one second).
- **Voices on frames**: `PY -m celkit voicecut <file>` lists the lines in a recording. Paste them into `sfx`, set `at`, and keep `"align": "voice"`.
  You cannot hear the result: check the printed times, and ask the user to listen.
  `--split` needs Demucs, which celkit does not install. Tell the user before installing it that the authors call the licence of its
  models unclear (THIRD_PARTY_NOTICES.md).
- Details: docs/reference.ja.md「描いた絵と背景だけで撮る」.

## Making a film: read the guide at each stage

[docs/making.ja.md](docs/making.ja.md) (Japanese) holds what was learned from finished films. Read the matching part before you start a stage, and go
through its checklist before you show the result.

- 「表現の早見表」「それぞれの作り方」: frame counts and ready-to-use `film` settings for 1980s-90s effects (impact hold, snap zoom, focus lines,
  poke and flick, fight cloud, blackout and negative, style switch, painted still). 「画像 AI への頼み方」: English prompts that worked.
- 「段ごとの点検表」: what to check in previz, key drawings, parts, in-betweens, backgrounds, compositing, editing and sound.
- 「よくある失敗」「不具合が出たときの手順」: when the user reports a flaw, find its source first, then fix the source.
  - List every cut visible at the second the user named, and every cut built the same way. Fix them together.
  - After fixing, compare all frames with the previous version and report what changed. Do only what was asked; mention other finds in one line.
  - If the same spot needs a second fix, question the method and tell the user.
- Before showing a film, watch it as a first-time viewer: write one line per cut saying who does what and where the object went.
  A cut you cannot describe is not readable yet.

## A camera that circles a person (`previz.bg.rooms`)

- One painting per cut only works while the camera stays near the place it was painted from. For a camera that circles a person, write
  `previz.bg.rooms` (format: top of `celkit/previz_room.py`; example: `examples/mawari`). It needs Blender but no Mixamo motion.
- The person in the middle has to be drawn from the same camera. Do not ask an image model for "the same character from the right": add
  `"character": "builtin:doll"` to `previz`, run `--keys`, put `src/previz/keys/film_layer.json` into the film cut to check the doll inside the
  room, then draw the keys and in-betweens from the guide sheets (docs/making.ja.md 「回り込む人の絵を描かせる」).
- Order: `PY -m celkit previz <scene> --bg` (free) → watch `src/previz/bg/<cut>.mp4`, made from the layout guides, and settle the camera with the
  user → split the objects named under 「どの絵にも描けない所」 into `parts` until only thin slivers remain → paint (`--nb3`, one paid picture
  each: tell the user how many first; or pictures placed in `src/bg/`) → `--bg` again → `film`.
- Paint the room picture first and give it as the sample for the others. A returned picture whose aspect ratio or wall corners differ from the
  guide is redrawn, never stretched.
- After it renders, look at full-size frames near the start, the middle and the end, and check every object that sticks out of a wall for doubles.

## Presenters for explainer videos (`narrate`)

- `PY -m celkit narrate <folder>` reads `<folder>/narration.json` and writes `<folder>/build/<folder name>.mp4`.
  It needs a character scene for each presenter (`cast.<who>.from`).
- To try it, run the example: `PY -m celkit narrate examples/narration/duo` (and `solo`). It needs the lip-sync extra
  (`PY -m pip install -e ".[lipsync]"`, Python 3.10 / 3.11). Its voices are included (`"voices"` in narration.json), so it
  needs no API key and costs nothing. Each run takes a few minutes; run it in the background.
- If the user wants their own presenter and has no character scene, say so instead of building one.
- Voices are made only when a line has no saved voice with the same text, voice and style. Gemini voices cost money: ask
  before the first run, and to re-run without spending, keep `build/<who>/build/voice` (narrate keeps it) and do not pass `--force`.
- `--compose` redoes only the last step (subtitles and what is shown behind). Use it after changing `content` or subtitles.
- Check the result by looking at frames (`PY -m celkit contact <mp4>`): the presenters' corners, the subtitles, and, with
  `content.video`, that the video's sound is mixed in and the presenters keep moving until the video ends.
- Details: docs/reference.ja.md「解説動画のナレーション役」.

## A character that talks live (`live`)

- To try it for free: `PY -m pip install -e ".[live]"`, then `PY -m celkit live examples/live --fake` (run it in the background; the page is
  http://127.0.0.1:8766/). Press 「つなぐ」 and send any text. `--fake` needs no key and costs nothing. Stop the server when done.
- Without `--fake` it connects to Gemini Live and costs money: ask the user first. They set `GEMINI_API_KEY` themselves.
- It needs a scene whose character has mouth drawings. At start-up it prints which parts move and which do not, and why.
- Details: docs/reference.ja.md「その場で動かす」.

## Making a new character (`chara`) — unfinished

- Tell the user up front: there is no tool yet that makes the part masks from the drawings. They have to make the masks themselves.
  If they only want to try celkit, suggest the sample characters `examples/narration/teacher` and `akari`.
- Order: `chara new` → fill `words` in chara.json → `chara prompts` (free, writes the prompts) → draw → `chara files` (what is missing, in the
  order to make it) → `chara pack` → `art`. Start with the front view only: remove `poses.turnL2` from chara.json.
- `chara pack` rewrites the scene's scene.json and art.json, so `//` comments in them are lost.
- Details: docs/reference.ja.md「キャラの型とキャラの箱」.

## Checking a character's parts

- Run `PY -m celkit chara check <box>` before recording a new character with Gemini Live, and again after changing a character's
  part drawings or the `hang` values in chara.json. It is free: no recording, no API.
  - It places the parts at the largest movements the scenes really make: the largest head tilt in the mood dictionary, the hair lag
    measured in a real motion, nods, a head shake and the start of a turn (the front parts rotated for about a second).
  - It renders them with the same player as the scene and lists three kinds of spot: gaps (a white line, a skin band or the
    background showing between parts), part edges with no drawn line (a protrusion or a cut edge), and see-through shadows whose
    colour changes.
  - Exit code 1 means it found something. Use `--out` for a box you must not write to.
- Look at `checks/chara_check/summary.png` and the pose sheets, and judge each spot by eye before fixing anything. The thresholds
  were tuned on the teacher, so a spot is a candidate, not a verdict.
- The last section of summary.png is not counted in the exit code. For each hair part, it enlarges the pose where an area hidden
  at rest shows widest. Look there for a flat painted band, a cut edge or a shape that does not continue. The tool cannot tell
  these from properly drawn hair, because both sit in the same place.
- The check only reads the box. Fix drawings as "Do not" says: Nano Banana 3 first, and ask before changing a drawing with code.
  - `--set` tries another chara.json value, and `--use` tries another drawing, inside the check scene only.
  - Details: docs/reference.ja.md「部品の点検」.

## Do not

- Do not run `celkit draw` (image generation through the Codex CLI), `celkit cutout` / `celkit faces` / `celkit split` (Nano Banana 3
  through `GEMINI_API_KEY`), generate voices with Gemini (`voice`, `narrate`) or run `celkit live` without `--fake` unless the user asks: they need accounts and may cost money.
- Do not edit files under `celkit/` to work around a broken environment. Fix the environment, or report the
  `doctor` output to the user.
- **Do not hide with code that two drawings disagree.**
  Paintings made for neighbouring cameras often disagree: the size and view of an object, the far town, the horizon.
  Hiding a mismatch with code (an optical-flow morph between paintings, scaling one object toward the other, filling holes with
  another painting) makes a new flaw somewhere else each time.
  - Code may still place, move, stack and light the drawings (camera work, layers, effects the user asked for).
  - Code must not warp, morph, scale, blend or patch a drawing so that a mismatch does not show.
  - Fix the drawings so they agree. Before drawing, overlay the neighbouring drawings (the painting of the next camera,
    the last frame of the previous cut, the first frame of the next cut) and check that each object is in the same place.
    An object whose view changes needs drawn in-betweens (Nano Banana 3).
  - Before making anything, understand and say what is correct, then check that the frames match before and after.
    Checking that neighbouring frames agree is the minimum, above all at an early stage.
- **Do not change a drawing with code on your own.**
  Hair painted or extended with code does not look drawn: no strand lines, a step at the root, jagged outlines, dark streaks.
  - Fix a drawing only when asked. Draw the fix with Nano Banana 3 first (Google Flow if available; see "Drawing tool"),
    including the parts that will be hidden.
  - Only if Nano Banana 3 cannot do it, say what code would change and get permission before using it. Painting, extending
    or adding hair or lines counts as changing the drawing; cutting along an agreed range, placing and stacking do not.
  - After drawing, look at the part alone, enlarged, then show it to the user and get confirmation before putting it
    in a scene or calling it fixed.

## Good to know

- Internet is needed: the player loads Three.js from cdn.jsdelivr.net when rendering and when viewing.
- Japanese lip-sync (only for scenes with spoken lines): `PY -m pip install -e ".[lipsync]"` (Python 3.10 / 3.11).
  The first `lipsync` downloads a dictionary (about 23 MB) from GitHub. On Windows the environment must be on an
  ASCII-only path. The loudness-driven mode `"lipsync": {"mode": "level"}` needs none of this and works for any language.
- Tested on Windows 11 only. macOS and Linux are untested.
- Scene format reference: [docs/reference.ja.md](docs/reference.ja.md) (Japanese). Usage: [README.md](README.md) / [README.en.md](README.en.md).
