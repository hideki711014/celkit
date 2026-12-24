// celkit 撮影台の「その場で動かす」モード（index.html?mode=live。`python -m celkit live <場面>` で開く）。
// Gemini Live の声と命令（set_mood・do_action）で、人物の顔と体をその場で動かす。
//
// 気持ちの辞書（celkit/moods.json）の決まりは celkit/mood.py と同じにしてある。mood.py は台本を先に全部読んで
// 1 本ぶんのタイムシートを書き出すが、ここでは届いた順に、少し先までのコマを先に書いておく（先書き）。
// 命令や声が届いたら、その時刻から先を書き直す。
//
// 命令の時刻は「届いた時刻」ではなく「声の流れのどこで届いたか」にする: Gemini は声を鳴らす速さより早く送ってくるので、
// 命令が届いた時点で、鳴らす順番を待っている声がある。命令は、その待っている声のおしまい（= 次の声の始まり）に合わせる。
// サーバーは声と命令を届いた順のまま送ってくる（celkit/live.py）。

const EYES_OPEN = "o", EYES_CLOSED = "c", MOUTH_REST = "X", GAZE_CENTER = "c";
// まばたきの前後、このコマ数より近くに閉じた目（閉じた笑い目など）があれば、あいだで目を開けない（Person.blinkAt）
const BL_JOIN = 3;
const SR_OUT = 24000;   // Gemini Live の声（16 bit・24 kHz・1 ch）
const SR_MIC = 16000;   // マイクの声を送る形（16 bit・16 kHz・1 ch）
const LEAD_IN = 0.1;    // 声が途切れたあとに届いた声を、何秒先から鳴らすか（届くむらを吸う）
const AHEAD = 3.0;      // 何秒先までのコマを先に書いておくか

const EASE = {
  linear: (x) => x,
  in: (x) => x * x * x,
  out: (x) => 1 - Math.pow(1 - x, 3),
  inOut: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  step: () => 0,
};
// [[秒, 値, なめらかさ], ...] の、t の時の値（mood.py の sample と同じ）
function sampleK(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 0; i + 1 < keys.length; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t < b[0]) {
      const x = (t - a[0]) / Math.max(1e-6, b[0] - a[0]);
      return a[1] + (b[1] - a[1]) * (EASE[b[2]] || EASE.inOut)(x);
    }
  }
  return keys[keys.length - 1][1];
}
const sm = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

// keys を、t0 から dur 秒かけて target へ移す（mood.py の _move と同じ）
function moveKeys(keys, t0, dur, target, snap) {
  if (t0 <= 0) { keys.splice(0, keys.length, [0, target]); return; }
  const prev = sampleK(keys, t0);
  if (Math.abs(target - prev) < 1e-4) return;
  while (keys.length && keys[keys.length - 1][0] >= t0) keys.pop();
  keys.push([t0, prev, keys.length ? "inOut" : "linear"]);
  if (snap) {
    keys.push([t0 + dur, prev + (target - prev) * 1.15, "out"]);
    keys.push([t0 + dur + 0.3, target, "inOut"]);
  } else keys.push([t0 + dur, target, "inOut"]);
}

// 呼吸の形（mood.py の breath_form と同じ）: 波の進み u → 0（休んだ所）〜 1（吸いきった所）
function breathForm(shape) {
  if (!shape || shape === "sin") return (u) => (1 - Math.cos(u * 2 * Math.PI)) / 2;
  const r = shape === "breath" ? [3, 1, 5, 1] : shape;
  const tot = r[0] + r[1] + r[2] + r[3], a = r[0] / tot, b = (r[0] + r[1]) / tot, c = (r[0] + r[1] + r[2]) / tot;
  return (u) => {
    const x = u - Math.floor(u);
    if (x < a) return sm(x / a);
    if (x < b) return 1;
    if (x < c) return 1 - sm(Math.pow((x - b) / (c - b), 0.7));
    return 0;
  };
}

// ---------- 気持ちの辞書の引き方（mood.py と同じ） ----------
function entry(M, name) {
  if (!M[name] || name.startsWith("_")) throw new Error(`気持ちの辞書に「${name}」がありません`);
  const d = M._default, e = { ...M[name] };
  e.enter = { ...d.enter, ...(e.enter || {}) };
  for (const k of ["switch", "blink", "lead"]) if (e[k] === undefined) e[k] = d[k];
  e.axes = e.axes || {};
  e.face = e.face || {};
  return e;
}
// face の部分が [[秒, 候補], ...]（秒ごとに替える。黒目の「目が泳ぐ」など）か（mood.py の _is_pattern と同じ）
const isPattern = (spec) => Array.isArray(spec) && spec.length > 0 && Array.isArray(spec[0]);
// 文字が替わる所の頭 n コマを、中割りの文字にする（lipsync.py の between_track と同じ。f コマの分だけ求める）
//   between = {行き先の文字: 中割りの文字}。真ん中（center）へ戻るときは元の文字の中割り、真ん中でない文字どうしは真ん中を挟む。
//   同じ側の大きい・小さい（l ↔ L。顔が向いて黒目が戻る所）は挟まない
function betweenAt(seq, f, B) {
  const b = seq(f);
  let out = b;
  for (let j = Math.max(1, f - B.n + 1); j <= f; j++) {
    const a0 = seq(j - 1), b0 = seq(j);
    if (a0 === b0 || b0 !== b || B.map[a0] === b0 || B.map[b0] === a0) continue;
    const mid = a0 === B.center ? B.map[b0] : b0 === B.center ? B.map[a0] : B.center;
    if (mid) out = mid;
  }
  return out;
}
const BEAT_CH = ["chest", "sink", "nod", "tilt", "turn"];
function beatDef(M, name) {
  const B = (M._beats || {})[name];
  if (!B || name.startsWith("_")) throw new Error(`体の型「${name}」が _beats にありません`);
  const d = {};
  for (const c of BEAT_CH) if (B[c]) d[c] = B[c];
  return d;
}
const beatLen = (bd) => Math.max(0, ...Object.values(bd).map((k) => k[k.length - 1][0]));
function bodyOf(e, amt) {
  const ax = e.axes, b = e.body || {}, br = e.breath || {};
  const ar = ax.arousal || 0, pw = ax.power || 0, tw = ax.toward || 0;
  return {
    nod: (b.nod ?? clamp(-0.6 * pw - 0.4 * tw, -0.4, 1.0)) * amt,
    sink: (b.sink ?? clamp(-pw, -0.5, 1.0)) * amt,
    tilt: (b.tilt ?? 0) * amt,
    yaw: (b.yaw ?? 0) * amt,   // 顔の向き（度。そらす向きがプラス。cast.<人>.body.yaw を書いた人だけ。mood.py と同じ）
    time: b.time ?? 0.9 - (0.65 * (ar + 1)) / 2,
    snap: ar > 0.5,
    speed: 1 + ((br.speed ?? 1 + 0.3 * ar) - 1) * amt,
    depth: 1 + ((br.depth ?? 1.0) - 1) * amt,
  };
}
// celkit/mood.py の head_body と同じ（turn: 首を左右へ振る。1 で頭が右へ unit の 3%、正面の顔は 2 度回す）
function headBody(nod, sink, tilt, chest, amp, cfg, turn = 0) {
  const u = cfg.unit ?? 300, facing = cfg.facing || "right";
  let rot;
  if (facing === "front") rot = tilt + turn * 2.0;
  else rot = (facing === "left" ? -1 : 1) * (nod * 3.0 + tilt);
  return { headY: nod * 0.05 * u, headRot: rot, headX: turn * 0.03 * u, bodyY: (sink * 0.03 - chest * amp * 1.5) * u };
}

