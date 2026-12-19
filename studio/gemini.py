# Tiny Gemini API client (free tier). Key from env GEMINI_KEY.
import base64, json, os, time, urllib.request, urllib.error

MODELS = ["gemini-3.5-flash", "gemini-flash-latest", "gemini-3.5-flash-lite", "gemini-flash-lite-latest"]


def ask(parts, json_out=False, search=False, temperature=0.9, models=None):
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": temperature}}
    if json_out:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if search:
        body["tools"] = [{"google_search": {}}]
    last = None
    for model in (models or MODELS) * 3:  # busy spells: cycle through all models up to 3 times
        for attempt in range(2):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_KEY"]})
            try:
                d = json.load(urllib.request.urlopen(req, timeout=180))
                text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                return json.loads(text) if json_out else text
            except urllib.error.HTTPError as e:
                last = f"{model} {e.code}: {e.read().decode()[:300]}"
                if e.code in (429, 500, 503):
                    time.sleep(15)  # busy: short wait, retry, then the next model
                    continue
                break
            except (TimeoutError, ConnectionError, urllib.error.URLError) as e:  # slow or dropped: try again / next model
                last = f"{model} network: {type(e).__name__}"
                time.sleep(10)
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                last = f"{model} bad answer: {e}"
                time.sleep(5)
    raise RuntimeError("Gemini failed: " + str(last))


def image_part(path):
    mime = "image/png" if path.endswith(".png") else "image/jpeg"
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(open(path, "rb").read()).decode()}}
