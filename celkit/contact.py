"""書き出した mp4 から等間隔にコマを抜いて、1 枚の一覧画像にする（見直し用）。ffmpeg は使わない（OpenCV で読む）。"""
from __future__ import annotations

from pathlib import Path


def run(video: str, count: int = 12, cols: int = 4, width: int = 480, out: str | None = None) -> Path:
    import cv2
    from PIL import Image, ImageDraw

    v = Path(video)
    outp = Path(out) if out else v.with_name(v.stem + "_contact.jpg")
    cap = cv2.VideoCapture(str(v))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    if n <= 0:
        raise SystemExit(f"{v} のコマを読めませんでした")
    shots = []
    for k in range(count):
        f = min(n - 1, int((k + 0.5) * n / count))   # 区間のまん中のコマ
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, img = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        im = im.resize((width, round(im.height * width / im.width)))
        t = f / fps
        label = f"{int(t // 60):02d}:{t % 60:05.2f}"
        d = ImageDraw.Draw(im)
        d.rectangle((4, 4, 12 + 7 * len(label), 22), fill=(0, 0, 0))
        d.text((8, 7), label, fill=(255, 255, 255))
        shots.append(im)
    cap.release()
    if not shots:
        raise SystemExit(f"{v} のコマを読めませんでした")
    w, h = shots[0].size
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), "black")
    for i, im in enumerate(shots):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    sheet.save(outp, quality=90)
    print(f"  → {outp}")
    return outp
