// Sound: node audio/score.mjs <episodeDir>
// Reads <ep>/cues.json + public/<ep>/voice.wav, synthesizes an original score and SFX,
// ducks the music under the voice and writes public/<ep>/mix.wav (48 kHz stereo) + stems.
// Standard mix: music +3 dB, SFX -6 dB, voice unchanged.
import fs from "node:fs";
import path from "node:path";
import { readWav, writeWav, db } from "./wav.mjs";
import { execFileSync } from "node:child_process";

const ep = process.argv[2];
const name = path.basename(ep);
const cues = JSON.parse(fs.readFileSync(path.join(ep, "cues.json"), "utf8"));
const SR = 48000;
const voice = readWav(path.join("public", name, "voice.wav")).data;
const N = Math.max(voice.length, Math.ceil(cues.total * SR));
const TAU = Math.PI * 2;
let seed = 12345;
const rnd = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);
const noise = () => rnd() * 2 - 1;

const musL = new Float32Array(N), musR = new Float32Array(N);
const sfxL = new Float32Array(N), sfxR = new Float32Array(N);
const add = (L, R, i, v, pan = 0) => { if (i >= 0 && i < N) { L[i] += v * (1 - pan) * 0.5 * 1.41; R[i] += v * (1 + pan) * 0.5 * 1.41; } };
const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);

// ---------------- instruments ----------------
function pad(t0, dur, notes, gain, bright = 0.5) {
  const a = Math.floor(t0 * SR), n = Math.floor(dur * SR);
  const att = 0.9 * SR, rel = 1.2 * SR;
  notes.forEach((m, k) => {
    const f = mtof(m), pan = ((k % 3) - 1) * 0.35;
    let ph1 = rnd(), ph2 = rnd(), ph3 = rnd(), lp = 0;
    for (let i = 0; i < n + rel; i++) {
      const env = Math.min(1, i / att) * (i > n ? Math.max(0, 1 - (i - n) / rel) : 1);
      const vib = 1 + 0.0025 * Math.sin(TAU * 4.8 * (i / SR) + k);
      ph1 += (f * vib) / SR; ph2 += (f * 1.004) / SR; ph3 += (f * 0.996) / SR;
      const tri = (p) => 4 * Math.abs((p % 1) - 0.5) - 1;
      const saw = (p) => 2 * (p % 1) - 1;
      const raw = tri(ph1) * 0.6 + saw(ph2) * 0.2 * bright + tri(ph3) * 0.4;
      lp += (raw - lp) * (0.05 + 0.1 * bright);
      add(musL, musR, a + i, lp * env * gain / notes.length, pan);
    }
  });
}
function pluck(t0, m, gain, pan = 0, decay = 1.6) {
  const a = Math.floor(t0 * SR), f = mtof(m), n = Math.floor(decay * 1.5 * SR);
  for (let i = 0; i < n; i++) {
    const t = i / SR, env = Math.exp(-t * (3.2 / decay)) * Math.min(1, i / 60);
    const v = Math.sin(TAU * f * t) + 0.35 * Math.sin(TAU * f * 2.01 * t) * Math.exp(-t * 6) + 0.12 * Math.sin(TAU * f * 3.98 * t) * Math.exp(-t * 12);
    add(musL, musR, a + i, v * env * gain, pan);
  }
}
function bass(t0, m, dur, gain) {
  const a = Math.floor(t0 * SR), f = mtof(m), n = Math.floor(dur * SR);
  for (let i = 0; i < n; i++) {
    const t = i / SR, env = Math.min(1, i / 400) * Math.exp(-t * 2.2);
    add(musL, musR, a + i, (Math.sin(TAU * f * t) + 0.25 * Math.sin(TAU * f * 2 * t)) * env * gain, 0);
  }
}

