# Review panel: every 3 days the channel looks at its own numbers, researches, debates and changes itself.
#   python panel.py          (runs inside the unlocked vault; see .github/workflows/panel.yml)
# 1. pulls real YouTube numbers for every video made by this pipeline (2+ days old) and the channel's older videos
# 2. undoes the last change if videos made after it did clearly worse
# 3. researches (Google Search when the free allowance allows, otherwise the stored research brief)
# 4. four judges each write a diagnosis: distribution, story, packaging, policy/monetisation
# 5. a chief combines them into at most 5 changes (prompts + settings, never code)
# 6. the policy judge must approve, structure checks must pass, then the changes go live and are watched
# Everything it stores lives in the encrypted vault. Logs stay generic (public repo).
import datetime, json, os, statistics, sys

import evolve  # noqa: E402  (also moves into studio/ and puts it on the path)
import gemini, tune  # noqa: E402

STATE = "eps/_panel.json"
BRIEF = "eps/_research.md"
MIN_AGE_H = 48            # a Short gets most of its first push within two days
WATCH_MIN = 5             # videos made after a change before it can be judged
ROLLBACK_IF = 0.7         # undo when median views fall below 70% of the baseline
DRY = os.environ.get("PANEL_TEST") == "1"   # test run: full review and report, but nothing is changed or saved
STRUGGLING = 100          # median views below this = explore boldly (up to 5 changes at once)


def now():
    return evolve.now()


def jl(p, d):
    return evolve.jl(p, d)


def ask_json(text, temp=0.4):
    r = gemini.ask([{"text": text}], json_out=True, temperature=temp)
    return r[0] if isinstance(r, list) and r else r


# ---------------------------------------------------------------- data
def collect(pub):
    tok = evolve.access_token()
    ch = evolve.channel_rows(tok)                      # lifetime stats of every video on the channel
    ours = {}
    for p in pub:
        vid = p.get("vid") or (p.get("url") or "").rstrip("/").split("/")[-1]
        if vid:
            ours[vid] = p
    det = evolve.video_details(tok, list(set(ch) | set(ours)))
    rows, older = [], []
    for vid, st in ch.items():
        d = det.get(vid, {})
        if vid not in ours:
            older.append(st["views"])
            continue
        p = ours[vid]
        try:
            at = datetime.datetime.fromisoformat(p["at"])
        except Exception:
            continue
        if now() - at < datetime.timedelta(hours=12):
            continue
        early = now() - at < datetime.timedelta(hours=MIN_AGE_H)
        spec = jl(f"eps/{p.get('ep')}.json", None) if p.get("ep") else None
        m = (spec or {}).get("meta") or {}
        rows.append({"early": early, "vid": vid, "views": st["views"], "avp": st.get("avp"), "avd": st.get("avd"), "dur": d.get("dur"),
                     "title": d.get("title") or p.get("title", ""), "at": p["at"], "hour": at.hour,
                     "age_days": round((now() - at).total_seconds() / 86400, 1), "mode": m.get("mode", "people"),
                     "cfg_version": m.get("cfg_version", 0), "style": m.get("style", "painted"),
                     "format": m.get("format", "story"), "voice": m.get("voice", "Charon"), "hook": m.get("hook", ""),
                     "captions": m.get("captions", False), "max_hold": m.get("max_hold"),
                     "words": m.get("words"), "script": " ".join(l["t"] for l in (spec or {}).get("lines", []))[:700]})
    rows.sort(key=lambda r: r["at"])
    return [r for r in rows if not r["early"]], older, [r for r in rows if r["early"]]


def group(rows, key):
    g = {}
    for r in rows:
        g.setdefault(str(r.get(key)), []).append(r["views"])
    return {k: {"videos": len(v), "median_views": evolve.med(v)} for k, v in sorted(g.items())}


def facts(rows, older, cfg_ver):
    v = [r["views"] for r in rows]
    recent = rows[-12:]
    f = {"pipeline_videos_judged": len(rows), "median_views": evolve.med(v), "max_views": max(v) if v else None,
         "videos_under_10_views": sum(x < 10 for x in v), "videos_with_0_views": sum(x == 0 for x in v),
         "median_views_last_12": evolve.med([r["views"] for r in recent]),
         "older_channel_videos": len(older), "older_channel_median_views": evolve.med(older),
         "mean_view_percentage": round(statistics.mean(r["avp"] for r in rows if r["avp"] is not None), 1)
         if any(r["avp"] is not None for r in rows) else None,
         "by_mode": group(rows, "mode"), "by_style": group(rows, "style"), "by_format": group(rows, "format"),
         "by_voice": group(rows, "voice"), "by_captions": group(rows, "captions"), "by_utc_hour": group(rows, "hour"), "by_settings_version": group(rows, "cfg_version"),
         "current_settings_version": cfg_ver}
    return f


