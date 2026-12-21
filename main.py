"""
Run the agent in the terminal:   python main.py
It replays the simulated drone day frame by frame and prints logs and alerts live.
"""
import json
from agent.security_agent import SecurityAgent
from agent import llm

frames = json.load(open("data/frames.json"))
agent = SecurityAgent()

print("=== LIVE FEED ===")
for frame in frames:
    result = agent.process_frame(frame)
    for log in result["logs"]:
        print("LOG   ", log)
    for alert in result["alerts"]:
        print(f"ALERT  [{alert['severity']}] {alert['message']}  ->  {alert['recommendation']}")

print("\n=== QUERY: show all truck events ===")
for row in agent.index.search_object("truck"):
    print(row["log"])

print("\n=== QUERY: frames between 22:00 and 23:59 ===")
for row in agent.index.frames_between("22:00", "23:59"):
    print(row["time"], "-", row["description"])

print("\n=== SUMMARY ===")
print(llm.summarize(agent))

print("\n=== QUESTION: What objects were in the video? ===")
print(llm.answer(agent, "What objects were in the video?"))
