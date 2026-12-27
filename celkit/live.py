"""その場で動かす（python -m celkit live <フォルダ> [--fake --port 8766 --no-open]）。

Gemini Live と声で話しながら、人物の顔と体をその場で動かす。命令には、すぐ「ok」と返す。命令の形は 2 つ（live.json の tools）:
  "plan"（既定）… 返事の頭で 1 回、set_plan で「文ごとの気持ちとしぐさ」の予定を出させる。ページが、話した文の区切り
                  （文字起こしの「。！？」と、声の始まり）に合わせて、文ごとに気持ちを替える。
  "simple"     … 「気持ちを替える（set_mood）」と「しぐさをする（do_action）」を、その時々に呼ばせる
                  （試すと、返事の頭でしか呼ばず、返事の途中で気持ちが替わらなかった）。顔と体の替え方は、気持ちの辞書
（celkit/moods.json）のまま（player/live.js が celkit/mood.py と同じ決まりで、少し先までのコマを先書きする）。

部品は python -m pip install -e ".[live]"（aiohttp と google-genai）。声つきの作例は examples/live（--fake なら、鍵もお金も要らない）。

フォルダには live.json を置く（scene.json は置かない。絵と人の決めは、ほかの場面から借りる）。かならず要るのは scene だけ:
  {"scene": "../<場面>",             // 絵（art/cels）と人の決め（scene.json の cast・layers）を借りる場面
   "who": "akari", "name": "あかり",   // 話す人（cast の名前）と、記録に出す名前
   "model": "gemini-4-live", "voice": "Leda", "language": "ja-JP",
   "mood": "ふつう",                   // はじめの気持ち
   "rest": {"mood": "ふつう", "after": 0.8},  // 話し終わって after 秒たったら戻す気持ち（書かなければ、はじめの気持ちに 0.8 秒で）
   "memory": true,                     // 覚えること（既定 true）。名前や好きなものを教わると、Gemini が remember で短い文に残し、
                                       //   フォルダの memory.json に書く。次につないだとき、人物の決めのうしろに足して渡す（忘れさせるときは memory.json を消す）
   "lipsync": {"mode": "vowel"},       // 口の決め方。借りた場面の lipsync に上書きする。"vowel" は、声の響きから母音を見分けて口の形を選ぶ
                                       //   （開け閉めは声の大きさ。見本はフォルダの vowels.json。python -m celkit vowels <フォルダ> で作る）。
                                       //   書かなければ "level"（声の大きさで、閉じ・半開き・開き）。描いていない口（い・う など）は、描いた口に寄せる
                                       //   "alignPython": pyopenjtalk と pydomino を入れた python。閉じ口（ん・ま・ぱ・っ）と口の形を、文字からの時刻取りで
                                       //   決める（届いた所まで。"level" でも "vowel" でも使う。くわしくは celkit/livealign.py。書かなければ CELKIT_ALIGN_PYTHON か、
                                       //   この python。"align": false で使わない＝声の大きさか響きだけで決める）
   "persona": "…",                     // 人物の決め（Gemini への指示）。命令の使い方の決まりは、うしろに足す
   "moods": [...], "acts": [...],      // Gemini に選ばせる気持ちと動き（書かなければ辞書の全部）
   "tools": "plan",                    // 命令の形（plan / simple。上の説明）
   "planLead": 0.25,                   // plan で、文の声の始まりの何秒前に気持ちを替えるか
   "voiceDelay": 1.0,                  // 返事の頭の声を何秒遅らせて鳴らすか（plan の既定 1.0、simple の既定 0）。文字起こしは
                                       //   声より 0.1〜1.3 秒遅れて届くので、遅らせないと、文の区切りが分かった時にはもう話していた
   "behavior": "BLOCKING",             // 命令の呼び方。BLOCKING（既定）は、命令の返事を待ってから話を続ける（すぐ返すので待ちは一瞬）。
                                       //   NON_BLOCKING は、返事の入れ方 SILENT だと命令のあと話し出さず、WHEN_IDLE だと同じ返事を 2 回話した
   "scheduling": "WHEN_IDLE",          // 命令の返事の入れ方（NON_BLOCKING のときだけ）
   "thinking": null,                   // 考える深さ（MINIMAL / LOW / MEDIUM / HIGH。書かなければ既定）
   "wordTimestamps": false,            // 声の文字起こしに、語ごとの時刻を頼む（返ってくるかは試し）
   "relisten": {"model": "large-v3"},  // 返事が終わったら、声を手元の whisper（faster-whisper）で聞き直し、文字起こしで抜けた仮名を足す
                                       //   （gemini-4-live は「誇りに」を「誇に」と書いた）。足したら閉じ口を取り直し、rec/ にも直した文を残す
                                       //   （Gemini の文は <名前>.gemini.txt）。書かなければ聞き直さない。くわしくは celkit/relisten.py
   "camera": [{"t": 0, "zoom": 1.03}], // カメラ（借りた場面のカメラは、台詞の時刻を使うので使わない）
   "fake": {"scene": "../<場面>",      // --fake で流す声を借りる場面（台詞に "file" があるか、celkit voice を済ませた場面。書かなければ scene）と、
            "steps": [["tool", "set_mood", {"mood": "考える"}], ["line", 1], ["pause", 2.5]]}}   // 命令の並び（書かなければ、ある台詞で作る）
                                       //   steps: ["tool", 命令, 中身]・["line", 台詞の番号（0 から）]・["pause", 秒]

ページ（/player/index.html?scene=../scene/&mode=live）とは WebSocket（/ws）でつなぐ。
  ページ → サーバー: マイクの声（16 bit・16 kHz の生の声）、{"type": "text"}（文字で話しかける）、{"type": "mic_end"}
  サーバー → ページ: Gemini の声（16 bit・24 kHz の生の声）、{"type": "tool"}・{"type": "transcript"}・{"type": "interrupted"}・
                     {"type": "turn_complete"} など。声と命令は、Gemini から届いた順のまま送る
                     （ページは、命令を「その時に鳴らす順番を待っている声のおしまい」に合わせる）。
--fake では Gemini につながず、借りた場面の台詞の声と、決めた命令の並びを、Gemini と同じ形で流す（仕組みの見直し用。お金はかからない）。
Gemini につなぐときのキーは GEMINI_API_KEY。つなぐとお金がかかる（前払いのキーなら、使った分が引かれる）。
"""
from __future__ import annotations

import asyncio
import json
import types as _t
import webbrowser
from pathlib import Path