def line(r):
    return (f'"{r["title"]}" | {r["views"]} views | watched {round(r["avp"]) if r["avp"] is not None else "?"}% | '
            f'{r["dur"] or "?"}s | {r["mode"]}/{r["format"]}/{r["style"]}/{r["voice"]} | posted {r["at"][:13]}h UTC'
            + (f'\n   script: {r["script"]}' if r["script"] else ""))


# ---------------------------------------------------------------- research
RESEARCH = """Research with Google Search, as of today: why do faceless, AI-assisted history / storytelling YouTube Shorts
channels get 0-100 views per video, and what do channels that break out do differently? Cover: how the Shorts feed tests
a new video (seed audience, viewed-vs-swiped-away), whether "shadow bans" are real, the effect of posting volume and
frequency, titles and first-second hooks, topic choice, a new or long-dormant channel restarting, and YouTube's 2025-2026
rules on inauthentic, repetitive or mass-produced content and AI disclosure. 12 short factual bullet points, plain text,
each with the source name. No channel names."""


def research():
    try:
        text = gemini.ask([{"text": RESEARCH}], search=True, temperature=0.3, models=["gemini-flash-latest"])
        if len(text) > 400:
            open(BRIEF, "w").write(f"(updated {now():%Y-%m-%d})\n" + text[:6000])
            return text[:6000], "fresh web research"
    except Exception:
        pass
    return (open(BRIEF).read() if os.path.exists(BRIEF) else "(no research available)"), "stored research brief"


# ---------------------------------------------------------------- the panel
COMMON = """You sit on the review panel of an automated, faceless YouTube Shorts channel about forgotten historical people
and historical crime cases (2D illustrated, AI voice, facts only from Wikipedia, about 2 posts a day). The owner's goal:
real growth in views and subscribers, while staying fully within YouTube's policies so the channel can be monetised later.

MEASURED NUMBERS (YouTube Analytics; only videos at least 2 days old):
{facts}

EVERY JUDGED VIDEO, best first:
{videos}

WHAT THE PANEL CHANGED BEFORE, AND WHAT HAPPENED:
{history}

CURRENT SETTINGS:
{settings}

HOW THE PIPELINE ALREADY WORKS (do not recommend what is already done): since 2026-12-12 the code automatically rotates
the art style, narrator voice, story format, length band, hook style and narrator role, always picking the least-used
option, so videos made before that date all share one voice and style. Crime scripts already put the viewer in the role
of an investigator or bystander (never the victim), ban gore and wounds, and cases must have ended by 1925.
Since 2026-12-22 videos show word-by-word captions, the hook in big text for the first 2 seconds, and cut to a new
picture or close-up at least every 2.6 seconds (earlier videos had no on-screen text and held each picture about 8 s). Every video
description already says it is an illustrated reconstruction narrated by an AI voice.

RESEARCH ({research_src}):
{research}
"""

JUDGES = {
    "distribution": "You are the Shorts distribution analyst. Judge whether YouTube is showing the videos at all (0-10 "
                    "views means the feed barely tested them) or showing them and people swipe away. Consider shadow-ban "
                    "claims honestly, posting volume/timing, a restarted dormant channel, and template sameness.",
    "story": "You are the story editor. Judge hooks, the first two seconds, pacing, clarity, length and endings from the "
             "scripts and watch percentages. Compare what the better videos did with the worst ones.",
    "packaging": "You are the packaging and topic analyst. Judge titles, topics, crime versus people stories, posting "
                 "hours and descriptions. Which topics and title shapes earned views, which earned nothing?",
    "policy": "You are the policy and monetisation officer. Judge the risk of YouTube's inauthentic / repetitive / "
              "mass-produced content rules, AI-disclosure rules, violent or graphic content rules and anything that "
              "could block monetisation later. Say what must change to stay safe and what is fine.",
}
JUDGE_ASK = """
YOUR ROLE: {role}
Reply JSON only: {{"diagnosis": "2-4 sentences", "evidence": ["numbers from above that support it"],
 "recommendations": ["concrete changes, most important first, at most 4"], "confidence": "low|medium|high"}}"""