// 決まった種の乱数（まばたきの間）
function rng(seed) {
  let s = 0;
  for (const ch of seed) s = (s * 31 + ch.charCodeAt(0)) >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

// ---------- 1 人ぶん: 気持ち・動き・声の区間から、コマごとの顔の文字と骨の値を先書きする ----------
export class Person {
  constructor(who, C, M, fps, frames, lip) {
    Object.assign(this, { who, C, M, fps, frames });
    this.cfg = C.body || {};
    this.brc = { amp: 0.005, period: 3.6, shape: "breath", hold: 0.0, during: ["beat", "pose", "talk"], ...(this.cfg.breath || {}) };
    const k = this.cfg.scale ?? 1.5;
    this.K = typeof k === "object" ? { pose: 1.5, beat: 1.5, breath: 1.5, ...k } : { pose: k, beat: k, breath: k };
    this.form = breathForm(this.brc.shape);
    // 目を閉じて見える文字（閉じた目 c と、cast.<人>.face.eyes の closed で始まる名前の文字。閉じた笑い目 m など）。
    //   閉じた笑い目を「開いた目」に数えると、その上にまばたきが入り、閉じた目のあいだで半目が 1 コマ開いてしまう
    this.shut = new Set([EYES_CLOSED, ...Object.entries((C.face || {}).eyes || {}).filter(([k, v]) => /^closed/.test(k) && typeof v === "string").map(([, v]) => v)]);
    this.lead = lip.lead ?? 1;
    this.regions = new Set(["eyes", "mouth", ...Object.keys(C.face || {}), ...Object.keys(C.tracks || {})]);
    this.rest = (r) => (r === "eyes" ? EYES_OPEN : r === "mouth" ? MOUTH_REST
      : (((C.tracks || {})[r] || {}).default ?? (r === "gaze" ? GAZE_CENTER : "_")));
    // 中割りの文字（cast.<人>.tracks.<部分>.between。黒目の動き。lipsync と同じく、気持ちで替えたあとに挟む）
    this.betw = {};
    for (const [r, K] of Object.entries(C.tracks || {})) {
      if (K && K.between) this.betw[r] = { map: K.between, n: K.betweenFrames ?? 2, center: K.default ?? "_" };
    }
    // 書き出す列（撮影台が tracks.<人>.<列>[コマ] で読む）
    this.tracks = { level: new Array(frames).fill("0"), bones: {} };
    for (const r of this.regions) this.tracks[r] = new Array(frames).fill(this.rest(r));
    this.speech = new Array(frames).fill(null);   // 声の大きさで決めた口（声のないコマは null）
    this.bone = { headY: new Float32Array(frames), headRot: new Float32Array(frames), headX: new Float32Array(frames), headYaw: new Float32Array(frames), bodyY: new Float32Array(frames), sy: new Float32Array(frames).fill(1) };
    // 顔の向き（cast.<人>.body.yaw = {away, gaze}。mood.py と同じ）: away の側へ向け、gaze を書けば顔が向いたぶん黒目を戻す。
    //   撮影台は、層の yawPoses で、いちばん近い角度の描いた絵（原画と中割り）に差し替える（メッシュでは回さない）
    this.yc = this.cfg.yaw || null;
    this.yawSgn = this.yc && (this.yc.away ?? "left") !== "left" ? 1 : -1;
    // stops: [0, 14] … 顔が止まる角度を、このどれかにそろえる（いちばん近い角度。そらす向きがプラス）。顔の部品を作った絵の角度を書く。
    //   気持ちの強さ（Gemini が 0〜1 で決める）を掛けると、照れ 12 度 × 0.5 = 6 度のように中割りの角度で止まり、
    //   部品のない絵（表情が動かない）のまま話し続けるため。動いている途中は今までどおり中割りを通る。
    //   その場で動かすときだけ使う（タイムシートで決める場面は mood.py が書き、強さは人が決める）。
    this.yawStops = this.yc && Array.isArray(this.yc.stops) && this.yc.stops.length ? this.yc.stops : null;
    //   いちばん近い角度にそろえるだけだと、弱い照れ（強さ 0.5 なら 12 度 × 0.5 = 6 度）が 0 度にそろい、照れても顔が向かない。
    //   顔を向ける気持ちは、強さが弱くても、
    //   そらす側のいちばん近い描いた角度まで向ける（強さは、うつむき・かしげ・呼吸の大きさに効く）
    this.snapYaw = (v) => {
      if (!this.yawStops) return v;
      const side = Math.abs(v) < 0.5 ? [] : this.yawStops.filter((s) => s !== 0 && Math.sign(s) === Math.sign(v));
      return (side.length ? side : this.yawStops).reduce((b, s) => (Math.abs(s - v) < Math.abs(b - v) ? s : b));
    };
    this.phPre = new Float64Array(frames);
    this.wArr = new Float32Array(frames);
    // 気持ち・動き・声の区間
    this.keys = [];    // {t, name, amt, e, fr: {部分: 替わるコマ}, m: {部分: 替え方}, segs: {部分: [{fr, m}]}（秒ごとに替える所）}
    this.acts = [];    // {t0, end, name, segs: {部分: [{a, b, m}]}}
    this.ch = { nod: [[0, 0]], sink: [[0, 0]], tilt: [[0, 0]], yaw: [[0, 0]], speed: [[0, 1]], depth: [[0, 1]] };
    this.beats = [];   // {t0, bd, a}
    this.poses = [];   // [始め, 終わり]（姿勢が移るあいだ）
    this.beatSpans = [];
    this.talk = [];    // {a, b}（秒。話しているあいだ）
    this.kicks = [];   // 髪をはじく時 {t, d}（撮影台の spring が読む。時刻の順に足していく）
    this.forced = [];  // 目の組が替わる所の、まばたきの始めのコマ
    this.swAt = new Map();
    this.held = [];
    this.filled = 0;
    // 自動のまばたき（2.5〜5 秒おき。mood.py と同じ間の取り方）
    const R = rng(who);
    this.autoT = [1.0 + 2.0 * R()];
    this.nextAuto = () => this.autoT.push(this.autoT[this.autoT.length - 1] + 2.5 + 2.5 * R());
    this.log = () => {};
  }
  F(t) { return clamp(Math.round(t * this.fps), 0, this.frames); }

  // ---- 気持ち ----
  addMood(t, name, amt = 1) {
    const M = this.M, e = entry(M, name);
    if (this.keys.length) t = Math.max(t, this.keys[this.keys.length - 1].t);
    const K = { t, name, amt, e, fr: {}, m: {}, sel: {}, segs: {} };
    for (const r of this.regions) {
      // face の部分は、候補の並びか、[[気持ちのキーからの秒, 候補], ...]（秒ごとに替える。mood.py と同じ）
      const spec = e.face[r] || [], tr = t <= 0 ? t : t + (e.enter[r] ?? e.enter._other);   // はじめの気持ちは、はじめからその顔（mood.py と同じ）
      K.fr[r] = this.F(tr);
      K.segs[r] = (isPattern(spec) ? spec : [[0, spec]]).map(([dt, cands]) => {
        const [sel, m] = this.resolve(r, cands);
        return { fr: this.F(tr + dt), m, sel };
      });
      K.m[r] = K.segs[r][0].m;
      K.sel[r] = K.segs[r][0].sel;
    }
    this.keys.push(K);
    // 体: 姿勢（うつむき・しぼみ・かしげ）と呼吸の速さ・深さを移し、体の型（ため息など）を一度だけ足す
    const b = bodyOf(e, amt), tb = t <= 0 ? 0 : t + e.enter.body;
    let moved = false;
    for (const c of ["nod", "sink", "tilt"]) {
      const prev = sampleK(this.ch[c], tb);
      moveKeys(this.ch[c], tb, b.time, b[c] * this.K.pose, b.snap);
      moved = moved || (tb > 0 && Math.abs(b[c] * this.K.pose - prev) > 0.02);
    }
    if (moved) this.poses.push([tb, tb + b.time + (b.snap ? 0.3 : 0)]);
    if (this.yc) {
      const ty = t <= 0 ? 0 : t + (e.enter.yaw ?? e.enter.body), prev = sampleK(this.ch.yaw, ty), yw = this.snapYaw(b.yaw);
      moveKeys(this.ch.yaw, ty, b.time, yw, b.snap);
      if (ty > 0 && Math.abs(yw - prev) > 0.5) {
        this.poses.push([ty, ty + b.time + (b.snap ? 0.3 : 0)]);
        if (Math.abs(yw) > 0.5) K.yawEnd = ty + b.time + (b.snap ? 0.3 : 0);   // 顔が向き終わる時刻（set_plan が、次の気持ちをこのあとまで待たせる）
      }
    }
    for (const c of ["speed", "depth"]) moveKeys(this.ch[c], tb, Math.max(b.time, 1.2), b[c], false);
    if (t > 0 && e.beat) {
      const t0 = t + (e.enter.beat ?? e.enter.body), bd = beatDef(M, e.beat), a = amt * this.K.beat;
      this.beats.push({ t0, bd, a });
      this.beatSpans.push([t0, t0 + beatLen(bd)]);
      this.addKicks(t0, M._beats[e.beat].hair || [], a);
    }
    this.changed(t - 0.3);
    return K;
  }
  // ---- 動き（_beats の型を一度だけ足す。face があれば、そのあいだだけ顔も替える） ----
  addAct(t0, name, amt = 1) {
    const M = this.M, bd = beatDef(M, name), B = M._beats[name], a = amt * this.K.beat;
    const end = t0 + beatLen(bd), segs = {};
    for (const [r, ks0] of Object.entries(B.face || {})) {
      const ks = [...ks0].sort((x, y) => x[0] - y[0]);
      ks.forEach(([dt, cands], j) => {
        const fa = this.F(t0 + dt), fb = j + 1 < ks.length ? this.F(t0 + ks[j + 1][0]) : this.F(end);
        if (cands === null || fa >= fb) return;
        const [sel, m] = this.resolve(r, cands);
        if (!sel) return;
        (segs[r] = segs[r] || []).push({ a: fa, b: fb, m });
      });
    }
    this.acts.push({ t0, end, name, segs });
    if (Object.keys(bd).length) {
      this.beats.push({ t0, bd, a });
      this.beatSpans.push([t0, end]);
    }
    this.addKicks(t0, B.hair || [], a);
    this.changed(t0 - 0.3);
  }
  addKicks(t0, hair, a) {
    const u = this.cfg.unit ?? 300, f = this.cfg.facing === "left" ? -1 : 1, front = this.cfg.facing === "front";
    const now = this.now ? this.now() : 0;
    for (const [dt, d] of hair) {
      const k = { t: Math.max(t0 + dt, now + 0.02), d: {} };
      if (d.y !== undefined) k.d.y = d.y * u * a;
      if (d.x !== undefined) k.d.x = f * d.x * u * a;
      if (d.rot !== undefined) k.d.rot = (front ? 1 : f) * d.rot * a;
      // 撮影台のばねは、時刻の順に並んだ表を前から読む。まだ読んでいない所（今より先）にだけ差し込む
      let i = this.kicks.length;
      while (i > 0 && this.kicks[i - 1].t > k.t) i--;
      this.kicks.splice(i, 0, k);
    }
  }
  // ---- 声の区間（話しているあいだ）。口は話しているあいだは声の口、黙っているあいだだけ気持ちの口 ----
  setTalk(seg) {
    if (!this.talk.includes(seg)) this.talk.push(seg);
    this.changed(seg.a - 0.3);
  }

  resolve(r, cands) {
    const have = (this.C.face || {})[r] || {};
    for (const c of typeof cands === "string" ? [cands] : cands || []) {
      if (have[c] !== undefined) {
        const m = have[c];
        return [c, typeof m === "string" ? { [this.rest(r)]: m } : { ...m }];
      }
    }
    return [null, {}];
  }
  // f コマの、その部分の替え方（後の気持ちほど強い。動きの顔は気持ちの顔の上に）
  mapAt(r, f) {
    for (let i = this.acts.length - 1; i >= 0; i--) {
      for (const s of this.acts[i].segs[r] || []) if (s.a <= f && f < s.b) return s.m;
    }
    for (let i = this.keys.length - 1; i >= 0; i--) {
      const ss = this.keys[i].segs[r] || [];
      for (let j = ss.length - 1; j >= 0; j--) if (ss[j].fr <= f) return ss[j].m || {};
    }
    return {};
  }
  // f コマの黒目などの文字（気持ちで替えたあと、中割りを挟む前）
  rawAt(r, f) {
    const rest = this.rest(r), m = this.mapAt(r, f);
    return m[rest] ?? rest;
  }
  closed(f) {
    const m = this.mapAt("eyes", f), o = m[EYES_OPEN] ?? EYES_OPEN;
    return o === (m[EYES_CLOSED] ?? EYES_CLOSED) || this.shut.has(o);
  }
  // b コマから始まるまばたきの、f コマの目の文字（まばたきの外なら null）。ふつうは h c c h の 4 コマ。
  //   開け終わってから BL_JOIN コマ以内に閉じた目（気持ちや動きの、閉じた目・閉じた笑い目 m など）になるときは、開けずに閉じたまま
  //   つなぎ、閉じた目の所からは、その目の組の文字にする。そうしないと、開け際の半目 h や開いた目が 1 コマ、閉じた目のあいだにはさまる
  //   （照れ＋てへっと照れ笑い の閉じた笑い目の 4 コマ前から、自動のまばたきが始まったときなど）
  blinkAt(b, f) {
    if (f < b || f >= b + 4 + BL_JOIN) return null;
    let g = -1;
    for (let x = b + 1; x < b + 4 + BL_JOIN; x++) if (this.closed(x)) { g = x; break; }
    if (g < 0) return f < b + 4 ? "hcch"[f - b] : null;
    return f >= g ? null : f === b ? "h" : "c";
  }
  blinkOk(f) {
    for (const A of this.acts) for (const s of A.segs.eyes || []) if (s.a <= f && f < s.b) return false;
    for (let i = this.keys.length - 1; i >= 0; i--) if (this.F(this.keys[i].t) <= f) return this.keys[i].e.blink !== "none";
    return true;
  }
  talkAt(f) {
    const L = this.lead;
    for (const s of this.talk) if (f >= Math.floor(s.a * this.fps) - L - 1 && f < Math.floor(s.b * this.fps) + L + 3) return true;
    return false;
  }
  // f コマが「気持ちの口」になる所か（黙っていて、気持ちが口を替えている）
  moodMouth(f) {
    if (f < 0 || f >= this.frames || this.talkAt(f)) return false;
    const src = this.speech[f] || MOUTH_REST, m = this.mapAt("mouth", f);
    return (m[src] ?? src) !== src;
  }
  // 気持ちの口が続く所が 0.3 秒より短いときは、気持ちの口にしない（mood.py のちらつき止め。続く所を前後に数える）
  shortRun(f) {
    const short = Math.round(0.3 * this.fps);
    let n = 1;
    for (let k = 1; n < short && this.moodMouth(f - k); k++) n++;
    for (let k = 1; n < short && this.moodMouth(f + k); k++) n++;
    return n < short;
  }

  // 目の組が替わるコマで、閉じたコマで替わるよう 2 コマ前からまばたき（mood.py と同じ）
  recompute() {
    const sw = new Map();
    for (const K of this.keys) sw.set(K.fr.eyes, K.e.switch);
    for (const A of this.acts) for (const s of A.segs.eyes || []) sw.set(s.a, "pop");
    this.swAt = sw;
    const cand = new Set();
    for (const K of this.keys) cand.add(K.fr.eyes);
    for (const A of this.acts) for (const s of A.segs.eyes || []) { cand.add(s.a); cand.add(s.b); }
    this.forced = [];
    for (const f of [...cand].sort((a, b) => a - b)) {
      if (f < 2 || f >= this.frames) continue;
      const m1 = this.mapAt("eyes", f), m0 = this.mapAt("eyes", f - 1);
      if ((m1[EYES_OPEN] ?? EYES_OPEN) === (m0[EYES_OPEN] ?? EYES_OPEN)) continue;
      if ((sw.get(f) || "blink") === "blink" && !this.closed(f) && !this.closed(f - 1)) this.forced.push(f - 2);
    }
    // 気持ちに入って黒目の向きが替わる: 目の組が替わるときと同じく、閉じたコマで替わるようにまばたき（mood.py と同じ。
    //   顔の向きや目線が替わる直前に、一瞬まばたきを入れるのはアニメで多い入れ方。気持ちの中で替わる所には入れない）。
    //   ほかのまばたきから 0.6 秒以内なら入れない（驚き → 悲しみ で 2 回続き、目が震えて見えた）
    if (this.regions.has("gaze")) {
      const near = Math.floor(0.6 * this.fps);
      for (const K of this.keys) {
        const f = K.fr.gaze;
        if (K.t <= 0 || f < 2 || f >= this.frames) continue;
        if (this.rawAt("gaze", f) !== this.rawAt("gaze", f - 1) && !this.closed(f) && !this.closed(f - 1)
            && this.forced.every((g) => Math.abs(f - 2 - g) > near)) this.forced.push(f - 2);
      }
    }
    // 演技のあいだは呼吸を止める（近い演技はつなぐ）
    const during = this.brc.during, act = [];
    if (during.includes("pose")) act.push(...this.poses);
    if (during.includes("beat")) act.push(...this.beatSpans);
    if (during.includes("talk")) act.push(...this.talk.map((s) => [s.a, s.b]));
    act.sort((a, b) => a[0] - b[0]);
    const held = [];
    for (const [a, b] of act) {
      if (held.length && a - held[held.length - 1][1] < 1.5) held[held.length - 1][1] = Math.max(held[held.length - 1][1], b);
      else held.push([a, b]);
    }
    // その場では、次の演技がいつ来るか分からない。最後の演技のあと、すぐ吸い始めると、1.5 秒以内に次の演技が来たとき
    // 短い息になる（ぴくっと見えた）。最後の演技のあとは、つなぐ間（1.5 秒）だけ待ってから吸い始める（mood.py との違い）
    if (held.length) held[held.length - 1] = [held[held.length - 1][0], held[held.length - 1][1] + (this.brc.liveTail ?? 1.5)];
    this.held = held;
  }
  holdW(t) {
    const RIN = 0.25, ROUT = 0.4;
    let w = 0;
    for (const [a, b] of this.held) {
      if (a - RIN <= t && t <= b + ROUT) w = Math.max(w, t < a ? sm((t - (a - RIN)) / RIN) : t <= b ? 1 : 1 - sm((t - b) / ROUT));
    }
    return w;
  }
  at(c, t) {
    let v = this.ch[c] ? sampleK(this.ch[c], t) : 0;
    for (const B of this.beats) if (B.bd[c]) v += B.a * sampleK(B.bd[c], t - B.t0);
    return v;
  }

  // t 秒からあとが変わった: 今より前は書き直さない
  changed(t) {
    this.recompute();
    const f0 = Math.max(this.F(t), this.now ? this.F(this.now()) : 0);
    if (f0 < this.filled) this.fill(f0, this.filled);
  }
  // f0〜f1 のコマを書く
  fill(f0, f1) {
    f0 = Math.max(0, f0); f1 = Math.min(this.frames, f1);
    if (f0 >= f1) return;
    const fps = this.fps, T = this.tracks, Bn = this.bone, brc = this.brc;
    // まばたきの始めのコマ: 強制のものと、自動のもの（してよいコマで、強制のまばたきから 0.6 秒より離れている）
    const near = Math.round(0.6 * fps), starts = [];
    for (const g of this.forced) if (g + 4 + BL_JOIN > f0 && g < f1) starts.push(g);
    if (this.C.blink !== false) {
      while (this.autoT[this.autoT.length - 1] * fps < f1 + 4) this.nextAuto();
      for (const t of this.autoT) {
        const b = Math.floor(t * fps);
        if (b + 4 + BL_JOIN <= f0 || b >= f1) continue;
        // 閉じた目が終わってすぐ（BL_JOIN コマ以内）にも入れない（閉じた目と閉じた目のあいだに、開いた目が 1〜2 コマはさまる）
        let after = false;
        for (let d = 1; d <= BL_JOIN; d++) if (this.closed(b - d)) after = true;
        if (this.blinkOk(b) && !this.closed(b) && !after && this.forced.every((g) => Math.abs(b - g) > near)) starts.push(b);
      }
    }
    const mapCache = new Map();
    const mapF = (r, f) => {
      const k = r + "|" + f;
      if (!mapCache.has(k)) mapCache.set(k, this.mapAt(r, f));
      return mapCache.get(k);
    };
    for (let f = f0; f < f1; f++) {
      // 目
      let v = EYES_OPEN;
      for (const b of starts) { const x = this.blinkAt(b, f); if (x) v = x; }
      // 閉じた目と閉じた目のあいだで、開いた目が BL_JOIN コマ以下しか続かないときは、閉じたままにする
      //   （動きの閉じた笑い目が終わった次のコマから、次の動きの閉じた目が始まると、1 コマだけ開いてしまう）
      if (v === EYES_OPEN && !this.closed(f)) {
        let d1 = 0, d2 = 0;
        for (let d = 1; d <= BL_JOIN && !d1; d++) if (this.closed(f - d)) d1 = d;
        for (let d = 1; d <= BL_JOIN && !d2; d++) if (this.closed(f + d)) d2 = d;
        if (d1 && d2 && d1 + d2 - 1 <= BL_JOIN) v = EYES_CLOSED;
      }
      const em = mapF("eyes", f);
      T.eyes[f] = em[v] ?? v;
      // 口
      const src = this.speech[f] || MOUTH_REST;
      if (!this.moodMouth(f) || this.shortRun(f)) T.mouth[f] = src;
      else { const mm = mapF("mouth", f); T.mouth[f] = mm[src] ?? src; }
      // ほかの部分（頬・眉・黒目など）。中割りの文字（between）があれば、替わる所の頭に挟む
      for (const r of this.regions) {
        if (r === "eyes" || r === "mouth") continue;
        const ang = r === "gaze" && this.yc && this.yc.gaze;
        const raw = (g) => {
          const rest = this.rest(r), m = mapF(r, g), v = m[rest] ?? rest;
          if (!ang || !(v in ang)) return v;
          // 顔が向いたぶんだけ黒目を戻す（mood.py の back と同じ。近い角度の文字、同じなら小さい方）
          const want = ang[v] - this.yawSgn * this.at("yaw", g / this.fps);
          let best = v, bd = Infinity;
          for (const [k, a] of Object.entries(ang)) {
            const d = Math.abs(a - want);
            if (d < bd - 1e-9 || (Math.abs(d - bd) <= 1e-9 && Math.abs(a) < Math.abs(ang[best]))) { best = k; bd = d; }
          }
          return best;
        };
        T[r][f] = this.betw[r] ? betweenAt(raw, f, this.betw[r]) : raw(f);
      }
      // 体
      const t = f / fps;
      const hb = headBody(this.at("nod", t), this.at("sink", t), this.at("tilt", t), this.at("chest", t), brc.amp, this.cfg, this.at("turn", t));
      Bn.headY[f] = hb.headY; Bn.headRot[f] = hb.headRot; Bn.headX[f] = hb.headX; Bn.bodyY[f] = hb.bodyY;
      if (this.yc) Bn.headYaw[f] = this.yawSgn * this.at("yaw", t);
      // 呼吸（演技のあいだは止め、終わったら休んだ所から吸い直す）
      let ph = f === 0 ? 0 : this.phPre[f];
      const w = this.holdW(t), w0 = f === 0 ? 0 : this.wArr[f - 1];
      if (brc.hold <= 1e-6 && w0 >= 0.999 && w < 0.999) ph = 0;
      const A = brc.amp * this.K.breath * this.at("depth", t) * (1 - (1 - brc.hold) * w);
      Bn.sy[f] = 1 + 2 * A * this.form(ph);
      this.wArr[f] = w;
      if (f + 1 < this.frames) this.phPre[f + 1] = ph + sampleK(this.ch.speed, t) / (brc.period * fps);
    }
    this.filled = Math.max(this.filled, f1);
  }
  // 撮影台の骨が読む値（tracks.<人>.bones の head・body・breath と同じ中身）
  boneAt(name) {
    const B = this.bone, fr = (t) => clamp(Math.round(t * this.fps), 0, Math.max(0, this.filled - 1));
    if (name === "head") return { y: (t) => B.headY[fr(t)], rot: (t) => B.headRot[fr(t)], x: (t) => B.headX[fr(t)], ...(this.yc ? { yaw: (t) => B.headYaw[fr(t)] } : {}) };
    if (name === "body") return { y: (t) => B.bodyY[fr(t)] };
    if (name === "breath") return { sy: (t) => B.sy[fr(t)] };
    return {};
  }
}

// ---------- 声: Gemini の声を順に鳴らし、声の大きさで口を決める（lipsync の level と同じ決め方） ----------
// ---------- 声の響きから母音を見分ける（話す内容に合わせて口の形を替える） ----------
// 話す内容の文字は声より 0.1〜1.3 秒遅れて、ばらばらに届くので、口の形は文字でなく、届いた声の響きで決める。
// celkit/vowels.py と同じ計算（10 ms ごとの MFCC c1〜c12 → 母音ごとの見本との近さ）。変えるときは両方。見本は vowels.json。
export class Vowels {
  constructor(p) {
    this.p = p;
    const n = p.nfft, nb = p.bands;
    this.half = n >> 1;
    this.win = new Float64Array(n);
    for (let i = 0; i < n; i++) this.win[i] = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / n);
    const mel = (f) => 2595 * Math.log10(1 + f / 700), imel = (m) => 700 * (Math.pow(10, m / 2595) - 1);
    const m0 = mel(p.lo), m1 = mel(p.hi);
    const bins = [];
    for (let j = 0; j < nb + 2; j++) bins.push(imel(m0 + ((m1 - m0) * j) / (nb + 1)) / (p.sr / n));
    this.fb = [];   // 帯ごとに [始まりの番号, 重み]
    for (let j = 0; j < nb; j++) {
      const lo = bins[j], c = bins[j + 1], hi = bins[j + 2], w = [];
      let k0 = -1;
      for (let k = 0; k <= n / 2; k++) {
        const v = Math.max(0, Math.min((k - lo) / (c - lo), (hi - k) / (hi - c)));
        if (v > 0) { if (k0 < 0) k0 = k; w[k - k0] = v; } else if (k0 >= 0) break;
      }
      this.fb.push([Math.max(0, k0), Float64Array.from(w)]);
    }
    this.dct = [];
    for (let q = 1; q <= p.ceps; q++) {
      const r = new Float64Array(nb);
      for (let i = 0; i < nb; i++) r[i] = Math.cos((Math.PI * q * (i + 0.5)) / nb) * Math.sqrt(2 / nb);
      this.dct.push(r);
    }
    this.mean = p.mean.map((m) => Float64Array.from(m));
    this.ivar = p.var.map((v) => Float64Array.from(v, (x) => 1 / x));
    this.lvar = p.var.map((v) => v.reduce((s, x) => s + Math.log(x), 0));
    // FFT（2 の累乗）の下ごしらえ
    let bits = 0;
    while ((1 << bits) < n) bits++;
    this.rev = new Uint32Array(n);
    for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= ((i >> b) & 1) << (bits - 1 - b); this.rev[i] = r; }
    this.re = new Float64Array(n); this.im = new Float64Array(n);
    this.cs = new Float64Array(n / 2); this.sn = new Float64Array(n / 2);
    for (let i = 0; i < n / 2; i++) { this.cs[i] = Math.cos((2 * Math.PI * i) / n); this.sn[i] = -Math.sin((2 * Math.PI * i) / n); }
  }
  fft() {
    const n = this.p.nfft, re = this.re, im = this.im;
    for (let i = 0; i < n; i++) { const j = this.rev[i]; if (j > i) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
    for (let size = 2; size <= n; size <<= 1) {
      const h = size >> 1, step = n / size;
      for (let s = 0; s < n; s += size) {
        for (let k = 0; k < h; k++) {
          const c = this.cs[k * step], si = this.sn[k * step], a = s + k, b = a + h;
          const tr = re[b] * c - im[b] * si, ti = re[b] * si + im[b] * c;
          re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        }
      }
    }
  }
  // y の c 番目（窓の中心）の MFCC（c1〜c12）。y は区間の頭からの声、len はそこまで届いた数（その先は 0）
  mfcc(y, len, c) {
    const n = this.p.nfft, pre = this.p.pre, a = c - this.half, re = this.re, im = this.im;
    for (let i = 0; i < n; i++) {
      const j = a + i;
      let v = 0;
      if (j >= 0 && j < len) v = j === 0 ? y[0] : y[j] - pre * y[j - 1];
      re[i] = v * this.win[i]; im[i] = 0;
    }
    this.fft();
    const E = new Float64Array(this.fb.length);
    for (let b = 0; b < this.fb.length; b++) {
      const [k0, w] = this.fb[b];
      let s = 0;
      for (let k = 0; k < w.length; k++) s += w[k] * (re[k0 + k] * re[k0 + k] + im[k0 + k] * im[k0 + k]);
      E[b] = Math.log(s + 1e-10);
    }
    return this.dct.map((r) => r.reduce((s, x, i) => s + x * E[i], 0));
  }
  // 母音ごとの近さ（対数の尤度。いちばん近い母音を 0 に、-30 より下は -30 に）
  ll(y, len, c) {
    const x = this.mfcc(y, len, c);
    const out = this.mean.map((m, v) => {
      let s = this.lvar[v];
      for (let d = 0; d < x.length; d++) s += (x[d] - m[d]) * (x[d] - m[d]) * this.ivar[v][d];
      return -0.5 * s;
    });
    const top = Math.max(...out);
    return out.map((v) => Math.max(v - top, -30));
  }
}
// 声が小さめの母音は一回り小さい口（lipsync.py の SMALLER と同じ）
const SMALLER = { A: "E", O: "U", I: "I", E: "E", U: "U" };

