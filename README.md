# 🛸 Drone Security Analyst Agent

**Live demo:** https://flytbase-drone-agent-chcqwiqefw9wfwmkg5fg2v.streamlit.app/

A drone sits in a dock and watches one property. This agent reads the drone's **telemetry** and **video
frames** as they arrive, recognises people, vehicles, animals and hazards, **remembers them across the whole
day**, raises **alerts with recommendations**, and stores everything in a **frame-by-frame index** that can
be searched by time, object or zone. Gemini writes a summary of the day and answers follow-up questions.

![Alerts tab](docs/screenshots/alerts.png)

## What it does

On a simulated day of 36 frames (00:00 to 23:30), the agent:

- makes **31 detections** of **16 unique objects** (people, vehicles, a deer, a dog, smoke)
- raises **12 alerts, 7 of them CRITICAL or HIGH**, each with a recommendation
- stays quiet for normal daytime activity: a jogger, a delivery van, parked cars, a dog

Example output:

| Type | Example |
|---|---|
| Log | `Blue Ford F150 truck entering at garage, 12:00.` |
| Alert | `[HIGH] Person in dark hoodie loitering at main gate for 2 min, 00:03` → *Play a warning on the speaker and send a guard to check.* |
| Alert from memory | `[LOW] Blue Ford F150 truck entered 2 times today, 18:30` → *If this is a known vehicle, add it to the whitelist.* |
| Index query | "show all truck events" → the F150's 4 events at 12:00, 12:05, 16:00 and 18:30 |
| AI summary | *"Today's security logs recorded multiple incidents including a person loitering and climbing the perimeter fence … smoke detected at the garage at 19:00, and a black SUV with a person in a black jacket loitering at the main gate from 22:40 to 22:50; recommendation: immediately inspect the garage for fire damage, review perimeter security, and verify the black SUV's occupants with the owner."* |

## The dashboard

The **sidebar** controls the feed:
- **Frames received so far:** a slider that replays the day frame by frame, like a live feed. Everything on
  the page shows the agent's state at that point in time.
- **Send a live frame:** type a new frame (time, zone, what the camera sees, battery, wind) and the agent
  processes it straight away, using everything it already remembers. Try *"Person in red jacket climbing the
  main gate"* at 23:55.
- **Q&A engine:** shows whether Gemini is connected or the offline fallback is in use.

At the top: key numbers, plus a **Summarise the video** button for the AI summary. Below that are six tabs:

| Tab | What it shows |
|---|---|
| 🚨 **Alerts** | Every alert, colour-coded by severity, with its recommendation, frame and rule. Filter by severity. |
| 📜 **Event log** | Every detection: time, frame, zone, type, label, action and the log sentence. |
| 🔎 **Frame index** | Search the SQLite index by object (*truck*, *person*, *SUV*, *smoke*), time range and zone. |
| 🧠 **Agent memory** | What the agent remembers about each object: sightings, entries, first/last seen and zones. This is how it knows the F150 came back. |
| 💬 **Ask the agent** | Free questions about the day, such as *"Was anything suspicious at night?"* or *"What should I do about the black SUV?"* |
| 📈 **Telemetry** | Battery and wind over the day, plus the raw telemetry. The battery drops to 18% at 21:30, raising a low-battery alert. It is back at 100% at 22:40 after recharging in the dock, just as the wind peaks at 48 km/h. |

| Event log | Frame index |
|---|---|
| ![Event log](docs/screenshots/event-log.png) | ![Frame index](docs/screenshots/frame-index.png) |

| Agent memory | Ask the agent |
|---|---|
| ![Agent memory](docs/screenshots/agent-memory.png) | ![Ask the agent](docs/screenshots/ask-the-agent.png) |

![Telemetry](docs/screenshots/telemetry.png)

## How it works

Every frame goes through four steps, in the order it arrives: **perceive → remember → decide → record**.

```
data/frames.json ──► perception.py ──► tracker.py ──► rules.py ──► index.py (SQLite)
 (frame text +        text → objects     memory across    alerts +       frames, detections,
  telemetry)                              the whole day    recommendations alerts — queryable
                                                                │
                                         app.py (dashboard) ◄───┴──► llm.py (Gemini summary + Q&A)
```

