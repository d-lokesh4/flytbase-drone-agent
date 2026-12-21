"""
Tests: run with   pytest -v
Each test builds a few frames by hand, runs the agent, and checks the result.
"""
import json
from agent.perception import detect_objects
from agent.security_agent import SecurityAgent
from agent import llm


def frame(n, time, description, zone="main_gate", battery=90, wind=10):
    """Helper to build a frame quickly."""
    return {"frame": n, "time": time, "description": description,
            "telemetry": {"zone": zone, "lat": 0, "lon": 0, "altitude_m": 40,
                          "battery_pct": battery, "wind_kmh": wind}}


def rules_fired(agent):
    return [a["rule"] for a in agent.index.all_alerts()]


# ---------- perception ----------
def test_truck_is_detected_with_details():
    objs = detect_objects("Blue Ford F150 truck entering the garage")
    assert objs == [{"type": "vehicle", "kind": "truck", "label": "blue Ford F150 truck", "action": "entering"}]


def test_person_getting_out_of_car_is_a_person():
    objs = detect_objects("person in black jacket getting out of the car")
    assert objs[0]["type"] == "person"


def test_empty_frame_has_no_objects():
    assert detect_objects("Driveway empty") == []


# ---------- logging + index ----------
def test_truck_logged_correctly():
    agent = SecurityAgent().process_all([frame(1, "12:00", "Blue Ford F150 truck entering the garage", zone="garage")])
    logs = [d["log"] for d in agent.index.all_detections()]
    assert logs == ["Blue Ford F150 truck entering at garage, 12:00."]


def test_query_by_object_returns_only_trucks():
    agent = SecurityAgent().process_all([
        frame(1, "12:00", "Blue Ford F150 truck entering the garage"),
        frame(2, "13:00", "Red Toyota Camry car parked"),
        frame(3, "14:00", "Dog playing"),
    ])
    hits = agent.index.search_object("truck")
    assert len(hits) == 1 and hits[0]["time"] == "12:00"


def test_query_by_time_range():
    agent = SecurityAgent().process_all([frame(1, "08:00", "Driveway empty"),
                                         frame(2, "22:30", "Driveway empty"),
                                         frame(3, "23:10", "Driveway empty")])
    times = [f["time"] for f in agent.index.frames_between("22:00", "23:59")]
    assert times == ["22:30", "23:10"]


# ---------- alerts ----------
def test_alert_raised_for_person_at_midnight():
    agent = SecurityAgent().process_all([frame(1, "00:01", "Person in dark hoodie standing near main gate")])
    alerts = agent.index.all_alerts()
    assert alerts[0]["rule"] == "person_at_night"
    assert alerts[0]["message"] == "Person in dark hoodie at main gate at night, 00:01"


def test_no_alert_for_person_in_daytime():
    """False-alarm check: a visitor at 14:00 is normal."""
    agent = SecurityAgent().process_all([frame(1, "14:00", "Person in grey shirt standing near main gate")])
    assert agent.index.all_alerts() == []


def test_loitering_needs_continuous_presence():
    agent = SecurityAgent().process_all([
        frame(1, "00:01", "Person in dark hoodie standing near main gate"),
        frame(2, "00:02", "Person in dark hoodie standing near main gate"),
        frame(3, "00:03", "Person in dark hoodie standing near main gate"),
    ])
    assert "loitering" in rules_fired(agent)


def test_no_loitering_if_person_left_in_between():
    agent = SecurityAgent().process_all([
        frame(1, "00:01", "Person in dark hoodie standing near main gate"),
        frame(2, "00:02", "Driveway empty", zone="driveway"),
        frame(3, "00:03", "Person in dark hoodie standing near main gate"),
    ])
    assert "loitering" not in rules_fired(agent)


def test_same_alert_not_repeated_every_frame():
    agent = SecurityAgent().process_all([frame(i, f"00:0{i}", "Person in dark hoodie walking near main gate", zone=z)
                                         for i, z in [(1, "main_gate"), (2, "driveway"), (3, "main_gate")]])
    assert rules_fired(agent).count("person_at_night") == 1   # cooldown stops the spam


def test_repeat_vehicle_uses_memory_across_the_day():
    agent = SecurityAgent().process_all([
        frame(1, "12:00", "Blue Ford F150 truck entering the garage"),
        frame(2, "16:00", "Blue Ford F150 truck leaving the garage"),
        frame(3, "18:30", "Blue Ford F150 truck entering the garage"),
    ])
    assert agent.tracker.get("blue Ford F150 truck")["entries"] == 2
    assert "repeat_vehicle" in rules_fired(agent)


# ---------- emergency + drone safety ----------
def test_smoke_is_critical():
    agent = SecurityAgent().process_all([frame(1, "19:00", "Smoke coming out of the garage window")])
    assert agent.index.all_alerts()[0]["severity"] == "CRITICAL"


def test_fence_climber_is_intrusion():
    agent = SecurityAgent().process_all([frame(1, "02:15", "Person climbing the perimeter fence", zone="perimeter_fence")])
    assert agent.index.all_alerts()[0]["rule"] == "intrusion"


def test_low_battery_and_high_wind():
    agent = SecurityAgent().process_all([frame(1, "21:30", "Driveway empty", battery=15, wind=50)])
    assert set(rules_fired(agent)) == {"low_battery", "high_wind"}


# ---------- full day + fallback Q&A ----------
def test_full_sample_day():
    agent = SecurityAgent().process_all(json.load(open("data/frames.json")))
    fired = rules_fired(agent)
    for rule in ["person_at_night", "loitering", "intrusion", "fire_or_smoke", "repeat_vehicle", "low_battery"]:
        assert rule in fired


def test_fallback_answer_lists_trucks(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)   # force the offline answer
    agent = SecurityAgent().process_all([frame(1, "12:00", "Blue Ford F150 truck entering the garage")])
    assert "Blue Ford F150 truck" in llm.answer(agent, "show all truck events")