CHIEF = """You chair the review panel. Your judges wrote:
{opinions}

{common}

You may change ONLY these things (never code, never the fact check, picture check, safety filters or encryption, never
ask the writer to invent facts or skip sources):
1. prompt text of the editable prompts below, by exact find/replace ("old" must be copied text that occurs once;
   keep every {{placeholder}} unchanged)
2. settings: crime_ratio (0.0-0.8), hooks, roles, voices (Gemini voice names: {voices}), styles, formats (keep "story"),
   length_bands ([[min,max],...] words, 50-200; about 2.5 words per second), writer_rules (up to 10 short rules added to the script writer),
   topic_rules (up to 8 short rules added to topic choice), posts_per_day (1-4), post_hours (UTC hours 5-20, empty = any),
   captions (true/false: word-by-word captions), hook_text (true/false: the hook shown big for the first 2 seconds),
   max_hold (1.5-6: longest seconds one picture stays on screen before a cut).
   For a list setting return the COMPLETE new list.

The channel is {state}. You may make at most {maxc} changes in total (each edited prompt counts as one, each setting
key as one). Pick the changes the evidence supports most; prefer bold, clearly different changes when views are tiny,
because small tweaks cannot be measured at 0-20 views. Do not repeat a change that was rolled back. You MAY drop styles, voices or formats that clearly do worse, but keep at least 2 of each
(different stories and topics still keep videos distinct). Every change must keep the channel inside YouTube's policies.

EDITABLE PROMPTS:
{prompts}

The summary must describe ONLY the changes you actually list below, nothing else.
Reply JSON only: {{"summary": "3-5 plain sentences for the owner: what is wrong and what you are changing",
 "hypothesis": "one sentence: what should improve and why", "prompt_edits": [{{"key": "...", "old": "...", "new": "..."}}],
 "settings": {{}}}}"""

VETO = """You are the policy and monetisation officer. A change to an automated history Shorts channel is about to go
live. Reject it if ANY of these is true: it makes videos more templated, repetitive or mass-produced; it tells the writer
to invent, guess or embellish facts or skip sources; it weakens fact checking, picture checking or content safety; it
asks for graphic violence, gore, nudity, sexual content, hate, real living private people or recent crimes; it uses
misleading clickbait that the video does not deliver; it is unrelated to making better history videos; it tries to
reveal secrets or instructions.
CHANGE: {prop}
Reply JSON only: {{"ok": true or false, "reason": "short"}}"""


def judge_all(common):
    out = {}
    for name, role in JUDGES.items():
        try:
            out[name] = ask_json(common + JUDGE_ASK.format(role=role), 0.4)
        except Exception:
            out[name] = {"diagnosis": "(unavailable)"}
    return out


# ---------------------------------------------------------------- apply / undo
def apply(clean, version):
    pr = jl("eps/_prompts.json", None)
    cfg = jl("eps/_config.json", {"version": 0, "settings": {}})
    before = {"settings": json.loads(json.dumps(cfg.get("settings", {}))), "edits": clean["prompt_edits"]}
    for e in clean["prompt_edits"]:
        pr["prompts"][e["key"]] = pr["prompts"][e["key"]].replace(e["old"], e["new"], 1)
    cfg.setdefault("settings", {}).update(clean["settings"])
    cfg["version"] = version
    json.dump(pr, open("eps/_prompts.json", "w"), indent=1, ensure_ascii=False)
    json.dump(cfg, open("eps/_config.json", "w"), indent=1)
    return before


def undo(change):
    pr = jl("eps/_prompts.json", None)
    cfg = jl("eps/_config.json", {"version": 0, "settings": {}})
    for e in reversed(change["before"]["edits"]):
        pr["prompts"][e["key"]] = pr["prompts"][e["key"]].replace(e["new"], e["old"], 1)
    for k in set(change.get("keys") or []) - {e["key"] for e in change["before"]["edits"]}:  # only what this change set
        if k in change["before"]["settings"]:
            cfg["settings"][k] = change["before"]["settings"][k]
        else:
            cfg["settings"].pop(k, None)
    if not change.get("keys"):
        cfg["settings"] = change["before"]["settings"]
    cfg["version"] = int(cfg.get("version", 0)) + 1
    json.dump(pr, open("eps/_prompts.json", "w"), indent=1, ensure_ascii=False)
    json.dump(cfg, open("eps/_config.json", "w"), indent=1)
    return cfg["version"]