from .util import Before, half, need_sound, read_json, read_sound, write_json

PLAYER = Path(__file__).resolve().parent / "player"

TOOL_RULES = {
    # 命令 2 つ（気持ち・しぐさ）を、その時々に呼ばせる。試すと、返事の頭でしか呼ばなかった
    "simple": """

# 顔と体の命令（とても大事）
- あなたの顔と体は、命令で動きます。命令は声に出さずに呼んでください。命令の名前や中身（set_mood、do_action、気持ちの名前など）を、決して声に出して読まないでください。
- 気持ちが変わるときは、その気持ちで話す文を話し始める直前に set_mood を呼んでください。1 回の返事で 1〜3 回ほど。同じ気持ちのままなら呼ばなくてよいです。
- うなずく・首をかしげる・笑う・びくっとするなどのしぐさを入れたい所で、do_action を呼んでください。
- 命令を呼んだことや、命令の結果について話す必要はありません。""",
    # 返事の頭で 1 回、文ごとの気持ちの予定を出させる（ページが、話した文の区切りに合わせて替える）
    "plan": """

# 顔と体の命令（とても大事）
- あなたの顔と体は、命令 set_plan で動きます。返事を話し始める前に、毎回かならず set_plan を 1 回だけ呼んでください。
- set_plan には、これから話す返事を文（「。」「！」「？」で区切る）に分けて、文ごとの気持ちを、話す順に並べます。文の数とそろえてください。
- 気持ちは文ごとに選びます。1 つの返事の中で気持ちが移るのは自然なことです（例: ほめられて照れる文 → うれしくなる文、驚く文 → 困る文）。同じ気持ちが続くなら、同じ気持ちを並べます。
- しぐさ（うなずく・首をかしげる・笑う・びくっとするなど）を入れたい文には、action も書きます。なければ書きません。
- 命令は声に出さずに呼んでください。命令の名前や中身（set_plan、気持ちの名前など）を、決して声に出して読まないでください。命令を呼んだことや、命令の結果について話す必要もありません。""",
}


# 覚えることの決まり（教えた名前を覚えず、名前の所を 〇〇（声では「なになに」）にしていたので）
MEMORY_RULES = """

# 覚えておくこと
- 相手の名前・呼び方・好きなもの・苦手なもの・大事な予定など、次に話すときにも覚えておきたいことを教えてもらったら、その返事の頭で remember を呼んで、短い文で残してください（例: 相手の名前は（教えてもらった名前）。（呼び方）と呼ぶ）。
- remember を呼ぶ返事でも、顔と体の命令は、いつもどおり呼んでください。
- 「覚えていること」に書いてあることは、もう知っています。同じことを残し直す必要はありません。変わったこと（呼び方を変えてほしい、など）は、新しい内容で残してください。
- 相手の名前をまだ知らないときは、名前で呼ばないでください。〇〇 のような空欄の名前は、決して使わないでください。
- remember を呼んだことは話さなくてよいです。命令の名前や中身は、声に出さないでください。"""
MEMORY_MAX = 50   # 残しておく数（古いものから消す）


def memory_file(d: Path, cfg: dict) -> Path | None:
    return d / cfg.get("memoryFile", "memory.json") if cfg.get("memory", True) else None


def memory_load(f: Path | None) -> list[dict]:
    if not f or not f.is_file():
        return []
    return read_json(f).get("notes", [])


def memory_add(f: Path, text: str) -> bool:
    """覚えたことを 1 つ足す（同じ文はもう一度足さない）。足したら True。"""
    import time
    text = " ".join(str(text).split())
    notes = memory_load(f)
    if not text or any(n.get("text") == text for n in notes):
        return False
    notes = (notes + [{"at": time.strftime("%Y-%m-%d %H:%M"), "text": text}])[-MEMORY_MAX:]
    try:
        write_json(f, {"note": "celkit live の、覚えていること（Gemini が remember で残した文）。手で直しても消してもよい", "notes": notes})
    except SystemExit as e:                            # 書けなくても、お話ごと止めない
        raise OSError(str(e))
    return True


def memory_prompt(f: Path | None) -> str:
    notes = memory_load(f)
    if f is None:
        return ""
    head = MEMORY_RULES
    if notes:
        head += "\n\n# 覚えていること（前に話したときに残したこと。古い順）\n" + "\n".join(f"- {n['text']}" for n in notes)
    return head


def load(folder: str) -> tuple[Path, Path, dict]:
    d = Path(folder).resolve()
    f = d / "live.json"
    if not f.is_file():
        raise SystemExit(f"{d} に live.json がありません。いちばん小さい形は {{\"scene\": \"../<人のいる場面>\"}} です"
                         "（書き方は docs/reference.ja.md「その場で動かす」。作例は examples/live）")
    cfg = read_json(f)
    base = (d / cfg.get("scene", ".")).resolve()
    if not (base / "scene.json").is_file():
        raise SystemExit(f"live.json の scene（{base}）に scene.json がありません")
    return d, base, cfg


def scene_for_live(base: Path, cfg: dict) -> dict:
    """借りた場面の scene.json から、台詞・テロップ・台詞の時刻を使う所を外したもの。"""
    sc = read_json(base / "scene.json")
    sc["lines"], sc["telops"] = [], []
    for k in ("views", "times", "tail"):
        sc.pop(k, None)
    sc["camera"] = cfg.get("camera", [{"t": 0, "zoom": 1.0}])
    sc["subtitles"] = cfg.get("subtitles", True)
    for C in sc.get("cast", {}).values():
        for k in ("mood", "acts", "eyes"):
            C.pop(k, None)
    return sc


# 描いていない口を、どの口に寄せるか（左から、描いてあるものを使う）
MOUTH_FALLBACK = {"I": "E", "U": "OE", "O": "AU", "E": "AI", "A": "E", "N": "X"}


def drawn(base: Path, sc: dict, who: str, kind: str = "mouth") -> set[str] | None:
    """借りた場面で、その人の口（kind）に描いてある絵の文字。分からなければ None。"""
    f = base / "art" / "cels" / "index.json"
    if not f.is_file():
        return None
    parts = read_json(f).get("parts", {})
    for L in sc.get("layers", []):
        for P in L.get("parts", []) or []:
            t = P.get("track")
            if f"{who}.{kind}" in ([t] if isinstance(t, str) else t or []) and P.get("part") in parts:
                return set(parts[P["part"]].get("files", {}))
    return None


