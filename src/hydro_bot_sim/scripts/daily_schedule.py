"""Host-local daily alarms and committed SQLite history. No ROS dependency."""
from datetime import timedelta
import json
from pathlib import Path
import re
import sqlite3


DEFAULTS = {
    'water': 'Time to drink water.',
    'class': 'Time for class.',
    'break': 'Take a study break.',
    'bedtime': 'Time to get ready for bed.',
}


def clock_time(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
        raise ValueError(f'Expected HH:MM in 24-hour time, got {value!r}')
    return value


class DailySchedule:
    def __init__(self, database, config):
        if not isinstance(config, dict) or set(config) - {'quiet_hours', 'cooldown_sec', 'alarms'}:
            raise ValueError('Expected schedule with quiet_hours, cooldown_sec and alarms')
        quiet = config.get('quiet_hours', [])
        if not isinstance(quiet, list) or len(quiet) not in (0, 2):
            raise ValueError('quiet_hours must be [] or [start, end]')
        self.quiet = [clock_time(t) for t in quiet]
        self.cooldown = config.get('cooldown_sec', 60)
        if type(self.cooldown) is not int or self.cooldown < 0:
            raise ValueError('cooldown_sec must be a nonnegative integer')
        self.alarms = {}
        alarms = config.get('alarms', [])
        if not isinstance(alarms, list):
            raise ValueError('alarms must be a list')
        for item in alarms:
            if not isinstance(item, dict) or set(item) - {'kind', 'at', 'message'}:
                raise ValueError('Invalid alarm fields')
            kind = item.get('kind')
            if kind not in DEFAULTS:
                raise ValueError(f'Unsupported alarm kind {kind!r}')
            message = item.get('message', DEFAULTS[kind])
            if not isinstance(message, str) or not message.strip():
                raise ValueError('Expected a nonempty alarm message')
            self.alarms.setdefault(clock_time(item.get('at')), []).append((kind, message))

        if database != ':memory:':
            database = Path(database).expanduser()
            database.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(database, timeout=0.1)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS sips (
                day TEXT, local_time TEXT, ml REAL, remaining_ml REAL);
            CREATE INDEX IF NOT EXISTS sip_day ON sips(day);
            CREATE TABLE IF NOT EXISTS alarms (
                day TEXT, slot TEXT, kind TEXT, message TEXT, epoch REAL,
                PRIMARY KEY(day, slot, kind, message));
            CREATE INDEX IF NOT EXISTS alarm_time ON alarms(kind, epoch);
        """)
        self.last_slot = None

    @classmethod
    def load(cls, database, path):
        config = json.loads(Path(path).expanduser().read_text(encoding='utf-8')) if path else {}
        return cls(database, config)

    def is_quiet(self, now):
        if not self.quiet:
            return False
        start, end = self.quiet
        slot = now.strftime('%H:%M')
        return start <= slot < end if start <= end else slot >= start or slot < end

    def record_sip(self, now, ml, remaining):
        with self.db:
            self.db.execute('INSERT INTO sips VALUES (?, ?, ?, ?)',
                            (now.date().isoformat(), now.isoformat(), ml, remaining))

    def week(self, now):
        """Return seven local calendar days ending today, including empty days."""
        start = now.date() - timedelta(days=6)
        rows = self.db.execute(
            'SELECT day, sum(ml) FROM sips WHERE day BETWEEN ? AND ? GROUP BY day',
            (start.isoformat(), now.date().isoformat()))
        totals = dict(rows)
        days = [(start + timedelta(days=i)).isoformat() for i in range(7)]
        return [[day, totals.get(day, 0)] for day in days]

    def totals(self, now):
        return self.db.execute(
            'SELECT count(*), coalesce(sum(ml), 0) FROM sips WHERE day=?',
            (now.date().isoformat(),)).fetchone()

    def due(self, now):
        day, slot = now.date().isoformat(), now.strftime('%H:%M')
        if self.last_slot == (day, slot):
            return []
        if self.is_quiet(now) or slot not in self.alarms:
            return []
        events = []
        with self.db:
            for kind, message in self.alarms[slot]:
                # Deduplicate a scheduled minute across ticks and process restarts.
                cursor = self.db.execute("""
                    INSERT OR IGNORE INTO alarms
                    SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (
                        SELECT 1 FROM alarms WHERE kind=? AND epoch>? AND (day<>? OR slot<>?))
                """, (day, slot, kind, message, now.timestamp(), kind,
                      now.timestamp() - self.cooldown, day, slot))
                if cursor.rowcount:
                    events.append((kind, message))
        self.last_slot = (day, slot)
        return events
