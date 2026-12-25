# Notes for coding agents

Read [CLAUDE.md](CLAUDE.md) before you start. It is written for every coding agent, not only Claude Code: how to install celkit and
run the sample, which drawing tool to recommend, when to stop and ask the user, and the order of work for a moving character.

If you are going to make a scene of your own, decide these three things first (details in CLAUDE.md,
「Before making a scene of your own」):

1. Always keep moving people, animals and vehicles in separate layers from the still background.
2. Unless the picture is abstract, recommend starting from a previz (a short video of the motion alone; stick figures are enough).
   This is a recommendation, not a gate.
3. If the camera moves, settle the camera first, then paint the background to fit it:
   `python -m celkit bgguide <scene>` (free) gives the area, the pixels and the prompt for each layer.

**In-betweens are drawn with Nano Banana 3** (the recommendation as of December 2026). Do not draw them in code, do not warp or
interpolate the key drawings, and do not use another image tool because it happens to be available. No API key is needed in the
Google Flow web app (`python -m celkit draw <scene> --dry --nb3` writes what to hand over). If Nano Banana 3 cannot be used,
stop and ask the user. The samples that draw pictures in code do so only to run without an image model.
