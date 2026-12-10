# Dialogue voices: ../.venv/bin/python -I audio/voices.py src/ep001
# Reads <ep>/dialogue.json: { lead, tail, gap, lines: [{id, who, text, gap?, speed?}] }
# Cast (series/CHARACTERS.md): Kokoro voices, local and free.
# Writes public/<ep>/voice.wav (48 kHz mono), public/<ep>/lines/<id>.wav and <ep>/timing.json
# (start/end seconds per line + a 30 fps mouth-openness track for lip-sync).
import json, os, sys
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

CAST = {
    "PIPPA": ("bf_isabella", 1.0, "en-gb"),
    "DOTTIE": ("af_nicole", 0.95, "en-us"),
    "NARRATOR": ("am_puck", 1.0, "en-us"),
}
ep = sys.argv[1]
name = os.path.basename(ep.rstrip("/"))
cfg = json.load(open(os.path.join(ep, "dialogue.json")))
SR = 48000
os.makedirs(f"public/{name}/lines", exist_ok=True)

def trim(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    return a[max(0, idx[0] - 480): idx[-1] + 960]

def resample(a, sr):
    if sr == SR:
        return a
    x = np.arange(0, len(a), sr / SR)
    return np.interp(x, np.arange(len(a)), a).astype(np.float32)

t = cfg.get("lead", 0.5)
GEM_MODELS = ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts"]
GEM_VOICE = os.environ.get("GEM_VOICE", "Charon")
GEM_STYLE = ""  # style instructions get read aloud by the TTS models; Charon is already a calm narrator voice


def gemini_line(model, text):
    import base64, time, urllib.request, urllib.error
    body = {"contents": [{"parts": [{"text": GEM_STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEM_VOICE}}}}}
    for attempt in range(3):
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                     json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                         "x-goog-api-key": os.environ["GEMINI_KEY"]})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=120))
            pcm = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768, 24000
        except urllib.error.HTTPError as e:
            if e.code == 429 and "day" in e.read().decode().lower():
                raise  # daily free limit used up: try the next model
            time.sleep(15 * (attempt + 1))
        except Exception:
            time.sleep(5)
    raise RuntimeError(model + " failed")


def synth_all():
    """Gemini voice for the whole episode (one model, so the voice stays the same); Kokoro if all models fail."""
    if os.environ.get("GEMINI_KEY") and os.environ.get("VOICE", "gemini") == "gemini":
        for model in GEM_MODELS:
            try:
                out = [gemini_line(model, l["text"]) for l in cfg["lines"]]
                print("voice: Gemini", model, GEM_VOICE)
                return out
            except Exception as e:
                print("voice: Gemini", model, "unavailable:", str(e)[:120])
    print("voice: Kokoro (backup)")
    k = Kokoro("models/kokoro/kokoro-v1.0.int8.onnx", "models/kokoro/voices-v1.0.bin")
    res = []
    for l in cfg["lines"]:
        v, sp, lang = CAST[l["who"]]
        res.append(k.create(l["text"], voice=v, speed=l.get("speed", sp), lang=lang))
    return res


parts, timing = [], []
for l, (a, sr) in zip(cfg["lines"], synth_all()):
    a = trim(resample(np.asarray(a, dtype=np.float32), sr))
    sf.write(f"public/{name}/lines/{l['id']}.wav", a, SR)
    # mouth track: RMS per 1/30 s, normalised
    hop = SR // 30
    rms = [float(np.sqrt(np.mean(a[i:i + hop] ** 2))) for i in range(0, len(a), hop)]
    m = max(rms) or 1
    mouth = [round(min(1.0, r / (0.55 * m)), 2) for r in rms]
    timing.append({"id": l["id"], "who": l["who"], "text": l["text"], "start": round(t, 3),
                   "end": round(t + len(a) / SR, 3), "mouth": mouth})
    parts.append((int(t * SR), a))
    t += len(a) / SR + l.get("gap", cfg.get("gap", 0.35))
total = t + cfg.get("tail", 2.5)
out = np.zeros(int(total * SR) + 1, dtype=np.float32)
for at, a in parts:
    out[at:at + len(a)] += a
sf.write(f"public/{name}/voice.wav", out, SR, subtype="PCM_16")
json.dump({"total": round(total, 3), "lines": timing}, open(os.path.join(ep, "timing.json"), "w"))
print(f"voice {total:.2f} s, {len(timing)} lines")
