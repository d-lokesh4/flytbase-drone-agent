"""
STEP 5: THE LLM LAYER (summary + follow-up questions)

We give Gemini the agent's memory (logs, alerts, tracked objects) as text and ask it
to (a) summarise the day in one sentence and (b) answer questions about it.

If no GEMINI_API_KEY is set (or the call fails), we fall back to simple
rule-based answers, so the app always works.
"""
import os

# Change the model with the GEMINI_MODEL setting, without touching the code
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_PROMPT = """You are a drone security analyst for a single property.
You are given everything the drone agent logged today: detections, alerts and the
objects it remembers. Answer ONLY from this data. Mention times and zones.
If the data does not contain the answer, say so. Keep answers short and practical,
and add a recommendation when there is a security risk."""


def build_context(agent):
    """Turn the agent's memory into plain text for the LLM."""
    idx = agent.index
    lines = ["# DETECTION LOG"]
    lines += [d["log"] for d in idx.all_detections()]
    lines.append("\n# ALERTS")
    lines += [f"[{a['severity']}] {a['message']} -> {a['recommendation']}" for a in idx.all_alerts()]
    lines.append("\n# OBJECTS REMEMBERED (label: sightings, entries, first/last seen, zones)")
    for e in agent.tracker.entities.values():
        lines.append(f"{e['label']}: {e['sightings']} sightings, {e['entries']} entries, "
                     f"{e['first_seen']}-{e['last_seen']}, zones {', '.join(e['zones'])}")
    return "\n".join(lines)


def ask_llm(prompt):
    """Send one question to Gemini. Returns the text, or None if it is not available."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.2),
        )
        return (response.text or "").strip() or None
    except Exception as err:  # no internet, bad key, rate limit... -> use the fallback
        print("Gemini call failed, using fallback:", err)
        return None


# ---------------- one-sentence summary ----------------
def summarize(agent):
    prompt = build_context(agent) + "\n\nSummarise this day of drone footage in ONE sentence for the property owner."
    return ask_llm(prompt) or fallback_summary(agent)


def fallback_summary(agent):
    alerts = agent.index.all_alerts()
    serious = [a for a in alerts if a["severity"] in ("CRITICAL", "HIGH")]
    people = sum(1 for e in agent.tracker.entities.values() if e["type"] == "person")
    vehicles = sum(1 for e in agent.tracker.entities.values() if e["type"] == "vehicle")
    text = (f"The drone analysed {len(agent.index.all_frames())} frames and saw {people} different people "
            f"and {vehicles} different vehicles, raising {len(alerts)} alerts")
    if serious:
        text += f" ({len(serious)} serious, e.g. '{serious[0]['message']}')"
    return text + "."


# ---------------- follow-up questions ----------------
def answer(agent, question):
    prompt = build_context(agent) + f"\n\nQuestion from the property owner: {question}"
    return ask_llm(prompt) or fallback_answer(agent, question)


def fallback_answer(agent, question):
    """Very simple keyword answers, used when Gemini is not available."""
    q = question.lower()
    entities = agent.tracker.entities.values()

    if "alert" in q or "danger" in q or "suspicious" in q:
        alerts = agent.index.all_alerts()
        return "Alerts today:\n" + "\n".join(f"- [{a['severity']}] {a['message']}" for a in alerts)

    # Does the question name something the agent remembers? e.g. "F150", "SUV", "hoodie"
    generic = {"person", "car", "truck", "van", "the", "and"}
    matched = [e for e in entities
               if any(w.lower() in q for w in e["label"].split() if len(w) >= 3 and w.lower() not in generic)]
    if matched:
        return "\n".join(f"- {e['label']}: seen {e['sightings']} times, entered {e['entries']} times, "
                         f"first {e['first_seen']}, last {e['last_seen']}, zones: {', '.join(e['zones'])}"
                         for e in matched)

    for word in ["truck", "car", "van", "motorcycle", "vehicle", "person", "people", "dog", "deer", "smoke"]:
        if word in q:
            hits = agent.index.search_object("person" if word == "people" else word)
            if not hits:
                return f"No {word} was seen today."
            return f"{len(hits)} {word} events:\n" + "\n".join(f"- {h['log']}" for h in hits)

    # default: "what objects were in the video?"
    return "Objects seen today:\n" + "\n".join(
        f"- {e['label']} ({e['sightings']} sightings, {e['first_seen']}-{e['last_seen']})" for e in entities)
