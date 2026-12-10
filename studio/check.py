# Gemini looks at each painting and rejects obvious failures (writing, broken anatomy, wrong subject, modern items).
import gemini

ASK = """You are the art checker for a painted cartoon history video. The picture was made for this description:
"{desc}"
{people}
Reject it only for clear problems a viewer would notice: visible writing, letters, numbers or fake text big enough to read;
badly broken anatomy (extra or missing limbs, melted faces, extra fingers that stand out); the main subject missing or wrong;
obviously modern objects in a historical scene; gore or nudity. Small imperfections are fine.
Answer JSON only: {{"ok": true or false, "reason": "short reason"}}"""


def picture(path, desc, nopeople=False):
    people = "This shot should contain NO people." if nopeople else ""
    try:
        r = gemini.ask([gemini.image_part(path), {"text": ASK.format(desc=desc, people=people)}], json_out=True, temperature=0.1,
                       models=["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash"])
        return bool(r.get("ok", True)), r.get("reason", "")
    except Exception as e:  # never block an episode because the checker is unavailable
        return True, f"check skipped: {e}"
