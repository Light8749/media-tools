// Documentary episode builder: one painted still per beat, slow camera moves, crossfades.
// Every documentary episode is just a PLAN list (image, start second, move, grade, crossfade frames).
import React from "react";
import { Film, ShotDef, keys, FPS, Cam, Grade } from "./camera";
import { bgLayer } from "./painted";
import { Captions, TLine } from "./caps";

export type Move = "in" | "out" | "left" | "right" | "up" | "down" | "closeA" | "closeB" | "closeC";
export type Beat = [string, number, Move, Grade, number];
const MOVES: Record<Move, [Cam, Cam]> = {
  in: [{ x: 0, y: 0, z: 1.0 }, { x: 0, y: -30, z: 1.18 }],
  out: [{ x: 0, y: -20, z: 1.2 }, { x: 0, y: 10, z: 1.02 }],
  left: [{ x: 70, y: 0, z: 1.12 }, { x: -70, y: -10, z: 1.16 }],
  right: [{ x: -70, y: 0, z: 1.12 }, { x: 70, y: -10, z: 1.16 }],
  up: [{ x: 0, y: 90, z: 1.12 }, { x: 0, y: -70, z: 1.16 }],
  down: [{ x: 0, y: -80, z: 1.12 }, { x: 0, y: 70, z: 1.16 }],
  // punch-in cuts: a close crop of the same painting, so the picture changes every few seconds
  closeA: [{ x: -110, y: -160, z: 1.5 }, { x: -80, y: -140, z: 1.58 }],
  closeB: [{ x: 120, y: 60, z: 1.45 }, { x: 90, y: 40, z: 1.53 }],
  closeC: [{ x: 0, y: 200, z: 1.55 }, { x: 0, y: 170, z: 1.62 }],
};
export type Opts = { lines?: TLine[]; hook?: string; captions?: boolean };
export const sec = (t: number) => Math.round(t * FPS);

export function makeDoc(folder: string, totalSec: number, plan: Beat[], flashes: number[], kicks: [number, number][], opts: Opts = {}) {
  const frames = Math.ceil(totalSec * FPS);
  const shots: ShotDef[] = plan.map(([img, t, mv, grade, xf], i) => {
    const a = sec(t), b = i + 1 < plan.length ? sec(plan[i + 1][1]) : frames;
    const [c0, c1] = MOVES[mv];
    return { id: `${img}_${i}`, a, b, grade, xfade: xf || undefined,
      layers: () => [bgLayer(`${folder}/${img}.png`, 1.5, 1.22)], cam: keys([[0, c0], [b - a, c1]], 0.0008) };
  });
  const C: React.FC = () => (
    <>
      <Film shots={shots} flashes={flashes.map(sec)} kicks={kicks.map(([t, k]) => [sec(t), k] as [number, number])} fadeOut={40} total={frames} />
      {(opts.captions || opts.hook) && <Captions lines={opts.lines ?? []} hook={opts.hook} captions={!!opts.captions} />}
    </>
  );
  return { frames, C };
}
