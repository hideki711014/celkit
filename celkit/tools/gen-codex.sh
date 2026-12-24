#!/usr/bin/env bash
# Generate images with OpenAI Codex CLI's built-in image_gen tool (gpt-image-2),
# billed to the ChatGPT subscription (no API key).
#
#   gen.sh <output.png> "<english prompt>" [ref1.png ref2.png ...]
#
# Codex always writes to $CODEX_HOME/generated_images/<session>/*.png .
# This script copies it out itself: asking Codex to copy is unreliable on
# Windows (cmd.exe truncates its multi-line copy command and reports success).
set -euo pipefail

OUT="${1:?usage: gen.sh <output.png> \"<prompt>\" [refs...]}"; shift
PROMPT="${1:?prompt required}"; shift
REFS=()
for f in "$@"; do REFS+=(-i "$f"); done

# --- locate codex ---------------------------------------------------------
CODEX="$(command -v codex || true)"
if [ -z "$CODEX" ]; then
  CODEX="$(ls -td "${LOCALAPPDATA:-$HOME/AppData/Local}/OpenAI/Codex/bin"/*/codex.exe 2>/dev/null | head -1 || true)"
fi
[ -n "$CODEX" ] || { echo "codex CLI not found. Install: npm i -g @openai/codex" >&2; exit 1; }

GEN_DIR="${CODEX_HOME:-$HOME/.codex}/generated_images"
mkdir -p "$GEN_DIR" "$(dirname "$OUT")"
MARK="$(mktemp)"; LAST="$(mktemp)"
trap 'rm -f "$MARK" "$LAST"' EXIT

# The prompt is piped through stdin and terminated with `-`: `-i/--image` is
# variadic and would otherwise swallow a positional prompt as an image path.
printf '%s' "Use the built-in image generation tool (image_gen) to create the image described below.
Generate exactly one image. Do NOT copy, move or rename any file afterwards.
Reply with the absolute path of the generated PNG and nothing else.

$PROMPT" | "$CODEX" exec -C "$(pwd)" -s workspace-write --skip-git-repo-check \
  -c model_reasoning_effort='"low"' -o "$LAST" "${REFS[@]}" - >&2

# --- resolve the produced file -------------------------------------------
# Preferred: the path Codex reported. Safe under parallel runs, unlike a
# newest-file scan of the shared generated_images directory.
SRC=""
CAND="$(tr -d '\r' < "$LAST" 2>/dev/null | grep -oE '[^ "]+[.]png' | tail -1 || true)"
if [ -n "$CAND" ]; then
  case "$CAND" in
    [A-Za-z]:*) CAND="$(cygpath -u "$CAND" 2>/dev/null || echo "$CAND")" ;;
  esac
  [ -f "$CAND" ] && SRC="$CAND"
fi

if [ -z "$SRC" ]; then
  # Fallback only - ambiguous if several generations run at once.
  SRC="$(find "$GEN_DIR" -name '*.png' -newer "$MARK" -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -1 | cut -d' ' -f2-)"
fi
[ -n "$SRC" ] && [ -f "$SRC" ] || { echo "no image was generated" >&2; exit 1; }

cp "$SRC" "$OUT"
echo "$OUT"