def lipsync_config(d: Path, base: Path, sc: dict, cfg: dict, who: str) -> dict:
    mine = cfg.get("lipsync") or {}
    mode = mine.get("mode", "level")
    theirs = {k: v for k, v in (sc.get("lipsync") or {}).items() if k != "mode" and not (k == "map" and mode == "vowel")}
    lip = {"lead": 1, "hold": 2, "flap": 0, "open": -12.0, "half": -24.0, **theirs, **mine, "mode": mode}
    if mode == "vowel":
        vf = d / mine.get("vowels", "vowels.json")
        if not vf.is_file():
            raise SystemExit(f"{vf} がありません。先に python -m celkit vowels {d} で、声の響きから母音を見分ける見本を作ってください")
        lip["vowels"] = read_json(vf)
        have = drawn(base, sc, who)
        if have:
            m = dict(lip.get("map") or {})
            for k in "AIUEON":
                if k not in have and k not in m:
                    m[k] = next((c for c in MOUTH_FALLBACK[k] if c in have), "X")
            lip["map"] = m
    elif mode != "level":
        raise SystemExit(f"live.json の lipsync の mode は level か vowel です（{mode}）")
    return lip


def page_config(d: Path, base: Path, sc: dict, cfg: dict, fake: bool) -> dict:
    from . import mood
    cast = [k for k, v in (sc.get("cast") or {}).items() if isinstance(v, dict)]
    who = cfg.get("who") or next(iter(cast), None)
    if who not in cast:
        raise SystemExit((f"live.json の who（{who}）" if who else "話す人") + f"が、借りた場面 {base} の cast にいません。cast にいる人: {'・'.join(cast) or 'なし'}")
    moods = mood.load(_t.SimpleNamespace(data=sc), who)   # その人の演技のくせ（cast.<人>.acting）も重ねる
    ms, acts = [k for k in moods if not k.startswith("_")], [k for k in moods.get("_beats", {}) if not k.startswith("_")]
    for key, want, have in (("mood", [cfg.get("mood")], ms), ("rest.mood", [(cfg.get("rest") or {}).get("mood")], ms),
                            ("moods", cfg.get("moods") or [], ms), ("acts", cfg.get("acts") or [], acts)):
        lost = [x for x in want if x and x not in have]
        if lost:
            raise SystemExit(f"live.json の {key} の「{'」「'.join(lost)}」が、気持ちの辞書にありません。使えるもの: {'・'.join(have)}")
    lip = lipsync_config(d, base, sc, cfg, who)
    return {"who": who, "name": cfg.get("name") or sc["cast"][who].get("name", who), "model": cfg.get("model", "gemini-4-live"),
            "fake": fake, "mood": cfg.get("mood", "ふつう"), "moods": moods, "lipsync": lip,
            "tools": cfg.get("tools", "plan"), "planLead": cfg.get("planLead", 0.25),
            "voiceDelay": cfg.get("voiceDelay", 1.0 if cfg.get("tools", "plan") == "plan" else 0.0),
            "rest": cfg.get("rest", {})}


def names(moods: dict, cfg: dict) -> tuple[list[str], list[str]]:
    ms = cfg.get("moods") or [k for k in moods if not k.startswith("_")]
    acts = cfg.get("acts") or [k for k in moods.get("_beats", {}) if not k.startswith("_")]
    return ms, acts


def tool_style(cfg: dict) -> str:
    st = cfg.get("tools", "plan")
    if st not in TOOL_RULES:
        raise SystemExit(f"live.json の tools は {' / '.join(TOOL_RULES)} のどれかです（{st}）")
    return st


REMEMBER = {"name": "remember",
            "description": "次に話すときにも覚えておきたいこと（相手の名前・呼び方・好きなものなど）を、短い文で残す。声には出さない。",
            "parameters_json_schema": {"type": "object", "properties": {
                "text": {"type": "string", "description": "覚えておくことを、短い文で（例: 相手の名前は〜。〜と呼ぶ）"}}, "required": ["text"]}}


def tool_decls(moods: dict, cfg: dict) -> list[dict]:
    mem = [{**REMEMBER, "behavior": cfg.get("behavior", "BLOCKING")}] if cfg.get("memory", True) else []
    return _tool_decls(moods, cfg) + mem


def _tool_decls(moods: dict, cfg: dict) -> list[dict]:
    ms, acts = names(moods, cfg)
    beh = cfg.get("behavior", "BLOCKING")
    strength = {"type": "number", "description": "強さ。0.3（少し）〜 1（はっきり）。書かなければ 1"}
    if tool_style(cfg) == "plan":
        return [
            {"name": "set_plan", "behavior": beh,
             "description": "これから話す返事の、文ごとの気持ち（顔の表情・姿勢・呼吸）としぐさの予定。返事を話し始める前に 1 回だけ呼ぶ。声には出さない。",
             "parameters_json_schema": {"type": "object", "properties": {
                 "sentences": {"type": "array", "description": "返事の文（「。」「！」「？」で区切る）ごとに 1 つ、話す順に",
                               "items": {"type": "object", "properties": {
                                   "mood": {"type": "string", "enum": ms, "description": "その文の気持ち"},
                                   "action": {"type": "string", "enum": acts, "description": "その文の頭で一度だけするしぐさ（なければ書かない）"},
                                   "strength": strength}, "required": ["mood"]}}},
                 "required": ["sentences"]}},
        ]
    return [
        {"name": "set_mood", "behavior": beh,
         "description": "あなたの気持ち（顔の表情・姿勢・呼吸）を替える。その気持ちで話す文を話し始める直前に呼ぶ。声には出さない。",
         "parameters_json_schema": {"type": "object", "properties": {
             "mood": {"type": "string", "enum": ms, "description": "気持ちの名前"}, "strength": strength}, "required": ["mood"]}},
        {"name": "do_action", "behavior": beh,
         "description": "しぐさを一度だけする（うなずく・首をかしげる・笑うなど）。そのしぐさを入れたい所で呼ぶ。声には出さない。",
         "parameters_json_schema": {"type": "object", "properties": {
             "action": {"type": "string", "enum": acts, "description": "しぐさの名前"}, "strength": strength}, "required": ["action"]}},
    ]


