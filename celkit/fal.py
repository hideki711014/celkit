"""fal の呼び出し（キューの REST。外の道具は使わない）。鍵は環境変数 FAL_KEY だけから読み、ファイルやログには書かない。
お金がかかるので、呼ぶ側は、頼まれたとき（--clean など）だけ呼ぶ。"""
from __future__ import annotations

import base64
import io
import json
import os
import time
import urllib.request
from pathlib import Path

from PIL import Image

from .util import half, swap_in

QUEUE = "https://queue.fal.run/"


def _key() -> str:
    k = os.environ.get("FAL_KEY", "")
    if not k:
        raise SystemExit("FAL_KEY がありません（fal の鍵を環境変数に入れてください）")
    return k


def data_uri(path: Path, max_side: int | None = None) -> str:
    """画像を data URI に（max_side を超える長い辺は縮める。見本の絵を軽くする）"""
    im = Image.open(path)
    if max_side and max(im.size) > max_side:
        s = max_side / max(im.size)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _req(url: str, body: dict | None = None, timeout: int = 120) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                               headers={"Authorization": "Key " + _key(), "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode())


def run(endpoint: str, args: dict, wait: int = 900, log=print) -> dict:
    """キューに入れて、終わるまで待って、結果（JSON）を返す"""
    q = _req(QUEUE + endpoint, args)
    t0 = time.time()
    last = ""
    while time.time() - t0 < wait:
        s = _req(q["status_url"])
        st = s.get("status", "")
        if st != last:
            log(f"    fal {endpoint}: {st}（{time.time() - t0:.0f} 秒）")
            last = st
        if st == "COMPLETED":
            return _req(q["response_url"])
        if st not in ("IN_QUEUE", "IN_PROGRESS"):
            raise RuntimeError(f"fal の答え: {s}")
        time.sleep(5)
    raise TimeoutError(f"fal {endpoint}: {wait} 秒たっても終わらない（request_id {q.get('request_id')}）")


def download(url: str, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as f:
        half(out).write_bytes(f.read())
    swap_in(half(out), out)
