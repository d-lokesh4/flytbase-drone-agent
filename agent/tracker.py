"""
STEP 2 of the pipeline: MEMORY (the tracker)
Remembers every object across the whole video, not just the current frame.

This is what lets the agent say things like:
  - "the blue Ford F150 entered 2 times today"   (counts entries)
  - "this person has been at the gate for 2 minutes" (dwell time -> loitering)
"""


def to_minutes(hhmm):
    """'22:45' -> 1365 minutes since midnight."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


class Tracker:
    def __init__(self):
        # label -> memory about that object, e.g. "blue Ford F150 truck" -> {...}
        self.entities = {}

    def update(self, frame, objects):
        """Update memory with the objects seen in this frame."""
        zone = frame["telemetry"]["zone"]
        now = to_minutes(frame["time"])

        for obj in objects:
            label = obj["label"]
            if label not in self.entities:
                self.entities[label] = {
                    "label": label, "type": obj["type"],
                    "first_seen": frame["time"], "last_seen": frame["time"],
                    "sightings": 0, "entries": 0, "zones": [],
                    "last_frame": None, "last_zone": None, "here_since": now,
                }
            e = self.entities[label]

            # Was it also in the PREVIOUS frame in the SAME zone? Then it has been
            # standing here continuously, so keep the original "here_since" time.
            still_here = e["last_frame"] == frame["frame"] - 1 and e["last_zone"] == zone
            if not still_here:
                e["here_since"] = now

            e["sightings"] += 1
            e["last_seen"] = frame["time"]
            e["last_frame"] = frame["frame"]
            e["last_zone"] = zone
            if zone not in e["zones"]:
                e["zones"].append(zone)
            if obj["action"] == "entering":
                e["entries"] += 1

    def dwell_minutes(self, label, frame):
        """How many minutes this object has stayed in the current zone without leaving."""
        return to_minutes(frame["time"]) - self.entities[label]["here_since"]

    def get(self, label):
        return self.entities[label]