# ---------- 文字からの時刻取り（ん・ま は一瞬でも、口が閉じるので目立つ） ----------
# 声の響きだけでは、ん・ま・ぱ の閉じ口が取れなかった（ん 0/9、ま 2/5）。台詞の口パク（lipsync）と同じ、文字からの時刻取り
# （pyopenjtalk・pydomino）を、届いた声と文字で何度も取り直す（くわしくは celkit/livealign.py）。pyopenjtalk は Python 3.10・3.11 の
# 英字のパスにしか入らないので、それを入れた python を別に動かして頼む（live.json の lipsync.alignPython。書かなければ、
# 環境変数 CELKIT_ALIGN_PYTHON、それもなければ、この python）。使えなければ、今までどおり声の響きだけで口を決める。
SR_OUT = 24000
ROOT = Path(__file__).resolve().parent.parent


def align_python(lip: dict) -> str | None:
    import os
    import sys
    if lip.get("align") is False:
        return None
    return lip.get("alignPython") or os.environ.get("CELKIT_ALIGN_PYTHON") or sys.executable


class AlignWorker:
    """celkit.livealign を、別の python で 1 つだけ動かしておく（はじめの 1 回は辞書を読むので 2 秒ほどかかる。あとは 1 回 0.2 秒ほど）。"""

    def __init__(self, py: str):
        import tempfile
        self.py, self.proc, self.ok, self.n = py, None, False, 0
        self.dir = Path(tempfile.mkdtemp(prefix="celkit_align_"))
        self.lock = None

    async def start(self) -> None:
        import os
        self.lock = asyncio.Lock()
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT)] + [p for p in [os.environ.get("PYTHONPATH")] if p]),
               "PYTHONIOENCODING": "utf-8"}
        try:
            self.proc = await asyncio.create_subprocess_exec(
                self.py, "-m", "celkit.livealign", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=open(self.dir / "stderr.txt", "wb"), env=env)
        except OSError as e:
            print(f"  口: 文字からの時刻取りの python を動かせませんでした（{self.py}: {e}）。声の響きだけで口を決めます", flush=True)
            return
        self.ok = True
        # はじめての 1 回は、読みの辞書を取りに行くので 1 分ほどかかる。黙っていると、使えているのか分からない
        note = asyncio.get_running_loop().call_later(6, lambda: print(
            "  口: 文字からの時刻取りを用意しています（はじめての 1 回は辞書を取りに行くので、1 分ほどかかります。用意できたら知らせます）", flush=True))
        r = await self.request(b"\0\0" * SR_OUT, "あ", True)   # 辞書と domino を読みこんでおく
        note.cancel()
        if not r or "error" in r:
            self.ok = False
            why = (r or {}).get("error") or (self.dir / "stderr.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
            print(f"  口: 文字からの時刻取りが使えません（{self.py}: {why}）。声の響きだけで口を決めます。"
                  f"pyopenjtalk と pydomino を入れた python を、live.json の lipsync.alignPython に書いてください", flush=True)
        else:
            print(f"  口: 文字からの時刻取り（閉じ口 ん・ま・ぱ・っ）を使います（{self.py}）", flush=True)

    async def request(self, pcm: bytes, text: str, final: bool) -> dict | None:
        import wave
        if not self.ok:
            return None
        async with self.lock:
            if self.proc.returncode is not None:
                self.ok = False
                print("  口: 文字からの時刻取りが止まりました。声の響きだけで口を決めます", flush=True)
                return None
            self.n += 1
            w = self.dir / f"{self.n % 4}.wav"
            with wave.open(str(w), "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR_OUT)
                f.writeframes(pcm)
            q = {"id": self.n, "wav": str(w), "text": text, "final": final}
            self.proc.stdin.write((json.dumps(q, ensure_ascii=False) + "\n").encode("utf-8"))
            await self.proc.stdin.drain()
            try:
                line = await asyncio.wait_for(self.proc.stdout.readline(), 30)
            except asyncio.TimeoutError:
                line = b""
            if not line:
                self.ok = False
                return None
            return json.loads(line.decode("utf-8"))

    def stop(self) -> None:
        if self.proc and self.proc.returncode is None:
            self.proc.kill()


class TurnAligner:
    """1 つのつなぎ（WebSocket）の、今の返事の声と文字を貯め、届くたびに時刻取りを頼んで、ページに {"type": "align"} で送る。
    頼むきっかけ: 文字が届いた時 / 前に頼んでから声が 0.4 秒ぶん増えた時 / 声が 0.25 秒とぎれた時 / 返事の終わり（final）。
    時刻取りは 1 つずつ。待っているあいだに次のきっかけが来たら、いちばん新しい中身だけを頼む。
    返事の番号（turn）は、返事の終わり（turn_complete・interrupted）で 1 つ進む（ページも同じに数える）。"""

    def __init__(self, worker: AlignWorker | None, ws):
        self.w, self.ws = worker, ws
        self.turn, self.pcm, self.text, self.asked = 0, bytearray(), "", 0
        self.pending: dict[int, tuple[bytes, str, bool]] = {}
        self.wake = asyncio.Event()
        self.timer = None
        self.task = asyncio.create_task(self.loop()) if worker else None

    def on(self) -> bool:
        return bool(self.w and self.w.ok)

    def audio(self, b: bytes) -> None:
        if not self.on():
            return
        self.pcm += b
        if len(self.pcm) // 2 - self.asked >= 0.4 * SR_OUT:
            self.kick()
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(0.25, self.kick)

    def add_text(self, s: str) -> None:
        if not self.on():
            return
        self.text += s
        self.kick()

    def kick(self, final: bool = False) -> None:
        n = len(self.pcm) // 2
        if not self.text.strip() or not n or (n < SR_OUT and not final):   # 声が 1 秒たまるまでは頼まない（短いと押しこめられた）
            return
        self.asked = n
        self.pending[self.turn] = (bytes(self.pcm), self.text, final)
        self.wake.set()

    def realign(self, k: int, pcm: bytes, text: str) -> None:
        """返事 k を、直した文で取り直す（聞き直しで字を足したとき。まだ鳴っていない所の口が直る）。"""
        if not self.on():
            return
        self.pending[k] = (pcm, text, True)
        self.wake.set()

    def end(self, interrupted: bool = False) -> None:
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if interrupted:
            self.pending.pop(self.turn, None)   # さえぎられた返事は、ページが声を止めた
        elif self.on():
            self.kick(final=True)
        self.turn += 1
        self.pcm, self.text, self.asked = bytearray(), "", 0

    async def loop(self) -> None:
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.pending:
                k = min(self.pending)
                pcm, text, final = self.pending.pop(k)
                r = await self.w.request(pcm, text, final)
                if r and "segs" in r and not self.ws.closed:
                    await self.ws.send_json({"type": "align", "turn": k, "segs": r["segs"], "trust": r["trust"],
                                             "final": final, "ms": r.get("ms")})

    def close(self) -> None:
        if self.timer:
            self.timer.cancel()
        if self.task:
            self.task.cancel()


# ---------- Gemini Live ----------
def save_turn(rec: Path, pcm: bytearray, text: str, was: str | None = None) -> None:
    """返事の声（16 bit・24 kHz）と文字起こしを rec/ に残す（--record。vowels の見本や、口の見直しに使う）。
    was: 聞き直しで字を足す前の Gemini の文（<名前>.gemini.txt に残す。vowels は <名前>.txt だけを読む）。"""
    import time
    import wave
    rec.mkdir(parents=True, exist_ok=True)
    stem = rec / time.strftime("%Y%m%d_%H%M%S")
    with wave.open(str(stem.with_suffix(".wav")), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(bytes(pcm))
    stem.with_suffix(".txt").write_text(text.strip(), encoding="utf-8")
    if was is not None:
        stem.with_suffix(".gemini.txt").write_text(was.strip(), encoding="utf-8")
    print(f"  記録: {stem.name}（{len(pcm) / 48000:.1f} 秒）{text.strip()[:40]}", flush=True)


async def relisten_turn(ws, hearer, ta: TurnAligner, k: int, pcm: bytes, text: str, rec: Path | None) -> None:
    """返事 k の声を聞き直し、文字起こしで抜けた字を足す（celkit/relisten.py）。足したら、ページに知らせ、閉じ口を取り直す。
    --record なら、直した文を rec/ に残す（足す前の文は .gemini.txt）。"""
    fixed, adds = text, []
    try:
        fixed, adds, heard, sec = await asyncio.to_thread(hearer.fix, pcm, text)
    except Exception as e:
        print(f"  聞き直し: 返事 {k + 1} で失敗しました（{e}）。Gemini の文のまま", flush=True)
    if adds:
        print(f"  聞き直し: 返事 {k + 1} に「{'」「'.join(a['add'] for a in adds)}」を足した"
              f"（{'、'.join(a['near'] for a in adds)}。{sec:.2f} 秒）", flush=True)
        if not ws.closed:
            await ws.send_json({"type": "transcript_fix", "turn": k, "text": fixed, "was": text, "adds": adds})
        ta.realign(k, pcm, fixed)
    if rec:
        save_turn(rec, bytearray(pcm), fixed, was=text if adds else None)


async def run_gemini(ws, cfg: dict, moods: dict, rec: Path | None = None, mem: Path | None = None,
                     worker: AlignWorker | None = None, hearer=None) -> None:
    from aiohttp import WSMsgType
    from google import genai
    from google.genai import types

    # Live の口は v1beta（google-genai 3.9.0 は、書かないと v1 につなぎ、HTTP 404 で断られた）
    client = genai.Client(http_options={"api_version": cfg.get("apiVersion", "v1beta")})
    tr_out = {"word_timestamp": True} if cfg.get("wordTimestamps") else {}
    conf = dict(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=cfg.get("voice", "Leda"))),
            language_code=cfg.get("language", "ja-JP")),
        system_instruction=(cfg.get("persona") or "") + TOOL_RULES[tool_style(cfg)] + memory_prompt(mem),
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in tool_decls(moods, cfg)])],
        output_audio_transcription=types.AudioTranscriptionConfig(**tr_out),
        input_audio_transcription=types.AudioTranscriptionConfig(),
    )
    if cfg.get("thinking"):
        conf["thinking_config"] = types.ThinkingConfig(thinking_level=cfg["thinking"])
    # 話し終わりとみなす無音の長さ（live.json の "silenceMs"。書かなければ Gemini の既定）。
    # 声のファイルを流すデモで、台詞の途中の間（0.6 秒ほど）で返事が始まらないよう長めにする
    if cfg.get("silenceMs"):
        conf["realtime_input_config"] = types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(silence_duration_ms=int(cfg["silenceMs"])))
    # 命令の返事の入れ方（NON_BLOCKING のときだけ効く）。SILENT にすると、命令だけ出して返事の番が終わったとき、
    # そのあと話し出さなかった（gemini-4-live）。既定は WHEN_IDLE（話しているときはさえぎらず、手が空いたら続ける）
    sched = cfg.get("scheduling", "WHEN_IDLE") if cfg.get("behavior", "BLOCKING") == "NON_BLOCKING" else None
    model = cfg.get("model", "gemini-4-live")
    async with client.aio.live.connect(model=model, config=types.LiveConnectConfig(**conf)) as session:
        await ws.send_json({"type": "ready", "text": f"{model} につながりました（声 {cfg.get('voice', 'Leda')}）"})

        turn = {"pcm": bytearray(), "text": ""}   # --record で残す・聞き直す、今の返事の声と文字
        ta = TurnAligner(worker, ws)              # 文字からの時刻取り（閉じ口）
        keep = bool(rec) or bool(hearer)

        def flush(interrupted: bool = False):     # ta.end() のあとに呼ぶ（返事の番号 ta.turn は 1 つ進んでいる）
            pcm, text, k = turn["pcm"], turn["text"], ta.turn - 1
            turn["pcm"], turn["text"] = bytearray(), ""
            if not pcm:
                return
            if hearer and hearer.ok and not interrupted and text.strip():
                asyncio.create_task(relisten_turn(ws, hearer, ta, k, bytes(pcm), text, rec))
            elif rec:
                save_turn(rec, pcm, text)

        async def recv():
            while True:
                async for msg in session.receive():
                    sc = msg.server_content
                    if sc:
                        if sc.model_turn:
                            for part in sc.model_turn.parts or []:
                                if part.inline_data and part.inline_data.data:
                                    await ws.send_bytes(part.inline_data.data)
                                    ta.audio(part.inline_data.data)
                                    if keep:
                                        turn["pcm"] += part.inline_data.data
                        ot = sc.output_transcription
                        if ot and ot.text:
                            turn["text"] += ot.text
                            o = {"type": "transcript", "role": "model", "text": ot.text}
                            if ot.words or ot.start_offset:
                                o["offsets"] = json.dumps({"start": ot.start_offset, "end": ot.end_offset,
                                                           "words": [w.model_dump(exclude_none=True) for w in (ot.words or [])]}, ensure_ascii=False)
                            await ws.send_json(o)
                            ta.add_text(ot.text)
                        it = sc.input_transcription
                        if it and it.text:
                            await ws.send_json({"type": "transcript", "role": "user", "text": it.text})
                        if sc.interrupted:
                            await ws.send_json({"type": "interrupted"})
                            ta.end(interrupted=True)
                            flush(interrupted=True)
                        if sc.turn_complete:
                            await ws.send_json({"type": "turn_complete"})
                            ta.end()
                            flush()
                    if msg.tool_call:
                        resps = []
                        for fc in msg.tool_call.function_calls or []:
                            if fc.name == "remember" and mem:
                                added = memory_add(mem, (fc.args or {}).get("text", ""))
                                print(f"  覚えた{'' if added else '（もう覚えていた）'}: {(fc.args or {}).get('text', '')}", flush=True)
                            await ws.send_json({"type": "tool", "name": fc.name, "args": dict(fc.args or {}), "id": fc.id})
                            extra = {"scheduling": types.FunctionResponseScheduling(sched)} if sched else {}
                            resps.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"result": "ok"}, **extra))
                        if resps:
                            await session.send_tool_response(function_responses=resps)
                    if msg.tool_call_cancellation:
                        await ws.send_json({"type": "info", "text": f"命令の取り消し: {msg.tool_call_cancellation.ids}"})
                    if msg.go_away:
                        await ws.send_json({"type": "info", "text": f"まもなく切れます（残り {msg.go_away.time_left}）"})

        task = asyncio.create_task(recv())

        async def watch():
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as e:   # Gemini 側の切断・エラー
                if not ws.closed:
                    await ws.send_json({"type": "error", "text": f"Gemini: {e}"})
                    await ws.close()
        watcher = asyncio.create_task(watch())
        try:
            async for m in ws:
                if m.type == WSMsgType.BINARY:
                    await session.send_realtime_input(audio=types.Blob(data=m.data, mime_type="audio/pcm;rate=16000"))
                elif m.type == WSMsgType.TEXT:
                    o = json.loads(m.data)
                    if o.get("type") == "text":
                        await session.send_realtime_input(text=o["text"])
                    elif o.get("type") == "mic_end":
                        await session.send_realtime_input(audio_stream_end=True)
                else:
                    break
        finally:
            task.cancel()
            watcher.cancel()
            ta.close()