| File | What it does |
|---|---|
| `data/frames.json` | 36 frames of one simulated day. Each has a time, a description and telemetry (zone, GPS, altitude, battery, wind). Scenarios are planted on purpose: a midnight loiterer, a fence climber, the F150 entering twice, smoke, low battery, high wind and a black SUV at night, plus normal daytime events that must **not** alert. |
| `agent/perception.py` | Turns `"Blue Ford F150 truck entering the garage"` into `{type: vehicle, label: "blue Ford F150 truck", action: "entering"}`. Keyword matching stands in for a vision model. People are checked before vehicles, so "person getting out of the car" is a person. |
| `agent/tracker.py` | The agent's memory. For every object it keeps sightings, entries, zones, first and last seen, and a "here since" time. That gives "entered twice today" and the dwell time used for loitering. |
| `agent/rules.py` | 8 rules: smoke/fire, intrusion, person at night, loitering, vehicle at night, repeat vehicle, low battery and high wind. Each alert has a severity and a recommendation. A 10-minute cooldown stops the same alert repeating on every frame. |
| `agent/index.py` | SQLite tables `frames`, `detections` and `alerts`, with queries by object, time range and zone. |
| `agent/security_agent.py` | Connects the four steps for each frame. |
| `agent/llm.py` | Sends the logs, alerts and memory to Gemini as text, for the summary and Q&A. Gemini is told to answer **only from this data**. Without a key, or if a call fails, it falls back to rule-based answers. |
| `app.py` | The Streamlit dashboard. |
| `tests/test_agent.py` | 17 pytest tests. |

### Design decisions
- **Rules decide alerts; the LLM only writes language.** Alerts must be predictable and testable, so they are
  plain Python rules. Gemini is used for what it is good at: summarising and answering free questions.
- **Memory is what makes it an agent, not a frame classifier.** Loitering, repeat vehicles and "here since"
  all depend on what happened in earlier frames.
- **SQLite** needs no server and is enough for one property. Zero-padded `HH:MM` times sort correctly as
  text, so a time range is a simple `BETWEEN`.
- **Offline fallback**, so the deployed demo never breaks because of an API key or a rate limit.

## Testing

```bash
pytest -v      # 17 passed
```
The tests cover what should happen (truck logged correctly, alert raised at midnight, smoke is CRITICAL,
fence climber is an intrusion, the F150's second entry is remembered). They also cover what should **not**
happen: no alert for a daytime visitor, no loitering if the person left in between, and no repeated alert
on every frame.

## Run it locally

```bash
git clone https://github.com/d-lokesh4/flytbase-drone-agent.git
cd flytbase-drone-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python main.py           # terminal demo: live logs, alerts, queries, summary
pytest -v                # run the tests
streamlit run app.py     # dashboard at http://localhost:8501
```

### Gemini (optional)
Get a free key at https://aistudio.google.com/apikey and save it in `.streamlit/secrets.toml`, which git
ignores:
```toml
GEMINI_API_KEY = "your-key"
```
The default model is `gemini-3.5-flash-lite`. To use another, add `GEMINI_MODEL = "..."` to the same file.
Without a key, the app still works using rule-based answers.

### Deploy (Streamlit Community Cloud)
On https://share.streamlit.io choose **Create app**, then pick this repo, branch `main` and file `app.py`.
Paste `GEMINI_API_KEY = "your-key"` under **Advanced settings → Secrets**.

## How it would scale
- **Real video:** sample about 1 frame per second and run a detector (YOLO) or a vision-language model, such as
  Gemini with images, to produce the same object dicts. Everything after `perception.py` stays the same.
- **Many drones:** put a message queue (Kafka or MQTT) between the drones and the agent, with several agent
  workers, one stream per property.
- **Storage:** memory per property in Redis, long-term history in PostgreSQL/TimescaleDB, and a vector
  database of image embeddings for "find frames that look like this".
- **LLM context:** send Gemini only the relevant rows retrieved from the index, not the whole day.
- **Identity:** re-identification embeddings for people and number-plate reading for vehicles, instead of
  matching colour and clothing text.
