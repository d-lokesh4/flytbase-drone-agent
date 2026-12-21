"""
STEP 3 of the pipeline: ALERT RULES
Each rule looks at the current frame + what the tracker remembers and decides
whether to raise an alert. Every alert carries a severity and a recommendation
(what the owner / guard should do).

Severity levels: CRITICAL > HIGH > MEDIUM > LOW
"""
from agent.tracker import to_minutes

NIGHT_START, NIGHT_END = 22, 5       # 22:00 to 05:00 counts as night
LOITER_MINUTES = 2                   # same person, same zone, this long = loitering
LOW_BATTERY_PCT = 20
HIGH_WIND_KMH = 40
COOLDOWN_MINUTES = 10                # don't repeat the same alert within 10 minutes
RESTRICTED_ZONES = ["perimeter_fence"]


def is_night(hhmm):
    hour = int(hhmm.split(":")[0])
    return hour >= NIGHT_START or hour < NIGHT_END


def pretty(zone):
    return zone.replace("_", " ")


def cap(text):
    """Capitalise only the first letter ('blue Ford F150' -> 'Blue Ford F150')."""
    return text[:1].upper() + text[1:]


def make_alert(frame, rule, severity, subject, message, recommendation):
    return {"frame": frame["frame"], "time": frame["time"], "zone": frame["telemetry"]["zone"],
            "rule": rule, "severity": severity, "subject": subject,
            "message": f"{message}, {frame['time']}", "recommendation": recommendation}


def check_object(frame, obj, tracker):
    """Rules about the things the drone sees."""
    alerts = []
    t, zone, label = frame["time"], pretty(frame["telemetry"]["zone"]), obj["label"]
    night = is_night(t)

    if obj["type"] == "hazard":
        alerts.append(make_alert(frame, "fire_or_smoke", "CRITICAL", label,
                                 f"{cap(label)} detected at {zone}",
                                 "Call the fire department and notify the owner immediately."))

    if obj["type"] == "person":
        if obj["action"] == "climbing" or frame["telemetry"]["zone"] in RESTRICTED_ZONES:
            alerts.append(make_alert(frame, "intrusion", "CRITICAL", label,
                                     f"Possible intrusion: {label} {obj['action'] or 'seen'} at {zone}",
                                     "Call security, keep the drone tracking the person and record video."))
        elif night:
            alerts.append(make_alert(frame, "person_at_night", "HIGH", label,
                                     f"{cap(label)} at {zone} at night",
                                     "Switch on floodlights and notify the on-duty guard."))

        if tracker.dwell_minutes(label, frame) >= LOITER_MINUTES:
            alerts.append(make_alert(frame, "loitering", "HIGH" if night else "MEDIUM", label,
                                     f"{cap(label)} loitering at {zone} "
                                     f"for {tracker.dwell_minutes(label, frame)} min",
                                     "Play a warning on the speaker and send a guard to check."))

    if obj["type"] == "vehicle":
        if night:
            alerts.append(make_alert(frame, "vehicle_at_night", "MEDIUM", label,
                                     f"{cap(label)} at {zone} at night",
                                     "Capture the number plate and verify with the owner."))
        if obj["action"] == "entering" and tracker.get(label)["entries"] >= 2:
            alerts.append(make_alert(frame, "repeat_vehicle", "LOW", label,
                                     f"{cap(label)} entered {tracker.get(label)['entries']} times today",
                                     "If this is a known vehicle, add it to the whitelist."))
    return alerts


def check_drone(frame):
    """Safety rules about the drone itself, from telemetry."""
    alerts = []
    tel = frame["telemetry"]
    if tel["battery_pct"] < LOW_BATTERY_PCT:
        alerts.append(make_alert(frame, "low_battery", "MEDIUM", "drone",
                                 f"Drone battery low ({tel['battery_pct']}%)",
                                 "Return the drone to the dock to recharge."))
    if tel["wind_kmh"] > HIGH_WIND_KMH:
        alerts.append(make_alert(frame, "high_wind", "MEDIUM", "drone",
                                 f"High wind ({tel['wind_kmh']} km/h) near {pretty(tel['zone'])}",
                                 "Hold the drone in the dock until the wind drops."))
    return alerts


class AlertEngine:
    """Runs all rules and stops the same alert from repeating every frame."""

    def __init__(self):
        self.last_fired = {}  # (rule, subject) -> minute it last fired

    def evaluate(self, frame, objects, tracker):
        candidates = check_drone(frame)
        for obj in objects:
            candidates += check_object(frame, obj, tracker)

        alerts = []
        now = to_minutes(frame["time"])
        for a in candidates:
            key = (a["rule"], a["subject"])
            if key in self.last_fired and now - self.last_fired[key] < COOLDOWN_MINUTES:
                continue  # same alert raised a moment ago: skip it
            self.last_fired[key] = now
            alerts.append(a)
        return alerts
