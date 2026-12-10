// Painted 2.5D: Draw Things paintings as camera layers, character cut-outs with
// lip-sync (mouth track from voices.py timing.json) and blinks. Design space 1080x1920.
import React from "react";
import { Img, staticFile } from "remotion";
import { W, H, FPS, blinkAt, Layer } from "./camera";

export type Line = { id: string; who: string; text: string; start: number; end: number; mouth: number[] };
export type Timing = { total: number; lines: Line[] };

// mouth openness 0..1 for a character at a global frame
export function mouthAt(T: Timing, who: string, frame: number) {
  const t = frame / FPS;
  for (const l of T.lines) {
    if (l.who !== who || t < l.start || t >= l.end) continue;
    const v = l.mouth[Math.floor((t - l.start) * FPS)] ?? 0;
    return v;
  }
  return 0;
}
export const speaking = (T: Timing, who: string, frame: number) =>
  T.lines.some((l) => l.who === who && frame / FPS >= l.start - 0.1 && frame / FPS < l.end + 0.1);


// full-frame painting with overscan so camera moves never reveal an edge
export const Bg: React.FC<{ src: string; over?: number; ox?: number; oy?: number }> = ({ src, over = 1.14, ox = 0, oy = 0 }) => {
  const w = W * over, h = H * over;
  return <Img src={staticFile(src)} style={{ position: "absolute", left: (W - w) / 2 + ox, top: (H - h) / 2 + oy, width: w, height: h, objectFit: "cover" }} />;
};

// cut-out picture placed by its bottom-centre point (feet/desk line) at (x, y), width w
export const Pic: React.FC<{ src: string; x: number; y: number; w: number; flip?: boolean; rot?: number; sy?: number; opacity?: number }> = ({ src, x, y, w, flip, rot = 0, sy = 1, opacity = 1 }) => (
  <div style={{ position: "absolute", left: x - w / 2, top: 0, width: w, height: y, display: "flex", alignItems: "flex-end", opacity }}>
    <Img src={staticFile(src)} style={{ width: w, transformOrigin: "50% 100%", transform: `scaleX(${flip ? -1 : 1}) scaleY(${sy}) rotate(${rot}deg)` }} />
  </div>
);

// Locked character masters (cut-outs) with face points in image pixels, for painted lip-sync and blinks.
export type Face = { src: string; w: number; h: number; eyes: [number, number][]; eye: [number, number];
  mouth: [number, number]; mw: number; mh: number; skin: string };
export const FACES: Record<string, Face> = {
  PIPPA: { src: "chars/pippa.png", w: 631, h: 1313, eyes: [[320, 261], [442, 256]], eye: [30, 17], mouth: [387, 366], mw: 64, mh: 26, skin: "#6b4434" },
  DOTTIE: { src: "chars/dottie.png", w: 692, h: 1296, eyes: [[282, 241], [427, 241]], eye: [24, 18], mouth: [352, 341], mw: 46, mh: 24, skin: "#7f5343" },
};
const INKC = "#120a0c";

// A character: the locked master picture, placed by its bottom-centre at (x, y) with width w.
// While their own line plays the painted mouth opens with the voice; blinks every 0.5-2.3 s; slow breath.
export const Actor: React.FC<{
  T: Timing; who: string; frame: number; x: number; y: number; w: number; flip?: boolean; seed?: number; lean?: number; tint?: string;
}> = ({ T, who, frame, x, y, w, flip, seed = 7, lean = 0, tint }) => {
  const F = FACES[who];
  const m = mouthAt(T, who, frame);
  const blink = blinkAt(frame, seed);
  const h = (w * F.h) / F.w;
  const breath = 1 + 0.006 * Math.sin((frame / FPS) * 2 * Math.PI * 0.25 + seed);
  const nod = speaking(T, who, frame) ? 0.5 * Math.sin(frame * 0.21 + seed) + m * 0.7 : 0;
  const [mx, my] = F.mouth;
  return (
    <div style={{ position: "absolute", left: x - w / 2, top: y - h, width: w, height: h, transformOrigin: "50% 100%",
      transform: `scaleX(${flip ? -1 : 1}) scaleY(${breath}) rotate(${(lean + nod) * (flip ? -1 : 1)}deg)`, filter: tint }}>
      <Img src={staticFile(F.src)} style={{ position: "absolute", left: 0, top: 0, width: w, height: h }} />
      <svg viewBox={`0 0 ${F.w} ${F.h}`} style={{ position: "absolute", left: 0, top: 0, width: w, height: h, overflow: "visible" }}>
        {m > 0.08 && (
          <g>
            <ellipse cx={mx} cy={my + 2} rx={(F.mw / 2) * (0.8 + 0.2 * m)} ry={F.mh * 0.35 + F.mh * 0.45 * m} fill={F.skin} />
            <ellipse cx={mx} cy={my + 2} rx={(F.mw / 2) * (0.62 + 0.18 * m)} ry={2 + F.mh * 0.42 * m} fill="#2b0f17" stroke={INKC} strokeWidth={3} />
            {m > 0.45 && <ellipse cx={mx} cy={my - F.mh * 0.3 * m + 2} rx={F.mw * 0.22} ry={F.mh * 0.08} fill="#efe3d6" />}
          </g>
        )}
        {blink && F.eyes.map(([ex, ey], i) => (
          <g key={i}>
            <ellipse cx={ex} cy={ey} rx={F.eye[0] * 1.1} ry={F.eye[1] * 1.15} fill={F.skin} />
            <path d={`M ${ex - F.eye[0]} ${ey + 2} Q ${ex} ${ey + F.eye[1] * 0.7} ${ex + F.eye[0]} ${ey + 2}`} fill="none" stroke={INKC} strokeWidth={4} strokeLinecap="round" />
          </g>
        ))}
      </svg>
    </div>
  );
};

