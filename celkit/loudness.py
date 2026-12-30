"""書き出す音の、全体の大きさ（LUFS）を測る・そろえる。film と previz --edit が、音を混ぜたあとに使う（お金はかからない）

LUFS は、人の耳の感じ方に合わせた、動画 1 本ぶんの音の大きさ（ITU-R BS.1770 の測り方）。0 に近いほど大きい。動画サイトでは -14 くらいが目安。
そろえるのは、film か previz.edit に "loudness": -14 と書いたときだけ。全体を同じだけ上げ下げし、いちばん大きい音が割れるときは、そこだけを短くおさえる
"""
from __future__ import annotations

import numpy as np

SR = 48000
TOP = -1.0        # dBTP。いちばん大きい所の上限（mp4 の音の圧縮で、少し上へはみ出すので、0 までは使わない）
MOST = 8.0        # dB。いちばん大きい音を、おさえてよい量。これより多いと、たたく音などの勢いがなくなる
QUIET = -20.0     # LUFS。これより小さければ、小さいと知らせる


def lufs(y: np.ndarray) -> float | None:
    """(サンプル数, 声の数) の 48 kHz の音の、全体の大きさ（LUFS）。0.4 秒より短い音と、無音は None"""
    from scipy.signal import lfilter
    if len(y) < SR * 0.4:
        return None
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], y, axis=0)      # 頭の丸みのぶん、高い音を上げる
    y = lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], y, axis=0)                                                   # 低すぎる音は、聞こえにくい
    s = np.concatenate([[0.0], np.cumsum((y ** 2).sum(1))])
    at = np.arange(0, len(y) - int(SR * 0.4) + 1, int(SR * 0.1))
    p = (s[at + int(SR * 0.4)] - s[at]) / (SR * 0.4)                       # 0.4 秒ずつの強さ（0.1 秒おき）
    db = lambda v: -0.691 + 10 * np.log10(np.maximum(v, 1e-12))
    p = p[db(p) > -70]                                                     # 無音の所と、全体よりずっと小さい所は、数えない
    if not len(p):
        return None
    return float(db(p[db(p) > db(p.mean()) - 10].mean()))


def _tops(y: np.ndarray) -> np.ndarray:
    """サンプルごとの、いちばん大きい所（サンプルの間の山も、4 倍に細かくして見る）"""
    from scipy.signal import resample_poly
    return np.abs(resample_poly(y, 4, 1, axis=0)).max(1).reshape(-1, 4).max(1) if len(y) else np.zeros(1)


def peak(y: np.ndarray) -> float:
    """いちばん大きい所（dBTP）"""
    return float(20 * np.log10(max(_tops(y).max(), 1e-9)))


def _limit(y: np.ndarray, top: float) -> np.ndarray:
    """top（dBTP）を越える所だけを、前後 20 ms かけて、なめらかに下げる"""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    need = np.minimum(1.0, 10 ** ((top - 0.05) / 20) / np.maximum(_tops(y), 1e-9))
    if need.min() >= 1:
        return y
    w = int(SR * 0.02)
    return y * uniform_filter1d(minimum_filter1d(need, 2 * w + 1), w + 1)[:, None]


def even(y: np.ndarray, want: float) -> tuple[np.ndarray, float]:
    """全体の大きさを want（LUFS）にそろえた音と、あとどれだけ足りないか（dB。いちばん大きい音を MOST よりおさえないと届かないとき）"""
    now = lufs(y)
    if now is None:
        return y, 0.0
    most, up = TOP + MOST - peak(y), want - now
    for _ in range(8):                                                     # おさえたぶん小さくなるので、何度か足す
        up = min(up, most)
        out = _limit(y * 10 ** (up / 20), TOP)
        short = want - lufs(out)
        if abs(short) < 0.05 or up >= most and short > 0:
            break
        up += short
    return out, max(0.0, short) if up >= most else 0.0


def finish(y: np.ndarray, want: float | None, whole: bool = True) -> np.ndarray:
    """書き出す直前の音 y を、want にそろえ（書いていなければ、割れないようにだけして）、大きさを知らせる。
    whole: 作品の全部か。一部だけの書き出しは、全部をつないだときの大きさと合わなくなるので、そろえず、測りもしない"""
    short, was = 0.0, lufs(y) if whole else None
    if want is not None and not whole:
        print("  ・一部だけの書き出しなので、音の大きさ（loudness）はそろえません（作品の全部を書き出すときに、そろえます）")
    if was is not None and want is not None:
        y, short = even(y, float(want))
    else:
        top = np.abs(y).max(initial=0)
        if top > 0.98:
            print(f"  音: いちばん大きい所が {20 * np.log10(top):+.1f} dB → 全体を {20 * np.log10(0.98 / top):.1f} dB 下げた")
            y = y * 0.98 / top
    if was is None:
        return y
    now, top = lufs(y), peak(y)
    print(f"  音の大きさ: 全体で {now:.1f} LUFS、いちばん大きい所 {top:.1f} dBTP" + (f"（そろえる前は {was:.1f} LUFS）" if want is not None else ""))
    if short >= 0.5:                                      # これより小さい差は、聞いて分からない
        at = int(np.argmax(_tops(y))) / SR
        print(f"  ⚠ 音を {want:g} LUFS まで上げると、いちばん大きい音を {MOST:.0f} dB よりおさえることになるので、{short:.1f} dB 手前で止めました。"
              f"もっと上げるなら、{at:.2f} 秒のあたりの音を小さくしてください")
    elif want is None and now < QUIET:
        print('    ・全体に小さめです。動画サイトでは -14 くらいが目安です。"loudness": -14 と書けば、書き出すときにそろえます（film か、previz の edit のすぐ下）')
    return y
