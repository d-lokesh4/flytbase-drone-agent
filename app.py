"""
Dashboard:   streamlit run app.py

The sidebar slider plays the drone feed: "how many frames have arrived so far".
Every time it moves, the agent re-processes the frames that have arrived, so you
can watch logs and alerts appear as the day goes on.
"""
import json
import os
import pandas as pd
import streamlit as st

from agent.security_agent import SecurityAgent
from agent import llm

st.set_page_config(page_title="Drone Security Analyst", page_icon="🛸", layout="wide")

# On Streamlit Cloud the Gemini API key lives in "secrets"; copy it into the environment for llm.py
try:
    for key in ["GEMINI_API_KEY", "GEMINI_MODEL"]:
        if key in st.secrets:
            os.environ[key] = st.secrets[key]
except Exception:
    pass  # no secrets file locally: fine, the app runs in offline mode

SEVERITY_ICON = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}
ZONES = ["main_gate", "driveway", "garage", "front_door", "backyard", "perimeter_fence", "parking_lot"]


@st.cache_data
def load_frames():
    return json.load(open("data/frames.json"))


# ---------------- session memory ----------------
if "extra_frames" not in st.session_state:
    st.session_state.extra_frames = []     # frames typed in by the user ("live" frames)
if "chat" not in st.session_state:
    st.session_state.chat = []
if "summary" not in st.session_state:
    st.session_state.summary = None

frames = load_frames()

# ---------------- sidebar: feed controls ----------------
with st.sidebar:
    st.header("🛰 Drone feed")
    n = st.slider("Frames received so far", 1, len(frames), len(frames),
                  help="Drag to replay the day frame by frame")
    st.caption(f"Feed time: **{frames[n - 1]['time']}**")

    st.divider()
    st.subheader("➕ Send a live frame")
    with st.form("new_frame", clear_on_submit=True):
        t = st.text_input("Time (HH:MM)", "23:55")
        zone = st.selectbox("Zone", ZONES)
        desc = st.text_input("What the camera sees", "Person in red jacket climbing the main gate")
        battery = st.slider("Battery %", 0, 100, 80)
        wind = st.slider("Wind km/h", 0, 80, 10)
        if st.form_submit_button("Send frame"):
            st.session_state.extra_frames.append({
                "frame": len(frames) + len(st.session_state.extra_frames) + 1, "time": t, "description": desc,
                "telemetry": {"zone": zone, "lat": 0.0, "lon": 0.0, "altitude_m": 40,
                              "battery_pct": battery, "wind_kmh": wind}})
            st.session_state.summary = None
    if st.session_state.extra_frames and st.button("Clear live frames"):
        st.session_state.extra_frames = []

    st.divider()
    mode = "Gemini (LLM)" if os.environ.get("GEMINI_API_KEY") else "offline rules (no API key)"
    st.caption(f"Q&A engine: **{mode}**")

# ---------------- run the agent ----------------
arrived = frames[:n] + (st.session_state.extra_frames if n == len(frames) else [])
agent = SecurityAgent().process_all(arrived)
idx = agent.index
alerts = idx.all_alerts()
detections = idx.all_detections()

# ---------------- header ----------------
st.title("🛸 Drone Security Analyst Agent")
st.caption("Docked drone watching one property: telemetry + video frames → detections → memory → alerts → searchable index")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Frames processed", len(arrived))
c2.metric("Detections", len(detections))
c3.metric("Unique objects", len(agent.tracker.entities))
c4.metric("Alerts", len(alerts))
c5.metric("Critical / High", sum(a["severity"] in ("CRITICAL", "HIGH") for a in alerts))

col_a, col_b = st.columns([4, 1])
with col_b:
    if st.button("✨ Summarise the video", width="stretch"):
        with st.spinner("Summarising..."):
            st.session_state.summary = llm.summarize(agent)
with col_a:
    if st.session_state.summary:
        st.info(f"**AI summary:** {st.session_state.summary}")
    else:
        st.info("Click **Summarise the video** for a one-sentence AI summary.")

tab_alerts, tab_log, tab_index, tab_memory, tab_chat, tab_telemetry = st.tabs(
    ["🚨 Alerts", "📜 Event log", "🔎 Frame index", "🧠 Agent memory", "💬 Ask the agent", "📈 Telemetry"])

# ---------------- alerts ----------------
with tab_alerts:
    if not alerts:
        st.success("No alerts so far.")
    severities = st.multiselect("Show severities", list(SEVERITY_ICON), default=list(SEVERITY_ICON))
    for a in reversed(alerts):  # newest first
        if a["severity"] not in severities:
            continue
        box = {"CRITICAL": st.error, "HIGH": st.error, "MEDIUM": st.warning, "LOW": st.info}[a["severity"]]
        box(f"{SEVERITY_ICON[a['severity']]} **{a['severity']}** · {a['message']}  \n"
            f"👉 *{a['recommendation']}*  \n`frame {a['frame']} · rule: {a['rule']}`")

# ---------------- event log ----------------
with tab_log:
    if detections:
        df = pd.DataFrame(detections)[["time", "frame", "zone", "type", "label", "action", "log"]]
        st.dataframe(df, width="stretch", hide_index=True)

# ---------------- frame index (queries) ----------------
with tab_index:
    st.write("Query the frame-by-frame index (SQLite).")
    q1, q2, q3 = st.columns(3)
    obj = q1.text_input("By object", placeholder="truck, person, SUV, smoke…")
    start = q2.text_input("From time", "00:00")
    end = q3.text_input("To time", "23:59")
    zone_filter = st.selectbox("By zone", ["(any)"] + ZONES)

    if obj:
        rows = idx.search_object(obj)
        rows = [r for r in rows if start <= r["time"] <= end]
        if zone_filter != "(any)":
            rows = [r for r in rows if r["zone"] == zone_filter]
        st.write(f"**{len(rows)} '{obj}' events**")
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        rows = idx.frames_between(start, end)
        if zone_filter != "(any)":
            rows = [r for r in rows if r["zone"] == zone_filter]
        st.write(f"**{len(rows)} frames between {start} and {end}**")
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

# ---------------- memory ----------------
with tab_memory:
    st.write("Everything the agent remembers across the whole video (this is how it knows the F150 came back).")
    mem = [{"object": e["label"], "type": e["type"], "sightings": e["sightings"], "entries": e["entries"],
            "first seen": e["first_seen"], "last seen": e["last_seen"], "zones": ", ".join(e["zones"])}
           for e in agent.tracker.entities.values()]
    st.dataframe(pd.DataFrame(mem), width="stretch", hide_index=True)

# ---------------- chat ----------------
with tab_chat:
    st.caption("Try: *What objects were in the video?* · *How many times did the F150 come?* · "
               "*Was anything suspicious at night?* · *What should I do about the black SUV?*")
    for role, text in st.session_state.chat:
        st.chat_message(role).write(text)
    question = st.chat_input("Ask about today's footage")
    if question:
        st.chat_message("user").write(question)
        with st.spinner("Thinking..."):
            reply = llm.answer(agent, question)
        st.chat_message("assistant").write(reply)
        st.session_state.chat += [("user", question), ("assistant", reply)]

# ---------------- telemetry ----------------
with tab_telemetry:
    tele = pd.DataFrame(idx.all_frames())
    st.write("Drone battery and wind over the day")
    st.line_chart(tele.set_index("time")[["battery_pct", "wind_kmh"]])
    st.write("Raw telemetry")
    st.dataframe(tele, width="stretch", hide_index=True)
