// node rendermp4.mjs <Comp> <out.mp4>  (programmatic render; the CLI hung at "Getting composition")
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import path from "node:path";
const [comp, out] = process.argv.slice(2);
const webpackOverride = (c) => ({ ...c, resolve: { ...c.resolve, modules: ["node_modules"] } });
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts"), webpackOverride });
const composition = await selectComposition({ serveUrl, id: comp, chromiumOptions: { gl: process.env.GL || "angle" } });
let last = -1;
await renderMedia({ serveUrl, composition, chromiumOptions: { gl: process.env.GL || "angle" }, codec: "h264", crf: 21, x264Preset: "slow", muted: true, concurrency: Number(process.env.CONC || 4), outputLocation: out,
  onProgress: ({ progress }) => { const p = Math.floor(progress * 20); if (p !== last) { last = p; console.log(`${p * 5}%`); } } });
console.log("done", out);
