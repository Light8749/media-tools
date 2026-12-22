// On-screen words for Shorts: a big hook line in the first seconds and word-by-word captions synced to the voice.
// Word times are spread over each spoken line by word length (timing.json has line start/end, not word times).
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { FPS } from "./camera";

export type TLine = { text: string; start: number; end: number };
type Word = { w: string; a: number; b: number };
type Chunk = { words: Word[]; a: number; b: number };

const OUTLINE = [[-6, 0], [6, 0], [0, -6], [0, 6], [-4, -4], [4, -4], [-4, 4], [4, 4]]
  .map(([x, y]) => `${x}px ${y}px 0 #000`).join(", ") + ", 0 10px 24px rgba(0,0,0,0.65)";

export function chunks(lines: TLine[], maxWords = 3): Chunk[] {
  const out: Chunk[] = [];
  for (const l of lines) {
    const ws = (l.text || "").split(/\s+/).filter(Boolean);
    if (!ws.length) continue;
    const wt = ws.map((w) => w.replace(/[^\p{L}\p{N}]/gu, "").length + 2);
    const tot = wt.reduce((x, y) => x + y, 0);
    let t = l.start;
    const words: Word[] = ws.map((w, i) => { const d = ((l.end - l.start) * wt[i]) / tot; const r = { w, a: t, b: t + d }; t += d; return r; });
    let cur: Word[] = [];
    words.forEach((w, i) => {
      cur.push(w);
      const brk = /[.,!?;:…—]$/.test(w.w) || cur.length >= maxWords || i === words.length - 1;
      if (brk) { out.push({ words: cur, a: cur[0].a, b: cur[cur.length - 1].b }); cur = []; }
    });
  }
  return out;
}

export const Captions: React.FC<{ lines: TLine[]; hook?: string; captions?: boolean }> = ({ lines, hook, captions = true }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const cs = React.useMemo(() => chunks(lines), [lines]);
  const hookOn = !!hook && t < 2.2;
  const c = captions ? cs.find((x) => t >= x.a && t < x.b + 0.05) : undefined;
  const pop = c ? Math.min(1, (t - c.a) * 10) : 0;
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {hookOn && (
        <div style={{ position: "absolute", top: 250, left: 60, right: 60, textAlign: "center",
          opacity: Math.min(1, t * 8, (2.2 - t) * 4) }}>
          <span style={{ display: "inline-block", background: "rgba(10,6,8,0.78)", color: "#ffd84a", padding: "18px 30px",
            borderRadius: 18, fontFamily: "Arial Black, Impact, 'DejaVu Sans', sans-serif", fontWeight: 900, fontSize: 82,
            lineHeight: 1.08, textTransform: "uppercase", letterSpacing: 1 }}>{hook}</span>
        </div>
      )}
      {c && !hookOn && (
        <div style={{ position: "absolute", top: 1180, left: 50, right: 50, textAlign: "center",
          transform: `scale(${0.86 + 0.14 * pop})`, transformOrigin: "50% 50%" }}>
          {c.words.map((w, i) => (
            <span key={i} style={{ fontFamily: "Arial Black, Impact, 'DejaVu Sans', sans-serif", fontWeight: 900, fontSize: 96,
              lineHeight: 1.12, textTransform: "uppercase", color: t >= w.a && t < w.b ? "#ffd84a" : "#ffffff",
              textShadow: OUTLINE, margin: "0 12px", display: "inline-block" }}>{w.w}</span>
          ))}
        </div>
      )}
    </AbsoluteFill>
  );
};
