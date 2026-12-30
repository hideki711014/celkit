// celkit 撮影台: 場面フォルダ（scene.json・art/cels・build）を読んで、
// セルを本当に前後の距離をとって並べ、カメラで撮る。
//   ?scene=../scene/   場面フォルダ（python -m celkit play・render が /scene/ に場面のフォルダを出す。/scenes/<名前>/ は場面をまとめたフォルダの中）
//   &view=making                 scene.views の別の撮り方
//   &mode=render                 書き出し用（UI なし・stage.seek(t) で 1 コマずつ）
import * as THREE from "three";

window.notice();   // 部品を読めたので、「読んでいます」の知らせ（index.html）を消す

const Q = new URLSearchParams(location.search);
// 場面の名前に + # % や日本語があっても読めるよう、区切りごとに URL の形に直す
const BASE = (Q.get("scene") || "../scene/").replace(/\/?$/, "/").split("/").map((s) => (s === ".." || s === "." ? s : encodeURIComponent(s))).join("/");
const RENDER = Q.get("mode") === "render";
if (RENDER) document.body.classList.add("render");
// &mode=live … その場で動かす（python -m celkit live。Gemini Live の声と命令で顔と体を動かす。player/live.js）
const LIVE = Q.get("mode") === "live";
// &check=1 … 部品を調べる（python -m celkit chara check）。骨の値と見せる絵を外から決め、部品の番号を色にして描く口を出す（window.stage.check）。
//   ふつうの描き方は変えない（check がなければ、その口は何もしない）
const CHECK = !!Q.get("check");

// 先に作っておく物がないとき、どのコマンドで作るか（play で開いたときは、ここの文が画面に出る）
const MADE_BY = { "art/cels/": "art", "build/timesheet.json": "voice と lipsync", "art/lights/": "lights" };
const getJSON = (p) => fetch(BASE + p).then((r) => {
  const by = Object.keys(MADE_BY).find((k) => p.startsWith(k));
  if (!r.ok) throw new Error(r.status === 404 && by ? `${p} がありません。先に python -m celkit の ${MADE_BY[by]} を動かしてください` : p + " " + r.status);
  return r.text();
}).then(parseJSON);
// scene.json には // の説明を書いてもよい（celkit/util.py の strip_comments と同じ決まり。文字列の中の // は残す）
function parseJSON(text) {
  try { return JSON.parse(text); } catch (e) { return JSON.parse(text.replace(/("(?:\\.|[^"\\\n])*")|\/\/[^\n]*/g, (m, s) => s || "")); }
}

// ---------- 時刻の書き方: 12.5 / "L3" / "L3.end" / "L3.end+0.4" / "end-1" / scene.times の名前（"T1+0.2"） ----------
function makeTime(lines, duration, names = {}) {   // scene.py の make_time と同じ決まり・同じ文
  const read = (e, seen) => {
    if (typeof e === "number") return e;
    const s = typeof e === "string" ? e.trim() : "?", m = s.match(/^(?:L(\d+)(?:\.(start|end))?|(end)|([A-Za-z_]\w*))?\s*(?:([+-])\s*(\d+(?:\.\d*)?|\.\d+))?$/);
    if (/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(s)) return +s;
    if (!m) throw new Error(`時刻が読めません: ${JSON.stringify(e ?? null)}（書き方は、3.5・"L0.start"・"L0.end+0.3"・"end-2" か、times の名前です）`);
    let t = 0;
    if (m[1] !== undefined) {
      const L = lines[+m[1]];
      if (!L) throw new Error(`時刻 ${s} の台詞がありません（台詞は ${lines.length} 本で、L0 から数えます）`);
      t = m[2] === "end" ? L.end : L.start;
    }
    else if (m[3]) t = duration;
    else if (m[4]) {
      if (names[m[4]] === undefined) throw new Error("時刻の名前がありません: " + m[4]);
      if (seen.includes(m[4])) throw new Error(`times の ${m[4]} が、自分の時刻をもとにしています`);
      t = read(names[m[4]], [...seen, m[4]]);
    }
    if (m[5]) t += (m[5] === "-" ? -1 : 1) * parseFloat(m[6]);
    return t;
  };
  return (e) => read(e, []);
}

// ---------- なめらかさ ----------
const EASE = {
  linear: (x) => x,
  in: (x) => x * x * x,
  out: (x) => 1 - Math.pow(1 - x, 3),
  inOut: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  step: () => 0,
};

// keys: [{t, v, ease}] を t で引く（ease は前のキーからこのキーへの区間）
function sample(keys, t) {
  if (!keys.length) return undefined;
  if (t <= keys[0].t) return keys[0].v;
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1], b = keys[i];
    if (t < b.t) {
      if (b.ease === "step") return a.v;
      const x = (t - a.t) / Math.max(1e-6, b.t - a.t);
      return a.v + (b.v - a.v) * (EASE[b.ease || "inOut"] || EASE.inOut)(x);
    }
  }
  return keys[keys.length - 1].v;
}

// 書きまちがいの点検（scene.py の check と同じ決まり・同じ文）。書きまちがいの数は、知らせのないまま層や画面を消してしまう
const unset = (v) => v == null || v === false;   // 書いていないのと同じ
const isMap = (v) => typeof v === "object" && v !== null && !Array.isArray(v), isText = (v) => typeof v === "string" && v !== "";
function need(ok, m, v) {
  if (!ok || typeof v === "string") throw new Error(`${m}で書いてください（いまは ${JSON.stringify(v ?? null)}）`);
}

// キーの並び [[時刻, 値, ease], ...] → [{t, v, ease}]。数 1 つなら、ずっとその値。書いていなければ null
function toKeys(a, where, T = (t) => t) {
  if (a == null || (Array.isArray(a) && !a.length)) return null;
  if (typeof a === "number") return [{ t: 0, v: a }];
  if (!Array.isArray(a) || !a.every((k) => Array.isArray(k) && typeof k[1] === "number"))
    throw new Error(`${where} は、[[時刻, 値], ...] の並びか、数 1 つで書いてください（いまは ${JSON.stringify(a)}）`);
  return a.map(([t, v, e]) => ({ t: T(t), v, ease: e })).sort((a, b) => a.t - b.t);
}

// 速さのキーから「時刻 t までに進んだ量」を引く関数を作る（細かく足し合わせた表を引く）
function distTable(keys, dt = 1 / 240) {
  const tEnd = keys[keys.length - 1].t + 1, n = Math.ceil(tEnd / dt) + 1, cum = new Float64Array(n + 1);
  for (let i = 0; i < n; i++) cum[i + 1] = cum[i] + sample(keys, (i + 0.5) * dt) * dt;
  const last = keys[keys.length - 1].v;
  return (t) => {
    if (t <= 0) return t * keys[0].v;
    const x = t / dt, i = Math.floor(x);
    if (i >= n) return cum[n] + (t - n * dt) * last;
    return cum[i] + (cum[i + 1] - cum[i]) * (x - i);
  };
}

// 決まった乱数（同じ種なら毎回同じ）
function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

// ---------- 画像 ----------
function loadImage(src) {
  return new Promise((ok, ng) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => ng(new Error(`絵が読めません: ${src}`)); im.src = src; });
}
function texFromCanvas(c) { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; }
function imageToCanvas(im, blur = 0) {
  const pad = Math.ceil(blur * 3);
  const c = document.createElement("canvas");
  c.width = im.width + pad * 2; c.height = im.height + pad * 2;
  const g = c.getContext("2d");
  if (blur) g.filter = `blur(${blur}px)`;
  g.drawImage(im, pad, pad);
  return { canvas: c, pad };
}
function textCanvas(p) {
  const [w, h] = p.size;
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d");
  g.fillStyle = p.color || "#111"; g.textAlign = "center"; g.textBaseline = "middle";
  g.font = p.font || `900 ${Math.round(h * 0.7)}px "Yu Mincho", "Hiragino Mincho ProN", serif`;
  if (p.letterSpacing) g.letterSpacing = p.letterSpacing;
  g.fillText(p.text, w / 2, h / 2 + (p.dy || 0));
  return c;
}
function radialCanvas(size = 256) {
  const c = document.createElement("canvas"); c.width = c.height = size;
  const g = c.getContext("2d");
  const gr = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.12, "rgba(255,255,250,0.95)");
  gr.addColorStop(0.35, "rgba(220,235,255,0.35)"); gr.addColorStop(1, "rgba(200,220,255,0)");
  g.fillStyle = gr; g.fillRect(0, 0, size, size);
  // 十字の光（透過光っぽく）
  g.globalCompositeOperation = "lighter";
  for (const [w, h] of [[size, size * 0.03], [size * 0.03, size]]) {
    const lg = g.createLinearGradient(0, 0, w > h ? size : 0, w > h ? 0 : size);
    lg.addColorStop(0, "rgba(255,255,255,0)"); lg.addColorStop(0.5, "rgba(255,255,255,0.8)"); lg.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = lg; g.fillRect((size - w) / 2, (size - h) / 2, w, h);
  }
  return c;
}

