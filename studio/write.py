# Gemini writes the next episode: picks a topic tied to something trending, then writes eps/<ep>.json.
#   python3 write.py            -> prints the new episode id (also appends it to done.json)
import html, json, os, re, sys, urllib.parse, urllib.request
import gemini

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
DONE = json.load(open("done.json"))
SFX = ["whoosh", "wind", "boom", "thud", "bell", "page", "paper", "click", "metalClick", "ticks", "horn", "steps",
       "doorOpen", "doorClose", "stamp", "creak", "place", "rustle", "typing", "cloth"]

UA = {"User-Agent": "shorts-studio/1.0 (history shorts bot)"}
FEEDS = [f"https://trends.google.com/trending/rss?geo={g}" for g in ("US", "GB", "NG")] + [
    f"https://news.google.com/rss?hl=en-{g}&gl={g}&ceid={g}:en" for g in ("US", "GB", "NG")]


def trending():
    """Titles of what is trending today in the US, UK and Nigeria (Google Trends + Google News RSS, no key)."""
    out = []
    for url in FEEDS:
        try:
            x = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf8", "ignore")
            out += [html.unescape(t) for t in re.findall(r"<title>(.*?)</title>", x)[1:21]]
        except Exception as e:
            pass
    return out


def wiki(title):
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                "titles": title, "format": "json"})
    d = json.load(urllib.request.urlopen(urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{q}", headers=UA), timeout=30))
    page = next(iter(d["query"]["pages"].values()))
    text = page.get("extract", "")
    return page.get("title", title), text[:14000]


TOPIC = """You find topics for a YouTube Shorts channel of painted cartoon mini-documentaries for Gen Z (16-30) in the
US, UK and Nigeria. Here is what is trending today (search trends and news headlines):
{trends}

Pick ONE trending item and connect it to a REAL, well-documented person from history (dead, and with an English
Wikipedia article) whom most viewers have never heard of. The best stories have a villain, an irony, a betrayal, a
cover-up or a moral grey area (our best video so far: the man who invented leaded petrol and CFCs). If nothing trending
connects well, pick a surprising forgotten person anyway and leave "trend" empty.
Do not use any of these people or repeat these stories (already made): {done}.
Avoid: living people, graphic violence, sexual content, conspiracy theories, politics that takes sides.
Give 3 different candidates, best first. Reply with JSON only:
{{"candidates": [{{"person": "full name", "wikipedia": "exact English Wikipedia article title", "trend": "the trending item and why it connects (one sentence)", "angle": "the hook in one sentence"}}]}}"""

WRITE = """Write the episode spec for this topic as ONE JSON object (no markdown, no comments).

TOPIC:
{notes}

THE ONLY FACTS YOU MAY USE (Wikipedia article; use nothing that is not in it):
{facts}

STRATEGY (new, important):
- Length 120-160 spoken words in 9-12 lines (about 45-55 seconds). Short punchy sentences.
- Line 1 is the hook: open on the trending story or a shocking conflict, NOT on a name. Create a question in the
  viewer's head. Reveal the person's name later (line 3-5), or at the twist.
- Build: setting (year, place) -> 2-3 escalating beats -> the twist/turning point (its own short line, "speed": 1.0)
  -> consequence -> how they were forgotten -> the link back to today's trending story.
- LOOP ENDING: the last line must flow straight back into line 1 so the Short loops without the viewer noticing
  (e.g. last line "...and that is why, today," + line 1 "As AI scams trick millions...", or end on a half-sentence
  that line 1 completes). Put the debate question (hero or villain? would you have done it?) in the line BEFORE the
  last. Never "comment below" or "like and subscribe".
- Only facts from the notes. Hedge anything uncertain ("reportedly"). No invented quotes. Numbers as spoken words.
- Never describe what the viewer can already see.

FORMAT (copy the structure of the examples exactly):
- "comp": PascalCase unique name from the surname. "title": "<Name>: <short hook>". "sources": the Wikipedia URL from the topic.
- "char": the main character fully described (sex, age, ethnicity, hair, face, period clothes); used as $C in prompts.
- "neg": include the opposite sex of the main character (e.g. "woman, female") plus "text, letters, words, caption, logo, gore, blood, nudity, photo, 3d".
- "paintings": 7-9 items, ids like "a_hook", "b_city" (letter + underscore + word). Each "p" is a vivid visual
  description of ONE scene, period-correct, with lighting. Use $C for the main character. Shots without people
  (objects, maps, buildings, landscapes) get "nopeople": true and must say "no people". Never ask for writing,
  signs, labels, newspapers with headlines or screens with text. No gore, corpses, wounds or weapons pointed at people.
- "lines": each {{"t": spoken text, "img": painting id or list of 2 ids, "g": "dusk"|"lamp"|"night",
  optional "mood": "tension"|"calm"|"resolve" (on the first line and when the mood changes), optional "sfx": list of
  names or [name, seconds_after_line_start] from {sfx}, optional "flash": true (line 2 only), optional "kick": 4-8 with
  "kickAt": seconds (impact moments, max 3 per episode), optional "speed" (default 1.08; 1.0 for the turning point),
  optional "gap" (pause after, 0.3-0.8)}}. Every painting must be used at least once.
- "yt_title": under 70 characters: curiosity hook + 😳 + the person's name + "#Shorts".
- "yt_desc": first line keyword-rich summary, 2-3 sentences of story, a debate question, "Sources:" with the URLs,
  then 5-8 hashtags.
- "yt_tags": about 20 search tags (person, topic, the trending subject, history, documentary, shorts...).

EXAMPLE SPECS (older, longer format; copy the JSON structure, not the length or hook style):
{examples}"""


FACTCHECK = """You are a strict fact checker for a history video. Below is the ONLY trusted source, then the script lines.
For every line, decide if each factual claim (names, years, numbers, places, events, cause and effect) is directly
supported by the source. Opinions, questions and the link to today's news are allowed.
If a line has an unsupported or wrong claim, rewrite it so it is fully supported (keep it short and punchy), or set
"fixed" to "" if it cannot be saved.
Also give "say": the same line rewritten ONLY where a text-to-speech voice could mispronounce something: spell numbers
and years as words, expand abbreviations, and respell unusual names simply (e.g. "Jevons" -> "Jev-ons",
"Semmelweis" -> "Zemmel-vice"). If nothing needs changing, "say" equals the line.
SOURCE:
{facts}

LINES:
{lines}

Reply with JSON only: {{"lines": [{{"i": 0, "supported": true, "fixed": "line text (same as input if supported)", "say": "..."}}]}}"""


def norm(name):
    import unicodedata
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(sir|lady|lord|dr|jr|sr|the|of|von|van|de)\b|[^a-z ]", " ", n).split()
    return n[-1] if n else ""


def is_done(person, title=""):
    seen = {norm(d) for d in DONE}
    return norm(person) in seen or (title and norm(title) in seen)


def factcheck(s, facts):
    r = gemini.ask([{"text": FACTCHECK.format(facts=facts, lines=json.dumps([l["t"] for l in s["lines"]], indent=1))}],
                   json_out=True, temperature=0.1)
    keep = []
    for i, l in enumerate(s["lines"]):
        v = next((x for x in r["lines"] if x.get("i") == i), None)
        if v is None:
            keep.append(l)
            continue
        if not v.get("supported", True):
            if not v.get("fixed"):
                print("fact check: dropped a line", file=sys.stderr)
                continue
            print("fact check: fixed a line", file=sys.stderr)
            l["t"] = v["fixed"]
        if v.get("say") and v["say"] != l["t"]:
            l["say"] = v["say"]
        keep.append(l)
    s["lines"] = keep
    return s


def slug(name):
    s = re.sub(r"[^a-z]", "", name.lower().split()[-1])
    return s or "ep"


def validate(s):
    ids = [p["id"] for p in s["paintings"]]
    assert len(ids) == len(set(ids)) and 6 <= len(ids) <= 14, "paintings"
    used = set()
    for l in s["lines"]:
        imgs = l["img"] if isinstance(l["img"], list) else [l["img"]]
        for i in imgs:
            assert i in ids, f"unknown img {i}"
            used.add(i)
        l["sfx"] = [x for x in l.get("sfx", []) if (x if isinstance(x, str) else x[0]) in SFX]
        if l.get("g") not in ("dusk", "lamp", "night"):
            l["g"] = "dusk"
        if l.get("mood") and l["mood"] not in ("tension", "calm", "resolve"):
            l.pop("mood")
    s["paintings"] = [p for p in s["paintings"] if p["id"] in used]
    words = sum(len(l["t"].split()) for l in s["lines"])
    assert 90 <= words <= 220, f"{words} words"
    for k in ("comp", "char", "yt_title", "yt_desc", "yt_tags"):
        assert s.get(k), k
    s["comp"] = re.sub(r"[^A-Za-z]", "", s["comp"]) or "Ep"
    s["comp"] = s["comp"][0].upper() + s["comp"][1:]
    if "#shorts" not in s["yt_title"].lower():
        s["yt_title"] = s["yt_title"][:88] + " #Shorts"
    return s


def main():
    trends = trending()
    cands = gemini.ask([{"text": TOPIC.format(trends="\n".join("- " + t for t in trends[:120]) or "(none)", done=", ".join(DONE))}],
                       json_out=True)["candidates"]
    topic, facts = None, ""
    for c in cands:
        if is_done(c["person"], c.get("wikipedia", "")):
            continue
        try:
            title, facts = wiki(c["wikipedia"])
        except Exception:
            continue
        if is_done(title):
            continue
        if len(facts) > 3000:
            topic = dict(c, source=f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}")
            break
    if not topic:
        sys.exit("no topic with a usable Wikipedia article")
    examples = "\n\n".join(open(f"eps/{e}.json").read() for e in ("kelsey", "petrov"))
    for attempt in range(3):
        try:
            s = gemini.ask([{"text": WRITE.format(notes=json.dumps(topic, indent=1), facts=facts, sfx=SFX, examples=examples)}],
                           json_out=True, temperature=0.8)
            s = validate(s)
            s = validate(factcheck(s, facts))
            break
        except Exception as e:
            print("rewrite needed:", type(e).__name__, file=sys.stderr)
            s = None
    if not s:
        sys.exit("could not write a valid spec")
    import secrets
    ep = "e" + secrets.token_hex(4)
    s["comp"] = "Ep" + secrets.token_hex(4).upper()
    s["trend"] = topic.get("trend", "")
    json.dump(s, open(f"eps/{ep}.json", "w"), indent=1, ensure_ascii=False)
    DONE.append(topic["person"])
    json.dump(DONE, open("done.json", "w"), indent=1)
    print(ep)


if __name__ == "__main__":
    main()