export class Speaker {
  constructor(live, person, lip) {
    Object.assign(this, { live, person });
    this.fps = person.fps;
    this.lead = lip.lead ?? 1;
    this.hold = lip.hold ?? 2;
    this.flap = lip.flap ?? 2;
    this.openDb = lip.open ?? -12;
    this.halfDb = lip.half ?? -24;
    this.cmap = lip.map || {};
    this.silDb = lip.silence ?? -45;   // これより小さい声（dBFS）は、句の区切りの静かな所
    this.floorDb = lip.floor ?? -32;   // 句の基準の下限（dBFS）。小さな息の音だけの句で、口が大きく開かないように（台詞のいちばん大きい所は -6〜-15）
    this.queueEnd = 0;
    this.srcs = [];
    this.seg = null;
    this.segs = [];
    // 返事の頭の声を、何秒遅らせて鳴らすか（live.json の voiceDelay）。文字起こしは声より 0.1〜1.3 秒遅れて届くので、
    // 遅らせておくと、文の区切りを文字で知ってから、その文の声が鳴る前に気持ちを替えられる（set_plan）
    this.delay = lip.voiceDelay ?? 0;
    this.turnOpen = false;
    this.qeHist = [];   // [届いた時刻, その時の待っている声のおしまい]
    // 返事ごとの声のつながり（文字からの時刻取りの時刻 = 返事の声の頭からの秒 を、鳴らす時刻に直す）。
    //   返事の番号は、返事の終わり（turn_complete・interrupted）で 1 つ進む（サーバーの TurnAligner と同じ数え方）
    this.turn = 0;
    this.turns = new Map();   // 番号 → {chunks: [{off, a, n, S}], n, cut}
    // 口の形を母音で選ぶ（live.json の "lipsync": {"mode": "vowel"}。見本は vowels.json）。開け閉めは声の大きさのまま
    this.vw = lip.mode === "vowel" && lip.vowels ? new Vowels(lip.vowels) : null;
    // 口を決めるのに、t の何秒先までの声が要るか（母音は、前後 smooth 秒の平均で選ぶので、そのぶん先まで）
    this.need = this.vw ? Math.max(0.015, (lip.vowels.smooth ?? 0.02) + lip.vowels.nfft / 2 / lip.vowels.sr) : 0.015;
  }
  // w 秒（時計）の時点で、声がどこまで届いていたか
  qeAt(w) {
    let v = this.qeHist.length ? this.qeHist[0][1] : 0;
    for (const [ww, q] of this.qeHist) { if (ww <= w) v = q; else break; }
    return v;
  }