# ---------- にせの Gemini（仕組みの見直し用） ----------
FAKE_SCRIPT = [   # 借りた場面の台詞（番号）と、命令の並び。Gemini と同じく、命令は声の流れの途中に届く
    ("tool", "set_mood", {"mood": "驚き"}),
    ("line", 0), ("pause", 0.9),
    ("tool", "set_mood", {"mood": "喜び"}),
    ("line", 1), ("pause", 0.4),
    ("tool", "do_action", {"action": "くすっと笑う"}),
    ("line", 2), ("pause", 1.2),
    ("tool", "set_mood", {"mood": "照れ"}),
    ("line", 4), ("pause", 0.3),
    ("tool", "do_action", {"action": "笑う"}),
    ("line", 5),
]
FAKE_SCRIPT_PLAN = [   # 命令の形 plan のとき: 頭で文ごとの予定を出し、文字起こしは声に合わせて少しずつ流す
    ("tool", "set_plan", {"sentences": [{"mood": "驚き"}, {"mood": "喜び"}, {"mood": "照れ"}, {"mood": "照れ", "action": "笑う"}]}),
    ("line", 0), ("pause", 0.9), ("line", 1), ("pause", 0.4), ("line", 2), ("pause", 1.2), ("line", 4), ("pause", 0.3), ("line", 5),
]