// ---------------- score from mood segments ----------------
const BPM = 84, beat = 60 / BPM, bar = beat * 4;
const PROG = { // D minor, warm
  calm: [[50, 57, 60, 64, 65], [46, 53, 57, 62, 65], [43, 50, 58, 62, 65], [45, 52, 57, 61, 64]],
  resolve: [[46, 53, 57, 62, 69], [41, 48, 57, 60, 64], [43, 50, 55, 62, 67], [50, 57, 62, 65, 69]],
  tension: [[38, 45, 50, 53, 56], [38, 45, 51, 53, 57]],
};
const ARP = [0, 2, 4, 3, 1, 3, 4, 2];
const segs = cues.music.filter((m) => m.mood !== "sting").sort((a, b) => a.t - b.t);
segs.forEach((sg, si) => {
  const end = si + 1 < segs.length ? segs[si + 1].t : cues.total;
  if (sg.mood === "stop") return;
  const prog = PROG[sg.mood] ?? PROG.calm;
  let k = 0;
  for (let t = sg.t; t < end - 0.2; t += bar * 2, k++) {
    const ch = prog[k % prog.length];
    const d = Math.min(bar * 2, end - t);
    pad(t, d, ch.slice(1), sg.mood === "tension" ? 0.16 : 0.2, sg.mood === "tension" ? 0.8 : 0.4);
    bass(t, ch[0] - 12 + 12, Math.min(bar * 2, d), sg.mood === "tension" ? 0.0 : 0.12);
    const step = sg.mood === "tension" ? beat / 2 : beat;
    for (let s = 0; t + s * step < t + d - 0.1; s++) {
      const tt = t + s * step;
      if (sg.mood === "tension") {
        bass(tt, ch[0], step * 0.9, s % 2 ? 0.08 : 0.16);
        if (s % 4 === 3) pluck(tt, ch[4] + 12, 0.05, 0.4, 0.8);
      } else if (sg.mood === "calm" && (s % 2 === 0 || rnd() < 0.35)) {
        pluck(tt, ch[1 + ARP[s % 8] % 4] + 12, 0.075, (s % 3 - 1) * 0.5, 1.8);
      } else if (sg.mood === "resolve" && s % 2 === 0) {
        pluck(tt, ch[1 + ARP[s % 8] % 4] + 12, 0.06, (s % 3 - 1) * 0.4, 2.4);
      }
    }
  }
});
for (const st of cues.music.filter((m) => m.mood === "sting")) {
  bass(st.t, 26, 3, 0.5);
  [74, 77, 81, 86].forEach((m, i) => pluck(st.t + i * 0.012, m, 0.07, (i - 1.5) * 0.3, 3));
}


// ---------------- recorded SFX (Kenney RPG Audio, CC0) ----------------
const REC_DIR = "sfx/kenney_rpg/Audio", CACHE = "sfx/cache";
const recCache = {};
function rec(file) {
  if (recCache[file]) return recCache[file];
  const out = path.join(CACHE, file.replace(/\.ogg$/, ".wav"));
  if (!fs.existsSync(out)) {
    fs.mkdirSync(CACHE, { recursive: true });
    execFileSync("ffmpeg", ["-v", "error", "-y", "-i", path.join(REC_DIR, file), "-ar", "48000", "-ac", "1", out]);
  }
  return (recCache[file] = readWav(out).data);
}
function playRec(a, file, g, pan = 0, rate = 1) {
  const d = rec(file);
  const p = d.reduce((m, v) => Math.max(m, Math.abs(v)), 0) || 1;
  const n = Math.floor(d.length / rate);
  for (let i = 0; i < n; i++) {
    const x = i * rate, k = Math.floor(x), fr = x - k;
    const v = (d[k] ?? 0) * (1 - fr) + (d[k + 1] ?? 0) * fr;
    add(sfxL, sfxR, a + i, (v / p) * g * 0.6, pan);
  }
}
const pick = (arr) => arr[Math.floor(rnd() * arr.length)];
const REC = {
  doorOpen: ["doorOpen_1.ogg", "doorOpen_2.ogg"],
  doorClose: ["doorClose_1.ogg", "doorClose_2.ogg", "doorClose_3.ogg", "doorClose_4.ogg"],
  creak: ["creak1.ogg", "creak2.ogg", "creak3.ogg"],
  step: ["footstep00.ogg", "footstep01.ogg", "footstep02.ogg", "footstep03.ogg", "footstep04.ogg", "footstep05.ogg", "footstep06.ogg", "footstep07.ogg", "footstep08.ogg", "footstep09.ogg"],
  cloth: ["cloth1.ogg", "cloth2.ogg", "cloth3.ogg", "cloth4.ogg"],
  page: ["bookFlip1.ogg", "bookFlip2.ogg", "bookFlip3.ogg"],
  bookOpen: ["bookOpen.ogg"], bookClose: ["bookClose.ogg"],
  place: ["bookPlace1.ogg", "bookPlace2.ogg", "bookPlace3.ogg"],
  latch: ["metalLatch.ogg"], metalClick: ["metalClick.ogg"],
  leather: ["handleSmallLeather.ogg", "handleSmallLeather2.ogg"],
};

