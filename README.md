# 🛸 Drone Security Analyst Agent

A docked drone watches one property. The agent reads the drone's **telemetry** and **video frames**
(simulated as text), detects objects, **remembers them across the whole day**, raises **alerts with
recommendations**, and stores everything in a **searchable frame index**. A Streamlit dashboard shows it all,
and Gemini writes a one-sentence summary and answers follow-up questions.

## Run it locally
```bash
cd ~/flytbase-drone-agent
source .venv/bin/activate            # first time: python3 -m venv .venv && pip install -r requirements.txt
python main.py                       # terminal demo: live logs, alerts, queries, summary
pytest -v                            # 17 tests
streamlit run app.py                 # dashboard at http://localhost:8501
```
Gemini (optional): get a free key at https://aistudio.google.com/apikey, then
`export GEMINI_API_KEY=...` before running. Without a key, the app still works using rule-based answers.

## Deploy (Streamlit Community Cloud, free)
1. Push this folder to a new GitHub repo (the `.gitignore` already keeps out `.venv` and secrets).
2. Go to https://share.streamlit.io → **Create app** → pick the repo, branch `main`, file `app.py`.
3. **Advanced settings → Secrets**, paste: `GEMINI_API_KEY = "your-key"`
4. Deploy, then open the link in an **incognito window** to check that anyone can see it.

## How it works (the pipeline)
```
data/frames.json ──► perception.py ──► tracker.py ──► rules.py ──► index.py (SQLite)
 (frame text +        text → objects     memory across    alerts +       frames, detections,
  telemetry)                              frames           recommendations alerts — queryable
                                                                │
                                         app.py (dashboard) ◄───┴──► llm.py (Gemini summary + Q&A)
```
`security_agent.py` connects the steps: for every frame that arrives,
**perceive → remember → check rules → save to index**.

## File-by-file (what to say in the interview)

| File | What it does | Key idea to explain |
|---|---|---|
| `data/frames.json` | 36 frames of one simulated day. Each has time, description and telemetry (zone, GPS, altitude, battery, wind) | Scenarios are planted on purpose: midnight loiterer, fence climber, F150 entering twice, smoke, low battery, a suspicious SUV at night, plus normal daytime events that must **not** alert |
| `agent/perception.py` | Turns `"Blue Ford F150 truck entering the garage"` into `{type: vehicle, label: "blue Ford F150 truck", action: "entering"}` | Keyword matching stands in for a vision model. People are checked before vehicles so that "person getting out of the car" is a person (this was a real bug we found and fixed) |
| `agent/tracker.py` | Memory: for every object it keeps sightings, entries, first and last seen, zones, and "here since" | **Context across the video.** Entries count gives "F150 entered twice". "Here since" only stays the same if the object was in the *previous frame in the same zone*, and that gives dwell time for loitering |
| `agent/rules.py` | 8 rules: smoke/fire, intrusion, person at night, loitering, vehicle at night, repeat vehicle, low battery, high wind | Every alert has a **severity + recommendation**. Loitering is HIGH at night and MEDIUM by day. A 10-minute **cooldown** stops the same alert repeating on every frame |
| `agent/index.py` | SQLite tables `frames`, `detections`, `alerts`, plus queries `search_object("truck")`, `frames_between("22:00","23:59")`, `search_zone(...)` | 'HH:MM' strings sort correctly as text, so time ranges are a simple `BETWEEN` |
| `agent/security_agent.py` | The agent: runs each frame through the 4 steps | Frames are processed one at a time, in arrival order, just like a live feed |
| `agent/llm.py` | Builds a text "context" from the logs, alerts and memory and sends it to Gemini for the summary and Q&A | The LLM is told to answer **only from the data**, so it does not make things up. If there is no key or an error, it falls back to rule-based answers |
| `app.py` | Streamlit dashboard: replay slider, "send a live frame" form, alerts, event log, index search, memory, chat, telemetry chart | The slider simulates the live feed. The form lets you test new inputs live (emergency scenarios) |
| `tests/test_agent.py` | 17 pytest tests | Covers what should happen (truck logged, midnight alert) **and** what should not (no alert for a daytime visitor, no loitering if the person left) |

## Design decisions (why)
- **Rules for alerts, LLM for language.** Alerts must be predictable and testable, so they are plain Python rules.
  The LLM is used where it is strongest: summarising and answering free-form questions.
- **SQLite** needs no server and is enough for one property. At scale: PostgreSQL/TimescaleDB for time-series,
  plus a vector database (image embeddings) for "find frames that look like this".
- **Offline fallback**, so the deployed demo never breaks because of an API key or a rate limit.

## How it would scale (for the report)
- Many drones → put a message queue (Kafka / MQTT) between the drones and the agent, and run several agent workers.
- Real video → sample ~1 frame/sec and run a detector (YOLO) or a vision-language model (e.g. Gemini with images)
  to produce the same object dicts; everything after `perception.py` stays the same.
- Memory per property in Redis; long-term history in the database; the LLM gets only the *relevant* rows (retrieved
  from the index), not the whole day.
- Person/vehicle identity → re-identification embeddings and number-plate reading instead of colour + clothing text.
