"""Google の画像 AI「Nano Banana 3」（gemini-nano-banana-3）に絵を描き直させる。お金がかかる（1 枚およそ 0.06 ドル）。

celkit が使う所は 4 つ（celkit/redraw.py と celkit/draw.py）:
- python -m celkit cutout <場面>  … 緑の背景の絵を、透明な背景に切り抜かせる（art.json の cels・poses の "key": "nb3"）
- python -m celkit faces  <場面>  … 顔の口や目の所だけを、型（白い所だけ描き直す）で描き直させる（art.json の faces の "redraw"）
- python -m celkit split  <場面>  … 背景の絵を、奥から手前の層に分けさせる（art.json の "splits"）
- python -m celkit draw <場面> --nb3 … 中割りの紙（動きの紙）を 4K で描かせる・なぞらせる（celkit/draw.py。中割りは gpt-image では描かない）

鍵は環境変数 GEMINI_API_KEY から読む（声の生成と同じ鍵。ファイルにも記録にも書かない）。
送り方は Gemini の Interactions API（2026-12 に試した形）。モデルの名前は環境変数 CELKIT_NB3_MODEL で変えられる。
"""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import time
import urllib.error
import urllib.request

from PIL import Image

API = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
MODEL = os.environ.get("CELKIT_NB3_MODEL", "gemini-nano-banana-3")
# 費用の目安（ドル / 100 万トークン、2026-12 の値）。返事の usage から 1 回ずつの目安を出すのに使う
PRICE = {"image_out": 30.0, "thought": 7.5, "input": 1.5}
ASPECTS = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9", "4:1", "1:4"]  # 4:1 は横長の背景で試した


def nearest_aspect(w: int, h: int) -> str:
    """絵の縦横比にいちばん近い、頼める縦横比。"""
    r = w / h
    return min(ASPECTS, key=lambda a: abs(r - int(a.split(":")[0]) / int(a.split(":")[1])))


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _item(data: bytes, kind: str | None = None) -> dict:
    it = {"type": "image", "mime_type": "image/png", "data": base64.b64encode(data).decode()}
    if kind:  # 型で描き直すときの印（base_image = 描き直す絵、mask = 型）
        it["annotations"] = [{"type": "image_metadata", "reference_type": kind}]
    return it


def _images(obj, out: list) -> None:
    """返事の中の画像を、出てきた順に集める。"""
    if isinstance(obj, dict):
        mime = str(obj.get("mime_type") or obj.get("mimeType") or "")
        if isinstance(obj.get("data"), str) and (obj.get("type") == "image" or mime.startswith("image")):
            out.append(base64.b64decode(obj["data"]))
            return
        for v in obj.values():
            _images(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _images(v, out)


def cost(usage: dict) -> float:
    """返事の usage から、かかったお金の目安（ドル）。"""
    img = sum(m.get("tokens", 0) for m in usage.get("output_tokens_by_modality", []) if m.get("modality") == "image")
    return (img * PRICE["image_out"] + usage.get("total_thought_tokens", 0) * PRICE["thought"]
            + usage.get("total_input_tokens", 0) * PRICE["input"]) / 1e6


def stop(why: str, more: str = "") -> None:
    """Nano Banana 3 が使えなかった回の終わり方: わけを出して、失敗（終わりのコード 1）で終わる。
    0 で終わると、続けて動かす台本（celkit … && 次）や自動の点検が、絵ができたと思って先へ進む。
    描けた物の片付け（置く・映す・お金の合計）をすませてから呼ぶ。more: ほかにも直す物があれば、その知らせ"""
    raise SystemExit(f"Nano Banana 3 が使えない: {why}\n  ほかの道具には替えずに、ここで止めました。" + (f"\n{more}" if more else ""))


def generate(prompt: str, images: list[bytes] = (), *, base: bytes | None = None, mask: bytes | None = None,
             size: str = "2K", aspect: str | None = None, background: str | None = None,
             thinking: str = "medium", timeout: int = 900) -> tuple[list[Image.Image], dict]:
    """文と絵を送って、返ってきた絵（PIL）と usage を返す。
    base と mask を渡すと、型で描き直す（mask の白い所だけ描き直し、黒い所は残す。base と mask は同じ大きさの PNG）。
    images は見本の絵（base と mask の後ろに付く。文の中では「image 3」から数える）。
    background="transparent" で、透明な所を持つ PNG が返る。"""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY が設定されていません（Nano Banana 3 には Gemini API の鍵が要ります）")
    items = []
    if base is not None:
        if mask is None:
            raise ValueError("base を渡すときは mask も要ります")
        items += [_item(base, "base_image"), _item(mask, "mask")]
    items += [_item(b) for b in images]
    items.append({"type": "text", "text": prompt})
    fmt = {"type": "image", "mime_type": "image/png", "image_size": size}
    if aspect:
        fmt["aspect_ratio"] = aspect
    if background:
        fmt["background"] = background
    body = {"model": MODEL, "input": items, "generation_config": {"thinking_level": thinking}, "response_format": fmt}
    if base is not None:
        body["response_modalities"] = ["text", "image"]
    req = urllib.request.Request(API, data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": key, "Api-Revision": API_REVISION})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Nano Banana 3 が断りました: {e.code} {e.read().decode(errors='replace')[:800]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Nano Banana 3 につながりません: {e.reason}")
    except (OSError, http.client.HTTPException, ValueError) as e:      # 返事を待つうちに切れた・時間切れ・読めない返事
        raise SystemExit(f"Nano Banana 3 の返事を受け取れませんでした: {type(e).__name__} {e}")
    usage = dict(res.get("usage") or {})
    usage["seconds"] = round(time.time() - t0, 1)
    usage["dollars"] = round(cost(usage), 3)
    raw: list[bytes] = []
    _images(res.get("steps", res), raw)
    if not raw:
        text = json.dumps(res.get("steps", res), ensure_ascii=False)[:600]
        raise SystemExit(f"Nano Banana 3 から絵が返りませんでした: {text}")
    return [Image.open(io.BytesIO(b)) for b in raw], usage
