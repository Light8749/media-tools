# Paint one picture with Cloudflare Workers AI (FLUX.2 klein, free daily allowance). Env: CF_ACCOUNT, CF_TOKEN.
import base64, io, json, os, time, urllib.request, urllib.error, uuid
from PIL import Image

# klein-9b costs ~1,400 of the 10,000 free daily neurons per picture; klein-4b ~100-180, so 4b only
MODELS = ["@cf/black-forest-labs/flux-2-klein-4b"]
STYLE = ("2D hand-drawn animated film still, bold uneven black ink outlines, flat cel shading, painterly brush texture, "
         "warm golden hour light, peach and terracotta palette, plum and violet shadows, expressive long-faced cartoon "
         "characters, cinematic vertical composition, no text, no lettering, no captions")
BG_STYLE = ("2D hand-drawn animated film background painting, bold uneven black ink outlines, flat cel shading, warm golden "
            "hour light, painterly brush texture, peach and terracotta sky, plum and violet shadows, empty scene with no people, "
            "no text, no lettering")


def _multipart(fields, files=None):
    b = uuid.uuid4().hex
    out = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    for k, path in (files or {}).items():
        out += (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="ref.png"\r\nContent-Type: image/png\r\n\r\n'
                .encode() + open(path, "rb").read() + b"\r\n")
    return out + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


REF_PREFIX = ("The same person as in the reference image (same face, hair, age and clothes), placed in a completely "
              "new scene and pose; do not copy the reference background. New scene: ")


HF_OUT = False  # set when the free Hugging Face GPU time is used up
CF_OUT = set()  # accounts whose free daily allowance is used up; set when Cloudflare's free daily allowance is used up; skip it for the rest of the run
HF_SPACE = "https://black-forest-labs-flux-1-schnell.hf.space/gradio_api"


def paint_hf(prompt, out, seed, w, h):
    """Backup painter: FLUX.1 schnell on Hugging Face's free GPU Space (env HF_TOKEN). No face reference."""
    hdr = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}", "Content-Type": "application/json"}
    body = json.dumps({"data": [prompt[:1500], seed % 2**31, False, w, h, 4]}).encode()
    eid = json.load(urllib.request.urlopen(urllib.request.Request(f"{HF_SPACE}/call/infer", body, headers=hdr), timeout=60))["event_id"]
    stream = urllib.request.urlopen(urllib.request.Request(f"{HF_SPACE}/call/infer/{eid}", headers=hdr), timeout=300).read().decode()
    if "event: error" in stream:
        raise RuntimeError("HF space error: " + stream[-200:])
    url = json.loads(stream.split("data:")[-1].strip())[0]["url"]
    img = urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=60).read()
    Image.open(io.BytesIO(img)).convert("RGB").resize((w, h)).save(out)


def paint(prompt, out, seed=1, w=640, h=1120, ref=None):
    """Cloudflare FLUX.2 klein 4B first (keeps the face via ref); Hugging Face FLUX.1 schnell when Cloudflare is out."""
    global CF_OUT, HF_OUT
    last = None
    accounts = [(os.environ.get(f"CF_ACCOUNT{s}"), os.environ.get(f"CF_TOKEN{s}")) for s in ("", "2")]
    for n, (acct, tok) in enumerate(accounts, 1):
        if not acct or not tok or n in CF_OUT:
            continue
        try:
            return paint_cloudflare(prompt, out, seed, w, h, ref, acct, tok)
        except RuntimeError as e:
            last = str(e)
            if "allocation" in last or "neuron" in last.lower() or "4006" in last:
                CF_OUT.add(n)
                print(f"painter {n} allowance used up - switching", flush=True)
    if os.environ.get("HF_TOKEN") and not HF_OUT:
        for attempt in range(2):
            try:
                paint_hf(prompt, out, seed, w, h)
                return "hf-flux-schnell"
            except Exception as e:
                last = f"HF: {e}"
                if "space error" in last:
                    HF_OUT = True  # free GPU time used up for today
                    break
                time.sleep(20)
    raise RuntimeError("all painters failed: " + str(last))


def paint_cloudflare(prompt, out, seed=1, w=640, h=1120, ref=None, acct=None, tok=None):
    """ref: optional character card (plain background) that keeps the main character's face the same."""
    if ref:
        prompt = REF_PREFIX + prompt
    last = None
    for model in MODELS:
        for attempt in range(3):
            data, ctype = _multipart({"prompt": prompt[:2000], "width": w, "height": h, "seed": seed},
                                     {"input_image_0": ref} if ref else None)
            req = urllib.request.Request(
                f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}", data,
                headers={"Authorization": f"Bearer {tok}", "Content-Type": ctype})
            try:
                d = json.load(urllib.request.urlopen(req, timeout=120))
                Image.open(io.BytesIO(base64.b64decode(d["result"]["image"]))).convert("RGB").save(out)
                return model
            except urllib.error.HTTPError as e:
                last = f"{model} {e.code}: {e.read().decode()[:300]}"
                if "daily" in last.lower() or "neuron" in last.lower():
                    break  # free allowance used up for this model
                time.sleep(10 * (attempt + 1))
            except Exception as e:
                last = f"{model}: {e}"
                time.sleep(5)
    raise RuntimeError("painting failed: " + str(last))