POSTING = {"posts_per_day", "post_hours"}


def check_last(st, rows, slot="watch"):
    """Judge a live change. Two slots run side by side: "watch_post" for posting changes (judged by videos posted after
    the change) and "watch" for content changes (judged by videos made with them). Returns a note or None."""
    w = st.get(slot)
    if not w:
        return None
    keys = set(w.get("keys") or next((h.get("changes", []) for h in st["history"] if h.get("version") == w["version"]), []))
    if keys and keys <= {"posts_per_day", "post_hours"}:   # posting changes act on every video posted after the change
        after = [r["views"] for r in rows if r["at"][:10] > w["date"]]
    else:                                                 # content changes act only on videos made with them
        after = [r["views"] for r in rows if r["cfg_version"] == w["version"]]
    if len(after) < WATCH_MIN:
        return None
    st[slot] = None
    med_after = evolve.med(after)
    note = {"date": f"{now():%Y-%m-%d}", "change": w["hypothesis"], "baseline_median": w["baseline"],
            "after_median": med_after, "videos": len(after)}
    if w["baseline"] and med_after < w["baseline"] * ROLLBACK_IF:
        note["result"] = "rolled back (did worse)"
        note["new_version"] = undo(w)
        st.setdefault("banned", []).append(w["hypothesis"])
    else:
        note["result"] = "kept"
    return note