def _pcm24(path: Path) -> bytes:
    import numpy as np
    from .voice import trim
    y, sr = read_sound(path, dtype="float32")
    if y.ndim > 1:
        y = y.mean(1)
    y = trim(y, sr)   # 用意した音は前後に長い無音があることがある（Windows の読み上げは終わりに 0.75 秒）。celkit voice と同じく切る
    if sr != 24000:
        n = int(round(len(y) * 24000 / sr))
        y = np.interp(np.arange(n) * sr / 24000, np.arange(len(y)), y).astype("float32")
    return (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()


def fake_clips(base: Path, sc: dict) -> list[Path | None]:
    """--fake で流す、台詞ごとの声: 台詞の "file"（用意した音）か、celkit voice で作った build/voice/ の声。
    まだないもの・声を作ったあとで台本が変わったもの（文と声が合わない）は None。"""
    from .scene import read_lines
    out, made = [], []
    try:
        made = read_lines(base / "build" / "lines.json", "", ("who", "text"))["lines"]
    except SystemExit:                                 # 一覧がない・こわれている（声のファイルがあれば、それを使う）
        pass
    for i, L in enumerate(sc.get("lines") or []):
        f = base / L["file"] if L.get("file") else base / "build" / "voice" / f"{i:02d}_{L.get('who')}.wav"
        old = not L.get("file") and i < len(made) and any(L.get(k) != made[i].get(k) for k in ("who", "text"))
        if f.is_file() and not old:
            need_sound(f, f"--fake で流す台詞 {i} の声が、")       # 読めない音は、話し始める前に知らせる
        out.append(f if f.is_file() and not old else None)
    return out


def fake_steps(style: str, clips: list, steps: list | None, base: Path) -> list:
    """--fake で流す並び。live.json の fake.steps か、決まった並び（台詞が足りなければ、ある台詞で作る）。流せないものは、始める前に知らせる。"""
    have = [i for i, c in enumerate(clips) if c]
    how = ('live.json の "fake": {"scene": "<場面>"} に、声のある場面（台詞に "file" で用意した音があるか、python -m celkit voice を済ませた場面）を書いてください。'
           "作例は examples/live です")
    if not have:
        raise SystemExit(f"--fake で流す声がありません（{base} の台詞は {len(clips)} 本{'で、声のファイルがまだない' if clips else ''}）。\n  {how}")
    if steps:
        for s in steps:
            if s[0] not in ("tool", "line", "pause"):
                raise SystemExit(f'live.json の fake.steps の「{s[0]}」が読めません（"tool"・"line"・"pause" のどれか）')
            if s[0] == "line" and s[1] not in have:
                raise SystemExit(f"live.json の fake.steps の台詞 {s[1]} の声がありません。{base} で使える台詞の番号（0 から）: {'・'.join(map(str, have))}")
        return steps
    std = FAKE_SCRIPT_PLAN if style == "plan" else FAKE_SCRIPT
    if all(s[1] in have for s in std if s[0] == "line"):
        return std
    moods, out = ["驚き", "喜び", "照れ", "考える", "喜び"], []
    use = have[: len(moods)]
    if style == "plan":
        out.append(("tool", "set_plan", {"sentences": [{"mood": m, **({"action": "くすっと笑う"} if k == len(use) - 1 else {})} for k, m in enumerate(moods[: len(use)])]}))
    for k, i in enumerate(use):
        if style != "plan":
            out.append(("tool", "set_mood", {"mood": moods[k]}))
        out += [("line", i), ("pause", 0.8)]
    return out[:-1]


async def run_fake(ws, clips: list, sc_full: dict, steps: list, worker: AlignWorker | None = None, hearer=None) -> None:
    from aiohttp import WSMsgType
    await ws.send_json({"type": "ready", "text": "にせの声です。何か送ると、決めた並びを流します"})
    lines = sc_full.get("lines", [])
    ta = TurnAligner(worker, ws)

    async def play():
        try:
            await play_steps()
        except ConnectionError:   # 流している途中でページを閉じた
            pass
        except Exception as e:   # 裏の仕事の中のしくじりは、ここで出さないと、どこにも出ない
            print(f"  エラー: にせの声を流せませんでした（{type(e).__name__}: {e}）", flush=True)
            if not ws.closed:
                await ws.send_json({"type": "error", "text": f"にせの声を流せませんでした（{type(e).__name__}: {e}）"})

    async def play_steps():
        chunk = 24000 * 2 // 25    # 40 ms ぶん（バイト）
        t0, sent = asyncio.get_running_loop().time(), 0.0   # 送り始めた時刻と、送った声の長さ（秒）
        allpcm, alltext = bytearray(), ""
        for step in steps:
            if step[0] == "tool":
                await ws.send_json({"type": "tool", "name": step[1], "args": step[2], "id": "fake"})
                continue
            text = ""
            if step[0] == "pause":
                pcm = b"\0\0" * int(24000 * step[1])
            else:
                L = lines[step[1]]
                pcm = _pcm24(clips[step[1]])
                text = L["text"] if L.get("subtitle", None) != "" else ""
                if len(step) > 2:   # ["line", 番号, 文字]: 文字起こしを替えて流す（字が抜けた文字起こしの試し。聞き直しの見直し用）
                    text = step[2]
            allpcm += pcm
            alltext += text
            # 文字起こしは 3 字ずつ、その字の声より 0.6 秒ほど先に送る（gemini-4-live は、字の声より 0.5〜1.0 秒先に届いた）
            pieces = [text[i:i + 3] for i in range(0, len(text), 3)]
            n = max(1, (len(pcm) + chunk - 1) // chunk)
            for k, i in enumerate(range(0, len(pcm), chunk)):
                for j, pc in enumerate(pieces):
                    if max(0, j * n // max(1, len(pieces)) - 15) == k:
                        await ws.send_json({"type": "transcript", "role": "model", "text": pc})
                        ta.add_text(pc)
                await ws.send_bytes(pcm[i:i + chunk])
                ta.audio(pcm[i:i + chunk])
                # 鳴らす速さの 2 倍で送る（Gemini も鳴らす速さより早く送ってくる）。1 回ごとに 0.02 秒待つと、Windows では待ちが長めになって
                # 2 倍に届かず、文の始まりを決めるのに声が間に合わなかった。送り始めからの時計に合わせる
                sent += 0.04
                await asyncio.sleep(max(0.0, t0 + sent / 2 - asyncio.get_running_loop().time()))
        await ws.send_json({"type": "turn_complete"})
        ta.end()
        if hearer and hearer.ok and alltext.strip():
            await relisten_turn(ws, hearer, ta, ta.turn - 1, bytes(allpcm), alltext, None)

    task = None
    async for m in ws:
        if m.type == WSMsgType.TEXT and json.loads(m.data).get("type") == "text":
            if task is None or task.done():
                task = asyncio.create_task(play())
        elif m.type not in (WSMsgType.TEXT, WSMsgType.BINARY):
            break
    if task:
        task.cancel()
    ta.close()


# ---------- サーバー ----------
def moving_parts(base: Path, sc: dict, who: str) -> str:
    """借りた場面の人の、どこが動くか（口だけの絵でも話せるが、表情と体は、書いてある人だけ動く）。"""
    C = sc["cast"][who]
    ok, no = [], []

    def add(name, why):
        (no if why else ok).append(name + (f"（{why}）" if why else ""))
    mouth, eyes, brow = (drawn(base, sc, who, k) for k in ("mouth", "eyes", "brow"))
    layer = '層の parts に "track": "%s.%s" の部品がない'
    add("口", layer % (who, "mouth") if mouth is None else "" if mouth & set("AEIOU") else "開いた口の絵がない（mouth の A など）")
    add("まばたき", layer % (who, "eyes") if eyes is None else "" if "c" in eyes else "閉じた目の絵がない（eyes の c）")
    add("表情", f"cast.{who}.face がない" if not C.get("face") else "" if len((eyes or set()) - set("ohc")) + len(brow or ()) > 1 else "表情の目や眉の絵がない")
    add("頭と体", "" if C.get("body") and any(L.get("rig") for L in sc.get("layers", [])) else f"cast.{who}.body か、層の rig がない")
    return "動く所: " + ("・".join(ok) or "なし") + ("。動かない所: " + "・".join(no) + "。書き方は docs/reference.ja.md「live で話せる人」" if no else "")


def check_port(port: int) -> None:
    """番号が空いているかを、始める前に見る（使われていると、だまって固まることがあったため）。"""
    import os
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError as e:
            raise SystemExit(f"番号 {port} は、ほかで使われています（前に始めた celkit live が動いたままかもしれません）。"
                             f"それを止めるか、--port {port + 1} のように別の番号を選んでください（{e}）")


def run(folder: str, port: int = 8766, fake: bool = False, open_browser: bool = True, record: bool = False) -> None:
    try:
        from aiohttp import web
    except ImportError:
        from .util import py_cmd
        raise SystemExit(f'celkit live の部品（aiohttp）が入っていません。celkit のフォルダで: {py_cmd()} -m pip install -e ".[live]"')

    d, base, cfg = load(folder)
    sc = scene_for_live(base, cfg)
    # --fake で流す声は、live.json の fake.scene の台詞（書かなければ借りた場面の台詞）
    fk = cfg.get("fake") or {}
    fbase = (d / fk["scene"]).resolve() if fk.get("scene") else base
    sc_full = read_json(fbase / "scene.json")
    pcfg = page_config(d, base, sc, cfg, fake)
    clips = fake_clips(fbase, sc_full) if fake else []
    steps = fake_steps(tool_style(cfg), clips, fk.get("steps"), fbase) if fake else []
    check_port(port)
    print("  " + moving_parts(base, sc, pcfg["who"]), flush=True)
    m = pcfg["lipsync"]
    mf = memory_file(d, cfg)
    if mf and not fake:
        n = len(memory_load(mf))
        print(f"  覚えていること: {n} つ（{mf.name}。教わると増える。忘れさせるときは消す）" if n else f"  覚えていること: まだない（教わると {mf.name} に書く）", flush=True)
    if m["mode"] == "vowel":
        print(f"  口: 声の響きから母音を見分ける（見本 {m['vowels'].get('voice')}・台詞 {m['vowels'].get('lines')} 本。描いていない口の寄せ {m.get('map')}）", flush=True)
    py = align_python(m)
    worker = AlignWorker(py) if py else None
    hearer = None
    if cfg.get("relisten"):   # 返事の声を whisper で聞き直す（celkit/relisten.py）
        from .relisten import Relisten
        hearer = Relisten(cfg["relisten"] if isinstance(cfg["relisten"], dict) else {})
    fps = sc.get("fps", 24)
    frames = int(fps * 3600 * float(cfg.get("hours", 1)))
    sheet = {"fps": fps, "frames": frames, "duration": frames / fps, "mode": "live", "lead": pcfg["lipsync"]["lead"],
             "hold": pcfg["lipsync"]["hold"], "tracks": {w: {} for w in sc.get("cast", {})}, "lines": [], "detail": []}
    if not fake:
        import os
        if not os.environ.get("GEMINI_API_KEY"):
            raise SystemExit("GEMINI_API_KEY がありません（--fake なら、Gemini につながずに試せます）。鍵は https://aistudio.google.com/apikey で作れます（つなぐとお金がかかります）")
        try:
            import google.genai  # noqa: F401
        except ImportError:
            from .util import py_cmd
            raise SystemExit(f'google-genai が入っていません。celkit のフォルダで: {py_cmd()} -m pip install -e ".[live]"')

    async def ws_handler(request):
        ws = web.WebSocketResponse(max_msg_size=0)
        await ws.prepare(request)
        first = await ws.receive()
        try:
            if fake:
                await run_fake(ws, clips, sc_full, steps, worker=worker, hearer=hearer)
            else:
                await run_gemini(ws, cfg, pcfg["moods"], rec=d / "rec" if record else None, mem=memory_file(d, cfg), worker=worker,
                                 hearer=hearer)
        except ConnectionError:   # ページを閉じた
            pass
        except Exception as e:
            print(f"  エラー: {e}", flush=True)
            if not ws.closed:
                await ws.send_json({"type": "error", "text": str(e)})
        finally:
            if not ws.closed:
                await ws.close()
        return ws

    def js(o):
        async def h(request):
            return web.json_response(o, dumps=lambda x: json.dumps(x, ensure_ascii=False), headers={"Cache-Control": "no-store"})
        return h

    home = "/player/index.html?scene=../scene/&mode=live"

    async def top(request):
        raise web.HTTPFound(home)

    async def no_cache(request, response):
        # 撮影台の js や絵は、毎回変わっていないか確かめさせる（変わっていなければ 304）。
        # 書かないと、celkit を直したあとも、ブラウザが前の live.js を使い続けた
        if "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"

    async def align_start(app):
        if worker:   # 辞書の読みこみ（2〜5 秒）を待たずに受け付ける。読みこむまでの返事は、声の響きだけで口を決める
            app["align_task"] = asyncio.create_task(worker.start())

    async def relisten_start(app):
        if hearer:   # whisper の読みこみ（数秒）を待たずに受け付ける。読みこむまでの返事は聞き直さない
            async def go():
                print("  聞き直し: " + await asyncio.to_thread(hearer.load), flush=True)
            app["relisten_task"] = asyncio.create_task(go())

    async def align_stop(app):
        if worker:
            worker.stop()

    async def rec_save(request):
        """ページの録画（celkitLive.rec.stop）を、ライブのフォルダの rec/ に残す。"""
        import re
        name = request.query.get("name", "")
        if not re.fullmatch(r"[\w.-]+\.(webm|json)", name):
            return web.Response(status=400, text="名前は 英数字と ._- で、.webm か .json")
        (d / "rec").mkdir(exist_ok=True)
        p = d / "rec" / name
        half(p).write_bytes(await request.read())
        Before(d / "rec", d / "rec" / "before", "同じ名前の前の録画").put(half(p), p)
        print(f"  録画を残した: {p}（{p.stat().st_size / 1e6:.1f} MB）", flush=True)
        return web.Response(text=str(p))

    async def quiet(app):
        # ページを閉じたときに Windows の asyncio が出す長い表示（ConnectionResetError）は、動きに関わらないので出さない
        loop = asyncio.get_running_loop()

        def on_error(loop, ctx):
            if not isinstance(ctx.get("exception"), ConnectionError):
                loop.default_exception_handler(ctx)
        loop.set_exception_handler(on_error)

    app = web.Application(client_max_size=4 * 1024 ** 3)   # 録画を受けるので大きく
    app.on_response_prepare.append(no_cache)
    app.on_startup.append(quiet)
    app.on_startup.append(align_start)
    app.on_startup.append(relisten_start)
    app.on_cleanup.append(align_stop)
    app.router.add_get("/", top)
    app.router.add_get("/ws", ws_handler)
    app.router.add_post("/rec", rec_save)
    app.router.add_get("/scene/scene.json", js(sc))
    app.router.add_get("/scene/build/timesheet.json", js(sheet))
    app.router.add_get("/scene/live.json", js(pcfg))
    app.router.add_static("/scene/", base)
    app.router.add_static("/live/", d)   # ライブのフォルダ（話しかける声のファイルなど。celkitLive.script で使う）
    app.router.add_static("/player/", PLAYER)
    url = f"http://127.0.0.1:{port}{home}"
    print(f"  {url}", flush=True)
    print(f"  場面 {base.name} の {pcfg['name']}・{'にせの声（Gemini につながない）' if fake else cfg.get('model', 'gemini-4-live')}", flush=True)
    print("  （止めるときは Ctrl+C）", flush=True)
    if open_browser:
        webbrowser.open(url)
    web.run_app(app, host="127.0.0.1", port=port, print=None)
