// 2.5D stage: painted SVG layers at depths, a camera with parallax, lens blur by depth,
// impact kicks, crossfades, white flash and a light grade. Design space 1080x1920.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const smoother = (t: number) => { const x = clamp(t); return x * x * x * (x * (x * 6 - 15) + 10); };
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export const W = 1080, H = 1920, FPS = 30;

export type Layer = { d: number; el: React.ReactNode; key?: string; sharp?: boolean; html?: boolean };
export type Cam = { x: number; y: number; z: number; r?: number };
export type Grade = "dusk" | "lamp" | "night";
export type ShotDef = {
  id: string;
  a: number; b: number;                         // frames [a, b)
  layers: (f: number) => Layer[];               // f = frame inside the shot
  cam: (f: number, n: number) => Cam;           // n = shot length
  dof?: number; focus?: number;                 // blur px at 1080 for the far field, focus depth
  grade?: Grade;
  xfade?: number;                               // crossfade frames INTO this shot
};

// key-framed camera: [frame, cam] pairs with smootherstep between, plus a slow creep so holds never freeze
export function keys(k: [number, Cam][], creep = 0.0022) {
  return (f: number): Cam => {
    let c: Cam = k[0][1];
    if (f >= k[k.length - 1][0]) c = k[k.length - 1][1];
    else
      for (let i = 0; i < k.length - 1; i++) {
        if (f >= k[i][0] && f < k[i + 1][0]) {
          const t = smoother((f - k[i][0]) / (k[i + 1][0] - k[i][0]));
          const A = k[i][1], B = k[i + 1][1];
          c = { x: lerp(A.x, B.x, t), y: lerp(A.y, B.y, t), z: lerp(A.z, B.z, t), r: lerp(A.r ?? 0, B.r ?? 0, t) };
          break;
        }
      }
    return { ...c, z: c.z * (1 + creep * f) };
  };
}

const LayerView: React.FC<{ L: Layer; cam: Cam; dof: number; focus: number }> = ({ L, cam, dof, focus }) => {
  const ze = 1 + (cam.z - 1) / L.d;
  const tx = -cam.x / L.d, ty = -cam.y / L.d;
  const blur = L.sharp ? 0 : Math.min(dof * 1.4, dof * Math.abs(1 - focus / L.d));
  if (L.html)
    return (
      <div style={{ position: "absolute", left: 0, top: 0, width: W, height: H, transformOrigin: `${W / 2}px ${H / 2}px`,
        transform: `scale(${ze}) translate(${tx}px, ${ty}px)`, filter: blur > 0.4 ? `blur(${blur.toFixed(2)}px)` : undefined }}>
        {L.el}
      </div>
    );
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}
      style={{ position: "absolute", left: 0, top: 0, overflow: "visible", transformOrigin: `${W / 2}px ${H / 2}px`,
        transform: `scale(${ze}) translate(${tx}px, ${ty}px)`, filter: blur > 0.4 ? `blur(${blur.toFixed(2)}px)` : undefined }}>
      {L.el}
    </svg>
  );
};

const GRADE: Record<Grade, string> = {
  dusk: "radial-gradient(ellipse 85% 70% at 55% 42%, rgba(255,214,170,0) 55%, rgba(74,40,62,0.38) 100%)",
  lamp: "radial-gradient(ellipse 80% 65% at 50% 45%, rgba(255,200,140,0) 50%, rgba(52,28,44,0.5) 100%)",
  night: "radial-gradient(ellipse 80% 65% at 50% 45%, rgba(120,150,220,0) 50%, rgba(20,16,40,0.55) 100%)",
};

export const ShotView: React.FC<{ s: ShotDef; f: number; kick: number }> = ({ s, f, kick }) => {
  const n = s.b - s.a;
  const cam = s.cam(f, n);
  const layers = s.layers(f);
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: "#000" }}>
      <AbsoluteFill style={{ transformOrigin: "50% 50%", transform: `translate(${kick}px, ${kick * 0.6}px) rotate(${cam.r ?? 0}deg) scale(${1 + Math.abs(cam.r ?? 0) * 0.012})` }}>
        {layers.map((L, i) => (
          <LayerView key={L.key ?? i} L={L} cam={cam} dof={s.dof ?? 0} focus={s.focus ?? 1} />
        ))}
      </AbsoluteFill>
      <AbsoluteFill style={{ background: GRADE[s.grade ?? "dusk"] }} />
    </AbsoluteFill>
  );
};

// The whole episode: shots, crossfades, flashes, kicks.
export const Film: React.FC<{ shots: ShotDef[]; flashes?: number[]; kicks?: [number, number][]; fadeOut?: number; total: number }> = ({ shots, flashes = [], kicks = [], fadeOut = 20, total }) => {
  const fr = useCurrentFrame();
  let kick = 0;
  for (const [k, amp] of kicks) {
    const d = fr - k;
    if (d >= 0 && d < 8) kick += amp * (d % 2 === 0 ? 1 : -1) * (1 - d / 8);
  }
  const i = shots.findIndex((s) => fr >= s.a && fr < s.b);
  const cur = shots[i === -1 ? shots.length - 1 : i];
  const xf = cur.xfade ?? 0;
  const prev = i > 0 ? shots[i - 1] : null;
  const inX = prev && xf > 0 && fr - cur.a < xf;
  let flash = 0;
  for (const fl of flashes) {
    const d = fr - fl;
    if (d >= 0 && d < 10) flash = Math.max(flash, d < 2 ? 1 : 1 - (d - 2) / 8);
  }
  const fade = clamp((fr - (total - fadeOut)) / fadeOut);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {inX && prev && <ShotView s={prev} f={fr - prev.a} kick={0} />}
      <AbsoluteFill style={{ opacity: inX ? smoother((fr - cur.a) / xf) : 1 }}>
        <ShotView s={cur} f={fr - cur.a} kick={kick} />
      </AbsoluteFill>
      {flash > 0 && <AbsoluteFill style={{ background: "#fff8ec", opacity: flash }} />}
      {fade > 0 && <AbsoluteFill style={{ background: "#0d0810", opacity: fade }} />}
    </AbsoluteFill>
  );
};

// blink helper: 4-frame blinks every 0.5-2.3 s, seeded per character
export function blinkAt(f: number, seed: number) {
  let t = 0, k = seed;
  while (t <= f) {
    k = (k * 9301 + 49297) % 233280;
    const gap = 15 + Math.floor((k / 233280) * 54);
    t += gap;
    if (f >= t && f < t + 4) return true;
    t += 4;
  }
  return false;
}

// mouth flap while a line is spoken (quoted dialogue)
export function talk(f: number, a: number, b: number) {
  if (f < a || f > b) return 0;
  const x = Math.sin(f * 1.9) * 0.5 + Math.sin(f * 0.83) * 0.35 + 0.35;
  return clamp(x);
}