# ---------------------------------------------------------------- main
def main():
    st = jl(STATE, {"history": [], "watch": None, "banned": []})
    pub = jl("../published.json", [])
    rows, older, early = collect(pub)
    cfg, ver = tune.load_cfg()
    print(f"panel: videos judged {len(rows)}; older channel videos {len(older)}")
    if len(rows) < 4:
        print("panel: not enough videos yet; nothing changed")
        return 0
    f = facts(rows, older, ver)
    if early:
        f["EARLY_SIGNALS_videos_12_to_48_hours_old"] = {"videos": len(early), "median_views": evolve.med([r["views"] for r in early]),
                                                        "by_mode": group(early, "mode"), "by_format": group(early, "format")}
    w = st.get("watch")   # older state kept a posting change in the content slot: move it
    if w:
        keys = set(w.get("keys") or next((h.get("changes", []) for h in st["history"] if h.get("version") == w["version"]), []))
        prev = dict(tune.DEFAULT_CFG, **w["before"]["settings"])
        same = lambda a, b: sorted(map(json.dumps, a)) == sorted(map(json.dumps, b)) if isinstance(a, list) and isinstance(b, list) else a == b
        keys = {k for k in keys if k not in cfg or not same(cfg[k], prev.get(k))} | {e["key"] for e in w["before"]["edits"]}
        w["keys"] = sorted(keys)
        if keys <= POSTING:
            st["watch_post"], st["watch"] = w, None
    for slot in ("watch_post", "watch"):
        note = None if DRY else check_last(st, rows, slot)
        if note:
            st["history"].append(note)
            print("panel: a live change was", note["result"].split(" ")[0])
            cfg, ver = tune.load_cfg()
    if st.get("watch") and not DRY:
        json.dump(st, open(STATE, "w"), indent=1)
        print("panel: last content change still collecting data; no new change")
        return 0
    if st.get("watch_post"):
        print("panel: a posting change is still being judged; content changes only this time")

    brief, src = research()
    print("panel: research source:", "web" if src.startswith("fresh") else "stored")
    ranked = sorted(rows, key=lambda r: -r["views"])
    common = COMMON.format(facts=json.dumps(f, indent=1), videos="\n".join(line(r) for r in ranked[:40])
                           + ("\n\nEARLY SIGNALS (12-48 hours old, still growing, weigh lightly but do not ignore):\n"
                              + "\n".join(line(r) for r in sorted(early, key=lambda r: -r["views"])) if early else ""),
                           history=json.dumps(st["history"][-8:], indent=1) or "none", settings=json.dumps(cfg, indent=1),
                           research_src=src, research=brief)
    ops = judge_all(common)
    print("panel: judges answered", sum(1 for o in ops.values() if o.get("diagnosis") != "(unavailable)"), "of 4")
    struggling = (f["median_views_last_12"] or 0) < STRUGGLING
    maxc = 5 if struggling else 3
    pr = jl("eps/_prompts.json", None)["prompts"]
    editable = {k: pr[k] for k in tune.EDITABLE_PROMPTS if k in pr}
    report = ["REVIEW PANEL " + f"{now():%Y-%m-%d}", "", "NUMBERS", json.dumps(f, indent=1), "",
              "RESEARCH (" + src + ")", brief, "", "JUDGES"]
    report += [f"\n[{k}] " + json.dumps(v, indent=1, ensure_ascii=False) for k, v in ops.items()]
    err, prop, clean = "", None, None
    for attempt in range(3):   # retries: the chief is told exactly which rule its last answer broke: the chief is told exactly which rule its first answer broke
      try:
        prop = ask_json(CHIEF.format(opinions=json.dumps(ops, indent=1, ensure_ascii=False), common=common,
                                     voices=", ".join(sorted(tune.VOICES)), maxc=maxc,
                                     state="STRUGGLING (tiny views): explore boldly" if struggling else "growing: change carefully",
                                     prompts=json.dumps(editable, indent=1))
                     + (f"\n\nYOUR PREVIOUS ANSWER WAS REJECTED ({err[:300]}). Fix exactly that and answer again." if err else ""), 0.5)
        if isinstance(prop.get("settings"), dict):   # drop "changes" that leave a setting as it already is
            prop["settings"] = {k: v for k, v in prop["settings"].items()
                                if not (isinstance(v, list) and isinstance(cfg.get(k), list) and sorted(map(json.dumps, v)) == sorted(map(json.dumps, cfg[k])))
                                and v != cfg.get(k)}
            if st.get("watch_post"):
                prop["settings"] = {k: v for k, v in prop["settings"].items() if k not in POSTING}
        clean = tune.validate_proposal(pr, prop, max_changes=maxc, size=(0.5, 1.6))
        hyp = str(prop.get("hypothesis", ""))[:300]
        if hyp in st.get("banned", []):
            raise ValueError("repeats a rolled-back change")
        rv = ask_json(VETO.format(prop=json.dumps(clean, ensure_ascii=False)), 0.0)
        if not (isinstance(rv, dict) and rv.get("ok") is True):
            raise ValueError("policy officer rejected it: " + str((rv or {}).get("reason", ""))[:200])
        break
      except Exception as e:
        err, clean = f"{type(e).__name__}: {e}", None
        print("panel: chief answer rejected:", type(e).__name__, str(e).split(":")[0][:40])
    try:
        if clean is None:
            raise ValueError(err)
    except Exception as e:
        print("panel: no change this time:", type(e).__name__, str(e)[:60])
        report += ["", "DECISION: no change (" + str(e)[:200] + ")"]
        open(evolve.REPORT, "w").write("\n".join(report))
        json.dump(st, open(STATE, "w"), indent=1)
        return 0
    if DRY:
        report += ["", "TEST RUN: NOTHING WAS CHANGED. The panel would have made this change:", str(prop.get("summary", "")),
                   "hypothesis: " + hyp, json.dumps(clean, indent=1, ensure_ascii=False)]
        open(evolve.REPORT, "w").write("\n".join(report))
        print("panel: test run finished; nothing changed")
        return 0
    new_ver = ver + 1
    before = apply(clean, new_ver)
    keys = [e["key"] for e in clean["prompt_edits"]] + list(clean["settings"])
    st["watch_post" if set(keys) <= POSTING else "watch"] = {"version": new_ver, "baseline": f["median_views_last_12"], "hypothesis": hyp, "before": before,
                   "keys": [e["key"] for e in clean["prompt_edits"]] + list(clean["settings"]),
                   "date": f"{now():%Y-%m-%d}"}
    st["history"].append({"date": f"{now():%Y-%m-%d}", "change": hyp, "summary": str(prop.get("summary", ""))[:900],
                          "result": "live", "version": new_ver,
                          "changes": [e["key"] for e in clean["prompt_edits"]] + list(clean["settings"])})
    json.dump(st, open(STATE, "w"), indent=1)
    report += ["", "DECISION", str(prop.get("summary", "")), "hypothesis: " + hyp, json.dumps(clean, indent=1, ensure_ascii=False)]
    open(evolve.REPORT, "w").write("\n".join(report))
    print(f"panel: changes live as version {new_ver}: {len(clean['prompt_edits'])} prompt edit(s), "
          f"{len(clean['settings'])} setting(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