async function main() {
  const scene = await getJSON("scene.json");
  const index = await getJSON("art/cels/index.json");
  const sheet = await getJSON("build/timesheet.json");
  // その場で動かすとき: タイムシートの顔の列と骨（sheet: "人.骨"）は、届いた声と命令から live.js が先書きする
  const LIVE_ENGINE = LIVE ? await (await import("./live.js")).createLive({ scene, sheet, getJSON }) : null;
  // 部品を調べるときの骨の値と見せる絵（window.stage.check.pose で決める。null ならタイムシートどおり）
  let checkPose = null;
  for (const k of ["views", "times", "cast"]) need(unset(scene[k]) || isMap(scene[k]), `${k} は、名前を付けた { } の形`, scene[k]);
  for (const [n, v] of Object.entries(scene.views || {})) need(unset(v) || isMap(v), `views の ${n} は、{ } の形`, v);
  const view = Object.assign({}, scene, (scene.views || {})[Q.get("view") || ""] || {});
  // alpha: 背景を抜いて撮る（解説動画のナレーション役など、ほかの映像に重ねる人物）。
  //   周辺の暗さ（vignette）と粒子（grain）は付けない（抜いた所に色が乗るので。重ねた先で付ける）。celkit render は透明つきの .mov に書く
  const ALPHA = !!view.alpha;
  // ほかの言葉の版: view の lang（例 "en"）があれば、台詞の text_en / subtitle_en、cast の name_en、層の label_en を使う。
  // 声はそのまま（字幕だけ替える）。心の声（inner）は ( ) でくくる
  const LANG = view.lang || null;
  const trText = (obj, key) => (LANG && obj && obj[key + "_" + LANG] !== undefined ? obj[key + "_" + LANG] : obj?.[key]);
  const [W, H] = scene.size || [1920, 1080];
  const fps = sheet.fps, baseDur = sheet.duration;   // baseDur: 本編の長さ（"end"）。after の説明はそのあとに足す
  const T = makeTime(sheet.lines, baseDur, scene.times || {});
  // 元の絵の 1px → 出力の px。frameFit: "height" なら、絵の高さを画面に合わせる（横長の大きい背景を、振って見せるとき）
  // view: 紙（index.frame）のうち、撮る枠 [x, y, 幅, 高さ]（art.json の view）。原画と同じに紙を撮る枠より大きく描いておくと、
  //   頭が下がる・体が上がるなどで紙のふちの近くが画面に入っても、絵が切れない。ないときは紙の全部を撮る
  const VB = index.view || [0, 0, index.frame[0], index.frame[1]];
  const S = scene.frameFit === "height" ? H / VB[3] : W / VB[2];
  const OX = scene.frameFit ? W / 2 - (VB[0] + VB[2] / 2) * S : -VB[0] * S, OY = scene.frameFit ? H / 2 - (VB[1] + VB[3] / 2) * S : -VB[1] * S;   // 撮る枠の真ん中を画面の真ん中に
  const fov = scene.fov || 30;
  if (!unset(scene.focusDepth)) need(typeof scene.focusDepth === "number" && scene.focusDepth > 0, "focusDepth は、0 より大きい数", scene.focusDepth);
  const focus = scene.focusDepth || 8;   // カメラの pan・zoom を測る面の距離
  const kAt = (d) => (2 * d * Math.tan((fov * Math.PI) / 360)) / H; // 出力 1px → その距離での世界の長さ

  // ---------- 描画の用意 ----------
  const frameEl = document.getElementById("frame");
  frameEl.style.width = W + "px"; frameEl.style.height = H + "px";
  const glc = document.getElementById("gl");
  const renderer = new THREE.WebGLRenderer({ canvas: glc, antialias: true, preserveDrawingBuffer: true, alpha: ALPHA });
  if (ALPHA) {
    renderer.setClearColor(0x000000, 0);
    frameEl.style.background = "transparent";
    document.documentElement.style.background = document.body.style.background = "transparent";
  }
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const world = new THREE.Scene();
  world.background = ALPHA ? null : new THREE.Color(scene.backdrop || "#07070a");
  const camera = new THREE.PerspectiveCamera(fov, W / H, 0.05, 500);

  // ---------- 層（セル）を並べる ----------
  const layers = [];
  const partTex = {};   // "mouth" → {X: tex, A: tex, ...}
  const partTexByPose = {};   // "mouth" → {"hikari_point": {X: tex, ...}}（ポーズごとに肌を取り直した口）
  const loadSet = async (files) => {
    const set = {};
    for (const [k, f] of Object.entries(files)) {
      const im = await loadImage(BASE + "art/" + f);
      set[k] = { tex: texFromCanvas(imageToCanvas(im).canvas), w: im.width, h: im.height };
    }
    return set;
  };
  const partCut = {};   // "hikari_mouth" → {A: tex, ...}（下の絵を削る所。art.json の faces の cut）
  for (const [name, p] of Object.entries(index.parts || {})) {
    partTex[name] = await loadSet(p.files);
    if (p.cuts) partCut[name] = await loadSet(p.cuts);
    if (p.byPose) {
      partTexByPose[name] = {};
      for (const [cel, files] of Object.entries(p.byPose)) partTexByPose[name][cel] = await loadSet(files);
    }
  }

  // ---------- 光と影（lighting）: 指定した層の色に、暗さ・色み・流れる帯をかける ----------
  const LS = view.lighting || null;
  const litIds = new Set(LS ? LS.layers : []);
  const hex = (c) => new THREE.Color(c || "#ffffff");
  const LU = {
    uRes: { value: new THREE.Vector2(W, H) }, uDark: { value: 0 }, uTint: { value: hex(LS && LS.tint) }, uTintAmt: { value: 0 },
    uBand: { value: [0, 1, 2].map(() => new THREE.Vector4(1000, 0, 0, 0)) },     // period, width, offset, strength
    uBandCol: { value: [0, 1, 2].map(() => new THREE.Vector3(1, 1, 1)) },
    uBandExt: { value: [0, 1, 2].map(() => new THREE.Vector3(0, 40, 0)) },      // mode(0=影 1=足す光 2=照らす光), soft, slant
    uBandAmb: { value: [0, 0, 0] },                                               // 帯が窓の前を通るときの、全体の明るさの揺れ
    uBend: { value: (LS && LS.bend) || 0 },
  };
  const LIT_GLSL = `
    uniform vec2 uRes; uniform float uDark; uniform vec3 uTint; uniform float uTintAmt;
    uniform vec4 uBand[3]; uniform vec3 uBandCol[3]; uniform vec3 uBandExt[3]; uniform float uBandAmb[3]; uniform float uBend;
    uniform float uShift; uniform sampler2D uHMap; uniform float uHUse; uniform float uHConst;
  `;
  const LIT_APPLY = `
    {
      vec2 sp = gl_FragCoord.xy;
      // 帯の当たる位置を、層の奥行き（uShift）と、形のふくらみ（ふちから内側ほど高い）でずらす → 帯が体に沿って曲がる
      float hgt = uHUse > 0.5 ? texture2D(uHMap, vMapUv).a : uHConst;
      float shift = uShift + hgt * uBend;
      outgoingLight *= mix(vec3(1.0), uTint, uTintAmt);
      vec3 lightMul = vec3(1.0); vec3 addLight = vec3(0.0);
      for (int i = 0; i < 3; i++) {
        if (uBand[i].w <= 0.0 && uBandAmb[i] <= 0.0) continue;
        float x = sp.x + (uRes.y - sp.y) * uBandExt[i].z + shift;
        float ph = mod(x - uBand[i].z, uBand[i].x);
        float d = min(ph, uBand[i].x - ph);
        float b = 1.0 - smoothstep(uBand[i].y * 0.5, uBand[i].y * 0.5 + uBandExt[i].y, d);
        float a = b * uBand[i].w + uBandAmb[i];
        if (uBandExt[i].x < 0.5) outgoingLight *= mix(vec3(1.0), uBandCol[i], clamp(a, 0.0, 1.0));
        else if (uBandExt[i].x < 1.5) addLight += uBandCol[i] * a * diffuseColor.a;
        else lightMul += uBandCol[i] * a;
      }
      outgoingLight *= (1.0 - uDark);
      outgoingLight = outgoingLight * lightMul + addLight;
    }
  `;
  // 部品で下の絵を削る（横顔の口を開けると、くちびるの所が欠けて、あごが下がる）: 部品の範囲（uCutRect、下の絵の uv）で、削りの絵のアルファだけ透かす
  const CUT_GLSL = `
    uniform sampler2D uCutTex; uniform vec4 uCutRect; uniform float uCutOn;
  `;
  const CUT_APPLY = `
    if (uCutOn > 0.5) {
      vec2 cq = (vMapUv - uCutRect.xy) / uCutRect.zw;
      if (cq.x >= 0.0 && cq.x <= 1.0 && cq.y >= 0.0 && cq.y <= 1.0) diffuseColor.a *= 1.0 - texture2D(uCutTex, cq).a;
    }
  `;
  // 窓の外の景色（type: "window"）: 横につながる帯の絵を、窓のある壁と同じ向きの面に貼る（遠近つき）。
  //   画面の点 p（元の絵の px）から、壁の面の上の位置を出す: 消える点 vp からの横のきょり q（壁の側へ +）で、
  //   高さ hh = (vp.y − p.y) / q（帯の上 uH.x 〜 下 uH.y に合わせる）、奥行き s = uF / q（帯の高さを 1 とした長さ）
  const WIN_GLSL = `
    uniform vec2 uVP; uniform vec2 uFrame; uniform vec2 uH; uniform float uSide; uniform float uF; uniform float uAsp; uniform float uOff; uniform float uClip;
  `;
  const WIN_MAP = `
    #ifdef USE_MAP
    {
      vec2 p = vec2(vMapUv.x * uFrame.x, (1.0 - vMapUv.y) * uFrame.y);
      float q = uSide * (uVP.x - p.x);
      if (q < 1.0) discard;
      float hh = (uVP.y - p.y) / q;
      float v = (uH.x - hh) / (uH.x - uH.y);
      float s = uF / q / (uH.x - uH.y);
      vec4 sampledDiffuseColor = texture2D(map, vec2(s / uAsp + uOff, 1.0 - clamp(v, 0.0, 1.0)));
      diffuseColor *= sampledDiffuseColor;
      // 帯の下（v > 1）は、ふだんは帯の下のはしの色をのばして窓のふちまで埋める。説明で横から見るときは（uClip）、のばした筋を消す
      diffuseColor.a *= 1.0 - uClip * smoothstep(1.0, 1.04, v);
    }
    #endif
  `;
  // 揺れ（層の swing）: 線（つり革の棒・座った人の腰）からのきょりで、線の上の点を支点に回す。
  //   rows: [{line: [[x0, y0], [x1, y1]], side: "below"（線の下が揺れる: つり革）| "above"（線の上が揺れる: 座った人の上体）,
  //           soft: 線の近くで回りを弱める幅（px）, k: 回りの倍率, x: [xa, xb] この x の間だけ, xsoft: その境をなめらかに（px）,
  //           clamp: [最小, 最大]（度。座席の背もたれがあって、うしろへは倒れない、など）}]
  //   角度（度）は anim の prop "swing"（keys・wave・bumps）。奥の物ほど線からのきょりが短いので、同じ角度で小さく揺れる
  function makeSwing(S) {
    const rows = (S.rows || []).map((r) => {
      const [[x0, y0], [x1, y1]] = r.line;
      const b = (y1 - y0) / (x1 - x0);
      const [xa, xb] = r.x || [-1e9, 1e9];
      const [lo, hi] = r.clamp || [-180, 180];
      return { a: y0 - b * x0, b, side: r.side === "above" ? -1 : 1, soft: r.soft ?? 20, k: r.k ?? 1, xa, xb, xs: r.xsoft ?? 0,
               lo: (lo * Math.PI) / 180, hi: (hi * Math.PI) / 180 };
    });
    return {
      grid: S.grid || [96, 64],
      offset(th, x, y) {
        let ox = 0, oy = 0;
        for (const r of rows) {
          let wx = 1;
          if (r.xs > 0) wx = Math.max(0, Math.min(1, (x - r.xa) / r.xs + 0.5, (r.xb - x) / r.xs + 0.5));
          else if (x < r.xa || x > r.xb) wx = 0;
          if (wx <= 0) continue;
          const h = (y - (r.a + r.b * x)) * r.side;
          if (h <= 0) continue;
          const u = r.soft > 0 ? Math.min(1, h / r.soft) : 1;
          const a = Math.min(r.hi, Math.max(r.lo, th * r.k)) * wx * u * u * (3 - 2 * u);
          ox += h * Math.sin(a);
          oy += -r.side * h * (1 - Math.cos(a));
        }
        return [ox, oy];
      },
    };
  }
  // 形のふくらみの絵: アルファをぼかしたもの（ふちは低く、内側ほど高い）
  const noHeight = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1); noHeight.needsUpdate = true;
  // ---------- ポーズ（poses: "名前" で art.json の人ごとの全部のポーズ。中割りを自動で挟む） ----------
  function resolvePoses(L) {
    if (typeof L.poses !== "string") return L.poses || null;
    const set = (index.poseSets || {})[L.poses];
    if (!set) throw new Error("art.json の poses にない名前です: " + L.poses);
    return set.poses;
  }
  // pose: [[t, "look"], [t, "sit", 3]] … 前のポーズから次のポーズへの中割り（art.json の draw.between）があれば、
  // t から 1 枚 step コマずつ（既定は層の betweenStep か 2）見せてから、次のポーズにする。逆向きは同じ絵を逆の順に使う。
  // 3 つ目に 0 を書くと、中割りを入れずに切り替える。
  function withBetweens(L, keys) {
    const set = typeof L.poses === "string" ? (index.poseSets || {})[L.poses] : null;
    if (!set) return keys;
    const out = [];
    // walk: 繰り返しの絵（歩きなど）を回すコマの範囲と、絵 1 枚あたりに踏んでいる足が動く量（台紙の px。art.py が絵を横にずらして
    //   そろえた量 even）。loop.with でこの人を指した背景は、この速さで一定に流れる
    const walk = [];
    let prev = null;
    for (let ki = 0; ki < keys.length; ki++) {
      const k = keys[ki];
      const C = set.cycles && set.cycles[k.v];
      if (C) {
        // [t, "walk"] … 次のポーズまで（なければ終わりまで）、繰り返しの絵を step コマずつ回す
        // 繰り返しの絵では 0（中割りなし）は意味がないので、1 コマより短くしない（0 だと止まらなくなる）
        const step = Math.max(1, k.step ?? L.cycleStep ?? C.step ?? 3), n = C.poses.length;
        const f0 = Math.round(k.t * fps), f1 = Math.round((ki + 1 < keys.length ? keys[ki + 1].t : T("end")) * fps);
        // holds: 1 枚ずつのコマ数（[4, 5, 4, 5, ...]。腰から上の歩きなど）。k.from で、回りの何枚目から始めるか（並んで歩く 2 人をずらす）
        const holds = k.step == null && L.cycleStep == null ? C.holds : null;
        for (let f = f0, i = k.from || 0; f < f1; f += holds ? Math.max(1, holds[i % n]) : step, i++) out.push({ t: f / fps, v: C.poses[i % n] });
        if (C.even != null || C.moves) walk.push({ f0, f1, step, even: C.even ?? C.moves.reduce((a, b) => a + b, 0) / n });
        prev = k.v;
        continue;
      }
      const step = k.step ?? L.betweenStep ?? 2;
      let ib = null;
      if (prev !== null && prev !== k.v && step > 0) {
        ib = set.between[prev + ">" + k.v] || (set.between[k.v + ">" + prev] ? [...set.between[k.v + ">" + prev]].reverse() : null);
      }
      if (ib) {
        ib.forEach((p, i) => out.push({ t: k.t + (i * step) / fps, v: p }));
        out.push({ t: k.t + (ib.length * step) / fps, v: k.v });
      } else out.push({ t: k.t, v: k.v });
      prev = k.v;
    }
    out.sort((a, b) => a.t - b.t);
    out.walk = walk;
    return out;
  }
  // 時刻 t までに、背景が動く量（台紙の px）。1 コマごとに一定の速さ（絵 1 枚 = step コマで even px）。
  //   steps のときは、絵が替わるコマでだけ even px ずつ動く（間のコマで足が地面の上をすべらないが、背景がコマ送りに見える）
  function walkAt(walk, t, steps) {
    const f = t * fps;
    let d = 0;
    for (const w of walk) {
      const u = Math.min(Math.max(f - w.f0, 0), w.f1 - w.f0);
      d += (steps ? Math.floor(u / w.step + 1e-6) : u / w.step) * w.even;
    }
    return d;
  }

  function heightMap(canvas) {
    const r = (LS && LS.round) || 0;
    if (!r) return null;
    const s = 0.25, c = document.createElement("canvas");
    c.width = Math.max(1, Math.ceil(canvas.width * s)); c.height = Math.max(1, Math.ceil(canvas.height * s));
    const g = c.getContext("2d", { willReadFrequently: true }); g.filter = `blur(${r * s}px)`; g.drawImage(canvas, 0, 0, c.width, c.height);
    const tex = new THREE.CanvasTexture(c);
    return { tex, w: c.width, h: c.height, data: g.getImageData(0, 0, c.width, c.height).data };
  }
  function material(tex, lit, opt = {}) {
    const m = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false });
    const glows = opt.glow && opt.glow.length ? opt.glow : null;
    if (!lit && !opt.cut && !glows) return m;
    let mu = null, cu = null;
    if (lit) {
      mu = { uShift: { value: opt.shift || 0 }, uHMap: { value: opt.hmap ? opt.hmap.tex : noHeight }, uHUse: { value: opt.hmap ? 1 : 0 }, uHConst: { value: 1 } };
      m.userData.mu = mu;
    }
    if (opt.cut) {
      cu = { uCutTex: { value: noHeight }, uCutRect: { value: new THREE.Vector4(0, 0, 1, 1) }, uCutOn: { value: 0 } };
      m.userData.cut = cu;
    }
    m.onBeforeCompile = (sh) => {
      let pre = "", apply = "";
      if (mu) { Object.assign(sh.uniforms, LU, mu); pre += LIT_GLSL; apply += LIT_APPLY + "\n"; }
      if (cu) { Object.assign(sh.uniforms, cu); pre += CUT_GLSL; apply += CUT_APPLY + "\n"; }
      // 灯りの光の絵（glow）: 灯りの強さ（scene.json の lights）をかけて、セルの色に足す
      if (glows) glows.forEach((G, i) => {
        sh.uniforms["uGlowTex" + i] = { value: G.tex }; sh.uniforms["uGlowAmt" + i] = G.amt;
        pre += `uniform sampler2D uGlowTex${i}; uniform vec3 uGlowAmt${i};\n`;
        apply += `outgoingLight += texture2D(uGlowTex${i}, vMapUv).rgb * uGlowAmt${i};\n`;
      });
      sh.fragmentShader = pre + sh.fragmentShader.replace("#include <opaque_fragment>", apply + "#include <opaque_fragment>");
    };
    m.customProgramCacheKey = () => (mu ? "lit" : "") + (cu ? "cut" : "") + (glows ? "glow" + glows.length : "");   // 光と削りのあり・なしで、別のシェーダにする
    return m;
  }
  const bandSpecs = LS ? [].concat(LS.bands || []).slice(0, 3).map((B, i) => ({ ...B, keys: toKeys(B.strength, `lighting の bands[${i}].strength`, T) || [{ t: 0, v: 1 }] })) : [];
  const darkKeys = toKeys(LS?.dark, "lighting の dark", T), tintKeys = toKeys(LS?.tintAmt, "lighting の tintAmt", T);
  bandSpecs.forEach((B, i) => {
    const c = hex(B.color);
    LU.uBandCol.value[i].set(c.r, c.g, c.b);
    LU.uBandExt.value[i].set(B.mode === "add" ? 1 : B.mode === "light" ? 2 : 0, B.soft ?? 40, B.slant || 0);
  });

  // ---------- 灯りの強さ（scene.json の lights）: 灯りの分解の層（type: "lights"）と、セルの glow が灯りの名前で使う ----------
  //   "lights": {"lampL": {"keys": [[0, 1], [3, 0]], "blink": {"from": 0, "to": "end", "period": 1.2, "phase": 0, "duty": 0.5, "fade": 0.04}}}
  //   keys: 強さ（1 で元の絵のまま、0 でその灯りの光が消える）。blink: from〜to の間、period 秒ごとに duty の割合だけ点き、
  //   fade 秒で点き・消える。phase（0〜1）をずらすと交互に点く（踏切の左右の灯りなど）。書かない灯りは 1 のまま
  const LIGHTS = {};
  for (const [id, LS2] of Object.entries(view.lights || {})) {
    LIGHTS[id] = {
      keys: toKeys(LS2.keys, `lights の ${id} の keys`, T),
      blinks: [].concat(LS2.blink || []).map((b) => ({ ...b, t0: T(b.from ?? 0), t1: T(b.to ?? "end") })),
    };
  }
  function lightAt(id, t) {
    const LS2 = LIGHTS[id];
    if (!LS2) return 1;
    let v = LS2.keys ? sample(LS2.keys, t) : 1;
    for (const b of LS2.blinks) {
      if (t < b.t0 || t > b.t1) continue;
      const P = b.period || 1.2, on = (b.duty ?? 0.5) * P, fd = Math.max(1e-3, b.fade ?? 0.04);
      const x = (((((t - b.t0) / P + (b.phase || 0)) % 1) + 1) % 1) * P;
      v *= x < on ? Math.min(1, x / fd) : Math.max(0, 1 - (x - on) / fd);
    }
    return v;
  }
  const VS_UV = `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
  // 灯りの分解の層: D = 元の絵 + Σ (強さ − 1) × 光の層（リニア）。影はその灯りの光だけを引く（影の中に、ほかの灯りの光が残る）。
  //   人物（casters）は、足もとに立てた板として、灯りの向きへ回して影を落とす。濡れた所には、足の線で上下を返した人物を映す
  const LIGHTS_FS = (n, np = 0) => `
    varying vec2 vUv;
    uniform sampler2D uBase; uniform sampler2D uGround;
    ${Array.from({ length: n }, (_, i) => `uniform sampler2D uL${i};`).join(" ")}
    uniform vec3 uF[${n}]; uniform vec3 uLpos[${n}]; uniform float uLsize[${n}]; uniform float uShadow[${n}];
    uniform vec2 uSize; uniform vec4 uCam; uniform float uOpacity;
    uniform float uCast; uniform sampler2D uCel; uniform vec4 uCelRect; uniform vec3 uFoot; uniform vec2 uFootPx; uniform float uPxPerM;
    uniform float uMirror; uniform float uContact; uniform sampler2D uGlowC; uniform vec3 uGlowAmt; uniform float uGlowOn; uniform float uSoftMax;
    uniform float uTrainOn; uniform sampler2D uTrain; uniform sampler2D uNear; uniform vec4 uTrainRect; uniform float uRailY; uniform float uTrainZ;
    uniform float uTrainFlip; uniform float uTrainWin; uniform float uTrainMirror; uniform float uTrainLight; uniform vec3 uTrainCol; uniform float uTrainBright;
    uniform vec3 uTrainLit[${n}]; uniform float uTrainBeam; uniform float uTrainPuddle; uniform float uTrainRefl;
    ${np ? `uniform sampler2D uProps; uniform vec3 uPropsSize; uniform vec4 uPropBox[${np}]; uniform vec4 uPropP[${np}];
    uniform float uPropAng[${np}]; uniform float uPropFront[${np}]; uniform float uPropMirror;` : ""}
    float trainU(float u) { return uTrainFlip > 0.5 ? 1.0 - u : u; }
    vec3 toLin(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c)); }
    ${np ? `// 動かす物（props。遮断棒など）: 点 p に来る物の色（リニア）と型。支点のまわりに回した物の、元の場所の点を引く。
    //   段の左から [元の絵 + 型 | 灯り 1 | 灯り 2 ...]。色は背景と同じ式（元 + Σ(強さ − 1) × 層）
    vec4 propAt(vec4 box, vec4 pp, float ang, vec2 p) {
      vec2 d = p - pp.xy; float c = cos(ang), s = sin(ang);
      vec2 sp = pp.xy + vec2(d.x * c - d.y * s, d.x * s + d.y * c) - box.xy;
      if (sp.x < 0.0 || sp.y < 0.0 || sp.x > box.z || sp.y > box.w) return vec4(0.0);
      vec2 uv = vec2(sp.x, pp.w + sp.y) / uPropsSize.xy;
      vec4 b = texture2D(uProps, uv);
      vec3 col = b.rgb;
      ${Array.from({ length: n }, (_, j) => `col += (uF[${j}] - 1.0) * texture2D(uProps, uv + vec2(uPropsSize.z * ${j + 1}.0 / uPropsSize.x, 0.0)).rgb;`).join("\n      ")}
      return vec4(max(col, vec3(0.0)), b.a);
    }
    // front が同じ物を描く: 濡れた所の映り（物の真下の地面の行 pp.z で上下を返す）と、物そのもの
    void drawProps(inout vec3 D, float front, vec2 fp, float wet, float gnd) {
      ${Array.from({ length: np }, (_, i) => `if (abs(uPropFront[${i}] - front) < 0.5) {
        if (uPropMirror > 0.0 && wet > 0.01 && fp.y > uPropP[${i}].z) {
          vec4 r = propAt(uPropBox[${i}], uPropP[${i}], uPropAng[${i}], vec2(fp.x, 2.0 * uPropP[${i}].z - fp.y));
          D = mix(D, r.rgb, uPropMirror * (smoothstep(0.6, 0.9, wet) + 0.2 * wet) * gnd * r.a);   // 水たまりははっきり、濡れた道はうっすら
        }
        vec4 b = propAt(uPropBox[${i}], uPropP[${i}], uPropAng[${i}], fp);
        D = mix(D, b.rgb, b.a);
      }`).join("\n      ")}
    }` : ""}
    // 電車の横腹（線路の面に立つ板）の点 tp（元の絵の px）に、灯りが当たる強さ。踏切の灯りは裏にも同じ灯りが向いている。
    //   板までの奥行きの差 dz と横・高さのずれ d から、(dz² / (dz² + d²)) ^ (1.5 + uTrainBeam)（uTrainBeam で光の筋をしぼる）
    vec3 trainBody(vec4 c, vec2 tp) {
      vec3 col = toLin(c.rgb) * uTrainBright, lit = vec3(0.0);
      vec2 q = vec2(tp.x - uCam.y, uCam.z - tp.y) * uTrainZ / uCam.x;   // 板の上の横・高さ（m。高さは目の高さから）
      ${Array.from({ length: n }, (_, i) => `{
        if (uTrainLit[${i}].r + uTrainLit[${i}].g + uTrainLit[${i}].b > 0.0) {
          float dz = max(uTrainZ - uLpos[${i}].z, 0.3); vec2 dd = q - uLpos[${i}].xy;
          lit += uTrainLit[${i}] * uF[${i}].x * pow(dz * dz / (dz * dz + dot(dd, dd)), 1.5 + uTrainBeam);
        }
      }`).join("\n")}
      return col * (1.0 + lit);
    }
    float castShadow(vec3 P, vec3 Lp, float lsize) {
      vec2 d = Lp.xz - uFoot.xz; float dl = length(d);
      if (dl < 1e-3) return 0.0;
      vec3 n = vec3(d.x / dl, 0.0, d.y / dl);           // 板は灯りの方を向く
      vec3 R = Lp - P; float den = dot(R, n);
      if (abs(den) < 1e-5) return 0.0;
      float s = dot(uFoot - P, n) / den;                 // 地面の点から灯りへの線が、板を通る所
      if (s <= 0.0 || s >= 1.0) return 0.0;
      vec3 Q = P + s * R;
      vec3 tg = (n.z >= 0.0 ? 1.0 : -1.0) * vec3(n.z, 0.0, -n.x);   // 板の横向き（カメラから見た左右と同じ向きに）
      float u = dot(Q - uFoot, tg), v = Q.y - uFoot.y;
      vec2 fp = uFootPx + vec2(u, -v) * uPxPerM;
      vec2 cuv = (fp - uCelRect.xy) / uCelRect.zw;
      if (cuv.x < 0.0 || cuv.x > 1.0 || cuv.y < 0.0 || cuv.y > 1.0) return 0.0;
      float pen = lsize * length(Q - P) / max(length(Lp - Q), 1e-3) * uPxPerM;   // 半影の幅（元の絵の px）。足もとほどくっきり
      // ぼけは上限 uSoftMax（段）まで。人の幅より大きくぼかすと、絵全体の平均を拾って四角い影になる
      float lod = min(log2(max(pen / uCelRect.z * float(textureSize(uCel, 0).x), 1.0)), uSoftMax);
      return textureLod(uCel, vec2(cuv.x, 1.0 - cuv.y), lod).a;
    }
    void main() {
      vec2 fp = vec2(vUv.x * uSize.x, (1.0 - vUv.y) * uSize.y);
      vec2 tuv = vec2(vUv.x, 1.0 - vUv.y);
      vec3 P = toLin(texture2D(uBase, vUv).rgb);
      vec2 gw = texture2D(uGround, vUv).rg;
      float gnd = gw.x, dy = fp.y - uCam.z;
      bool onGround = uCast > 0.5 && gnd > 0.001 && dy > 0.5;
      vec3 Pw = onGround ? vec3((fp.x - uCam.y) * uCam.w / dy, -uCam.w, uCam.w * uCam.x / dy) : vec3(0.0);
      vec3 D = P;
      ${Array.from({ length: n }, (_, i) => `{
        vec3 k = uF[${i}];
        if (onGround && uShadow[${i}] > 0.0) k *= 1.0 - uShadow[${i}] * gnd * castShadow(Pw, uLpos[${i}], uLsize[${i}]);
        D += (k - 1.0) * texture2D(uL${i}, tuv).rgb;
      }`).join("\n")}
      D = max(D, vec3(0.0));
      ${np ? "drawProps(D, 0.0, fp, gw.y, gnd);" : ""}
      // 電車（train）: 線路の面（奥行き uTrainZ）を横に走る 1 本の絵。手前の物（uNear が白い所）の後ろを通る
      if (uTrainOn > 0.5) {
        if (gnd > 0.001 && dy > 0.5 && fp.y > uRailY) {
          float X = (fp.x - uCam.y) * uCam.w / dy, Z = uCam.w * uCam.x / dy;
          float dz = max(uTrainZ - Z, 0.0);
          // 窓の光が地面に落ちる: 線路の面の同じ横の位置の窓の明るさを、線路から離れるほどぼかして弱める
          float u = (uCam.y + X * uCam.x / uTrainZ - uTrainRect.x) / uTrainRect.z;
          if (u > -0.1 && u < 1.1) {
            vec4 e = textureLod(uTrain, vec2(trainU(clamp(u, 0.0, 1.0)), uTrainWin), log2(1.0 + dz * 60.0));
            float E = dot(toLin(e.rgb), vec3(0.3, 0.6, 0.1)) * e.a * step(0.0, u) * step(u, 1.0);
            D += uTrainLight * E * gnd / (1.0 + dz * dz / 6.0) * uTrainCol * (0.03 + 2.0 * P);
          }
          // 濡れた所の映り込み: 電車は線路の面に立つ板なので、線路の線で上下を返す。
          //   水たまり（wet が 0.75 より上）は、映っていた踏切の向こうの物を電車の映りに入れ替える（uTrainPuddle）。
          //   ただし、電車より手前の物の映り（uNear の G）と、手前の灯り（電車より手前にある灯り）の光は残す
          float wet = gw.y;
          if (uTrainMirror > 0.0 && wet > 0.01) {
            vec2 tq = (vec2(fp.x, 2.0 * uRailY - fp.y) - uTrainRect.xy) / uTrainRect.zw;
            if (tq.x >= 0.0 && tq.x <= 1.0 && tq.y >= 0.0 && tq.y <= 1.0) {
              vec4 c = textureLod(uTrain, vec2(trainU(tq.x), 1.0 - tq.y), wet > 0.75 ? 1.0 : 3.5);
              float keep = texture2D(uNear, vUv).g;
              float m = mix(uTrainMirror * wet, uTrainPuddle, smoothstep(0.6, 0.9, wet)) * gnd * c.a * (1.0 - keep);
              vec3 Dn = vec3(0.0);
              ${Array.from({ length: n }, (_, i) => `if (uLpos[${i}].z < uTrainZ) Dn += uF[${i}] * texture2D(uL${i}, tuv).rgb;`).join("\n              ")}
              Dn = min(Dn, D);
              D = (D - Dn) * (1.0 - m) + trainBody(c, vec2(fp.x, 2.0 * uRailY - fp.y)) * uTrainRefl * m + Dn;
            }
          }
        }
        vec2 tr = (fp - uTrainRect.xy) / uTrainRect.zw;
        if (tr.x >= 0.0 && tr.x <= 1.0 && tr.y >= 0.0 && tr.y <= 1.0) {
          vec4 c = texture2D(uTrain, vec2(trainU(tr.x), 1.0 - tr.y));
          float m = c.a * (1.0 - texture2D(uNear, vUv).r);
          D = D * (1.0 - m) + trainBody(c, fp) * m;
        }
      }
      ${np ? "drawProps(D, 1.0, fp, gw.y, gnd);" : ""}
      if (onGround) {
        vec2 q = (Pw.xz - uFoot.xz) / vec2(0.22, 0.15);   // 足もとの接地の暗がり
        D *= 1.0 - uContact * gnd * exp(-dot(q, q));
        float wet = gw.y;
        if (uMirror > 0.0 && wet > 0.01 && fp.y > uFootPx.y) {
          vec2 mp = vec2(fp.x, 2.0 * uFootPx.y - fp.y);
          vec2 cuv = (mp - uCelRect.xy) / uCelRect.zw;
          if (cuv.x >= 0.0 && cuv.x <= 1.0 && cuv.y >= 0.0 && cuv.y <= 1.0) {
            vec2 tq = vec2(cuv.x, 1.0 - cuv.y);
            float lod = wet > 0.75 ? 0.5 : 2.5;             // 水たまりはくっきり、濡れた道はぼやける
            vec4 c = textureLod(uCel, tq, lod);
            vec3 col = c.rgb + (uGlowOn > 0.5 ? textureLod(uGlowC, tq, lod).rgb * uGlowAmt : vec3(0.0));
            float m = uMirror * wet * c.a;
            D = D * (1.0 - m) + col * m;
          }
        }
      }
      gl_FragColor = vec4(D, uOpacity);
      #include <colorspace_fragment>
    }`;

  // 元の絵の座標（src px）→ 出力 px。overscan は画面の中心、scale は scaleAt（元の絵の px。書かなければ、描いてある所の真ん中）を基準に広げる。
  //   base: ポーズの層の、はじめのポーズの範囲。どのポーズも同じ点を基準にする（ポーズごとの真ん中を基準にすると、しゃがむと足が浮き、歩くと足がすべる）
  function mapper(L, box, base = box) {
    const ov = L.overscan || 1, sc = L.scale || 1, mv = L.move || [0, 0], mid = (b) => [b[0] + b[2] / 2, b[1] + b[3] / 2];
    const at = L.scaleAt || mid(sc === 1 ? box : base), px = at[0] * S + OX, py = at[1] * S + OY;
    const ox = W / 2 + (px - W / 2) * ov + mv[0], oy = H / 2 + (py - H / 2) * ov + mv[1];
    const pt = (x, y) => [ox + (x * S + OX - px) * sc * ov, oy + (y * S + OY - py) * sc * ov], [cx, cy] = pt(...mid(box));
    return { cx, cy, celScale: S * sc * ov, pt };
  }
  const toLocal = (k, x, y) => [(x - W / 2) * k, -(y - H / 2) * k];

  // ---------- 粒の層（type: "particles"）: 雪・湯気・ほこり。位置は時刻だけで決まる（種 seed で毎回同じ） ----------
  //   mode: "fall"（既定。area [x, y, w, h] の中を落ち続ける）か "rise"（from [x, y] で生まれ、のぼって広がり、消える）
  //   座標は出力の px（その層の奥行きで、画面と同じ大きさに見える）。count, size, speed（px/秒）, sway・swayPeriod（横ゆれ）,
  //   wind（横に流れる px/秒）, opacity, soft（0 で硬い丸、1 でぼけた丸）, color, step（コマ打ち。既定 2）, seed
  //   rise のとき: life（秒）, rise（一生でのぼる px）, spread（生まれる所の幅）, grow（一生で何倍に広がるか）, drift（一生で横へずれる px）
  //   値を [a, b] と書くと、粒ごとに a〜b の間で決まる
  function discCanvas(soft) {
    const n = 64, c = document.createElement("canvas"); c.width = c.height = n;
    const g = c.getContext("2d"), gr = g.createRadialGradient(n / 2, n / 2, 0, n / 2, n / 2, n / 2);
    gr.addColorStop(0, "rgba(255,255,255,1)");
    gr.addColorStop(Math.max(0.01, 1 - soft) * 0.85, "rgba(255,255,255,1)");
    gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.fillRect(0, 0, n, n);
    return c;
  }
  // ---------- 光のにじみ（type: "glow"）: 太陽や灯りのまわりに、足し合わせる光をぼかして重ねる ----------
  //   at [x, y]（出力の px。その層の奥行きで画面と同じ大きさに見える）, color,
  //   rings: [[広がり px, 強さ], ...] … ぼけ方の違う光を重ねる（広がりはぼけの標準偏差。小さく強い芯と、広く弱いかさ）
  //   drawAt: 描く順だけこの奥行きにする（空の太陽と同じ奥行きに置いて位置を合わせたまま、手前の山の上にも光をかける）
  function glowCanvas(L) {
    const rings = L.rings || [[60, 0.5], [240, 0.15]];
    const R = Math.max(...rings.map((r) => r[0])) * 3, n = 256;
    const c = document.createElement("canvas"); c.width = c.height = n;
    const g = c.getContext("2d"), im = g.createImageData(n, n);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const d = Math.hypot(x + 0.5 - n / 2, y + 0.5 - n / 2) / (n / 2) * R;
      let v = 0; for (const [r, a] of rings) v += a * Math.exp(-0.5 * (d / r) ** 2);
      v *= Math.max(0, 1 - (d / R) ** 4);   // ふちで 0 にそろえる
      const i = (y * n + x) * 4; im.data[i] = im.data[i + 1] = im.data[i + 2] = 255; im.data[i + 3] = Math.round(255 * Math.min(1, v));
    }
    g.putImageData(im, 0, 0);
    return { canvas: c, R };
  }
  function makeParticles(L, k) {
    const n = L.count || 200, r = rng(L.seed || 7);
    const pick = (a, d) => { const v = a ?? d; return Array.isArray(v) ? v[0] + (v[1] - v[0]) * r() : v; };
    const mat = new THREE.MeshBasicMaterial({ map: texFromCanvas(discCanvas(L.soft ?? 0.5)), transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, color: new THREE.Color(L.color || "#ffffff") });
    const mesh = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), mat, n);
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    mesh.frustumCulled = false;
    const ps = [...Array(n)].map(() => ({ u: r(), v: r(), ph: r(), size: pick(L.size, [3, 6]), speed: pick(L.speed, [40, 80]),
      amp: pick(L.sway, [4, 12]), per: pick(L.swayPeriod, [2, 4]), op: pick(L.opacity, [0.5, 1]), life: pick(L.life, [2, 3]) }));
    const col = new THREE.Color(), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), pos = new THREE.Vector3(), sc = new THREE.Vector3();
    // 足し合わせて描くので、明るさ＝濃さ。色は内部では明るさの比べ方が違う（リニア）ので、画面の見た目の濃さに直して渡す
    const lin = (v) => Math.pow(Math.max(0, v), 2.2);
    ps.forEach((p, i) => mesh.setColorAt(i, col.setScalar(lin(p.op))));
    const step = L.step || 2, TAU = Math.PI * 2;
    function update(t) {
      const ts = (Math.floor((t * fps) / step + 1e-6) * step) / fps;
      ps.forEach((p, i) => {
        let x, y, s = p.size;
        if (L.mode === "rise") {
          const age = (ts / p.life + p.ph) % 1;
          x = L.from[0] + (p.u - 0.5) * (L.spread || 10) + Math.sin((ts / p.per + p.ph) * TAU) * p.amp * age + (L.drift || 0) * age;
          y = L.from[1] - (L.rise || 120) * age;
          s = p.size * (1 + (L.grow ?? 3) * age);
          // すぐ見え始め（一生の 15% で濃くなる）、のぼりながら薄れる
          mesh.setColorAt(i, col.setScalar(lin(p.op * Math.min(1, age / 0.15) * Math.pow(1 - age, 1.2))));
        } else {
          const [ax, ay, aw, ah] = L.area || [0, 0, W, H];
          const wrap = (v, m) => ((v % m) + m) % m;
          y = ay + wrap(p.v * ah + p.speed * ts, ah);
          x = ax + wrap(p.u * aw + (L.wind || 0) * ts + Math.sin((ts / p.per + p.ph) * TAU) * p.amp, aw);
        }
        pos.set((x - W / 2) * k, -(y - H / 2) * k, 0); sc.set(s * k, s * k, 1);
        mesh.setMatrixAt(i, m4.compose(pos, q, sc));
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    return { mesh, update };
  }

  // ---------- だんご煙の層（type: "puffs"）: 汽車の煙など。丸い玉を 1 つずつ、縁取り・影の三日月・照りで描く ----------
  //   emit: [[t, x, y], ...] … 煙が出る時刻と所（出力の px。その層の奥行きで、カメラが動く前の画面の位置）。1 回に balls 個の玉が出る
  //     4 つ目の数 [t, x, y, 倍] を書くと、その回の玉の一生（life）をその倍にする（汽車が去ったあとに残る煙など）
  //   玉の動き（a は生まれてからの秒）: 上へ rise px 吹き上がって（rise の 63% まで tau 秒）、そのあと lift px/秒でのぼる。
  //     横は wind px/秒で流れ、spread px のばらつきで広がる。大きさは半径 r0 → r1（grow 秒で 63%）。一生 life 秒の終わり fade の割合で薄れる
  //   colors: {line, shade, base, light}（縁・影・地・照り）。light: [x, y] は光の来る向き（既定は左上）。lw は縁の太さ px
  //   step: コマ打ち（既定 2）。seed: 種（同じなら毎回同じ）。area: [x, y, w, h] 描く範囲（なければ emit から決める）
  //   空気に対して煙は止まっているので、走る汽車の煙は生まれた所に残って、後ろへ尾を引いて見える
  function makePuffs(L, k) {
    const r = rng(L.seed || 5);
    const pick = (a, d) => { const v = a ?? d; return Array.isArray(v) ? v[0] + (v[1] - v[0]) * r() : v; };
    const C = Object.assign({ line: "#5d4c6e", shade: "#7d6d90", base: "#b9a7bd", light: "#f2dcc9" }, L.colors || {});
    const [lx, ly] = L.light || [-0.6, -0.8], ln = Math.hypot(lx, ly) || 1;
    const balls = [];
    for (const [t0, x0, y0, ls] of L.emit || []) {
      const n = Math.round(pick(L.balls, [2, 3]));
      for (let i = 0; i < n; i++) balls.push({ t0: t0 + i * (L.gap ?? 0.02), x0: x0 + (r() - 0.5) * (L.jitter ?? 10), y0: y0 + (r() - 0.5) * (L.jitter ?? 10) * 0.5,
        r0: pick(L.r0, [9, 15]), r1: pick(L.r1, [45, 75]), life: pick(L.life, [2.4, 3.4]) * (ls ?? 1), rise: pick(L.rise, [150, 220]),
        dx: (r() - 0.5) * 2 * (L.spread ?? 30), lift: pick(L.lift, [12, 28]) });
    }
    balls.sort((a, b) => a.t0 - b.t0);   // 古い玉から描く（新しい玉が手前に重なる）
    let [ax, ay, aw, ah] = L.area || [0, 0, 0, 0];
    if (!L.area) {
      const xs = balls.map((b) => b.x0), ys = balls.map((b) => b.y0);
      const m = [].concat(L.r1 ?? 75).slice(-1)[0];
      ax = Math.min(...xs) - 400 - m; aw = Math.max(...xs) + m + 200 - ax;
      ay = Math.min(...ys) - 520 - m; ah = Math.max(...ys) + m + 60 - ay;
    }
    const c = document.createElement("canvas"); c.width = Math.ceil(aw); c.height = Math.ceil(ah);
    const g = c.getContext("2d");
    const tex = texFromCanvas(c);
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(aw * k, ah * k), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
    mesh.position.set(...toLocal(k, ax + aw / 2, ay + ah / 2), 0);
    const tau = L.tau ?? 0.35, grow = L.grow ?? 0.8, wind = L.wind ?? -10, fade = L.fade ?? 0.35, lw = L.lw ?? 2;
    const step = L.step || 2;
    let last = null;
    const disc = (x, y, rr) => { g.beginPath(); g.arc(x, y, Math.max(0.5, rr), 0, Math.PI * 2); g.fill(); };
    function update(t) {
      const ts = (Math.floor((t * fps) / step + 1e-6) * step) / fps;
      if (ts === last) return;
      last = ts;
      g.clearRect(0, 0, c.width, c.height);
      for (const b of balls) {
        const a = ts - b.t0;
        if (a < 0 || a > b.life) continue;
        const u = a / b.life;
        const x = b.x0 - ax + wind * a + b.dx * (1 - Math.exp(-a / 0.6));
        const y = b.y0 - ay - b.rise * (1 - Math.exp(-a / tau)) - b.lift * a;
        const rr = b.r0 + (b.r1 - b.r0) * (1 - Math.exp(-a / grow));
        g.globalAlpha = u < 1 - fade ? 1 : Math.max(0, (1 - u) / fade);
        g.fillStyle = C.line; disc(x, y, rr + lw);
        g.save(); g.beginPath(); g.arc(x, y, rr, 0, Math.PI * 2); g.clip();
        g.fillStyle = C.shade; g.fillRect(x - rr, y - rr, rr * 2, rr * 2);
        g.fillStyle = C.base; disc(x + (lx / ln) * rr * 0.2, y + (ly / ln) * rr * 0.2, rr * 0.9);
        g.fillStyle = C.light; disc(x + (lx / ln) * rr * 0.45, y + (ly / ln) * rr * 0.45, rr * 0.55);
        g.restore();
      }
      g.globalAlpha = 1;
      tex.needsUpdate = true;
    }
    return { mesh, update, area: [ax, ay, aw, ah] };
  }

  // ---------- 網で曲げる（rig）: セルに細かい網をかぶせ、骨で網の点を動かす（間の絵をコードで作る） ----------
  //   rig: { grid: [横, 縦], step: コマ打ち（2 なら 1 秒 12 枚）, bones: [骨, ...] }
  //   骨: { name, pivot: [x, y], region: 効く場所（1 つか、いくつか。重なりは大きいほう）,
  //         rot（度。右回り）/ x / y（px）/ sx / sy（倍）: キー [[t, v, ease], ...] か、ゆれ {amp, period, phase, shape, keys},
  //           ゆれの amp もキー [[t, v, ease], ...] にできる（眠ると呼吸が深くなる、など）,
  //           ゆれの period もキーにできる（波の進みを足し合わせるので、途中で周期を変えても波が飛ばない）,
  //           shape: "sin"（既定）か "breath"（吸う 3 割・止める 1 割・吐く 5 割・休む 1 割。Forge・LivLiv の呼吸の形）か
  //             [吸う, 止める, 吐く, 休む] の割合。keys を足すと、そのキーの値の上でゆれる（キーで大きく動かしながら、その上でふだんの呼吸）,
  //           ゆれに ticks: {sound: [音, ...], gain, from, to} を足すと、ゆれの端（いちばん振れた所）ごとに音を鳴らす。
  //             音は並べた順に交互（柱時計の振り子のコチ・コチなど）。音と動きが同じ数字から出るので、ずれない（周期が一定の sin だけ）,
  //         follow: { bone, lag, amount }（ほかの骨の動きに lag 秒遅れてついてくる。髪の先など）,
  //         spring: { bone, freq, damp, amount }（ほかの骨の動きに、ばねでついてくる。止まるときに行き過ぎて揺れ戻る。
  //           freq: 揺れの速さ（1 秒に何回。既定 2.5）、damp: 止まりやすさ（0〜1。既定 0.3。小さいほど長く揺れる）。
  //           bone はいくつか書ける（["mood_head", "mood_body"]）。骨の kick: [[秒, {y, x, rot}]] で、その時にばねをはじく）,
  //         mesh: false（網は曲げず、parts[].bone でのせた部品だけを動かす。胴体の手前の手など、重なった所）,
  //         sheet: "人.骨"（気持ちの辞書が書き出した骨のキーを使う。celkit/mood.py） }
  //   効く場所: { ellipse: [cx, cy, rx, ry], soft } か { ramp: [y0, y1] }（y0 で 0、y1 で 1）。座標は元の絵の px
  //     ramp に xband: [x0, x1], soft を足すと、横は x0〜x1 だけ（外へ soft px で 0）
  //   ポーズを差し替える層では、ポーズごとの顔のずれ（cel.face）だけ、骨もずらす
  const BONE_PROPS = { rot: 0, x: 0, y: 0, sx: 1, sy: 1 };
  const waveTicks = [];   // ゆれの端で鳴らす音（ticks）。あとで効果音の表に足す
  const smooth01 = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
  // ゆれの形: 波の進み u（1 で 1 回）→ -1〜1。"breath" は休んだ所（-1）から吸い始める
  function waveShape(s) {
    if (!s || s === "sin") return (u) => Math.sin(u * Math.PI * 2);
    const r = s === "breath" ? [3, 1, 5, 1] : s;
    if (!Array.isArray(r) || r.length !== 4) throw new Error('rig: shape は "sin"・"breath"・[吸う, 止める, 吐く, 休む] のどれかです');
    const sum = r[0] + r[1] + r[2] + r[3], a = r[0] / sum, b = (r[0] + r[1]) / sum, c = (r[0] + r[1] + r[2]) / sum;
    return (u) => {
      const x = u - Math.floor(u);
      if (x < a) return -1 + 2 * smooth01(x / a);                          // 吸う
      if (x < b) return 1;                                                 // 止める
      if (x < c) return 1 - 2 * smooth01(Math.pow((x - b) / (c - b), 0.7)); // 吐く（はじめが速く、だんだんゆっくり）
      return -1;                                                           // 休む
    };
  }
  function makeRig(R) {
    const bones = (R.bones || []).map((B0) => {
      // sheet: "mio.head" … 気持ちの辞書が書き出した骨のキー（タイムシートの tracks.mio.bones.head）を使う。骨に書いた値が先
      //   （書き出していないとき、たとえば lipsync --no-mood のときは、何もしない骨になる）
      let B = B0;
      if (B0.sheet) { const [w, n] = B0.sheet.split("."); B = LIVE ? { ...B0, live: [w, n] } : { ...(((sheet.tracks[w] || {}).bones || {})[n] || {}), ...B0 }; }
      const tr = {};
      for (const p of Object.keys(BONE_PROPS)) {
        const v = B[p];
        if (v === undefined) continue;
        const keys = (a) => a.map(([t, x, e]) => ({ t: T(t), v: x, ease: e })).sort((a, b) => a.t - b.t);
        if (Array.isArray(v)) { tr[p] = { keys: keys(v) }; continue; }
        const W = v.amp == null ? null : { ...v, ampKeys: Array.isArray(v.amp) ? keys(v.amp) : null, form: waveShape(v.shape) };
        // 周期のキー: 1 秒に進む波の数（1/周期）を足し合わせて、波の進みにする
        if (W && Array.isArray(v.period)) W.cycles = distTable(keys(v.period).map((k) => ({ ...k, v: 1 / k.v })));
        tr[p] = { keys: v.keys ? keys(v.keys) : null, wave: W };
      }
      // ゆれの端ごとの音: amp·sin((t/period + phase)·2π) がいちばん振れるのは (t/period + phase) = 1/4 + n/2 の時
      for (const tp of Object.values(tr)) {
        const W = tp.wave;
        if (!W || !W.ticks) continue;
        if (W.cycles || (W.shape && W.shape !== "sin")) throw new Error("rig: ticks は、周期が一定の sin のゆれだけで使えます");
        const K = W.ticks, snd = [].concat(K.sound), ph = W.phase || 0, t0 = T(K.from ?? 0), t1 = T(K.to ?? "end");
        for (let n = Math.ceil((t0 / W.period + ph - 0.25) * 2 - 1e-9); ; n++) {
          const t = (0.25 + n / 2 - ph) * W.period;
          if (t > t1 + 1e-9) break;
          waveTicks.push({ t, file: snd[((n % snd.length) + snd.length) % snd.length], gain: K.gain ?? 0.5 });
        }
      }
      return { ...B, tr, regions: [].concat(B.region || []) };
    });
    const byName = Object.fromEntries(bones.map((b) => [b.name, b]));
    const propsAt = (B, t) => {
      if (checkPose && checkPose.bones && checkPose.bones[B.name]) return { ...BONE_PROPS, ...checkPose.bones[B.name] };   // 部品を調べるとき
      const o = {}, lv = B.live ? LIVE_ENGINE.bone(B.live[0], B.live[1]) : null;   // その場で動かすとき: live.js の値
      for (const p in BONE_PROPS) {
        const tr = B.tr[p];
        let v = tr && tr.keys ? sample(tr.keys, t) : lv && lv[p] ? lv[p](t) : BONE_PROPS[p];
        const W = tr && tr.wave;
        if (W) v += (W.ampKeys ? sample(W.ampKeys, t) : W.amp) * W.form((W.cycles ? W.cycles(t) : t / W.period) + (W.phase || 0));
        o[p] = v;
      }
      return o;
    };
    // spring の骨: ついていく骨の値を、ばね（行き過ぎて揺れ戻る）で追いかけた値。頭から 1/240 秒ずつ進めて覚えておく。
    //   bone は 1 つか、いくつか（["mood_head", "mood_body"]: 頭の動きにも肩の動きにも遅れてついてくる）。
    //   kick: [[秒, {y, x, rot}], ...] … その時に、はじめに書いた骨のばねを一回はじく（いちばん振れた所がその値になる勢いを足す）。
    //   気持ちの辞書は tracks.<人>.bones.hair.kick に書き出すので、骨に sheet: "<人>.hair" と書くと使える
    const SPR_DT = 1 / 240;
    const springs = new Map();
    const springAt = (B, F, t) => {
      const id = B.name + "|" + F.name;
      let S = springs.get(id);
      if (!S) {
        const w = 2 * Math.PI * (B.spring.freq ?? 2.5), z = B.spring.damp ?? 0.3, P0 = propsAt(F, 0);
        // 勢い v0 で、行き過ぎの山は v0/w·exp(-z/√(1-z²)·acos z)（z = 1 で v0/(w·e)）
        const peak = z >= 0.999 ? Math.exp(-1) : Math.exp((-z / Math.sqrt(1 - z * z)) * Math.acos(z));
        const first = [].concat(B.spring.bone)[0] === F.name;
        // その場で動かすときは、live.js が時刻の順に足していく表をそのまま読む（まだ読んでいない所にだけ足される）
        const kicks = !first ? [] : B.live ? LIVE_ENGINE.kicks(B.live[0]) : (B.kick || []).map(([kt, d]) => ({ t: T(kt), d })).sort((a, b) => a.t - b.t);
        S = { w, z, peak, kicks, ki: 0, x: { ...P0 }, v: Object.fromEntries(Object.keys(BONE_PROPS).map((p) => [p, 0])), hist: [{ ...P0 }] };
        springs.set(id, S);
      }
      const n = Math.max(0, Math.round(t / SPR_DT));
      while (S.hist.length <= n) {
        const tt = S.hist.length * SPR_DT, P = propsAt(F, tt);
        for (; S.ki < S.kicks.length && S.kicks[S.ki].t <= tt; S.ki++) {
          for (const p in S.kicks[S.ki].d) if (p in BONE_PROPS) S.v[p] += (S.kicks[S.ki].d[p] * S.w) / S.peak;
        }
        for (const p in BONE_PROPS) {
          S.v[p] += (S.w * S.w * (P[p] - S.x[p]) - 2 * S.z * S.w * S.v[p]) * SPR_DT;
          S.x[p] += S.v[p] * SPR_DT;
        }
        S.hist.push({ ...S.x });
      }
      return S.hist[n];
    };
    const apply = (B, P, x, y) => {
      const dx = (x - B.pivot[0]) * P.sx, dy = (y - B.pivot[1]) * P.sy, a = (P.rot * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
      return [B.pivot[0] + c * dx - s * dy + P.x, B.pivot[1] + s * dx + c * dy + P.y];
    };
    const weight = (B, x, y) => {
      let w = 0;
      for (const G of B.regions) {
        let v = 0;
        if (G.ellipse) {
          const [cx, cy, rx, ry] = G.ellipse;
          const d = (Math.hypot((x - cx) / rx, (y - cy) / ry) - 1) * Math.min(rx, ry);
          v = 1 - smooth01(d / (G.soft ?? 40));
        } else if (G.ramp) {
          const [y0, y1] = G.ramp;
          v = smooth01((y - y0) / (y1 - y0));
        }
        // xband: [x0, x1] … 横は x0〜x1 だけに効かせる（外へ soft px で 0 に）。ramp と掛け合わせる
        //   （1 枚の房の、外がわの毛束と内がわの毛束に別の骨を当てる。となりの帯と soft/2 ずつ離すと、境で足して 1 になる）
        if (G.xband) {
          const [x0, x1] = G.xband, d = Math.max(x0 - x, x - x1, 0);
          v *= 1 - smooth01(d / (G.soft ?? 16));
        }
        w = Math.max(w, v);
      }
      return w;
    };
    const step = R.step || 2;   // 既定は 2 コマ打ち（毎コマと比べて決めた）
    // t の時刻の骨の形（コマ打ち）
    const state = (t) => {
      const ts = (Math.floor((t * fps) / step + 1e-6) * step) / fps;
      return bones.map((B) => {
        const L = B.follow || B.spring;
        if (!L) return { B, P: propsAt(B, ts) };
        const Fs = [].concat(L.bone).map((n) => {
          const F = byName[n];
          if (!F) throw new Error(`rig: ${B.follow ? "follow" : "spring"} の骨がありません: ` + n);
          if (checkPose) {   // 部品を調べるとき: ばねは計算せず、今の値に lag（{rot, x, y}。ついていく骨の名前ごとにも書ける）を足す
            const P0 = propsAt(F, ts), lg = (checkPose.lag || {})[B.name] || {};
            const d = lg[F.name] || ([].concat(L.bone)[0] === F.name && !Object.keys(lg).some((k) => byName[k]) ? lg : {});
            const P1 = { ...P0 };
            for (const p in d) if (p in BONE_PROPS) P1[p] += d[p];
            return { F, P0, P1 };
          }
          return { F, P0: propsAt(F, ts), P1: B.follow ? propsAt(F, ts - (B.follow.lag ?? 0.1)) : springAt(B, F, ts) };
        });
        return { B, F: Fs[0].F, P0: Fs[0].P0, P1: Fs[0].P1, Fs, amt: L.amount ?? 1 };
      });
    };
    // 点 (x, y)（元の絵の px）の動き → [dx, dy, 回った角度]
    //   only を渡すと、その骨だけを、効く場所に関係なくそのまま当てる（部品を骨にのせるとき）。
    //   渡さないときは、mesh: false の骨（部品だけを動かす骨）は数えない。
    //   region: true なら、only の骨にも効く場所（region）を当てる（網で曲げる部品の、根もとは 0・毛先は 1、など）
    //   at: [x, y] を渡すと、効く場所の重みは (x, y) で取り、骨の動きは at の点で計算する
    //     （垂れる髪 parts[].hang: 毛先の揺れを、ぶら下がる点の動きの遅れにする）
    const offset = (st, x, y, shift, only = null, region = false, at = null) => {
      const sx = x - shift[0], sy = y - shift[1];
      const qx = at ? at[0] - shift[0] : sx, qy = at ? at[1] - shift[1] : sy;
      let ox = 0, oy = 0, rot = 0;
      for (const s of st) {
        if (only ? s.B.name !== only : s.B.mesh === false) continue;
        const w = only && !(region && s.B.regions.length) ? 1 : weight(s.B, sx, sy);
        if (w <= 0) continue;
        if (s.Fs) {
          for (const f of s.Fs) {   // ついていく骨ごとの遅れ（ばねの値 − 今の値）を足す
            const a = apply(f.F, f.P1, qx, qy), b = apply(f.F, f.P0, qx, qy);
            ox += (a[0] - b[0]) * s.amt * w; oy += (a[1] - b[1]) * s.amt * w; rot += (f.P1.rot - f.P0.rot) * s.amt * w;
          }
        } else {
          const a = apply(s.B, s.P, qx, qy);
          ox += (a[0] - qx) * w; oy += (a[1] - qy) * w; rot += s.P.rot * w;
        }
      }
      return [ox, oy, rot];
    };
    return { state, offset, grid: R.grid || [32, 48], show: !!R.showGrid };
  }

  // 一枚の板（type: "panel"）。edges で左右のふちに、明るい縁（トンネルの入り口のコンクリートなど）を描く
  function panelCanvas(L) {
    const s = 0.25, [w, h] = L.size;
    const c = document.createElement("canvas"); c.width = Math.ceil(w * s); c.height = Math.ceil(h * s);
    const g = c.getContext("2d");
    g.fillStyle = L.color || "#000"; g.fillRect(0, 0, c.width, c.height);
    const E = L.edges;
    if (E) {
      const ew = (E.width || 240) * s, lw = (E.line || 10) * s, rim = (E.rim || 0) * s;
      for (const side of E.sides || ["left", "right"]) {
        const x0 = side === "left" ? 0 : c.width - ew;
        const gr = g.createLinearGradient(side === "left" ? 0 : c.width, 0, side === "left" ? ew : c.width - ew, 0);
        gr.addColorStop(0, E.light || "#9a8476"); gr.addColorStop(1, E.color || "#4a3f3c");
        g.fillStyle = gr; g.fillRect(x0, 0, ew, c.height);
        if (rim) { g.fillStyle = E.rimColor || "#ffb070"; g.fillRect(side === "left" ? 0 : c.width - rim, 0, rim, c.height); }
        g.fillStyle = E.lineColor || "#141012";
        g.fillRect(side === "left" ? ew - lw : c.width - ew, 0, lw, c.height);
        g.fillRect(side === "left" ? 0 : c.width - lw, 0, lw, c.height);
      }
    }
    return c;
  }

  // 光る点を並べた絵（トンネルの明かりなど）
  function lampsCanvas(L) {
    const w = L.gap || 600, h = L.height || 80;
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    const g = c.getContext("2d");
    const gr = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, h / 2);
    gr.addColorStop(0, L.color || "#fff1c8"); gr.addColorStop(0.35, (L.glow || "rgba(255,170,70,0.75)")); gr.addColorStop(1, "rgba(255,140,40,0)");
    g.fillStyle = gr; g.fillRect(w / 2 - h * 1.6, 0, h * 3.2, h);
    return c;
  }

  const LAYERS = view.layers || scene.layers;
  need(Array.isArray(LAYERS), 'layers は、[{"id": "層の名前", "cel": "絵の名前", "depth": 8}, ...] の並び', LAYERS);
  for (const [i, L] of LAYERS.entries()) {
    need(isMap(L) && isText(L.id), `layers の ${i + 1} つ目は、{"id": "層の名前", "cel": "絵の名前", "depth": 8} のような形`, L);
    need(LAYERS.findIndex((o) => o && o.id === L.id) === i, "layers の id は、層ごとに別の名前（同じ id が 2 つあると、anim などが片方にしか効きません）", { id: L.id });
    const d = L.depth;
    need(typeof d === "number" && d > 0, `層 ${L.id} の depth（カメラからの距離）は、0 より大きい数`, d);
    need(unset(L.scaleAt) || Array.isArray(L.scaleAt) && L.scaleAt.length === 2 && L.scaleAt.every(Number.isFinite), `層 ${L.id} の scaleAt（scale の中心）は、元の絵の px の [横, 縦]`, L.scaleAt);
    const k = kAt(d);
    const lit = litIds.has(L.id);
    const shift = LS ? (d - focus) * (LS.depthShift || 0) : 0;   // 奥の層ほど帯の当たる位置がずれる
    const group = new THREE.Group();
    group.position.set(0, 0, -d);
    world.add(group);
    const meshes = {};     // ポーズ名（ふつうの層は "_"）→ mesh
    let main, w, h, celScale = S, box = [0, 0, index.frame[0], index.frame[1]], loop = null, rig = null, particles = null, win = null, swing = null, lset = null;

    if (L.type === "text") {
      const c = textCanvas(L);
      [w, h] = L.size;
      main = new THREE.Mesh(new THREE.PlaneGeometry(w * k, h * k), material(texFromCanvas(c), lit, { shift }));
      main.position.set(...toLocal(k, L.at[0], L.at[1]), 0);
      meshes._ = main;
    } else if (L.type === "panel") {
      // 一枚の板（トンネルの入り口の壁など）。size は出力の px、左右のふちに縁取りを描ける
      const c = panelCanvas(L);
      [w, h] = L.size;
      main = new THREE.Mesh(new THREE.PlaneGeometry(w * k, h * k), material(texFromCanvas(c), lit, { shift }));
      main.position.set(...toLocal(k, ...(L.at || [W / 2, H / 2])), 0);
      meshes._ = main;
    } else if (L.type === "glow") {
      const { canvas, R } = glowCanvas(L);
      w = h = 2 * R;
      main = new THREE.Mesh(new THREE.PlaneGeometry(w * k, h * k), new THREE.MeshBasicMaterial({ map: texFromCanvas(canvas), transparent: true,
        depthWrite: false, blending: THREE.AdditiveBlending, color: new THREE.Color(L.color || "#ffd27a") }));
      main.position.set(...toLocal(k, L.at[0], L.at[1]), 0);
      meshes._ = main;
    } else if (L.type === "lights") {
      // 灯りの分解の層（python -m celkit lights で作る art/lights/<set>/）。灯りごとの光の層を、灯りの強さ（scene.json の lights）で足し引きする。
      //   casters: [{"layer": 人物の層, "foot": [x, y]（元の絵の px、足のまん中）, "lights": {"lampL": {"size": 0.3, "strength": 1}},
      //             "mirror": 0.3（濡れた所に映す濃さ）, "contact": 0.35（足もとの暗がり）, "softMax": 3（影のぼけの上限。段）}]。
      //   size は灯りの光る所の大きさ（m）。大きいほど、足から離れた所の影がぼける。人物は、この層と同じ奥行きに置く
      const dir = "art/lights/" + (L.set || L.id) + "/";
      const meta = await getJSON(dir + "meta.json");
      const [fw, fh] = meta.size;
      box = [0, 0, fw, fh];
      const M = mapper(L, box);
      celScale = M.celScale; w = fw * celScale; h = fh * celScale;
      const raw = async (f) => { const t = new THREE.Texture(await loadImage(BASE + dir + f)); t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
      const f16 = async (f) => {
        const buf = await fetch(BASE + dir + f).then((r) => { if (!r.ok) throw new Error(dir + f + " " + r.status); return r.arrayBuffer(); });
        const t = new THREE.DataTexture(new Uint16Array(buf), fw, fh, THREE.RGBAFormat, THREE.HalfFloatType);
        t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
      };
      const ids = meta.order, cam = meta.camera;
      const uni = {
        uBase: { value: await raw("base.png") }, uGround: { value: await raw("ground.png") },
        uF: { value: ids.map(() => new THREE.Vector3(1, 1, 1)) },
        uLpos: { value: ids.map((id) => new THREE.Vector3(...(meta.lights[id].pos || [0, 0, 0]))) },
        uLsize: { value: ids.map(() => 0.3) }, uShadow: { value: ids.map(() => 0) },
        uSize: { value: new THREE.Vector2(fw, fh) },
        uCam: { value: cam ? new THREE.Vector4(cam.focal, cam.cx ?? fw / 2, cam.horizon, cam.height) : new THREE.Vector4(1, 0, 1e9, 1) },
        uOpacity: { value: 1 }, uCast: { value: 0 }, uCel: { value: noHeight }, uCelRect: { value: new THREE.Vector4(0, 0, 1, 1) },
        uFoot: { value: new THREE.Vector3() }, uFootPx: { value: new THREE.Vector2() }, uPxPerM: { value: 1 },
        uMirror: { value: 0 }, uContact: { value: 0 }, uGlowC: { value: noHeight }, uGlowAmt: { value: new THREE.Vector3() }, uGlowOn: { value: 0 },
        uSoftMax: { value: 3 },
        uTrainOn: { value: 0 }, uTrain: { value: noHeight }, uNear: { value: noHeight }, uTrainRect: { value: new THREE.Vector4(0, 0, 1, 1) },
        uRailY: { value: 1e9 }, uTrainZ: { value: 1 }, uTrainFlip: { value: 0 }, uTrainWin: { value: 0.5 }, uTrainMirror: { value: 0 },
        uTrainLight: { value: 0 }, uTrainCol: { value: new THREE.Vector3(0.8, 0.9, 1.0) }, uTrainBright: { value: 1 },
        uTrainLit: { value: ids.map(() => new THREE.Vector3()) }, uTrainBeam: { value: 4 }, uTrainPuddle: { value: 0 }, uTrainRefl: { value: 1 },
      };
      for (let i = 0; i < ids.length; i++) uni["uL" + i] = { value: await f16(ids[i] + ".f16") };
      // 電車（"train"）: {"strip": "src/train/strip.png"（真横から見た 1 本の絵。下のはしが線路の面）, "meta": "src/train/strip.json",
      //   "near": "src/train/near.png"（電車より手前の物が白い型。元の絵の大きさ）, "rail": 1085（線路の面の高さ、元の絵の px）,
      //   "enter": 2.6（先頭が画面のはしに来る秒）, "speed": 12.5（m/秒）, "dir": -1（-1: 右から左へ。絵の左はしが先頭）,
      //   "mirror": 0.45（濡れた所に映す濃さ）, "light": 1（窓の光が地面に落ちる強さ）, "bright": 1, "window": 2.35（窓の高さ m）,
      //   "lit": {"lampL": 3, "lampR": 3}（灯りが電車の横腹に当たる強さ。色は meta.json の灯りの色。踏切の灯りは裏向きにもある）,
      //   "beam": 4（大きいほど、当たる所が灯りの正面にしぼられる）, "litColor": [1, 0.12, 0.06]（当たる光の色。なければ灯りの色）,
      //   "puddle": 0.9（水たまりで、映っていた向こうの物を電車の映りに入れ替える濃さ。near の G が白い所＝手前の物の映りは残す）,
      //   "reflect": 0.7（映った電車の明るさ）}
      let train = null;
      if (L.train) {
        if (!cam) throw new Error("電車を通すには、art.json の lights に camera（地面の形）が要ります");
        const TR = L.train;
        const tm = await getJSON("art/" + TR.meta);
        const artTex = async (f, mip) => {
          const t = new THREE.Texture(await loadImage(BASE + "art/" + f)); t.colorSpace = THREE.NoColorSpace;
          t.generateMipmaps = !!mip; t.minFilter = mip ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter; t.needsUpdate = true; return t;
        };
        uni.uTrain.value = await artTex(TR.strip, true);
        uni.uNear.value = await artTex(TR.near, false);
        const zt = (cam.height * cam.focal) / (TR.rail - cam.horizon), pxm = cam.focal / zt, kk = pxm / tm.px_per_m;
        const tw = tm.width * kk, th = tm.height * kk;
        Object.assign(uni.uRailY, { value: TR.rail }); uni.uTrainZ.value = zt;
        uni.uTrainFlip.value = (TR.dir ?? -1) > 0 ? 1 : 0;
        uni.uTrainWin.value = (TR.window ?? 2.35) / tm.height_m;
        uni.uTrainMirror.value = TR.mirror ?? 0.45; uni.uTrainLight.value = TR.light ?? 1; uni.uTrainBright.value = TR.bright ?? 1;
        if (TR.color) uni.uTrainCol.value.set(...TR.color);
        ids.forEach((id, i) => { const g = (TR.lit || {})[id] || 0, c = TR.litColor || meta.lights[id].color || [1, 1, 1]; uni.uTrainLit.value[i].set(c[0] * g, c[1] * g, c[2] * g); });
        uni.uTrainBeam.value = TR.beam ?? 4;
        // 水たまり（wet が高い所）の入れ替えの濃さと、映りの明るさ（水面は電車より暗く映す）。puddle を書かなければ試作と同じ
        uni.uTrainPuddle.value = TR.puddle ?? (TR.mirror ?? 0.45); uni.uTrainRefl.value = TR.reflect ?? 1;
        train = { spec: TR, tw, th, pad: tm.pad * kk, v: (TR.speed ?? 12.5) * pxm, enter: T(TR.enter ?? 0), dir: TR.dir ?? -1, zt, pxm };
        uni.uTrainRect.value.set(fw, TR.rail - th, tw, th);
      }
      // 動かす物（"props"。python -m celkit lights の props で背景から外した物）: {"armN": {"front": 1（電車より手前）,
      //   "keys": [[t, 角度（度。+ で先が上がる）, ease], ...]}}、"propMirror": 0.5（濡れた所に映す濃さ）
      let props = null;
      const pids = meta.props ? Object.keys(meta.props.items) : [];
      if (pids.length) {
        const PM = meta.props, [aw, ah] = PM.size;
        const buf = await fetch(BASE + dir + "props.f16").then((r) => { if (!r.ok) throw new Error(dir + "props.f16 " + r.status); return r.arrayBuffer(); });
        const t = new THREE.DataTexture(new Uint16Array(buf), aw, ah, THREE.RGBAFormat, THREE.HalfFloatType);
        t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true;
        uni.uProps = { value: t }; uni.uPropsSize = { value: new THREE.Vector3(aw, ah, PM.cell) };
        uni.uPropBox = { value: pids.map((id) => new THREE.Vector4(...PM.items[id].box)) };
        uni.uPropP = { value: pids.map((id) => new THREE.Vector4(...PM.items[id].pivot, PM.items[id].ground, PM.items[id].row)) };
        uni.uPropAng = { value: pids.map(() => 0) };
        uni.uPropFront = { value: pids.map((id) => ((L.props || {})[id] || {}).front ? 1 : 0) };
        uni.uPropMirror = { value: L.propMirror ?? 0.5 };
        props = pids.map((id) => {
          const ps = (L.props || {})[id] || {};
          return { id, tip: PM.items[id].tip, keys: toKeys(ps.keys, `層 ${L.id} の props の ${id} の keys`, T) };
        });
      }
      const mat = new THREE.ShaderMaterial({ uniforms: uni, vertexShader: VS_UV, fragmentShader: LIGHTS_FS(ids.length, pids.length), transparent: true, depthWrite: false });
      main = new THREE.Mesh(new THREE.PlaneGeometry(w * k, h * k), mat);
      main.position.set(...toLocal(k, M.cx, M.cy), 0);
      meshes._ = main;
      lset = { ids, uni, meta, M, fw, fh, train, props };
    } else if (L.type === "particles") {
      particles = makeParticles(L, k);
      main = particles.mesh; meshes._ = main; w = W; h = H;
    } else if (L.type === "puffs") {
      // だんご煙も、時刻で描き直す層として粒の層と同じ所で動かす（update(t)）
      particles = makePuffs(L, k);
      main = particles.mesh; meshes._ = main; [w, h] = particles.area.slice(2);
    } else if (L.type === "lamps" || L.loop) {
      // 横に流れ続ける層（引き背景）: 絵を横に並べて、テクスチャをずらす
      let canvas, srcBox;
      if (L.type === "lamps") {
        canvas = lampsCanvas(L);
        srcBox = [0, L.y - (L.height || 80) / 2 / S, canvas.width / S, (L.height || 80) / S];
      } else {
        const cel = index.cels[L.cel];
        const im = await loadImage(BASE + "art/" + cel.file);
        const gap = (L.loop.gap || 0);
        canvas = document.createElement("canvas"); canvas.width = im.width + gap; canvas.height = im.height;
        const g = canvas.getContext("2d"); if (L.blur) g.filter = `blur(${L.blur}px)`; g.drawImage(im, 0, 0);
        srcBox = cel.box;
      }
      const M = mapper(L, [0, srcBox[1], index.frame[0], srcBox[3]]);
      celScale = M.celScale;
      const tileW = canvas.width * celScale, cover = W * (L.cover || 2.4);
      w = cover; h = canvas.height * celScale;
      const tex = texFromCanvas(canvas);
      tex.wrapS = THREE.RepeatWrapping; tex.repeat.set(cover / tileW, 1);
      main = new THREE.Mesh(new THREE.PlaneGeometry(cover * k, h * k), material(tex, lit, { shift }));
      main.position.set(...toLocal(k, M.cx, M.cy), 0);
      meshes._ = main;
      loop = { tex, tileW, speed: (L.loop || L).speed || 0, step: (L.loop || L).step || 1, with: (L.loop || L).with, k: (L.loop || L).k, steps: (L.loop || L).steps };
      // loop.start: 始めの位置（絵の px）。流れの途中のどこから見せるかを決める（空の太陽の下に、山の低い所を置く、など）
      loop.start = ((L.loop && L.loop.start) || 0) * celScale;
      // loop.keys: [[t, 速さ, ease], ...] … 流れる速さを時刻で替える（立ち止まった人にカメラが合わせて止まる、など）。流れた量は速さを足し合わせる
      const speeds = toKeys(L.loop?.keys, `層 ${L.id} の loop の keys`, T);
      if (speeds) loop.dist = distTable(speeds);
    } else if (L.type === "window") {
      // 窓の外の景色（遠近つき）。cel: 横につながる帯の絵（art.json の seamless）、vp: 消える点（元の絵の px）、
      //   side: "left"（左の壁）/ "right"、h: [帯の上, 帯の下]（壁の高さ: (vp.y − y) / |vp.x − x|）、f: 奥行きの倍率（カメラの焦点距離 px）、
      //   speed: 流れる速さ（帯の絵の px/秒。+ で奥から手前へ）、keys: [[t, 速さ, ease]]（駅で止まる、など）、step: コマ打ち、start: 始めの位置（px）
      //   帯の下より下は、帯のいちばん下の行をのばす。上は帯の絵の透明（空の層が見える）
      const cel = index.cels[L.cel];
      if (!cel) throw new Error("セルがありません: " + L.cel);
      const im = await loadImage(BASE + "art/" + cel.file);
      const c = document.createElement("canvas"); c.width = im.width; c.height = im.height; c.getContext("2d").drawImage(im, 0, 0);
      const tex = texFromCanvas(c);
      tex.wrapS = THREE.RepeatWrapping; tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
      const M = mapper(L, box);
      celScale = M.celScale;
      w = index.frame[0] * celScale; h = index.frame[1] * celScale;
      const u = {
        uVP: { value: new THREE.Vector2(...L.vp) }, uFrame: { value: new THREE.Vector2(index.frame[0], index.frame[1]) },
        uH: { value: new THREE.Vector2(...L.h) }, uSide: { value: L.side === "right" ? -1 : 1 }, uF: { value: L.f || 1200 },
        uAsp: { value: im.width / im.height }, uOff: { value: 0 }, uClip: { value: 0 },
      };
      const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false });
      mat.onBeforeCompile = (sh) => {
        Object.assign(sh.uniforms, u);
        sh.fragmentShader = WIN_GLSL + sh.fragmentShader.replace("#include <map_fragment>", WIN_MAP);
      };
      mat.customProgramCacheKey = () => "window";
      main = new THREE.Mesh(new THREE.PlaneGeometry(w * k, h * k), mat);
      main.position.set(...toLocal(k, M.cx, M.cy), 0);
      meshes._ = main;
      win = { u, tileW: im.width, speed: L.speed || 0, step: L.step || 1, start: L.start || 0 };
      const speeds = toKeys(L.keys, `層 ${L.id} の keys`, T);
      if (speeds) win.dist = distTable(speeds);
    } else {
      // ふつうのセル、またはポーズで差し替えるセル
      //   poses: "neko" … art.json の poses[] の名前。描かせた原画と中割り（celkit draw）も含めて、全部のポーズを使う
      const poseMap = resolvePoses(L) || { _: L.cel };
      const wantsCut = (L.parts || []).some((P) => partCut[P.part]);   // 下の絵を削る部品がある
      // 繰り返しの絵（歩き）は、1 枚ずつ横にずらして置く（踏んでいる足が 1 枚ごとに同じだけ動くように。art.py の offsets）
      const pset = typeof L.poses === "string" ? (index.poseSets || {})[L.poses] : null, offX = {};
      for (const C of Object.values((pset && pset.cycles) || {})) (C.offsets || []).forEach((o, i) => { offX[C.poses[i]] = o; });
      if (L.rig) rig = makeRig(L.rig);
      if (L.swing) swing = makeSwing(L.swing);
      const net = rig || swing;   // 網で曲げる層
      for (const [pose, celName] of Object.entries(poseMap)) {
        const cel = index.cels[celName];
        if (!cel) throw new Error("セルがありません: " + celName);
        const im = await loadImage(BASE + "art/" + cel.file);
        const { canvas, pad } = imageToCanvas(im, L.blur || 0);
        const M = mapper(L, cel.box, main ? box : cel.box);   // box は、はじめのポーズの範囲
        celScale = M.celScale;
        const mw = canvas.width * celScale, mh = canvas.height * celScale;
        const hmap = lit ? heightMap(canvas) : null;
        // glow: [{"src": "src/woman_red_frame.png"（元の絵の大きさ。セルと同じ所を切り出す）, "light": ["lampL", "lampR"] か {"lampL": 0.6, "lampR": 1}, "gain": 1}]
        //   灯りに照らされた分の光の絵（リニアの値を sRGB で 8 bit にしたもの）。灯りの強さの和 × gain をかけて、セルの色に足す
        const glows = [];
        for (const G of [].concat(L.glow || [])) {
          // src に {cel}・{pose} を書くと、ポーズごとの絵（差し替える絵ごとに光の当たり方が違うとき）
          const gim = await loadImage(BASE + "art/" + G.src.replace("{cel}", celName).replace("{pose}", pose));
          const gc = document.createElement("canvas"); gc.width = canvas.width; gc.height = canvas.height;
          gc.getContext("2d").drawImage(gim, cel.box[0] - pad, cel.box[1] - pad, canvas.width, canvas.height, 0, 0, canvas.width, canvas.height);
          glows.push({ tex: texFromCanvas(gc), spec: G, amt: { value: new THREE.Vector3() } });
        }
        const geo = net ? new THREE.PlaneGeometry(mw * k, mh * k, net.grid[0], net.grid[1]) : new THREE.PlaneGeometry(mw * k, mh * k);
        const m = new THREE.Mesh(geo, material(texFromCanvas(canvas), lit, { shift, hmap, cut: wantsCut, glow: glows }));
        const offPx = (offX[pose] || 0) * celScale;
        m.position.set(...toLocal(k, M.cx + offPx, M.cy), 0);
        Object.assign(m.userData, { cel, M, pad, hmap, offPx, size: [mw * k, mh * k], glows, canvasSize: [canvas.width, canvas.height] });
        if (net) {
          // 網の点ごとに、元の絵の中の位置を覚えておく
          const pos = geo.attributes.position, u = celScale * k, n = pos.count;
          const fx = new Float32Array(n), fy = new Float32Array(n);
          for (let i = 0; i < n; i++) {
            fx[i] = cel.box[0] - pad + pos.getX(i) / u + canvas.width / 2;
            fy[i] = cel.box[1] - pad + canvas.height / 2 - pos.getY(i) / u;
          }
          m.userData.rig = { base: pos.array.slice(), fx, fy, u };
          // 網の線（showGrid か、説明のパートの grid で見せる）
          const wire = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: 0xf2b544, wireframe: true, transparent: true, opacity: 0.45, depthWrite: false }));
          wire.renderOrder = 999; wire.visible = !!(rig && rig.show); m.add(wire); m.userData.wire = wire;
        }
        meshes[pose] = m;
        if (!main) { main = m; w = mw; h = mh; box = cel.box; }
      }
    }
    const od = L.drawAt ?? d;   // 描く順の奥行き（ふつうは置いた奥行きと同じ）
    for (const m of Object.values(meshes)) { m.renderOrder = -od * 10; group.add(m); }
    group.renderOrder = -od + i * 1e-6;   // 奥行きが同じ層は、layers に並べた順に重ねる（あとの層が手前）。斜めから撮っても、うしろの層が前に出ない

    // 部品（口・目・字など）
    //   at: セルの中の px（ふつうの層） / atFrame: 元の絵の中の px（ポーズの層。ポーズごとの顔のずれを足す）
    const parts = [];
    for (const P of L.parts || []) {
      let pm;
      if (P.type === "text") {
        pm = new THREE.Mesh(new THREE.PlaneGeometry(P.size[0] * celScale * k, P.size[1] * celScale * k), material(texFromCanvas(textCanvas(P)), lit, { shift }));
      } else {
        const set = partTex[P.part];
        if (!set) throw new Error("部品がありません: " + P.part);
        const first = Object.values(set)[0];
        const sc = (P.scale || 1) * celScale * k;
        // mesh: [横, 縦]（true なら [8, 24]）… 部品にも網をかぶせ、網の点ごとに、下の絵のその場所の動きと、骨の動き（骨の region の重み）を足す。
        //   房のように長い部品を、根もとは頭に付けたまま、毛先ほど骨（ばね）で遅らせる
        const pg = P.mesh ? (P.mesh === true ? [8, 24] : P.mesh) : null;
        pm = new THREE.Mesh(pg ? new THREE.PlaneGeometry(first.w * sc, first.h * sc, pg[0], pg[1]) : new THREE.PlaneGeometry(first.w * sc, first.h * sc), material(first.tex, lit, { shift }));
        if (pg) {   // 網の点ごとに、部品の真ん中からのずれ（元の絵の px）を覚えておく
          const pos = pm.geometry.attributes.position, u = celScale * k;
          pm.userData.net = { base: pos.array.slice(), dx: Array.from({ length: pos.count }, (_, i) => pos.getX(i) / u), dy: Array.from({ length: pos.count }, (_, i) => -pos.getY(i) / u) };
        }
        // 色を掛ける部品（頬の赤みなど。白は何も変えない）
        if (index.parts[P.part].blend === "multiply") { pm.material.blending = THREE.MultiplyBlending; pm.material.premultipliedAlpha = true; pm.userData.multiply = true; }
        pm.userData.set = set;
        pm.userData.byPose = partTexByPose[P.part] || null;
        pm.userData.cuts = partCut[P.part] || null;
      }
      // ポーズごとの置き場所
      const place = {}, placeF = {};
      for (const [pose, m] of Object.entries(meshes)) {
        const ud = m.userData || {};
        // poses: ["knit"] … そのポーズのときだけ出す（目を閉じた絵のポーズに、開いた目の部品を重ねないため）
        if (P.poses && !P.poses.includes(pose)) { place[pose] = null; continue; }
        if (!ud.M) { place[pose] = toLocal(k, P.at[0], P.at[1]); continue; }
        let fx, fy;
        if (P.atFrame) {
          const face = ud.cel.face;
          if (face === null) { place[pose] = null; continue; }
          const anchor = P.atFrame === "anchor" ? index.parts[P.part].anchor : P.atFrame;
          fx = anchor[0] + (face ? face[0] : 0); fy = anchor[1] + (face ? face[1] : 0);
        } else { fx = ud.cel.box[0] + P.at[0]; fy = ud.cel.box[1] + P.at[1]; }
        const q = ud.M.pt(fx, fy);
        place[pose] = toLocal(k, q[0] + (ud.offPx || 0), q[1]);
        placeF[pose] = [fx, fy];
      }
      pm.userData.place = place;
      pm.userData.placeF = placeF;
      // 部品の下のセルの「ふくらみ」をポーズごとに読んでおく（帯の曲がりを顔と合わせる）
      const hAt = {};
      for (const [pose, m] of Object.entries(meshes)) {
        const ud = m.userData || {}, at = place[pose];
        if (!ud.hmap || !at) continue;
        const u = (at[0] - m.position.x) / ud.size[0] + 0.5, v = 0.5 - (at[1] - m.position.y) / ud.size[1];
        const px = Math.min(ud.hmap.w - 1, Math.max(0, Math.floor(u * ud.hmap.w))), py = Math.min(ud.hmap.h - 1, Math.max(0, Math.floor(v * ud.hmap.h)));
        hAt[pose] = ud.hmap.data[(py * ud.hmap.w + px) * 4 + 3] / 255;
      }
      pm.userData.hAt = hAt;
      const p0 = Object.values(place).find((v) => v) || [0, 0];
      pm.position.set(p0[0], p0[1], 0.002 * (parts.length + 1));
      pm.renderOrder = -od * 10 + 1 + parts.length;   // 描く順（drawAt）を変えた層でも、部品は自分の絵のすぐ上に
      group.add(pm);
      parts.push({ spec: P, mesh: pm });
    }

    // 撮影台の見せ方用: 枠と名札
    const fw = Math.min(w, W * 1.02), fh = Math.min(h, H * 1.02);
    const frameLine = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(fw * k, fh * k)),
      // depthWrite: false … 見えない枠（opacity 0）でも奥行きを書くと、同じ奥行きに置いたあとの層に、枠の形の穴があく
      new THREE.LineBasicMaterial({ color: 0xf2b544, transparent: true, opacity: 0, depthWrite: false }));
    frameLine.position.set(main.position.x, main.position.y, 0.004); group.add(frameLine);
    let tag = null;
    if (L.label) {
      const c = textCanvas({ text: trText(L, "label"), size: [900, 110], color: "#f2b544", font: '700 64px "Yu Gothic UI", sans-serif' });
      tag = new THREE.Mesh(new THREE.PlaneGeometry(900 * k * 0.8, 110 * k * 0.8), new THREE.MeshBasicMaterial({ map: texFromCanvas(c), transparent: true, opacity: 0, depthWrite: false }));
      tag.position.set(main.position.x, main.position.y + (fh / 2) * k + 70 * k, 0.01);
      tag.renderOrder = 1000;
      const mg = document.createElement("canvas").getContext("2d"); mg.font = '700 64px "Yu Gothic UI", sans-serif';
      tag.userData = { home: tag.position.clone(), w: Math.min(900, mg.measureText(trText(L, "label")).width) * k * 0.8, h: 74 * k * 0.8 };   // 字だけの幅と高さ
      group.add(tag);
    }
    // [t, 名前, コマ数, 何枚目から]（4 つ目は繰り返しの絵だけ。並んで歩く 2 人の歩みをずらす）
    let poseKeys = L.pose ? withBetweens(L, L.pose.map(([t, v, step, from]) => ({ t: T(t), v, step: step ?? undefined, from })).sort((a, b) => a.t - b.t)) : null;
    // yawPoses: {"sheet": "akari.head", "poses": [[0, "front"], [-7, "turnL1"], ...], "step": 2}
    //   気持ちの辞書が書き出した顔の向き（tracks.<人>.bones.<骨>.yaw、度。画面の右がプラス。celkit/mood.py）を step コマごとに読み、
    //   いちばん近い角度の絵（poses の名前）を見せる。動き出し・止まりの速さは、顔の向きのキーの動き（気持ちの辞書）で出る。
    //   向いた顔はメッシュで回さず、描いた絵（原画と中割り）で差し替える。
    //   その場で動かすとき（live）は、live.js が 1 コマずつ書く顔の向き（bone(人, 骨).yaw）を、映すときに step コマごとに読む（yawLive）。
    //   ライブ（celkit live）でも同じに替える
    let yawLive = null;
    if (L.yawPoses) {
      const Y = L.yawPoses, [w, n] = Y.sheet.split(".");
      const step = Math.max(1, Y.step || 2);
      const near = (y) => Y.poses.reduce((b, p) => (Math.abs(p[0] - y) < Math.abs(b[0] - y) ? p : b))[1];
      if (LIVE) {
        const hb = LIVE_ENGINE.bone(w, n);
        // その場で動かすときは、顔の部品のある絵（cast.<人>.body.yaw.stops の角度。正面と 3 枚目の 14 度）だけで向きを替える。
        //   部品のない中割り（7 度など）は描いた目・頬・口のままなので、閉じた目や照れの赤みのときに通ると、
        //   2 コマだけ開いた目・赤みのない頬がちらついてしまう
        const stops = (((LIVE_ENGINE.people || {})[w]) || {}).yawStops;
        const lp = stops ? Y.poses.filter((p) => stops.some((s) => Math.abs(Math.abs(p[0]) - Math.abs(s)) < 0.01)) : [];
        const nearLive = lp.length ? (y) => lp.reduce((b, p) => (Math.abs(p[0] - y) < Math.abs(b[0] - y) ? p : b))[1] : near;
        // 絵が 2 枚だけなので、向き始めてすぐ戻る所（照れの文のすぐあとに別の気持ちの文）では、2 コマだけ 14 度へ行って戻り、
        //   首がぴくっとした。替えた絵が liveHold 段（step コマずつ。既定 3 段 = 6 コマ）続かないときは、前の絵のままにする。
        //   先の向きは live.js が AHEAD 秒先まで書いてあるので、遅れずに決められる
        const hold = Math.max(1, Y.liveHold ?? 3), raw = (i) => nearLive(hb.yaw((i * step) / fps) || 0);
        let last = null;
        if (hb.yaw) yawLive = (t) => {
          const i = Math.floor((t * fps) / step);
          if (last && last.i === i) return last.v;
          let v = raw(i);
          if (last && last.i === i - 1 && v !== last.v) for (let k = 1; k < hold; k++) if (raw(i + k) !== v) { v = last.v; break; }
          last = { i, v };
          return v;
        };
        else console.warn(`yawPoses: ${Y.sheet} の顔の向きがありません（cast.${w}.body.yaw を書いた人だけ、live.js が書く）`);
      } else {
        const raw = ((((sheet.tracks[w] || {}).bones || {})[n] || {}).yaw) || [];
        const yk = raw.map(([t, v, e]) => ({ t, v, ease: e }));
        const out = [];
        for (let f = 0; f < sheet.frames; f += step) {
          const pose = near(yk.length ? sample(yk, f / fps) : 0);
          if (!out.length || out[out.length - 1].v !== pose) out.push({ t: f / fps, v: pose });
        }
        poseKeys = out;
      }
    }
    const walk = poseKeys && poseKeys.walk && poseKeys.walk.length ? { keys: poseKeys.walk, scale: celScale } : null;
    layers.push({ spec: L, group, mesh: main, meshes, parts, frameLine, tag, depth: d, k, base: group.position.clone(), loop, poseKeys, yawLive, rig, particles, walk, win, swing, lset });
  }

  // 灯りの分解の層に、影と映り込みを落とす人物（casters）をつなぐ
  for (const Lr of layers) {
    const C = Lr.lset && (Lr.spec.casters || [])[0];
    if (!C) continue;
    const src = layers.find((x) => x.spec.id === C.layer);
    if (!src) throw new Error("casters の層がありません: " + C.layer);
    const { uni, meta, M: bm, fw, fh, ids } = Lr.lset, cam = meta.camera;
    if (!cam) throw new Error("影を落とすには、art.json の lights に camera（地面の形）が要ります");
    // ポーズで絵を差し替える人物は、見えている絵に合わせて毎コマつなぎ直す（"feet": {"ポーズ": [x, y]} で足もとも替える。歩くとき）
    const bind = (pose) => {
      const m = src.meshes[pose] || src.meshes._ || Object.values(src.meshes)[0], ud = m.userData;
      // 人物の層の動き（anim の x・y・scale。画面のまん中まわりに大きさを変える）も入れて、出力の px で動かす
      const gs = src.group.scale.x, gx = src.group.position.x / src.k, gy = src.group.position.y / src.k;
      const mvx = (o) => W / 2 + gx + gs * (o - W / 2), mvy = (o) => H / 2 - gy + gs * (o - H / 2);
      // 人物の絵（台紙ごと）の場所を、灯りの層の元の絵の px で
      const [cwp, chp] = ud.canvasSize, sc = ud.M.celScale * gs;
      const ocx = mvx(ud.M.cx + (ud.offPx || 0)), ocy = mvy(ud.M.cy);
      const left = (ocx - (cwp * sc) / 2 - bm.cx) / bm.celScale + fw / 2, top = (ocy - (chp * sc) / 2 - bm.cy) / bm.celScale + fh / 2;
      uni.uCelRect.value.set(left, top, (cwp * sc) / bm.celScale, (chp * sc) / bm.celScale);
      const [fx0, fy0] = (C.feet || {})[pose] || C.foot;
      const fx = (mvx(bm.cx + (fx0 - fw / 2) * bm.celScale) - bm.cx) / bm.celScale + fw / 2;
      const fy = (mvy(bm.cy + (fy0 - fh / 2) * bm.celScale) - bm.cy) / bm.celScale + fh / 2;
      const dd = fy - cam.horizon, z = (cam.height * cam.focal) / dd;
      uni.uFoot.value.set(((fx - (cam.cx ?? fw / 2)) * cam.height) / dd, -cam.height, z);
      uni.uFootPx.value.set(fx, fy);
      uni.uPxPerM.value = cam.focal / z;
      uni.uCel.value = m.material.map;
      if (ud.glows && ud.glows.length) { uni.uGlowC.value = ud.glows[0].tex; uni.uGlowAmt.value.copy(ud.glows[0].amt.value); uni.uGlowOn.value = 1; }
      return m;
    };
    bind(src.meshes._ ? "_" : Object.keys(src.meshes)[0]);
    Lr.lset.caster = { src, bind };
    uni.uCast.value = 1;
    uni.uMirror.value = C.mirror ?? 0.3;
    uni.uContact.value = C.contact ?? 0.35;
    uni.uSoftMax.value = C.softMax ?? 3;
    ids.forEach((id, i) => {
      const o = (C.lights || {})[id];
      uni.uShadow.value[i] = o ? (o.strength ?? 1) : 0;
      uni.uLsize.value[i] = o ? (o.size ?? 0.12) : 0.12;
    });
  }

  // 分解したときの並び: 奥から順に同じ間隔（spreadGap）。focus に近い層をそのまま focus に置く
  {
    const order = [...layers].sort((a, b) => b.depth - a.depth);
    const fr = order.reduce((best, L, i) => (Math.abs(L.depth - focus) < Math.abs(order[best].depth - focus) ? i : best), 0);
    order.forEach((L, i) => { L.even = (gap) => Math.max(1, focus + (fr - i) * gap); });
  }

  // ---------- 動き（層ごとの x・y・scale・opacity・rot） ----------
  //   keys: [[t, v, ease]]                 キーで動かす
  //   bumps: {every, pair, amp, decay, from, to, sound}   ガタン・ゴトンのような短い揺れ（pair 秒あけて 2 回）
  //   wave: {amp, period, phase, from, to, fade}   ゆっくり揺れる（いくつか並べると、時刻で揺れ方を替えられる）
  //   layer か layers（複数）で層を選ぶ
  need(unset(view.anim) || Array.isArray(view.anim), 'anim は、[{"layer": "層の名前", "prop": "x", ...}, ...] の並び', view.anim);
  for (const [i, A] of (view.anim || []).entries())
    need(isMap(A) && isText(A.prop) && (A.layers?.length ? Array.isArray(A.layers) && A.layers.every(isText) : isText(A.layer)),
      `anim の ${i + 1} つ目は、{"layer": "層の名前", "prop": "x", ...} のような形（いくつかの層なら "layers": ["層 1", "層 2"]。layer か layers と、prop が要ります）`, A);
  const anim = {};
  const bumpTimes = [];
  // 数で書く所の点検（bgguide.py の _nums と同じ決まり・同じ文）。null は、書いていないのと同じ。書きまちがいの数は、層が消えたり、見立てとずれたりする
  function nums(where, o, need, may) {
    if (typeof o !== "object" || !o || Array.isArray(o)) throw new Error(`${where}は、{ } で書いてください`);
    for (const k of [...need, ...may])
      if (o[k] == null ? need.includes(k) : typeof o[k] !== "number") throw new Error(`${where}: ${k} は、数で書いてください（いまは ${JSON.stringify(o[k] ?? null)}）`);
  }
  for (const A of view.anim || []) {
    const ids = A.layers?.length ? A.layers : [A.layer], who = `${ids.join("・")} の ${A.prop}`;
    // wave は 1 つか、いくつか（[{...}, {...}]）。from・to（時刻）の間だけ揺らす（fade 秒で出入り。歩く・止まる・走るで揺れを替える）
    const ws = A.wave == null || A.wave === false ? [] : [].concat(A.wave);
    for (const w of ws) {
      nums(`anim の wave（${who}）`, w, ["amp", "period"], ["phase", "fade"]);
      if (!w.period) throw new Error(`anim の wave（${who}）: period（1 回揺れる秒）は、0 でない数で書いてください`);
    }
    const waves = ws.map((w) => ({ ...w, t0: w.from != null ? T(w.from) : -Infinity, t1: w.to != null ? T(w.to) : Infinity, fade: w.fade ?? 0.12 }));
    const tr = { keys: A.keys != null ? toKeys(A.keys, `anim（${who}）の keys`, T) : null, wave: waves.length ? waves : null, bumps: null };
    if (A.bumps != null && A.bumps !== false) {
      const B = A.bumps;
      nums(`anim の bumps（${who}）`, B, ["amp"], ["every", "pair", "decay", "offset", "seed", "gain"]);
      if (B.every != null && !(B.every > 0))   // 0 か負だと、並べる所が終わらない
        throw new Error(`anim の bumps（${who}）: every（何秒おきか）は、0 より大きい数で書いてください（いまは ${B.every}）`);
      const t0 = T(B.from ?? 0), t1 = T(B.to ?? "end"), list = [];
      const r = rng(B.seed || 11);
      for (let t = t0 + (B.offset || 0.3); t < t1; t += (B.every ?? Infinity) * (0.9 + r() * 0.2)) {   // every がなければ 1 回だけ
        list.push(t); if (B.pair) list.push(t + B.pair);
      }
      list.sort((a, b) => a - b);   // pair が every より長いと、2 発目が次の 1 発目より後になる
      tr.bumps = { ...B, list };
      if (B.sound && !bumpTimes.length) for (const t of list) bumpTimes.push({ t, file: B.sound, gain: B.gain || 0.5 });
    }
    for (const id of ids) (anim[id] ||= {})[A.prop] = tr;
  }
  function animValue(tr, t, dflt) {
    if (!tr) return dflt;
    let v = tr.keys ? sample(tr.keys, t) : dflt;
    if (tr.wave) for (const w of tr.wave) {
      if (t < w.t0 || t > w.t1) continue;
      const e = w.fade > 0 ? Math.min(1, (t - w.t0) / w.fade, (w.t1 - t) / w.fade) : 1;
      v += w.amp * e * Math.sin(((t / w.period) + (w.phase || 0)) * Math.PI * 2);
    }
    if (tr.bumps) {
      const B = tr.bumps;
      for (const tb of B.list) {
        if (tb > t) break;
        const x = t - tb;
        if (x < (B.decay || 0.1) * 5) v += B.amp * Math.min(1, x / 0.025) * Math.exp(-x / (B.decay || 0.1));
      }
    }
    return v;
  }

  // ---------- カメラ ----------
  // camKeysOf: カメラのキーの表 → (t) => {x, y, zoom, orbit, tilt, roll}
  const CAM_PROPS = ["x", "y", "zoom", "orbit", "tilt", "roll"];
  const CAM_DFLT = { x: 0, y: 0, zoom: 1, orbit: 0, tilt: 0, roll: 0 };
  function camKeysOf(list, tf, where = "camera") {
    const K = {};
    if (unset(list)) list = [{ t: 0 }];
    need(Array.isArray(list) && list.every((c) => c && typeof c === "object" && !Array.isArray(c)), `${where} は、[{"t": 0, "zoom": 1}, ...] の並び`, list);
    list.forEach((c, i) => {
      need(c.t != null, `${where} の ${i + 1} つ目: t は、時刻`, null);
      for (const p of CAM_PROPS) if (c[p] != null) {
        need(typeof c[p] === "number" && (p !== "zoom" || c[p] > 0), `${where} の ${i + 1} つ目: ${p} は、${p === "zoom" ? "0 より大きい数（1 で画面ちょうど）" : "数"}`, c[p]);
        (K[p] ||= []).push({ t: tf(c.t), v: c[p], ease: c.ease });
      }
    });
    for (const p in K) K[p].sort((a, b) => a.t - b.t);
    return (t) => Object.fromEntries(CAM_PROPS.map((p) => [p, K[p] ? sample(K[p], t) : CAM_DFLT[p]]));
  }
  const viewCam = camKeysOf(view.camera, T);
  const storyCam = camKeysOf(scene.camera, T);   // 本編のカメラ（撮り方を変えた view でも、本編はこれ）
  const cam = (p, t) => viewCam(t)[p];
  const boundLayers = [].concat(view.cameraBounds || []).map((id) => layers.find((L) => L.spec.id === id)).filter(Boolean);

  // カメラを置く（focus の面を基準に、pan・寄り・回り込み）。spread が 0 で回り込みがないときは、cameraBounds で絵の外を映さない
  function placeCamera(C, spread, cameraObj = camera) {
    const kx = kAt(focus);
    const target = new THREE.Vector3(C.x * kx, -C.y * kx, -focus);
    const dist = focus / C.zoom;
    const yaw = (C.orbit * Math.PI) / 180, pitch = (C.tilt * Math.PI) / 180;
    cameraObj.position.set(target.x + dist * Math.sin(yaw) * Math.cos(pitch), target.y + dist * Math.sin(pitch), target.z + dist * Math.cos(yaw) * Math.cos(pitch));
    if (boundLayers.length && Math.abs(C.orbit) < 0.5 && Math.abs(C.tilt) < 0.5 && spread === 0) {
      const tanH = Math.tan((fov * Math.PI) / 360);
      let sx = 0, sy = 0;
      for (const L of boundLayers) {
        const D = cameraObj.position.z + L.depth;
        const hh = D * tanH, hw = hh * (W / H);
        const m = L.mesh, gw = m.geometry.parameters.width / 2, gh = m.geometry.parameters.height / 2;
        const x0 = L.base.x + m.position.x - gw, x1 = L.base.x + m.position.x + gw;
        const y0 = L.base.y + m.position.y - gh, y1 = L.base.y + m.position.y + gh;
        const cx = cameraObj.position.x + sx, cy = cameraObj.position.y + sy;
        if (x1 - x0 <= 2 * hw) sx += (x0 + x1) / 2 - cx; else if (cx - hw < x0) sx += x0 - (cx - hw); else if (cx + hw > x1) sx += x1 - (cx + hw);
        if (y1 - y0 <= 2 * hh) sy += (y0 + y1) / 2 - cy; else if (cy - hh < y0) sy += y0 - (cy - hh); else if (cy + hh > y1) sy += y1 - (cy + hh);
      }
      cameraObj.position.x += sx; cameraObj.position.y += sy; target.x += sx; target.y += sy;
    }
    cameraObj.up.set(Math.sin((C.roll * Math.PI) / 180), Math.cos((C.roll * Math.PI) / 180), 0);
    cameraObj.lookAt(target);
  }

  // ---------- 説明のパート（views の after）: 本編のあとに足す、カメラや光の見せ方 ----------
  //   after: [{ title, dur, play: [from, to]（本編のどこを流すか）, gain（その間の音の大きさ）,
  //             camera: [{t: 区切りの中の秒, orbit, tilt, zoom, x, y}] か "story"（本編のカメラのまま）, spread: [[t, 0〜1]],
  //             frustum: true（本編のカメラの写る範囲を線で描き、右上に本編のカメラの絵を出す。frustumUntil: 秒 で、そこから消す）,
  //             winClip: true（窓の外の層を分解して横から見るとき、帯の下にのびた筋を消す。spread が 0 に戻ると元どおり）,
  //             compare: "lighting"（左を光なし、右を光ありで並べる）, lines: [[t, "説明の文"], ...],
  //             speed: 0.5（本編をゆっくり流す）, soundFrom: 本編の時刻（音だけをそこから取る。ゆっくり流す所で台詞が流れないように）,
  //             grid: ["baa"]（このパートの間だけ、その層の網を黄色い線で見せる）, labels: 0（層の枠と名札を出さない）,
  //             compare: "layers", hide: ["sun_glow"]（境目の左を、その層を外して描く。leftLabel・rightLabel で名札）,
  //             panel: { frames: ["making/a1.png", ...], hold: 0.2, rect: [x, y, w, h], veil: 0.45 }（絵を順に替えて画面に重ねる。下絵と描けた絵を並べるなど。veil でうしろを暗く）,
  //             soundFile: "sfx/insects.wav"（音を本編ではなくこのファイルの soundFrom 秒から取る）,
  //             reveal: [[1.0, "sky"], [2.6, ["town_left", "town_right"]], ...]（書いた層だけを、その秒から 1 枚ずつ、上から置くように出す。
  //               revealFade: 出る秒数, revealDrop: 上から下りる px, revealHold: 置いたばかりの層の枠と名札を明るくする秒数（名札はその層だけに出す。2 つ以上いっしょに置くときは、同じ所に重なるので出さない）,
  //               revealDim: 置いてから revealHold 秒たった層の濃さ（0〜1。書かなければ下げない。右上の絵は下げない）） }]
  //   camera のキーは、回り込む（orbit・tilt）パートでは最初のキーにも orbit: 0, tilt: 0 を書く（書かないと、最初から回り込んだ形になる）
  const segs = [];
  {
    let t0 = baseDur;
    for (const S of view.after || []) {
      const p0 = T(S.play ? S.play[0] : 0);
      const seg = { ...S, start: t0, p0, p1: S.play ? T(S.play[1]) : p0 + S.dur * (S.speed || 1), gridIds: new Set(S.grid || []) };
      if (S.panel) seg.panelImgs = await Promise.all((S.panel.frames || []).map((f) => loadImage(BASE + f)));
      seg.cam = S.camera === "story" || !S.camera ? null : camKeysOf(S.camera, (x) => x, "after の camera");
      seg.spreadKeys = toKeys(S.spread, "after の spread");
      // reveal: [[秒, "層の id" か ["id", ...]], ...] … そのパートでは、書いた層だけを、書いた秒から 1 枚ずつ出す
      if (S.reveal) {
        seg.revealAt = new Map();
        seg.revealSteps = S.reveal.map(([t, ids]) => ({ t, ids: new Set([].concat(ids)) })).sort((a, b) => a.t - b.t);
        for (const st of seg.revealSteps) for (const id of st.ids) seg.revealAt.set(id, st.t);
      }
      segs.push(seg);
      t0 += S.dur;
    }
  }
  const duration = baseDur + segs.reduce((a, s) => a + s.dur, 0);
  // reveal で、いちばん新しく置いた層（置いてから revealHold 秒のあいだ）。それ以外のときは null
  function revealFresh(seg, u) {
    if (!seg.revealSteps) return null;
    const st = [...seg.revealSteps].reverse().find((x) => x.t <= u);
    return st && u - st.t < (seg.revealHold ?? 1.5) ? st.ids : null;
  }
  // 本編のカメラの写る範囲（四角すい）
  const frustum = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(16 * 3), 3)),
    new THREE.LineBasicMaterial({ color: 0xf2b544, transparent: true, depthTest: false, depthWrite: false }));
  frustum.renderOrder = 3000; frustum.visible = false; frustum.frustumCulled = false; world.add(frustum);
  const storyCamera = new THREE.PerspectiveCamera(fov, W / H, 0.05, 500);
  function setFrustum(camObj) {
    const pos = frustum.geometry.attributes.position, ap = camObj.position, pts = [];
    camObj.updateMatrixWorld();
    for (const [nx, ny] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const p = new THREE.Vector3(nx, ny, 0.5).unproject(camObj), dir = p.sub(ap).normalize();
      pts.push(ap.clone().add(dir.multiplyScalar((-focus - ap.z) / dir.z)));   // focus の面と交わる所
    }
    const v = [];
    for (let i = 0; i < 4; i++) { v.push(ap, pts[i], pts[i], pts[(i + 1) % 4]); }
    v.forEach((q, i) => pos.setXYZ(i, q.x, q.y, q.z));
    pos.needsUpdate = true;
  }

  // ---------- フラッシュ ----------
  const flashTex = texFromCanvas(radialCanvas());
  const flashes = [];
  for (const F of view.fx || []) {
    if (F.type === "flash") flashes.push({ t: T(F.t), x: F.x, y: F.y, depth: F.depth || 4, size: F.size || 260, power: F.power || 1 });
    if (F.type === "flashes") {
      const r = rng(F.seed || 7);
      const t0 = T(F.from), t1 = T(F.to);
      const n = Math.round((t1 - t0) * (F.rate || 2));
      for (let i = 0; i < n; i++) {
        const [x0, y0, x1, y1] = F.area;
        flashes.push({ t: t0 + r() * (t1 - t0), x: x0 + r() * (x1 - x0), y: y0 + r() * (y1 - y0), depth: F.depth || 4, size: (F.size || 240) * (0.7 + r() * 0.6), power: 0.7 + r() * 0.5 });
      }
    }
  }
  const flashMeshes = flashes.map((f) => {
    const k = kAt(f.depth);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(f.size * k, f.size * k),
      new THREE.MeshBasicMaterial({ map: flashTex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false, opacity: 0 }));
    m.position.set((f.x - W / 2) * k, -(f.y - H / 2) * k, -f.depth + 0.01);
    m.renderOrder = 2000;
    world.add(m);
    return m;
  });
  const flashLife = [1, 0.55, 0.25, 0.1]; // コマごとの明るさ

  // ---------- しずく（落ちる小さなセル。動きは 2 コマ打ち） ----------
  function dropCanvas(color) {
    const c = document.createElement("canvas"); c.width = 64; c.height = 96;
    const g = c.getContext("2d");
    g.beginPath(); g.moveTo(32, 4); g.bezierCurveTo(40, 30, 58, 50, 58, 66); g.arc(32, 66, 26, 0, Math.PI); g.bezierCurveTo(6, 50, 24, 30, 32, 4);
    g.fillStyle = color || "#bfe3ff"; g.fill(); g.lineWidth = 4; g.strokeStyle = "#2b4a6e"; g.stroke();
    g.beginPath(); g.ellipse(24, 64, 6, 10, 0.3, 0, Math.PI * 2); g.fillStyle = "rgba(255,255,255,0.85)"; g.fill();
    return c;
  }
  const drops = [];
  for (const F of view.fx || []) {
    if (F.type !== "drops") continue;
    const r = rng(F.seed || 5);
    const t0 = T(F.from), t1 = T(F.to);
    const n = Math.max(1, Math.round((t1 - t0) * (F.rate || 1)));
    const tex = texFromCanvas(dropCanvas(F.color));
    for (let i = 0; i < n; i++) {
      const p = F.points[Math.floor(r() * F.points.length)];
      const d = { t: t0 + (n === 1 ? 0 : (i / n) * (t1 - t0)) + r() * 0.3, x: p[0] + (r() - 0.5) * (F.jitter || 10), y: p[1], depth: F.depth || 8.9,
        fall: F.fall || 160, dur: F.dur || 0.9, size: (F.size || 22) * (0.8 + r() * 0.4), sound: F.sound };
      const k = kAt(d.depth);
      const m = new THREE.Mesh(new THREE.PlaneGeometry(d.size * k, d.size * 1.5 * k), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, opacity: 0 }));
      m.position.set((d.x - W / 2) * k, -(d.y - H / 2) * k, -d.depth);
      m.renderOrder = -d.depth * 10 + 5;
      world.add(m);
      d.mesh = m; d.k = k;
      drops.push(d);
    }
  }

  // ---------- 音の出どころ（書き出しのときに声と混ぜる） ----------
  const events = [];
  for (const F of view.fx || []) {
    if (!F.sound) continue;
    if (F.type === "flash") events.push({ t: T(F.t), file: F.sound, gain: F.gain || 1 });
  }
  for (const F of view.fx || []) {
    if (F.type === "flashes" && F.sound) {
      const t0 = T(F.from), t1 = T(F.to);
      for (const f of flashes) if (f.t >= t0 && f.t <= t1) events.push({ t: f.t, file: F.sound, gain: (F.gain || 0.8) * f.power });
    }
  }
  for (const d of drops) if (d.sound) events.push({ t: d.t + d.dur * 0.9, file: d.sound, gain: 0.6 });
  for (const s of view.sfx || []) events.push({ t: T(s.t), file: s.file, gain: s.gain || 1, dur: s.to !== undefined ? T(s.to) - T(s.t) : s.dur, own: true });
  for (const b of bumpTimes) events.push(b);
  for (const w of waveTicks) events.push(w);

  // ---------- 撮影処理（周辺を暗く・粒子） ----------
  const look = document.getElementById("look");
  look.width = W; look.height = H;
  const lg = look.getContext("2d");
  const grainTiles = [];
  for (let i = 0; i < 4; i++) {
    const c = document.createElement("canvas"); c.width = c.height = 256;
    const g = c.getContext("2d"); const id = g.createImageData(256, 256); const r = rng(101 + i);
    for (let p = 0; p < id.data.length; p += 4) { const v = r() * 255; id.data[p] = id.data[p + 1] = id.data[p + 2] = v; id.data[p + 3] = 255; }
    g.putImageData(id, 0, 0); grainTiles.push(c);
  }
  const lookSpec = Object.assign({ vignette: 0.3, grain: 0.05 }, view.look || {}, ALPHA ? { vignette: 0, grain: 0 } : {});
  // white: 画面を白くとばす（トンネルを出た瞬間のまぶしさなど）。[[t, 0〜1, ease], ...]
  const whiteKeys = toKeys(lookSpec.white, "look の white", T);
  // black: 画面を黒くする（終わりの溶暗など）。[[t, 0〜1, ease], ...]
  const blackKeys = toKeys(lookSpec.black, "look の black", T);

  // ---------- 字幕・テロップ・タイムシート ----------
  const subEl = document.getElementById("sub");
  const telopEl = document.getElementById("telop");
  const telops = (view.telops || []).map((x) => ({ ...x, from: T(x.from), to: T(x.to) }));
  const lineText = (L) => L.text.replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();
  const hud = document.getElementById("hud");
  hud.width = W; hud.height = H;
  const hg = hud.getContext("2d");
  const hudKeys = view.hud ? toKeys(view.hud.keys, "hud の keys", T) || [{ t: 0, v: 1 }] : null;
  const labelKeys = toKeys(view.labels, "labels", T);
  const spreadKeys = toKeys(view.spread, "spread", T);

  const MOUTH_COLOR = { X: "#4b4b58", N: "#7a6c8c", A: "#f2b544", I: "#58c4dd", U: "#9b7be0", E: "#7ed38a", O: "#ef7b6b" };
  const MOUTH_KANA = { X: "閉", N: "ん", A: "あ", I: "い", U: "う", E: "え", O: "お" };
  function drawHud(t, alpha) {
    hg.clearRect(0, 0, W, H);
    if (!alpha) return;
    const who = view.hud.who;
    const tr = sheet.tracks[who];
    const f = Math.min(sheet.frames - 1, Math.max(0, Math.floor(t * fps)));
    const span = view.hud.span || 72;   // 見せるコマ数
    const x0 = 80, x1 = W - 380, cw = (x1 - x0) / span;
    const y0 = H - 250;
    hg.save(); hg.globalAlpha = alpha;
    hg.fillStyle = "rgba(10,10,16,0.82)"; hg.fillRect(40, y0 - 56, W - 80, 230);
    hg.font = '700 26px "Yu Gothic UI", sans-serif'; hg.fillStyle = "#f2b544"; hg.textBaseline = "middle";
    hg.fillText("タイムシート  声 → 音 → 口の絵（1コマ = 1/24秒）", 64, y0 - 28);
    const start = f - Math.floor(span / 2);
    // 声の波
    for (let i = 0; i < span; i++) {
      const ff = start + i; if (ff < 0 || ff >= sheet.frames) continue;
      const v = +tr.level[ff] / 9;
      hg.fillStyle = "rgba(140,180,255,0.9)";
      hg.fillRect(x0 + i * cw + 1, y0 + 30 - v * 26, cw - 2, v * 52 + 1);
    }
    // 音（音素）
    hg.font = '600 22px "Yu Gothic UI", sans-serif'; hg.fillStyle = "#cfd3e0"; hg.textAlign = "center";
    for (const D of sheet.detail) {
      if (D.who !== who) continue;
      for (const [s, e, p] of D.phonemes) {
        if (p === "pau") continue;
        const fs = s * fps, fe = e * fps;
        if (fe < start || fs > start + span) continue;
        hg.fillText(p, x0 + ((fs + fe) / 2 - start) * cw, y0 + 82);
      }
    }
    // 口の絵
    hg.font = '800 24px "Yu Gothic UI", sans-serif';
    for (let i = 0; i < span; i++) {
      const ff = start + i; if (ff < 0 || ff >= sheet.frames) continue;
      const key = tr.mouth[ff];
      hg.fillStyle = MOUTH_COLOR[key] || "#555";
      hg.fillRect(x0 + i * cw + 1, y0 + 104, cw - 2, 44);
      if (ff === 0 || tr.mouth[ff - 1] !== key) { hg.fillStyle = "#111"; hg.fillText(MOUTH_KANA[key] || key, x0 + i * cw + 12, y0 + 126); }
    }
    // 今のコマ
    const nx = x0 + (f - start) * cw;
    hg.strokeStyle = "#ff4d4d"; hg.lineWidth = 3; hg.beginPath(); hg.moveTo(nx, y0 - 6); hg.lineTo(nx, y0 + 156); hg.stroke();
    // 今の口の絵
    const cur = tr.mouth[f];
    const P = (partTex[view.hud.part || "mouth"] || {})[cur];
    hg.fillStyle = "#f4f1ea"; hg.fillRect(W - 340, y0 - 40, 280, 196);
    if (P) {
      const img = P.tex.image; const s = Math.min(240 / img.width, 150 / img.height);
      hg.drawImage(img, W - 200 - (img.width * s) / 2, y0 + 50 - (img.height * s) / 2, img.width * s, img.height * s);
    }
    hg.fillStyle = "#111"; hg.font = '800 30px "Yu Gothic UI", sans-serif';
    hg.fillText("口: " + (MOUTH_KANA[cur] || cur), W - 200, y0 + 136);
    hg.restore();
  }

  // 名札が、右上の小窓（本編のカメラの絵）の下に隠れるときだけ、小窓の左へよける
  function clearPip(L, seg) {
    const T0 = L.tag.userData, pw = Math.round(W * (seg.pip || 0.34)), left = W - pw - 36 - 24, bottom = 36 + Math.round((pw * H) / W) + 50;
    L.tag.position.copy(T0.home);
    L.group.updateMatrixWorld(true); camera.updateMatrixWorld();
    const p = L.group.localToWorld(T0.home.clone()), s = L.group.getWorldScale(new THREE.Vector3()).x;
    const dist = -p.clone().applyMatrix4(camera.matrixWorldInverse).z;
    if (dist <= 0.01) return;
    const px = H / (2 * dist * Math.tan((camera.fov * Math.PI) / 360)), q = p.clone().project(camera);   // px: その奥行きの 1 が、画面で何 px か
    const x = ((q.x + 1) / 2) * W, y = ((1 - q.y) / 2) * H, hw = (T0.w * s * px) / 2, hh = (T0.h * s * px) / 2;
    const near = Math.min(1, Math.max(0, (bottom + 40 - (y - hh)) / 40));   // 小窓の高さに入るほど 1（急にとばないように）
    const over = Math.min(x + hw - left, x - hw - 20) * near;   // 左のはしからは出さない
    if (over <= 0) return;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    L.tag.position.copy(L.group.worldToLocal(p.add(right.multiplyScalar(-over / px))));
  }

  // ---------- 1 コマを作る ----------
  const NEAR = 0.001;   // ポーズの時刻を丸めて書いても（67 コマ目 = 2.7917 秒）、そのコマから替わるように見る幅（秒）
  // 層の動き・ポーズ・口と目（spread: 分解して見る度合い）
  // seg・u: 説明のパートの中なら、そのパートと中の秒（reveal: 層を 1 枚ずつ出す）
  const spreadGap = view.spreadGap || 3;   // 説明のパートの中に spreadGap を書けば、そのパートだけ替わる
  function placeLayers(t, f, spread, seg = null, u = 0, dimOK = true) {
    const gap = (seg && seg.spreadGap) || spreadGap;
    for (const L of layers) {
      const A = anim[L.spec.id] || {};
      const dx = animValue(A.x, t, 0), dy = animValue(A.y, t, 0);
      const dd = L.depth + (L.even(gap) - L.depth) * spread;
      const ratio = dd / L.depth;
      // reveal に無い層は出さない。ある層は、その秒から fade 秒で、上から置くように（drop px 上から下りながら）出す
      let rv = 1;
      if (seg && seg.revealAt) {
        const t0 = seg.revealAt.get(L.spec.id);
        const x = t0 === undefined ? 0 : Math.min(1, Math.max(0, (u - t0) / (seg.revealFade || 0.5)));
        rv = x * x * (3 - 2 * x);
      }
      const lift = seg && seg.revealAt ? (1 - rv) * (seg.revealDrop ?? 140) * L.k : 0;
      L.group.position.set((L.base.x + dx * L.k) * ratio, (L.base.y - dy * L.k + lift) * ratio, -dd);
      const s = animValue(A.scale, t, 1);
      L.group.scale.set(s * ratio, s * ratio, 1);
      L.group.rotation.z = (animValue(A.rot, t, 0) * Math.PI) / 180;
      // revealDim: 置いてから revealHold 秒たった層は、その濃さまで下げる（いま置いた層だけが明るく見える）。全部置き終えたら戻す
      let dimK = 1;
      if (dimOK && seg && seg.revealSteps && seg.revealDim !== undefined) {
        const t0 = seg.revealAt.get(L.spec.id), hold = seg.revealHold ?? 1.5;
        const lastT = seg.revealSteps[seg.revealSteps.length - 1].t;
        if (t0 !== undefined && t0 < lastT) {
          const fall = Math.min(1, Math.max(0, (u - t0 - hold) / 0.4));
          const b = 1 - (1 - seg.revealDim) * fall;
          const back = Math.min(1, Math.max(0, (u - lastT - hold) / 0.6));
          dimK = b + (1 - b) * back;
        }
      }
      const op = animValue(A.opacity, t, 1) * rv * dimK;
      L.op = op;   // 見えていない層（差し込みの出ていない時など）は、枠と名札も出さない
      // ポーズ（その時刻のセルだけ見せる）
      let cur = L.meshes._ ? "_" : Object.keys(L.meshes)[0];
      if (L.yawLive) cur = L.yawLive(t);
      else if (L.poseKeys) { cur = L.poseKeys[0].v; for (const pk of L.poseKeys) if (pk.t <= t + NEAR) cur = pk.v; }
      if (checkPose && checkPose.cel && L.meshes[checkPose.cel]) cur = checkPose.cel;   // 部品を調べるとき
      for (const [name, m] of Object.entries(L.meshes)) { m.visible = name === cur; m.material.opacity = op; }
      // 網で曲げる（見えているポーズの網だけ動かす）
      let rs = null;
      if (L.rig) {
        const m = L.meshes[cur], R = m.userData.rig, shiftF = m.userData.cel.face || [0, 0];
        const st = L.rig.state(t), pos = m.geometry.attributes.position, arr = pos.array;
        for (let i = 0; i < R.fx.length; i++) {
          const [ox, oy] = L.rig.offset(st, R.fx[i], R.fy[i], shiftF);
          arr[i * 3] = R.base[i * 3] + ox * R.u;
          arr[i * 3 + 1] = R.base[i * 3 + 1] - oy * R.u;
        }
        pos.needsUpdate = true;
        rs = { st, shiftF, u: R.u };
      }
      // 揺れ（つり革・座った人）: 網の点を、線の上の支点のまわりに回す（網で曲げた層なら、その上に足す）
      if (L.swing) {
        const m = L.meshes[cur], R = m.userData.rig, pos = m.geometry.attributes.position, arr = pos.array;
        const th = (animValue(A.swing, t, 0) * Math.PI) / 180;
        for (let i = 0; i < R.fx.length; i++) {
          const [ox, oy] = L.swing.offset(th, R.fx[i], R.fy[i]);
          const bx = L.rig ? arr[i * 3] : R.base[i * 3], by = L.rig ? arr[i * 3 + 1] : R.base[i * 3 + 1];
          arr[i * 3] = bx + ox * R.u;
          arr[i * 3 + 1] = by - oy * R.u;
        }
        pos.needsUpdate = true;
      }
      // 窓の外の景色を流す
      if (L.win) {
        // 説明のパートの winClip: 分解して見る間だけ、帯の下の筋を消す（右上の絵は、そのパートのあいだずっと消す）
        L.win.u.uClip.value = seg && seg.winClip ? (dimOK ? Math.min(1, spread * 4) : 1) : 0;
        const ts = Math.floor((t * fps) / L.win.step) * L.win.step / fps;
        const dist = L.win.dist ? L.win.dist(ts) : ts * L.win.speed;
        L.win.u.uOff.value = ((((L.win.start + dist) / L.win.tileW) % 1) + 1) % 1;
      }
      if (L.particles) L.particles.update(t);
      // 流れ続ける層（step コマ打ち）
      if (L.loop && L.loop.with) {
        // 歩く人の足に合わせて流す: 一定の速さで、踏んでいる足と同じだけ。奥の層ほどゆっくり（その人の奥行き ÷ この層の奥行き）
        const P = layers.find((o) => o.spec.id === L.loop.with);
        if (!P) throw new Error("loop.with の層がありません: " + L.loop.with);
        const d = P.walk ? walkAt(P.walk.keys, t, L.loop.steps) * P.walk.scale * (L.loop.k ?? P.depth / L.depth) : 0;
        L.loop.tex.offset.x = ((((L.loop.start - d) / L.loop.tileW) % 1) + 1) % 1;
      } else if (L.loop) {
        const ts = Math.floor(t * fps / L.loop.step) * L.loop.step / fps;
        const dist = L.loop.dist ? L.loop.dist(ts) : ts * L.loop.speed;
        L.loop.tex.offset.x = ((((L.loop.start + dist) / L.loop.tileW) % 1) + 1) % 1;
      }
      // 口・目を差し替える（ポーズごとの置き場所へ）
      for (const P of L.parts) {
        const place = P.mesh.userData.place;
        const at = place ? place[cur] : undefined;
        if (place && !at) { P.mesh.visible = false; continue; }
        P.mesh.visible = true;
        if (at) P.mesh.position.set(at[0], at[1], P.mesh.position.z);
        // 網で曲げた層の部品は、下の絵と同じだけ動いて回る
        const atF = P.mesh.userData.placeF && P.mesh.userData.placeF[cur], net = P.mesh.userData.net;
        if (rs && atF && net) {   // 網で曲げる部品（parts[].mesh）: 網の点ごとに、下の絵のその場所の動き + 骨の動き × 骨の region の重み
          const pos = P.mesh.geometry.attributes.position, arr = pos.array, s = P.spec.scale || 1;
          // hang: { y, soft, amount } … 垂れる髪（顔を傾けたとき、髪は重力に逆らわず、できるだけ下へ動いて落ち着く）。
          //   y より下は、頭と一緒に回らず、真上の y の点（ぶら下がる点）の動きにそのままついていく（傾けても真下へ垂れる）。
          //   y から soft px かけて移る。amount は垂れる強さ（0〜1、既定 1）。ばねの遅れも、ぶら下がる点の動きで計算する。
          //   縦は「出来る限り下」: その点の動きとぶら下がる点の動きの、低い方を取る（頭が上がった側の毛先は、肩にのったまま残り、髪がのびる）。
          //   rise: true で、ぶら下がる点と一緒に上がる
          // hang: { root: [x, y] } … 部品ごと丸ごと動かす（ばねで曲げるより、部品ごと位置を変える）。
          //   曲げずに、部品ぜんぶが根もとの点（下の絵の座標）の動きについていく。回らないので、傾けても真下を向いたまま。
          //   ばね（bone）の揺れは、根もとの点の動きで計算し、これまでどおり骨の region の重みで毛先ほど大きく揺れる
          //   scalp: y（元の絵の px）… その y より上（頭の地肌にのっている所）は、頭と一緒に動く。scalpSoft px（既定 60）かけて丸ごとへ移る
          //   flex: [横, 縦] … ばねの揺れに掛ける倍率（既定 [1, 1]）。髪はのび縮みしないので、縦を小さくする
          //   （しなるように動いて、収まるまで少し揺れる。丸ごと と 曲げる、両方が要る）
          //   follow: 0〜1（既定 0）… 頭と一緒に回る割合。顔にひっかかる髪（こめかみの上の短い髪など）は、傾けても真下へは垂れず、
          //   少し下へ傾く程度にする。
          //   部品は根もとの点を中心に、頭の傾きの follow 倍だけ回る（0 は今までどおり真下、1 は頭と同じに回る）
          const H = P.spec.hang, hy = H && H.y != null ? H.y + rs.shiftF[1] : 0;
          const rootAt = H && H.root ? [H.root[0] + rs.shiftF[0], H.root[1] + rs.shiftF[1]] : null;
          const R = rootAt ? L.rig.offset(rs.st, rootAt[0], rootAt[1], rs.shiftF) : null;
          const flex = (H && H.flex) || [1, 1];
          const follow = Math.min(1, Math.max(0, (H && H.follow) || 0));
          for (let i = 0; i < net.dx.length; i++) {
            const x = atF[0] + net.dx[i] * s, y = atF[1] + net.dy[i] * s;
            let [ox, oy] = L.rig.offset(rs.st, x, y, rs.shiftF);
            let at = null;
            if (R) {
              const g = (H.scalp != null ? smooth01((y - (H.scalp + rs.shiftF[1])) / (H.scalpSoft ?? 60)) : 1) * (1 - follow);
              ox += (R[0] - ox) * g; oy += (R[1] - oy) * g; at = rootAt;
            } else if (H) {
              const h = (H.amount ?? 1) * smooth01((y - hy) / (H.soft ?? 100));
              if (h > 0) {
                const [rx, ry] = L.rig.offset(rs.st, x, hy, rs.shiftF);
                ox += (rx - ox) * h; oy += ((H.rise ? ry : Math.max(ry, oy)) - oy) * h;   // y は下がプラス
                at = [x, y + (hy - y) * h];
              }
            }
            // bone はいくつか書ける（["hairL_a", "hairL_b"]: 毛束ごとに効く場所と揺れの速さを変えた骨を足し合わせる）
            for (const bn of [].concat(P.spec.bone || [])) { const b = L.rig.offset(rs.st, x, y, rs.shiftF, bn, true, at); ox += b[0] * flex[0]; oy += b[1] * flex[1]; }
            arr[i * 3] = net.base[i * 3] + ox * rs.u;
            arr[i * 3 + 1] = net.base[i * 3 + 1] - oy * rs.u;
          }
          pos.needsUpdate = true;
          P.mesh.rotation.z = 0;
        } else if (rs && atF) {
          let [ox, oy, rot] = L.rig.offset(rs.st, atF[0], atF[1], rs.shiftF);
          if (P.spec.bone) {   // 部品を骨にのせる: 下の絵のその場所の動き（呼吸など）に、骨の動きをそのまま足す
            const [bx2, by2, br2] = L.rig.offset(rs.st, atF[0], atF[1], rs.shiftF, P.spec.bone);
            ox += bx2; oy += by2; rot += br2;
          }
          P.mesh.position.x += ox * rs.u; P.mesh.position.y -= oy * rs.u;
          P.mesh.rotation.z = (-rot * Math.PI) / 180;
        }
        const mu = P.mesh.material.userData.mu;
        if (mu && P.mesh.userData.hAt && P.mesh.userData.hAt[cur] !== undefined) mu.uHConst.value = P.mesh.userData.hAt[cur];
        if (P.mesh.userData.multiply) { P.mesh.visible = op > 0.5; P.mesh.material.opacity = 1; }   // 掛ける部品は薄くできない（薄くすると黒くなる）
        else P.mesh.material.opacity = op;
        if (!P.spec.track) continue;
        // track は 1 つか、いくつかの並び（["akari.eyes", "akari.gaze"]）。並びなら、各コマの文字をつないだ名前の絵（"ol"）を選び、
        // なければ前から短くした名前（"o"）の絵にする（黒目を動かした絵がない目の形は、黒目の文字を見ない）。2 つ目からは、タイムシートになくてもよい
        const tks = Array.isArray(P.spec.track) ? P.spec.track : [P.spec.track];
        const [who, kind] = tks[0].split(".");
        const tr = sheet.tracks[who]; if (!tr) continue;
        if (!tr[kind]) throw new Error(`タイムシートに ${tks[0]} がありません（scene.json の cast.${who}.tracks に書いて lipsync を流す）`);
        let key = tr[kind][f];
        if (key) for (const t2 of tks.slice(1)) { const [w2, k2] = t2.split("."); const s2 = sheet.tracks[w2] && sheet.tracks[w2][k2]; key += (s2 && s2[f]) || ""; }
        const pm = resolvePoses(L.spec), bp = P.mesh.userData.byPose, celName = pm ? pm[cur] : null;
        const set = (bp && celName && bp[celName]) || P.mesh.userData.set;
        while (key && key.length > 1 && !set[key]) key = key.slice(0, -1);
        const pick = set[key] || set[P.spec.fallback || Object.keys(set)[0]];
        if (P.mesh.material.map !== pick.tex) { P.mesh.material.map = pick.tex; P.mesh.material.needsUpdate = true; }
        // 下の絵を削る: 今のポーズの絵の uv で、部品の範囲を渡す（網で曲げても uv は同じなので、曲げる前の置き場所 at で測る）
        const cuts = P.mesh.userData.cuts, bm = L.meshes[cur], bc = bm && bm.material.userData.cut;
        if (cuts && bc && at) {
          const ck = set[key] ? key : (P.spec.fallback || Object.keys(set)[0]);
          const [mw, mh] = bm.userData.size, gp = P.mesh.geometry.parameters;
          bc.uCutOn.value = cuts[ck] ? 1 : 0;
          if (cuts[ck]) {
            bc.uCutTex.value = cuts[ck].tex;
            bc.uCutRect.value.set((at[0] - gp.width / 2 - (bm.position.x - mw / 2)) / mw, (at[1] - gp.height / 2 - (bm.position.y - mh / 2)) / mh, gp.width / mw, gp.height / mh);
          }
        }
      }
    }
  }

  // o: { spread, cam: {x,y,zoom,...}, seg, u }（説明のパートから呼ぶとき）
  function seekScene(t, o = {}) {
    const f = Math.min(sheet.frames - 1, Math.max(0, Math.floor(t * fps + 1e-6)));

    // 分解して見る: spread（0〜1）だけ、層を「同じ間隔」の並びへ寄せる。
    // 元のカメラから見た大きさは変わらないように、遠ざけた層はそのぶん大きくする。
    const spread = o.spread ?? Math.min(1, (spreadKeys ? sample(spreadKeys, t) : 0) + explodeExtra / 100);
    placeLayers(t, f, spread, o.seg, o.u);
    // 灯りの強さ: 灯りの分解の層と、セルの glow
    for (const L of layers) {
      if (L.lset) {
        L.lset.ids.forEach((id, i) => L.lset.uni.uF.value[i].setScalar(lightAt(id, t)));
        // 動かす物の角度（度 → 画面の回し方。先が右の物は左回り、先が左の物は右回りで上がる）
        if (L.lset.props) L.lset.props.forEach((P, i) => { L.lset.uni.uPropAng.value[i] = ((P.keys ? sample(P.keys, t) : 0) * P.tip * Math.PI) / 180; });
        const Tr = L.lset.train;
        if (Tr) {
          // 先頭（右から左なら絵の左はし + 余白）が、enter 秒に画面のはしに来る
          const run = Tr.v * (t - Tr.enter);
          const x = Tr.dir < 0 ? L.lset.fw - Tr.pad - run : -(Tr.tw - Tr.pad) + run;
          L.lset.uni.uTrainRect.value.x = x;
          L.lset.uni.uTrainOn.value = x < L.lset.fw && x + Tr.tw > 0 ? 1 : 0;
        }
        L.lset.uni.uOpacity.value = L.mesh.material.opacity;
      }
      for (const m of Object.values(L.meshes)) for (const G of m.userData.glows || []) {
        let a = 0;
        const lw = G.spec.light || [];   // ["lampL", "lampR"]、または {"lampL": 0.6, "lampR": 1}（灯りごとの当たり方）
        for (const [id, wgt] of Array.isArray(lw) || typeof lw === "string" ? [].concat(lw).map((x) => [x, 1]) : Object.entries(lw)) a += wgt * lightAt(id, t);
        G.amt.value.setScalar(a * (G.spec.gain ?? 1));
      }
    }
    // 影と映り込みを落とす人物: その時刻に見えている絵へつなぎ直す
    for (const L of layers) {
      const Cs = L.lset && L.lset.caster;
      if (!Cs) continue;
      const S = Cs.src;
      let cur = S.meshes._ ? "_" : Object.keys(S.meshes)[0];
      if (S.yawLive) cur = S.yawLive(t);
      else if (S.poseKeys) { cur = S.poseKeys[0].v; for (const pk of S.poseKeys) if (pk.t <= t + NEAR) cur = pk.v; }
      Cs.bind(cur);
    }
    for (const L of layers) {
      if (!L.rig) continue;
      const show = L.rig.show || !!(o.seg && o.seg.gridIds.has(L.spec.id));
      for (const m of Object.values(L.meshes)) if (m.userData.wire) m.userData.wire.visible = show;
    }

    // 光と影
    if (LS) {
      LU.uDark.value = darkKeys ? sample(darkKeys, t) : 0;
      LU.uTintAmt.value = tintKeys ? sample(tintKeys, t) : (LS.tint ? 1 : 0);
      const tb = Math.floor(t * fps / (LS.step || 1)) * (LS.step || 1) / fps;
      bandSpecs.forEach((B, i) => {
        const off = tb * (B.speed || 0) + (B.phase || 0), str = sample(B.keys, t);
        LU.uBand.value[i].set(B.period || 1000, B.width || 200, off, str);
        // ambient: 帯が ref（窓の位置、出力の px）を通るとき、全体も少し明るく（暗く）する
        let amb = 0;
        if (B.ambient) {
          const P = B.period || 1000, x = (B.ref ?? W / 2) + (H / 2) * (B.slant || 0);
          const ph = (((x - off) % P) + P) % P, dd = Math.min(ph, P - ph), w0 = (B.width || 200) / 2, sf = B.soft ?? 40;
          const tt = Math.min(1, Math.max(0, (dd - w0) / sf));
          amb = B.ambient * str * (1 - tt * tt * (3 - 2 * tt));
        }
        LU.uBandAmb.value[i] = amb;
      });
    }

    // カメラ
    const C = o.cam || viewCam(t);
    C.orbit += explodeExtra * 0.4;
    placeCamera(C, spread);
    const orbit = C.orbit;

    // 枠と名札（回り込むほど見える）
    // 説明のパートで labels: 0 なら名札を出さない（寄りで名札が大きく出すぎるとき）
    const lab = o.seg && o.seg.labels !== undefined ? +o.seg.labels
      : labelKeys ? sample(labelKeys, t) : Math.min(1, Math.max(0, (Math.abs(orbit) - 4) / 16));
    const fresh = o.seg ? revealFresh(o.seg, o.u) : null;   // reveal で置いたばかりの層（ほかの層の枠と名札はうすく）
    for (const L of layers) {
      const on = (L.op ?? 1) > 0.01 ? 1 : 0;
      const hi = fresh ? (fresh.has(L.spec.id) ? 1 : 0.3) : 1;
      L.frameLine.material.opacity = L.spec.type === "glow" ? 0 : lab * 0.9 * on * hi;   // 光の層には絵のふちが無いので枠を出さない
      if (L.tag) { L.tag.material.opacity = lab * on * (o.seg && o.seg.revealSteps ? (fresh && fresh.size === 1 && fresh.has(L.spec.id) ? 1 : 0) : 1); L.tag.quaternion.copy(camera.quaternion); L.tag.quaternion.premultiply(L.group.quaternion.clone().invert()); }
      if (L.tag && L.tag.material.opacity > 0 && o.seg && o.seg.frustum && !(o.seg.frustumUntil !== undefined && o.u >= o.seg.frustumUntil)) clearPip(L, o.seg);
      else if (L.tag) L.tag.position.copy(L.tag.userData.home);
    }

    // フラッシュ
    let screenFlash = 0;
    flashes.forEach((F, i) => {
      const age = f - Math.floor(F.t * fps);
      const v = age >= 0 && age < flashLife.length ? flashLife[age] * F.power : 0;
      flashMeshes[i].material.opacity = v;
      if (age === 0) screenFlash = Math.max(screenFlash, 0.18 * F.power);
    });

    // しずく（2 コマ打ちで落ちる）
    const f2 = Math.floor(f / 2) * 2 / fps;
    for (const d of drops) {
      const a = (f2 - d.t) / d.dur;
      if (a < 0 || a > 1) { d.mesh.material.opacity = 0; continue; }
      const y = d.y + d.fall * a * a;
      d.mesh.position.y = -(y - H / 2) * d.k;
      d.mesh.material.opacity = a < 0.85 ? 1 : (1 - a) / 0.15;
    }

    renderer.render(world, camera);

    // 撮影処理
    lg.clearRect(0, 0, W, H);
    const white = Math.max(screenFlash, whiteKeys ? sample(whiteKeys, t) : 0);
    if (white > 0) { lg.fillStyle = `rgba(255,248,236,${white})`; lg.fillRect(0, 0, W, H); }
    const black = blackKeys ? sample(blackKeys, t) : 0;
    if (black > 0) { lg.fillStyle = `rgba(0,0,0,${black})`; lg.fillRect(0, 0, W, H); }
    if (lookSpec.vignette) {
      const g = lg.createRadialGradient(W / 2, H / 2, H * 0.45, W / 2, H / 2, H * 1.05);
      g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, `rgba(0,0,0,${lookSpec.vignette})`);
      lg.fillStyle = g; lg.fillRect(0, 0, W, H);
    }
    if (lookSpec.grain) {
      lg.save(); lg.globalAlpha = lookSpec.grain; lg.globalCompositeOperation = "overlay";
      lg.fillStyle = lg.createPattern(grainTiles[Math.floor(f / 2) % grainTiles.length], "repeat"); lg.fillRect(0, 0, W, H);
      lg.restore();
    }

    // 字幕
    if (view.subtitles && !o.seg) {
      // 字幕を "" にした台詞（笑い声など）は、字幕を出さない
      const L = sheet.lines.find((x) => t >= x.start - 0.05 && t <= x.end + 0.35 && x.subtitle !== "");
      let txt = null;
      if (L && LANG) {
        const SL = (scene.lines || [])[L.i] || {};
        const tx = SL["text_" + LANG];
        txt = SL["subtitle_" + LANG] ?? (tx !== undefined ? (SL.inner ? "(" + tx + ")" : tx) : null);
      }
      // 心の声（inner）は字幕の形を変える（style.css の .line.inner）
      const html = L ? `<span class="line${L.inner ? " inner" : ""}"><span class="who">${trText(scene.cast[L.who], "name") || ""}</span>${txt ?? L.subtitle ?? lineText(L)}</span>` : "";
      if (subEl.innerHTML !== html) subEl.innerHTML = html;
    } else subEl.innerHTML = "";
    // テロップ
    const tp = o.seg ? null : telops.find((x) => t >= x.from && t < x.to);
    telopEl.style.display = tp ? "block" : "none";
    if (tp) {
      const h = `${tp.tag ? `<span class="tag">${tp.tag}</span>` : ""}<span class="box">${tp.text}</span>`;
      if (telopEl.innerHTML !== h) telopEl.innerHTML = h;
      const [px, py] = tp.pos || [56, 48];
      telopEl.style.left = px + "px"; telopEl.style.top = py + "px";
      const fade = tp.fade ?? 0.2;   // 出入りの秒数
      const op = Math.min(1, (t - tp.from) / fade, (tp.to - t) / fade);
      telopEl.style.opacity = fade ? Math.max(0, op) : 1;
      telopEl.style.transform = `translateX(${(1 - Math.max(0, Math.min(1, (t - tp.from) / fade))) * -30}px)`;
    }
    // タイムシート
    if (o.seg) drawCaptions(o.seg, o.u); else drawHud(t, hudKeys ? sample(hudKeys, t) : 0);
    return f;
  }

  // 1 コマ: 本編の長さまではそのまま、そのあとは説明のパート（after）
  function seek(tt) {
    const seg = segs.find((S) => tt >= S.start && tt < S.start + S.dur) || (tt >= duration && segs.length ? segs[segs.length - 1] : null);
    if (!seg || tt < baseDur) { frustum.visible = false; return seekScene(tt); }
    const u = tt - seg.start;
    const t = Math.min(seg.p1, seg.p0 + u * (seg.speed || 1));   // 本編のどの時刻を流すか
    const spread = seg.spreadKeys ? sample(seg.spreadKeys, u) : 0;
    // 本編のカメラ（絵の外を映さない処理も本編と同じ）
    placeCamera(storyCam(t), 0, storyCamera);
    // frustumUntil: その秒からあとは、写る範囲の線と右上の絵を出さない（正面へ戻って、本編と同じ絵になる所など）
    const fr = !!seg.frustum && !(seg.frustumUntil !== undefined && u >= seg.frustumUntil);
    frustum.visible = fr;
    if (fr) setFrustum(storyCamera);
    const f = seekScene(t, { spread, cam: seg.cam ? seg.cam(u) : storyCam(t), seg, u });
    const fit = (x, y, w, h) => { renderer.setScissorTest(true); renderer.setScissor(x, y, w, h); renderer.setViewport(x, y, w, h); };
    if (seg.compare === "lighting" && LS) {
      // 左半分を「光なし」で描き直す
      const save = { d: LU.uDark.value, ti: LU.uTintAmt.value, b: LU.uBand.value.map((v) => v.w), a: [...LU.uBandAmb.value] };
      LU.uDark.value = 0; LU.uTintAmt.value = 0; LU.uBand.value.forEach((v) => (v.w = 0)); LU.uBandAmb.value = [0, 0, 0];
      renderer.setScissorTest(true); renderer.setScissor(0, 0, Math.round(W * splitAt(seg, u)), H);
      renderer.render(world, camera);
      LU.uDark.value = save.d; LU.uTintAmt.value = save.ti; LU.uBand.value.forEach((v, i) => (v.w = save.b[i])); LU.uBandAmb.value = save.a;
    }
    if (seg.compare === "layers") {
      // 左を、hide の層を外して描き直す
      const off = layers.filter((L) => (seg.hide || []).includes(L.spec.id) && L.group.visible);
      off.forEach((L) => (L.group.visible = false));
      renderer.setScissorTest(true); renderer.setScissor(0, 0, Math.round(W * splitAt(seg, u)), H);
      renderer.render(world, camera);
      off.forEach((L) => (L.group.visible = true));
    }
    if (fr) {
      // 右上に、本編のカメラに写る絵（層は本当の奥行きに戻して撮る）
      const pw = Math.round(W * (seg.pip || 0.34)), ph = Math.round(pw * H / W), m = 36;
      frustum.visible = false;
      for (const L of layers) { L.frameLine.visible = false; if (L.tag) L.tag.visible = false; }
      placeLayers(t, f, 0, seg, u, false);   // 右上の「カメラに写る絵」は暗くしない
      fit(W - pw - m, H - ph - m, pw, ph);
      renderer.render(world, storyCamera);
      frustum.visible = true;
      for (const L of layers) { L.frameLine.visible = true; if (L.tag) L.tag.visible = true; }
    }
    renderer.setScissorTest(false); renderer.setViewport(0, 0, W, H);
    return f;
  }

  // 比べるときの境目（画面の幅に対する割合）。split: 0.3 か [[u, 0.3], ...]
  const splitAt = (seg, u) => (Array.isArray(seg.split) ? sample(toKeys(seg.split, "after の split"), u) : seg.split ?? 0.5);

  // 説明のパートの字（左下に題と、時刻ごとに増える説明の文）と、右上の小窓の枠
  function drawCaptions(seg, u) {
    hg.clearRect(0, 0, W, H);
    const inA = Math.min(1, u / 0.4), outA = Math.min(1, (seg.dur - u) / 0.3);
    hg.save(); hg.globalAlpha = Math.max(0, Math.min(inA, outA));
    if (seg.panelImgs && seg.panelImgs.length) {   // 重ねる絵（順に替える）
      const P = seg.panel, n = seg.panelImgs.length, [px, py, pw, ph] = P.rect || [0, 0, W, H];
      if (P.veil) { hg.fillStyle = `rgba(0,0,0,${P.veil})`; hg.fillRect(0, 0, W, H); }   // うしろの本編を暗くする
      hg.drawImage(seg.panelImgs[Math.floor(u / (P.hold || 0.2)) % n], px, py, pw, ph);
    }
    if (seg.compare === "lighting" || seg.compare === "layers") {   // 境目と左右の名札（説明の文より先に描いて、文を上にする）
      const sx = W * splitAt(seg, u);
      hg.fillStyle = "#f4f1ea"; hg.fillRect(sx - 2, 0, 4, H);
      hg.font = '800 40px "Yu Gothic UI", sans-serif'; hg.textAlign = "center"; hg.textBaseline = "middle";
      for (const [x, s] of [[sx - 150, seg.leftLabel || (seg.compare === "lighting" ? "光なし" : "なし")], [sx + 150, seg.rightLabel || (seg.compare === "lighting" ? "光あり" : "あり")]]) {
        hg.fillStyle = "rgba(10,10,16,0.75)"; hg.fillRect(x - 110, 30, 220, 64);
        hg.fillStyle = "#f2b544"; hg.fillText(s, x, 62);
      }
    }
    const lines = (seg.lines || []).filter(([t]) => u >= t);
    hg.font = '800 54px "Yu Gothic UI", sans-serif';
    const tw = Math.max(hg.measureText(seg.title || "").width, ...lines.map(() => 0));
    hg.font = '600 34px "Yu Gothic UI", sans-serif';
    const lw = Math.max(tw, ...lines.map(([, x]) => hg.measureText(x).width));
    const bh = 96 + lines.length * 52, bx = 48, by = H - 48 - bh;
    hg.fillStyle = "rgba(10,10,16,0.8)"; hg.fillRect(bx, by, lw + 72, bh);
    hg.textBaseline = "middle"; hg.textAlign = "left";
    hg.font = '800 54px "Yu Gothic UI", sans-serif'; hg.fillStyle = "#f2b544"; hg.fillText(seg.title || "", bx + 36, by + 52);
    hg.font = '600 34px "Yu Gothic UI", sans-serif';
    lines.forEach(([t, x], i) => {
      hg.globalAlpha = Math.max(0, Math.min(inA, outA, (u - t) / 0.3));
      hg.fillStyle = "#f4f1ea"; hg.fillText(x, bx + 36, by + 116 + i * 52);
    });
    hg.globalAlpha = Math.max(0, Math.min(inA, outA));
    if (seg.frustum && !(seg.frustumUntil !== undefined && u >= seg.frustumUntil)) {
      const pw = Math.round(W * (seg.pip || 0.34)), ph = Math.round(pw * H / W), m = 36;
      hg.strokeStyle = "#f2b544"; hg.lineWidth = 4; hg.strokeRect(W - pw - m, m, pw, ph);
      hg.font = '700 28px "Yu Gothic UI", sans-serif'; hg.fillStyle = "#f2b544"; hg.textAlign = "right";
      hg.fillText(seg.pipLabel || "カメラに写る絵", W - m, m + ph + 26);
    }
    hg.restore();
  }

  // ---------- その場で見る（UI） ----------
  let explodeExtra = 0;
  const audio = document.getElementById("audio");
  // 効果音を混ぜた音（render で作る。説明のパートのある撮り方は mix_<撮り方>.wav）があればそれ、なければ声だけ
  // 手元の小さなサーバーは途中から読む頼み方（Range）に答えないので、そのまま src にすると音の途中へ飛べない。
  // 一度ぜんぶ読んで blob にしてから鳴らす（書き出しのときは音を使わないので読まない）
  const srcs = [...(Q.get("view") ? [`build/mix_${Q.get("view")}.wav`] : []), "build/mix.wav", "build/voice.wav"];
  if (!RENDER && !LIVE) (async () => {
    for (const s of srcs) {
      const r = await fetch(BASE + s).catch(() => null);
      if (r && r.ok) { audio.src = URL.createObjectURL(await r.blob()); return; }
    }
  })();
  const playBtn = document.getElementById("play"), seekEl = document.getElementById("seek"), tc = document.getElementById("tc");
  const viewSel = document.getElementById("view");
  for (const v of ["", ...Object.keys(scene.views || {})]) {
    const o = document.createElement("option"); o.value = v; o.textContent = v || "本編"; if (v === (Q.get("view") || "")) o.selected = true; viewSel.appendChild(o);
  }
  viewSel.onchange = () => { Q.set("view", viewSel.value); location.search = Q.toString(); };
  const fmt = (t) => { const f = Math.floor(t * fps); return [Math.floor(f / fps / 60), Math.floor(f / fps) % 60, f % fps].map((x) => String(x).padStart(2, "0")).join(":"); };
  let tNow = 0;
  function show(t) { tNow = t; seek(t); seekEl.value = Math.round((t / duration) * 1000); tc.textContent = fmt(t); }
  // 再生: 音が鳴っている間は音の時刻に合わせ、音が終わったあと（音より長い説明のパートなど）や音がないときは時計で進める
  let playing = false, wall0 = 0, t0 = 0;
  const audioOn = () => !audio.paused && !audio.ended;
  function start(t) {
    playing = true; t0 = t; wall0 = performance.now(); playBtn.textContent = "❚❚ 止める";
    if (audio.duration && t < audio.duration - 0.05) { audio.currentTime = t; audio.play().catch(() => {}); } else audio.pause();
  }
  function stop() { playing = false; audio.pause(); playBtn.textContent = "▶ 再生"; }
  playBtn.onclick = () => { if (playing) stop(); else start(tNow >= duration - 0.05 ? 0 : tNow); };
  seekEl.oninput = () => { const t = (seekEl.value / 1000) * duration; if (playing) start(t); show(t); };
  document.getElementById("explode").oninput = (e) => { explodeExtra = e.target.value * 0.5; show(tNow); };
  function fit() {
    if (RENDER) return;
    const s = Math.min(window.innerWidth / W, (window.innerHeight - 50) / H);
    frameEl.style.transform = `scale(${s})`; frameEl.style.marginBottom = `${H * s - H}px`; frameEl.style.marginRight = `${W * s - W}px`;
  }
  window.addEventListener("resize", fit); fit();
  function loop() {
    if (LIVE) {   // その場で動かす: 時計は live.js（声を鳴らす時計）。先のコマを書き足してから映す
      const t = LIVE_ENGINE.now();
      LIVE_ENGINE.tick(t);
      tNow = t; seek(t); tc.textContent = fmt(t);
    } else if (playing) {
      let t = t0 + (performance.now() - wall0) / 1000;
      if (audioOn()) { t = audio.currentTime; t0 = t; wall0 = performance.now(); }
      if (t >= duration) { t = duration; stop(); }
      show(t);
    }
    requestAnimationFrame(loop);
  }
  if (!RENDER) requestAnimationFrame(loop);

  // 書き出し用
  window.stage = { seek: (t) => seek(t), fps, frames: Math.round(duration * fps), duration, baseDur, size: [W, H], events: events.sort((a, b) => a.t - b.t),
    after: segs.map((S) => ({ start: S.start, dur: S.dur, from: S.soundFrom !== undefined ? T(S.soundFrom) : S.p0, gain: S.gain ?? 0.6, file: S.soundFile || null })) };
  if (CHECK) window.stage.check = makeCheck();
  show(0);
  document.body.dataset.ready = "1";

  // ---------- 部品を調べる口（?check=1。python -m celkit chara check） ----------
  //   pose({bones: {骨: {rot, x, y, sx, sy}}, lag: {ばねの骨: {rot, x, y}}, cel: ポーズ名}) … 骨の値と見せる絵を外から決める（null で戻す）。
  //     書いた骨は、タイムシートの値の代わりにその値（ゆれも足さない）。ばね・遅れの骨は、ばねを計算せず、ついていく骨の今の値に lag を足す
  //     （lag は 1 つ目のついていく骨に足す。{"mood_body": {...}} のように骨の名前ごとにも書ける）
  //   parts() … 部品の一覧（番号は描く順。0 は何もない所）
  //   codes(thr, crop) … いま見えている部品の番号と、部品の絵の中の位置（画素）を色にして描き、crop [x, y, 幅, 高さ]（画面の px、左上から）を
  //     base64 で返す。部品の絵のアルファが thr 以上の所だけ描き、あとから描く部品が上書きする（ふつうと同じ描く順・同じ網の形）。
  //     1 画素 4 byte: [番号, u の下 8 bit, v の下 8 bit, u の上 4 bit × 16 + v の上 4 bit]（u・v は絵の左上からの画素）。行は下から
  //     色を掛ける部品（頬の赤み）と字の部品は描かない（下を隠さないので）
  //   bones(t) … その時刻の骨の値（ばねの骨は、ついていく骨ごとの今の値 P0 と、ばねの値 P1）。visible() … いま見えている部品の名前
  function makeCheck() {
    const items = [];   // {id, name, layer, pose, mesh}
    for (const L of layers) {
      for (const [pose, m] of Object.entries(L.meshes)) items.push({ name: L.spec.id + (pose === "_" ? "" : ":" + pose), layer: L.spec.id, pose, mesh: m, base: true });
      for (const P of L.parts) if (P.spec.part && !P.mesh.userData.multiply) items.push({ name: P.spec.part, layer: L.spec.id, mesh: P.mesh });
    }
    items.forEach((it, i) => { it.id = i + 1; });
    if (items.length > 255) throw new Error("check: 部品が 255 より多い");
    const rt = new THREE.WebGLRenderTarget(W, H, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
    const codeMat = (map, id, thr) => {
      const im = map.image || {};
      map.updateMatrix();
      return new THREE.ShaderMaterial({
        uniforms: { map: { value: map }, uvT: { value: map.matrix }, id: { value: id }, thr: { value: thr },
                    size: { value: new THREE.Vector2(im.width || 1, im.height || 1) } },
        vertexShader: "varying vec2 vUv; uniform mat3 uvT; void main() { vUv = (uvT * vec3(uv, 1.0)).xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: `uniform sampler2D map; uniform float id; uniform float thr; uniform vec2 size; varying vec2 vUv;
          void main() {
            if (texture2D(map, vUv).a < thr) discard;
            vec2 p = clamp(floor(vec2(vUv.x, 1.0 - vUv.y) * size), vec2(0.0), size - 1.0);
            vec2 hi = floor(p / 256.0), lo = p - hi * 256.0;
            gl_FragColor = vec4(id, lo.x, lo.y, hi.x * 16.0 + hi.y) / 255.0;
          }`,
        transparent: true, blending: THREE.NoBlending, depthTest: false, depthWrite: false,
      });
    };
    const b64 = (u8) => { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
    const rigState = (t) => {
      const L = layers.find((x) => x.rig);
      if (!L) return {};
      const o = {};
      for (const s of L.rig.state(t)) o[s.B.name] = s.Fs ? Object.fromEntries(s.Fs.map((f) => [f.F.name, { P0: f.P0, P1: f.P1 }])) : s.P;
      return o;
    };
    return {
      pose(p) { checkPose = p || null; },
      parts() {
        return items.map((it) => {
          const im = (it.mesh.material.map && it.mesh.material.map.image) || {};
          return { id: it.id, name: it.name, layer: it.layer, pose: it.pose || null, base: !!it.base, w: im.width || 0, h: im.height || 0 };
        });
      },
      bones: rigState,
      visible() { return items.filter((it) => it.mesh.visible && (!it.mesh.parent || it.mesh.parent.visible !== false)).map((it) => it.name); },
      codes(thr = 0.5, crop = null) {
        const [cx, cy, cw, ch] = crop || [0, 0, W, H];
        const seen = [], swap = [];
        world.traverse((o) => { seen.push([o, o.visible]); });
        const on = new Set(items.filter((it) => it.mesh.visible && it.mesh.material.map && (it.mesh.parent ? it.mesh.parent.visible !== false : true)).map((it) => it.mesh));
        for (const [o] of seen) if ((o.isMesh || o.isLine || o.isPoints || o.isSprite) && !on.has(o)) o.visible = false;
        for (const it of items) if (on.has(it.mesh)) { swap.push([it.mesh, it.mesh.material]); it.mesh.material = codeMat(it.mesh.material.map, it.id, thr); }
        const bg = world.background, cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha();
        world.background = null;
        renderer.setClearColor(0x000000, 0);
        renderer.setRenderTarget(rt);
        renderer.clear();
        renderer.render(world, camera);
        const buf = new Uint8Array(cw * ch * 4);
        renderer.readRenderTargetPixels(rt, cx, H - cy - ch, cw, ch, buf);
        renderer.setRenderTarget(null);
        renderer.setClearColor(cc, ca);
        world.background = bg;
        for (const [m, mat] of swap) { m.material.dispose(); m.material = mat; }
        for (const [o, v] of seen) o.visible = v;
        return b64(buf);
      },
    };
  }
}

main().catch((e) => { document.body.dataset.error = String(e.stack || e); console.error(e); window.notice(String(e.stack || e)); });