  // 命令を合わせる時刻: 鳴らす順番を待っている声のおしまい。待っている声がなければ、少し先
  streamPos() {
    const now = this.live.now();
    return Math.max(this.queueEnd, now + 0.12);
  }
  push(buf) {
    const L = this.live, ctx = L.ctx;
    const i16 = new Int16Array(buf), n = i16.length;
    if (!n) return;
    const f32 = new Float32Array(n);
    for (let i = 0; i < n; i++) f32[i] = i16[i] / 32768;
    const now = L.now(), dur = n / SR_OUT;
    const start = Math.max(this.queueEnd, now + LEAD_IN + (this.turnOpen ? 0 : this.delay));
    this.turnOpen = true;
    const ab = ctx.createBuffer(1, n, SR_OUT);
    ab.copyToChannel(f32, 0);
    const src = ctx.createBufferSource();
    src.buffer = ab;
    src.connect(L.out);
    src.start(L.ctxTime(start));
    const rec = { src, a: start, b: start + dur };
    src.onended = () => { this.srcs = this.srcs.filter((x) => x !== rec); };
    this.srcs.push(rec);
    this.queueEnd = start + dur;
    this.qeHist.push([now, this.queueEnd]);
    if (this.qeHist.length > 2000) this.qeHist.splice(0, 1000);
    // 声の区間: 前の声に続けて鳴らすなら同じ区間、途切れたあとなら新しい区間
    if (!this.seg || start > this.seg.b + 0.05) {
      this.seg = { a: start, b: start, chunks: [], n: 0, done: Math.floor(start * this.fps) - this.lead - 1, keys: new Map(), line: null, onsets: [],
        pcm: this.vw ? new Float32Array(SR_OUT * 4) : null, ll: [], vk: new Map() };
      this.segs.push(this.seg);
    }
    const S = this.seg;
    if (S.pcm) {   // 母音を見るための、区間の頭からの声（足りなくなったら広げる）
      if (S.n + n > S.pcm.length) { const b = new Float32Array(Math.max(S.pcm.length * 2, S.n + n)); b.set(S.pcm.subarray(0, S.n)); S.pcm = b; }
      S.pcm.set(f32, S.n);
    }
    S.chunks.push(f32); S.n += n; S.b = this.queueEnd;
    let T = this.turns.get(this.turn);
    if (!T) { T = { chunks: [], n: 0, cut: null }; this.turns.set(this.turn, T); this.turns.delete(this.turn - 4); }
    T.chunks.push({ off: T.n, a: start, n, S }); T.n += n;
    this.analyze(S, false);
    this.person.setTalk(S);
    L.onTalk(S);
    if (L.onAudio) L.onAudio();
  }
  // 区間の声の、時刻 t（秒、絶対）の前後 15 ms の大きさ（dBFS）
  dbAt(S, t) {
    const i0 = Math.floor((t - 0.015 - S.a) * SR_OUT), i1 = Math.ceil((t + 0.015 - S.a) * SR_OUT);
    let sum = 0, cnt = 0, base = 0;
    for (const c of S.chunks) {
      const a = Math.max(i0, base), b = Math.min(i1, base + c.length);
      for (let i = a; i < b; i++) { const v = c[i - base]; sum += v * v; cnt++; }
      base += c.length;
      if (base >= i1) break;
    }
    return cnt ? 10 * Math.log10(sum / cnt + 1e-12) : -120;
  }
  // 区間の声の、時刻 t（秒、絶対）の母音（"aiueo" の 1 字）。前後 smooth 秒の 10 ms ごとの近さを足して、いちばん近いもの
  vowelAt(S, t, fin) {
    const p = this.vw.p, hs = p.hop / p.sr, sm = p.smooth ?? 0.02, x = t - S.a;
    const h0 = Math.max(0, Math.ceil((x - sm) / hs - 1e-9)), h1 = Math.floor((x + sm) / hs + 1e-9);
    const sum = new Float64Array(p.labels.length);
    let cnt = 0;
    for (let h = h0; h <= h1; h++) {
      const c = h * p.hop;
      if (c >= S.n) break;
      if (!S.ll[h]) {
        if (!fin && c + p.nfft / 2 > S.n) break;   // 窓の先の声がまだ届いていない
        S.ll[h] = this.vw.ll(S.pcm, S.n, c);
      }
      S.ll[h].forEach((v, i) => { sum[i] += v; });
      cnt++;
    }
    if (!cnt) return null;
    const bias = p.bias || [], sc = (i) => sum[i] / cnt + (bias[i] || 0);   // 平均の近さ ＋ 母音ごとの下駄（vowels.py の bias）
    let best = 0;
    for (let i = 1; i < sum.length; i++) if (sc(i) > sc(best)) best = i;
    return p.labels[best];
  }
  // 届いた声から、コマごとの口（閉じ X・半開き E・開き A。母音で選ぶときは A I U E O）と声の大きさの列を書く。fin: 区間が終わった（残りを全部書く）
  analyze(S, fin) {
    const fps = this.fps, P = this.person, lead = this.lead;
    const f0 = Math.floor(S.a * fps), endF = Math.ceil(S.b * fps) + lead;
    const recvEnd = S.a + S.n / SR_OUT;
    for (let f = S.done + 1; f < endF; f++) {
      const t = (f + 0.5) / fps + lead / fps;   // この時に見せる口 = 少し先の音
      if (!fin && t + this.need > recvEnd) break;
      const db = t + 0.015 <= S.a || t - 0.015 >= recvEnd ? -120 : this.dbAt(S, t);
      S.keys.set(f, db);
      if (this.vw) { const v = this.vowelAt(S, t, fin); if (v) S.vk.set(f, v); }
      S.done = f;
      const fl = Math.floor(t * fps);
      if (fl >= 0 && fl < P.frames) P.tracks.level[fl] = String(Math.round(clamp((db + 50) / 40, 0, 1) * 9));
    }
    // 句に分ける: 0.25 秒以上静かな所で区切り、句ごとに、いちばん大きい所を基準にする（書き出しの「台詞ごとの基準」と同じ働き。
    //   返事全体で 1 つの基準にすると、大きな声のあとの小さい声（うふふ など）の口が開かなかった）。
    //   まだ届いていない声もあるので、基準は届いた所までのいちばん大きい所（声は鳴らす速さより早く届くので、たいてい句の終わりまである）
    const fs = [...S.keys.keys()].sort((a, b) => a - b);
    const quiet = (f) => S.keys.get(f) < this.silDb, gapF = Math.round(0.25 * fps);
    const ph = new Array(fs.length);   // 句の番号
    const tops = [], starts = [];
    let cur = -1, run = 0;
    fs.forEach((f, i) => {
      if (quiet(f)) run++;
      else {
        if (cur < 0 || run >= gapF) { cur++; tops.push(-120); starts.push(f); }
        run = 0;
      }
      ph[i] = Math.max(0, cur);
      if (cur >= 0) tops[cur] = Math.max(tops[cur], S.keys.get(f));
    });
    // 開け閉め → flap（声が続く所で、2 コマごとに 1 段小さい口）→ 母音の形（開きならその母音、半開きなら一回り小さい口）
    //   → 口の寄せ（map。描いていない口を、描いた口に）→ hold コマに満たない口をまとめる
    const ks = fs.map((f, i) => {
      const p = ph[i], top = Math.max(tops[p] ?? -120, this.floorDb), rel = S.keys.get(f) - top;
      let k = rel > this.openDb ? "A" : rel > this.halfDb ? "E" : "X";
      if (this.flap && k !== "X" && Math.floor((f - (starts[p] ?? f0)) / this.flap) % 2 === 1) k = { A: "E", E: "X" }[k];
      if (this.vw && k !== "X" && S.vk.has(f)) { const V = S.vk.get(f).toUpperCase(); k = k === "A" ? V : SMALLER[V]; }
      return this.cmap[k] ?? k;
    });
    // 文字から取った口（届いた所まで。applyAlign）があるコマは、それにする。閉じ口（m b p っ ん）は短くても消さない
    const pin = new Array(ks.length).fill(false);
    if (S.ak) fs.forEach((f, i) => { const a = S.ak.get(f); if (a) { ks[i] = this.cmap[a.k] ?? a.k; pin[i] = a.pin; } });
    enforceHold(ks, this.hold, pin);
    // 声の出始め（0.12 秒以上静かな所のあと）。文ごとの気持ちを、文の声の出始めに寄せるのに使う（set_plan）
    const on = [];
    let q = 99;
    for (const f of fs) {
      if (quiet(f)) { q++; continue; }
      if (q >= 3) on.push({ t: (f + lead) / fps, p: Math.min(q, 99) / fps });   // p: その前の静かな長さ（秒）
      q = 0;
    }
    S.onsets = on;
    fs.forEach((f, i) => { if (f >= 0 && f < P.frames) P.speech[f] = ks[i]; });
  }
  finish() {
    this.turnOpen = false;
    if (this.seg) { this.seg.fin = true; this.analyze(this.seg, true); this.person.setTalk(this.seg); }
    this.turn++;
  }
  // 文字からの時刻取り（サーバーの {"type": "align"}）: 返事 m.turn の声の頭から m.trust 秒までの口を、音の時刻で決める。
  //   声の響きで決めた口より先に、閉じ口（ん・ま・ぱ・っ）が出る（ん・ま は一瞬でも、口が閉じるので目立つ）
  applyAlign(m) {
    const T = this.turns.get(m.turn);
    if (!T || !m.segs || !m.segs.length) return 0;
    const fps = this.fps, lead = this.lead, done = new Set();
    let n = 0;
    for (const c of T.chunks) {
      const f0 = Math.max(0, Math.floor((c.a - lead / fps) * fps) - 1), f1 = Math.ceil((c.a + c.n / SR_OUT) * fps) + 1;
      for (let f = f0; f <= f1; f++) {
        const t = (f + 0.5) / fps + lead / fps;   // この時に見せる口 = 少し先の音（analyze と同じ）
        if (t < c.a || t >= c.a + c.n / SR_OUT) continue;
        if (T.cut !== null && t >= T.cut) continue;
        const tau = (c.off + (t - c.a) * SR_OUT) / SR_OUT;
        if (tau > m.trust) continue;
        const k = alignKey(m.segs, tau, 0.5 / fps, m.trust);
        if (!k) continue;
        (c.S.ak = c.S.ak || new Map()).set(f, k);
        done.add(c.S);
        if (k.pin) n++;
      }
    }
    for (const S of done) { this.analyze(S, !!S.fin); this.person.setTalk(S); }
    return n;
  }
  // 話をさえぎられた: まだ鳴っていない声を止め、口を閉じる
  interrupt() {
    this.turnOpen = false;
    const now = this.live.now();
    const T = this.turns.get(this.turn);
    if (T) T.cut = now;
    this.turn++;
    for (const r of this.srcs) if (r.b > now) { try { r.src.stop(); } catch (e) { /* もう止まっている */ } }
    this.srcs = [];
    this.queueEnd = now;
    const S = this.seg;
    if (S && S.b > now) {
      S.b = Math.max(S.a, now);
      const P = this.person, from = Math.floor(now * this.fps) + 1;
      for (let f = from; f < Math.min(P.frames, from + 30 * this.fps); f++) P.speech[f] = null;
      for (const f of [...S.keys.keys()]) if (f >= from) S.keys.delete(f);
      P.setTalk(S);
    }
    this.seg = null;
  }
}
// 文字から取った音の時刻（[[始め, 終わり, 音], ...]）で、tau 秒の口。lipsync.py の mouth_keys と同じ決まり:
//   母音はその口。m・b・p・っ は閉じ口、ん と無声の母音（大文字）は N（描いていなければ閉じ口に寄せる）。無音は閉じ口。
//   ほかの子音は次の母音の口へ先回り。pin: 閉じ口（m b p っ ん）。短くても消さない
const VOW = { a: "A", i: "I", u: "U", e: "E", o: "O" };
const LIPS = new Set(["m", "my", "b", "by", "p", "py", "cl"]);
const QUIET = new Set(["pau", "sil"]);
// half（コマの半分の秒）を渡すと、コマの真ん中に入らない短い閉じ口（24 コマで 0.042 秒より短い ま など）を、
// 真ん中がいちばん近いコマで見せる（lim 秒より後の閉じ口は、まだ確かでないので見ない。lipsync.py と同じ）
export function alignKey(segs, tau, half = 0, lim = Infinity) {
  const close = (p) => (p === "N" ? { k: "N", pin: true } : LIPS.has(p) ? { k: "X", pin: true } : null);
  let j = -1;
  for (let i = 0; i < segs.length; i++) if (segs[i][0] <= tau && tau < segs[i][1]) { j = i; break; }
  if (j >= 0 && close(segs[j][2])) return close(segs[j][2]);
  if (half > 0) {
    for (const [s, e, q] of segs) {
      const mid = (s + e) / 2, c = close(q);
      if (c && mid <= lim && tau - half <= mid && mid < tau + half) return c;
    }
  }
  if (j < 0) return null;
  const p = segs[j][2];
  if (VOW[p]) return { k: VOW[p], pin: false };
  if (QUIET.has(p)) return { k: "X", pin: false };
  if ("AIUEO".includes(p)) return { k: "N", pin: false };
  for (let i = j + 1; i < segs.length; i++) {
    const q = segs[i][2];
    if (VOW[q]) return { k: VOW[q], pin: false };
    if (q === "N" || LIPS.has(q) || QUIET.has(q) || "AIUEO".includes(q)) return { k: "N", pin: false };
  }
  return { k: "X", pin: false };
}

