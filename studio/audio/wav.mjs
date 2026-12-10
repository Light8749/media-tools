// Minimal WAV I/O (16-bit PCM) and helpers shared by the audio scripts.
import fs from "node:fs";

export function readWav(file) {
  const b = fs.readFileSync(file);
  let p = 12, fmt = null, data = null;
  while (p < b.length - 8) {
    const id = b.toString("ascii", p, p + 4), size = b.readUInt32LE(p + 4);
    if (id === "fmt ") fmt = { ch: b.readUInt16LE(p + 10), sr: b.readUInt32LE(p + 12), bits: b.readUInt16LE(p + 22) };
    if (id === "data") data = b.subarray(p + 8, p + 8 + size);
    p += 8 + size + (size & 1);
  }
  const n = data.length / 2 / fmt.ch;
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) out[i] = data.readInt16LE(i * 2 * fmt.ch) / 32768;
  return { sr: fmt.sr, data: out };
}

// mono or stereo ([L, R]) Float32Array -> 16-bit WAV
export function writeWav(file, chans, sr) {
  const ch = Array.isArray(chans) ? chans : [chans];
  const n = ch[0].length;
  const b = Buffer.alloc(44 + n * 2 * ch.length);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2 * ch.length, 4); b.write("WAVE", 8);
  b.write("fmt ", 12); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(ch.length, 22);
  b.writeUInt32LE(sr, 24); b.writeUInt32LE(sr * 2 * ch.length, 28); b.writeUInt16LE(2 * ch.length, 32);
  b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(n * 2 * ch.length, 40);
  let o = 44;
  for (let i = 0; i < n; i++) for (const c of ch) {
    b.writeInt16LE(Math.max(-32767, Math.min(32767, Math.round(c[i] * 32767))), o); o += 2;
  }
  fs.writeFileSync(file, b);
}

export function trimSilence(d, sr, thr = 0.008, pad = 0.02) {
  let a = 0, z = d.length - 1;
  while (a < d.length && Math.abs(d[a]) < thr) a++;
  while (z > a && Math.abs(d[z]) < thr) z--;
  const p = Math.round(pad * sr);
  return d.slice(Math.max(0, a - p), Math.min(d.length, z + p));
}

export const db = (x) => Math.pow(10, x / 20);