// helpers to build camera layers
export const bgLayer = (src: string, d = 3, over?: number): Layer => ({ d, html: true, key: src, el: <Bg src={src} over={over} /> });
export const htmlLayer = (d: number, el: React.ReactNode, key?: string, sharp?: boolean): Layer => ({ d, html: true, el, key, sharp });

// ---- staged scenes (art/stage.py): one painting with the characters in it, faces at known points ----
export type SceneFace = { who: string; eyes: [number, number][]; eye: [number, number]; mouth: [number, number];
  mw: number; mh: number; skin: string };
export const SW = 768, SH = 1344;
export const sceneK = (over: number) => (H * over) / SH; // scene px -> frame px

// A staged painting filling the frame (with overscan), plus painted mouth movement and blinks per face.
export const Scene: React.FC<{ src: string; faces?: SceneFace[]; T: Timing; frame: number; over?: number; tint?: string }> = ({ src, faces = [], T, frame, over = 1.14, tint }) => {
  const k = sceneK(over), w = SW * k, h = SH * k;
  return (
    <div style={{ position: "absolute", left: (W - w) / 2, top: (H - h) / 2, width: w, height: h, filter: tint }}>
      <Img src={staticFile(src)} style={{ position: "absolute", left: 0, top: 0, width: w, height: h }} />
      <svg viewBox={`0 0 ${SW} ${SH}`} style={{ position: "absolute", left: 0, top: 0, width: w, height: h }}>
        {faces.map((f, i) => {
          const m = mouthAt(T, f.who, frame);
          const blink = blinkAt(frame, f.who === "PIPPA" ? 3 : 11);
          const [mx, my] = f.mouth;
          const sw = Math.max(1.2, f.mh * 0.12);
          return (
            <g key={i}>
              {m > 0.08 && (
                <g>
                  <ellipse cx={mx} cy={my + 1} rx={(f.mw / 2) * (0.8 + 0.2 * m)} ry={f.mh * 0.35 + f.mh * 0.45 * m} fill={f.skin} />
                  <ellipse cx={mx} cy={my + 1} rx={(f.mw / 2) * (0.62 + 0.18 * m)} ry={1 + f.mh * 0.42 * m} fill="#2b0f17" stroke="#120a0c" strokeWidth={sw} />
                  {m > 0.45 && <ellipse cx={mx} cy={my - f.mh * 0.3 * m + 1} rx={f.mw * 0.22} ry={f.mh * 0.08} fill="#efe3d6" />}
                </g>
              )}
              {blink && f.eyes.map(([ex, ey], j) => (
                <g key={j}>
                  <ellipse cx={ex} cy={ey} rx={f.eye[0] * 1.1} ry={f.eye[1] * 1.15} fill={f.skin} />
                  <path d={`M ${ex - f.eye[0]} ${ey + 1} Q ${ex} ${ey + f.eye[1] * 0.7} ${ex + f.eye[0]} ${ey + 1}`} fill="none" stroke="#120a0c" strokeWidth={sw * 1.4} strokeLinecap="round" />
                </g>
              ))}
            </g>
          );
        })}
      </svg>
    </div>
  );
};