// hold コマに満たない口を、長いほうの隣にまとめる（lipsync.py の enforce_hold と同じ）。
// pin（文字から取った閉じ口のコマ）があれば、先に閉じ口を、長いほうの隣のコマも閉じ口にして hold コマにする（短いので、まとめると消える。
//   2 コマの決まりで、0.03〜0.04 秒の ま が消えてしまう）。閉じ口はまとめない
export function enforceHold(keys, hold, pin) {
  const runsOf = () => {
    const runs = [];
    for (let i = 0; i < keys.length;) {
      let j = i;
      while (j < keys.length && keys[j] === keys[i]) j++;
      runs.push([i, j, keys[i]]);
      i = j;
    }
    return runs;
  };
  const pinned = (a, b) => { if (!pin) return false; for (let i = a; i < b; i++) if (pin[i]) return true; return false; };
  if (pin) {
    const stuck = new Set();
    for (let guard = 0; guard < 10000; guard++) {
      const runs = runsOf();
      const r = runs.findIndex(([a, b]) => b - a < hold && pinned(a, b) && !stuck.has(a));
      if (r < 0) break;
      const [a, b, k] = runs[r];
      const room = (q) => (runs[q] && !pinned(runs[q][0], runs[q][1]) ? runs[q][1] - runs[q][0] : -1);   // 閉じ口でない口の長さ
      const lenL = room(r - 1), lenR = room(r + 1), giveL = lenL === hold ? -1 : lenL, giveR = lenR === hold ? -1 : lenR;
      let f;
      if (giveL > 0 || giveR > 0) f = giveL >= giveR ? a - 1 : b;   // 長いほうの隣（同じなら前）の 1 コマを閉じ口に
      else {
        // 隣がちょうど hold コマなら、もらうと口が消える。隣を 1 コマずらして、向こうの長い口からもらう。なければ短いまま
        const farL = lenL === hold ? room(r - 2) : -1, farR = lenR === hold ? room(r + 2) : -1;
        if (Math.max(farL, farR) <= hold) { stuck.add(a); continue; }
        if (farL >= farR) { f = a - 1; keys[runs[r - 1][0] - 1] = runs[r - 1][2]; }
        else { f = b; keys[runs[r + 1][1]] = runs[r + 1][2]; }
      }
      keys[f] = k; pin[f] = true;
    }
  }
  for (let guard = 0; guard < 10000; guard++) {
    const runs = runsOf();
    const r = runs.findIndex(([a, b]) => b - a < hold && !pinned(a, b));
    if (r < 0 || runs.length < 2) return keys;
    const [a, b] = runs[r], cand = [runs[r - 1], runs[r + 1]].filter(Boolean);
    const best = cand.reduce((x, y) => (y[1] - y[0] > x[1] - x[0] ? y : x));
    for (let f = a; f < b; f++) keys[f] = best[2];
  }
  return keys;
}

