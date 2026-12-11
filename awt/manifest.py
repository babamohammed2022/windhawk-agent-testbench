"""Local SQLite state manifest for longitudinal monitor sweeps.

This module deliberately has no imports from the rest of ``awt``.
"""
from __future__ import annotations

import os
import sqlite3
import time

KNOWN_STATES = ("discovered", "tested", "published")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    subject TEXT NOT NULL,
    subject_version TEXT NOT NULL,
    environment TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'discovered',
    level TEXT NULL,
    changed TEXT NULL,
    report_path TEXT NULL,
    first_seen_utc TEXT NOT NULL,
    last_seen_utc TEXT NOT NULL,
    tested_utc TEXT NULL,
    published_utc TEXT NULL,
    PRIMARY KEY (subject, subject_version, environment)
);
CREATE TABLE IF NOT EXISTS harness_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Manifest:
    def __init__(self, path):
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        with self._conn:
            self._conn.executescript(_SCHEMA)

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def upsert_discovered(self, subject, subject_version, environment):
        now = utc_now()
        with self._conn:
            self._conn.execute(
                "INSERT INTO entries (subject, subject_version, environment, state, first_seen_utc, last_seen_utc) "
                "VALUES (?, ?, ?, 'discovered', ?, ?) "
                "ON CONFLICT(subject, subject_version, environment) DO UPDATE "
                "SET last_seen_utc = excluded.last_seen_utc",
                (subject, subject_version, environment, now, now),
            )

    def get_entry(self, subject, subject_version, environment):
        row = self._conn.execute(
            "SELECT state, level, changed, report_path FROM entries "
            "WHERE subject = ? AND subject_version = ? AND environment = ?",
            (subject, subject_version, environment),
        ).fetchone()
        if row is None:
            return None
        return {"state": row[0], "level": row[1], "changed": row[2], "report_path": row[3]}

    def find_previous_level(self, subject, subject_version):
        row = self._conn.execute(
            "SELECT level FROM entries WHERE subject = ? AND subject_version = ? "
            "AND level IS NOT NULL ORDER BY tested_utc DESC LIMIT 1",
            (subject, subject_version),
        ).fetchone()
        return None if row is None else row[0]

    def was_tested(self, subject, subject_version):
        row = self._conn.execute(
            "SELECT 1 FROM entries WHERE subject = ? AND subject_version = ? "
            "AND state IN ('tested', 'published') LIMIT 1", (subject, subject_version),
        ).fetchone()
        return row is not None

    def mark_tested(self, subject, subject_version, environment, level, changed, report_path):
        with self._conn:
            self._conn.execute(
                "UPDATE entries SET state = 'tested', level = ?, changed = ?, report_path = ?, tested_utc = ? "
                "WHERE subject = ? AND subject_version = ? AND environment = ?",
                (level, changed, report_path, utc_now(), subject, subject_version, environment),
            )

    def mark_published(self, keys):
        now = utc_now()
        with self._conn:
            self._conn.executemany(
                "UPDATE entries SET state = 'published', published_utc = ? "
                "WHERE subject = ? AND subject_version = ? AND environment = ?",
                [(now, s, v, e) for s, v, e in keys],
            )

    def get_harness_fingerprint(self):
        row = self._conn.execute("SELECT value FROM harness_state WHERE key = 'harness_fingerprint'").fetchone()
        return None if row is None else row[0]

    def set_harness_fingerprint(self, value):
        with self._conn:
            self._conn.execute(
                "INSERT INTO harness_state (key, value) VALUES ('harness_fingerprint', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (value,),
            )

    def reset_for_retest(self):
        """Mark every completed result stale after harness code changes."""
        with self._conn:
            self._conn.execute("UPDATE entries SET state = 'discovered' WHERE state IN ('tested', 'published')")