// ---------------- SFX ----------------
function lpNoise(a, n, envF, cut, gain, pan = 0, hp = 0) {
  let lp = 0, lp2 = 0;
  for (let i = 0; i < n; i++) {
    const c = typeof cut === "function" ? cut(i / n) : cut;
    lp += (noise() - lp) * c;
    lp2 += (lp - lp2) * hp;
    add(sfxL, sfxR, a + i, (hp ? lp - lp2 : lp) * envF(i / n, i) * gain, pan);
  }
}
const SFX = {
  whoosh: (a, d = 0.7, g) => lpNoise(a, d * SR, (x) => Math.sin(Math.PI * x) ** 2, (x) => 0.02 + 0.25 * Math.sin(Math.PI * x), g * 1.6),
  wind: (a, d = 6, g) => lpNoise(a, d * SR, (x) => Math.min(1, x * 6, (1 - x) * 6) * (0.7 + 0.3 * Math.sin(x * 9)), 0.012, g * 1.2, 0),
  paper: (a, d = 0.45, g) => lpNoise(a, d * SR, (x, i) => Math.exp(-x * 3) * (0.4 + 0.6 * Math.abs(Math.sin(i / 700))), 0.5, g * 0.6, 0.2, 0.2),
  rustle: (a, d = 1.2, g) => lpNoise(a, d * SR, (x, i) => Math.min(1, x * 8, (1 - x) * 4) * (0.3 + 0.7 * Math.abs(Math.sin(i / 1100 + Math.sin(i / 3000)))), 0.45, g * 0.5, -0.2, 0.25),
  tape: (a, d = 0.8, g) => lpNoise(a, d * SR, (x, i) => Math.min(1, x * 20) * (1 - x) * (0.5 + 0.5 * Math.sign(Math.sin(i / 90 + Math.sin(i / 400) * 3))), 0.7, g * 0.55, 0.1, 0.3),
  click: (a, d, g) => lpNoise(a, 0.03 * SR, (x) => Math.exp(-x * 8), 0.8, g * 0.7, 0.1),
  typing: (a, d = 1.5, g) => { for (let t = 0; t < d; t += 0.07 + rnd() * 0.12) SFX.click(a + Math.floor(t * SR), 0, g * (0.6 + rnd() * 0.4)); },
  thud: (a, d, g) => { for (let i = 0; i < 0.35 * SR; i++) { const t = i / SR; add(sfxL, sfxR, a + i, Math.sin(TAU * (70 - 30 * t) * t) * Math.exp(-t * 10) * g, 0); } lpNoise(a, 0.08 * SR, (x) => Math.exp(-x * 6), 0.2, g * 0.5); },
  boom: (a, d, g) => { for (let i = 0; i < 2 * SR; i++) { const t = i / SR; add(sfxL, sfxR, a + i, Math.sin(TAU * (48 - 14 * t) * t) * Math.exp(-t * 1.8) * g * 1.2, 0); } lpNoise(a, 1.6 * SR, (x) => Math.exp(-x * 4), 0.03, g * 1.4); },
  stamp: (a, d, g) => { SFX.thud(a, 0, g); SFX.click(a, 0, g); },
  bell: (a, d, g) => {
    [0, 0.09, 0.2].forEach((o, k) => {
      const s0 = a + Math.floor(o * SR);
      for (let i = 0; i < 1.4 * SR; i++) {
        const t = i / SR, e = Math.exp(-t * 3.5) * (1 - k * 0.25);
        add(sfxL, sfxR, s0 + i, (Math.sin(TAU * 2093 * t) + 0.6 * Math.sin(TAU * 2960 * t) + 0.3 * Math.sin(TAU * 4400 * t)) * e * g * 0.25, 0.3);
      }
    });
  },
  door: (a, d = 0.7, g) => {
    let ph = 0;
    for (let i = 0; i < d * SR; i++) {
      const x = i / (d * SR), f = 160 + 140 * Math.sin(x * 7) + 60 * Math.sin(x * 23);
      ph += f / SR;
      const v = (2 * (ph % 1) - 1) * (0.5 + 0.5 * Math.sin(i / 200));
      add(sfxL, sfxR, a + i, v * Math.sin(Math.PI * x) * g * 0.18, -0.2);
    }
    SFX.click(a + Math.floor(d * SR), 0, g);
  },
  horn: (a, d = 2.6, g) => {
    let lp = 0;
    for (let i = 0; i < d * SR; i++) {
      const t = i / SR, x = i / (d * SR);
      const v = ((2 * ((110 * t) % 1) - 1) + (2 * ((164.8 * t) % 1) - 1)) * 0.5;
      lp += (v - lp) * 0.02;
      add(sfxL, sfxR, a + i, lp * Math.min(1, x * 5, (1 - x) * 3) * g * 0.8, 0.5);
    }
  },
};
for (const c of cues.sfx) {
  const g0 = db(c.gain ?? 0) * 0.5, a0 = Math.floor(c.t * SR);
  if (c.type === "steps") { // a walk: c.n steps every c.every s
    for (let k = 0; k < (c.n ?? 4); k++) playRec(a0 + Math.floor(k * (c.every ?? 0.5) * SR), pick(REC.step), g0 * (0.75 + 0.25 * rnd()), c.pan ?? 0, 0.95 + rnd() * 0.1);
    continue;
  }
  if (c.type === "ticks") { // wall clock: soft alternating metal clicks once a second
    for (let k = 0; k < (c.n ?? 4); k++) playRec(a0 + k * SR, "metalClick.ogg", g0 * 0.35, 0.3, k % 2 ? 1.35 : 1.15);
    continue;
  }
  if (REC[c.type]) { playRec(a0, pick(REC[c.type]), g0, c.pan ?? 0, c.rate ?? 1); continue; }
  const fn = SFX[c.type];
  if (!fn) { console.warn("unknown sfx", c.type); continue; }
  fn(Math.floor(c.t * SR), c.dur, db(c.gain ?? 0) * 0.5);
}

