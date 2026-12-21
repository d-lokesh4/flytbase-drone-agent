"""
THE AGENT: connects all the steps.

For every frame that arrives (in time order, like a live feed):
    frame -> perception -> tracker (memory) -> alert rules -> index (database)
"""
from agent.perception import detect_objects
from agent.tracker import Tracker
from agent.rules import AlertEngine, pretty, cap
from agent.index import FrameIndex


class SecurityAgent:
    def __init__(self, db_path=":memory:"):
        self.tracker = Tracker()
        self.alert_engine = AlertEngine()
        self.index = FrameIndex(db_path)

    def process_frame(self, frame):
        """Handle one frame. Returns the log lines and alerts it produced."""
        objects = detect_objects(frame["description"])
        self.tracker.update(frame, objects)
        alerts = self.alert_engine.evaluate(frame, objects, self.tracker)

        self.index.add_frame(frame)
        logs = []
        for obj in objects:
            # e.g. "Blue Ford F150 truck entering at garage, 12:00."
            log = f"{cap(obj['label'])} {obj['action'] or 'seen'} at {pretty(frame['telemetry']['zone'])}, {frame['time']}."
            self.index.add_detection(frame, obj, log)
            logs.append(log)
        for a in alerts:
            self.index.add_alert(a)
        return {"logs": logs, "alerts": alerts}

    def process_all(self, frames):
        for f in frames:          # frames are processed in the order they arrive
            self.process_frame(f)
        return self