// ---------- マイク: 16 kHz・16 bit にして、40 ms ずつ送る ----------
const MIC_WORKLET = `
class Mic extends AudioWorkletProcessor {
  constructor(o) { super(); this.ratio = sampleRate / ${SR_MIC}; this.pos = 0; this.buf = new Int16Array(640); this.n = 0; this.prev = 0; }
  process(inputs) {
    const x = inputs[0] && inputs[0][0];
    if (!x) return true;
    // 線でつないで 16 kHz に間引く
    let p = this.pos;
    while (p < x.length) {
      const i = Math.floor(p), u = p - i;
      const a = i === 0 ? this.prev : x[i - 1], b = x[i];
      const v = Math.max(-1, Math.min(1, a + (b - a) * u));
      this.buf[this.n++] = v * 32767;
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.buffer, [this.buf.buffer]); this.buf = new Int16Array(640); this.n = 0; }
      p += this.ratio;
    }
    this.pos = p - x.length;
    this.prev = x[x.length - 1];
    return true;
  }
}
registerProcessor("celkit-mic", Mic);`;

// ---------- 全体 ----------
export async function createLive({ scene, sheet, getJSON }) {
  const cfg = await getJSON("live.json");   // celkit/live.py が出す: 辞書・人・口の決め方
  const fps = sheet.fps, frames = sheet.frames;
  const M = cfg.moods;
  const ctx = new AudioContext();
  const out = ctx.createGain();
  out.connect(ctx.destination);
  const perf0 = performance.now();
  let ctxOff = null;
  const L = {
    ctx, out, cfg,
    now: () => (ctxOff === null ? (performance.now() - perf0) / 1000 : ctx.currentTime + ctxOff),
    ctxTime: (t) => t - (ctxOff ?? 0),
    onTalk: () => {},
  };
  const who = cfg.who;
  const people = {};
  for (const w of Object.keys(scene.cast || {})) {
    const P = new Person(w, scene.cast[w], M, fps, frames, cfg.lipsync || {});
    P.now = L.now;
    people[w] = P;
    sheet.tracks[w] = P.tracks;
    if (cfg.mood) P.addMood(0, cfg.mood, 1);
  }
  const P = people[who];
  if (!P) throw new Error(`live.json の who（${who}）が scene.json の cast にありません`);
  const SPK = new Speaker(L, P, { ...(cfg.lipsync || {}), voiceDelay: cfg.voiceDelay ?? 0 });

  // ---- 画面: 下の帯に操作、左上に記録 ----
  document.getElementById("ui").style.display = "none";
  document.body.insertAdjacentHTML("beforeend", `
<div id="live-ui">
  <button id="lv-start">▶ つなぐ</button>
  <button id="lv-mic" disabled>🎤 マイク 切</button>
  <input id="lv-text" type="text" placeholder="文字で話しかける（Enter で送る）" disabled>
  <button id="lv-log-btn">記録</button>
  <span id="lv-status">${cfg.fake ? "にせの声（Gemini につながない）" : cfg.model}</span>
</div>
<div id="lv-log" style="display:none"></div>
<style>
  #live-ui { position: fixed; left: 0; right: 0; bottom: 0; height: 46px; display: flex; gap: 8px; align-items: center; padding: 0 10px;
    background: #15151c; color: #ddd; font: 14px "Yu Gothic UI", sans-serif; z-index: 10; }
  #live-ui button { font: inherit; padding: 5px 12px; background: #2a2a36; color: #eee; border: 1px solid #444; border-radius: 4px; cursor: pointer; }
  #live-ui button:disabled { opacity: .45; cursor: default; }
  #live-ui button.on { background: #7a2b2b; }
  #lv-text { flex: 1; font: inherit; padding: 6px 8px; background: #101016; color: #eee; border: 1px solid #444; border-radius: 4px; }
  #lv-status { min-width: 220px; color: #aab; }
  #lv-log { position: fixed; left: 8px; top: 8px; width: 520px; max-height: 70vh; overflow: auto; background: rgba(10,10,16,.86);
    color: #dde; font: 12px/1.5 Consolas, "Yu Gothic UI", monospace; padding: 8px 10px; z-index: 11; border: 1px solid #333; }
  #lv-log .tool { color: #f2b544; } #lv-log .user { color: #7ec8f2; } #lv-log .err { color: #f66; }
</style>`);
  const $ = (id) => document.getElementById(id);
  const logEl = $("lv-log");
  const log = (cls, text) => {
    const d = document.createElement("div");
    d.className = cls;
    d.textContent = `${L.now().toFixed(2).padStart(7)}  ${text}`;
    logEl.appendChild(d);
    logEl.scrollTop = logEl.scrollHeight;
    if (cls === "err") console.error(text);
  };
  L.log = log;
  $("lv-log-btn").onclick = () => { logEl.style.display = logEl.style.display === "none" ? "block" : "none"; };
  const status = (s) => { $("lv-status").textContent = s; };

  // ---- 字幕: 1 回の返事ごとに 1 行（文字起こしが届くたびに足す。長くなったら、おしまいの 40 字ほどを見せる） ----
  let line = null, userText = "";
  const ensureLine = () => {
    if (!line) {
      const t = L.now();
      line = { who, start: t, end: t + 0.5, subtitle: "", full: "", i: sheet.lines.length, noAudio: true };
      sheet.lines.push(line);
    }
    return line;
  };
  L.onTalk = (S) => {
    const ln = ensureLine();
    if (ln.noAudio) { ln.start = S.a; ln.noAudio = false; }
    ln.end = Math.max(ln.end, S.b);
  };
  // 文字起こしも、命令と同じく「声の流れのどこで届いたか」の時刻を付けておき、その時刻が来た分だけ字幕に出す
  //   （文字は声より先に届くので、届いたまま出すと、まだ話していない文まで出た）。出すのは今話している文だけ（長ければおしまいの 30 字）
  const addText = (txt) => {
    const ln = ensureLine();
    ln.full += txt;
    const tp = SPK.streamPos();
    (ln.parts = ln.parts || []).push({ t: tp, s: txt });
    planOnText(ln, tp);
  };

  // ---- 文ごとの気持ちの予定（set_plan）: 1 文目は命令が届いた所で、2 文目からは、その文が話され始めた所で替える ----
  //   文の始まり = 文字起こしで、前の文の「。！？」のあとに字が届いた所（その字の「声の流れの位置」）。そこから少し前までにある
  //   声の出始め（静かな所のあと）に寄せ、planLead 秒前に替える（書き出しでも、気持ちは台詞の少し前に入れている）
  const clean = (x) => x.replace(/（[ぁ-ゖー]+）/g, "");
  const planLead = cfg.planLead ?? 0.25;
  let plan = null;
  // 顔を横へ向ける気持ち（照れ）は、向き終わってから turnHold 秒は見せる。次の文の気持ちは、それまで待たせる。
  //   例: 照れを付けた 1 文目「そうですか？」が 1.3 秒で終わり、1.4 秒後に 喜び へ替わると、
  //   顔が 14 度へ向いているのは（強さが強くても）0.3 秒だけになる
  const turnHold = cfg.turnHold ?? 1.0;
  const applyItem = (it, t, k, note) => {
    try {
      const K = P.addMood(t, it.mood, it.strength ?? 1);
      // 動きは気持ちと同じ時刻に入れる。0.1 秒あとにすると、そのあいだ気持ちの目が 2 コマ見え、閉じた目（てへっと・くすっと）の
      //   前に、開いた目がちらつく
      if (it.action) P.addAct(t, it.action, it.strength ?? 1);
      log("tool", `　文 ${k + 1}: ${it.mood}${it.action ? "＋" + it.action : ""} → ${t.toFixed(2)} 秒（${note}）${K.yawEnd ? `。顔が向き終わるのは ${K.yawEnd.toFixed(2)} 秒` : ""}`);
      mark({ type: "plan_item", k, mood: it.mood, action: it.action || "", strength: it.strength ?? 1, at: recAt(t), voice: recAt(t + planLead) });   // 録画の記録に（字幕と気持ちの札を合わせる）
      return K;
    } catch (e) { log("err", `文 ${k + 1} ${JSON.stringify(it)}: ${e.message}`); }
    return null;
  };
  const planOnText = (ln, tp) => {
    if (!plan) return;
    if (!plan.line) { plan.line = ln; plan.from = 0; }
    if (plan.line !== ln) return;
    const text = clean(ln.full).slice(plan.from);
    const sents = text.match(/[^。！？!?]*[。！？!?]+/g) || [];
    const done = sents.length, rest = text.slice(sents.join("").length);
    const started = done + (rest.trim() ? 1 : 0);
    for (let k = plan.next; k < Math.min(started, plan.items.length); k++) {
      plan.pending.push({ k, chars: sents.slice(0, k).join("").length });   // chars: 文 k の前にある字の数
    }
    plan.next = Math.max(plan.next, started);
    resolvePending(false);
  };
  // 文の始まりを決める（gemini-4-live で測って決めた）:
  //   文字起こしは声と時刻が合わない（0.1〜1.3 秒ずれ、語ごとの時刻は Live では使えない）。そこで、文の前にある字の数と話す速さ
  //   （1 秒に何字。返事ごとに測り直す）から文の始まりを見積もり、その近くの声の出始め（静かな所のあと）に寄せる。
  //   前の文の始まりから数え直す（返事の頭から数えると、文のあいだの間の分だけ見積もりが遅れていき、3 文目あたりから外れる）。
  //   文の区切りは静かな所が長いことが多いので、静かな所が長い出始めほど選ばれやすくする（点 = 見積もりとの差 × 0.7 − 静かな長さ）。
  //   本物の返事 96 本で、文の始まりの当たり（0.3 秒以内）は 113 文のうち 109。文を 3〜6 つつないだ声では 88% → 97%
  //   1 文目は、命令のあとの最初の声の出始め。見積もりの 1 秒あとまでの声が届くのを待つが、間に合わなくなりそうなら待たない
  const resolvePending = (fin) => {
    while (plan && plan.pending.length) {
      const { k, chars } = plan.pending[0];
      const ons = SPK.segs.slice(-4).flatMap((S) => S.onsets || []).sort((x, y) => x.t - y.t);
      let on = null, est;
      if (k === 0) {
        on = ons.find((o) => o.t >= plan.t0 - 0.2) || null;
        est = plan.t0;
        if (!on && !fin && SPK.queueEnd < plan.t0 + 5) return;
        if (on) plan.v0 = on.t;
      } else {
        if (plan.v0 === undefined && !fin) return;   // 1 文目の声がまだ
        est = plan.lastOn > -1e8 ? plan.lastOn + (chars - plan.lastChars) / rate : (plan.v0 ?? plan.t0) + chars / rate;
        const urgent = L.now() > est - planLead - 0.15;
        if (!fin && !urgent && SPK.queueEnd < est + 1.0) return;
        let best = Infinity;
        for (const o of ons) {
          // 声がまだそろわないうちに決めるときは、見積もりから遠い出始めは選ばない（本当の出始めは、これから届くことが多い）
          if (o.t <= plan.lastOn + 0.4 || Math.abs(o.t - est) > (!fin && SPK.queueEnd < est + 1.0 ? 0.45 : 1.6)) continue;
          const sc = 0.7 * Math.abs(o.t - est) - Math.min(o.p, 0.6);
          if (sc < best) { best = sc; on = o; }
        }
      }
      const want = on ? on.t - planLead : est - planLead, t = Math.max(want, plan.lastT + 0.3, plan.free);
      const K = applyItem(plan.items[k], t, k, (t > want + 0.05 && t === plan.free ? `前の気持ちの顔が向き終わって ${turnHold} 秒見せるまで待った。` : "") + (on ? `声の出始め ${on.t.toFixed(2)} 秒（その前の静かな所 ${on.p.toFixed(2)} 秒）の ${planLead} 秒前。見積もり ${est.toFixed(2)} 秒` : `声の出始めが見つからず、見積もり ${est.toFixed(2)} 秒から`));
      plan.lastOn = on ? on.t : est;
      plan.lastChars = chars;
      plan.lastT = t;
      plan.free = K && K.yawEnd ? K.yawEnd + turnHold : -1e9;
      plan.pending.shift();
    }
  };
  // 話す速さ（1 秒に何字。読みがなと句読点も数える）。返事が終わるたびに、その返事で測り直す
  let rate = cfg.rate ?? 5.5;
  const measureRate = (ln) => {
    // この返事の声の長さ。声が途中で途切れると区間（segs）が分かれるので、返事ごとの声（turns）を全部足す
    //   （前は最後の区間だけで測っていて、途切れると 5 字/秒 が 11 字/秒 になり、次の返事の見積もりが外れた）
    const T = SPK.turns.get(SPK.turn - 1);
    if (!ln || !T) return;
    const n = clean(ln.full).length, d = T.chunks.reduce((s, c) => s + Math.max(0, Math.min(c.n / SR_OUT, T.cut === null ? 1e9 : T.cut - c.a)), 0);
    if (d > 2 && n > 8) { rate = 0.5 * rate + 0.5 * clamp(n / d, 3, 9); log("", `話す速さ: この返事 ${(n / d).toFixed(1)} 字/秒 → 次は ${rate.toFixed(1)} 字/秒で見積もる`); }
  };
  L.onAudio = () => resolvePending(false);
  const onPlan = (args) => {
    const items = (args.sentences || []).filter((x) => x && x.mood);
    if (!items.length) throw new Error("sentences が空です");
    const te = SPK.streamPos();
    // 強さも出す（照れで顔が向かなかったとき、弱い強さのせいかを記録から分かるように）
    const sg = (x) => (x.strength !== undefined ? `(${x.strength})` : "");
    log("tool", `set_plan ${items.length} 文: ${items.map((x) => x.mood + sg(x) + (x.action ? "＋" + x.action : "")).join(" → ")}`);
    plan = { items, next: 1, line: line || null, from: line ? clean(line.full).length : 0, t0: te, lastOn: -1e9, lastT: -1e9, free: -1e9, pending: [{ k: 0, chars: 0 }] };
    resolvePending(false);
  };
  const showSubs = (t) => {
    for (let i = sheet.lines.length - 1; i >= Math.max(0, sheet.lines.length - 3); i--) {
      const ln = sheet.lines[i];
      if (!ln.parts) continue;
      // 文字起こしに付く読みがな（本当（ほんとう）に）は外す
      const seen = ln.parts.filter((p) => p.t <= t + 0.05).map((p) => p.s).join("").replace(/（[ぁ-ゖー]+）/g, "");
      const sents = seen.match(/[^。！？!?]*[。！？!?]+|[^。！？!?]+$/g) || [];
      let s = (sents[sents.length - 1] || "").trim();
      if (s.length > 30) s = "…" + s.slice(-30);
      ln.subtitle = s;
    }
  };
  const endTurn = (why) => {
    if (userText) { log("user", "聞こえた: " + userText); userText = ""; }
    if (line && line.full) log("", `${cfg.name || who}: ${line.full.replace(/（[ぁ-ゖー]+）/g, "")}${why ? "（" + why + "）" : ""}`);
    else log("", `（返事の番が終わった。声なし${why ? "・" + why : ""}）`);
    resolvePending(true);
    measureRate(line);
    if (plan && plan.next < plan.items.length) log("err", `予定の ${plan.items.length} 文のうち、話したのは ${plan.next} 文（残りは使わない）`);
    const free = plan ? plan.free : -1e9;   // 向いた顔を見せ終わる時刻（ふだんの顔に戻すのも、それまで待つ）
    plan = null;
    line = null;
    // 話し終わったら、ふだんの顔に戻す。
    //   声が鳴り終わってから rest.after 秒たったら戻す。それまでに次の返事（命令や声）が来たら、戻さない
    restAt = Math.max(SPK.queueEnd, L.now(), free - restAfter) + restAfter;
  };
  const restMood = (cfg.rest || {}).mood ?? cfg.mood ?? "ふつう", restAfter = (cfg.rest || {}).after ?? 0.8;
  let restAt = null;
  const restCheck = (t) => {
    if (restAt === null || t < restAt) return;
    restAt = null;
    try { P.addMood(t + 0.15, restMood, 1); log("", `（話し終わったので、${restMood} に戻した）`); } catch (e) { log("err", e.message); }
  };

  // ---- サーバーとのつなぎ ----
  let ws = null, micOn = false, micNode = null;

  // ---- 声のファイルをマイクの代わりに流す・録画する（ElevenLabs などで作った声を、マイクの代わりに入れる）----
  //   デモ動画や見直し用。コンソールから:
  //     await celkitLive.script.run([{ url: "/live/friend_voice/line1.mp3", text: "おはよー" }, ...])
  //       … 1 本ずつ流し、返事が鳴り終わるのを待って次へ（/live/ はライブのフォルダ）
  //     celkitLive.rec.start() … await celkitLive.rec.stop("名前")
  //       … 画面（#gl）と声を webm にして、ライブのフォルダの rec/ に残す（サーバーの /rec）。何がいつ起きたかを同じ名前の .json に
  //   話しかける側の声は fx から鳴らす（口パクを決める声の流れ out には入れない）。Gemini へはマイクと同じ形（16 bit・16 kHz）で送る
  const fx = ctx.createGain();
  fx.connect(ctx.destination);
  let fileMic = null, recNow = null, replyMarked = false, turnWaiters = [];
  const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
  const mark = (o) => { if (recNow) recNow.events.push({ t: +(L.now() - recNow.t0).toFixed(3), ...o }); };
  const recAt = (t) => +(t - (recNow ? recNow.t0 : 0)).toFixed(3);
  const turnDone = (why) => { const w = turnWaiters; turnWaiters = []; w.forEach((r) => r(why)); };
  let workletP = null;
  const loadMicWorklet = () => workletP || (workletP = ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([MIC_WORKLET], { type: "text/javascript" }))));
  const send = (o) => { if (ws && ws.readyState === 1) ws.send(typeof o === "string" || o instanceof ArrayBuffer ? o : JSON.stringify(o)); };
  const onTool = (name, args) => {
    if (name === "remember") { log("tool", `覚えた: ${args.text || ""}`); return; }   // 覚えたこと（サーバーが memory.json に書く）
    restAt = null;   // 次の返事が始まった: ふだんの顔に戻さない
    const te = SPK.streamPos(), now = L.now();
    try {
      if (name === "set_plan") { onPlan(args); return; }
      if (name === "set_mood") P.addMood(te, args.mood, args.strength ?? 1);
      else if (name === "do_action") P.addAct(te, args.action, args.strength ?? 1);
      else throw new Error("知らない命令です: " + name);
      log("tool", `${name} ${JSON.stringify(args)} → ${te.toFixed(2)} 秒に入れる（届いてから ${(te - now).toFixed(2)} 秒後）`);
      mark({ type: "tool", name, args, at: recAt(te) });
    } catch (e) {
      log("err", `${name} ${JSON.stringify(args)}: ${e.message}`);
    }
  };
  $("lv-start").onclick = async () => {
    if (ws) { ws.close(); return; }
    await ctx.resume();
    if (ctxOff === null) ctxOff = (performance.now() - perf0) / 1000 - ctx.currentTime;
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.binaryType = "arraybuffer";
    status("つないでいます…");
    ws.onopen = () => send({ type: "start" });
    ws.onclose = () => {
      ws = null; status("切れました"); $("lv-start").textContent = "▶ つなぐ";
      $("lv-mic").disabled = true; $("lv-text").disabled = true;
      if (micOn) $("lv-mic").click();
    };
    ws.onmessage = (ev) => {
      if (ev.data instanceof ArrayBuffer) {
        restAt = null;
        if (!replyMarked) { replyMarked = true; mark({ type: "reply_audio", at: recAt(Math.max(SPK.streamPos(), L.now())) }); }
        SPK.push(ev.data);
        return;
      }
      const m = JSON.parse(ev.data);
      if (m.type === "ready") {
        status(m.text || "つながりました"); $("lv-start").textContent = "■ 切る";
        $("lv-mic").disabled = false; $("lv-text").disabled = false; $("lv-text").focus();
        log("", "つながりました: " + (m.text || ""));
      } else if (m.type === "tool") onTool(m.name, m.args || {});
      else if (m.type === "transcript") {
        if (m.role === "model") {
          if (userText) { log("user", "聞こえた: " + userText); userText = ""; }
          addText(m.text);
          mark({ type: "model_text", text: m.text });
          if (m.offsets) log("", "語の時刻: " + m.offsets);
        } else { userText += m.text; mark({ type: "heard", text: m.text }); }
      } else if (m.type === "transcript_fix") {
        // 返事の声を whisper で聞き直して、文字起こしで抜けた字を足した（サーバーの relisten）
        log("", `聞き直し: 返事 ${m.turn + 1} に「${(m.adds || []).map((a) => a.add).join("」「")}」を足した（${(m.adds || []).map((a) => a.near).join("、")}）→ ${m.text}`);
        mark({ type: "model_text_fix", turn: m.turn, text: m.text, was: m.was, adds: m.adds });
      } else if (m.type === "align") {
        const n = SPK.applyAlign(m);
        if (m.final) log("", `口の時刻取り（文字から）: 返事 ${m.turn + 1}、閉じ口のコマ ${n}（${m.trust.toFixed(2)} 秒まで・${m.ms} ms）`);
      } else if (m.type === "interrupted") { SPK.interrupt(); mark({ type: "interrupted" }); endTurn("さえぎられた"); replyMarked = false; turnDone("interrupted"); }
      else if (m.type === "turn_complete") { SPK.finish(); mark({ type: "turn_complete", audio_end: recAt(SPK.queueEnd) }); endTurn(""); replyMarked = false; turnDone("turn_complete"); }
      else if (m.type === "status") status(m.text);
      else if (m.type === "error") { log("err", m.text); status("エラー: " + m.text); }
      else if (m.type === "info") log("", m.text);
    };
  };
  $("lv-text").onkeydown = (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    const v = e.target.value.trim();
    if (!v) return;
    send({ type: "text", text: v });
    log("user", "送った: " + v);
    e.target.value = "";
  };
  $("lv-mic").onclick = async () => {
    const b = $("lv-mic");
    if (micOn) {
      micOn = false; b.classList.remove("on"); b.textContent = "🎤 マイク 切";
      if (micNode) { micNode.port.onmessage = null; micNode.disconnect(); micNode.stream.getTracks().forEach((x) => x.stop()); micNode = null; }
      send({ type: "mic_end" });
      return;
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    await loadMicWorklet();
    const srcNode = ctx.createMediaStreamSource(stream);
    micNode = new AudioWorkletNode(ctx, "celkit-mic");
    micNode.stream = stream;
    micNode.port.onmessage = (e) => { if (micOn) send(e.data); };
    srcNode.connect(micNode);   // 鳴らさない（destination にはつながない）
    micOn = true; b.classList.add("on"); b.textContent = "🎤 マイク 入";
  };

  const say = async (url, text = "") => {
    if (!ws || ws.readyState !== 1) throw new Error("先に「つなぐ」を押してください");
    await loadMicWorklet();
    if (!fileMic) { fileMic = new AudioWorkletNode(ctx, "celkit-mic"); fileMic.port.onmessage = (e) => send(e.data); }
    const buf = await ctx.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(fileMic); src.connect(fx);
    log("user", `声のファイル: ${text || url}（${buf.duration.toFixed(2)} 秒）`);
    const ended = new Promise((r) => (src.onended = r));
    mark({ type: "say", url, text, dur: +buf.duration.toFixed(3) });
    src.start();
    await ended;
    src.disconnect();
    // 話し終わりの無音を 0.6 秒送ってから、話し終わりを知らせる（マイクを切ったときと同じ）
    for (let i = 0; i < 6; i++) { send(new Int16Array(1600).buffer); await sleep(0.1); }
    send({ type: "mic_end" });
    mark({ type: "say_end" });
  };
  // 返事の番が終わり（turn_complete・さえぎられた）、その声が鳴り終わるまで待つ
  const waitReply = (timeout = 30) => new Promise((resolve) => {
    let done = false;
    const fin = async (why) => {
      if (done) return;
      done = true;
      while (L.now() < SPK.queueEnd) await sleep(0.05);
      resolve(why);
    };
    turnWaiters.push(fin);
    setTimeout(() => { if (!done) { log("err", `返事の終わりが ${timeout} 秒来なかった`); fin("timeout"); } }, timeout * 1000);
  });
  const script = {
    say, waitReply,
    async run(items, { gap = 0.8, first = 1.0 } = {}) {
      await sleep(first);
      for (const it of items) {
        const w = waitReply();
        await say(it.url, it.text);
        mark({ type: "reply_end", why: await w });
        await sleep(gap);
      }
      log("", `台本を流し終えた（${items.length} 本）`);
    },
  };
  const rec = {
    start({ fps = 60, bps = 24e6 } = {}) {
      if (recNow) throw new Error("録画中です");
      const cv = document.getElementById("gl");
      const dest = ctx.createMediaStreamDestination();
      out.connect(dest); fx.connect(dest);
      const ms = new MediaStream([...cv.captureStream(fps).getVideoTracks(), ...dest.stream.getAudioTracks()]);
      const mime = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m));
      const mr = new MediaRecorder(ms, { mimeType: mime, videoBitsPerSecond: bps, audioBitsPerSecond: 192000 });
      const chunks = [];
      mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      recNow = { mr, chunks, dest, mime, t0: L.now(), wall: new Date().toISOString(), size: [cv.width, cv.height], events: [] };
      mr.start(1000);
      log("", `録画を始めた（${cv.width}×${cv.height}・${mime}）`);
    },
    async stop(name) {
      if (!recNow) throw new Error("録画していません");
      const R = recNow;
      const stopped = new Promise((r) => (R.mr.onstop = r));
      R.mr.stop();
      await stopped;
      const dur = +(L.now() - R.t0).toFixed(3);
      recNow = null;
      out.disconnect(R.dest); fx.disconnect(R.dest);
      const base = (name || "live_" + R.wall.replace(/[-:T]/g, "").slice(0, 14)).replace(/[^\w.-]/g, "_");
      const blob = new Blob(R.chunks, { type: R.mime });
      const post = async (fn, body) => {
        const r = await fetch(`/rec?name=${encodeURIComponent(fn)}`, { method: "POST", body });
        if (!r.ok) throw new Error(`${fn}: ${r.status} ${await r.text()}`);
        return r.text();
      };
      const a = await post(base + ".webm", blob);
      const b = await post(base + ".json", JSON.stringify({ wall: R.wall, size: R.size, mime: R.mime, dur, events: R.events }, null, 1));
      log("", `録画を残した: ${a}（${(blob.size / 1e6).toFixed(1)} MB）`);
      return { webm: a, json: b, mb: +(blob.size / 1e6).toFixed(1), dur };
    },
  };

  const api = {
    people,
    script,
    rec,
    // 撮影台の骨（sheet: "人.骨"）が読む値と、髪をはじく時の表
    bone: (w, n) => (people[w] ? people[w].boneAt(n) : {}),
    kicks: (w) => (people[w] ? people[w].kicks : []),
    now: L.now,
    // 毎コマ: 先のコマを書き足す
    tick(t) {
      const f = Math.ceil((t + AHEAD) * fps);
      for (const p of Object.values(people)) if (p.filled < f) p.fill(p.filled, f);
      showSubs(t);
      if (L.onAudio) L.onAudio();   // 文ごとの予定で、待っていて間に合わなくなりそうな文を決める
      restCheck(t);
    },
    // 見直し用（コンソールから）: 気持ちと動きを手で入れる
    test: { mood: (name, a = 1, dt = 0.2) => P.addMood(L.now() + dt, name, a), act: (name, a = 1, dt = 0.2) => P.addAct(L.now() + dt, name, a) },
  };
  window.celkitLive = api;   // 見直し用（コンソールから celkitLive.test.mood("照れ") など）
  return api;
}