// simple room on SFX: two short delays
for (const [dl, g] of [[0.031, 0.22], [0.057, 0.15]]) {
  const o = Math.floor(dl * SR);
  for (let i = N - 1; i >= o; i--) { sfxL[i] += sfxR[i - o] * g; sfxR[i] += sfxL[i - o] * g; }
}

// ---------------- mix ----------------
const peak = (a) => a.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
const vNorm = db(-3) / (peak(voice) || 1);
const env = new Float32Array(N);
let e = 0;
for (let i = 0; i < N; i++) {
  const x = Math.abs((voice[i] ?? 0) * vNorm);
  e = x > e ? e + (x - e) * 0.004 : e + (x - e) * 0.00006;
  env[i] = e;
}
const mPeak = Math.max(peak(musL), peak(musR)) || 1, sPeak = Math.max(peak(sfxL), peak(sfxR)) || 1;
const MUS = (db(-17) / mPeak) * db(3), SFXG = (db(-6) / sPeak) * db(-6);
const MASTER = db(5); // loudness for phone speakers; tanh is the limiter
const L = new Float32Array(N), R = new Float32Array(N);
for (let i = 0; i < N; i++) {
  const duck = 1 - 0.55 * Math.min(1, env[i] / 0.25);
  const v = (voice[i] ?? 0) * vNorm;
  L[i] = Math.tanh(MASTER * (v + musL[i] * MUS * duck + sfxL[i] * SFXG));
  R[i] = Math.tanh(MASTER * (v + musR[i] * MUS * duck + sfxR[i] * SFXG));
}
// fade the last second
for (let i = 0; i < SR; i++) { const g = i / SR; L[N - 1 - i] *= g; R[N - 1 - i] *= g; }
const out = path.join("public", name);
writeWav(path.join(out, "mix.wav"), [L, R], SR);
fs.mkdirSync(path.join("out", name, "stems"), { recursive: true });
writeWav(path.join("out", name, "stems", "music.wav"), [musL.map((v) => v * MUS), musR.map((v) => v * MUS)], SR);
writeWav(path.join("out", name, "stems", "sfx.wav"), [sfxL.map((v) => v * SFXG), sfxR.map((v) => v * SFXG)], SR);
console.log(`mix ${(N / SR).toFixed(2)} s -> ${out}/mix.wav`);
