"""
STEP 4 of the pipeline: THE FRAME INDEX (SQLite database)
Every frame, every detected object and every alert is saved with its timestamp,
so we can later ask: "show all truck events" or "what happened between 22:00 and 23:00".

Times are stored as 'HH:MM' text. Because they are zero-padded, normal text
comparison works for time ranges ('08:15' < '12:00').
"""
import sqlite3


class FrameIndex:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row          # rows behave like dicts
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS frames (
                frame INTEGER PRIMARY KEY, time TEXT, zone TEXT, description TEXT,
                lat REAL, lon REAL, altitude_m REAL, battery_pct INTEGER, wind_kmh INTEGER);
            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT, frame INTEGER, time TEXT, zone TEXT,
                type TEXT, kind TEXT, label TEXT, action TEXT, log TEXT);
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, frame INTEGER, time TEXT, zone TEXT,
                rule TEXT, severity TEXT, subject TEXT, message TEXT, recommendation TEXT);
            CREATE INDEX IF NOT EXISTS idx_det_time ON detections(time);
            CREATE INDEX IF NOT EXISTS idx_det_kind ON detections(kind);
        """)

    # ---------- writing ----------
    def add_frame(self, f):
        t = f["telemetry"]
        self.db.execute("INSERT OR REPLACE INTO frames VALUES (?,?,?,?,?,?,?,?,?)",
                        (f["frame"], f["time"], t["zone"], f["description"], t["lat"], t["lon"],
                         t["altitude_m"], t["battery_pct"], t["wind_kmh"]))

    def add_detection(self, f, obj, log):
        self.db.execute("INSERT INTO detections (frame, time, zone, type, kind, label, action, log) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (f["frame"], f["time"], f["telemetry"]["zone"], obj["type"], obj["kind"],
                         obj["label"], obj["action"], log))

    def add_alert(self, a):
        self.db.execute("INSERT INTO alerts (frame, time, zone, rule, severity, subject, message, recommendation) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (a["frame"], a["time"], a["zone"], a["rule"], a["severity"], a["subject"],
                         a["message"], a["recommendation"]))

    # ---------- reading (queries) ----------
    def _query(self, sql, params=()):
        return [dict(row) for row in self.db.execute(sql, params).fetchall()]

    def search_object(self, word):
        """'truck' -> every detection whose type, kind or label mentions truck."""
        like = f"%{word.lower()}%"
        return self._query("SELECT * FROM detections WHERE lower(label) LIKE ? OR type LIKE ? OR kind LIKE ? "
                           "ORDER BY time", (like, like, like))

    def frames_between(self, start, end):
        """All frames with start <= time <= end, e.g. ('22:00', '23:59')."""
        return self._query("SELECT * FROM frames WHERE time BETWEEN ? AND ? ORDER BY time", (start, end))

    def search_zone(self, zone):
        return self._query("SELECT * FROM detections WHERE zone = ? ORDER BY time", (zone,))

    def all_frames(self):
        return self._query("SELECT * FROM frames ORDER BY frame")

    def all_detections(self):
        return self._query("SELECT * FROM detections ORDER BY frame")

    def all_alerts(self):
        return self._query("SELECT * FROM alerts ORDER BY frame")
